#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_market_state.py — 市況主控台合成層（docs/market/data/state.json，schema=market-state-v1）。

package E1（設計凍結稿 notes/site-internal/root/_market_cockpit_design_20260902.md §1）。

只讀不算：所有數字來自既有 latest.json／帳簿（knowledge/forecasts.jsonl、
knowledge/decisions.jsonl）／scorecard（docs/flowmap/data/scorecard.json），本檔
不引入新的統計判斷，只做欄位重組、單位換算與零 LLM 模板句。唯一例外是
`nowcast` 區塊（2026-09-02 orchestrator scope 追加）：重用 generate_tsmom_forecasts.py
／generate_vrp_forecasts.py／generate_rv_forecasts.py 的既有 pure function（12-1 訊號、
VRP、RV21 與其查表邏輯），把「今天的狀態對到歷史頻率」即時算一次、不落帳——與
帳上按月落的 forecast 命題是兩件事（帳簿為了樣本不重疊按月才產生一筆）。

零 LLM；Python 3.9-safe；缺檔不 crash（該區塊記 None／空，並寫進 gaps[]）。

CLI
---
  python scripts/build_market_state.py              讀預設路徑，寫 docs/market/data/state.json
  python scripts/build_market_state.py --monitor /nonexistent.json
                                                       單一輸入路徑覆寫（缺檔測試用，見下方
                                                       DEFAULT_PATHS 各鍵皆可用 --<key-with-dash> 覆寫）
  python scripts/build_market_state.py --out /tmp/state.json   覆寫輸出路徑（測試用，避免污染正式檔）
"""
from __future__ import annotations

import argparse
import calendar
import html
import importlib.util
import json
import os
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")
DATA = os.path.join(ROOT, "data")
KNOWLEDGE = os.path.join(ROOT, "knowledge")
SCRIPTS_DIR = os.path.join(ROOT, "scripts")

SCHEMA = "market-state-v1"
V13_CUTOFF = date(2026, 6, 22)
VERDICTS = ("進場", "觀望", "迴避")

DEFAULT_PATHS = {
    "monitor": os.path.join(DOCS, "monitor", "data", "latest.json"),
    "monitor_score_history": os.path.join(DOCS, "monitor", "data", "score_history.json"),
    "internals": os.path.join(DOCS, "monitor", "data", "internals.json"),
    "macro_calendar": os.path.join(DOCS, "monitor", "data", "macro_calendar.json"),
    "read": os.path.join(DOCS, "market", "data", "read.json"),
    # 2026-09-13：接入獨立官方來源及已回補歷史，不受既有 monitor 欄位限制。
    "source_evidence": os.path.join(DATA, "market_sources", "latest.json"),
    "detective": os.path.join(DOCS, "detective", "data", "latest.json"),
    "flowmap": os.path.join(DOCS, "flowmap", "data", "latest.json"),
    "flowmap_prices": os.path.join(DATA, "flowmap_prices.json"),
    "statlab": os.path.join(DOCS, "statlab", "data", "latest.json"),
    "intel_dir": os.path.join(DOCS, "intel", "data"),
    "regime": os.path.join(DOCS, "regime", "data", "latest.json"),
    "macro_clock": os.path.join(DOCS, "macro", "data", "clock.json"),
    "six_state": os.path.join(DOCS, "six-state", "state.json"),
    "long_track": os.path.join(DOCS, "long-track-w52-adaptive", "state.json"),
    "crowding": os.path.join(DOCS, "crowding", "data", "latest.json"),
    "forecasts": os.path.join(KNOWLEDGE, "forecasts.jsonl"),
    "decisions": os.path.join(KNOWLEDGE, "decisions.jsonl"),
    "exposure_track": os.path.join(DOCS, "market", "data", "exposure_track.json"),
    "kelly_track": os.path.join(DOCS, "market", "data", "kelly_track.json"),
    "scorecard": os.path.join(DOCS, "flowmap", "data", "scorecard.json"),
    # 2026-10-27：home_card 用（選填，缺檔不記 gap，對應區塊記為 None／略過）
    "home_pulse": os.path.join(DOCS, "home", "pulse.json"),
    "status_snapshot": os.path.join(DOCS, "intel", "data", "status_snapshot.json"),
    "risk_gauge": os.path.join(DOCS, "cache", "risk_gauge.json"),
    "rv_base_rates": os.path.join(DATA, "rv_base_rates.json"),
    "trend_track_prices": os.path.join(DATA, "trend_track_prices.json"),
    "tsmom_base_rates": os.path.join(DATA, "tsmom_base_rates.json"),
    "statlab_prices": os.path.join(DATA, "statlab_prices.json"),
    "vrp_base_rates": os.path.join(DATA, "vrp_base_rates.json"),
    "out": os.path.join(DOCS, "market", "data", "state.json"),
}

# ═══════════════════════════════════════════════════════════════════════════
# 共用小工具（讀檔／寫檔／格式化）
# ═══════════════════════════════════════════════════════════════════════════


def _load_json(path, gaps=None, label=None):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        if gaps is not None:
            gaps.append(f"{label or path}：讀取失敗（{exc}），該區塊記為空")
        return None


def _load_jsonl(path, gaps=None, label=None):
    try:
        with open(path, encoding="utf-8") as fh:
            rows = []
            for ln in fh:
                ln = ln.strip()
                if not ln:
                    continue
                try:
                    rows.append(json.loads(ln))
                except json.JSONDecodeError:
                    continue
            return rows
    except OSError as exc:
        if gaps is not None:
            gaps.append(f"{label or path}：讀取失敗（{exc}），該區塊記為空")
        return None


def _strip_volatile(obj, keys):
    if isinstance(obj, dict):
        return {k: _strip_volatile(v, keys) for k, v in obj.items() if k not in keys}
    if isinstance(obj, list):
        return [_strip_volatile(v, keys) for v in obj]
    return obj


def write_json_if_changed(path, obj, volatile=("generated_at",)):
    vset = set(volatile)
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as fh:
                old = json.load(fh)
        except (OSError, json.JSONDecodeError):
            old = None
        if old is not None and _strip_volatile(old, vset) == _strip_volatile(obj, vset):
            return False
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(obj, ensure_ascii=False, indent=1) + "\n")
    return True


def find_monitor_item(monitor_data, key):
    if not monitor_data:
        return None
    for cat in monitor_data.get("categories", []) or []:
        for it in cat.get("items", []) or []:
            if it.get("key") == key:
                return it
    return None


def parse_num(val_str):
    """'3bps' -> 3.0；'2.63%' -> 2.63；'$79.10' -> 79.10。抓字串中第一個帶正負號的數字。"""
    if val_str is None:
        return None
    m = re.search(r"-?\d+\.?\d*", str(val_str).replace(",", ""))
    if not m:
        return None
    try:
        return float(m.group(0))
    except ValueError:
        return None


def fmt_num(x):
    """一般化去尾零：5.00->'5.0'；3.50->'3.5'；0.84 不變（無尾零可去）。"""
    s = f"{x:.2f}"
    if s.endswith("0"):
        s = s[:-1]
    return s


def unit_from_resolver(resolver):
    u = (resolver or {}).get("unit")
    if u == "%":
        return "pct"
    if u in ("bp", "bps", "bps_lvl"):
        return "bp"
    return "none"


def fmt_val(x, unit):
    if x is None:
        return None
    s = fmt_num(x)
    if unit == "pct":
        return s + "%"
    if unit == "bp":
        return s + "bp"
    return s


# ═══════════════════════════════════════════════════════════════════════════
# 新鮮度判定（§1 原稿：日更 >4 天／週更 >10 天／月頻 >45 天／regime >30 天 → stale；
# 2026-09-24 持有人同意週更改 >16、月頻改 >60，理由見 STALE_LIMIT 上方註解；
# ok/warn/stale 三態：warn 為 stale 門檻一半處的內插緩衝區，凍結稿只明文 stale
# 硬門檻，warn 界線為本檔補的合理內插，非凍結稿逐字規定，orchestrator 可調）
# ═══════════════════════════════════════════════════════════════════════════

# 2026-09-24 持有人同意改：週更、月頻加上來源本身的發布時滯。
#   週更：COT 週五才公布上週二的部位、週日排程才抓，健康時 as_of 落後 5～12 天；
#         原本 >7 warn、>10 stale 會讓正常的 regime／crowding 每週五、週六被判 stale。
#         改 >12 warn、>16 stale：漏跑一週，隔天就 warn、再四天 stale。
#   月頻：總經時鐘以月底起算，M 月資料要到 M+1 月中（CPI）才齊，下一個月的資料要到
#         M+2 月中，健康時落後 15～52 天；原本 >22.5 warn、>45 stale 每月後半都誤報。
#         改 >50 warn、>60 stale。日更、regime 不變。
# 2026-10-20 持有人同意改：日更改數美股交易日（扣週末與 NYSE 休市日），門檻數字不變。
#   原本數日曆天，週五的資料到週一就滿 3 天、被判 warn，每週一到週二傍晚都誤報
#   「資料停在上週五」（2026-10-05、10-12、10-19 三週實例）。健康時最多落後 2 個
#   交易日（週二傍晚以前手上是週五資料），漏跑一次隔天即 warn，靈敏度不變。
STALE_LIMIT = {"daily": 4, "weekly": 16, "monthly": 60, "regime": 30}
WARN_AFTER = {"weekly": 12, "monthly": 50}
CADENCE_LABEL = {"daily": "日更", "weekly": "週更", "monthly": "月頻", "regime": "不定期"}


def parse_date_loose(s):
    """'YYYY-MM-DD' -> date；'YYYY-MM'（如總經時鐘）-> 該月最後一天（月頻資料本就有
    正常發布遲滯，用月底而非月初判斷 staleness 較不會誤判正常滯後為停更）。"""
    if not s:
        return None
    parts = str(s).split("-")
    try:
        if len(parts) == 3:
            return date(int(parts[0]), int(parts[1]), int(parts[2]))
        if len(parts) == 2:
            y, m = int(parts[0]), int(parts[1])
            return date(y, m, calendar.monthrange(y, m)[1])
    except (ValueError, TypeError):
        return None
    return None


_NYSE_CAL = None


def _is_us_trading_day(d):
    """共用 generate_calendar_forecasts.py 逐日寫死的 NYSE 休市表（單一來源，不另抄）。
    表外年份或載入失敗時只扣週末。"""
    global _NYSE_CAL
    if _NYSE_CAL is None:
        try:
            spec = importlib.util.spec_from_file_location(
                "_mkt_state_calendar", os.path.join(SCRIPTS_DIR, "generate_calendar_forecasts.py"))
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            _NYSE_CAL = mod
        except Exception:
            _NYSE_CAL = False
    if d.weekday() >= 5:
        return False
    if _NYSE_CAL:
        t = _NYSE_CAL.is_trading_day(d)
        if t is not None:
            return t
    return True


def _trading_days_after(d, today):
    """(d, today] 之間的美股交易日數。"""
    n, x = 0, d + timedelta(days=1)
    while x <= today:
        if _is_us_trading_day(x):
            n += 1
        x += timedelta(days=1)
    return n


def classify_stale(as_of_str, today, cadence):
    """回傳 (stale: bool, status: 'ok'|'warn'|'stale')。日更數美股交易日，其餘數日曆天。"""
    limit = STALE_LIMIT.get(cadence, 4)
    d = parse_date_loose(as_of_str)
    if d is None:
        return True, "stale"
    if d > today:
        return True, "stale"
    # 2026-09-13：月頻來源常以該月 1 日標期別；鮮度從期末起算。
    if cadence == "monthly" and str(as_of_str).count("-") == 2:
        d = date(d.year, d.month, calendar.monthrange(d.year, d.month)[1])
    n = _trading_days_after(d, today) if cadence == "daily" else (today - d).days
    # 當月期別已發布但自然期末尚未到時，age 為 0；上方 raw date 檢查仍會
    # 阻擋真正的未來日期（2026-09-13）。
    n = max(0, n)
    if n > limit:
        return True, "stale"
    warn_after = WARN_AFTER.get(cadence, limit / 2.0)
    if n > warn_after:
        return False, "warn"
    return False, "ok"


def cadence_label(c):
    return CADENCE_LABEL.get(c, c)


def long_track_as_of(lt):
    """實單執行層真實 as_of（P2 稿 §0／§7(a) 修法）：`data_date` 是週線 bar 標籤
    （本週五），會領先真正的資料日，讀者看到未來日期、stale 判定也因此晚判。
    改用 history_us[-1].date／history_tw[-1].date 兩市場最後一筆真實交易日取
    max，environment 磚與 freshness 列一致採用本函式。"""
    lt = lt or {}
    hist_us = lt.get("history_us") or []
    hist_tw = lt.get("history_tw") or []
    us_last = hist_us[-1].get("date") if hist_us else None
    tw_last = hist_tw[-1].get("date") if hist_tw else None
    real_dates = [d for d in (us_last, tw_last) if d]
    return max(real_dates) if real_dates else None


# ═══════════════════════════════════════════════════════════════════════════
# band／tone 詞彙（沿用 docs/monitor/index.html 既有 BAND_LABELS 中文對照，
# score_history.json 的 bands 門檻）
# ═══════════════════════════════════════════════════════════════════════════

BAND_ORDER = ["calm", "normal", "warming", "tense", "extreme"]
BAND_LABELS_ZH = {"calm": "平靜", "normal": "常態", "warming": "升溫", "tense": "緊張", "extreme": "極端"}
BAND_TONE = {"calm": "good", "normal": "good", "warming": "warn", "tense": "warn", "extreme": "crit"}
QUADRANT_TONE = {"復甦": "good", "過熱": "warn", "滯脹": "crit", "再通脹": "warn"}
FEAR_GREED_ZH = {
    "extreme fear": "極度恐懼", "fear": "恐懼", "neutral": "中性",
    "greed": "貪婪", "extreme greed": "極度貪婪",
}


def classify_band(value, bands):
    if value is None or not bands:
        return None
    for k in BAND_ORDER:
        rng = bands.get(k)
        if not rng:
            continue
        lo, hi = rng
        if k == "extreme":
            if value >= lo:
                return k
        elif lo <= value < hi:
            return k
    return BAND_ORDER[-1]


def fg_rating_zh(rating):
    if not rating:
        return ""
    return FEAR_GREED_ZH.get(str(rating).strip().lower(), str(rating))


# ═══════════════════════════════════════════════════════════════════════════
# environment：五磚
# ═══════════════════════════════════════════════════════════════════════════


def build_environment(regime_data, macro_clock_data, detective_data, monitor_data,
                       score_history_data, long_track_data, today, gaps):
    tiles = []
    bands = (score_history_data or {}).get("bands")

    # 1) regime
    if regime_data is None:
        gaps.append("regime latest.json 缺檔，environment.regime 記為空")
    # 2026-09-13：環境卡呈現週度觀測，7 月定性評分不再冒充最新現況。
    regime_meta = (regime_data or {}).get("meta") or {}
    regime_as_of = regime_meta.get("data_as_of")
    stale, _st = classify_stale(regime_as_of, today, "weekly")
    tiles.append({
        "key": "regime", "label": "大類資產環境（regime）",
        "value": "跨資產週度觀測" if regime_as_of else "跨資產資料待更新",
        "sub": f"COT {regime_meta.get('cot_as_of') or '缺資料'} · 比率週線 {regime_meta.get('ratio_as_of') or '缺資料'} · 判讀見市場研究",
        "as_of": regime_as_of, "cadence": cadence_label("weekly"), "stale": stale, "tone": "neutral",
    })

    # 2) macro_clock
    if macro_clock_data is None:
        gaps.append("macro clock.json 缺檔，environment.macro_clock 記為空")
    mc = macro_clock_data or {}
    g, i = mc.get("growth_score"), mc.get("inflation_score")
    mc_as_of = mc.get("as_of")
    stale, _st = classify_stale(mc_as_of, today, "monthly")
    quadrant = mc.get("quadrant")
    tiles.append({
        "key": "macro_clock", "label": "總經時鐘",
        "value": quadrant,
        "sub": (f"成長 {g:+.2f} · 通膨 {i:+.2f}" if g is not None and i is not None else None),
        "as_of": mc_as_of, "cadence": cadence_label("monthly"), "stale": stale,
        "tone": QUADRANT_TONE.get(quadrant, "warn") if quadrant else "neutral",
    })

    # 3) detective
    if detective_data is None:
        gaps.append("detective latest.json 缺檔，environment.detective 記為空")
    al = (detective_data or {}).get("alert_level") or {}
    det_as_of = (detective_data or {}).get("as_of")
    stale, _st = classify_stale(det_as_of, today, "daily")
    counts = (detective_data or {}).get("counts") or {}
    tiles.append({
        "key": "detective", "label": "警戒度（detective）",
        "value": (f"{al.get('score')} · {al.get('band_label')}" if al.get("score") is not None else None),
        "sub": (f"{counts.get('yellow', '—')} 黃燈 · {counts.get('red', '—')} 紅燈 · "
                f"{counts.get('escalated', '—')} 條升級"),
        "as_of": det_as_of, "cadence": cadence_label("daily"), "stale": stale,
        "tone": BAND_TONE.get(al.get("band"), "neutral"),
    })

    # 4) monitor（跨資產壓力：score_history 最新 s + bands 分級；內部結構 int_s；F&G）
    if monitor_data is None or score_history_data is None:
        gaps.append("monitor latest.json 或 score_history.json 缺檔，environment.monitor 記為空")
    mon_as_of = (monitor_data or {}).get("as_of")
    stale, _st = classify_stale(mon_as_of, today, "daily")
    series = (score_history_data or {}).get("series") or []
    last = series[-1] if series else {}
    stress, int_s = last.get("s"), last.get("int_s")
    band = classify_band(stress, bands) if stress is not None else None
    fg = (monitor_data or {}).get("fear_greed") or {}
    tiles.append({
        "key": "monitor", "label": "跨資產壓力（monitor）",
        "value": (f"{stress:.1f} · {BAND_LABELS_ZH.get(band, '—')}" if stress is not None else None),
        "sub": (f"內部結構 {int_s} · 恐懼貪婪 {fg.get('score')} {fg_rating_zh(fg.get('rating'))}"
                if int_s is not None and fg.get("score") is not None else None),
        "as_of": mon_as_of, "cadence": cadence_label("daily"), "stale": stale,
        "tone": BAND_TONE.get(band, "neutral"),
    })

    # 5) system_cockpit（實單執行層／系統主控台，取代已退役的六態曝險燈）
    if long_track_data is None:
        gaps.append("long-track state.json 缺檔，environment.system_cockpit 記為空")
    lt = long_track_data or {}
    us, tw = lt.get("combined_exposure_us_pct"), lt.get("combined_exposure_tw_pct")
    tickers = lt.get("tickers") or {}
    exec_us = sum((v.get("executed_pct") or 0) for v in tickers.values() if v.get("market") == "美股")
    exec_tw = sum((v.get("executed_pct") or 0) for v in tickers.values() if v.get("market") == "台股")
    if (lt.get("tw_l2") or {}).get("applied"):      # 正二按 2 倍算進股票曝險
        exec_tw += lt["tw_l2"].get("exposure_pct") or 0
    lt_as_of = long_track_as_of(lt)
    data_date = lt.get("data_date")
    stale, _st = classify_stale(lt_as_of, today, "daily")
    tone = "good" if (us is not None and tw is not None and us >= 100 and tw >= 100) else "warn"
    tiles.append({
        "key": "system_cockpit", "label": "實單執行層（系統主控台）",
        "value": (f"美 {us:.1f}% · 台 {tw:.1f}%" if us is not None and tw is not None else "—"),
        "sub": (f"現持 美 {exec_us:.1f}%／台 {exec_tw:.1f}% · "
                + ("週線＋月線 Supertrend" if any(v.get("rule") == "st_live" for v in tickers.values())
                   else "52 週線動能 × 自適應波動率")
                + f" · 週線 bar {data_date}"
                if long_track_data is not None else None),
        "as_of": lt_as_of, "cadence": cadence_label("daily"),
        "stale": (True if long_track_data is None else stale),
        "tone": ("stale" if long_track_data is None else tone),
        "link": "/long-track/",
    })

    return tiles


# ═══════════════════════════════════════════════════════════════════════════
# council／council_summary
# ═══════════════════════════════════════════════════════════════════════════


def _ticker_of_claim(claim):
    """'...：SPY 收盤高於今日 767.05' -> 'SPY'。"""
    if not claim or "：" not in claim:
        return None
    tail = claim.split("：")[-1].strip()
    return tail.split(" ")[0] if tail else None


STOCK_LEVEL_SOURCES = ("dd-verdict", "sop-funnel", "grp-seat", "picks-baofa", "tenbagger",
                       "own-board", "picks-late", "mech-nodd")  # 個股層命題：進 stock_pulse.lists，不進議會圖

def _council_label(r):
    """議會圖用的短標籤（白話、≤ 22 字）；claim 全文仍保留在 claim 欄供 tooltip。"""
    t = r.get("claim_template") or ""
    series = ((r.get("resolver") or {}).get("series") or "")
    tk = series.split(":", 1)[1] if ":" in series else ""
    claim = r.get("claim") or ""
    if t == "rv21_higher_21d":
        return "波動率一個月後更高"
    if t == "rv21_touch_plus5_21d":
        return "波動率一個月內暴增 5 點"
    if t == "cot_reversal_20d":
        return f"{tk} 一個月後更高（COT 極端反轉）" if "上漲" in claim or "高於" in claim else f"{tk} 一個月後更低（COT 極端反轉）"
    if t == "tsmom_up_21d":
        return f"{tk} 一個月後更高（趨勢）"
    if t == "vrp_spy_up_21d":
        return "SPY 一個月後更高（波動溢酬）"
    if t == "vrp_spy_up_63d":
        return "SPY 三個月後更高（波動溢酬）"
    if t == "credit_spy_up_21d":
        return "SPY 一個月後更高（信用領先）"
    if t == "credit_spy_up_63d":
        return "SPY 三個月後更高（信用領先）"
    if t == "breadth_spy_up_21d":
        return "SPY 一個月後更高（市場廣度）"
    if t == "breadth_spy_up_63d":
        return "SPY 三個月後更高（市場廣度）"
    if t == "tom_spy_up_4d":
        return "SPY 月末窗更高（日曆效應）"
    if t == "preholiday_spy_up_1d":
        return "SPY 假日前更高（日曆效應）"
    if t == "vixts_recover_21d":
        return "VIX 曲線 21 日內回正"
    if t == "spy_up_63d_after_onset":
        return "SPY 倒掛後三個月更高"
    if t == "macro_threshold":
        c = re.sub(r"^\d{4}-\d{2}-\d{2} 前：", "", claim).replace(" 週線收盤", "").replace("站上/突破", "站上").replace("跌破/收斂", "跌破")
        return c[:24]
    c = re.sub(r"^\d{4}-\d{2}-\d{2} 前[（(][^）)]*[）)]：", "", claim)
    c = re.sub(r"^\d{4}-\d{2}-\d{2} 前：", "", c)
    return c[:22] + ("…" if len(c) > 22 else "")

def build_council(forecasts_rows):
    if forecasts_rows is None:
        return [], {
            "spy_up_21d": {"p": None, "p_clim": None, "n_sources": 0},
            "spy_up_63d": {"p": None, "p_clim": None, "n_sources": 0},
            "vol_up_21d": {"p": None, "p_clim": None, "n_sources": 0},
            "vol_spike_21d": {"p": None, "p_clim": None, "n_sources": 0},
        }

    council_rows = [r for r in forecasts_rows
                     if r.get("status") == "open"
                     and r.get("source") not in ("sentinel-noise", "dd-verdict")
                    and r.get("source") not in STOCK_LEVEL_SOURCES]

    council = [{
        "id": r.get("id"), "source": r.get("source"), "template": r.get("claim_template"),
        "claim": r.get("claim"), "label": _council_label(r), "p": r.get("p"), "p_clim": r.get("p_clim"),
        "resolve_by": r.get("resolve_by"),
    } for r in council_rows]

    groups = {
        "spy_up_21d": (
            [r for r in council_rows if r.get("source") == "tsmom"
             and r.get("claim_template") == "tsmom_up_21d" and _ticker_of_claim(r.get("claim")) == "SPY"]
            + [r for r in council_rows if r.get("source") == "vrp"
               and r.get("claim_template") == "vrp_spy_up_21d"]
            + [r for r in council_rows if r.get("source") == "credit-lead"
               and r.get("claim_template") == "credit_spy_up_21d"]
            + [r for r in council_rows if r.get("source") == "breadth"
               and r.get("claim_template") == "breadth_spy_up_21d"]
        ),
        "spy_up_63d": (
            [r for r in council_rows if r.get("source") == "vrp"
             and r.get("claim_template") == "vrp_spy_up_63d"]
            + [r for r in council_rows if r.get("source") == "credit-lead"
               and r.get("claim_template") == "credit_spy_up_63d"]
            + [r for r in council_rows if r.get("source") == "breadth"
               and r.get("claim_template") == "breadth_spy_up_63d"]
        ),
        "vol_up_21d": [r for r in council_rows if r.get("source") == "rv-model"
                       and r.get("claim_template") == "rv21_higher_21d"],
        "vol_spike_21d": [r for r in council_rows if r.get("source") == "rv-model"
                          and r.get("claim_template") == "rv21_touch_plus5_21d"],
    }

    summary = {}
    for key, rows in groups.items():
        ps = [r["p"] for r in rows if r.get("p") is not None]
        clims = [r["p_clim"] for r in rows if r.get("p_clim") is not None]
        summary[key] = {
            "p": round(sum(ps) / len(ps), 4) if ps else None,
            "p_clim": round(sum(clims) / len(clims), 4) if clims else None,
            "n_sources": len(rows),
        }
    return council, summary


# ═══════════════════════════════════════════════════════════════════════════
# flows（cta／vol_control／lev_etf／month_end／buyback）
# ═══════════════════════════════════════════════════════════════════════════


def _price_last(prices_data, ticker):
    if not prices_data:
        return None
    series = (prices_data.get("series") or {}).get(ticker)
    if not series:
        return None
    return series[-1][1]


def build_flows(flowmap_data, prices_data, gaps):
    flows = {"cta": [], "vol_control": None, "lev_etf": None, "month_end": None, "buyback": None}
    if flowmap_data is None:
        gaps.append("flowmap latest.json 缺檔，flows 區塊全空")
        return flows
    if prices_data is None:
        gaps.append("data/flowmap_prices.json 缺檔，flows.cta 現價無法取得，cta 區塊全空")

    for m in flowmap_data.get("cta", []) or []:
        proxy = m.get("proxy")
        px = _price_last(prices_data, proxy)
        if px is None:
            gaps.append(f"flows.cta：找不到 {proxy} 現價，{m.get('market')} 該筆略過")
            continue
        levels = []
        for w in m.get("windows", []) or []:
            level = w.get("flip_level")
            if level is None:
                continue
            # sign convention：level 低於現價 → 負（下方壓力），高於現價 → 正
            # （與 docs/market/index.html renderLadder 的 client-side fallback
            #  公式 (l.level/m.px-1)*100 逐字一致，非 flowmap 自身 dist_pct 的正負號）
            levels.append({"w": w.get("len"), "level": level,
                            "dist_pct": round((level / px - 1.0) * 100, 2)})
        flows["cta"].append({
            "market": m.get("market"), "proxy": proxy, "px": px,
            "composite": m.get("composite_signal"),
            "levels": levels,
            "full_flip_flow_bn": m.get("est_flow_on_full_flip_usd_bn"),
        })

    vc = flowmap_data.get("vol_control")
    if vc:
        flows["vol_control"] = {
            "exposure_pct": vc.get("implied_exposure_pct"),
            "rv_1m": vc.get("rv_1m"), "rv_3m": vc.get("rv_3m"),
            "ladder": vc.get("ladder") or [],
        }
    else:
        gaps.append("flowmap.vol_control 缺檔")

    lev = flowmap_data.get("lev_etf")
    if lev and lev.get("complexes"):
        shock = {}
        for c in lev["complexes"]:
            row = next((s for s in c.get("shock_table", []) or [] if s.get("shock_pct") == -2), None)
            shock[c.get("complex")] = row.get("flow_usd_bn") if row else None
        flows["lev_etf"] = {"shock_minus2_bn": shock}
    else:
        gaps.append("flowmap.lev_etf 缺檔或無 complexes")

    me = flowmap_data.get("month_end")
    if me:
        bucket_zh = (me.get("magnitude_bucket") or {}).get("label")
        bucket_map = {"小": "low", "中": "mid", "大": "high"}
        flows["month_end"] = {
            "in_window": me.get("in_window"), "direction": me.get("direction"),
            "bucket": bucket_map.get(bucket_zh, bucket_zh),
        }
    else:
        gaps.append("flowmap.month_end 缺檔")

    bb = flowmap_data.get("buyback")
    if bb:
        flows["buyback"] = {"peak_week": bb.get("peak_week")}
    else:
        gaps.append("flowmap.buyback 缺檔")

    return flows


# ═══════════════════════════════════════════════════════════════════════════
# fuses（intel flags[] ⋈ macro-falsifier 帳簿本尊）
# ═══════════════════════════════════════════════════════════════════════════

MACRO_THEME_RE = re.compile(r"MACRO_([A-Za-z0-9]+)_")


def _extract_theme(source_ref):
    m = MACRO_THEME_RE.search(source_ref or "")
    return m.group(1) if m else None


def _extract_segments(source_ref):
    parts = (source_ref or "").split("｜")
    return parts[1:] if len(parts) > 1 else []


def _derive_link(source_ref):
    first = (source_ref or "").split("｜")[0]
    if "docs/" in first:
        return "/" + first.split("docs/", 1)[1]
    return None


def _infer_unit_from_text(text_zh):
    tail = (text_zh or "").split("門檻", 1)[-1]
    return "pct" if "%" in tail else "none"


FLAG_METRIC_REF = {"DXY／美元 COT": "monitor:dxy"}  # 2026-09-13：門檻明確落在 DXY level。


def build_fuses(intel_data, forecasts_rows, monitor_data, gaps, evidence_quotes=None):
    ledger_rows = [dict(r) for r in (forecasts_rows or [])
                    if r.get("source") == "macro-falsifier" and r.get("status") == "open"]
    for r in ledger_rows:
        r["_theme"] = _extract_theme(r.get("source_ref"))
        r["_segments"] = _extract_segments(r.get("source_ref"))
        # kill_watch 來源的 macro-falsifier 列 source_ref 格式不同：改由 episode_id「macro:{theme}:{metric}」取 theme／metric，
        # 才能與 intel 雷達 flags 併成同一列（2026-09-02 整合補訂）
        ep = r.get("episode_id") or ""
        if ep.startswith("macro:") and ep.count(":") >= 2:
            _, th, met = ep.split(":", 2)
            r["_theme"] = th
            r["_segments"] = [met]  # episode_id 為權威（harvest_macro／harvest_kill_watch 同格式）

    fuses = []
    matched_ids = set()
    flags = (intel_data or {}).get("flags") or []
    # 同一條證偽表文字若對應多個序列（如「10Y/30Y 殖利率」→ dgs10＋dgs30），顯示時附序列白話名以資區分
    _KEY_LABEL = {"dgs10": "美 10Y", "dgs30": "美 30Y", "hy_oas": "HY OAS", "tp10y": "期限溢價", "sofr_iorb": "SOFR−IORB"}
    _metric_keys = {}
    for r in ledger_rows:
        k = ((r.get("resolver") or {}).get("series") or "").split(":", 1)[-1]
        for seg in r.get("_segments", []) or []:
            _metric_keys.setdefault((r.get("_theme"), seg), set()).add(k)
    def _disambig(theme, metric, key):
        keys = _metric_keys.get((theme, metric), set())
        if len(keys) > 1 and key:
            return f"{metric}（{_KEY_LABEL.get(key, key)}）"
        return metric
    for flag in flags:
        theme, metric = flag.get("theme"), flag.get("metric")
        candidates = [r for r in ledger_rows if r.get("_theme") == theme and metric in r.get("_segments", [])]
        if candidates:
            if len(candidates) > 1:
                candidates.sort(key=lambda r: abs((r.get("resolver") or {}).get("value", 0)
                                                    - (flag.get("threshold") or 0)))
            row = candidates[0]
            matched_ids.add(row.get("id"))
            unit = unit_from_resolver(row.get("resolver"))
            p, resolve_by = row.get("p"), row.get("resolve_by")
            key = ((row.get("resolver") or {}).get("series") or "").split(":", 1)[-1]
            metric = _disambig(theme, metric, key)
            # 2026-09-13：intel flag 是歷史快照；已能映射帳簿 resolver 時，以同一
            # monitor ref 的最新值／日期重算距離，並保留 flag 原值供稽核。
            ref = (row.get("resolver") or {}).get("series") or f"monitor:{key}"
            quote = (evidence_quotes or {}).get(ref)
            item = find_monitor_item(monitor_data, key)
            current = quote.get("num") if quote else (parse_num(item.get("val")) if item else None)
            threshold = (row.get("resolver") or {}).get("value")
            if current is not None and threshold is not None:
                now_value = current
                distance = round(abs(threshold - current) / abs(current) * 100, 1) if current else None
                current_as_of = quote.get("as_of") if quote else item.get("date")
                current_source = ref
            else:
                now_value = flag.get("value")
                distance = flag.get("distance_pct")
                current_as_of = flag.get("as_of") or (intel_data or {}).get("date")
                current_source = "intel_snapshot"
                gaps.append(f"fuses：{theme}／{metric} 無 monitor 現值，沿用 intel 舊來源日 {current_as_of or '未知'}")
        else:
            unit = _infer_unit_from_text(flag.get("text_zh"))
            p, resolve_by = None, None
            ref = FLAG_METRIC_REF.get(metric)
            quote = (evidence_quotes or {}).get(ref) if ref else None
            if quote and quote.get("num") is not None:
                now_value, threshold = quote["num"], flag.get("threshold")
                distance = (round(abs(threshold - now_value) / abs(now_value) * 100, 1)
                            if threshold is not None and now_value else None)
                current_as_of, current_source = quote.get("as_of"), ref
            else:
                now_value = flag.get("value")
                distance = flag.get("distance_pct")
                current_as_of = flag.get("as_of") or (intel_data or {}).get("date")
                current_source = "intel_snapshot"
        fuses.append({
            "theme": theme, "metric": metric,
            "now": fmt_val(now_value, unit),
            "threshold": fmt_val(threshold if candidates else flag.get("threshold"), unit),
            "dist_pct": distance,
            "p": p, "resolve_by": resolve_by, "link": flag.get("link"),
            "as_of": current_as_of, "source_id": current_source,
            "historical": {"value": flag.get("value"), "distance_pct": flag.get("distance_pct"),
                           "as_of": flag.get("as_of") or (intel_data or {}).get("date")},
            "distance_abs": (round(abs((threshold if candidates else flag.get("threshold")) - now_value) * 100, 1)
                             if unit == "pct" and now_value is not None and
                             (threshold if candidates else flag.get("threshold")) is not None else None),
            "change_unit": "bp" if unit == "pct" else unit,
        })
        if current_source == "monitor:tp10y":
            fuses[-1]["historical_metric"] = fuses[-1]["metric"]
            fuses[-1]["metric"] = "Kim–Wright 10Y term premium"

    for r in ledger_rows:
        if r.get("id") in matched_ids:
            continue
        resolver = r.get("resolver") or {}
        series = resolver.get("series", "")
        key = series.split(":", 1)[-1] if ":" in series else series
        item = find_monitor_item(monitor_data, key)
        if item is None:
            gaps.append(f"fuses：找不到 monitor 序列 {key}（{r.get('id')}），該筆略過")
            continue
        now_val = parse_num(item.get("val"))
        threshold_val = resolver.get("value")
        if now_val is None or threshold_val is None:
            gaps.append(f"fuses：{r.get('id')} 現值無法解析（{item.get('val')!r}），該筆略過")
            continue
        unit = unit_from_resolver(resolver)
        dist_pct = round(abs(threshold_val - now_val) / abs(now_val) * 100, 1) if now_val else None
        segs = r.get("_segments") or []
        metric_label = _disambig(r.get("_theme"), segs[0], key) if segs else r.get("_theme")
        historical_metric = metric_label if key == "tp10y" else None
        if key == "tp10y":
            metric_label = "Kim–Wright 10Y term premium"
        fuses.append({
            "theme": r.get("_theme"), "metric": metric_label,
            "now": fmt_val(now_val, unit), "threshold": fmt_val(threshold_val, unit),
            "dist_pct": dist_pct, "p": r.get("p"), "resolve_by": r.get("resolve_by"),
            "link": _derive_link(r.get("source_ref")),
            "as_of": item.get("date"), "source_id": f"monitor:{key}",
            "historical": None,
            "historical_metric": historical_metric,
            "distance_abs": (round(abs(threshold_val - now_val) * 100, 1)
                             if unit == "pct" else round(abs(threshold_val - now_val), 2)),
            "change_unit": "bp" if unit == "pct" else unit,
        })

    # 防護：前端圖表對 dist_pct 做 Math.max，缺值會讓整個 fuses 圖壞掉，寧可略過不留 null
    final = []
    for f in fuses:
        if f.get("dist_pct") is None and f.get("distance_abs") is None:
            gaps.append(f"fuses：{f.get('theme')}／{f.get('metric')} 缺 dist_pct，該筆略過")
            continue
        final.append(f)
    return final


def top_macro_fuse(forecasts_rows):
    """回傳帳上 p 最高的 open macro-falsifier 命題 (theme, metric, resolver, p, resolve_by) 或 None。"""
    rows = [r for r in (forecasts_rows or [])
            if r.get("source") == "macro-falsifier" and r.get("status") == "open"
            and r.get("p") is not None]
    if not rows:
        return None
    best = max(rows, key=lambda r: r["p"])
    segs = _extract_segments(best.get("source_ref"))
    metric = segs[0] if segs else _extract_theme(best.get("source_ref"))
    return (_extract_theme(best.get("source_ref")), metric, best.get("resolver") or {},
            best.get("p"), best.get("resolve_by"))


# ═══════════════════════════════════════════════════════════════════════════
# anomalies／stock_pulse
# ═══════════════════════════════════════════════════════════════════════════

SEV_MAP = {"red": "crit", "yellow": "warn"}


def build_anomalies(monitor_data):
    return [{"key": a.get("key"), "msg": a.get("msg"), "sev": SEV_MAP.get(a.get("sev"), a.get("sev"))}
            for a in (monitor_data or {}).get("alerts_today", []) or []]


def build_stock_pulse(decisions_rows, today, gaps):
    threshold = 10
    if decisions_rows is None:
        gaps.append("decisions.jsonl 缺檔，stock_pulse 記為空")
        return {"n_30d": None, "n_60d": None, "by_verdict_30d": {}, "since_v13": {"n": None},
                "fresh": False, "threshold": threshold}

    rows = [r for r in decisions_rows
            if r.get("kind") == "decision" and r.get("entity_type") == "company"
            and r.get("verdict") in VERDICTS and r.get("date")]

    def parse_d(s):
        try:
            return date.fromisoformat(s)
        except (ValueError, TypeError):
            return None

    def within(r, days):
        d = parse_d(r["date"])
        if d is None:
            return False
        delta = (today - d).days
        return 0 <= delta <= days

    n30_rows = [r for r in rows if within(r, 30)]
    n60_rows = [r for r in rows if within(r, 60)]
    by_verdict_30d = {v: sum(1 for r in n30_rows if r["verdict"] == v) for v in VERDICTS}

    since_rows = [r for r in rows if (parse_d(r["date"]) or date.min) >= V13_CUTOFF]
    since_v13 = {"n": len(since_rows)}
    for v in VERDICTS:
        since_v13[v] = sum(1 for r in since_rows if r["verdict"] == v)

    return {
        "n_30d": len(n30_rows), "n_60d": len(n60_rows),
        "by_verdict_30d": by_verdict_30d, "since_v13": since_v13,
        "fresh": len(n60_rows) >= threshold, "threshold": threshold,
    }


# ═══════════════════════════════════════════════════════════════════════════
# exposure_rule（讀 docs/market/data/exposure_track.json 最新一筆；E3 尚未產出時
# 走 gap+null；schema 未定案，採寬鬆讀法做 forward-compat）
# ═══════════════════════════════════════════════════════════════════════════


def build_exposure_rule(exposure_track_data, gaps):
    if not exposure_track_data:
        gaps.append("docs/market/data/exposure_track.json 不存在（E3 尚未產出），exposure_rule 記為 null")
        return None, None

    as_of = exposure_track_data.get("as_of") or exposure_track_data.get("generated_at")
    if all(k in exposure_track_data for k in ("target", "factors", "gates")):
        return {
            "target": exposure_track_data.get("target"),
            "factors": exposure_track_data.get("factors"),
            "gates": exposure_track_data.get("gates"),
            "nav": exposure_track_data.get("nav"),
            "bench": exposure_track_data.get("bench"),
            "sprt": exposure_track_data.get("sprt"),
        }, as_of

    nav_series = exposure_track_data.get("nav_series") or []
    factors_history = exposure_track_data.get("factors_history") or []
    last_nav = nav_series[-1] if nav_series else {}
    last_factors = factors_history[-1] if factors_history else {}
    if last_nav or last_factors:
        er = {
            "target": last_factors.get("target"),
            "factors": last_factors.get("factors") or {
                k: last_factors.get(k) for k in ("vol", "trend", "credit") if k in last_factors
            },
            "gates": last_factors.get("gates") or exposure_track_data.get("gates"),
            "nav": last_nav.get("nav"),
            "bench": {"spy": last_nav.get("nav_spy"), "b6040": last_nav.get("nav_b6040")},
            "sprt": exposure_track_data.get("sprt"),
        }
        return er, (as_of or last_nav.get("date"))

    gaps.append("exposure_track.json 存在但無法辨識 schema（缺 target/factors/gates 與 "
                "nav_series/factors_history），exposure_rule 記為 null")
    return None, as_of


# ═══════════════════════════════════════════════════════════════════════════
# kelly_rule（讀 docs/market/data/kelly_track.json 最新一筆，P2 稿 §4／§7(c)；
# 缺檔→null＋gap，週更；nav 在 inception 前為 null 屬正常狀態，不是缺檔）
# ═══════════════════════════════════════════════════════════════════════════


def build_kelly_rule(kelly_track_data, gaps):
    if not kelly_track_data:
        gaps.append("docs/market/data/kelly_track.json 缺檔（G5 尚未產出），kelly_rule 記為 null")
        return None

    exposure_history = kelly_track_data.get("exposure_history") or []
    last = exposure_history[-1] if exposure_history else {}
    nav_series = kelly_track_data.get("nav_series") or []
    last_nav = nav_series[-1] if nav_series else {}
    if not last:
        gaps.append("kelly_track.json 存在但 exposure_history 為空，kelly_rule 記為 null")
        return None

    return {
        "as_of": kelly_track_data.get("as_of"),
        "exposure": last.get("E"),
        "edge": last.get("edge"),
        "z": last.get("z"),
        "sigma21": last.get("sigma21"),
        "reason": last.get("reason"),
        "n_sources": last.get("n_sources"),
        "nav": last_nav.get("nav"),
        "bench": {"spy_bh": last_nav.get("spy_bh")},
        "sprt": kelly_track_data.get("sprt"),
    }


# ═══════════════════════════════════════════════════════════════════════════
# scoreboard（scorecard.json 全量 pass-through，E2 renderScoreboard 需要完整
# sprt/kill_condition/bss_ci90 等欄位，不可只留 status/n_eff 子集）
# ═══════════════════════════════════════════════════════════════════════════


def build_scoreboard(scorecard_data, gaps):
    if not scorecard_data:
        gaps.append("flowmap scorecard.json 缺檔，scoreboard 記為空")
        return {"modules": {}, "ledger_sources": {}}
    sb = {
        "modules": scorecard_data.get("modules") or {},
        "ledger_sources": scorecard_data.get("ledger_sources") or {},
    }
    if "exposure_rule" in scorecard_data:
        sb["exposure_rule"] = scorecard_data["exposure_rule"]
    if "kelly_rule" in scorecard_data:
        sb["kelly_rule"] = scorecard_data["kelly_rule"]
    return sb


# ═══════════════════════════════════════════════════════════════════════════
# triggers（三條機械規則）
# ═══════════════════════════════════════════════════════════════════════════


def build_triggers(flowmap_data, forecasts_rows, gaps):
    triggers = []
    ff = (flowmap_data or {}).get("frozen_forecast") or {}
    spx = next((c for c in ff.get("cta", []) or [] if c.get("market") == "SPX"), None)
    if spx and spx.get("nearest_flip_level") is not None:
        before = parse_num(spx.get("current_composite"))
        after = parse_num(spx.get("if_breached_composite"))
        crossing_up = before is not None and after is not None and after > before
        triggers.append({
            "label": "SPY 收盤站上" if crossing_up else "SPY 收盤跌破",
            "level": f"{spx['nearest_flip_level']:.1f}",
            "why": (f"CTA {spx.get('nearest_flip_window')} 日窗{'翻多' if crossing_up else '翻空'}，SPX 複合體 "
                    f"{spx.get('current_composite')}→{spx.get('if_breached_composite')}"),
        })
    else:
        gaps.append("triggers①：flowmap frozen_forecast.cta 無 SPX 資料")

    vc = (flowmap_data or {}).get("vol_control") or {}
    ladder = vc.get("ladder") or []
    if ladder and vc.get("implied_exposure_pct") is not None:
        rung = ladder[0]
        triggers.append({
            "label": "SPY 已實現波動升破",
            "level": f"{rung['rv']:.1f}",
            "why": f"波動控制基金曝險 {vc['implied_exposure_pct']:.0f}%→{rung['exposure_pct']:.0f}%",
        })
    else:
        gaps.append("triggers②：flowmap vol_control 無階梯資料")

    top = top_macro_fuse(forecasts_rows)
    if top:
        theme, metric, resolver, p, resolve_by = top
        unit = unit_from_resolver(resolver)
        op_zh = "站上" if resolver.get("op") == ">" else "跌破"
        triggers.append({
            "label": f"{metric}{op_zh}",
            "level": fmt_val(resolver.get("value"), unit),
            "why": f"{theme} 總經引信；帳上機率 {round(p * 100)}%，{resolve_by} 前判定",
        })
    else:
        gaps.append("triggers③：帳上無 open 的 macro-falsifier 命題")

    return triggers


# ═══════════════════════════════════════════════════════════════════════════
# read_zh（headline + 5 bullets，模板句、零 LLM）
# ═══════════════════════════════════════════════════════════════════════════


def judge_word(p, clim):
    if p is None or clim is None:
        return "與基準持平"
    diff = (p - clim) * 100
    if abs(diff) < 5:
        return "與基準持平"
    return "略高於基準" if diff > 0 else "略低於基準"


def build_read_zh(council_summary, flows, top_fuse, stock_pulse, scoreboard, environment, long_track_data, gaps):
    spy21 = council_summary.get("spy_up_21d", {}) or {}
    spy63 = council_summary.get("spy_up_63d", {}) or {}
    vol21 = council_summary.get("vol_up_21d", {}) or {}

    def pctstr(x):
        """x 是 0-1 機率（p／p_clim） -> 百分比字串。"""
        return f"{x * 100:.1f}" if x is not None else "—"

    def numstr(x):
        """x 本身已經是百分比數值（如 dist_pct） -> 字串，不再乘 100。"""
        return f"{x:.1f}" if x is not None else "—"

    cta_list = flows.get("cta") or []
    spx = next((m for m in cta_list if m.get("market") == "SPX"), None)
    dist = None
    if spx and spx.get("levels"):
        nearest = min(spx["levels"], key=lambda l: abs(l.get("dist_pct", 999)))
        if nearest.get("dist_pct") is not None:
            dist = nearest["dist_pct"]

    # 2026-09-13：距離正負代表門檻在現價上／下方，CTA 文案必須保留方向。
    cta_pressure = (f"上方 {numstr(abs(dist))}% 有機械追價買盤" if dist is not None and dist > 0
                    else f"下方 {numstr(abs(dist))}% 有機械賣壓" if dist is not None
                    else "CTA 最近翻轉距離不可用")

    headline = (
        f"接下來一個月 SPY 收高機率 {pctstr(spy21.get('p'))}%"
        f"（基準 {pctstr(spy21.get('p_clim'))}%）＝{judge_word(spy21.get('p'), spy21.get('p_clim'))}；"
        f"波動升高機率 {pctstr(vol21.get('p'))}%（基準 {pctstr(vol21.get('p_clim'))}%）；"
        f"{cta_pressure}；"
        f"三個月 {pctstr(spy63.get('p'))}%（基準 {pctstr(spy63.get('p_clim'))}%）。"
    )

    bullets = []

    # 1) 環境分歧句
    tone_by_key = {t["key"]: t.get("tone") for t in environment}
    val_by_key = {t["key"]: t.get("value") for t in environment}
    n_warn = sum(1 for k in ("regime", "macro_clock", "detective", "monitor")
                 if tone_by_key.get(k) in ("warn", "crit"))
    lt_us = (long_track_data or {}).get("combined_exposure_us_pct")
    lt_tw = (long_track_data or {}).get("combined_exposure_tw_pct")
    exposure_suffix = (f"；實單執行層目標曝險 美 {lt_us:.1f}%／台 {lt_tw:.1f}%"
                        if lt_us is not None and lt_tw is not None else "")
    bullets.append(
        f"環境讀數：大類資產環境（regime）「{val_by_key.get('regime') or '—'}」・總經時鐘「{val_by_key.get('macro_clock') or '—'}」・"
        f"警戒度「{val_by_key.get('detective') or '—'}」・跨資產壓力「{val_by_key.get('monitor') or '—'}」，"
        f"{n_warn}／4 轉警戒{exposure_suffix}。"
    )

    # 2) 流量不對稱句
    vc = flows.get("vol_control") or {}
    lev = (flows.get("lev_etf") or {}).get("shock_minus2_bn") or {}
    lev_txt = "、".join(f"{k} {v:+.2f}" for k, v in lev.items() if v is not None) if lev else "—"
    bullets.append(
        f"資金流：CTA（趨勢跟隨基金）複合體最近翻轉價位"
        f"在現價{'上方' if dist is not None and dist > 0 else '下方' if dist is not None else ''} {numstr(abs(dist) if dist is not None else None)}%；"
        f"波動控制基金（依波動度自動加減碼的基金）目前曝險 {vc.get('exposure_pct', '—')}%"
        f"（已實現波動 1 月 {vc.get('rv_1m', '—')}、3 月 {vc.get('rv_3m', '—')}）；"
        f"若明天大盤跌 2%，槓桿 ETF 為維持槓桿倍數的機械賣壓估計 {lev_txt}"
        f"（十億美元；這是假設漲跌對稱的估計，實際上下跌情境的再平衡賣壓通常比同等漲幅的買盤更重）。"
    )

    # 3) 引信句
    if top_fuse:
        theme, metric, resolver, p, resolve_by = top_fuse
        unit = unit_from_resolver(resolver)
        bullets.append(
            f"最接近觸發的總經引信（總經情勢轉向的預警門檻）：{theme}／{metric}，"
            f"門檻 {fmt_val(resolver.get('value'), unit)}，帳上機率 {round(p * 100)}%，{resolve_by} 前判定。"
        )
    else:
        bullets.append("帳上目前無待結算的總經證偽命題可判讀。")

    # 4) 個股脈搏句（新鮮度）
    if stock_pulse.get("fresh"):
        bv, sv = stock_pulse.get("by_verdict_30d", {}), stock_pulse.get("since_v13", {})
        bullets.append(
            f"個股脈搏：近 30 天 {stock_pulse.get('n_30d')} 筆裁決（進場 {bv.get('進場', 0)}／"
            f"觀望 {bv.get('觀望', 0)}／迴避 {bv.get('迴避', 0)}）；v13 以來累計 {sv.get('n', '—')} 筆"
            f"（進場 {sv.get('進場', 0)}／觀望 {sv.get('觀望', 0)}／迴避 {sv.get('迴避', 0)}）。"
        )
    else:
        bullets.append("個股層無新資料，本期不判讀。")

    # 5) 記分板句
    modules = scoreboard.get("modules") or {}
    sources = scoreboard.get("ledger_sources") or {}
    all_status = [m.get("status") for m in modules.values()] + [s.get("status") for s in sources.values()]
    kelly_rule_sb = scoreboard.get("kelly_rule")
    if kelly_rule_sb:
        all_status.append(kelly_rule_sb.get("status"))
    n_green = sum(1 for s in all_status if s == "green")
    n_yellow = sum(1 for s in all_status if s == "yellow")
    n_red = sum(1 for s in all_status if s == "red")
    sentinel = sources.get("sentinel-noise") or {}
    _sn_state = (sentinel.get("sprt") or {}).get("state") or sentinel.get("status")
    _sn_neff = sentinel.get("n_eff")
    _sn_plain = {"accept_h1": "被判定優於基準——這代表記分機制可能故障，需要人工檢查",
                 "accept_h0": "被判定不優於基準——這是預期中的正常結果，代表淘汰機制運作正常",
                 "green": "被判定優於基準——這代表記分機制可能故障，需要人工檢查",
                 "red": "被判定不優於基準——這是預期中的正常結果，代表淘汰機制運作正常"}.get(
        _sn_state, f"證據累積中，有效樣本 {_sn_neff if _sn_neff is not None else '—'}／20")
    bullets.append(
        f"記分板：{n_green} 綠／{n_yellow} 黃／{n_red} 紅（共 {len(all_status)} 個模組＋來源）；"
        f"哨兵（無技巧對照組）狀態「{_sn_plain}」。"
    )

    return {"headline": headline, "bullets": bullets}


# ═══════════════════════════════════════════════════════════════════════════
# components／freshness
# ═══════════════════════════════════════════════════════════════════════════


def build_components(sources, ledger_asof, exposure_track_asof, today):
    comps = {}

    def add(name, as_of, cadence, retired=False):
        stale, _st = classify_stale(as_of, today, cadence)
        entry = {"as_of": as_of, "stale": stale}
        if retired:
            entry["retired"] = True
        comps[name] = entry

    add("monitor", (sources["monitor"] or {}).get("as_of") if sources["monitor"] else None, "daily")
    add("detective", (sources["detective"] or {}).get("as_of") if sources["detective"] else None, "daily")
    add("flowmap", (sources["flowmap"] or {}).get("as_of") if sources["flowmap"] else None, "daily")
    add("statlab", (sources["statlab"] or {}).get("as_of") if sources["statlab"] else None, "daily")
    add("intel", (sources["intel"] or {}).get("date") if sources["intel"] else None, "daily")
    add("regime", ((sources["regime"] or {}).get("meta") or {}).get("data_as_of")
        if sources["regime"] else None, "weekly")
    add("macro_clock", (sources["macro_clock"] or {}).get("as_of") if sources["macro_clock"] else None, "monthly")
    add("crowding", (sources["crowding"] or {}).get("cot_as_of") if sources["crowding"] else None, "weekly")
    add("ledger", ledger_asof, "daily")
    add("scorecard", (sources["scorecard"] or {}).get("as_of") if sources["scorecard"] else None, "weekly")
    add("exposure_track", exposure_track_asof, "weekly")
    add("six_state", (sources["six_state"] or {}).get("data_date") if sources["six_state"] else None,
        "daily", retired=True)
    comps["six_state"]["stale"] = True
    return comps


def build_freshness(sources, ledger_asof, nowcast_as_of, today, long_track_data, kelly_track_data=None):
    rows = []

    def row(pipeline, as_of, cadence):
        _stale, status = classify_stale(as_of, today, cadence)
        rows.append({"pipeline": pipeline, "as_of": as_of, "cadence": cadence_label(cadence), "status": status})

    row("monitor 跨資產監測", (sources["monitor"] or {}).get("as_of") if sources["monitor"] else None, "daily")
    row("detective 警報網", (sources["detective"] or {}).get("as_of") if sources["detective"] else None, "daily")
    row("flowmap 條件流量", (sources["flowmap"] or {}).get("as_of") if sources["flowmap"] else None, "daily")
    row("statlab 統計面板", (sources["statlab"] or {}).get("as_of") if sources["statlab"] else None, "daily")
    row("intel 情報監視器", (sources["intel"] or {}).get("date") if sources["intel"] else None, "daily")
    row("forecast ledger 預測帳簿", ledger_asof, "daily")
    row("regime 大類資產環境", ((sources["regime"] or {}).get("meta") or {}).get("data_as_of")
        if sources["regime"] else None, "weekly")
    row("crowding COT 部位", (sources["crowding"] or {}).get("cot_as_of") if sources["crowding"] else None, "weekly")
    row("總經時鐘", (sources["macro_clock"] or {}).get("as_of") if sources["macro_clock"] else None, "monthly")
    row("系統主控台（實單主系統）", long_track_as_of(long_track_data), "daily")
    row("Kelly 傾斜組合（paper）", (kelly_track_data or {}).get("as_of") if kelly_track_data else None, "weekly")
    row("今日狀態讀數（nowcast）", nowcast_as_of, "daily")
    return rows


# ═══════════════════════════════════════════════════════════════════════════
# nowcast（2026-09-02 orchestrator scope 追加）：重用 producer 的 pure function，
# 即時把「今天的狀態」對到歷史頻率表，不落帳、天天可變。
# ═══════════════════════════════════════════════════════════════════════════


def _load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def build_nowcast(paths, gaps):
    result = {
        "as_of": None, "tsmom": None, "vrp": None, "rv": None,
        "note": ("即時狀態讀數：把今天的狀態對到歷史頻率，天天更新；不是落帳的單子"
                 "（單子每月一張，為了樣本不重疊）。"),
    }
    as_of_candidates = []

    # ── rv ──
    try:
        rv_mod = _load_module("_mkt_state_gen_rv", os.path.join(SCRIPTS_DIR, "generate_rv_forecasts.py"))
        as_of, rv21 = rv_mod.current_rv21(prices_path=Path(paths["flowmap_prices"]))
        if rv21 is None:
            raise RuntimeError(f"{paths['flowmap_prices']} 資料不足或缺檔，無法算 SPY RV21")
        base = rv_mod.load_base_rates(path=Path(paths["rv_base_rates"]))
        q, row = rv_mod.lookup_probabilities(base, rv21)
        p_clim_tbl = base.get("p_clim", {}) or {}
        result["rv"] = {
            "quintile": q, "rv21": round(rv21, 4),
            "p_higher_21d": (round(row.get("freq_rv21_higher_after_21d"), 4)
                              if row.get("freq_rv21_higher_after_21d") is not None else None),
            "p_touch_plus5": (round(row.get("freq_touch_plus5_within_21d"), 4)
                               if row.get("freq_touch_plus5_within_21d") is not None else None),
            "p_clim_higher": (round(p_clim_tbl.get("rv21_higher_21d"), 4)
                               if p_clim_tbl.get("rv21_higher_21d") is not None else None),
            "p_clim_touch": (round(p_clim_tbl.get("rv21_touch_plus5_21d"), 4)
                              if p_clim_tbl.get("rv21_touch_plus5_21d") is not None else None),
        }
        if as_of:
            as_of_candidates.append(as_of)
    except (Exception, SystemExit) as exc:  # noqa: BLE001 — nowcast 失敗不可讓整支腳本崩潰
        gaps.append(f"nowcast.rv：{exc}")

    # ── vrp ──
    try:
        vrp_mod = _load_module("_mkt_state_gen_vrp", os.path.join(SCRIPTS_DIR, "generate_vrp_forecasts.py"))
        common_date, vix_close, rv21v, spy_close, vrpval = vrp_mod.current_vrp(prices_path=Path(paths["statlab_prices"]))
        if vrpval is None:
            raise RuntimeError(f"{paths['statlab_prices']} ^VIX／SPY 資料不足或缺檔，無法算 VRP")
        vbase = vrp_mod.load_base_rates(path=Path(paths["vrp_base_rates"]))
        tercile, trow = vrp_mod.lookup_tercile_row(vbase, vrpval)
        p_clim_tbl = vbase.get("p_clim", {}) or {}
        result["vrp"] = {
            "tercile": tercile, "vix": round(vix_close, 4), "rv21": round(rv21v, 4), "vrp": round(vrpval, 4),
            "p_up_21d": round(trow.get("freq_up_21d"), 4) if trow.get("freq_up_21d") is not None else None,
            "p_up_63d": round(trow.get("freq_up_63d"), 4) if trow.get("freq_up_63d") is not None else None,
            "p_clim_21d": (round(p_clim_tbl.get("vrp_spy_up_21d"), 4)
                            if p_clim_tbl.get("vrp_spy_up_21d") is not None else None),
            "p_clim_63d": (round(p_clim_tbl.get("vrp_spy_up_63d"), 4)
                            if p_clim_tbl.get("vrp_spy_up_63d") is not None else None),
        }
        if common_date:
            as_of_candidates.append(common_date)
    except (Exception, SystemExit) as exc:  # noqa: BLE001
        gaps.append(f"nowcast.vrp：{exc}")

    # ── tsmom（9 個 canonical slot，DBC→PDBC fallback 沿用 tsmom_mod.slots_to_evaluate 既有邏輯）──
    try:
        tsmom_mod = _load_module("_mkt_state_gen_tsmom", os.path.join(SCRIPTS_DIR, "generate_tsmom_forecasts.py"))
        series_map = tsmom_mod.load_price_series(path=Path(paths["trend_track_prices"]))
        base_rates = tsmom_mod.load_base_rates(path=Path(paths["tsmom_base_rates"]))
        slots = []
        for slot_ticker, rows in tsmom_mod.slots_to_evaluate(series_map):
            if slot_ticker is None:
                continue
            sig = tsmom_mod.compute_signal(rows)
            if sig is None:
                continue
            lookup = tsmom_mod.lookup_p(base_rates, slot_ticker, sig["state"])
            if lookup is None:
                continue
            p, p_clim, cell_used, _n_used = lookup
            slots.append({
                "ticker": slot_ticker, "in_trend": sig["state"] == "in_trend",
                "ret_12_1": round(sig["ret_12_1"], 4), "p_hist": round(p, 4),
                "p_clim": round(p_clim, 4) if p_clim is not None else None,
                "cell": cell_used,
            })
            as_of_candidates.append(sig["as_of"])
        if not slots:
            raise RuntimeError("9 個 canonical slot 全數無法算出訊號（資料不足或表無資料）")
        result["tsmom"] = slots
    except (Exception, SystemExit) as exc:  # noqa: BLE001
        gaps.append(f"nowcast.tsmom：{exc}")

    if as_of_candidates:
        result["as_of"] = max(as_of_candidates)
    else:
        gaps.append("nowcast：三個子模組全數失敗，as_of 無法決定")

    return result


# ═══════════════════════════════════════════════════════════════════════════
# intel：撿最新 YYYY-MM-DD.json
# ═══════════════════════════════════════════════════════════════════════════


def load_latest_intel(intel_dir, gaps):
    if not os.path.isdir(intel_dir):
        gaps.append(f"{intel_dir} 不存在，intel 區塊記為空")
        return None
    candidates = [f for f in os.listdir(intel_dir) if re.match(r"^\d{4}-\d{2}-\d{2}\.json$", f)]
    if not candidates:
        gaps.append(f"{intel_dir} 無日期檔，intel 區塊記為空")
        return None
    latest = sorted(candidates)[-1]
    return _load_json(os.path.join(intel_dir, latest), gaps, label=f"intel/{latest}")


def ledger_as_of(forecasts_rows):
    ts_list = [r.get("ts") for r in (forecasts_rows or []) if r.get("ts")]
    return max(ts_list) if ts_list else None


# ═══════════════════════════════════════════════════════════════════════════
# evidence（package K1，設計凍結稿 §2.2）：market-read 判讀者要引用的每個數字，
# 扁平化成 ref -> {label, val, num, pctile, chg30_pct, z, as_of}，外加 8 個
# 判讀傳導用的衍生小塊（erp／credit／split／labor_inflation／liquidity／
# fx_commod／positioning／events）。零判斷、只做單位換算與門檻布林。
# ═══════════════════════════════════════════════════════════════════════════

STRESS_LABELS_ZH = {
    "s": "跨資產壓力綜合分數", "int": "市場內部壓力（長窗）", "int_s": "市場內部壓力（短窗）",
    "b.vol": "壓力分項·波動", "b.credit": "壓力分項·信用", "b.liq": "壓力分項·流動性",
    "b.app": "壓力分項·風險偏好", "b.rates": "壓力分項·利率",
}
MONTH_END_DIR_ZH = {"sell_equity_buy_bond": "賣股買債", "buy_equity_sell_bond": "買股賣債", "flat": "持平"}
RECESSION_VOTE_MEMBERS = ["itb_spy", "xly_xlp", "kre_xlf", "djt_dji", "iwm_spy"]


def _chg30_from_series(values):
    """values＝一串按時間排序的數字（spark 首尾，或 score_history 近 30 筆序列值）；
    首尾皆為數字且首值非零才算，否則回傳 None（與 monitor 既有 spark 邏輯一致）。"""
    vals = [v for v in (values or []) if isinstance(v, (int, float))]
    if len(vals) < 2:
        return None
    first, last = vals[0], vals[-1]
    if not first:
        return None
    return round((last / first - 1.0) * 100, 2)


def _quote_from_item(item):
    if not item:
        return None
    raw_unit = item.get("unit")
    unit = {"bps": "pct", "pp": "pct", "pct": "pct", "usd_b": "USD_bn",
            "k": "thousand_persons", "abs": "index"}.get(raw_unit, raw_unit or "none")
    return {
        "label": item.get("label"),
        "val": item.get("val"),
        "num": parse_num(item.get("val")),
        "pctile": item.get("pctile"),
        "chg30_pct": _chg30_from_series(item.get("spark")),
        "z": item.get("z"),
        "as_of": item.get("date"),
        "unit": unit, "source_id": item.get("source_id"),
        "pctile_window": item.get("pctile_window"),
        "window": item.get("pctile_window"),
        "frequency": item.get("frequency"),
        "status": "stale" if item.get("stale") else "ok",
        "source_label": item.get("source_label"),
        # 2026-09-24：unit 是壓過的顯示級別（pct/index/…），unit_raw 保留 producer 原始
        # 算法單位（bps＝利率利差、pp＝占比），前端只在 bps 才顯示 bp 換算。
        "unit_raw": item.get("unit_raw"),
    }


def _producer_quote_meta(prefix, key):
    """讀 producer registry，替舊 cache 補可驗證的單位／頻率／統計窗。"""
    try:
        module_name = "build_monitor" if prefix == "monitor" else "build_monitor_internals"
        mod = __import__(module_name)
        spec = mod.S.get(key) or {}
    except (ImportError, AttributeError):
        spec = {}
    freq = spec.get("freq")
    frequency = {"d": "daily", "w": "weekly", "m": "monthly"}.get(freq)
    pctile_window = {"d": "252_observations", "w": "52_observations",
                      "m": "12_observations"}.get(freq)
    raw_unit = spec.get("unit")
    if prefix == "monitor":
        fx_units = {"usdjpy": "JPY_per_USD", "usdtwd": "TWD_per_USD",
                    "eurusd": "USD_per_EUR", "gbpusd": "USD_per_GBP",
                    "usdcny": "CNY_per_USD", "usdkrw": "KRW_per_USD",
                    "audusd": "USD_per_AUD"}
        if key in fx_units:
            unit = fx_units[key]
        elif spec.get("src") == "ratio":
            unit = "ratio"
        elif raw_unit == "bps":
            unit = "pct"
        elif raw_unit == "bps_lvl":
            unit = "bp"
        elif raw_unit == "usd_b":
            unit = "USD_bn"
        elif raw_unit == "k":
            unit = "thousand_persons"
        elif spec.get("prefix") == "$":
            unit = "USD"
        else:
            unit = "index"
    else:
        exact = {"spy_dvol_z": "USD_bn", "qqq_dvol_z": "USD_bn",
                 "spx_opt_vol": "million_contracts", "qqew_qqq": "ratio",
                 "vix_vix3m": "ratio", "ipo_spy": "ratio", "short_vol_ratio": "ratio",
                 "pc_total": "ratio", "pc_index": "ratio", "pc_equity": "ratio",
                 "pc_vix": "ratio", "sahm": "percentage_points", "vrp_20d": "vol_points",
                 "vix1d_vix": "vol_points", "vxn_vix": "vol_points"}
        unit = exact.get(key, {"pp": "pct", "bps": "pct", "k": "thousand_persons",
                               "abs": "index", "pct": "index"}.get(raw_unit, raw_unit or "none"))
    source = spec.get("ticker") if prefix == "monitor" else key
    if isinstance(source, tuple):
        source = key
    provider = spec.get("src") if prefix == "monitor" else "monitor_internals"
    source_label = {"fred": "FRED", "usgov": "美國官方", "yf": "Yahoo Finance", "ratio": "衍生比率",
                    "cnn": "CNN", "monitor_internals": "市場內部資料 producer"}.get(provider, provider)
    return {"frequency": frequency, "pctile_window": pctile_window,
            "unit": unit, "source_id": source, "source_label": source_label,
            "unit_raw": raw_unit}


def _items_to_quotes(data, prefix, gaps, label):
    quotes = {}
    if not data:
        gaps.append(f"{label} 缺檔，{prefix}:* quotes 記為空")
        return quotes
    for cat in data.get("categories", []) or []:
        for it in cat.get("items", []) or []:
            key = it.get("key")
            if key:
                enriched = dict(it)
                for field, value in _producer_quote_meta(prefix, key).items():
                    if field == "unit" or not enriched.get(field):
                        enriched[field] = value
                quote = _quote_from_item(enriched)
                quote["source_id"] = f"{prefix}:{key}" if not enriched.get("source_id") else enriched["source_id"]
                # 現有 tp10y cache 仍可能寫 ACM；canonical provider 由 registry
                # 正規化，無須等待下一次行情重抓（2026-09-13）。
                if prefix == "monitor" and key == "tp10y":
                    quote["label"] = "10Y 期限溢價（Kim–Wright）"
                    quote["source_id"] = "FRED:THREEFYTP10"
                    quote["source_label"] = "Kim–Wright／FRED"
                quotes[f"{prefix}:{key}"] = quote
    return quotes


def _stress_quotes(score_history_data, gaps):
    quotes = {}
    series = (score_history_data or {}).get("series") or []
    if not series:
        gaps.append("score_history.json 缺檔或無序列，stress:* quotes 記為空")
        return quotes
    last = series[-1]
    as_of = last.get("d")
    window = series[-30:]

    def top_vals(key):
        return [r.get(key) for r in window]

    def b_vals(key):
        return [(r.get("b") or {}).get(key) for r in window]

    specs = [("s", last.get("s"), top_vals("s")), ("int", last.get("int"), top_vals("int")),
             ("int_s", last.get("int_s"), top_vals("int_s"))]
    for comp in ("vol", "credit", "liq", "app", "rates"):
        specs.append((f"b.{comp}", (last.get("b") or {}).get(comp), b_vals(comp)))
    for suffix, val, series_vals in specs:
        quotes[f"stress:{suffix}"] = {
            "label": STRESS_LABELS_ZH.get(suffix, suffix),
            "val": (fmt_num(val) if val is not None else None),
            "num": val, "pctile": None,
            "chg30_pct": _chg30_from_series(series_vals),
            "z": None, "as_of": as_of,
        }
    return quotes


def _cot_quotes(crowding_data, gaps):
    quotes = {}
    cot = (crowding_data or {}).get("cot")
    if not cot:
        gaps.append("crowding latest.json 缺檔或無 cot 清單，cot:* quotes 記為空")
        return quotes
    as_of = crowding_data.get("cot_as_of")
    for c in cot:
        market = c.get("market")
        if not market:
            continue
        net = c.get("net_pct_oi")
        quotes[f"cot:{market}"] = {
            "label": market,
            "val": (f"{net:+.2f}%" if net is not None else None),
            "num": net, "pctile": c.get("pctile_3y"),
            "chg30_pct": None, "z": None, "as_of": as_of,
        }
    return quotes


def _flow_quotes(flowmap_data, flows, gaps):
    quotes = {}
    if not flowmap_data:
        gaps.append("flowmap latest.json 缺檔，flow:* quotes 記為空")
        return quotes
    as_of = flowmap_data.get("as_of")

    cta_list = (flows or {}).get("cta") or []
    spx = next((m for m in cta_list if m.get("market") == "SPX"), None)
    if spx and spx.get("levels"):
        nearest = min(spx["levels"], key=lambda l: abs(l.get("dist_pct", 999)))
        quotes["flow:cta_flip_dist_pct"] = {
            "label": "CTA 複合體最近翻轉距離",
            "val": (f"{nearest['dist_pct']:+.2f}%" if nearest.get("dist_pct") is not None else None),
            "num": nearest.get("dist_pct"), "pctile": None, "chg30_pct": None, "z": None, "as_of": as_of,
        }
        quotes["flow:cta_flip_level"] = {
            "label": "CTA 複合體最近翻轉價位",
            "val": (fmt_num(nearest["level"]) if nearest.get("level") is not None else None),
            "num": nearest.get("level"), "pctile": None, "chg30_pct": None, "z": None, "as_of": as_of,
        }
    else:
        gaps.append("flow quotes：flowmap cta 無 SPX 資料，cta_flip_dist_pct／cta_flip_level 記為空")

    vc = (flows or {}).get("vol_control") or {}
    if vc.get("exposure_pct") is not None:
        quotes["flow:vc_exposure_pct"] = {
            "label": "波動控制基金隱含曝險", "val": f"{vc['exposure_pct']:.1f}%",
            "num": vc.get("exposure_pct"), "pctile": None, "chg30_pct": None, "z": None, "as_of": as_of,
        }
    else:
        gaps.append("flow quotes：flowmap vol_control 無 exposure_pct，vc_exposure_pct 記為空")

    ladder = vc.get("ladder") or []
    if ladder:
        rung = ladder[0]
        quotes["flow:vc_next_rv"] = {
            "label": "波動控制基金下一階已實現波動門檻",
            "val": (fmt_num(rung.get("rv")) if rung.get("rv") is not None else None),
            "num": rung.get("rv"), "pctile": None, "chg30_pct": None, "z": None, "as_of": as_of,
        }
        quotes["flow:vc_next_flow_bn"] = {
            "label": "波動控制基金下一階賣壓（十億美元）",
            "val": (f"{rung['flow_usd_bn']:+.1f}" if rung.get("flow_usd_bn") is not None else None),
            "num": rung.get("flow_usd_bn"), "pctile": None, "chg30_pct": None, "z": None, "as_of": as_of,
        }
    else:
        gaps.append("flow quotes：flowmap vol_control 無 ladder，vc_next_rv／vc_next_flow_bn 記為空")

    direction = ((flows or {}).get("month_end") or {}).get("direction")
    if direction:
        quotes["flow:month_end_dir"] = {
            "label": "月末再平衡方向", "val": MONTH_END_DIR_ZH.get(direction, direction),
            "num": None, "pctile": None, "chg30_pct": None, "z": None, "as_of": as_of,
        }
    else:
        gaps.append("flow quotes：flowmap month_end 無 direction，month_end_dir 記為空")

    return quotes


BOOK_MARKET_HISTORY = {"美股": "history_us", "台股": "history_tw"}
THEME_TOP_N = 8


def _book_leg_weight(sym, as_of):
    """該檔占各市場指數部的權重，與實單頁同一來源 supertrend_core.leg_weights；讀不到時退回 0.5。"""
    try:
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import supertrend_core as stc
        key = sym if sym in ("QQQ", "SMH") else f"{sym}.TW"
        return stc.leg_weights(as_of or "1900-01-01")[key]
    except Exception:
        return 0.5


def _book_quotes(long_track_data, gaps):
    """2026-10-15：實盤指數部四條腿的現持曝險與離週線閘門的距離，給判讀的
    「那斯達克與半導體」段落引用（持有人要求把市況判讀接到實際部位）。
    現持曝險用 executed_pct（執行層，A2 門檻後才變），不用每日浮動的目標權重，
    免得證據版本天天變、天天觸發重判。"""
    quotes = {}
    tickers = (long_track_data or {}).get("tickers") or {}
    if not tickers:
        gaps.append("long-track state.json 缺檔或無 tickers，book:* quotes 記為空")
        return quotes
    totals = {}
    for sym, leg in tickers.items():
        market = leg.get("market")
        hist = (long_track_data.get(BOOK_MARKET_HISTORY.get(market, "")) or [])
        as_of = hist[-1].get("date") if hist else None
        exe = leg.get("executed_pct")
        # 顯示換算：水位＝組合 pp ÷ 該檔權重（台股各 0.5；美股 2026-11-04 起 QQQ 0.7／SMH 0.3，之前各 0.5）
        lw = _book_leg_weight(sym, as_of)
        lvl_now = (exe / lw) if (exe is not None and lw) else None
        quotes[f"book:{sym}_exec"] = {
            "label": f"實盤 {sym} 現持水位（單檔 0～100%，占{market}指數部＝水位 × 權重；美股 2026-11-04 起 QQQ 70／SMH 30，其餘各半）",
            "val": (f"{lvl_now:.1f}%" if lvl_now is not None else None),
            "num": lvl_now, "pctile": None, "chg30_pct": None, "z": None, "as_of": as_of,
        }
        st_leg = leg.get("st") if leg.get("rule") == "st_live" else None
        if st_leg and st_leg.get("w_gap_pct") is not None:
            # 2026-11-04 收盤起實單看 Supertrend：週線翻轉價離收盤多遠（w_gap_pct＝收盤距翻轉價的 %）
            quotes[f"book:{sym}_st_gap"] = {
                "label": f"{sym} 收盤距週線 Supertrend 翻轉價（實單用這條）",
                "val": f"{st_leg['w_gap_pct']:+.1f}%", "num": st_leg["w_gap_pct"],
                "pctile": None, "chg30_pct": None, "z": None, "as_of": as_of,
            }
        close, w52 = leg.get("wk_close"), leg.get("w52")
        dist = round((close / w52 - 1) * 100, 1) if close and w52 else None
        quotes[f"book:{sym}_w52_dist"] = {
            "label": f"{sym} 收盤距 52 週均線" + ("（參考）" if st_leg else "（週線閘門）"),
            "val": (f"{dist:+.1f}%" if dist is not None else None),
            "num": dist, "pctile": None, "chg30_pct": None, "z": None, "as_of": as_of,
        }
        if exe is not None and market in BOOK_MARKET_HISTORY:
            row = totals.setdefault(market, {"num": 0.0, "as_of": as_of})
            row["num"] += exe
    for market, key in (("美股", "us"), ("台股", "tw")):
        row = totals.get(market)
        if row is None:
            continue
        quotes[f"book:{key}_exec_total"] = {
            "label": f"實盤{market}指數部合計現持曝險",
            "val": f"{row['num']:.1f}%", "num": round(row["num"], 1),
            "pctile": None, "chg30_pct": None, "z": None, "as_of": row["as_of"],
        }
    return quotes


def _theme_quotes(crowding_data, gaps):
    """2026-10-15：主題擁擠榜前 N 名（crowding 頁 5 維合成分數，0–100，主題間相對排名；
    描述器非擇時）。ref 以主題名稱為鍵，數值為合成分數。"""
    quotes = {}
    themes = (crowding_data or {}).get("themes") or []
    if not themes:
        gaps.append("crowding latest.json 無 themes 清單，theme:* quotes 記為空")
        return quotes
    as_of = (crowding_data.get("generated_at") or "")[:10] or None
    ranked = sorted((t for t in themes if t.get("rank") is not None and t.get("name")),
                    key=lambda t: t["rank"])
    for t in ranked[:THEME_TOP_N]:
        score = t.get("score")
        quotes[f"theme:{t['name']}"] = {
            "label": f"主題擁擠度第 {t['rank']} 名：{t['name']}",
            "val": (f"{score:.1f}" if score is not None else None),
            "num": score, "pctile": None, "chg30_pct": None, "z": None, "as_of": as_of,
        }
    return quotes


def build_quotes(monitor_data, internals_data, score_history_data, crowding_data, flowmap_data, flows, gaps,
                 long_track_data=None):
    quotes = {}
    quotes.update(_items_to_quotes(monitor_data, "monitor", gaps, "monitor latest.json"))
    quotes.update(_items_to_quotes(internals_data, "internals", gaps, "internals.json"))
    quotes.update(_stress_quotes(score_history_data, gaps))
    quotes.update(_cot_quotes(crowding_data, gaps))
    quotes.update(_flow_quotes(flowmap_data, flows, gaps))
    quotes.update(_theme_quotes(crowding_data, gaps))
    quotes.update(_book_quotes(long_track_data, gaps))
    # 2026-09-13：UI 直接讀這四個 provenance 欄位；舊 producer 未帶時由
    # namespace 與既有欄位補齊，保留原欄位以維持向後相容。
    for ref, quote in quotes.items():
        namespace = ref.split(":", 1)[0]
        if not quote.get("source_id"):
            quote["source_id"] = ref
        if not quote.get("source_label"):
            quote["source_label"] = {"stress": "市場壓力分數", "cot": "CFTC COT",
                                      "flow": "Flowmap", "theme": "主題擁擠度",
                                      "book": "實單執行層"}.get(namespace, namespace)
        if not quote.get("unit"):
            quote["unit"] = "none"
        if not quote.get("frequency"):
            quote["frequency"] = {"stress": "daily", "cot": "weekly",
                                   "flow": "daily", "theme": "weekly",
                                   "book": "daily"}.get(namespace, "unknown")
        if not quote.get("status"):
            quote["status"] = "ok" if quote.get("as_of") else "unavailable"
        quote.setdefault("pctile_window", None)
        quote.setdefault("window", quote.get("pctile_window"))
    return quotes


def repair_cpi_yoy_from_official(evidence, source_data, gaps):
    """以官方 CPI index 的 365 日基準校正舊 internals CPI YoY cache。"""
    source = next((s for s in (source_data or {}).get("sources", [])
                   if s.get("id") in ("fred_cpi", "bls_cpi") and s.get("status") == "ok"), None)
    quote = (evidence.get("quotes") or {}).get("internals:cpi_yoy")
    if quote is None:
        return
    if not source:
        quote.update({"val": None, "num": None, "status": "unavailable",
                      "source_id": "official_cpi_unavailable"})
        gaps.append("CPI YoY：官方來源不可用，舊 cache 不採用")
        if evidence.get("labor_inflation"):
            evidence["labor_inflation"]["cpi_yoy"] = None
        return
    period = next((p for p in source.get("periods", [])
                   if p.get("days") == 365 and p.get("status") == "ok"), None)
    before = period.get("before") if period else None
    current = period.get("current") if period else None
    current_date = parse_date_loose(period.get("current_date")) if period else None
    baseline_date = parse_date_loose(period.get("actual_start")) if period else None
    exact_12m = (current_date is not None and baseline_date is not None and
                 current_date.month == baseline_date.month and
                 current_date.year - baseline_date.year == 1)
    if (not isinstance(before, (int, float)) or not isinstance(current, (int, float)) or
            before == 0 or not exact_12m):
        quote.update({"val": None, "num": None, "status": "unavailable",
                      "source_id": "source:" + source["id"], "as_of": source.get("latest", {}).get("date")})
        gaps.append("CPI YoY：官方來源缺 365 日可比基準，舊 cache 不採用")
        if evidence.get("labor_inflation"):
            evidence["labor_inflation"]["cpi_yoy"] = None
        return
    yoy = round((current / before - 1.0) * 100, 2)
    as_of = period.get("current_date") or (source.get("latest") or {}).get("date")
    quote.update({"val": f"{yoy:.2f}%", "num": yoy, "as_of": as_of, "unit": "pct",
                  "source_id": "source:" + source["id"], "window": "365d",
                  "status": "ok", "pctile": None, "z": None, "chg30_pct": None,
                  "pctile_window": None})
    if evidence.get("labor_inflation"):
        evidence["labor_inflation"]["cpi_yoy"] = yoy


def _qget(quotes, ref, field):
    q = quotes.get(ref)
    return q.get(field) if q else None


def _all_none(d, exclude=("as_of",)):
    for k, v in d.items():
        if k in exclude:
            continue
        if isinstance(v, dict):
            if not _all_none(v, exclude=()):
                return False
        elif isinstance(v, list):
            if v:
                return False
        elif v is not None:
            return False
    return True


def build_erp(quotes, read_data, gaps):
    fwd_pe, fwd_pe_source = None, "assumed"
    spx_fwd_pe = ((read_data or {}).get("assumptions") or {}).get("spx_fwd_pe")
    if isinstance(spx_fwd_pe, (int, float)):
        fwd_pe, fwd_pe_source = spx_fwd_pe, "read.json"
    else:
        fwd_pe = 22.0
    real10y = _qget(quotes, "monitor:real10y", "num")
    dgs10 = _qget(quotes, "monitor:dgs10", "num")
    if real10y is None or dgs10 is None:
        gaps.append("evidence.erp：monitor real10y／dgs10 缺值，erp 記為 null")
        return None
    ey_pct = round(100.0 / fwd_pe, 2)
    return {
        "fwd_pe": fwd_pe, "fwd_pe_source": fwd_pe_source,
        "ey_pct": ey_pct, "real10y": real10y,
        "real_erp_pp": round(ey_pct - real10y, 2),
        "dgs10": dgs10, "nominal_gap_pp": round(ey_pct - dgs10, 2),
        "as_of": _qget(quotes, "monitor:dgs10", "as_of") or _qget(quotes, "monitor:real10y", "as_of"),
    }


def build_credit(quotes, gaps):
    hy_oas = _qget(quotes, "monitor:hy_oas", "num")
    ccc_oas = _qget(quotes, "monitor:ccc_oas", "num")
    if hy_oas is None or ccc_oas is None:
        gaps.append("evidence.credit：monitor hy_oas／ccc_oas 缺值，credit 記為 null")
        return None
    hy_pctile = _qget(quotes, "monitor:hy_oas", "pctile")
    ccc_pctile = _qget(quotes, "monitor:ccc_oas", "pctile")
    decompression = (hy_pctile is not None and ccc_pctile is not None
                      and ccc_pctile >= 90 and hy_pctile <= 20)
    return {
        "hy_oas": hy_oas, "ig_oas": _qget(quotes, "monitor:ig_oas", "num"), "ccc_oas": ccc_oas,
        "ccc_minus_hy_pp": round(ccc_oas - hy_oas, 2),
        "hy_pctile": hy_pctile, "ccc_pctile": ccc_pctile,
        "decompression": bool(decompression),
        "hyg_lqd_pctile": _qget(quotes, "monitor:hyg_lqd", "pctile"),
        "as_of": _qget(quotes, "monitor:hy_oas", "as_of"),
    }


def build_split(quotes, gaps):
    stress_s = _qget(quotes, "stress:s", "num")
    int_s = _qget(quotes, "stress:int_s", "num")
    if stress_s is None or int_s is None:
        gaps.append("evidence.split：stress:s／stress:int_s 缺值，split 記為 null")
        return None
    members = []
    n = 0
    for key in RECESSION_VOTE_MEMBERS:
        pctile = _qget(quotes, f"monitor:{key}", "pctile")
        members.append({"key": key, "pctile": pctile})
        if pctile is not None and pctile <= 25:
            n += 1
    return {
        "stress_s": stress_s, "int_s": int_s, "int_long": _qget(quotes, "stress:int", "num"),
        "brd_above200": _qget(quotes, "internals:brd_above200", "num"),
        "brd_above50": _qget(quotes, "internals:brd_above50", "num"),
        "brd_sec_above50": _qget(quotes, "internals:brd_sec_above50", "num"),
        "recession_votes": {"n": n, "of": len(RECESSION_VOTE_MEMBERS), "members": members},
        "surface_calm_internal_riskoff": bool(stress_s < 60 and int_s >= 75),
        "as_of": _qget(quotes, "stress:s", "as_of"),
    }


def build_labor_inflation(quotes, gaps):
    dgs2 = _qget(quotes, "monitor:dgs2", "num")
    dgs3mo = _qget(quotes, "monitor:dgs3mo", "num")
    hike_pricing_bp = round((dgs2 - dgs3mo) * 100, 1) if dgs2 is not None and dgs3mo is not None else None
    d = {
        "payems_3m": _qget(quotes, "internals:payems_3m", "num"),
        "claims": _qget(quotes, "monitor:claims", "num"),
        "sahm": _qget(quotes, "internals:sahm", "num"),
        "cpi_yoy": _qget(quotes, "internals:cpi_yoy", "num"),
        "core_pce_yoy": _qget(quotes, "internals:core_pce_yoy", "num"),
        "bei10y": _qget(quotes, "internals:bei10y", "num"),
        "bei5y5y": _qget(quotes, "monitor:bei5y5y", "num"),
        "oil_chg30": _qget(quotes, "monitor:brent", "chg30_pct"),
        "ags_chg30": {
            "soybean": _qget(quotes, "monitor:soybean", "chg30_pct"),
            "corn": _qget(quotes, "monitor:corn", "chg30_pct"),
            "wheat": _qget(quotes, "monitor:wheat", "chg30_pct"),
        },
        "dgs3mo": dgs3mo, "dgs2": dgs2, "hike_pricing_bp": hike_pricing_bp,
        "as_of": _qget(quotes, "internals:payems_3m", "as_of") or _qget(quotes, "monitor:dgs2", "as_of"),
    }
    if _all_none(d):
        gaps.append("evidence.labor_inflation：monitor／internals 缺檔或缺值，labor_inflation 記為 null")
        return None
    return d


def build_liquidity(quotes, gaps):
    d = {
        "rrp": _qget(quotes, "monitor:rrp", "num"),
        "tga": _qget(quotes, "monitor:tga", "num"),
        "reserves": _qget(quotes, "monitor:reserves", "num"),
        "reserves_pctile": _qget(quotes, "monitor:reserves", "pctile"),
        "sofr_iorb_bp": _qget(quotes, "monitor:sofr_iorb", "num"),
        "walcl_chg30": _qget(quotes, "monitor:walcl", "chg30_pct"),
        "nfci": _qget(quotes, "monitor:nfci", "num"),
        "as_of": _qget(quotes, "monitor:rrp", "as_of") or _qget(quotes, "monitor:reserves", "as_of"),
    }
    if _all_none(d):
        gaps.append("evidence.liquidity：monitor 缺檔或缺值，liquidity 記為 null")
        return None
    return d


def build_fx_commod(quotes, gaps):
    dxy_chg30 = _qget(quotes, "monitor:dxy", "chg30_pct")
    dgs10_chg30 = _qget(quotes, "monitor:dgs10", "chg30_pct")
    gold_chg30 = _qget(quotes, "monitor:gold", "chg30_pct")
    bad_yields = (dgs10_chg30 is not None and dxy_chg30 is not None and gold_chg30 is not None
                  and dgs10_chg30 > 0 and dxy_chg30 < 0 and gold_chg30 > 0)
    core = {
        "dxy": _qget(quotes, "monitor:dxy", "num"), "dxy_chg30_pct": dxy_chg30,
        "usdjpy": _qget(quotes, "monitor:usdjpy", "num"),
        "usdcny": _qget(quotes, "monitor:usdcny", "num"),
        "usdkrw": _qget(quotes, "monitor:usdkrw", "num"),
        "usdtwd": _qget(quotes, "monitor:usdtwd", "num"),
        "gold": _qget(quotes, "monitor:gold", "num"),
        "copper": _qget(quotes, "monitor:copper", "num"),
        "copper_gold": _qget(quotes, "monitor:copper_gold", "num"),
        "wti": _qget(quotes, "monitor:wti", "num"),
        "brent": _qget(quotes, "monitor:brent", "num"),
    }
    if _all_none(core):
        gaps.append("evidence.fx_commod：monitor 缺檔或缺值，fx_commod 記為 null")
        return None
    core["bad_yields_signature"] = bool(bad_yields)
    core["as_of"] = _qget(quotes, "monitor:dxy", "as_of")
    return core


def build_positioning(quotes, flowmap_data, gaps):
    cot_extremes = []
    for ref, q in quotes.items():
        if not ref.startswith("cot:") or not q:
            continue
        pctile = q.get("pctile")
        if pctile is None or (10 < pctile < 90):
            continue
        net = q.get("num")
        side = None
        if net is not None:
            side = "net_long" if net > 0 else ("net_short" if net < 0 else "flat")
        # 分位是「淨部位（多減空）」在三年分布中的位置：高＝偏多端、低＝偏空端。
        # 淨空搭配高分位代表空單是三年來最少，不是空單極端；寫成白話免得被讀反。
        plain = None
        if net is not None and net != 0:
            high = pctile >= 90
            if net < 0:
                plain = "空單是三年來最少的一成" if high else "空單是三年來最多的一成"
            else:
                plain = "多單是三年來最多的一成" if high else "多單是三年來最少的一成"
        cot_extremes.append({
            "market": ref.split(":", 1)[1], "net_pct_oi": net, "pctile_3y": pctile, "side": side,
            "plain": plain,
        })
    cot_extremes.sort(key=lambda r: r["market"])

    bb = (flowmap_data or {}).get("buyback") or {}
    weeks = bb.get("blackout_cov_pct_by_week") or []
    buyback_cov_next4 = [w.get("coverage_pct") for w in weeks[:4]]
    if not buyback_cov_next4:
        gaps.append("evidence.positioning：flowmap buyback 無 blackout_cov_pct_by_week，buyback_cov_next4 記為空")

    return {
        "cot_extremes": cot_extremes,
        "naaim": _qget(quotes, "internals:naaim", "num"),
        "pc_equity": _qget(quotes, "internals:pc_equity", "num"),
        "pc_equity_pctile": _qget(quotes, "internals:pc_equity", "pctile"),
        "vrp_20d": _qget(quotes, "internals:vrp_20d", "num"),
        "vrp_20d_z": _qget(quotes, "internals:vrp_20d", "z"),
        "short_vol_ratio": _qget(quotes, "internals:short_vol_ratio", "num"),
        "vol_mispricing": {
            "vix": _qget(quotes, "monitor:vix", "num"),
            "vix9d": _qget(quotes, "monitor:vix9d", "num"),
            "vix3m": _qget(quotes, "internals:vix3m", "num"),
            "move": _qget(quotes, "monitor:move", "num"),
            "move_pctile": _qget(quotes, "monitor:move", "pctile"),
            "ovx": _qget(quotes, "internals:ovx", "num"),
        },
        "flows": {
            "cta_flip_dist_pct": _qget(quotes, "flow:cta_flip_dist_pct", "num"),
            "cta_flip_level": _qget(quotes, "flow:cta_flip_level", "num"),
            "vc_next_rv": _qget(quotes, "flow:vc_next_rv", "num"),
            "vc_next_flow_bn": _qget(quotes, "flow:vc_next_flow_bn", "num"),
            "buyback_cov_next4": buyback_cov_next4,
            "month_end_dir": _qget(quotes, "flow:month_end_dir", "val"),
        },
        "as_of": _qget(quotes, "monitor:vix", "as_of"),
    }


def _strip_html(s):
    if not s:
        return None
    text = re.sub(r"<[^>]+>", "", s)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def build_events(internals_data, macro_calendar_data, intel_data, today, gaps):
    upcoming = []
    if internals_data and internals_data.get("upcoming_events"):
        for e in internals_data["upcoming_events"]:
            upcoming.append({"date": e.get("date"), "type": e.get("type"), "label": e.get("label"),
                              "confidence": e.get("confidence"), "source": "monitor"})
    else:
        gaps.append("evidence.events：internals upcoming_events 缺檔或為空")

    if macro_calendar_data and macro_calendar_data.get("events"):
        cutoff = today + timedelta(days=30)
        for e in macro_calendar_data["events"]:
            d = parse_date_loose(e.get("date"))
            if d is None or d < today or d > cutoff:
                continue
            upcoming.append({"date": e.get("date"), "type": e.get("type"), "label": e.get("label"),
                              "confidence": e.get("confidence"), "source": "macro_calendar"})
    else:
        gaps.append("evidence.events：macro_calendar.json 缺檔或無 events")

    seen, deduped = set(), []
    for e in sorted(upcoming, key=lambda x: (x.get("date") or "", x.get("type") or "")):
        k = (e.get("date"), e.get("type"))
        if k in seen:
            continue
        seen.add(k)
        deduped.append(e)

    geo_headline = None
    briefs = (intel_data or {}).get("brief_zh") or []
    if briefs:
        geo_headline = (_strip_html(briefs[0]) or "")[:120] or None
    else:
        gaps.append("evidence.events：intel 最新檔缺 brief_zh，geo_headline 記為 null")

    return {
        "upcoming": deduped, "geo_headline": geo_headline,
        "as_of": (internals_data or {}).get("as_of") or (intel_data or {}).get("date"),
    }


def build_evidence(monitor_data, internals_data, score_history_data, crowding_data, flowmap_data,
                    macro_calendar_data, intel_data, flows, read_data, today, gaps, long_track_data=None):
    quotes = build_quotes(monitor_data, internals_data, score_history_data, crowding_data, flowmap_data,
                           flows, gaps, long_track_data)
    return {
        "quotes": quotes,
        "erp": build_erp(quotes, read_data, gaps),
        "credit": build_credit(quotes, gaps),
        "split": build_split(quotes, gaps),
        "labor_inflation": build_labor_inflation(quotes, gaps),
        "liquidity": build_liquidity(quotes, gaps),
        "fx_commod": build_fx_commod(quotes, gaps),
        "positioning": build_positioning(quotes, flowmap_data, gaps),
        "events": build_events(internals_data, macro_calendar_data, intel_data, today, gaps),
    }


def read_headline_fields(read_data, today):
    """首頁卡／頁面第一屏用：read.json 存在且 as_of 在 valid_days 內才給 headline；
    read_as_of 只要 read.json 存在就回填（供頁面判斷「已過期」時仍能顯示日期）。"""
    if not read_data:
        return None, None
    read_as_of = read_data.get("as_of")
    headline = None
    d = parse_date_loose(read_as_of)
    valid_days = read_data.get("valid_days", 10)
    if d is not None and (today - d).days <= valid_days:
        headline = read_data.get("thesis_zh")
    return headline, read_as_of


# ═══════════════════════════════════════════════════════════════════════════
# home_card（2026-10-27）：首頁、/market/、email 三處共用的卡片單一來源
# 只做「挑選與改寫成白話」，數字全部取自 evidence.quotes／monitor／pulse／flows，不自己算新指標
# ═══════════════════════════════════════════════════════════════════════════

# ref → (白話名稱, 一句白話解釋或 "")。沒列在這裡的 ref，退回 read.json refs[].why，再退回 quote 的 label。
REF_LABELS = {
    # 股市
    "monitor:sp500": ("標普 500 指數", ""), "monitor:ndx": ("那斯達克 100 指數", ""),
    "monitor:djia": ("道瓊工業指數", ""), "monitor:rut": ("羅素 2000 小型股指數", ""),
    "monitor:sox": ("費城半導體指數", ""), "monitor:twii": ("台灣加權指數", ""),
    "monitor:n225": ("日經 225 指數", ""), "monitor:kospi": ("韓國 KOSPI 指數", ""),
    "monitor:hsi": ("香港恆生指數", ""), "monitor:dax": ("德國 DAX 指數", ""),
    "monitor:stoxx": ("歐洲 STOXX 50 指數", ""), "monitor:ftse": ("英國 FTSE 100 指數", ""),
    "monitor:vt": ("全球股票 ETF", ""), "monitor:eem": ("新興市場股票 ETF", ""),
    "monitor:xlk": ("科技股 ETF", ""), "monitor:xlf": ("金融股 ETF", ""), "monitor:xle": ("能源股 ETF", ""),
    "monitor:xlv": ("醫療股 ETF", ""), "monitor:xli": ("工業股 ETF", ""),
    "monitor:xly": ("非必需消費股 ETF", ""), "monitor:xlp": ("必需消費股 ETF", ""),
    "monitor:xlu": ("公用事業股 ETF", ""), "monitor:xlb": ("原物料股 ETF", ""),
    "monitor:xlre": ("房地產股 ETF", ""), "monitor:xlc": ("通訊股 ETF", ""), "monitor:xbi": ("生技股 ETF", ""),
    "monitor:mtum": ("動能股 ETF", ""), "monitor:fngs": ("大型科技股 ETF", ""),
    "monitor:arkk": ("高風險成長股 ETF", ""),
    "monitor:rsp_spy": ("標普 500 等權重相對市值加權", "比值越高，代表漲勢越分散到小一點的成分股"),
    "monitor:iwm_spy": ("小型股相對標普 500", ""), "monitor:vtv_vug": ("價值股相對成長股", ""),
    "monitor:sox_ndx": ("半導體相對那斯達克", ""), "monitor:djt_dji": ("運輸股相對道瓊工業", ""),
    "monitor:kre_xlf": ("區域銀行相對金融股", ""), "monitor:itb_spy": ("住宅營建股相對標普 500", ""),
    "monitor:xly_xlp": ("非必需消費相對必需消費", ""), "monitor:sphb_splv": ("高波動股相對低波動股", ""),
    # 利率與通膨
    "monitor:dgs3mo": ("美國 3 個月公債殖利率", ""), "monitor:dgs2": ("美國 2 年期公債殖利率", ""),
    "monitor:dgs5": ("美國 5 年期公債殖利率", ""), "monitor:dgs10": ("美國 10 年期公債殖利率", ""),
    "monitor:dgs30": ("美國 30 年期公債殖利率", ""),
    "monitor:t10y2y": ("10 年期減 2 年期公債殖利率", ""), "monitor:t10y3m": ("10 年期減 3 個月公債殖利率", ""),
    "monitor:real10y": ("10 年期實質利率", "公債利率扣掉通膨預期後的利率"),
    "monitor:bei5y": ("5 年期通膨預期", ""), "monitor:bei5y5y": ("5 年後起算的 5 年通膨預期", ""),
    "monitor:tp10y": ("10 年期期限溢價", "投資人持有長天期公債額外要求的補償"),
    "monitor:tlt": ("長天期公債 ETF", ""),
    # 波動
    "monitor:vix": ("VIX 恐慌指數", "市場預期的未來 30 天股市波動"), "monitor:vix9d": ("9 日 VIX", ""),
    "monitor:vvix": ("VVIX（VIX 的波動）", ""), "monitor:skew": ("SKEW 尾端風險指數", ""),
    "monitor:move": ("MOVE 債市波動指數", "市場預期的公債價格波動"), "monitor:vix_ts": ("短天期對 30 天 VIX 比值", ""),
    # 信用
    "monitor:hyg": ("高收益債 ETF", ""), "monitor:lqd": ("投資級債 ETF", ""),
    "monitor:bkln": ("槓桿貸款 ETF", ""), "monitor:hyg_lqd": ("高收益債相對投資級債", ""),
    "monitor:emb": ("新興市場美元債 ETF", ""),
    "monitor:hy_oas": ("高收益債利差", "高風險公司債比公債多付的利息"),
    "monitor:ig_oas": ("投資級債利差", "高評級公司債比公債多付的利息"),
    "monitor:ccc_oas": ("最低評級債利差", "最低評級公司債比公債多付的利息"),
    # 匯率、商品、加密
    "monitor:dxy": ("美元指數", ""), "monitor:usdjpy": ("美元兌日圓", ""), "monitor:usdtwd": ("美元兌新台幣", ""),
    "monitor:eurusd": ("歐元兌美元", ""), "monitor:gbpusd": ("英鎊兌美元", ""), "monitor:usdcny": ("美元兌人民幣", ""),
    "monitor:usdkrw": ("美元兌韓元", ""), "monitor:audusd": ("澳幣匯率", ""),
    "monitor:wti": ("WTI 原油", ""), "monitor:brent": ("布蘭特原油", ""), "monitor:natgas": ("天然氣", ""),
    "monitor:gold": ("黃金", ""), "monitor:silver": ("白銀", ""), "monitor:copper": ("銅", ""),
    "monitor:alum": ("鋁", ""), "monitor:platinum": ("鉑金", ""), "monitor:palladium": ("鈀金", ""),
    "monitor:wheat": ("小麥", ""), "monitor:corn": ("玉米", ""), "monitor:soybean": ("黃豆", ""),
    "monitor:copper_gold": ("銅金比", "銅價除以金價，景氣好時偏高"), "monitor:gold_silver": ("金銀比", ""),
    "monitor:btc": ("比特幣", ""), "monitor:eth": ("以太幣", ""),
    # 流動性
    "monitor:rrp": ("隔夜逆回購餘額", ""), "monitor:tga": ("美國財政部在聯準會的存款", ""),
    "monitor:reserves": ("銀行準備金", ""), "monitor:nfci": ("金融條件指數", "數字越高代表金融環境越緊"),
    "monitor:sofr_iorb": ("隔夜融資利率減準備金利率", "數字越高代表銀行間資金越緊"),
    "monitor:stlfsi": ("聖路易聯儲金融壓力指數", ""), "monitor:walcl": ("聯準會資產負債表", ""),
    "monitor:claims": ("每週初領失業救濟人數", ""),
    # 站內壓力分數
    "stress:s": ("跨資產壓力分數", ""), "stress:int": ("市場內部壓力（長期）", ""),
    "stress:int_s": ("市場內部壓力（短期）", ""), "stress:b.vol": ("波動壓力分數", ""),
    "stress:b.credit": ("信用壓力分數", ""), "stress:b.liq": ("流動性壓力分數", ""),
    "stress:b.app": ("風險偏好壓力分數", ""), "stress:b.rates": ("利率壓力分數", ""),
    # 市場內部
    "internals:brd_above200": ("站上 200 日線的股票占比", ""), "internals:brd_above50": ("站上 50 日線的股票占比", ""),
    "internals:brd_adv_dec": ("上漲家數占比", ""), "internals:brd_new_hi": ("接近 52 週高點的股票占比", ""),
    "internals:brd_new_lo": ("接近 52 週低點的股票占比", ""), "internals:brd_rsi_hot": ("短線過熱的股票占比", ""),
    "internals:brd_rsi_cold": ("短線超賣的股票占比", ""),
    "internals:brd_sec_above50": ("站上 50 日線的產業 ETF 占比", ""),
    "internals:brd_glb_above200": ("站上 200 日線的全球指數占比", ""),
    "internals:qqew_qqq": ("那斯達克等權重相對市值加權", ""),
    "internals:spy_dvol_z": ("SPY 成交金額", ""), "internals:qqq_dvol_z": ("QQQ 成交金額", ""),
    "internals:pc_total": ("選擇權賣買比（全部）", ""), "internals:pc_index": ("選擇權賣買比（指數）", ""),
    "internals:pc_equity": ("選擇權賣買比（個股）", ""), "internals:pc_vix": ("選擇權賣買比（VIX）", ""),
    "internals:spx_opt_vol": ("標普 500 選擇權成交量", ""),
    "internals:vix1d": ("1 日 VIX", ""), "internals:vix3m": ("3 個月 VIX", ""), "internals:vix6m": ("6 個月 VIX", ""),
    "internals:vxn": ("VXN 那斯達克波動指數", ""), "internals:ovx": ("OVX 原油波動指數", "市場預期的油價波動"),
    "internals:gvz": ("GVZ 黃金波動指數", ""), "internals:vix_vix3m": ("VIX 對 3 個月 VIX 比值", ""),
    "internals:vix1d_vix": ("1 日 VIX 減 VIX", ""), "internals:vxn_vix": ("VXN 減 VIX", ""),
    "internals:vrp_20d": ("波動風險溢價", "市場預期波動減去實際波動"),
    "internals:sahm": ("薩姆失業指標", ""), "internals:core_pce_yoy": ("核心 PCE 通膨年增率", ""),
    "internals:cpi_yoy": ("CPI 年增率", ""), "internals:payems_3m": ("非農就業月增（3 個月平均）", ""),
    "internals:bei10y": ("10 年期通膨預期", ""), "internals:auct_b2c": ("公債標售認購倍數", ""),
    "internals:auct_dealer": ("公債標售由交易商承接的比率", ""),
    "internals:naaim": ("主動型經理人持股比例", ""), "internals:short_vol_ratio": ("全市場放空量占比", ""),
    "internals:ipo_spy": ("新股上市量相對標普 500", ""), "internals:eps_rev_breadth": ("分析師上修獲利的公司占比", ""),
    # 期貨部位（CFTC）
    "cot:S&P 500 E-mini": ("標普 500 期貨的投機淨部位", ""), "cot:Nasdaq-100 E-mini": ("那斯達克 100 期貨的投機淨部位", ""),
    "cot:Russell 2000 E-mini": ("羅素 2000 期貨的投機淨部位", ""), "cot:VIX futures": ("VIX 期貨的投機淨部位", ""),
    "cot:US Treasury 2Y": ("2 年期公債期貨的投機淨部位", ""), "cot:US Treasury 5Y": ("5 年期公債期貨的投機淨部位", ""),
    "cot:US Treasury 10Y": ("10 年期公債期貨的投機淨部位", ""), "cot:US Treasury Bonds (30Y)": ("30 年期公債期貨的投機淨部位", ""),
    "cot:US Dollar Index (DX)": ("美元期貨的投機淨部位", ""), "cot:EUR (Euro FX)": ("歐元期貨的投機淨部位", ""),
    "cot:JPY (Japanese Yen)": ("日圓期貨的投機淨部位", ""), "cot:Gold": ("黃金期貨的投機淨部位", ""),
    "cot:Silver": ("白銀期貨的投機淨部位", ""), "cot:Copper": ("銅期貨的投機淨部位", ""),
    "cot:WTI Crude": ("WTI 原油期貨的投機淨部位", ""),
    # 資金流
    "flow:vc_exposure_pct": ("波動控制基金的股票曝險", "這類基金在波動大時自動降低持股"),
}

# 近一年分位的窗口用語：pctile_window → (期間, 單位)
_WINDOW_WORDS = {
    "252_observations": ("近一年", "交易日"), "52_observations": ("近一年", "週"),
    "12_observations": ("近一年", "月份"), "available_10y": ("近十年", {"daily": "交易日", "weekly": "週",
                                                                          "monthly": "月份", "quarterly": "季"}),
}
_MARKET_NAMES = {"SPX": "標普 500", "NDX": "那斯達克 100", "RTY": "羅素 2000"}
_CELL_TITLES = {"strong_up": "強且變強", "strong_down": "強但轉弱", "weak_up": "弱但轉強", "weak_down": "弱且變弱"}
_QUADRANT_TO_CELL_TITLE = {"領先": "強且變強", "轉弱": "強但轉弱", "改善": "弱但轉強", "落後": "弱且變弱"}
HOME_GROUP_MAX_LINES = 3


def _pct_int(x):
    """分位 → 整數百分比字串；99.6 不可被四捨五入成 100（100 只留給真正的極值）。"""
    r = round(x)
    if r >= 100 and x < 100:
        r = 99
    if r <= 0 and x > 0:
        r = 1
    return str(int(r))


def home_position_text(quote, monitor_item=None):
    """近一年分位寫成白話；窗口不明的指標（如 CFTC 週報）不寫，避免亂標期間。"""
    if not quote:
        return ""
    p, win = quote.get("pctile"), quote.get("pctile_window")
    spec = _WINDOW_WORDS.get(win)
    if p is None or spec is None:
        return ""
    span, unit = spec
    if isinstance(unit, dict):
        unit = unit.get(quote.get("frequency"), "期")
    if p >= 100:
        main = f"是{span}最高"
    elif p <= 0:
        main = f"是{span}最低"
    else:
        main = f"高於{span} {_pct_int(p)}% 的{unit}"
    # 一個月、三個月前的同一個分位：只有 monitor 日資料有（p20／p60＝20、60 個交易日前）
    if (monitor_item and win == "252_observations" and monitor_item.get("frequency") == "daily"
            and monitor_item.get("p20") is not None and monitor_item.get("p60") is not None):
        def one(v):
            return "最高" if v >= 100 else ("最低" if v <= 0 else " " + _pct_int(v) + "%")
        a, b = one(monitor_item["p20"]), one(monitor_item["p60"])
        if a == b and main.endswith(a):
            main += "，一個月前、三個月前也是"
        else:
            main += f"，一個月前是{a}、三個月前{b}"
    return main


def home_position_pct(quote):
    """近一年分位的數字版（0–100 整數），給前端畫橫條。只在窗口是「近一年」時給；
    取整與 home_position_text 同一個 _pct_int（99.6 不進位成 100），最高＝100、最低＝0。"""
    if not quote:
        return None
    p, spec = quote.get("pctile"), _WINDOW_WORDS.get(quote.get("pctile_window"))
    if p is None or spec is None or spec[0] != "近一年":
        return None
    if p >= 100:
        return 100
    if p <= 0:
        return 0
    return int(_pct_int(p))


def _value_text(quote):
    val = quote.get("val")
    if isinstance(val, str) and val and "_" not in val:
        return val
    num = quote.get("num")
    return f"{num:g}" if isinstance(num, (int, float)) else (str(val) if val is not None else "")


def _home_line(ref, why, quote, snap_quote, obs, monitor_data):
    """一條證據線。quote 是 state 現值；snap_quote 是判讀當時凍結的值（只用來標示兩者不同）。"""
    q = quote or snap_quote
    if q is None and obs is None:
        return None
    label_hint = REF_LABELS.get(ref)
    label = (label_hint[0] if label_hint else None) or (why or "").strip() or (q or {}).get("label") or ref
    item = find_monitor_item(monitor_data, ref.split(":", 1)[1]) if ref.startswith("monitor:") else None
    if q is not None:
        value_text, as_of = _value_text(q), q.get("as_of")
    else:
        value_text, as_of = (f"{obs['num']:g}" if isinstance(obs.get("num"), (int, float)) else ""), obs.get("as_of")
    line = {"ref": ref, "label": label, "value_text": value_text,
            "position_text": home_position_text(q, item) if q is not None else "", "as_of": as_of}
    pct_1y = home_position_pct(q) if q is not None else None
    if pct_1y is not None:
        line["pct_1y"] = pct_1y
    if label_hint and label_hint[1]:
        line["hint"] = label_hint[1]
    if why:
        line["why"] = why
    # 判讀寫稿後數字又更新（例如盤中價被收盤價取代）：保留判讀當時的值，讓畫面能標示
    if quote is not None and snap_quote is not None and snap_quote.get("num") != quote.get("num"):
        line["read_value_text"] = _value_text(snap_quote)
        line["read_as_of"] = snap_quote.get("as_of")
    return line


def _first_sentence(text):
    m = re.match(r"\s*(.+?[。！？])", text or "")
    return m.group(1).strip() if m else None


def home_headline(read_data, read_headline, read_as_of, read_zh):
    """headline_zh → thesis_zh 第一句（≤80 字的完整句，不截字）→ 機械 headline。"""
    mech = (read_zh or {}).get("headline")
    if not read_headline:  # 沒有判讀或已過期
        return mech, "mechanical"
    h = (read_data.get("headline_zh") or "").strip()
    if h:
        return h, "headline_zh"
    s = _first_sentence(read_headline)
    if s is None and len(read_headline.strip()) <= 80:
        s = read_headline.strip()
    if s and len(s) <= 80:
        return s, "thesis_zh"
    return mech, "mechanical"


def home_groups(read_data, quotes, monitor_data):
    if not read_data:
        return []
    points = read_data.get("thesis_points")
    if points:
        source, raw = "thesis_points", [(p.get("claim_zh"), p.get("refs") or []) for p in points]
    else:
        source, raw = "forces", [(f.get("title"), f.get("refs") or []) for f in (read_data.get("forces") or [])]
    snap_quotes = ((read_data.get("evidence_snapshot") or {}).get("quotes")) or {}
    obs = {}
    for o in read_data.get("observations") or []:
        if o.get("field", "num") == "num" and o.get("ref"):
            obs[o["ref"]] = {"num": o.get("value"), "as_of": o.get("as_of")}
    seen, groups = set(), []
    for claim, refs in raw:
        if not claim:
            continue
        lines = []
        for r in refs:
            ref = r.get("ref") if isinstance(r, dict) else None
            if not ref or ref in seen:
                continue
            line = _home_line(ref, (r.get("why") or "").strip(), quotes.get(ref), snap_quotes.get(ref),
                              obs.get(ref), monitor_data)
            if line is None:
                continue
            seen.add(ref)
            lines.append(line)
            if len(lines) >= HOME_GROUP_MAX_LINES:
                break
        groups.append({"claim": claim, "source": source, "lines": lines})
    return groups


def home_momentum(pulse):
    """pulse.json 的 assets → 2×2 四格。強弱＝近 120 個交易日相對全球 60/40 組合；
    變強／轉弱＝強弱指標比自己的 30 日平均高或低（build_rotation_radar 的 rs_ratio／rs_mom）。"""
    assets = (pulse or {}).get("assets")
    if not assets:
        return None
    cells = {k: {"title": t, "items": []} for k, t in _CELL_TITLES.items()}
    for a in assets:
        cell = a.get("cell")
        if cell not in cells:
            continue
        item = {"label": a.get("label"), "ticker": a.get("ticker"), "streak_days": a.get("streak_days"),
                "streak_capped": bool(a.get("streak_capped")), "change": None}
        ch = a.get("change")
        if ch:
            frm = _QUADRANT_TO_CELL_TITLE.get(ch.get("from"), ch.get("from"))
            to = _QUADRANT_TO_CELL_TITLE.get(ch.get("to"), ch.get("to"))
            held = ch.get("held_days")
            streak = item["streak_days"]
            confirmed = ch.get("status") == "confirmed"
            if isinstance(held, int) and isinstance(streak, int) and held > streak:
                # 動能轉向後又換過格（例如先「強但轉弱」、再掉進「弱且變弱」）：兩個日數要分開講
                text = (f"動能 {held} 個交易日前轉向，已由「{frm}」走到這格（在這格 {streak} 日）"
                        + ("" if confirmed else "，還沒站穩"))
            elif confirmed:
                text = f"由「{frm}」轉入，已站穩 {held} 個交易日"
            else:
                text = f"剛從「{frm}」跨進來 {held} 個交易日，還沒站穩"
            item["change"] = {"status": ch.get("status"), "held_days": held, "from_title": frm,
                              "to_title": to, "text": text}
        cells[cell]["items"].append(item)
    return {
        "as_of": pulse.get("radar_as_of"),
        "note": "強弱：相對全球股債 60/40 組合（AOR）的強弱，高於自己近 120 個交易日的平均就算強。變強或轉弱：這個強弱比近 30 個交易日的平均高或低。",
        "cells": cells,
    }


def _prob_label(p, clim):
    if p is None or clim is None:
        return "沒有比較基準"
    diff = (p - clim) * 100
    if abs(diff) < 5:
        return "接近平常"
    return "高於平常" if diff > 0 else "低於平常"


def _fmt_pct_move(x):
    x = abs(x)
    return f"{x:.2f}" if x < 1 else f"{x:.1f}"


def home_cta_gauge(flows):
    """距離符號：dist_pct＝(翻轉價/現價−1)×100（見 build_flows）。
    翻轉價在現價上方（>0）＝現價低於 20 個交易日前的收盤價，訊號目前是賣出，漲這麼多就轉為買進；
    翻轉價在現價下方（<0）＝訊號目前是買進，跌這麼多就轉為賣出。與 build_flowmap 的
    signal＝1 if 現價 > flip_level 一致。"""
    best = None
    for m in (flows or {}).get("cta") or []:
        for l in m.get("levels") or []:
            d = l.get("dist_pct")
            if l.get("w") == 20 and d is not None and (best is None or abs(d) < abs(best[1])):
                best = (m, d)
    if best is None:
        return None
    m, d = best
    name = _MARKET_NAMES.get(m.get("market"), m.get("market") or "")
    if d > 0:
        value, label = f"{name} 再漲 {_fmt_pct_move(d)}%", "20 日訊號將轉為買進"
    elif d < 0:
        value, label = f"{name} 再跌 {_fmt_pct_move(d)}%", "20 日訊號將轉為賣出"
    else:
        value, label = f"{name} 剛好在翻轉價位", "20 日訊號隨時轉向"
    g = {"key": "cta_flip", "name": "趨勢基金訊號", "value_text": value, "label": label,
         "note": "趨勢基金（順著漲跌方向加減持股的基金）看 20 日走勢，現價越過 20 個交易日前的收盤價，訊號就轉向。",
         "href": "/flowmap/"}
    mc = re.match(r"\+?(\d+)/(\d+)", str(m.get("composite") or ""))
    if mc:
        g["detail"] = f"{name} 在 20、60、120 日三個期間中，目前 {mc.group(1)} 個看多。"
    return g


def _new_warnings(detective_data):
    """今天的新警訊；偵探資料缺或格式怪都回 None，不擋主控台。"""
    try:
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import new_warnings
        return new_warnings.build(detective_data)
    except Exception as e:
        print(f"new_warnings 略過：{e}")
        return None


def build_home_card(read_data, read_headline, read_as_of, read_zh, evidence, monitor_data, pulse,
                    environment, council_summary, flows, status_snapshot, risk_gauge, data_as_of,
                    new_warnings=None):
    quotes = (evidence or {}).get("quotes") or {}
    headline, source = home_headline(read_data, read_headline, read_as_of, read_zh)

    env = {e.get("key"): e for e in (environment or [])}

    def split_env(key):
        e = env.get(key) or {}
        parts = str(e.get("value") or "").split(" · ")
        return (parts[0], parts[1] if len(parts) > 1 else "", e) if e.get("value") else None

    now = []
    s = split_env("monitor")
    if s:
        now.append({"key": "stress", "name": "跨資產壓力", "value_text": s[0], "label": s[1],
                    "note": "0 到 100 分，合併波動、信用、流動性、風險偏好、利率五類壓力，越高代表市場越緊。",
                    "href": "/monitor/", "as_of": s[2].get("as_of")})
    rg = None
    if status_snapshot and status_snapshot.get("risk_gauge_score") is not None and status_snapshot.get("risk_gauge_label"):
        rg = (status_snapshot["risk_gauge_score"], status_snapshot["risk_gauge_label"], status_snapshot.get("risk_gauge_date"))
    elif risk_gauge and risk_gauge.get("score") is not None and risk_gauge.get("label_zh"):
        rg = (risk_gauge["score"], risk_gauge["label_zh"], risk_gauge.get("as_of"))
    if rg:
        now.append({"key": "risk_gauge", "name": "風險儀表", "value_text": f"{rg[0]:+.2f}", "label": rg[1],
                    "note": "股指趨勢、波動、信用、銅金比、攻守類股、套息貨幣六項各給 −1 到 +1 再平均，越正越偏風險偏好。",
                    "href": "/#risk-chart", "as_of": rg[2]})

    nxt = []
    vol = (council_summary or {}).get("vol_up_21d") or {}
    if vol.get("p") is not None:
        clim = vol.get("p_clim")
        nxt.append({"key": "vol_up_21d", "name": "一個月內波動變大的機率", "value_text": f"{vol['p'] * 100:.0f}%",
                    "label": _prob_label(vol["p"], clim),
                    "note": ("預測 30 天後標普 500 ETF 的已實現波動（近 21 個交易日的實際漲跌幅度）會不會比今天大"
                             + (f"；歷史上平常是 {clim * 100:.0f}%。" if clim is not None else "。")),
                    "href": "/market/"})
    cta = home_cta_gauge(flows)
    if cta:
        nxt.append(cta)

    return {
        "schema": "market-home-card-v1",
        "headline": headline,
        "headline_source": source,
        "read_as_of": read_as_of,
        "read_expired": bool(read_data) and not read_headline,
        "data_as_of": data_as_of,
        "groups": home_groups(read_data if read_headline else None, quotes, monitor_data),
        "momentum": home_momentum(pulse),
        "gauges": {"now": now, "next_month": nxt},
        # 2026-12-18 起取代警戒度分數：今天才發生的壞消息，白話清單（scripts/new_warnings.py）；資料缺就是 None
        "new_warnings": new_warnings,
    }


def attach_source_evidence(evidence, source_data, gaps):
    """2026-09-13：加入來源命名空間；同口徑同日差異並列，保留原始兩個值。"""
    if source_data is None:
        return None
    if source_data.get("schema") != "market-source-evidence-v1":
        raise ValueError("新增來源證據格式無法驗證")
    quotes = source_data.get("quotes") or {}
    if any(not ref.startswith("source:") for ref in quotes):
        raise ValueError("新增來源不可覆寫舊欄位")
    source_specs = {"source:" + s.get("id", ""): s for s in source_data.get("sources", [])}
    normalized = {}
    for ref, original in quotes.items():
        quote = dict(original)
        spec = source_specs.get(ref) or {}
        quote.setdefault("source_id", ref)
        quote.setdefault("source_label", spec.get("provider") or spec.get("label") or "官方來源")
        quote.setdefault("frequency", spec.get("frequency") or "unknown")
        quote.setdefault("status", spec.get("status") or "unknown")
        quote.setdefault("window", quote.get("pctile_window"))
        normalized[ref] = quote
    quotes = normalized
    evidence["quotes"].update(quotes)
    conflicts = []
    for s in source_data.get("sources", []):
        if s.get("status") not in ("ok", "not_enabled", "not_fetched"):
            gaps.append("新增來源 " + s.get("label", s["id"]) + "：" + str(s.get("reason") or s["status"]))
        ref = s.get("compare_ref")
        old = evidence["quotes"].get(ref) if ref else None
        new = quotes.get("source:" + s["id"])
        if old and new and old.get("as_of") == new.get("as_of"):
            a, b = old.get("num"), new.get("num")
            if isinstance(a, (int, float)) and isinstance(b, (int, float)) and abs(a - b) > s.get("compare_tolerance", 0.01):
                conflicts.append({"label": s["label"], "legacy_ref": ref, "source_ref": "source:" + s["id"],
                                  "as_of": new["as_of"], "legacy_value": a, "source_value": b})
    result = {k: v for k, v in source_data.items() if k != "quotes"}
    result["conflicts"] = conflicts
    return result


def _fmt_pack_val(x):
    if x is None:
        return "—"
    return x


def print_evidence_pack(evidence, source_research=None):
    lines = ["=== 市況判讀證據包（build_market_state.py --evidence-pack）==="]
    quotes = evidence.get("quotes") or {}
    lines.append("")
    lines.append(f"── quotes（monitor／internals／stress／cot／flow／theme／book，共 {len(quotes)} 筆）──")
    for ref in sorted(quotes.keys()):
        q = quotes.get(ref) or {}
        lines.append(
            f"{ref}：{q.get('label')}｜現值 {_fmt_pack_val(q.get('val'))}｜分位 {_fmt_pack_val(q.get('pctile'))}"
            f"｜30 天變化 {_fmt_pack_val(q.get('chg30_pct'))}%｜z {_fmt_pack_val(q.get('z'))}"
            f"｜as_of {_fmt_pack_val(q.get('as_of'))}"
        )

    def pack_block(name, block):
        lines.append("")
        lines.append(f"── {name} ──")
        if block is None:
            lines.append("（上游缺檔，記為 null）")
            return
        as_of = block.get("as_of")
        for k, v in block.items():
            if k == "as_of":
                continue
            if isinstance(v, dict):
                lines.append(f"{k}：")
                for kk, vv in v.items():
                    lines.append(f"　{kk}＝{_fmt_pack_val(vv)}")
            elif isinstance(v, list):
                lines.append(f"{k}：")
                for row in v:
                    lines.append(f"　{row}")
            else:
                lines.append(f"{k}＝{_fmt_pack_val(v)}")
        lines.append(f"as_of＝{_fmt_pack_val(as_of)}")

    pack_block("erp 估值緩衝", evidence.get("erp"))
    pack_block("credit 信用分裂", evidence.get("credit"))
    pack_block("split 指數 vs 平均股", evidence.get("split"))
    pack_block("labor_inflation 就業與通膨", evidence.get("labor_inflation"))
    pack_block("liquidity 流動性", evidence.get("liquidity"))
    pack_block("fx_commod 匯率與大宗", evidence.get("fx_commod"))
    pack_block("positioning 部位與流量", evidence.get("positioning"))

    ev = evidence.get("events") or {}
    lines.append("")
    lines.append("── events 事件曆 ──")
    for e in ev.get("upcoming") or []:
        lines.append(f"{e.get('date')}｜{e.get('type')}｜{e.get('label')}｜信心 {e.get('confidence')}")
    lines.append(f"geo_headline＝{_fmt_pack_val(ev.get('geo_headline'))}")
    lines.append(f"as_of＝{_fmt_pack_val(ev.get('as_of'))}")

    print("\n".join(lines))
    if source_research:
        # 2026-09-13：完整歷史留資料層，模型只讀來源狀態和四個期間的比較。
        print("\n── 官方來源與長期比較 ──")
        for source in source_research.get("sources", []):
            print(json.dumps({k: source.get(k) for k in ("id", "label", "status", "first_date", "observation_count", "data_mode", "periods")}, ensure_ascii=False))


# ═══════════════════════════════════════════════════════════════════════════
# main
# ═══════════════════════════════════════════════════════════════════════════


def main():
    ap = argparse.ArgumentParser(
        description="市況主控台合成層 — 讀既有 latest.json／帳簿／scorecard，零 LLM、只讀不算")
    for key, default in DEFAULT_PATHS.items():
        ap.add_argument("--" + key.replace("_", "-"), default=default,
                         help=f"覆寫 {key} 路徑（缺檔測試用），預設 {default}")
    ap.add_argument("--evidence-pack", action="store_true",
                     help="只印 evidence 純文字包到 stdout（給 market-read 判讀者讀），不寫 state.json")
    args = ap.parse_args()
    paths = {key: getattr(args, key) for key in DEFAULT_PATHS}

    today = date.today()
    gaps = []

    monitor_data = _load_json(paths["monitor"], gaps, "monitor")
    score_history_data = _load_json(paths["monitor_score_history"], gaps, "monitor_score_history")
    internals_data = _load_json(paths["internals"], gaps, "internals")
    macro_calendar_data = _load_json(paths["macro_calendar"], gaps, "macro_calendar")
    read_data = _load_json(paths["read"])  # 選填（判讀尚未落地前正常缺檔），不記 gap
    source_data = _load_json(paths["source_evidence"])
    detective_data = _load_json(paths["detective"], gaps, "detective")
    flowmap_data = _load_json(paths["flowmap"], gaps, "flowmap")
    flowmap_prices_data = _load_json(paths["flowmap_prices"], gaps, "flowmap_prices")
    statlab_data = _load_json(paths["statlab"], gaps, "statlab")
    intel_data = load_latest_intel(paths["intel_dir"], gaps)
    regime_data = _load_json(paths["regime"], gaps, "regime")
    macro_clock_data = _load_json(paths["macro_clock"], gaps, "macro_clock")
    six_state_data = _load_json(paths["six_state"], gaps, "six_state")
    long_track_data = _load_json(paths["long_track"], gaps, "long_track")
    crowding_data = _load_json(paths["crowding"], gaps, "crowding")
    forecasts_rows = _load_jsonl(paths["forecasts"], gaps, "forecasts")
    decisions_rows = _load_jsonl(paths["decisions"], gaps, "decisions")
    exposure_track_data = _load_json(paths["exposure_track"])  # 缺檔另外處理訊息（見 build_exposure_rule）
    kelly_track_data = _load_json(paths["kelly_track"])  # 缺檔另外處理訊息（見 build_kelly_rule）
    scorecard_data = _load_json(paths["scorecard"], gaps, "scorecard")
    home_pulse_data = _load_json(paths["home_pulse"])  # 選填
    status_snapshot_data = _load_json(paths["status_snapshot"])  # 選填
    risk_gauge_data = _load_json(paths["risk_gauge"])  # 選填

    sources = {
        "monitor": monitor_data, "detective": detective_data, "flowmap": flowmap_data,
        "statlab": statlab_data, "intel": intel_data, "regime": regime_data,
        "macro_clock": macro_clock_data, "crowding": crowding_data, "six_state": six_state_data,
        "scorecard": scorecard_data,
    }

    # flows 提前算（K1 evidence／positioning 需要 CTA 翻轉位與波動控制階梯；
    # 原本在 fuses 前才算，這裡只是往前挪，內容邏輯不變，避免 --evidence-pack 也要跑一次 nowcast）
    flows = build_flows(flowmap_data, flowmap_prices_data, gaps)
    evidence = build_evidence(monitor_data, internals_data, score_history_data, crowding_data, flowmap_data,
                               macro_calendar_data, intel_data, flows, read_data, today, gaps,
                               long_track_data)
    source_research = attach_source_evidence(evidence, source_data, gaps)
    repair_cpi_yoy_from_official(evidence, source_data, gaps)
    read_headline, read_as_of = read_headline_fields(read_data, today)

    if args.evidence_pack:
        print_evidence_pack(evidence, source_research)
        return

    ledger_asof = ledger_as_of(forecasts_rows)
    exposure_rule, exposure_track_asof = build_exposure_rule(exposure_track_data, gaps)
    kelly_rule = build_kelly_rule(kelly_track_data, gaps)
    nowcast = build_nowcast(paths, gaps)

    environment = build_environment(regime_data, macro_clock_data, detective_data, monitor_data,
                                     score_history_data, long_track_data, today, gaps)
    council, council_summary = build_council(forecasts_rows)
    if forecasts_rows is None:
        gaps.append("forecasts.jsonl 缺檔，council／council_summary／fuses／triggers③ 連動受影響")

    fuses = build_fuses(intel_data, forecasts_rows, monitor_data, gaps, evidence.get("quotes"))
    anomalies = build_anomalies(monitor_data)
    stock_pulse = build_stock_pulse(decisions_rows, today, gaps)
    # 名單層開放命題計數（板機訊號／GRP 席位／精選榜／十倍股），供頁面「個股脈搏」顯示
    _lists = {}
    for r in (forecasts_rows or []):
        if r.get("status") == "open" and r.get("source") in STOCK_LEVEL_SOURCES and r.get("source") != "dd-verdict":
            _lists[r["source"]] = _lists.get(r["source"], 0) + 1
    stock_pulse["lists"] = _lists
    scoreboard = build_scoreboard(scorecard_data, gaps)
    triggers = build_triggers(flowmap_data, forecasts_rows, gaps)
    top_fuse = top_macro_fuse(forecasts_rows)
    read_zh = build_read_zh(council_summary, flows, top_fuse, stock_pulse, scoreboard, environment,
                             long_track_data, gaps)
    components = build_components(sources, ledger_asof, exposure_track_asof, today)
    freshness = build_freshness(sources, ledger_asof, nowcast.get("as_of"), today, long_track_data,
                                 kelly_track_data)

    as_of_candidates = [
        (monitor_data or {}).get("as_of"),
        (detective_data or {}).get("as_of"),
        (flowmap_data or {}).get("as_of"),
        (statlab_data or {}).get("as_of"),
        (intel_data or {}).get("date"),
        ((regime_data or {}).get("meta") or {}).get("data_as_of"),
        (macro_clock_data or {}).get("as_of"),
        (crowding_data or {}).get("cot_as_of"),
        ledger_asof,
        (scorecard_data or {}).get("as_of"),
        exposure_track_asof,
        (kelly_rule or {}).get("as_of"),
        nowcast.get("as_of"),
    ]
    as_of_candidates = [x for x in as_of_candidates if x]
    top_as_of = max(as_of_candidates) if as_of_candidates else today.isoformat()

    home_card = build_home_card(read_data, read_headline, read_as_of, read_zh, evidence, monitor_data,
                                home_pulse_data, environment, council_summary, flows,
                                status_snapshot_data, risk_gauge_data, top_as_of,
                                new_warnings=_new_warnings(detective_data))

    state = {
        "schema": SCHEMA,
        "as_of": top_as_of,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "components": components,
        "environment": environment,
        "council": council,
        "council_summary": council_summary,
        "flows": flows,
        "fuses": fuses,
        "anomalies": anomalies,
        "stock_pulse": stock_pulse,
        "exposure_rule": exposure_rule,
        "kelly_rule": kelly_rule,
        "scoreboard": scoreboard,
        "triggers": triggers,
        "nowcast": nowcast,
        "read_zh": read_zh,
        "freshness": freshness,
        "evidence": evidence,
        "source_research": source_research,
        "read_headline": read_headline,
        "read_as_of": read_as_of,
        "home_card": home_card,
        "gaps": gaps,
    }

    changed = write_json_if_changed(paths["out"], state)
    print(f"market-state: {'written' if changed else 'zero-churn (unchanged)'} as_of={top_as_of} -> {paths['out']}")
    print(f"  headline: {read_zh['headline']}")
    print(f"  bullets:")
    for b in read_zh["bullets"]:
        print(f"    - {b}")
    print(f"  council_summary: {json.dumps(council_summary, ensure_ascii=False)}")
    print(f"  kelly_rule: {json.dumps(kelly_rule, ensure_ascii=False)}")
    print(f"  triggers: {json.dumps(triggers, ensure_ascii=False)}")
    print(f"  stock_pulse: {json.dumps(stock_pulse, ensure_ascii=False)}")
    print(f"  nowcast.as_of={nowcast.get('as_of')} tsmom_n={len(nowcast.get('tsmom') or [])} "
          f"vrp={'ok' if nowcast.get('vrp') else 'None'} rv={'ok' if nowcast.get('rv') else 'None'}")
    print(f"  freshness: {json.dumps([[r['pipeline'], r['status']] for r in freshness], ensure_ascii=False)}")
    print(f"  evidence.quotes: {len(evidence['quotes'])} refs; read_headline={'set' if read_headline else 'None'} "
          f"read_as_of={read_as_of}")
    print(f"  gaps ({len(gaps)}):")
    for g in gaps:
        print(f"    - {g}")


if __name__ == "__main__":
    main()
