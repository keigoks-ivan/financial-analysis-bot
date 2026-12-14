#!/usr/bin/env python3
"""build_detective.py — 市場偵探 v2（持續狀態機、純機械、零 LLM、確定性）.

Phase 1（detective-v1）是無狀態聚合警報網；v2 加上跨日持續狀態機：
每條訊號有穩定機器鍵與生命週期（new → active → cooling → resolved，
含 escalated 一次性事件態與 resolved 後短窗復活），真相源存
docs/detective/data/state.json（schema detective-state-v1，狀態機邏輯在
scripts/detective_state.py 純函數庫）。

聚合源（v1 的 3 源 → v2 的 9 源家族）：
  1. monitor    — monitor 異常引擎（alerts.json 紅／黃燈＋三點分位軌跡 enrich）
  2. crowding   — COT 5 年分位極端／ETF 動能分位極端／主題擁擠 top3 且 ≥70
  3. rotation   — rotation radar cross_asset 120d 象限翻轉（已確認／接近中）
  4. reversal   — monitor latest.json 每條 series 的 p60→p20→pctile 三點翻折
                  ≥30 分位點（與 home pulse 同族演算法自算，不讀 pulse.json）
  5. regime     — regime composite 位置位移 ≥0.15（0-1 尺度）或任一軸 pill 變更
                  （週更、事件型：對 state.json source_snapshots 比差）
  6. macro_clock— 總經時鐘象限遷移（月頻、事件型）；遷入滯脹＝紅
  7. variance   — 財測落差紅旗（drift < −15%，白旗＝幣別待確認永不出訊號）
                  逐 ticker 黃；同週新增紅旗 ≥3 檔加一條 fleet 級紅
  8. kill       — ID／macro kill_metrics 機械對帳（kill_watch.json，Phase 6）：
                  breached 條目→紅（附「建議以產業論點冷讀複審」），
                  near 不出訊號（只留頁面對帳表）；缺檔／stale→誠實標示不炸
  9. sector     — 產業結構分歧（回答「今天是誰在跌」）：單一產業 ETF 當日 z 極端
                  而大盤持平的單日分歧（下跌／對稱向上）、同日多產業分歧叢集（≥2 黃／
                  ≥3 紅）、us_sectors 120d 象限翻轉（複用 cross_asset 邏輯換宇宙）。
                  半導體無獨立 GICS sector，以費城半導體 SOX 為代理併入產業宇宙掃描。

穩定機器鍵：source:cat:series_key[:dir]。方向敏感的 move 型訊號把 dir 納入鍵
（同商品先爆漲後爆跌＝兩個 episode）；水位型不帶 dir。v1 的 source:label 鍵
已證實脆弱（2026-07-14 出現 21/21 全標 new），廢棄。

冪等：同一組 sources as_of 重跑輸出逐位元相同——advance() 對 as_of 未推進的
replay 是完全 no-op（transition 以 (key, as_of) 判重）；source_snapshots 只在
「真推進」tick 更新（replay 時不得改寫，否則事件型來源的 delta 基準被吃掉）；
寫檔沿用 build_monitor.py 的 write_json_if_changed 零 churn 協議。
workflow_run 重複觸發因此安全。

輸出：
  · docs/detective/data/latest.json — schema detective-v2（頁面渲染）
  · docs/detective/data/state.json  — schema detective-state-v1（狀態機真相源）
  · docs/detective/data/alert_history.json — schema detective-alert-history-v1
    （警戒度歷史軌跡，[date, score, band, spx_close, heat_count] 逐點累積，供頁面
    趨勢圖疊圖 S&P 500 對照；spx_close 取不到為 null；heat_count 是 2026-10-06
    警戒度拆分起的熱度亮燈數；從落地當日起累積，不回填過去——見
    update_alert_history docstring；2026-10-06 拆分時另以一次性腳本
    recompute_alert_history_split.py 用新算法重算既有實盤點）
  · detective_alert.txt（未 commit）— 紅燈級＋今日新增＋今日升級（扣除 mute），
    供 GitHub Actions email 步驟

描述器紀律：只陳述事實，不判斷、不擇時、不給買賣指令。
"""
import json
import os
import re
from datetime import date, timedelta

import detective_rules as drules
import detective_state as dstate

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")

SHORT = {
    "房地產REIT": "房地產", "美長天期公債": "美長債", "投資級公司債": "投資級債",
    "成熟市場股": "成熟股", "新興市場股": "新興市場", "大宗商品": "大宗",
    "高收益債": "高收益",
}

# ── 市場維度對映（DIM_MAP）：signals[] 每條的 dim key（前端維度熱力牆分區）──
# 七值枚舉。規則層級：monitor／reversal 按底層 monitor cat 走 _MON_CAT_DIM
# （reversal 直讀同一 latest.json series，故沿用）；其餘 source 固定對映。
# regime／macro_clock 歸 rates_liquidity（宏觀環境代理）；sector 歸股票結構；
# crowding／rotation 歸部位；variance／kill 歸 thesis 對帳。對映不到 → DIM_FALLBACK
# 並由 main 回報（非 silent）。
DIM_VALUES = ("equity_structure", "credit", "vol_options", "rates_liquidity",
              "commod_fx_crypto", "positioning", "thesis")
_MON_CAT_DIM = {
    "indices": "equity_structure", "sectors": "equity_structure",
    "factors": "equity_structure", "credit": "credit",
    "vol": "vol_options",
    "rates": "rates_liquidity",       # monitor rates 類含利率／通膨／期限溢價
    "liquidity": "rates_liquidity",
    "commodities": "commod_fx_crypto", "fx": "commod_fx_crypto",
    "crypto": "commod_fx_crypto",
}
DIM_MAP = {
    "monitor": _MON_CAT_DIM,          # 按 monitor cat 細分
    "reversal": _MON_CAT_DIM,         # reversal 直讀同一 series → 沿用 monitor cat
    "crowding": "positioning",        # COT／ETF 動能／主題擁擠＝部位擁擠
    "rotation": "positioning",        # cross_asset 象限翻轉＝跨資產部位輪動
    "sector": "equity_structure",     # 產業結構分歧＝股票與產業結構
    "regime": "rates_liquidity",      # 大類資產 regime＝宏觀環境
    "macro_clock": "rates_liquidity",  # 總經時鐘象限＝宏觀環境
    "variance": "thesis",             # 財測落差紅旗＝thesis 對帳
    "kill": "thesis",                 # ID／macro kill 指標越線＝thesis 對帳
}
DIM_FALLBACK = "equity_structure"


def signal_dim(source, cat):
    """回傳 (dim, is_fallback)。monitor／reversal 按 monitor cat，其餘按 source；
    對映不到給 DIM_FALLBACK 並標 is_fallback=True（由 main 回報，非 silent）。"""
    entry = DIM_MAP.get(source)
    if isinstance(entry, dict):
        dim = entry.get(cat)
        return (dim, False) if dim else (DIM_FALLBACK, True)
    if isinstance(entry, str):
        return entry, False
    return DIM_FALLBACK, True

# 各源新鮮度閾值（日曆天，頻率×2；超過即進 sources_stale[]）
SOURCE_FRESH_DAYS = {
    "monitor": 4, "crowding": 16, "rotation": 4,
    "regime": 16, "macro_clock": 62, "variance": 16, "kill": 10,
    "sector": 4,   # as_of＝monitor as_of（日更）
}
# 未來源容忍度（日曆天）：源 as_of 超前 ref 在此天數內視為正常時鐘偏移，不標
# stale；超過才當資料完整性問題。實測與結構上界皆 ≤ 3 天（見 source_staleness
# docstring 的時鐘分岔清單），最小的可信損壞特徵是月份解析錯誤（≈28-31 天），
# 故 7 天落在 4..27 天的空窗區內——寬到不誤殺任何時鐘偏移，窄到仍抓得住損壞。
SOURCE_FUTURE_TOL_DAYS = 7
# 月頻投影源（macro_clock 的 YYYY-MM → 月底）的未來上限：合法投影最多領先 ref
# ~31 天（ref 落在月初、當月 31 天），故 40 天不誤殺任何合法投影；而年月打錯的
# 特徵遠在其外（月份錯 ≈168 天、年份錯 ≈1476 天）仍抓得住。豁免要有界——無上限
# 的豁免等於對這條源永久關掉損壞守衛。
PROJECTED_FUTURE_TOL_DAYS = 40

REVERSAL_FLIP_PCTL = 30.0     # 三點翻折門檻（分位點，兩腿皆須 ≥ 此值）
# ── 源 9：sector（產業結構分歧）門檻常數 ────────────────────────────────
# 描述器紀律，PREREG 凍結至下輪校準（2026-10）；ALERT_WEIGHTS 不新增成分，
# sector 黃燈計入 yellow_signal（硬封頂）、紅燈計入 red_signal。
SECTOR_DIVERGE_Z = -2.0       # 單一產業當日 z ≤ 此值 → 下跌分歧候選
SECTOR_UP_DIVERGE_Z = 2.0     # 對稱向上分歧：產業 z ≥ 此值（描述過熱集中）
SECTOR_MKT_FLAT_Z = 1.0       # 大盤持平：|S&P 500 z| ≤ 此值（下跌分歧要求 sp500 z ≥ −1.0；向上要求 ≤ +1.0）
SECTOR_CLUSTER_MIN = 2        # 分歧叢集黃燈門檻（同日 ≥N 個下跌分歧產業）
SECTOR_CLUSTER_RED = 3        # 分歧叢集升紅門檻（同日 ≥N 個）
# 產業宇宙：monitor sectors 類全體（動態掃描）＋ 半導體代理 SOX（隸 indices 類）
SECTOR_EXTRA = [("indices", "sox")]  # 半導體無獨立 GICS sector，取費半指數為代理
REGIME_COMPOSITE_MOVE = 0.15  # regime composite 位移門檻（0-1 尺度）
VARIANCE_DRIFT_RED = -15.0    # 財測落差紅旗門檻（%）
VARIANCE_FLEET_MIN = 3        # 同週新增紅旗 ≥N 檔 → fleet 級紅
PERSIST_BONUS_PER_DAY = 0.2   # 持續加成：days_active×0.2，上限 2.0
PERSIST_BONUS_CAP = 2.0
COMPOSITE_BONUS = 1.0         # composite 成員加成（Phase 3 掛鉤）

# ── 警戒度描述器（alert_level）常數 ─────────────────────────────────────
# 純視覺聚合描述器：把警報網當前狀態壓成單一 0-100 溫度數字，餵頁面半圓威脅
# 指針。**非擇時訊號、非決策閘、不改任何裁決**，故不登記 rule_ledger（見
# compute_alert_level docstring）。權重集中於此，PREREG 凍結至下輪校準
# （2026-10）；校準時只在此調 pts／cap，公式結構不動。
# 每成分＝命中數 × pts，各自封頂 cap，加總後 clamp 0-100。黃燈 cap 是關鍵：
# 黃燈再多也只計 18 分，多黃燈**不得單獨把指針頂到緊張/警戒**。
# 2026-10-06 拆分：警戒度只數「壓力面」（見 _signal_side）的訊號與 composite，
# 「熱度」（擁擠／過熱）另列 heat_level、不計分；否證指標（kill）整組移出計分、
# 另行呈現（kill_watch.json）。pts／cap 數值一個都沒動，只是不再計 kill 兩項。
ALERT_WEIGHTS = {
    "red_signal":       {"pts": 8.0,  "cap": 30.0},   # 紅燈 signal（重）
    "yellow_signal":    {"pts": 0.7,  "cap": 18.0},   # 黃燈 signal（輕＋硬封頂）
    "composite_red":    {"pts": 12.0, "cap": 36.0},   # composite fired 紅（重）
    "composite_yellow": {"pts": 6.0,  "cap": 18.0},   # composite fired 黃
    "composite_near":   {"pts": 6.0,  "cap": 15.0},   # near-fire（met==min_true−1，中）
    "escalated":        {"pts": 4.0,  "cap": 16.0},   # 今日升級狀態數
    "sustained":        {"pts": 2.0,  "cap": 12.0},   # 持續紅燈（days_active 高）
}
ALERT_SUSTAINED_DAYS = 5      # 紅燈 days_active ≥ 此值算「持續」
ALERT_BANDS = [               # (上界 exclusive, band, 中文標籤)；calm 0-20 … alert 80-100
    (20.0, "calm", "平靜"), (40.0, "watch", "留意"),
    (60.0, "warming", "升溫"), (80.0, "tense", "緊張"),
    (float("inf"), "alert", "警戒"),
]
# 2026-09-21 白話化：這些字串直接進頁面威脅指針與 email 一分鐘版，讀者不懂
# 「封頂計分」「差 1 個成員」「閾值」這類計分內部用語。只改顯示字，計分不變。
ALERT_DRIVER_LABELS = {
    "red_signal":       lambda n: f"{n} 條訊號亮紅燈",
    "yellow_signal":    lambda n: f"{n} 條訊號亮黃燈",
    "composite_red":    lambda n: f"{n} 組複合規則成立（紅）",
    "composite_yellow": lambda n: f"{n} 組複合規則成立（黃）",
    "composite_near":   lambda n: f"{n} 組複合規則只差一個條件就成立",
    # escalated 狀態含三種：sev_jump（黃→紅）、composite（併入成立規則）、
    # sustained（黃燈連 5 交易日且仍在峰值 8 成，黃→黃）。2026-09-18 的 9 條全是
    # sustained，寫「升級」會讓讀者以為變嚴重，故用涵蓋三種的說法。
    "escalated":        lambda n: f"{n} 條訊號今天確認還在持續或加重",
    "sustained":        lambda n: f"{n} 條紅燈已亮 {ALERT_SUSTAINED_DAYS} 天以上",
}


# ── zero-churn IO（協議抄 build_monitor.py）──────────────────────────────

def _serialize(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=True) + "\n"


def _strip_volatile(obj, keys):
    if isinstance(obj, dict):
        return {k: _strip_volatile(v, keys) for k, v in obj.items() if k not in keys}
    if isinstance(obj, list):
        return [_strip_volatile(v, keys) for v in obj]
    return obj


def load_json(path, default=None):
    if not os.path.exists(path):
        return default
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError):
        return default


def write_json_if_changed(path, obj, volatile=("generated_at",)) -> bool:
    vset = set(volatile)
    if os.path.exists(path):
        old = load_json(path)
        if old is not None and _strip_volatile(old, vset) == _strip_volatile(obj, vset):
            return False
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(_serialize(obj))
    return True


def _load(rel, default=None):
    return load_json(os.path.join(DOCS, rel), default)


# ── 小工具 ─────────────────────────────────────────────────────────────

def _fmt(x):
    return f"{x:.1f}".rstrip("0").rstrip(".")


def _slug(s):
    out = "".join(ch if ch.isalnum() else "-" for ch in str(s).lower())
    return re.sub(r"-+", "-", out).strip("-") or "x"


def quad(r, m):
    if r >= 100 and m >= 100:
        return "領先"
    if r >= 100 and m < 100:
        return "轉弱"
    if r < 100 and m >= 100:
        return "改善"
    return "落後"


def _mon_series(latest, cat, key):
    for c in latest.get("categories", []):
        if c.get("key") != cat:
            continue
        for it in c.get("items", []):
            if it.get("key") == key:
                return it
    return None


def _score(sev, magnitude):
    """0-15 連續分：紅燈基底 10、黃燈 5，加幅度（|z|／分位極端／天數），上限 +5。"""
    base = 10.0 if sev == "red" else 5.0
    return round(base + min(magnitude, 5.0), 2)


def _sig(key, source, cat, label, fact, sev, magnitude, context=""):
    return {"key": key, "source": source, "cat": cat, "label": label,
            "fact": fact, "sev": sev, "score_base": _score(sev, magnitude),
            "context": context}


def _dir_from_alert(rule, msg):
    """move 型訊號的方向；水位型（pctile）不帶 dir。"""
    if rule == "pctile":
        return None
    if "▲" in msg or "上漲" in msg or "新高" in msg:
        return "up"
    if "▼" in msg or "下跌" in msg or "新低" in msg:
        return "down"
    return None


# ── 源 1：monitor 異常（alerts.json 當日紅／黃燈，enrich 軌跡）───────────

def monitor_signals(latest, alerts, as_of):
    out = []
    for a in (alerts.get("days", {}) or {}).get(as_of, []):
        sev = a.get("sev", "yellow")
        cat, skey = a.get("cat", ""), a.get("key", "")
        it = _mon_series(latest, cat, skey)
        mag, ctx = 2.0, ""
        if it:
            if a.get("rule") == "move_z":
                mag = abs(it.get("z", 0) or 0)
            elif a.get("rule") == "pctile":
                mag = abs((it.get("pctile", 50) or 50) - 50) / 10.0
            if all(k in it for k in ("p60", "p20", "pctile")):
                ctx = f"分位 {_fmt(it['p60'])}→{_fmt(it['p20'])}→{_fmt(it['pctile'])}"
        d = _dir_from_alert(a.get("rule"), a.get("msg", ""))
        key = f"monitor:{cat}:{skey}" + (f":{d}" if d else "")
        out.append(_sig(key, "monitor", cat, (it or {}).get("label", skey),
                        a.get("msg", ""), sev, mag, ctx))
    return out


# ── 源 4：reversal（三點分位翻折，直讀 monitor latest.json）──────────────

def reversal_signals(latest):
    out = []
    for c in latest.get("categories", []):
        ckey = c.get("key", "")
        if ckey.startswith("_"):
            continue
        for it in c.get("items", []):
            if it.get("stale"):
                continue
            p60, p20, pc = it.get("p60"), it.get("p20"), it.get("pctile")
            if p60 is None or p20 is None or pc is None:
                continue
            if (p60 - p20 >= REVERSAL_FLIP_PCTL
                    and pc - p20 >= REVERSAL_FLIP_PCTL):
                d, shape = "up", "先落後回升（谷底翻折）"
                legs = min(p60 - p20, pc - p20)
            elif (p20 - p60 >= REVERSAL_FLIP_PCTL
                    and p20 - pc >= REVERSAL_FLIP_PCTL):
                d, shape = "down", "先升後回落（峰頂翻折）"
                legs = min(p20 - p60, p20 - pc)
            else:
                continue
            label = it.get("label", it.get("key", ""))
            traj = f"{_fmt(p60)}→{_fmt(p20)}→{_fmt(pc)}"
            out.append(_sig(
                f"reversal:{ckey}:{it.get('key')}:{d}", "reversal", ckey, label,
                (f"{label} 一年分位三點路徑 {traj}，{shape}，"
                 f"兩腿皆 ≥{_fmt(REVERSAL_FLIP_PCTL)} 分位點"),
                "yellow", legs / 10.0))
    return out


# ── 源 2：crowding（COT 極端＋主題擁擠＋ETF 動能極端）────────────────────

def crowding_signals(crowd):
    if not crowd:
        return []
    out = []
    asof = crowd.get("cot_as_of", "")
    for m in crowd.get("cot", []):
        p5 = m.get("pctile_5y", 50)
        if not (m.get("extreme") or p5 >= 90 or p5 <= 10):
            continue
        side = "偏多極端" if p5 >= 90 else "偏空極端"
        out.append(_sig(
            f"crowding:cot:{_slug(m['market'])}", "crowding", "cot",
            f"{m['market']} 投機部位",
            (f"{m['market']} COT {m.get('direction', '')}、5 年分位 {_fmt(p5)}"
             f"（{side}；淨 {m.get('net_pct_oi')}% OI）"),
            "yellow", abs(p5 - 50) / 10.0, f"COT as-of {asof}"))
    for e in crowd.get("etf", []):
        mp = e.get("momentum_pctile", 50)
        if mp is None or not (mp >= 95 or mp <= 5):
            continue
        out.append(_sig(
            f"crowding:etf:{e.get('ticker')}", "crowding", "etf",
            f"{e.get('label', e.get('ticker'))} 動能",
            (f"{e.get('label')}（{e.get('ticker')}）動能分位 {_fmt(mp)}"
             f"、偏離分位 {_fmt(e.get('deviation_pctile', 0) or 0)}"),
            "yellow", abs(mp - 50) / 10.0))
    # 主題名正規化（去空白／連字號、轉小寫）後合併同名主題，保留較高分者
    # （上游 "Advanced Packaging" 與 "AdvancedPackaging" 是同一主題；上游不動）
    merged = {}
    for t in crowd.get("themes", []):
        if not t.get("score"):
            continue
        nk = _norm_theme(t.get("name", ""))
        if nk not in merged or t["score"] > merged[nk]["score"]:
            merged[nk] = t
    themes = sorted(merged.values(), key=lambda t: -t["score"])[:3]
    for t in themes:
        if t["score"] < 70:
            continue
        out.append(_sig(
            f"crowding:theme:{_slug(t['name'])}", "crowding", "theme",
            f"主題擁擠：{t['name']}",
            f"{t['name']} 擁擠分 {_fmt(t['score'])}（五維綜合，排名第 {t.get('rank', '?')}）",
            "yellow", (t["score"] - 70) / 10.0))
    return out


# ── 象限翻轉偵測（cross_asset 與 us_sectors 共用；只換宇宙與訊號家族）────────

def _quadrant_signals(radar, universe_key, source, cat):
    """radar 某宇宙 120d 框架的象限翻轉訊號（RS-M 升破／跌破 100，已確認／接近中）。
    key＝{source}:{cat}:{ticker}:{dir}；cross_asset→(rotation,quadrant)、
    us_sectors→(sector,rotation)。偵測邏輯完全一致，僅換 universe。"""
    if not radar:
        return []
    uni = next((u for u in radar.get("universes", [])
                if u.get("key") == universe_key), None)
    if not uni:
        return []
    out = []
    for mem in uni.get("members", []):
        fr = mem.get("frames", {}).get("120")
        if not fr or not fr.get("trail"):
            continue
        trail = fr["trail"]
        n = len(trail)
        cross = None
        for i in range(n - 1, max(n - 1 - 8, 0), -1):
            if (trail[i - 1]["m"] >= 100) != (trail[i]["m"] >= 100):
                cross = i
                break
        if cross is None:
            continue
        held = n - cross
        m_now = trail[-1]["m"]
        disp = abs(m_now - 100.0)
        if disp < 0.15 and held < 2:
            continue
        q_before = quad(trail[cross - 1]["r"], trail[cross - 1]["m"])
        q_now = quad(trail[-1]["r"], m_now)
        confirmed = held >= 5 or (held >= 3 and disp >= 0.5)
        label = mem.get("label", mem.get("ticker", ""))
        tk = mem.get("ticker", "")
        short = SHORT.get(label, label)
        # sectors 標籤已含 ticker（如「XLK 科技」）→ 去重顯示；cross_asset 不含
        name = short[len(tk):].strip() if tk and short.startswith(tk) else short
        state = "已確認" if confirmed else "接近中"
        d = "up" if m_now >= 100 else "down"
        out.append(_sig(
            f"{source}:{cat}:{tk}:{d}", source, cat,
            f"{name} {tk} 動能".strip(),
            (f"{name} {tk} 象限 {q_before}→{q_now}"
             f"（RS-M {'升破' if d == 'up' else '跌破'} 100，{state}）").strip(),
            "yellow", (2.5 if confirmed else 1.0) + min(disp, 2.0),
            f"持穩 {held} 交易日、RS-M {m_now:.2f}"))
    return out


# ── 源 3：rotation（cross_asset 120d 象限翻轉）───────────────────────────

def rotation_signals(radar):
    return _quadrant_signals(radar, "cross_asset", "rotation", "quadrant")


# ── 源 5：regime（週更、事件型：對 source_snapshots 比差）─────────────────

def regime_signals(regime, snap):
    """回傳 (signals, new_snap)。首次僅 seed baseline 不出訊號；
    generated_at 未變（同一期資料）不重比。"""
    if not regime:
        return [], snap
    gen = regime.get("generated_at", "")
    pos = (regime.get("composite") or {}).get("pos_0to1")
    axes = {a["key"]: {"pill": a.get("pill", ""), "name": a.get("name", a["key"])}
            for a in regime.get("axes", []) if a.get("key")}
    new_snap = {"generated_at": gen, "composite_pos": pos,
                "axes": {k: v["pill"] for k, v in axes.items()}}
    if not snap or snap.get("generated_at") == gen:
        return [], (snap or new_snap)
    out = []
    prev_pos = snap.get("composite_pos")
    if pos is not None and prev_pos is not None:
        delta = pos - prev_pos
        if abs(delta) >= REGIME_COMPOSITE_MOVE:
            out.append(_sig(
                "regime:composite", "regime", "composite", "regime 綜合位置",
                (f"大類資產 regime 綜合位置由 {prev_pos:.2f} 移至 {pos:.2f}"
                 f"（0-1 尺度，Δ{delta:+.2f}，門檻 0.15）"),
                "yellow", abs(delta) * 10.0,
                f"regime 快照 {snap.get('generated_at', '')[:10]}→{gen[:10]}"))
    for k, a in axes.items():
        old_pill = (snap.get("axes") or {}).get(k)
        if old_pill is not None and old_pill != a["pill"]:
            out.append(_sig(
                f"regime:axis:{k}", "regime", "axis", f"regime 軸：{a['name']}",
                f"regime「{a['name']}」軸讀值由「{old_pill}」變為「{a['pill']}」",
                "yellow", 2.0,
                f"regime 快照 {snap.get('generated_at', '')[:10]}→{gen[:10]}"))
    return out, new_snap


# ── 源 6：macro_clock（月頻、事件型）─────────────────────────────────────

def macro_clock_signals(clock, snap):
    """回傳 (signals, new_snap)。象限遷移→黃；遷入滯脹→紅（fact 附歷史條件
    事實，不加判斷）。首次僅 seed。"""
    if not clock:
        return [], snap
    asof = clock.get("as_of", "")
    q = clock.get("quadrant", "")
    new_snap = {"as_of": asof, "quadrant": q}
    if not snap or snap.get("as_of") == asof:
        return [], (snap or new_snap)
    out = []
    prev_q = snap.get("quadrant")
    if q and prev_q and q != prev_q:
        sev = "red" if q == "滯脹" else "yellow"
        fact = (f"總經時鐘象限由「{prev_q}」移至「{q}」"
                f"（{snap.get('as_of')}→{asof}，z6 等權 G／I 動能）")
        if sev == "red":
            qa = clock.get("quadrant_asset", "")
            if qa:
                fact += f"；本期象限的歷史條件資產對應欄為「{qa}」（歷史統計，非預測）"
        out.append(_sig("macro_clock:quadrant", "macro_clock", "clock",
                        "總經時鐘象限", fact, sev,
                        3.0 if sev == "red" else 2.0, f"clock as-of {asof}"))
    return out, new_snap


# ── 源 7：variance（週更：逐 ticker 紅旗持續型＋fleet 叢集事件型）─────────

def variance_signals(var, snap):
    """回傳 (signals, new_snap)。
    逐 ticker：drift_pct < −15 且非白旗（currency_suspect＝幣別待確認，永不出
    訊號）→ 黃，持續型（每 tick 依現檔重評）。
    fleet：generated_at 變新時，對 snapshot 的紅旗名單比差，新增 ≥3 檔 → 紅
    （事件型，一次性）。"""
    if not var:
        return [], snap
    gen = var.get("generated_at", "")
    best = {}
    for r in var.get("rows", []):
        t, d = r.get("ticker"), r.get("drift_pct")
        if not t or d is None:
            continue
        if t not in best or d < best[t].get("drift_pct", 0):
            best[t] = r
    red = sorted(t for t, r in best.items()
                 if r["drift_pct"] < VARIANCE_DRIFT_RED
                 and not r.get("currency_suspect")
                 and not r.get("scale_suspect"))
    out = []
    for t in red:
        r = best[t]
        out.append(_sig(
            f"variance:ticker:{t}", "variance", "ticker", f"{t} 財測落差",
            (f"{t} {r.get('fy_label', '')} 共識 EPS 較 DD 基準漂移 "
             f"{r['drift_pct']:.1f}%（紅旗門檻 −15%）"),
            "yellow", (abs(r["drift_pct"]) - 15.0) / 5.0,
            f"variance {gen[:10]}"))
    if snap and snap.get("generated_at") == gen:
        return out, snap  # generated_at 未變：沿用舊 snapshot（含舊紅旗名單）
    if snap:
        fresh = sorted(set(red) - set(snap.get("redflag_tickers", [])))
        if len(fresh) >= VARIANCE_FLEET_MIN:
            out.append(_sig(
                "variance:fleet:redflags", "variance", "fleet",
                "財測落差紅旗叢集",
                (f"本期新增財測落差紅旗 {len(fresh)} 檔"
                 f"（{'、'.join(fresh)}），單期新增達 {VARIANCE_FLEET_MIN} 檔門檻"),
                "red", float(len(fresh)), f"variance {gen[:10]}"))
    return out, {"generated_at": gen, "redflag_tickers": red}


# ── 源 8：kill（ID／macro kill_metrics 機械對帳；Phase 6）─────────────────

def kill_signals(kw):
    """kill_watch.json 的 breached 條目 → 紅燈，鍵 kill:{doc_stem}:{idx}；
    near／green／unknown／stale_needs_reparse 皆不出訊號（只留頁面對帳表）。
    fact 附固定流程語式「建議以產業論點冷讀複審該 thesis」——這是
    流程動作、非買賣指令，維持描述器紀律。缺檔（kw 空）→ 回空、源 stale 由 staleness 標。"""
    if not kw:
        return []
    by_id = {it.get("id"): it for it in kw.get("items", [])}
    kw_asof = kw.get("as_of", "")
    out = []
    for rid in kw.get("breached", []):
        it = by_id.get(rid)
        if not it:
            continue
        parts = rid.split(":")            # kind:stem:idx
        if len(parts) < 3:
            continue
        stem, idx = parts[1], parts[2]
        theme = it.get("theme", "")
        metric = it.get("metric_text", "")
        cur, op, val = it.get("current"), it.get("op", ""), it.get("value")
        unit, doc = it.get("unit", ""), it.get("doc", "")
        thr = f"{op} {_fmt(val) if isinstance(val, (int, float)) else val}"
        if unit:
            thr += f" {unit}"
        cur_s = _fmt(cur) if isinstance(cur, (int, float)) else str(cur)
        fact = (f"{theme}｜{metric} 已越線：現值 {cur_s} vs 閾值 {thr}（源 {stem}）。"
                f"建議以產業論點冷讀複審該 thesis")
        mag = 3.0
        if isinstance(cur, (int, float)) and isinstance(val, (int, float)) and val != 0:
            mag = min(abs(cur - val) / abs(val) * 10.0, 5.0)
        out.append(_sig(
            f"kill:{stem}:{idx}", "kill", "kill_metric", f"{theme} 否證指標",
            fact, "red", mag, f"kill_watch {kw_asof}｜{doc}"))
    return out


# ── 源 9：sector（產業結構分歧：單日分歧＋叢集＋us_sectors 象限翻轉）────────

def _sector_universe(latest):
    """回傳 [(cat, item)] — monitor sectors 類全體 ＋ SECTOR_EXTRA（半導體 SOX
    代理）。呼叫端自行過濾 stale／缺 z。"""
    out = []
    for c in latest.get("categories", []):
        if c.get("key") != "sectors":
            continue
        for it in c.get("items", []):
            out.append(("sectors", it))
    for cat, key in SECTOR_EXTRA:
        it = _mon_series(latest, cat, key)
        if it is not None:
            out.append((cat, it))
    return out


def sector_signals(latest, radar):
    """回答「今天是誰在跌」：單一產業 z 極端而大盤持平（下跌／對稱向上分歧）、
    同日多產業下跌分歧叢集（≥2 黃／≥3 紅）、us_sectors 120d 象限翻轉。
    描述器：只陳述當日 z 對比事實，不判斷、不擇時。"""
    out = []
    sp = _mon_series(latest, "indices", "sp500")
    sp_z = sp.get("z") if sp and not sp.get("stale") else None
    down_hits = []          # 收集下跌分歧產業標籤（供叢集彙總）
    for cat, it in _sector_universe(latest):
        if it.get("stale"):
            continue
        z = it.get("z")
        if z is None:
            continue
        label = it.get("label", it.get("key", ""))
        key = it.get("key", "")
        ctx = f"當日 {it.get('chg', '')}".strip()
        if (z <= SECTOR_DIVERGE_Z and sp_z is not None
                and sp_z >= -SECTOR_MKT_FLAT_Z):
            # 規則 1（下跌分歧）：產業 z ≤ −2 且 S&P 500 z ≥ −1（大盤未同步走弱）
            down_hits.append(label)
            out.append(_sig(
                f"sector:diverge:{key}:down", "sector", "diverge", label,
                (f"{label} 單日 {z:+.1f}σ，同日 S&P 500 {sp_z:+.1f}σ"
                 f"——跌勢集中於單一產業"),
                "yellow", abs(z) - 2.0, ctx))
        elif (z >= SECTOR_UP_DIVERGE_Z and sp_z is not None
              and abs(sp_z) <= SECTOR_MKT_FLAT_Z):
            # 規則 1 對稱（向上分歧）：產業 z ≥ +2 且大盤平（描述過熱集中）
            out.append(_sig(
                f"sector:diverge:{key}:up", "sector", "diverge", label,
                (f"{label} 單日 {z:+.1f}σ，同日 S&P 500 {sp_z:+.1f}σ"
                 f"——漲勢集中於單一產業"),
                "yellow", z - 2.0, ctx))
    if len(down_hits) >= SECTOR_CLUSTER_MIN:
        # 規則 2：下跌分歧叢集（≥2 黃／≥3 紅）
        sev = "red" if len(down_hits) >= SECTOR_CLUSTER_RED else "yellow"
        out.append(_sig(
            "sector:cluster:down", "sector", "cluster", "產業分歧叢集",
            (f"{len(down_hits)} 個產業同日領跌而大盤持平"
             f"（{'、'.join(sorted(down_hits))}）——產業層壓力未反映於指數"),
            sev, float(len(down_hits))))
    # 規則 3：us_sectors 120d 象限翻轉（複用 cross_asset 偵測邏輯，換宇宙）
    out += _quadrant_signals(radar, "us_sectors", "sector", "rotation")
    return out


# ── staleness ──────────────────────────────────────────────────────────

def _month_end(ym):
    y, m = int(ym[:4]), int(ym[5:7])
    nxt = date(y + 1, 1, 1) if m == 12 else date(y, m + 1, 1)
    return (nxt - timedelta(days=1)).isoformat()


def source_staleness(as_of, sources):
    """回傳 stale source 名單。>頻率×2（日曆天）或缺檔 → stale。

    ⚠ 負 age（源日期晚於 ref）**不等於 stale**——改這裡前請先讀完本段。

    這與 build_monitor／build_monitor_internals 的「未來 bar」守衛語意相反，
    不要照套：那兩處的未來 bar ＝**錯資料**（拿明天的收盤價算今天的 z），必須
    排除；此處的 sources 是**姊妹 pipeline 的 as_of 標籤**，不是拿來計算的資料
    點——標籤超前只代表兩邊時鐘不同，資料本身仍是最新的。把它標 stale ＝對著
    最新鮮的資料喊過期。

    時鐘為什麼天生會分岔：ref ＝ monitor as_of ＝ min(sp500_last, today_et)
    （build_monitor），釘在**最後一根收盤**；而各源各有自己的時戳法——

      * rotation：取自己 cache 的最後交易日，可能比 monitor 早一天收到當日 bar
        → age = −1（實測常態，2026-07-14／07-15 皆是）。
      * variance：as_of 取 generated_at ＝**執行日戳**，且走台北 UTC+8；cron
        週六 02:00 UTC 跑而 ref 停在週五收盤 → age = −1（實測 2026-07-10）。
      * regime：同為執行日戳（UTC），cron 週日 12:00 UTC 跑而 ref 停在週五收盤
        → age = −2，**每週一常態**；長週末／耶誕週（週四收盤後接假日再接週末）
        可達 −3。

    macro_clock 是月頻源：as_of ＝ "YYYY-MM"，被 _month_end() **投影**成月底，
    而月底本來就可能落在 ref 之後（設計本意，不是資料損壞）。投影出來的日期不是
    觀測時戳，對它套時鐘偏移守衛是範疇錯誤，故月頻投影改用自己的上限
    （PROJECTED_FUTURE_TOL_DAYS，看月底領先量而非時鐘偏移）——**豁免有界**：
    無上限的豁免＝對這條源永久關掉損壞守衛，年份打錯（如 "2030-07"）將永遠
    抓不到。（現況其實觸不到：
    build_macro_clock 的增長軸序列 CFNAI／PAYEMS／UNRATE 都有出版時滯，
    axes.dropna() 會擋掉只有 T10YIE 有值的當月列，as_of 因此永遠取不到當月。此
    豁免是**結構保險**——上游哪天加了當月 nowcast 序列，當月就會整個月被誤判
    過期。）

    真正該抓、而 `age > thr` 永遠抓不到的，是**任何時鐘偏移都解釋不了的未來**
    （年月打錯／解析錯誤／資料損壞）——那才是資料完整性問題，門檻見
    SOURCE_FUTURE_TOL_DAYS。
    """
    stale = []
    ref = date.fromisoformat(as_of)
    for name, sdate in sources.items():
        thr = SOURCE_FRESH_DAYS[name]
        if not sdate:
            stale.append(name)
            continue
        d = sdate
        projected = False   # 月頻→月底＝投影日期，非觀測時戳（見 docstring）
        if name == "macro_clock" and len(sdate) == 7:  # YYYY-MM → 月底
            d = _month_end(sdate)
            projected = True
        try:
            age = (ref - date.fromisoformat(d[:10])).days
        except ValueError:
            stale.append(name)
            continue
        # 未來容忍度：觀測時戳看時鐘偏移（≤3 天），月頻投影看月底領先量（≤31 天）。
        tol = PROJECTED_FUTURE_TOL_DAYS if projected else SOURCE_FUTURE_TOL_DAYS
        if age > thr:
            stale.append(name)
        elif age < -tol:
            # 超出該源能解釋的未來 → 資料完整性問題（非過期，但同樣不可信）
            stale.append(name)
    return sorted(stale)


# ── 主流程 ─────────────────────────────────────────────────────────────

def collect_met(latest, alerts, crowd, radar, regime, clock, var, kw, snaps, as_of):
    """組本 tick 的 met 集合＋新 source_snapshots（僅真推進時由呼叫端寫回）。"""
    sigs = []
    sigs += monitor_signals(latest, alerts, as_of)
    sigs += reversal_signals(latest)
    sigs += crowding_signals(crowd)
    sigs += rotation_signals(radar)
    sigs += sector_signals(latest, radar)
    sigs += kill_signals(kw)
    rg, snap_regime = regime_signals(regime, snaps.get("regime"))
    mc, snap_clock = macro_clock_signals(clock, snaps.get("macro_clock"))
    va, snap_var = variance_signals(var, snaps.get("variance"))
    sigs += rg + mc + va
    met = {}
    for s in sigs:
        met[s["key"]] = {"sev": s["sev"], "score": s["score_base"],
                         "display": {k: s[k] for k in
                                     ("source", "cat", "label", "fact",
                                      "context", "score_base")}}
    new_snaps = dict(snaps)
    for name, sn in (("regime", snap_regime), ("macro_clock", snap_clock),
                     ("variance", snap_var)):
        if sn is not None:
            new_snaps[name] = sn
    return met, new_snaps


def render_signals(state):
    """由 state 導出 latest.json 的 signals[]（含 cooling 灰化條目）。"""
    esc_today = {t["key"] for t in state.get("transitions_today", [])
                 if t.get("to") == "escalated" and t.get("date") == state.get("as_of")}
    out = []
    for key, e in state.get("keys", {}).items():
        if key.startswith("composite:"):
            continue  # composite 鍵走狀態機做 lifecycle，但由 composites[] 呈現，不入 signals[]
        disp = e.get("display", {})
        members = e.get("composite_members", [])
        score = round(disp.get("score_base", 0.0)
                      + min(e.get("days_active", 0) * PERSIST_BONUS_PER_DAY,
                            PERSIST_BONUS_CAP)
                      + (COMPOSITE_BONUS if members else 0.0), 2)
        st = "escalated" if key in esc_today else e.get("state", "active")
        src = disp.get("source", key.split(":")[0])
        out.append({
            "key": key, "source": src,
            "cat": disp.get("cat", ""), "dim": signal_dim(src, disp.get("cat", ""))[0],
            "label": disp.get("label", key),
            "fact": disp.get("fact", ""), "sev": e.get("sev", "yellow"),
            "score": score, "context": disp.get("context", ""),
            "state": st, "first_seen": e.get("first_seen"),
            "last_seen": e.get("last_seen"),
            "days_active": e.get("days_active", 0),
            "escalations": e.get("escalations", []),
            "composite_members": members,
            "muted_until": (e.get("notify") or {}).get("mute_until"),
        })
    out.sort(key=lambda s: (-s["score"], s["key"]))
    return out


# ── Phase 3：複合規則層（規則評估在 detective_rules，本處只做狀態機接線）──

def _prospective_streak(state, key):
    """預估本 tick advance 後該 composite 鍵的 met_streak（與 advance 結果一致），
    供升級 (c) 需在 advance 前先知道是否 fire。"""
    e = (state.get("keys") or {}).get(key)
    if e is None:
        return 1                        # absent／revive → 首日算 1
    if e.get("state") == "cooling":
        return 1                        # 寬限內重滿足 → 重置為 1
    return int(e.get("met_streak", 0)) + 1


def inject_composites(met, rule_evals, state):
    """把 base_met 的 active 規則以 composite:R{n} 鍵注入 met（進同一狀態機）；
    fire 紅級時對其 series 型成員對應的當日 primitive 鍵標 composite_red，觸發升級 (c)。"""
    for ev in rule_evals:
        if ev["status"] != "active" or not ev["base_met"]:
            continue
        ckey = f"composite:{ev['id']}"
        csev = ev["sev"]
        cscore = 10.0 if csev == "red" else 5.0
        met[ckey] = {
            "sev": csev, "score": cscore,
            "display": {"source": "composite", "cat": ev["id"],
                        "label": ev["name"], "fact": ev["narrative"],
                        "context": f"成員 {ev['met_count']}/{ev['min_true']} 成立",
                        "score_base": cscore}}
        fired = _prospective_streak(state, ckey) >= ev["confirm_days"]
        if fired and csev == "red":
            for pref in ev["monitor_prefixes"]:
                for mk in list(met):
                    if mk.startswith("composite:"):
                        continue
                    if mk == pref or mk.startswith(pref + ":"):
                        met[mk]["composite_red"] = True


def fill_composite_members(state, rule_evals):
    """post-advance：把當日 fire 紅級 composite 的 id 回填至其 primitive 成員鍵的
    composite_members（供 +1.0 加成與呈現）。空則移除欄位以維持零 churn。"""
    keys = state.get("keys", {})
    linkage = {k: [] for k in keys}
    for ev in rule_evals:
        if ev["status"] != "active" or not ev["base_met"] or ev["sev"] != "red":
            continue
        e = keys.get(f"composite:{ev['id']}")
        if not e or e.get("met_streak", 0) < ev["confirm_days"]:
            continue                     # 未 fire（confirm 未滿）
        for pref in ev["monitor_prefixes"]:
            for k in keys:
                if k.startswith("composite:"):
                    continue
                if k == pref or k.startswith(pref + ":"):
                    linkage[k].append(ev["id"])
    for k, e in keys.items():
        mem = sorted(set(linkage.get(k, [])))
        if mem:
            e["composite_members"] = mem
        else:
            e.pop("composite_members", None)


def build_composites_output(rule_evals, state, as_of):
    """由規則評估＋狀態機導出 latest.json 的 composites[]（每次 build 都重算）。"""
    log = state.get("as_of_log", [])
    keys = state.get("keys", {})
    out = []
    for ev in rule_evals:
        entry = keys.get(f"composite:{ev['id']}")
        fired, fired_since = False, None
        if ev["status"] == "active" and ev["base_met"] and entry:
            M, C = entry.get("met_streak", 0), ev["confirm_days"]
            if M >= C:
                fired = True
                idx = M - C + 1
                fired_since = (log[-idx] if 0 < idx <= len(log)
                               else entry.get("first_seen"))
        # proximity（0-1 排序鍵，非判斷閘）：fired→1.0、dormant→0、否則用規則評估值。
        prox = 1.0 if fired else (0.0 if ev["status"] != "active"
                                  else ev.get("proximity", 0.0))
        out.append({
            "id": ev["id"], "name": ev["name"], "status": ev["status"],
            "members": ev["members"], "met_count": ev["met_count"],
            "min_true": ev["min_true"], "fired": fired, "fired_since": fired_since,
            "sev": ev["sev"], "proximity": prox, "narrative": ev["narrative"]})
    return out


# ── 警戒度描述器（alert_level）─────────────────────────────────────────

def _alert_band(score):
    for hi, band, label in ALERT_BANDS:
        if score < hi:
            return band, label
    return "alert", "警戒"


# ── 訊號分面：壓力面（stress）／過熱面（heat）／其他（other）─────────────────
# 2026-10-06 拆分：舊警戒度把「市場漲太熱」（擁擠、動能、過熱）和「有東西在壞」
# 混成一個數字，58 個實盤日與過去 5 日 S&P 報酬相關 +0.37（市場漲、分數也漲）。
# 分面只看訊號「量的是什麼」，不看分完之後分數好不好看；拿不準的一律歸 other
# （仍列在 email、不計任何分數）。
_SIDE_RISK_ASSETS = frozenset({
    # 股市指數（monitor indices）
    "sp500", "ndx", "djia", "rut", "sox", "twii", "n225", "kospi", "hsi",
    "dax", "stoxx", "ftse", "vt", "eem",
    # 美股產業（monitor sectors）
    "xlk", "xlf", "xle", "xlv", "xli", "xly", "xlp", "xlu", "xlb", "xlre",
    "xlc", "xbi",
    # 股票籃子型因子 ETF：量的是一籃股票的價格，與產業 ETF 同類
    "mtum", "fngs", "arkk",
})
_SIDE_VOL_GAUGES = frozenset({"vix", "vix9d", "vvix", "move"})   # 波動壓力計（MOVE＝債券版 VIX）
_SIDE_FIN_GAUGES = frozenset({"stlfsi", "nfci", "sofr_iorb"})    # 金融壓力／資金壓力
_SIDE_CREDIT_SPREADS = frozenset({"hy_oas", "ig_oas", "ccc_oas"})  # 信用利差
_SIDE_CREDIT_PRICES = frozenset({"hyg", "bkln", "hyg_lqd"})      # 利差驅動的信用價格
_SIDE_STRESS_GAUGES = _SIDE_VOL_GAUGES | _SIDE_FIN_GAUGES | _SIDE_CREDIT_SPREADS
# 複合規則分面（detective_rules R1-R9）
STRESS_COMPOSITES = frozenset({"R1", "R2", "R3", "R4", "R5", "R8"})
HEAT_COMPOSITES = frozenset({"R6", "R7", "R9"})


def _monitor_kind(fact):
    """從 monitor 訊號的 fact 文字判斷規則種類與方向（key 的 :up/:down 會被
    同一 series 的不同規則共用，fact 才是該鍵最後一次寫入的規則）。
    回傳 (kind, dir)：kind ∈ curve_flip／vix_inv／credit_div／fg／lo52／lvl／
    streak／move／None。"""
    f = fact or ""
    if "利差正負翻轉" in f:
        return "curve_flip", None
    if "短天期比長天期貴" in f:
        return "vix_inv", None
    if "股市漲但信用市場不買單" in f:
        return "credit_div", None
    if "Fear & Greed" in f:
        return "fg", "fear" if "極端恐懼" in f else ("greed" if "極端貪婪" in f else None)
    if "觸及一年新低" in f:
        return "lo52", "down"
    # 水位型：現行寫「進入一年歷史高位前／落到一年歷史低位後」，早期快照寫
    # 「進入一年水位前／落到一年水位後」，兩種都要認
    if "進入一年" in f:
        return "lvl", "hi"
    if "落到一年" in f:
        return "lvl", "lo"
    if "連續" in f and "日上漲" in f:
        return "streak", "up"
    if "連續" in f and "日下跌" in f:
        return "streak", "down"
    if "漲幅" in f and ("單日" in f or "單期" in f):
        return "move", "up"
    if "跌幅" in f and ("單日" in f or "單期" in f):
        return "move", "down"
    return None, None


def _monitor_side(series, fact):
    kind, d = _monitor_kind(fact)
    risk = series in _SIDE_RISK_ASSETS
    if kind == "curve_flip":
        return "stress" if series == "t10y2y" else "other"
    if kind in ("vix_inv", "credit_div"):
        return "stress"
    if kind == "fg":
        return {"fear": "stress", "greed": "heat"}.get(d, "other")
    if kind == "lo52":
        return "stress" if risk else "other"
    if kind == "move":
        if risk:
            return "stress" if d == "down" else "heat"     # z ≤ −2 重挫／z ≥ +2 急漲
        if series in _SIDE_STRESS_GAUGES:
            return "stress" if d == "up" else "other"        # 壓力計急升；急降＝解壓，歸 other
        if series in _SIDE_CREDIT_PRICES:
            return "stress" if d == "down" else "other"
        return "other"
    if kind == "lvl":
        if d == "hi":
            if risk:
                return "heat"
            return "stress" if series in _SIDE_STRESS_GAUGES else "other"
        if d == "lo":
            if risk or series in _SIDE_CREDIT_PRICES:
                return "stress"
            return "heat" if series in _SIDE_STRESS_GAUGES else "other"   # 壓力計極低＝自滿
        return "other"
    if kind == "streak":
        return "heat" if (risk and d == "up") else "other"   # 連跌歸 other（見分類表）
    return "other"


def _signal_side(sig):
    """訊號分面：回傳 "stress"（有東西在壞）／"heat"（漲太熱、大家擠一邊）／
    "other"（只列示、不計分）。只看訊號量的是什麼。

    stress：風險資產（股指、產業）單日重挫（z ≤ −2）／一年新低／水位分位 ≤ 2；
      壓力計升高（VIX／VVIX／MOVE／VIX 期限倒掛、信用利差走寬、HYG／BKLN／HYG-LQD 走弱、
      股漲信用不買單、STLFSI／NFCI／SOFR−IORB）；10Y−2Y 翻轉；Fear & Greed ≤ 10；
      產業下跌分歧與叢集；總經時鐘移入滯脹。
    heat：所有 crowding（COT 極端、ETF 動能極端、主題擁擠）；風險資產水位分位 ≥ 98、
      連漲 ≥ 5 日、單日急漲；壓力計極低（自滿）；Fear & Greed ≥ 90；產業上漲分歧。
    other：商品／外匯／利率單日波動、reversal 三點翻折、rotation／產業象限翻轉、
      regime 轉換、variance（EPS 漂移）、kill 否證指標、連跌 streak、因子比值、
      加密資產、SKEW／實質利率／期限溢價／通膨預期／初領失業金，以及一切拿不準的。"""
    key = sig.get("key", "")
    parts = key.split(":")
    src = parts[0] if parts else ""
    fact = sig.get("fact", "")
    if src == "crowding":
        return "heat"
    if src == "sector":
        sub = parts[1] if len(parts) > 1 else ""
        if sub == "diverge":
            d = parts[-1]
            return "stress" if d == "down" else ("heat" if d == "up" else "other")
        if sub == "cluster":
            return "stress"
        return "other"                      # sector:rotation 象限翻轉
    if src == "macro_clock":
        return "stress" if "移至「滯脹」" in fact else "other"
    if src == "monitor" and len(parts) >= 3:
        return _monitor_side(parts[2], fact)
    return "other"                          # reversal／rotation／regime／variance／kill


def _norm_theme(name):
    return re.sub(r"[\s\-_]+", "", str(name).lower())


def _series_key(sig):
    """底層序列鍵：同一條序列在不同源／不同方向的訊號歸同一鍵（每面只算一次）。
    monitor／reversal／sector:diverge 同指一個 monitor series（如 hsi）；
    rotation:quadrant 與 sector:rotation 同指雷達 ticker（up／down 同一條）；
    crowding 主題名去空白連字號後比對（AdvancedPackaging＝Advanced Packaging）。"""
    key = sig.get("key", "")
    parts = key.split(":")
    src = parts[0] if parts else ""
    if src in ("monitor", "reversal") and len(parts) >= 3:
        return "m:" + parts[2].lower()
    if src == "sector" and len(parts) >= 3:
        if parts[1] == "diverge":
            return "m:" + parts[2].lower()
        if parts[1] == "rotation":
            return "q:" + parts[2].upper()
        return "sector:" + parts[1]
    if src == "rotation" and len(parts) >= 3:
        return "q:" + parts[2].upper()
    if src == "crowding" and len(parts) >= 3:
        if parts[1] == "theme":
            return "crowd:theme:" + _norm_theme(":".join(parts[2:]))
        return f"crowd:{parts[1]}:" + ":".join(parts[2:]).lower()
    return key


def _side_series(signals, side):
    """某一面的訊號依 _series_key 去重：回傳 {series_key: [成員 signal…]}。"""
    groups = {}
    for s in (signals or []):
        if _signal_side(s) == side:
            groups.setdefault(_series_key(s), []).append(s)
    return groups


def _series_rep(members):
    """同一序列取最嚴重、其次分數最高者代表。"""
    return max(members, key=lambda m: (m.get("sev") == "red",
                                       m.get("score") or 0,
                                       m.get("days_active") or 0))


def compute_heat_level(signals, composites, as_of):
    """熱度（heat_level）：「漲太熱、大家擠一邊」亮了幾盞。
    count＝過熱面（_signal_side == heat）不同底層序列的數目（去重同警戒度）；
    composites_fired＝已成立的過熱面複合規則（R6／R7／R9）。不計分、不加權；
    「平常大約幾盞」由讀取端用 alert_history 第 5 欄中位數算。"""
    groups = _side_series(signals, "heat")
    fired = sorted(c["id"] for c in (composites or [])
                   if c.get("fired") and c.get("id") in HEAT_COMPOSITES)
    return {"count": len(groups), "composites_fired": fired, "as_of": as_of}


def compute_alert_level(signals, composites, as_of):
    """警戒度 0-100 描述器（「有東西在壞」溫度計，非擇時訊號、非決策閘）.

    把警報網當前**壓力面**狀態聚合成單一總覽數字，餵頁面半圓威脅指針。純機械、
    確定性、冪等（同 state 重跑同分；signals 由 state 導出，故 replay 不變）。
    **是 describer 不是 signal**：不預測轉折時點、不給買賣指令、不改任何裁決；
    band_label 一律用環境溫度語言（平靜/留意/升溫/緊張/警戒），drivers 是事實
    陳述（「X 條紅燈」「N 項複合規則距觸發差 1 成員」）非建議。因此不登記
    rule_ledger（它不是 veto/gate/救援/hysteresis 這類判斷類閘）。

    2026-10-06 拆分（擁有者核可）：只數壓力面——_signal_side(sig)=="stress" 的
    訊號與 STRESS_COMPOSITES（R1-R5、R8）；過熱面（擁擠／動能／急漲）改由
    compute_heat_level 另列、不進分數；否證指標（kill）整組移出（另行呈現，
    不再計 kill_breached／kill_near）。每面每條底層序列只算一次（_series_key）。

    公式（權重集中於模組頂部 ALERT_WEIGHTS，PREREG 凍結至 2026-10 校準，
    pts／cap 與拆分前完全相同）：
      score = clamp_0_100( Σ min(命中數 × pts, cap) )，各成分：
        · red_signal      壓力面紅燈序列數（重）
        · yellow_signal   壓力面黃燈序列數（輕，**硬封頂 18**）
        · composite_red / composite_yellow  壓力面 composite fired（重／中）
        · composite_near  壓力面 near-fire＝met_count==min_true−1 且 active 未 fire
        · escalated       壓力面今日升級狀態數 ／ sustained  紅燈 days_active≥5
    band 對映：calm 0-20 / watch 20-40 / warming 40-60 / tense 60-80 /
    alert 80-100（下界含、上界不含）。缺欄的成分 fail-soft 給 0、不炸。

    舊校準錨（2026-07-14：1 紅 26 黃、kill 6 near、約 47 分）是拆分前公式的數字，
    已作廢；拆分後同日只剩壓力面成分，分數低得多，屬預期。
    """
    w = ALERT_WEIGHTS
    comps = {}                              # 成分名 -> (命中數, 加總分)

    def add(name, hits):
        pts = min(hits * w[name]["pts"], w[name]["cap"])
        comps[name] = (hits, round(pts, 2))
        return pts

    groups = _side_series(signals, "stress")
    n_red = n_yellow = n_esc = n_sustained = 0
    for members in groups.values():
        rep = _series_rep(members)
        if rep.get("sev") == "red":
            n_red += 1
        else:
            n_yellow += 1
        if any(m.get("state") == "escalated" for m in members):
            n_esc += 1
        if any(m.get("sev") == "red" and (m.get("days_active") or 0) >= ALERT_SUSTAINED_DAYS
               for m in members):
            n_sustained += 1

    c_red = c_yellow = c_near = 0
    for c in (composites or []):
        if c.get("id") not in STRESS_COMPOSITES:
            continue
        if c.get("fired"):
            if c.get("sev") == "red":
                c_red += 1
            else:
                c_yellow += 1
        elif (c.get("status") == "active" and (c.get("min_true") or 0) >= 1
              and c.get("met_count", 0) == (c.get("min_true") or 0) - 1):
            c_near += 1

    score = 0.0
    score += add("red_signal", n_red)
    score += add("yellow_signal", n_yellow)
    score += add("composite_red", c_red)
    score += add("composite_yellow", c_yellow)
    score += add("composite_near", c_near)
    score += add("escalated", n_esc)
    score += add("sustained", n_sustained)
    score_i = max(0, min(100, int(round(score))))

    band, label = _alert_band(score_i)

    drivers = [{"label": ALERT_DRIVER_LABELS[name](hits), "points": int(round(pts))}
               for name, (hits, pts) in comps.items() if hits > 0 and pts > 0]
    drivers.sort(key=lambda d: (-d["points"], d["label"]))

    return {"score": score_i, "band": band, "band_label": label,
            "drivers": drivers[:5], "as_of": as_of}


# ── 警戒度歷史趨勢（alert_history）───────────────────────────────────────

ALERT_HISTORY_SCHEMA = "detective-alert-history-v1"
ALERT_HISTORY_CAP = 400


def spx_close_now(latest):
    """從已載入的 monitor latest.json 取當日 S&P 500 收盤（sp500 series 的
    spark 末點——spark 是原始未格式化的價位序列，spark[-1] 即當日收盤，與
    'val' 格式化字串同源但保留 float 精度）。取不到（缺 series／缺 spark／
    非數值）一律回傳 None，不炸、不外推。"""
    it = _mon_series(latest, "indices", "sp500")
    if not it:
        return None
    spark = it.get("spark")
    if not isinstance(spark, list) or not spark:
        return None
    try:
        v = float(spark[-1])
    except (TypeError, ValueError):
        return None
    return round(v, 4) if v == v else None  # v==v 排除 NaN


def update_alert_history(as_of, alert_level, spx_close=None, heat_count=None):
    """把當日 alert_level 壓成 [date, score, band, spx_close, heat_count] 累加進
    alert_history.json，供頁面威脅指針下方的歷史趨勢圖（含 SPY 疊圖對照）。

    第 4 元素 spx_close＝當日 S&P 500 收盤（float，取不到給 None/null，
    JSON 序列化為 null）。第 5 元素 heat_count＝當日熱度亮燈數（2026-10-06 拆分
    起，compute_heat_level.count）。**向後相容**：只增不改——讀取端用 p[1..3]，
    需容忍 len(point)==3／4 的舊點（缺的欄視為 null）。

    冪等規則（精確對齊 build_monitor.py 零 churn 協議）：
      · 檔不存在／schema 不符 → 視為空、建立新檔（今天首跑即 seed 第 1 點）
      · 末點 date == as_of → 覆寫末點（同日重跑／replay 產生相同內容
        → write_json_if_changed 判定零 churn，不寫入不觸發 commit）
      · 末點 date < as_of  → append 新點
      · 末點 date > as_of（不應發生，防倒退）→ 不動檔、只印 warning
      · points 封頂 ALERT_HISTORY_CAP（超過從頭裁掉，保留最近窗）

    只從落地當日起累積，刻意不回填過去——alert_level 公式（ALERT_WEIGHTS）
    是 2026-07 才定案，用現行公式重建歷史會產生假訊號，不誠實。

    回傳是否有寫入（供 main() 的 zero-churn 狀態列印）。"""
    path = os.path.join(DOCS, "detective", "data", "alert_history.json")
    hist = load_json(path)
    if not hist or hist.get("schema") != ALERT_HISTORY_SCHEMA:
        hist = {"schema": ALERT_HISTORY_SCHEMA, "points": []}
    points = list(hist.get("points") or [])
    point = [as_of, alert_level.get("score"), alert_level.get("band"), spx_close,
             heat_count]
    if points and points[-1][0] == as_of:
        points[-1] = point
    elif points and points[-1][0] > as_of:
        print(f"detective WARN: alert_history as_of regression "
              f"({as_of} < {points[-1][0]}) — history not updated")
        return False
    else:
        points.append(point)
    if len(points) > ALERT_HISTORY_CAP:
        points = points[-ALERT_HISTORY_CAP:]
    hist["schema"] = ALERT_HISTORY_SCHEMA
    hist["points"] = points
    return write_json_if_changed(path, hist, volatile=())


def main():
    latest = _load("monitor/data/latest.json", {})
    alerts = _load("monitor/data/alerts.json", {})
    internals = _load("monitor/data/internals.json", {})
    crowd = _load("crowding/data/latest.json", {})
    radar = _load("rotation/data/radar.json", {})
    regime = _load("regime/data/latest.json", {})
    clock = _load("macro/data/clock.json", {})
    var = _load("catalyst/variance.json", {})
    kw = _load("detective/data/kill_watch.json", {})

    state_path = os.path.join(DOCS, "detective", "data", "state.json")
    state = load_json(state_path)
    if not state or state.get("schema") != dstate.STATE_SCHEMA:
        state = dstate.empty_state()

    # tick 時鐘＝monitor as_of（日更主時鐘；fallback radar → 前次 state）
    as_of = latest.get("as_of") or radar.get("as_of") or state.get("as_of")
    if not as_of:
        print("detective: no dated source available and no prior state — abort")
        return

    # 複合規則評估：純函數、確定性，tick／replay 皆算（供 composites[] 呈現）
    rule_sources = {"monitor": latest, "crowding": crowd,
                    "rotation": radar, "macro_clock": clock,
                    "internals": internals}
    rule_evals = drules.evaluate_rules(rule_sources)

    is_tick = as_of > (state.get("as_of") or "")
    if is_tick:
        snaps = state.get("source_snapshots", {})
        met, new_snaps = collect_met(latest, alerts, crowd, radar,
                                     regime, clock, var, kw, snaps, as_of)
        inject_composites(met, rule_evals, state)  # composite 鍵入狀態機＋升級 (c) 標記
        state = dstate.advance(state, met, as_of)
        state["source_snapshots"] = new_snaps  # 只在真推進時更新（replay 守則）
        fill_composite_members(state, rule_evals)  # 回填 primitive 成員 → +1.0 加成
    # replay（as_of 未推進）：state 與 source_snapshots 原樣沿用 → 冪等

    composites_out = build_composites_output(rule_evals, state, as_of)

    signals = render_signals(state)
    # dim 覆蓋回報（非 silent）：任何走 fallback 的 (source, cat) 印出待補對映
    dim_fallbacks = sorted({(s["source"], s["cat"]) for s in signals
                            if signal_dim(s["source"], s["cat"])[1]})
    if dim_fallbacks:
        print(f"detective WARN: dim fallback（{DIM_FALLBACK}）used for {dim_fallbacks}")
    sev_red = [s for s in signals if s["sev"] == "red"]
    by_state = {"new": 0, "active": 0, "escalated": 0, "cooling": 0}
    for s in signals:
        by_state[s["state"]] = by_state.get(s["state"], 0) + 1

    sources = {
        "monitor": latest.get("as_of"),
        "crowding": crowd.get("cot_as_of"),
        "rotation": radar.get("as_of"),
        "regime": (regime.get("generated_at") or "")[:10] or None,
        "macro_clock": clock.get("as_of"),
        "variance": (var.get("generated_at") or "")[:10] or None,
        "kill": kw.get("as_of"),
        "sector": latest.get("as_of"),   # as_of＝monitor as_of
    }
    stale = source_staleness(as_of, sources)
    gen = radar.get("generated_at") or latest.get("generated_at")

    alert_level = compute_alert_level(signals, composites_out, as_of)
    heat_level = compute_heat_level(signals, composites_out, as_of)
    spx_close = spx_close_now(latest)
    ch_history = update_alert_history(as_of, alert_level, spx_close,
                                      heat_level["count"])

    out = {
        "schema": "detective-v2",
        "as_of": as_of,
        "generated_at": gen,
        "alert_level": alert_level,
        "heat_level": heat_level,
        "counts": {"total": len(signals), "red": len(sev_red),
                   "yellow": len(signals) - len(sev_red),
                   "new": by_state["new"], "active": by_state["active"],
                   "escalated": by_state["escalated"],
                   "cooling": by_state["cooling"]},
        "signals": signals,
        "composites": composites_out,
        "sources": sources,
        "sources_stale": stale,
        # v1 鏡射欄位（現頁 as-of 列相容，附加不移除）
        "monitor_as_of": sources["monitor"],
        "crowding_as_of": sources["crowding"],
        "radar_as_of": sources["rotation"],
        # 值感知過期防呆：烘焙「所消費 monitor 快照的 generated_at」，前端比對 live
        # monitor 的 generated_at——as_of 相同但值被重生（如同日修正）時也能亮 banner
        # （2026-07-21 教訓：monitor 同日修正亞歐/換月假訊號後，detective baked 的
        # 污染值與現行 monitor as_of 日期相同，舊防呆只比 as_of 故無聲呈現污染）。
        "monitor_generated_at": latest.get("generated_at"),
        # 其餘源 as_of 鏡射（前端 asof-row 補顯，讓 kill/regime/variance 時效可見）
        "kill_as_of": sources["kill"],
        "regime_as_of": sources["regime"],
        "variance_as_of": sources["variance"],
    }

    latest_path = os.path.join(DOCS, "detective", "data", "latest.json")
    ch_latest = write_json_if_changed(latest_path, out)

    # ── alert digest：紅燈＋今日新增（state==new）＋今日升級，扣除 mute ──
    alert_items, notified = [], []
    for s in signals:
        is_new = s["state"] == "new"
        is_esc = s["state"] == "escalated"
        if not (s["sev"] == "red" or is_new or is_esc):
            continue
        mu = s.get("muted_until")
        if mu and mu >= as_of:
            continue        # mute 只擋即時信；訊號仍在 latest.json 日摘
        tag = "🔴" if s["sev"] == "red" else ("⤴" if is_esc else "🆕")
        line = f"{tag} {s['fact']}"
        if s["context"]:
            line += f"（{s['context']}）"
        alert_items.append((s["score"], line))
        notified.append(s["key"])
    alert_items.sort(key=lambda x: -x[0])

    if is_tick and notified:
        for k in notified:          # notify 帳：Phase 4 消費
            if k in state["keys"]:
                state["keys"][k]["notify"]["last_immediate"] = as_of
    state["generated_at"] = gen
    ch_state = write_json_if_changed(state_path, state)

    alert_file = os.path.join(ROOT, "detective_alert.txt")
    if alert_items:
        lines = [f"市場偵探 — {as_of}",
                 (f"紅燈 {len(sev_red)}、今日新增 {by_state['new']}、"
                  f"今日升級 {by_state['escalated']}、"
                  f"冷卻 {by_state['cooling']}、總訊號 {len(signals)}"), ""]
        lines += [ln for _, ln in alert_items]
        lines += ["", "— 描述器：只陳述事實，非擇時訊號。",
                  "詳見 https://research.investmquest.com/detective/"]
        with open(alert_file, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        print(f"detective: {len(signals)} signals ({by_state}), {len(sev_red)} red "
              f"— alert digest written ({len(alert_items)} items)")
    else:
        if os.path.exists(alert_file):
            os.remove(alert_file)
        print(f"detective: {len(signals)} signals ({by_state}), "
              f"{len(sev_red)} red — no alert")
    print(f"detective as_of={as_of} tick={'yes' if is_tick else 'no (replay)'} "
          f"stale={stale or '[]'}")
    print(f"latest.json: {'written' if ch_latest else 'zero-churn'} · "
          f"state.json: {'written' if ch_state else 'zero-churn'} · "
          f"alert_history.json: {'written' if ch_history else 'zero-churn'}")


if __name__ == "__main__":
    main()
