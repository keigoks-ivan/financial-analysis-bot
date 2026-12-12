"""AI 信用監測 v2 判斷層（2026-12-12 登記）：單條三段＋時間確認＋分組判斷。純函式，不連網。

v1（2026-10-16 登記）的 12 條線保留為「參考線」，每條仍照算、照存（history.jsonl 的 b 欄），
但不再單條觸發通知。v2 換掉的是判斷方式，不是指標：

1. 單條分三段：正常／留意／緊。
   - 留意：越過參考線，或在參考線好的一側、距離不到參考線的 10%（接近中）。
   - 緊：越過參考線，而且經過時間確認——市場類連續 5 個觀測值都在線外，財報類連續 2 期都在線外；
     或一次越過參考線 30% 以上（明顯越過，不等確認）。
   - 解除緊：市場類連續 5 個觀測值回到線內，財報類 1 期回到線內。不再另設數字型解除線。
   「觀測值」＝數值有變的那一天：市場類約等於交易日，財報類等於新的一期申報。
2. 第 12 條（Nvidia 保證與融資承諾）從登記起一直在 25% 參考線之上，水位不再提供資訊，
   改看趨勢：在線上算留意；在線上且連續 2 期上升才算緊。
3. 市場組加入 CCC 以下高收益債利差（FRED），看它在近三年區間的位置，上三分之一算越線，同樣要 5 個觀測值確認。
   這是本頁唯一直接的信用價格。
4. 第 7 至 9 條（股價相對 QQQ）合為一票，取三檔的中位數，避免股價弱勢在市場組占兩票以上。
5. 分組判斷：組內有一票緊、而且至少一半的票在留意以上 → 該組緊；有一票緊或一半以上留意 → 該組留意；否則正常。
   轉好要連續 5 天都判為較好的狀態才生效，轉壞當天生效。
6. 通知只在：某組狀態改變；每月第一次執行寄一封摘要；資料通知照舊。單條變化只更新頁面。
"""
from __future__ import annotations

from bisect import bisect_right
from datetime import date, timedelta

import aic_metrics as M

REGISTERED_V2 = "2026-12-12"
BAND = 0.10          # 接近帶：參考線的 10%
DEEP = 3 * BAND      # 明顯越過：參考線的 30%
CONFIRM = {"m": 5, "q": 2}   # 進入緊需要的連續線外觀測值
RELEASE = {"m": 5, "q": 1}   # 解除緊需要的連續線內觀測值
GROUP_RELAX_DAYS = 5         # 分組轉好需要連續幾天
DIR_DAYS = 91                # 市場類方向：與約三個月前比

TIERS = ["正常", "留意", "緊"]
CCC = "ccc"
CCC_SID = "BAMLH0A3HYC"

# kind：m＝市場（每日），q＝財報（每期）；bad：high＝越高越糟；ge：等於參考線也算越過；unit：接近帶最小單位
SPECS: dict = {
    1: {"kind": "q", "bad": "high", "line": 1.0},
    2: {"kind": "q", "bad": "high", "line": 3, "ge": True, "unit": 1},
    3: {"kind": "q", "bad": "high", "line": 0.50},
    4: {"kind": "q", "bad": "high", "line": 3.5},
    5: {"kind": "q", "bad": "low", "line": 1.5},
    6: {"kind": "q", "bad": "low", "line": 1.0},
    7: {"kind": "m", "bad": "low", "line": -20.0, "ge": True},
    8: {"kind": "m", "bad": "low", "line": -20.0, "ge": True},
    9: {"kind": "m", "bad": "low", "line": -20.0, "ge": True},
    10: {"kind": "m", "bad": "low", "line": 0.85},
    11: {"kind": "q", "bad": "high", "line": 10.0, "ge": True, "unit": 1},
    12: {"kind": "q", "bad": "high", "line": 0.25, "trend": True},
    CCC: {"kind": "m", "bad": "high", "line": 2 / 3, "ge": True},
}
CCC_NAME = "CCC 以下高收益債利差：近三年區間位置"

# 每組的票：一個 key 一票；tuple 代表多條合成一票（取中位數）
VOTES = {
    "A": [1, 2, 3, 4, 5, 6],
    "B": [(7, 8, 9), 10, CCC],
    "C": [11, 12],
}


def band(k) -> float:
    s = SPECS[k]
    return max(BAND * abs(s["line"]), s.get("unit", 0.0))


def worse_by(k, v: float) -> float:
    """v 比參考線糟多少（正＝線外）。"""
    s = SPECS[k]
    return (v - s["line"]) if s["bad"] == "high" else (s["line"] - v)


def beyond(k, v: float) -> bool:
    d = worse_by(k, v)
    return d >= 0 if SPECS[k].get("ge") else d > 0


def near(k, v: float) -> bool:
    return not beyond(k, v) and -worse_by(k, v) <= band(k)


def deep(k, v: float) -> bool:
    s = SPECS[k]
    if s.get("trend"):
        return False
    return worse_by(k, v) >= max(DEEP * abs(s["line"]), 3 * s.get("unit", 0.0))


def observations(rows: list[tuple[str, float | None]]) -> list[tuple[str, float]]:
    """每天一列 → 只留數值有變的那幾天（第一個非空值也算）。"""
    out: list[tuple[str, float]] = []
    for dt, v in rows:
        if v is None:
            continue
        if not out or abs(v - out[-1][1]) > 1e-9:
            out.append((dt, v))
    return out


def replay_indicator(k, rows: list[tuple[str, float | None]]) -> dict[str, int | None]:
    """逐日重播，回傳 {日期: 段（0 正常／1 留意／2 緊）或 None}。純粹由歷史值決定，可重現。"""
    s = SPECS[k]
    need_in, need_out = CONFIRM[s["kind"]], RELEASE[s["kind"]]
    tight = False
    run_out = run_in = 0   # 連續線外、連續線內觀測值
    rising = 0             # 第 12 條：連續上升期數
    prev_v: float | None = None
    out: dict[str, int | None] = {}
    for dt, v in rows:
        if v is None:
            out[dt] = None
            continue
        new_obs = prev_v is None or abs(v - prev_v) > 1e-9
        if new_obs:
            b = beyond(k, v)
            if s.get("trend"):
                rising = rising + 1 if (prev_v is not None and v > prev_v) else 0
                if not tight and b and rising >= 2:
                    tight = True
                elif tight and (not b or rising == 0):
                    tight = False
            else:
                run_out = run_out + 1 if b else 0
                run_in = 0 if b else run_in + 1
                if not tight and b and (run_out >= need_in or deep(k, v)):
                    tight = True
                elif tight and run_in >= need_out:
                    tight = False
            prev_v = v
        if tight:
            out[dt] = 2
        elif beyond(k, v) or near(k, v):
            out[dt] = 1
        else:
            out[dt] = 0
    return out


def direction(k, rows: list[tuple[str, float | None]]) -> tuple[str, str]:
    """回 (惡化／持平／改善／—, 比較基準說明)。市場類與約三個月前比；財報類與上一期比。"""
    obs = observations(rows)
    if len(obs) < 2:
        return "—", "歷史不足"
    cur_dt, cur = obs[-1]
    if SPECS[k]["kind"] == "q":
        base_dt, base = obs[-2]
        how = "與上一期比"
    else:
        cut = (date.fromisoformat(cur_dt) - timedelta(days=DIR_DAYS)).isoformat()
        older = [o for o in obs if o[0] <= cut]
        base_dt, base = older[-1] if older else obs[0]
        how = f"與 {base_dt} 比" + ("" if older else "（監測起點，未滿三個月）")
    d = worse_by(k, cur) - worse_by(k, base)
    if d >= band(k):
        return "惡化", how
    if d <= -band(k):
        return "改善", how
    return "持平", how


def ccc_series(fred: dict | None) -> dict[str, float]:
    """FRED CCC 利差近期序列 → {日期: 近三年區間位置}（用目前的三年高低點換算）。"""
    s = (fred or {}).get(CCC_SID) or {}
    lo, hi = s.get("min"), s.get("max")
    if not s.get("recent") or lo is None or hi is None or hi <= lo:
        return {}
    return {d: (v - lo) / (hi - lo) for d, v in s["recent"]}


def _series(history: list[dict], k, ccc: dict[str, float]) -> list[tuple[str, float | None]]:
    if k == CCC:
        # 已存進 history 的值優先；舊列沒有這欄，用 FRED 近期序列補（取當天或之前最近一筆）
        pts = sorted(ccc.items())
        out = []
        for r in history:
            v = (r.get("v") or {}).get(CCC)
            if v is None:
                i = bisect_right(pts, (r["date"], float("inf"))) - 1
                v = pts[i][1] if i >= 0 else None
            out.append((r["date"], v))
        return out
    return [(r["date"], (r.get("v") or {}).get(str(k))) for r in history]


def _vote(tiers: dict, key) -> int | None:
    if isinstance(key, tuple):
        xs = sorted(t for t in (tiers.get(k) for k in key) if t is not None)
        return xs[len(xs) // 2] if xs else None
    return tiers.get(key)


def group_raw(tiers: dict) -> dict[str, int | None]:
    out = {}
    for g, keys in VOTES.items():
        vs = [v for v in (_vote(tiers, k) for k in keys) if v is not None]
        if not vs:
            out[g] = None
            continue
        half = (len(vs) + 1) // 2
        n_tight = sum(1 for v in vs if v == 2)
        n_watch = sum(1 for v in vs if v >= 1)
        out[g] = 2 if (n_tight >= 1 and n_watch >= half) else (1 if (n_tight >= 1 or n_watch >= half) else 0)
    return out


def judge(history: list[dict], fred: dict | None = None) -> dict:
    """由 history.jsonl 全部列（含今天）重播出每天的單條段與分組狀態。

    回傳 today／yesterday 的分組狀態、今天每條的段與方向，供頁面與通知使用。
    """
    history = sorted(history, key=lambda r: r["date"])
    if not history:
        return {"dates": [], "groups": {}, "prev_groups": None, "items": {}}
    ccc = ccc_series(fred)
    keys = list(range(1, 13)) + [CCC]
    series = {k: _series(history, k, ccc) for k in keys}
    # CCC 的方向用 FRED 自己的日序列（比監測起點長），判段仍用與其他條同一組日期
    dir_series = dict(series)
    if ccc:
        dir_series[CCC] = sorted(ccc.items())
    per = {k: replay_indicator(k, series[k]) for k in keys}
    dates = [r["date"] for r in history]

    cur: dict[str, int | None] = {g: None for g in VOTES}
    relax: dict[str, int] = {g: 0 for g in VOTES}
    daily: list[dict] = []
    for d in dates:
        raw = group_raw({k: per[k].get(d) for k in keys})
        for g in VOTES:
            r = raw[g]
            if r is None:
                continue
            if cur[g] is None or r >= cur[g]:
                cur[g] = r
                relax[g] = 0
            else:
                relax[g] += 1
                if relax[g] >= GROUP_RELAX_DAYS:
                    cur[g] = r
                    relax[g] = 0
        daily.append({"date": d, "groups": dict(cur), "raw": raw})

    today = dates[-1]
    items = {}
    for k in keys:
        dir_, how = direction(k, dir_series[k])
        last_v = next((v for _, v in reversed(series[k]) if v is not None), None)
        items[k] = {"tier": per[k].get(today), "dir": dir_, "dir_how": how, "value": last_v,
                    "beyond": None if last_v is None else beyond(k, last_v)}
    return {
        "dates": dates,
        "groups": daily[-1]["groups"],
        "raw": daily[-1]["raw"],
        "prev_groups": daily[-2]["groups"] if len(daily) >= 2 else None,
        "prev_date": dates[-2] if len(dates) >= 2 else None,
        "items": items,
        "daily": daily,
    }


def tier_text(t: int | None) -> str:
    return "資料不全" if t is None else TIERS[t]


def vote_lines(j: dict, g: str) -> list[str]:
    """組內每一票的白話（給通知與頁面）。"""
    it = j["items"]
    lines = []
    for key in VOTES[g]:
        if isinstance(key, tuple):
            t = _vote({k: it[k]["tier"] for k in key}, key)
            parts = "、".join(f"{M.REL_NAME[t2]} {tier_text(it[k]['tier'])}" for k, t2 in zip(key, ["ORCL", "CRWV", "OWL"]))
            lines.append(f"第 7 至 9 條（股價相對 QQQ，合一票）：{tier_text(t)}（{parts}）")
        else:
            name = CCC_NAME if key == CCC else f"第 {key} 條 {M.NAMES[key]}"
            x = it[key]
            d = "尚無上一期可比" if x["dir"] == "—" else f"方向{x['dir']}"
            lines.append(f"{name}：{tier_text(x['tier'])}，{d}")
    return lines


def ccc_ind(fred: dict | None, j: dict) -> dict | None:
    s = (fred or {}).get(CCC_SID)
    if not s:
        return None
    x = j["items"].get(CCC) or {}
    return {"latest": s.get("latest"), "pos": s.get("pos"), "asof": s.get("asof"), "tier": x.get("tier"),
            "dir": x.get("dir"), "dir_how": x.get("dir_how"), "year_ago": s.get("year_ago")}
