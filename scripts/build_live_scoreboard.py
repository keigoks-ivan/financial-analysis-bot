#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_live_scoreboard.py — 實單前瞻記分板（PREREG 2026-09-05）。

WHAT THIS IS
------------
凍結規格：/Users/ivanchang/v7-backtest/docs/Live_Scoreboard_Spec.md（原樣抄錄於
本檔 PREREG dict，並寫入輸出 JSON 供稽核）。三條 kill condition 都是回看歷史算
的，歷史回測數字以後不會再變；唯一會隨時間累積新證據的是實錄。本頁把 kill
condition 變成日更的前瞻記分：只用 docs/long-track-w52-adaptive/state.json 的
source=='live' 日紀錄，每月一個樣本，問「系統這個月有沒有贏過同標的的稀釋
B&H」，走與市況曝險 paper track（build_exposure_track.py）完全相同的 SPRT 淘汰
賽（復用 scripts/score_flowmap.py 的 sprt_with_latch，非另開一份可能漂移的複
製邏輯）。

不是收斂面：不產名單、不下買賣指令；判紅只是「證據累積到該檢討」，動作由持
有人決。

不做的事（PREREG）：不調 k、不調 SPRT 參數、不因回測結果改口徑；不在頁面寫
任何配置或停單建議。

輸出
----
- docs/market/data/live_scoreboard.json（機械資料，供頁面渲染與稽核）
- docs/long-track/_scoreboard_body.html（nav-less iframe 片段，嵌入
  /long-track/#live，緊接在 _body.html 之後——比照
  docs/long-track-w52-adaptive/_body.html 的既有慣例）

FAIL-SAFE：任何資料缺口／例外一律 print 警告、exit 0、兩個輸出檔完全不動
（鏡射 build_exposure_track.py／build_trend_track.py 的既有慣例）。
"""
from __future__ import annotations

import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
STATE_JSON = DOCS / "long-track-w52-adaptive" / "state.json"
OUT_JSON = DOCS / "market" / "data" / "live_scoreboard.json"
OUT_BODY = DOCS / "long-track" / "_scoreboard_body.html"
# 前一版規則（W52 × 自適應波動率）的實際前瞻紀錄，凍結在 2026-10-16；用 --w52 重建才會寫這兩個檔。
OUT_JSON_W52 = DOCS / "market" / "data" / "live_scoreboard_w52.json"
OUT_BODY_W52 = DOCS / "long-track" / "_scoreboard_w52_body.html"

sys.path.insert(0, str(ROOT / "scripts"))
import score_flowmap as _sf  # noqa: E402  (top-level imports stdlib-only; reuse SPRT helper + latch)
import update_long_track_w52_adaptive as _w52  # noqa: E402  (reuse fetch_close / band_exec_replay / WEIGHTS)
import live_rules as _lr  # noqa: E402  實盤規則正本 knowledge/live_rules.toml
import supertrend_core as _stc  # noqa: E402  正二權重 TW_L2_WEIGHT（同樣讀正本）

SCHEMA = "live-scoreboard-v0"

# ═══════════════════════════════════════════════════════════════════════
# CONFIG — PREREG 凍結（Live_Scoreboard_Spec.md；不得依單一案例調參）
# ═══════════════════════════════════════════════════════════════════════

# 2026-10-19 持有人決定：事前登記的對象是舊規則，舊規則階段凍結在新規則生效日之前（不含當天）。
# 不跟 _w52.RULE_SWITCH_DATE 連動：那個常數可用環境變數覆寫做本機測試，凍結日不能跟著動。
OLD_STAGE_END_EXCL = "2026-10-19"

MARKETS = [
    {
        "key": "us", "label": "美股", "hist_key": "history_us",
        "legs": _w52.US_TICKERS,
        "cash_ticker": "^IRX",  # 13-week T-bill 殖利率（年化 %），yfinance 直抓
        "k_cagr": 0.72, "k_mdd": 0.56,   # E-cagr/E-mdd k（US W2 主判準窗，2010 起）
    },
    {
        "key": "tw", "label": "台股", "hist_key": "history_tw",
        "legs": _w52.TW_TICKERS,
        "cash_ticker": None,  # 台股現金率＝固定 1%/年（凍結口徑，非市場利率）
        "k_cagr": 0.86, "k_mdd": 0.44,   # E-cagr/E-mdd k（TW1 主判準窗，2014 起）
    },
]

TW_CASH_ANNUAL = 0.01
BORROW_SPREAD_ANNUAL = 0.015     # 借款部分 1.5%/年
TURNOVER_COST_FRAC = 0.0007      # 7 bps
TRADING_DAYS = 252

# F5 修法（LIVE_LONGTRACK.md 一之3）：系統採用日與各市場「可用實錄」起點不是同一天
# （美股/台股實錄分別從 2026-08-14／2026-08-17 才開始，之前是 replay）；頁面必須明講
# 這裡的績效是「殘存實錄起點以來」，不是「自採用日以來」，避免誤讀為完整採用期表現。
ADOPTION_DATE = "2026-07-18"

# ═══════════════════════════════════════════════════════════════════════
# 影子帳戶 CONFIG（PREREG 凍結；v7-backtest/docs/Shadow_Tracks_Spec.md）
# ═══════════════════════════════════════════════════════════════════════
S60_K = 0.6                # S-60：同標的 50/50 B&H 固定 60% + 現金 40%
SA10_CAP = 1.0              # S-A10：cap 1.0（無槓桿），leg weight = gate × min(1, raw_ratio)
SA10_CLAMP = 50.0 * SA10_CAP  # 執行層 clamp（A2 同門檻/格，clamp 隨 cap 改為 50pp／腿）

SHADOW_DEFINITIONS = {
    "s60": "S-60：同標的 50/50 B&H 固定 60% ＋ 現金 40%，月再平衡，7 bps（保險價格頁 E-60 的事前可執行版本）。",
    "sa10": "S-A10：系統規則但 cap 1.0（無槓桿），執行層同 A2（水位兩格〔40%〕門檻／每格 20% 取整），單檔上限水位 100%。",
}

SHADOW_SPRT_TEXT = (
    "每條影子帳戶對「系統實錄」各一條 SPRT（同參數：p0=0.5／p1=0.65／α=0.05／β=0.10、"
    "n_eff floor 20；月樣本；命中＝影子帳戶月報酬 > 系統月報酬）——方向與主記分板（系統 vs "
    "稀釋基準）相反：這裡問「如果當初選了這條影子，會不會比現在的系統好」。判定：綠＝影子帳戶"
    "實錄勝過系統（回顧點的反事實證據）；紅＝系統勝過該影子；黃＝進行中。任何判定都不觸發帳本"
    "動作——影子帳戶是回顧點的資訊，不是 kill condition。"
)

K_SOURCE_NOTE = (
    "k 凍結為 Insurance_Premium_Comparison_Spec.md 的 2010 起主判準窗（US W2：E-cagr "
    "k=0.7193≈0.72／E-mdd k=0.5569≈0.56）與台股 2014 起主窗（TW1：E-cagr "
    "k=0.862≈0.86／E-mdd k=0.4377≈0.44）——results/vol_targeting/insurance_premium.json "
    "轉錄；PREREG 凍結，不隨新資料重解（比照 build_exposure_track.py RV21 gate 常數慣例）。"
)

SPRT_KILL_TEXT = (
    "SPRT（p0=0.5／p1=0.65／α=0.05／β=0.10，n_eff≥20，樣本＝逐月「系統月報酬 − 基準月報酬 "
    "> 0」命中序列）累積 LLR ≤ B(-2.2513) → accept_h0 → 實錄證據支持「系統不比稀釋好」＝"
    "kill condition (d)，登記帳本、持有人檢討；累積 LLR ≥ A(2.8904) → accept_h1 → 帳本記"
    "「前瞻證據轉正」；期間不調參、paper only 永不連實倉。"
)

PREREG = {
    "title": "實單前瞻記分板（PREREG 2026-09-05）",
    "source_doc": "v7-backtest/docs/Live_Scoreboard_Spec.md",
    "frozen_date": "2026-09-05",
    "positioning": (
        "不是回測，是 paper-track 機械層；不是收斂面：不產名單、不下買賣指令；判紅只是"
        "「證據累積到該檢討」，動作由持有人決。"
    ),
    "data": {
        "records": (
            "系統實錄：docs/long-track-w52-adaptive/state.json 的 history_us／history_tw，"
            "只取 source=='live' 的日紀錄；每日四檔的目標經 band_exec_replay（A2："
            "水位加減都差兩格才動、2026-10-30 收盤起減碼差一格就動／每格 20%／單檔上限隨規則由 150% 改 100%）得到執行層水位（＝實際該持有的部位）。"
        ),
        "daily_return_formula": (
            "系統日報酬 ＝ Σ腿 執行持股率(前一日) × 腿日報酬 ＋ 現金部分 × 現金日率（美 "
            "^IRX／台 1%） − 借款部分 × 1.5%/252 − |Δ執行持股率| × 7 bps。腿日報酬用 "
            "auto-adjust 收盤（與 live 腳本同源 fetch_close）。"
        ),
    },
    "benchmarks": {
        "definition": (
            "兩個基準（每市場，皆固定比例、每月再平衡、成本 7 bps）：B-cagr＝同標的 50/50 "
            "B&H 以現金稀釋到 k＝保險價格頁 W2 的 E-cagr k（美 0.72、台 0.86）；B-mdd＝k＝"
            "E-mdd k（美 0.56、台 0.44）。k 凍結為上述數值，不隨新資料重解。"
        ),
        "k_source": K_SOURCE_NOTE,
        "rebalance": (
            "JUDGMENT CALL：規格文件僅寫「每月再平衡」未明訂月初或月末；本檔採月末再平衡"
            "（本月最後一個 live 交易日，以當日已計入市場變動後的淨值為基礎再平衡回 k，"
            "換手成本＝|實際權重−k|×7bps×淨值）——與 build_exposure_track.py 的 60/40 基準"
            "（月初再平衡、不收成本）刻意不同，因本規格明文要求收成本，月末再平衡讓「當月"
            "報酬」與「再平衡後淨值」在同一天結算，語意較乾淨。"
        ),
    },
    "scoring": {
        "monthly_sample": "月樣本＝當月系統報酬 − 基準月報酬 > 0 為命中（依日曆月分桶，最後一個未走完的月不計）。",
        "sprt": (
            "SPRT 參數逐字沿用 scripts/score_flowmap.py：p0=0.5、p1=0.65、α=0.05、β=0.10、"
            "A=ln(18)=2.8904、B=ln(0.1/0.95)=−2.2513、n_eff floor 20；用 sprt_with_latch；"
            "兩基準各自一條 SPRT，判定以 B-mdd（同風險）為主、B-cagr 並列。"
        ),
        "verdict": {
            "green": "SPRT LLR ≥ A → 實錄支持 edge → 帳本記「前瞻證據轉正」。",
            "yellow": "進行中（樣本不足，n_eff floor 20 個月＝最快 2028 年中才可能判定）。",
            "red": "SPRT LLR ≤ B → 實錄證據支持「系統不比稀釋好」＝kill condition (d)，登記帳本、持有人檢討。",
        },
    },
    "kill_conditions": {"kill_d": SPRT_KILL_TEXT},
    "shadows": {
        "source_doc": "v7-backtest/docs/Shadow_Tracks_Spec.md",
        "positioning": (
            "10 月回顧點無論決定什麼，之後都需要前瞻的、非回測的對照：如果當初改成別的，會怎樣。"
            "兩條影子帳戶（S-60、S-A10；S-F、S-F70 已於 2026-10-19 移除，見 amendments）用同一套實錄與價格、"
            "同樣的成本，每天記、每月一個位元。不是收斂面，任何判定都不觸發帳本動作。"
        ),
        "definitions": SHADOW_DEFINITIONS,
        "coverage": "美股與台股各跑 S-60、S-A10 兩條。",
        "scoring": SHADOW_SPRT_TEXT,
        "no_ledger_action": "任何判定都不觸發帳本動作（spec 明文）——影子帳戶是回顧點的資訊，不是 kill condition。",
        "amendments": [
            {
                "date": "2026-09-10",
                "what": "新增 S-F70 影子帳戶（70% 系統實錄＋30% D1 拿掉 SPY）",
                "why": "擁有者 2026-09-10 於 /backtest/f_comfort/ 的 8 格變體表後選定 F70 為 paper 候選",
                "unchanged": "既有 S-60／S-F／S-A10 定義、SPRT 參數、判定語意全部不變；S-F70 從加入日起算，"
                             "沒有回填歷史判定",
            },
            {
                "date": "2026-09-15",
                "what": "股票腿（QQQ/SMH/0050/2330）的實單主系統加一道日線均線確認："
                        "五條件全對 cap_eff=1.5、否則退回 1.0（三個價格條件加 1% 遲滯）",
                "why": "持有人拍板：不在跌中借錢寫進規則，比事後手動減碼誠實；回測見 "
                       "rule_ledger.md「實單主系統規則鏈」修訂與 kill condition (d)(e)",
                "unchanged": "本記分板讀 state.json 的 source=='live' 實錄，2026-09-15 起這些實錄"
                             "反映的規則含均線層——SPRT 參數（k、n_eff floor、判定門檻）、四條影子帳戶"
                             "定義與判定語意全部不變；舊規則（無均線層）轉為唯讀影子 noma.html，"
                             "不進本記分板",
            },
            {
                "date": "2026-10-19",
                "what": "實單主系統規則斷點：美股改債金版（股票部分上限 100% 不借錢，另加 IEF／GLD 週線疊加）、"
                        "台股改不借錢版（上限 100%）；執行層單檔上限水位由 150% 改為 100%，現持高於新上限者生效日先拉回上限",
                "why": "持有人 2026-10-17 拍板；舊 cap 1.5 規則轉為對照線 cap15.html，每日更新、不寄信",
                "unchanged": "既有數字、事前登記的判準與 SPRT 參數一律不改寫。state.json 的 source=='live' 實錄"
                             "自 2026-10-19 起帶新規則標記，band_exec_replay 依標記回放，生效日前的執行層持股率逐筆不變。"
                             "注意：本記分板的實單 NAV 只計四檔股票，不含美股債金疊加的收益；2026-10-19 以後的實單 NAV "
                             "與前段不是同一條規則，不能連成同一條實績來解讀。事前登記的前瞻檢定針對舊規則，"
                             "新規則不另外事前登記（見下一筆舊規則階段凍結）",
            },
            {
                "date": "2026-10-19",
                "what": "舊規則階段凍結：記分板只計到 2026-10-16（新規則生效前最後一個交易日），主記分板與影子帳戶"
                        "最後計入的月份都是 2026-09；之後每天重算只會因還原價格微調，不再增加月樣本",
                "why": "持有人 2026-10-19 決定。事前登記的對象是舊規則，新規則上線後繼續累積會把兩條規則混成同一份實績",
                "unchanged": "SPRT 參數、判定門檻、影子帳戶定義、既有月樣本與判定語意全部不變；判定停在凍結時的狀態，不結案。"
                             "新規則不另外事前登記，改用規則帳本（knowledge/rule_ledger.md）2026-10-19 確認的退回條件判",
            },
            {
                "date": "2026-10-19",
                "what": "移除影子帳戶 S-F 與 S-F70，不再計算也不再顯示，兩條線的定義與計算口徑一併從 PREREG 移出。"
                        "S-F＝50% 系統實錄 NAV ＋ 50% D1（SPY／TLT／GLD／DBC 等權、E3 趨勢＋Chandelier 半倉閘門，"
                        "逐日重算）；S-F70＝70% 系統實錄 NAV ＋ 30% D1X（D1 去掉 SPY，TLT／GLD／DBC 各 1/3）；"
                        "兩條皆月再平衡、7 bps，僅美股",
                "why": "持有人 2026-10-19 決定。F 系列對照線已在 2026-10-18 歸檔停更，D1／D1X 這一籃資產不再是候選配置，"
                       "繼續記這兩條沒有可以回顧的對象",
                "unchanged": "S-60、S-A10 的定義、SPRT 參數（p0=0.5／p1=0.65／α=0.05／β=0.10、n_eff floor 20）、"
                             "命中與判定語意，以及主記分板（系統對 B-cagr／B-mdd）的計算與判定，全部不變。"
                             "S-F、S-F70 的歷史停在最後一次計算日 2026-10-16：兩條都已收 3 個月、SPRT 進行中；"
                             "累計淨值比系統高，S-F 為 2.34 pp、S-F70 為 1.55 pp。兩條線沒有結案判定，"
                             "也沒有觸發任何帳本動作；逐日序列留在本次修訂前的版本紀錄，不回填、不改寫",
            },
            {
                "date": "2026-11-04",
                "what": "實單指數部四檔自 2026-11-04 收盤的訊號起改為 Supertrend 週線＋月線（2026-11-05 第一次下單），記分板仍只計到 2026-10-16，"
                        "Supertrend 階段同樣不在這裡判",
                "why": "持有人 2026-11-04 決定。事前登記的對象是 2026-10-19 以前的舊規則；W52 規則改為對照線 w52.html 續跑",
                "unchanged": "SPRT 參數、判定門檻、影子帳戶定義、既有月樣本與判定語意全部不變；凍結日仍是 2026-10-16。"
                             "Supertrend 階段不另外事前登記；退回條件持有人 2026-11-10 訂為不設績效退回、2027-11-04 回顧只記錄，見規則帳本（knowledge/rule_ledger.md）2026-11-04",
            },
        ],
        "disclosure": (
            "影子帳戶與系統共用同一段實錄期，樣本同樣只有幾個月；它們的價值在累積，不在現在的數字。"
        ),
        "judgment_calls": {
            "sa10_clamp": (
                "S-A10「cap 1.0」翻譯為執行層單檔上限水位 100%（cap 1.0 滿載）；A2 的門檻（水位兩格＝40%）／"
                "每格 20% 逐字沿用（spec 明文「執行層 A2 同」，只有 clamp 隨 cap 改變，非另開一套"
                "執行層參數）。"
            ),
            "s60_rebalance": "S-60 直接重用主記分板既有的 build_diluted(k) 月末再平衡＋7bps 邏輯，k 固定 0.6，不走 k_cagr/k_mdd 兩個 PREREG 凍結值。",
        },
    },
    "disclosure": (
        "誠實預告：n_eff floor 20 個月＝最快 2028 年中才可能判定；本頁上線後大部分時間是"
        "「進行中」。它的價值是把每月的一個位元誠實記下來，而不是在校準點靠回測做決定。"
        "不調 k、不調 SPRT 參數、不因回測結果改口徑；不在頁面寫任何配置或停單建議。"
    ),
}


class FailSafeAbort(Exception):
    pass


def warn(msg):
    print(f"[live-scoreboard][WARN] {msg}", file=sys.stderr)


def info(msg):
    print(f"[live-scoreboard] {msg}")


def month_of(date_str):
    return date_str[:7]


def load_json(path, default=None):
    if not path.exists():
        return default
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        warn(f"could not read {path.name}: {e}")
        return default


# ═══════════════════════════════════════════════════════════════════════
# Cash rate series
# ═══════════════════════════════════════════════════════════════════════

def fetch_us_cash_series():
    """^IRX 年化殖利率（%），date -> annual_pct。JUDGMENT CALL：非交易日/缺值
    以前值 forward-fill（週頻更新的短率、缺一兩天用前值合理）。"""
    import yfinance as yf
    df = yf.download("^IRX", period="2y", progress=False, auto_adjust=False)
    if hasattr(df.columns, "get_level_values") and df.columns.nlevels > 1:
        df.columns = df.columns.get_level_values(0)
    c = df["Close"]
    if hasattr(c, "iloc") and c.ndim == 2:
        c = c.iloc[:, 0]
    out = {}
    for ts, v in c.items():
        d = ts.strftime("%Y-%m-%d") if hasattr(ts, "strftime") else str(ts)[:10]
        if v == v:  # not NaN
            out[d] = float(v)
    return out


def cash_daily_return_us(cash_series, dates_sorted, ymd):
    """回傳 ymd 當日的現金日報酬（年化%/100/252），無資料時 forward-fill 最近
    一筆 <= ymd 的年化率；完全查無資料回傳 None（記 gap，該日以 0 代替不捏造）。"""
    best = None
    for d in dates_sorted:
        if d <= ymd:
            best = cash_series[d]
        else:
            break
    if best is None:
        return None
    return (best / 100.0) / TRADING_DAYS


def fetch_usdtwd_series():
    """TWD=X 收盤（TWD per USD）。JUDGMENT CALL：直接 yfinance 即時抓，不用
    v7-backtest six_state_backtest/data/TWD_X.pkl（該檔案是 v7-backtest repo 內
    部快照、fab CI 跑不到跨 repo 路徑，且已停留在 2026-06-25 明顯落後——與
    results/vol_targeting 數字用「轉錄常數」處理的慣例不同，這裡選即時抓取因
    為匯率是連續每日變動量，轉成一次性常數會系統性失真）。"""
    import yfinance as yf
    df = yf.download("TWD=X", period="2y", progress=False, auto_adjust=False)
    if hasattr(df.columns, "get_level_values") and df.columns.nlevels > 1:
        df.columns = df.columns.get_level_values(0)
    c = df["Close"]
    if hasattr(c, "iloc") and c.ndim == 2:
        c = c.iloc[:, 0]
    out = {}
    for ts, v in c.items():
        d = ts.strftime("%Y-%m-%d") if hasattr(ts, "strftime") else str(ts)[:10]
        if v == v:
            out[d] = float(v)
    return out


def px_at_or_before(series_dict, dates_sorted, ymd):
    best = None
    for d in dates_sorted:
        if d <= ymd:
            best = series_dict[d]
        else:
            break
    return best


# ═══════════════════════════════════════════════════════════════════════
# 影子帳戶：S-A10 執行層重放（同 A2 band/grid，clamp 隨 cap 改變）
# ═══════════════════════════════════════════════════════════════════════

def _next_weekday(ds: str) -> str:
    """資料日的下一個平日（不查休市日），最新一筆水位變化還沒有下一個交易日時用。"""
    d = date.fromisoformat(ds) + timedelta(days=1)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d.isoformat()


def band_exec_replay_capped(history, legs, weights, clamp):
    """S-A10：對每腿逐日重放執行層，target 用「系統規則但 cap 1.0」——
    weights[t] × (1 if gate else 0) × min(1.0, raw_ratio) × 100（pp）——取代
    _w52.band_exec_replay 用的 final_pct（cap 1.5）。band/grid 逐字沿用 A2
    （_w52.EXEC_BAND=20pp／_w52.EXEC_GRID=10%），只有 clamp 隨 cap 改變。"""
    executed = {t: [] for t in legs}
    cur = {t: 0.0 for t in legs}
    for r in history:
        for t in legs:
            tk = r["tickers"][t]
            gate = bool(tk["gate"])
            raw = float(tk["raw_ratio"])
            target = weights[t] * 100.0 * (1.0 if gate else 0.0) * min(1.0, raw)
            if abs(target - cur[t]) >= _w52.EXEC_BAND:
                new = min(round(target / _w52.EXEC_GRID) * _w52.EXEC_GRID, clamp)
                cur[t] = new
            executed[t].append(cur[t])
    return executed


def leg_daily_returns_generic(mkt, legs, history, live_dates, date_to_idx, executed,
                              px, px_dates, cash_series, cash_dates, gaps, tag):
    """逐字對齊 build_market() 內系統本身 nav_sys 迴圈的日報酬公式，改參數化
    executed 讓 S-A10 可重用同一套簿記（腿報酬×前日執行率＋現金×剩餘比例－借款
    利差×超額比例－換手成本×7bps）。獨立於 build_market 之外，供影子帳戶重用，
    不動 build_market 原本的迴圈（風險最低的加法式改動）。"""
    rows = []
    for d in live_dates:
        idx = date_to_idx[d]
        if idx == 0:
            rows.append({"date": d, "ret": 0.0})
            continue
        prev_row = history[idx - 1]
        prev_d = prev_row["date"]
        exec_prev = {t: executed[t][idx - 1] for t in legs}
        exec_now = {t: executed[t][idx] for t in legs}
        sum_exec_prev = sum(exec_prev.values()) / 100.0

        r_leg = {}
        ok = True
        for t in legs:
            p_now = px[t].get(d) or px_at_or_before(px[t], px_dates[t], d)
            p_prev = px[t].get(prev_d) or px_at_or_before(px[t], px_dates[t], prev_d)
            if p_now is None or p_prev is None or p_prev == 0:
                gaps.append({"market": mkt["key"], "date": d,
                             "reason": f"[{tag}] {t} 缺 {prev_d}→{d} 收盤價，本日報酬計為 0"})
                ok = False
                break
            r_leg[t] = p_now / p_prev - 1.0
        if not ok:
            rows.append({"date": d, "ret": 0.0})
            continue

        if mkt["cash_ticker"] == "^IRX":
            r_cash = cash_daily_return_us(cash_series, cash_dates, d)
            if r_cash is None:
                r_cash = 0.0
        else:
            r_cash = TW_CASH_ANNUAL / TRADING_DAYS

        r_leg_contrib = sum((exec_prev[t] / 100.0) * r_leg[t] for t in legs)
        # F2 修法（LIVE_LONGTRACK.md 一之5）：cash_frac 不再 clip 在 0——曝險 >100% 時
        # cash_frac 為負，代表「借款部位」，借款部位要付 r_cash（現金/資金基準利率）
        # 再加 spread，逐字對齊權威回測 run_w52_adaptive_leverage.leg_nav()（eng() 內建
        # 現金利率計息＋另扣 spread 兩層）；之前 clip 在 0 會讓借款部位漏付 r_cash，
        # 只扣了 spread。borrow_frac 只用來另計 spread（未隨曝險比例縮放的固定利差）。
        cash_frac = 1.0 - sum_exec_prev
        borrow_frac = max(0.0, sum_exec_prev - 1.0)
        turnover_frac = sum(abs(exec_now[t] - exec_prev[t]) for t in legs) / 100.0

        r = (r_leg_contrib + cash_frac * r_cash
             - borrow_frac * (BORROW_SPREAD_ANNUAL / TRADING_DAYS)
             - turnover_frac * TURNOVER_COST_FRAC)
        rows.append({"date": d, "ret": r})
    return rows


def nav_from_returns(rows, inception):
    nav = 100.0
    out = []
    for row in rows:
        if row["date"] != inception:
            nav *= (1.0 + row["ret"])
        out.append({"date": row["date"], "nav": round(nav, 4)})
    return out


# ═══════════════════════════════════════════════════════════════════════
# Per-market build
# ═══════════════════════════════════════════════════════════════════════

def build_market(mkt, state, gaps, judgment_calls):
    key, legs, hist_key = mkt["key"], mkt["legs"], mkt["hist_key"]
    history = state.get(hist_key) or []
    if not history:
        # F4(a) 修法（LIVE_LONGTRACK.md 一之7）：績效必要輸入缺失時非零退出、不覆寫既有
        # 頁——原本 return None 會讓呼叫端把該市場記為 None、另一市場仍照常寫出新頁。
        raise FailSafeAbort(f"[{key}] state.json 缺 {hist_key}")

    history = sorted(history, key=lambda r: r["date"])
    live_rows = [r for r in history if r.get("source") == "live"]
    # 舊規則階段凍結：只計新規則生效日之前的實錄（最後一天 2026-10-16）。10 月因此成為
    # 未走完的月，不進月樣本，SPRT 最後計入的月份是 2026-09。
    live_rows = [r for r in live_rows if r["date"] < OLD_STAGE_END_EXCL]
    if not live_rows:
        raise FailSafeAbort(f"[{key}] 尚無 source=='live' 日紀錄，NAV 簿記無法起算（F4a）")

    inception = live_rows[0]["date"]
    data_through = live_rows[-1]["date"]

    # 執行層持股率：對「全史」（回放+實錄）重放 band_exec_replay，取得連續的
    # executed 狀態（實錄第一天之前的執行層延續自回放段，這是實際會被沿用的
    # 起始持股率，不是憑空 0）——逐字沿用 update_long_track_w52_adaptive.py。
    exec_replay = _w52.band_exec_replay(history, legs)
    executed = exec_replay["executed"]  # {leg: [pct,...]} aligned to history order
    date_to_idx = {r["date"]: i for i, r in enumerate(history)}

    # 腿收盤價（auto-adjust，與 live 腳本同源）
    px = {}
    for t in legs:
        s = _w52.fetch_close(t)
        px[t] = {ts.strftime("%Y-%m-%d"): float(c) for ts, c in s.items()}
    px_dates = {t: sorted(px[t].keys()) for t in legs}

    # 現金日率
    if mkt["cash_ticker"] == "^IRX":
        cash_series = fetch_us_cash_series()
        cash_dates = sorted(cash_series.keys())
    else:
        cash_series, cash_dates = None, None

    live_dates = [r["date"] for r in live_rows]

    nav_sys = []
    exec_events = []
    for i, d in enumerate(live_dates):
        idx = date_to_idx[d]
        if idx == 0:
            gaps.append({"market": key, "date": d, "reason": "無前一日可算 t-1 執行層，設為 inception baseline"})
            nav_sys.append({"date": d, "ret": 0.0})
            continue
        prev_row = history[idx - 1]
        prev_d = prev_row["date"]

        exec_prev = {t: executed[t][idx - 1] for t in legs}
        exec_now = {t: executed[t][idx] for t in legs}
        sum_exec_prev = sum(exec_prev.values()) / 100.0

        r_leg = {}
        for t in legs:
            p_now = px[t].get(d) or px_at_or_before(px[t], px_dates[t], d)
            p_prev = px[t].get(prev_d) or px_at_or_before(px[t], px_dates[t], prev_d)
            if p_now is None or p_prev is None or p_prev == 0:
                # F4(a) 修法（LIVE_LONGTRACK.md 一之7）：缺腿收盤價是績效必要輸入缺失，
                # 原本靜默記本日報酬 0 後仍寫出新頁；改為非零退出、不覆寫既有頁。
                raise FailSafeAbort(f"[{key}] {t} 缺 {prev_d}→{d} 收盤價，績效必要輸入缺失")
            r_leg[t] = p_now / p_prev - 1.0

        if mkt["cash_ticker"] == "^IRX":
            r_cash = cash_daily_return_us(cash_series, cash_dates, d)
            if r_cash is None:
                # F4(a) 修法（同上）：現金日率是 r_sys 必要輸入之一，原本靜默記 0；
                # 改為非零退出、不覆寫既有頁。
                raise FailSafeAbort(f"[{key}] ^IRX 查無 <= {d} 現金利率資料，績效必要輸入缺失")
        else:
            r_cash = TW_CASH_ANNUAL / TRADING_DAYS

        r_leg_contrib = sum((exec_prev[t] / 100.0) * r_leg[t] for t in legs)
        # F2 修法（LIVE_LONGTRACK.md 一之5）：cash_frac 不再 clip 在 0——曝險 >100% 時
        # cash_frac 為負，代表「借款部位」，借款部位要付 r_cash（現金/資金基準利率）
        # 再加 spread，逐字對齊權威回測 run_w52_adaptive_leverage.leg_nav()（eng() 內建
        # 現金利率計息＋另扣 spread 兩層）；之前 clip 在 0 會讓借款部位漏付 r_cash，
        # 只扣了 spread。borrow_frac 只用來另計 spread（未隨曝險比例縮放的固定利差）。
        cash_frac = 1.0 - sum_exec_prev
        borrow_frac = max(0.0, sum_exec_prev - 1.0)
        turnover_frac = sum(abs(exec_now[t] - exec_prev[t]) for t in legs) / 100.0

        r_sys = (r_leg_contrib + cash_frac * r_cash
                 - borrow_frac * (BORROW_SPREAD_ANNUAL / TRADING_DAYS)
                 - turnover_frac * TURNOVER_COST_FRAC)
        nav_sys.append({"date": d, "ret": r_sys, "exec_prev": exec_prev, "exec_now": exec_now,
                        "r_leg": r_leg, "r_cash": r_cash, "turnover_frac": turnover_frac})

    # exec-change events within live window（供頁面顯示；沿用 band_exec_replay 全史事件、篩 live 窗）
    exec_events = [e for e in exec_replay["events"] if e["date"] >= inception]

    # NAV 序列（inception=100）
    nav_series = []
    nav = 100.0
    for row in nav_sys:
        if row["date"] != inception:
            nav *= (1.0 + row["ret"])
        nav_series.append({"date": row["date"], "nav": round(nav, 4)})

    # 基準：raw B&H（50/50，不再平衡）＋ B-cagr／B-mdd（50/50 稀釋到 k，月末再平衡，7bps 成本）
    p0 = {t: (px[t].get(inception) or px_at_or_before(px[t], px_dates[t], inception)) for t in legs}
    if any(v is None for v in p0.values()):
        # F4(a) 修法（LIVE_LONGTRACK.md 一之7）：基準序列是 SPRT 判準的另一半輸入，
        # inception 日缺腿收盤價原本會讓基準留空、系統序列仍照常寫出；改為非零退出。
        raise FailSafeAbort(f"[{key}] inception 日（{inception}）缺腿收盤價，無法建基準序列")

    raw_units = {t: 50.0 / p0[t] for t in legs}
    raw_bh = []
    for d in live_dates:
        v = sum(raw_units[t] * (px[t].get(d) or px_at_or_before(px[t], px_dates[t], d)) for t in legs)
        raw_bh.append({"date": d, "nav": round(v, 4)})

    def build_diluted(k):
        out = []
        basket_units = {t: (k * 100.0 / len(legs)) / p0[t] for t in legs}
        cash = (1.0 - k) * 100.0
        prev_d = inception
        for i, d in enumerate(live_dates):
            if d == inception:
                out.append({"date": d, "nav": 100.0})
                prev_d = d
                continue
            basket_val = sum(basket_units[t] * (px[t].get(d) or px_at_or_before(px[t], px_dates[t], d)) for t in legs)
            if mkt["cash_ticker"] == "^IRX":
                r_c = cash_daily_return_us(cash_series, cash_dates, d)
                if r_c is None:
                    # F4(a) 修法（同上）：基準腿的現金日率缺值原本連 gap 都不記、直接
                    # 靜默當 0；同樣是績效必要輸入缺失，改為非零退出。
                    raise FailSafeAbort(f"[{key}] ^IRX 查無 <= {d} 現金利率資料（基準稀釋腿），績效必要輸入缺失")
            else:
                r_c = TW_CASH_ANNUAL / TRADING_DAYS
            cash = cash * (1.0 + r_c)
            nav_pre = basket_val + cash
            is_month_end = (i == len(live_dates) - 1) or (month_of(live_dates[i + 1]) != month_of(d))
            if is_month_end and nav_pre > 0:
                actual_basket_frac = basket_val / nav_pre
                turnover = abs(k - actual_basket_frac)
                cost = turnover * TURNOVER_COST_FRAC * nav_pre
                nav_post = nav_pre - cost
                basket_units = {t: (k * nav_post / len(legs)) / (px[t].get(d) or px_at_or_before(px[t], px_dates[t], d)) for t in legs}
                cash = (1.0 - k) * nav_post
                out.append({"date": d, "nav": round(nav_post, 4)})
            else:
                out.append({"date": d, "nav": round(nav_pre, 4)})
            prev_d = d
        return out

    b_cagr = build_diluted(mkt["k_cagr"])
    b_mdd = build_diluted(mkt["k_mdd"])
    nav_s60 = build_diluted(S60_K)   # S-60：同標的 50/50 B&H 固定 60%＋現金 40%，重用同一套月末再平衡＋7bps 邏輯

    # 影子帳戶 S-A10：系統規則但 cap 1.0（無槓桿），執行層同 A2、clamp 改 50pp／腿。
    executed_a10 = band_exec_replay_capped(history, legs, _w52.WEIGHTS, SA10_CLAMP)
    a10_rows = leg_daily_returns_generic(mkt, legs, history, live_dates, date_to_idx,
                                        executed_a10, px, px_dates, cash_series, cash_dates,
                                        gaps, tag="S-A10")
    nav_a10 = nav_from_returns(a10_rows, inception)
    a10_last_exec_pct = {t: executed_a10[t][-1] for t in legs}

    monthly_samples_cagr, n_closed_cagr = compute_monthly_samples(nav_series, b_cagr)
    monthly_samples_mdd, n_closed_mdd = compute_monthly_samples(nav_series, b_mdd)

    prior = (state.get("_live_scoreboard_prior") or {}).get(key, {})
    sprt_cagr = build_sprt_block(monthly_samples_cagr, prior.get("sprt_cagr"))
    sprt_mdd = build_sprt_block(monthly_samples_mdd, prior.get("sprt_mdd"))

    cur_dd_sys = current_drawdown_pct(nav_series)
    cum_diff_cagr = (nav_series[-1]["nav"] - b_cagr[-1]["nav"]) if (nav_series and b_cagr) else None
    cum_diff_mdd = (nav_series[-1]["nav"] - b_mdd[-1]["nav"]) if (nav_series and b_mdd) else None

    return {
        "market": key, "label": mkt["label"], "legs": legs,
        "inception": inception, "data_through": data_through,
        "n_live_days": len(live_rows),
        "nav_sys": nav_series, "nav_b_cagr": b_cagr, "nav_b_mdd": b_mdd, "nav_raw_bh": raw_bh,
        "exec_events": exec_events,
        "monthly_samples_cagr": monthly_samples_cagr, "monthly_samples_mdd": monthly_samples_mdd,
        "n_closed_months": n_closed_mdd,
        "sprt_b_cagr": sprt_cagr, "sprt_b_mdd": sprt_mdd,
        "current_dd_pct": cur_dd_sys,
        "cum_diff_vs_b_cagr": round(cum_diff_cagr, 4) if cum_diff_cagr is not None else None,
        "cum_diff_vs_b_mdd": round(cum_diff_mdd, 4) if cum_diff_mdd is not None else None,
        # 供影子帳戶重用（不進既有渲染/既有下游，純加法）：
        "sys_returns_by_date": {row["date"]: row["ret"] for row in nav_sys},
        "nav_s60": nav_s60,
        "nav_a10": nav_a10,
        "a10_last_exec_pct": a10_last_exec_pct,
    }


def compute_monthly_samples(nav_series, bench_series):
    """依日曆月分桶（同 build_exposure_track.py 慣例），最後未走完的月不計。"""
    if not nav_series or not bench_series:
        return [], 0
    bench_by_date = {r["date"]: r["nav"] for r in bench_series}
    by_month = {}
    order = []
    for row in nav_series:
        m = month_of(row["date"])
        if row["date"] not in bench_by_date:
            continue
        if m not in by_month:
            order.append(m)
        by_month[m] = {"sys": row["nav"], "bench": bench_by_date[row["date"]]}
    closed_months = order[:-1] if len(order) >= 1 else []
    samples = []
    for i in range(1, len(closed_months)):
        m_prev, m_cur = closed_months[i - 1], closed_months[i]
        row_prev, row_cur = by_month[m_prev], by_month[m_cur]
        ret_sys = row_cur["sys"] / row_prev["sys"] - 1.0
        ret_bench = row_cur["bench"] / row_prev["bench"] - 1.0
        hit = (ret_sys - ret_bench) > 1e-12
        samples.append({
            "month": m_cur, "ret_sys_pct": round(ret_sys * 100, 4),
            "ret_bench_pct": round(ret_bench * 100, 4), "hit": bool(hit),
        })
    return samples, len(closed_months)


def build_sprt_block(samples, prior_sprt):
    hit_seq = [s["hit"] for s in samples]
    sprt = _sf.sprt_with_latch(hit_seq, prior_sprt)
    status = _sf.SPRT_STATE_TO_STATUS[sprt["state"]]
    status_label = _sf.sprt_status_label(status, sprt, len(hit_seq))
    return {**sprt, "status": status, "status_label": status_label,
            "n_required": _sf.SPRT_N_EFF_FLOOR, "samples": samples}


def current_drawdown_pct(nav_series):
    if not nav_series:
        return None
    peak = None
    for row in nav_series:
        v = row["nav"]
        if peak is None or v > peak:
            peak = v
    last = nav_series[-1]["nav"]
    return round((last / peak - 1.0) * 100, 4) if peak else 0.0


# ═══════════════════════════════════════════════════════════════════════
# 回測先驗（保險價格頁 W2 月勝率）——不捏造，查無月度序列就寫「未計算」
# ═══════════════════════════════════════════════════════════════════════

def load_backtest_prior(gaps):
    path = Path("/Users/ivanchang/v7-backtest/results/vol_targeting/insurance_premium.json")
    data = load_json(path)
    if not data:
        gaps.append({"reason": "results/vol_targeting/insurance_premium.json 讀不到（跨 repo 路徑，"
                                "CI 環境本來就不會有 v7-backtest checkout），回測先驗一律標未計算"})
        return "未計算（insurance_premium.json 無月度序列可供計算月勝率，查無則不捏造）"
    w2 = (data.get("us_windows") or {}).get("W2") or {}
    if "monthly" not in w2 and "monthly_series" not in w2:
        gaps.append({"reason": "insurance_premium.json us_windows.W2 無 monthly/monthly_series 欄位，"
                                "無法計算月勝率，回測先驗標「未計算」而非捏造"})
        return "未計算（insurance_premium.json 的 W2 窗只有彙總統計，無月度序列可供計算月勝率）"
    return "未計算（月度序列欄位存在但本檔尚未實作抽取邏輯，保守標未計算而非估算）"


# ═══════════════════════════════════════════════════════════════════════
# 兩市場合併（TWD，50/50 月再平衡）
# ═══════════════════════════════════════════════════════════════════════

def build_shadow_block(shadow_key, mkt, shadow_nav, prior_sprt):
    """一條影子帳戶對「系統實錄」的月度比較與 SPRT——命中＝影子帳戶月報酬 > 系統
    月報酬（方向與主記分板相反），逐字重用 compute_monthly_samples/build_sprt_block
    （nav_series 傳影子帳戶、bench_series 傳系統，函式本身語意不變，只是誰當
    「基準」互換）。"""
    samples, n_closed = compute_monthly_samples(shadow_nav, mkt["nav_sys"])
    sprt = build_sprt_block(samples, prior_sprt)
    cum_diff = (shadow_nav[-1]["nav"] - mkt["nav_sys"][-1]["nav"]) if (shadow_nav and mkt["nav_sys"]) else None
    return {
        "definition": SHADOW_DEFINITIONS[shadow_key],
        "nav": shadow_nav,
        "monthly_samples": samples,
        "n_closed_months": n_closed,
        "sprt": sprt,
        "cum_diff_vs_sys": round(cum_diff, 4) if cum_diff is not None else None,
    }


def build_shadows_for_market(mk, m, prior_shadow_mk, gaps, judgment_calls):
    out = {}
    for shadow_key, nav_field in (("s60", "nav_s60"), ("sa10", "nav_a10")):
        nav_series = m.get(nav_field) or []
        if not nav_series:
            gaps.append({"market": mk, "reason": f"{shadow_key} 缺 NAV 序列，跳過"})
            continue
        prior_sprt = (prior_shadow_mk.get(shadow_key) or {}).get("sprt")
        out[shadow_key] = build_shadow_block(shadow_key, m, nav_series, prior_sprt)
    return out


def build_combined_twd(mkt_us, mkt_tw, gaps, judgment_calls):
    if not mkt_us or not mkt_tw:
        gaps.append({"reason": "美或台任一市場區塊缺失，無法建合併 TWD 序列"})
        return None
    fx = fetch_usdtwd_series()
    fx_dates = sorted(fx.keys())

    us_by_date = {r["date"]: r["nav"] for r in mkt_us["nav_sys"]}
    tw_by_date = {r["date"]: r["nav"] for r in mkt_tw["nav_sys"]}
    start = max(mkt_us["inception"], mkt_tw["inception"])
    all_dates = sorted(set(d for d in us_by_date if d >= start) | set(d for d in tw_by_date if d >= start))
    if not all_dates:
        gaps.append({"reason": "美台實錄無重疊日期，合併序列留空"})
        return None

    judgment_calls.append(
        "合併 TWD 序列的曆日對齊：JUDGMENT CALL——美台交易日曆不同（假日不同），"
        "取兩市場 live 日期聯集，缺當日紀錄的一側該日視為報酬 0（維持前一淨值），"
        "非捏造報酬、只是「當天沒有新資訊就不動」。"
    )

    fx0 = px_at_or_before(fx, fx_dates, start)
    if fx0 is None:
        gaps.append({"reason": "起始日查無 USDTWD 匯率，合併序列留空"})
        return None

    us_units = 0.5 * 100.0  # TWD-denominated notional at start (美腿以 fx0 換算)
    tw_units_nav = 0.5 * 100.0
    # F3 修法（LIVE_LONGTRACK.md 一之6）：改成各市場各自保存「上一個有新資料的
    # NAV」，不再共用聯集曆的 prev_d——原本 prev_d 每個聯集日期都往前推進，若某市場
    # 當天沒有紀錄（例如台股開市美股休市），下一個該市場真正交易日查
    # us_by_date[prev_d] 會落空、整段報酬（從上一個真正交易日到恢復日）直接消失並
    # 計為 0；改為各腿只在自己有新資料時才更新報酬與 last_nav，缺資料的日子沿用上一個
    # 有效值、不動報酬（維持前一淨值，非捏造），恢復交易那天用真正的上一個有效值算，
    # 報酬就不會被吃掉。
    us_last_nav = us_by_date.get(start, 100.0)
    tw_last_nav = tw_by_date.get(start, 100.0)
    fx_prev = fx0

    combined = [{"date": start, "nav": 100.0}]
    nav = 100.0
    for d in all_dates[1:]:
        us_nav_now = us_by_date.get(d)
        if us_nav_now is not None:
            us_ret = us_nav_now / us_last_nav - 1.0
            us_last_nav = us_nav_now
        else:
            us_ret = 0.0
        fx_now = px_at_or_before(fx, fx_dates, d) or fx_prev
        fx_ret = (fx_now / fx_prev - 1.0) if fx_prev else 0.0
        r_us_twd = (1.0 + us_ret) * (1.0 + fx_ret) - 1.0

        tw_nav_now = tw_by_date.get(d)
        if tw_nav_now is not None:
            r_tw = tw_nav_now / tw_last_nav - 1.0
            tw_last_nav = tw_nav_now
        else:
            r_tw = 0.0

        us_val = us_units * (1.0 + r_us_twd)
        tw_val = tw_units_nav * (1.0 + r_tw)
        nav_pre = us_val + tw_val
        is_month_end = (d == all_dates[-1]) or (month_of(all_dates[all_dates.index(d) + 1]) != month_of(d))
        if is_month_end and nav_pre > 0:
            turnover = abs(0.5 - us_val / nav_pre)
            cost = turnover * TURNOVER_COST_FRAC * nav_pre
            nav_post = nav_pre - cost
            us_units, tw_units_nav = 0.5 * nav_post, 0.5 * nav_post
            nav = nav_post
        else:
            us_units, tw_units_nav = us_val, tw_val
            nav = nav_pre
        combined.append({"date": d, "nav": round(nav, 4)})
        fx_prev = fx_now

    return {"nav_series": combined, "note": "50/50 月再平衡（TWD 計價，美腿含 USDTWD 匯率報酬），供附帶顯示，不進 SPRT 判定。"}


# ═══════════════════════════════════════════════════════════════════════
# Supertrend 版記分板：水位用 supertrend_core 逐日回推（只用已收完的 K 棒），
# 之後走與上面相同的日報酬簿記、稀釋基準、月樣本、SPRT。
# ═══════════════════════════════════════════════════════════════════════

ST_SYMBOL = {"QQQ": "QQQ", "SMH": "SMH", "IEF": "IEF", "GLD": "GLD", "0050": "0050.TW", "2330": "2330.TW"}
ST_START = "2026-07-17"          # 記分板原本的起算日（兩市場相同）
ST_AXIS_FROM = "2026-07-06"      # 起算日之前多取幾天，讓起算日有「前一日」錨點
ST_OVERLAY = ["IEF", "GLD"]      # 只有美股
ST_OVERLAY_SCALE = _lr.param("params.overlay.max_weight")   # 債金上限：每檔最多 20%，水位 100／70／30／0 → 20／14／6／0
ST_L2 = "00631L"                 # 台股正二：只看 0050 週線，資料日 >= TW_L2_CUTOVER_DATE 才持有，占指數部 20%（水位 × ST_L2_SCALE）
ST_L2_SCALE = _stc.TW_L2_WEIGHT   # 正二權重（正本 tw-l2 那條改動）；跟債金上限是兩個來源，數值現在剛好都是 0.2
ST_LABEL = "2026-11-04 以前為照規則回推，之後為實際紀錄。"

PREREG_ST = {
    "title": "實單前瞻記分板",
    "rule": ("美股 QQQ 70／SMH 30（2026-11-04 收盤訊號起，之前各半）、台股 00631L 20%／0050 40%／2330 40%（2026-11-10 收盤訊號起，之前 0050／2330 各半；00631L 只看 0050 週線：週線多水位 100、週線空 0；2026-11-19 收盤訊號起台股不再有下軌接回）；每檔水位＝0.7×週線 Supertrend＋0.3×月線 Supertrend，"
             "只做多，水位 100／70／30／0%（下軌接回自 2026-11-19 收盤訊號起美台都拿掉，之前美股接回期間另有 50%）。美股另加 IEF／GLD，各最多 20%（水位 20／14／6／0%）。"
             "美股 ATR 14／倍數 3，台股 ATR 14／倍數 2。訊號日收盤判定（只用已收完的週線、月線），下一個交易日調到目標水位。"),
    "labeling": ST_LABEL,
    "daily_return_formula": ("系統日報酬 ＝ Σ腿 持股率(前一日) × 腿日報酬 ＋ 現金部分 × 現金日率（美 ^IRX／台 1%） "
                             "− 借款部分 × 1.5%/252 − |Δ持股率| × 7 bps。腿日報酬用還原收盤價。"),
    "benchmarks": PREREG["benchmarks"],
    "scoring": PREREG["scoring"],
    "shadows": {
        "definitions": {"s60": SHADOW_DEFINITIONS["s60"]},
        "scoring": SHADOW_SPRT_TEXT,
    },
    "disclosure": "樣本只有幾個月，n_eff 20 個月以前一律「進行中」；本頁不寫任何配置或停單建議。",
}


def _fetch_adj_close(sym):
    import yfinance as yf
    df = yf.download(sym, period="3y", progress=False, auto_adjust=True)
    if hasattr(df.columns, "get_level_values"):
        df.columns = df.columns.get_level_values(0)
    c = df["Close"].dropna()
    if getattr(c.index, "tz", None) is not None:
        c.index = c.index.tz_localize(None)
    return c


def st_level_series(sym_key, axis_dates, takeback=False):
    """回傳 {日期: 水位%}（100／70／30／0；takeback=True 的股票腿在下軌接回期間為 50），日期 d 的水位只用 d 當天已收完的週線、月線。
    下軌接回（supertrend_core.takeback_daily，訊號日 >= BB_TAKEBACK_CUTOVER_DATE 才套用）只給指數部股票腿，債金疊加不用。"""
    import supertrend_core as stc
    sym = ST_SYMBOL[sym_key]
    ohlc, _notes = stc.fetch_ohlc(sym)
    n, f = stc.ST_PARAMS[sym]
    frames = stc.make_frames(ohlc, n, f)
    import pandas as pd
    out = {}
    for d in axis_dates:
        st = stc.state_asof(frames, pd.Timestamp(d))
        if not st.get("week") or not st.get("month"):
            raise FailSafeAbort(f"{sym} 在 {d} 還沒有完整的週線／月線 Supertrend")
        out[d] = stc.level_pct(st["week"]["dir"], st["month"]["dir"])
    if takeback and out:
        tb = stc.takeback_daily(frames, pd.DatetimeIndex([pd.Timestamp(d) for d in out]), ticker=sym)
        for d, v in zip(list(out), tb.values):
            if v == v:
                out[d] = int(v)
    last = ohlc.index[-1].strftime("%Y-%m-%d")
    return out, last


def l2_level_series(axis_dates):
    """台股正二的水位 {日期: 水位%}（生效日前 0）。訊號只用 0050 已收完的週線（supertrend_core.l2_daily）。"""
    import pandas as pd
    import supertrend_core as stc
    ohlc, _notes = stc.fetch_ohlc("0050.TW")
    frames = stc.make_frames(ohlc, *stc.ST_PARAMS["0050.TW"])
    v = stc.l2_daily(frames, pd.DatetimeIndex([pd.Timestamp(d) for d in axis_dates]))
    return {d: int(x) for d, x in zip(axis_dates, v.values)}, ohlc.index[-1].strftime("%Y-%m-%d")


def _st_extra_scale(t):
    """指數部股票腿以外的縮放：正二用正二權重，債金用債金上限。"""
    return ST_L2_SCALE if t == ST_L2 else ST_OVERLAY_SCALE


def _st_leg_weight(t, ds):
    """該股票腿占各市場指數部的權重（與 update_long_track_w52_adaptive.wt 同一來源 supertrend_core.leg_weights）。"""
    import supertrend_core as stc
    return stc.leg_weights(ds)[ST_SYMBOL[t]]


def build_market_st(mkt, gaps, judgment_calls):
    key, legs = mkt["key"], mkt["legs"]
    overlay = ST_OVERLAY if key == "us" else [ST_L2]
    all_legs = list(legs) + overlay

    px = {}
    for t in all_legs:
        sr = _w52.fetch_close(t) if t in _w52.YF_SYMBOL else _fetch_adj_close(f"{t}.TW" if t == ST_L2 else t)
        px[t] = {ts.strftime("%Y-%m-%d"): float(c) for ts, c in sr.items()}
    px_dates = {t: sorted(px[t].keys()) for t in all_legs}

    common = set(px[all_legs[0]])
    for t in all_legs[1:]:
        common &= set(px[t])
    axis = sorted(d for d in common if d >= ST_AXIS_FROM)

    levels, ohlc_last = {}, []
    for t in all_legs:
        levels[t], last = l2_level_series(axis) if t == ST_L2 else st_level_series(t, axis, takeback=t in legs)
        ohlc_last.append(last)
    end = min([axis[-1]] + ohlc_last)
    axis = [d for d in axis if d <= end]
    if ST_START not in axis:
        raise FailSafeAbort(f"[{key}] 起算日 {ST_START} 不在交易日序列內")

    # 持股率（%）：股票腿 ＝ 權重 × 水位（權重見 _st_leg_weight，100 × 權重＝單檔滿載 pp）；債金腿 ＝ 20% × 水位。
    # 位置 i 的持股率＝前一個交易日收盤的訊號，在第 i 日收盤調到位（下一個交易日成交）。
    executed = {}
    for t in all_legs:
        seq = []
        for i, d in enumerate(axis):
            sig_d = axis[i - 1] if i > 0 else d
            if t in legs:
                # 股票腿占指數部權重依訊號日分段：< 2026-11-04 各 0.5；之後 supertrend_core.leg_weights（美股 QQQ 0.7／SMH 0.3，台股不變）
                scale = _st_leg_weight(t, sig_d)
            else:
                scale = _st_extra_scale(t) * 100.0 / 100.0
            seq.append(levels[t][sig_d] * scale)
        executed[t] = seq

    history = [{"date": d} for d in axis]
    date_to_idx = {d: i for i, d in enumerate(axis)}
    live_dates = [d for d in axis if d >= ST_START]
    inception, data_through = live_dates[0], live_dates[-1]

    if mkt["cash_ticker"] == "^IRX":
        cash_series = fetch_us_cash_series()
        cash_dates = sorted(cash_series.keys())
    else:
        cash_series, cash_dates = None, None

    gaps_before = len(gaps)
    rows = leg_daily_returns_generic(mkt, all_legs, history, live_dates, date_to_idx, executed,
                                     px, px_dates, cash_series, cash_dates, gaps, tag="ST")
    if len(gaps) > gaps_before:
        raise FailSafeAbort(f"[{key}] 缺腿收盤價：{gaps[gaps_before]['reason']}")
    nav_series = nav_from_returns(rows, inception)

    # 水位變化事件（顯示用）：from/to 存成「顯示值÷2」，與舊版 render 的 ×2 對齊
    exec_events = []
    for t in all_legs:
        prev = None
        for i, d in enumerate(axis):
            v = levels[t][d]
            if prev is not None and v != prev and d >= inception:
                exec_events.append({"date": axis[i + 1] if i + 1 < len(axis) else _next_weekday(d), "leg": t,
                                    "from": prev * (0.5 if t in legs else _st_extra_scale(t) * 0.5) ,
                                    "to": v * (0.5 if t in legs else _st_extra_scale(t) * 0.5)})
            prev = v
    exec_events.sort(key=lambda e: e["date"])

    # 基準：與舊版相同（50/50 B&H，稀釋到 k，月末再平衡，7bps）
    p0 = {t: (px[t].get(inception) or px_at_or_before(px[t], px_dates[t], inception)) for t in legs}
    raw_units = {t: 50.0 / p0[t] for t in legs}
    raw_bh = [{"date": d, "nav": round(sum(raw_units[t] * (px[t].get(d) or px_at_or_before(px[t], px_dates[t], d))
                                           for t in legs), 4)} for d in live_dates]

    def build_diluted(k):
        out = []
        basket_units = {t: (k * 100.0 / len(legs)) / p0[t] for t in legs}
        cash = (1.0 - k) * 100.0
        for i, d in enumerate(live_dates):
            if d == inception:
                out.append({"date": d, "nav": 100.0})
                continue
            basket_val = sum(basket_units[t] * (px[t].get(d) or px_at_or_before(px[t], px_dates[t], d)) for t in legs)
            if mkt["cash_ticker"] == "^IRX":
                r_c = cash_daily_return_us(cash_series, cash_dates, d)
                if r_c is None:
                    raise FailSafeAbort(f"[{key}] ^IRX 查無 <= {d} 現金利率資料（基準稀釋腿）")
            else:
                r_c = TW_CASH_ANNUAL / TRADING_DAYS
            cash = cash * (1.0 + r_c)
            nav_pre = basket_val + cash
            is_month_end = (i == len(live_dates) - 1) or (month_of(live_dates[i + 1]) != month_of(d))
            if is_month_end and nav_pre > 0:
                turnover = abs(k - basket_val / nav_pre)
                nav_post = nav_pre - turnover * TURNOVER_COST_FRAC * nav_pre
                basket_units = {t: (k * nav_post / len(legs)) / (px[t].get(d) or px_at_or_before(px[t], px_dates[t], d)) for t in legs}
                cash = (1.0 - k) * nav_post
                out.append({"date": d, "nav": round(nav_post, 4)})
            else:
                out.append({"date": d, "nav": round(nav_pre, 4)})
        return out

    b_cagr, b_mdd, nav_s60 = build_diluted(mkt["k_cagr"]), build_diluted(mkt["k_mdd"]), build_diluted(S60_K)
    ms_cagr, _ = compute_monthly_samples(nav_series, b_cagr)
    ms_mdd, n_closed = compute_monthly_samples(nav_series, b_mdd)
    sprt_cagr, sprt_mdd = build_sprt_block(ms_cagr, None), build_sprt_block(ms_mdd, None)

    return {
        "market": key, "label": mkt["label"], "legs": legs, "overlay_legs": overlay,
        "inception": inception, "data_through": data_through, "n_live_days": len(live_dates),
        "nav_sys": nav_series, "nav_b_cagr": b_cagr, "nav_b_mdd": b_mdd, "nav_raw_bh": raw_bh,
        "exec_events": [e for e in exec_events if e["date"] >= inception],
        "monthly_samples_cagr": ms_cagr, "monthly_samples_mdd": ms_mdd,
        "n_closed_months": n_closed,
        "sprt_b_cagr": sprt_cagr, "sprt_b_mdd": sprt_mdd,
        "current_dd_pct": current_drawdown_pct(nav_series),
        "cum_diff_vs_b_cagr": round(nav_series[-1]["nav"] - b_cagr[-1]["nav"], 4),
        "cum_diff_vs_b_mdd": round(nav_series[-1]["nav"] - b_mdd[-1]["nav"], 4),
        "sys_returns_by_date": {r["date"]: r["ret"] for r in rows},
        "nav_s60": nav_s60,
        "last_levels_pct": {t: levels[t][axis[-1]] for t in all_legs},
    }


def build_st():
    gaps, judgment_calls = [], [
        "水位回推：每個交易日只用當天已收完的週線、月線 K 棒（supertrend_core.state_asof），"
        "前一個交易日收盤的訊號在下一個交易日收盤調到位。",
        "美股債金腿本頁簡化為在股票全額之外加債金，"
        "總持股率超過 100% 的部分照借款計 1.5% 利差。",
        "月末再平衡＋7bps 的稀釋基準、SPRT 參數與舊版相同。",
    ]
    markets_out = {m["key"]: build_market_st(m, gaps, judgment_calls) for m in MARKETS}
    combined = build_combined_twd(markets_out.get("us"), markets_out.get("tw"), gaps, judgment_calls)
    shadows_out = {}
    for mk, m in markets_out.items():
        samples_nav = m.get("nav_s60") or []
        shadows_out[mk] = {"s60": build_shadow_block("s60", m, samples_nav, None)}
    as_of = max(m["data_through"] for m in markets_out.values())
    return {
        "schema": SCHEMA, "rule": "supertrend", "labeling": ST_LABEL,
        "prereg": PREREG_ST, "as_of": as_of, "markets": markets_out,
        "combined_twd": combined, "shadows": shadows_out, "backtest_prior": None,
        "data_gaps": gaps, "judgment_calls": judgment_calls,
        "built_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


# ═══════════════════════════════════════════════════════════════════════
# Render — nav-less iframe fragment（比照 _body.html 慣例）
# ═══════════════════════════════════════════════════════════════════════

def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def status_pill(status):
    color = {"green": "var(--imq-up,#1c7a4a)", "yellow": "var(--imq-brass-ink,#9a7430)", "red": "var(--imq-down,#b83a2e)"}.get(status, "var(--imq-ink3,#8590a3)")  # 2026-12-08 美術改版 D
    label = {"green": "🟢 綠", "yellow": "🟡 進行中", "red": "🔴 紅"}.get(status, status)
    return f'<span style="display:inline-block;padding:.15rem .55rem;border-radius:999px;font-size:.78rem;font-weight:600;color:#fff;background:{color}">{label}</span>'


def mkt_section(mkt):
    if not mkt:
        return "<p>資料缺口，無法產出本市場區塊。</p>"
    n = mkt["n_live_days"]
    tiles = f"""
<div class="lsb-tiles">
  <div class="lsb-tile"><div class="lsb-k">起算日</div><div class="lsb-v">{esc(mkt['inception'])}</div></div>
  <div class="lsb-tile"><div class="lsb-k">資料截至</div><div class="lsb-v">{esc(mkt['data_through'])}</div></div>
  <div class="lsb-tile"><div class="lsb-k">交易日數</div><div class="lsb-v">{n}</div></div>
  <div class="lsb-tile"><div class="lsb-k">已收月數</div><div class="lsb-v">{mkt['n_closed_months']}</div></div>
  <div class="lsb-tile"><div class="lsb-k">當前回撤（從近期最高點跌了多少）</div><div class="lsb-v">{mkt['current_dd_pct']}%</div></div>
</div>
<div class="lsb-tiles">
  <div class="lsb-tile"><div class="lsb-k">系統 vs B-mdd（同風險稀釋基準，主判準）</div><div class="lsb-v">{status_pill(mkt['sprt_b_mdd']['status'])}</div>
    <div class="lsb-sub">{esc(mkt['sprt_b_mdd']['status_label'])}</div></div>
  <div class="lsb-tile"><div class="lsb-k">系統 vs B-cagr（同報酬稀釋基準，並列）</div><div class="lsb-v">{status_pill(mkt['sprt_b_cagr']['status'])}</div>
    <div class="lsb-sub">{esc(mkt['sprt_b_cagr']['status_label'])}</div></div>
  <div class="lsb-tile"><div class="lsb-k">累積差 vs B-mdd</div><div class="lsb-v">{mkt['cum_diff_vs_b_mdd']}</div></div>
  <div class="lsb-tile"><div class="lsb-k">累積差 vs B-cagr</div><div class="lsb-v">{mkt['cum_diff_vs_b_cagr']}</div></div>
</div>"""

    canvas_id = f"lsb-chart-{mkt['market']}"
    labels = [r["date"] for r in mkt["nav_sys"]]
    sys_data = [r["nav"] for r in mkt["nav_sys"]]
    cagr_by_date = {r["date"]: r["nav"] for r in mkt["nav_b_cagr"]}
    mdd_by_date = {r["date"]: r["nav"] for r in mkt["nav_b_mdd"]}
    cagr_data = [cagr_by_date.get(d) for d in labels]
    mdd_data = [mdd_by_date.get(d) for d in labels]
    chart_js = f"""
<canvas id="{canvas_id}" height="90"></canvas>
<script>
(function(){{
  if (typeof Chart === 'undefined') return;
  new Chart(document.getElementById('{canvas_id}').getContext('2d'), {{
    type: 'line',
    data: {{ labels: {json.dumps(labels)}, datasets: [
      {{ label: '系統', data: {json.dumps(sys_data)}, borderColor: '#1f4e96', borderWidth:2, pointRadius:0 }},
      {{ label: 'B-mdd（k={mkt['sprt_b_mdd']['n_required'] and ''}稀釋）', data: {json.dumps(mdd_data)}, borderColor: '#a97a25', borderWidth:2, pointRadius:0 }},
      {{ label: 'B-cagr（稀釋）', data: {json.dumps(cagr_data)}, borderColor: '#1f8a70', borderWidth:2, pointRadius:0 }}
    ]}},
    options: {{ responsive:true, animation:false, scales:{{ x:{{display:false}}, y:{{title:{{display:true,text:'NAV（帳戶淨值，起點設為100）'}}}} }} }}
  }});
}})();
</script>"""

    hit_rows = ""
    for s in mkt["monthly_samples_mdd"]:
        mark = "✅" if s["hit"] else "—"
        hit_rows += (f'<tr><td>{esc(s["month"])}</td><td class="num">{s["ret_sys_pct"]:+.2f}%</td>'
                     f'<td class="num">{s["ret_bench_pct"]:+.2f}%</td><td>{mark}</td></tr>\n')
    if not hit_rows:
        hit_rows = '<tr><td colspan="4" style="text-align:center;color:#888">尚無已收月樣本（樣本要滿20個月以上才能下判定，之前都算「進行中」）</td></tr>'

    ev_rows = ""
    for e in mkt["exec_events"][-20:][::-1]:
        ev_rows += f'<tr><td>{esc(e["date"])}</td><td>{esc(e["leg"])}</td><td>{e["from"]*2:.0f}% → {e["to"]*2:.0f}%</td></tr>\n'
    if not ev_rows:
        ev_rows = '<tr><td colspan="3" style="text-align:center;color:#888">實錄窗內無執行層調整事件</td></tr>'

    return f"""<div class="lsb-market">
<h3>{esc(mkt['label'])}（{'／'.join(([ST_L2] if ST_L2 in (mkt.get('overlay_legs') or []) else []) + list(mkt['legs']))}）</h3>
{tiles}
{chart_js}
<table class="lsb-table"><thead><tr><th>月</th><th class="num">系統報酬</th><th class="num">B-mdd 基準報酬</th><th>命中</th></tr></thead>
<tbody>{hit_rows}</tbody></table>
<table class="lsb-table"><thead><tr><th>日期</th><th>檔</th><th>執行層變化（水位）</th></tr></thead>
<tbody>{ev_rows}</tbody></table>
</div>"""


SHADOW_LABELS = {"s60": "S-60（固定 60% B&H）", "sa10": "S-A10（cap 1.0 無槓桿）"}
SHADOW_COLORS = {"s60": "#a97a25", "sa10": "#1f8a70"}  # 2026-12-08 美術改版 D：序列第 2、3 色（系統是第 1 色）


def shadow_market_section(mk, mkt, shadows):
    if not mkt or not shadows:
        return ""
    canvas_id = f"lsb-shadow-chart-{mk}"
    labels = [r["date"] for r in mkt["nav_sys"]]
    sys_data = [r["nav"] for r in mkt["nav_sys"]]
    datasets = [f"{{ label: '系統', data: {json.dumps(sys_data)}, borderColor: '#1f4e96', borderWidth:2, pointRadius:0 }}"]
    for key, block in shadows.items():
        by_date = {r["date"]: r["nav"] for r in block["nav"]}
        data = [by_date.get(d) for d in labels]
        datasets.append(
            f"{{ label: {json.dumps(SHADOW_LABELS.get(key, key))}, data: {json.dumps(data)}, "
            f"borderColor: '{SHADOW_COLORS.get(key,'#8590a3')}', borderWidth:2, pointRadius:0 }}"
        )
    chart_js = f"""
<canvas id="{canvas_id}" height="90"></canvas>
<script>
(function(){{
  if (typeof Chart === 'undefined') return;
  new Chart(document.getElementById('{canvas_id}').getContext('2d'), {{
    type: 'line',
    data: {{ labels: {json.dumps(labels)}, datasets: [{','.join(datasets)}] }},
    options: {{ responsive:true, animation:false, scales:{{ x:{{display:false}}, y:{{title:{{display:true,text:'NAV（帳戶淨值，起點設為100）'}}}} }} }}
  }});
}})();
</script>"""

    tiles = "<div class=\"lsb-tiles\">"
    for key, block in shadows.items():
        tiles += (f'<div class="lsb-tile"><div class="lsb-k">{esc(SHADOW_LABELS.get(key,key))} vs 系統</div>'
                  f'<div class="lsb-v">{status_pill(block["sprt"]["status"])}</div>'
                  f'<div class="lsb-sub">{esc(block["sprt"]["status_label"])}（已收 {block["n_closed_months"]} 月）</div></div>\n')
    tiles += "</div>"

    tables = ""
    for key, block in shadows.items():
        rows = ""
        for s in block["monthly_samples"]:
            mark = "✅" if s["hit"] else "—"
            rows += (f'<tr><td>{esc(s["month"])}</td><td class="num">{s["ret_sys_pct"]:+.2f}%</td>'
                     f'<td class="num">{s["ret_bench_pct"]:+.2f}%</td><td>{mark}</td></tr>\n')
        if not rows:
            rows = '<tr><td colspan="4" style="text-align:center;color:#888">尚無已收月樣本（樣本要滿20個月以上才能下判定，之前都算「進行中」）</td></tr>'
        tables += (f'<h4 style="margin:.6rem 0 .2rem;font-size:.88rem">{esc(SHADOW_LABELS.get(key,key))}</h4>'
                   f'<table class="lsb-table"><thead><tr><th>月</th><th class="num">影子帳戶報酬</th>'
                   f'<th class="num">系統報酬</th><th>影子帳戶命中</th></tr></thead><tbody>{rows}</tbody></table>')

    a10_exec = mkt.get("a10_last_exec_pct") or {}
    a10_note = ""
    if a10_exec:
        a10_note = ("<p class='lsb-note'>S-A10 目前各檔執行層水位：" +
                    "／".join(f"{t} {v*2:.0f}%" for t, v in a10_exec.items()) + "。</p>")

    return f"""<div class="lsb-market">
<h3>{esc(mkt['label'])}影子帳戶</h3>
{tiles}
{chart_js}
{a10_note}
{tables}
</div>"""


def gap_banner(gaps):
    """F4(b) 修法（LIVE_LONGTRACK.md 一之7）：資料缺口原本只寫進 JSON、頁面完全不顯示；
    現在只要 out['data_gaps'] 非空就在頁首畫不可忽略的紅色 banner，列出每筆缺口的
    市場／日期／原因。F4(a) 已把「會污染 NAV／SPRT」的缺口類型升級為整頁不發布
    （見 build_market 內的 raise FailSafeAbort），所以這裡會出現的都是不影響主判準
    SPRT 的次要缺口（例如影子帳戶 D1 建置失敗、回測先驗查無月度序列）；仍原樣列出，
    不做「重要/次要」二次判斷，避免又變成另一種隱藏。"""
    if not gaps:
        return ""
    rows = ""
    for g in gaps:
        parts = []
        if g.get("market"):
            parts.append(esc(g["market"]))
        if g.get("date"):
            parts.append(esc(g["date"]))
        prefix = "／".join(parts)
        rows += f"<li>{(prefix + '：') if prefix else ''}{esc(g.get('reason', ''))}</li>"
    return (f'<div class="lsb-gap">⚠️ 本次資料缺口（{len(gaps)} 筆，不影響下方 NAV／SPRT——'
            f'會影響的缺口類型已改為整頁不發布，見頁尾 PREREG）：<ul>{rows}</ul></div>')


def adoption_banner(out):
    """F5 修法（LIVE_LONGTRACK.md 一之3）：只揭露，不回填資料。系統採用日
    ADOPTION_DATE 與各市場「可用實錄」起點不同，本頁所有績效數字都只涵蓋
    「殘存實錄起點以來」，不是「自採用日以來」——明講以免被誤讀為完整採用期表現。"""
    us_m = out["markets"].get("us")
    tw_m = out["markets"].get("tw")
    us_inc = esc(us_m["inception"]) if us_m else "（無資料）"
    tw_inc = esc(tw_m["inception"]) if tw_m else "（無資料）"
    return (f'<div class="lsb-adopt">📌 採用日 {esc(ADOPTION_DATE)}，但可用實錄僅自美股 {us_inc}／'
            f'台股 {tw_inc} 起（採用日至實錄起點之間沒有留存的逐日紀錄）；下方所有 NAV、回撤、'
            f'累積差、月勝率都是「殘存實錄起點以來」的表現，不是「自採用日以來」的完整採用期'
            f'表現——兩者常被混為一談，這裡明講以免誤讀。</div>')


def render_body(out):
    us_sec = mkt_section(out["markets"].get("us"))
    tw_sec = mkt_section(out["markets"].get("tw"))
    shadows_out = out.get("shadows") or {}
    us_shadow_sec = shadow_market_section("us", out["markets"].get("us"), shadows_out.get("us"))
    tw_shadow_sec = shadow_market_section("tw", out["markets"].get("tw"), shadows_out.get("tw"))
    combined = out.get("combined_twd")
    combined_note = ""
    if combined:
        combined_note = f"<p class='lsb-note'>兩市場合併（TWD，50/50 月再平衡）最新 NAV：{combined['nav_series'][-1]['nav']}（inception=100，僅附帶顯示，不進 SPRT 判定）。</p>"

    # F4(b)／F5 修法（LIVE_LONGTRACK.md 一之7／一之3）：頁首固定放資料缺口 banner
    # （有缺口才出現）與採用日 vs 實錄起點的揭露（一定出現，不因無缺口而省略）。
    gaps_html = gap_banner(out.get("data_gaps") or [])
    adopt_html = adoption_banner(out)

    prereg_json = json.dumps(out["prereg"], ensure_ascii=False, indent=1)
    is_st = out.get("rule") == "supertrend"
    if is_st:
        top_html = (f'<div class="lsb-plain">{esc(ST_LABEL)}</div>\n{gaps_html}\n'
                    '<div class="lsb-plain">💬 白話：每個月記一次，系統有沒有贏過同標的的稀釋基準（<b>SPRT</b>＝序貫檢定，累積證據到夠強才判定；'
                    '<b>LLR</b>＝累積證據強度；<b>命中</b>＝當月系統報酬贏過基準；<b>稀釋基準</b>＝把 50/50 買進持有的一部分換成現金，讓風險與系統相近再比）。'
                    '判紅只代表「證據支持系統不比稀釋好」，是待持有人檢討的訊號，不是自動平倉指令；本頁面不下任何買賣或配置建議。</div>')
        shadow_intro = ('<h2 style="margin:1.4rem 0 .3rem;font-size:1.05rem">對照帳戶</h2>\n'
                        '<div class="lsb-plain">💬 白話：S-60 是同標的 50/50 買進持有固定持有六成、其餘放現金的帳戶，月再平衡。'
                        '這裡的 SPRT 問的是相反方向的問題：這條對照帳戶會不會比系統好。判綠代表對照帳戶目前贏過系統，只是參考，不觸發任何動作。</div>')
        prereg_summary = "規則與判準（逐字條文）"
        footer = f"as_of {esc(out['as_of'])} · built_at {esc(out['built_at'])}"
    else:
        top_html = ('<div class="lsb-plain">舊規則階段已凍結：只算到 2026-10-16，最後計入的月份是 2026-09。</div>\n'
                    + f'{gaps_html}\n{adopt_html}\n<div class="lsb-plain">'
                    + '💬 白話：這不是回測，是「只用實際發生過的紀錄」每個月記一次系統有沒有贏過同標的的稀釋基準（<b>SPRT</b>＝序貫檢定，累積證據到夠強才判定；<b>LLR</b>＝累積證據強度；<b>命中</b>＝當月系統報酬贏過基準；<b>稀釋基準</b>＝把 50/50 買進持有的一部分換成現金，讓風險與系統相近再比）的淘汰賽。判紅只代表「證據支持系統不比稀釋好」，是登記進帳本待持有人檢討的訊號，不是自動平倉指令；本頁面不下任何買賣或配置建議。</div>' + '\n')
        shadow_intro = '<h2 style="margin:1.4rem 0 .3rem;font-size:1.05rem">影子帳戶：如果當初選別的</h2>\n' + '<div class="lsb-plain">💬 白話：這裡的兩條線不是本站現在真的在跑的東西，是「如果 10 月回顧點當初選了別的做法，帳會怎麼記」的平行對照——S-60 是不解方程、事前就能執行的固定六成持股版本；S-A10 是拿掉槓桿上限的系統本尊。上面每個市場的 SPRT 淘汰賽問的是「系統有沒有贏過稀釋現金的基準」，這裡的 SPRT 問的是相反方向的問題：「如果當初選了這條影子帳戶，會不會比現在的系統好」。判紅只代表某條影子帳戶的實錄目前不如系統，判綠代表某條影子帳戶目前贏過系統——兩者都只是留給 10 月回顧點參考的證據，不會觸發任何帳本動作或配置調整。原有的 S-F、S-F70 兩條已於 2026-10-19 移除，原因與停算日的數字見下方 PREREG 修訂紀錄。</div>'
        prereg_summary = "PREREG（逐字條文）"
        footer = f"as_of {esc(out['as_of'])} · built_at {esc(out['built_at'])} · 回測先驗：{esc(out['backtest_prior'])}"

    return f"""<!doctype html>
<html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>實單前瞻記分板</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=IBM+Plex+Mono:wght@400;500;600&family=Noto+Serif+TC:wght@600;700&display=swap" rel="stylesheet">
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.4/dist/chart.umd.min.js"></script>
<script>if(window.Chart){{Chart.defaults.color='#8590a3';Chart.defaults.borderColor='#ebe5d8';Chart.defaults.font.size=11;}}</script>
<style>
body{{margin:0;padding:.75rem 1rem 1.5rem;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif;color:#1f2328;background:#fff}}
h3{{margin:1rem 0 .4rem;font-size:1rem}}
.lsb-plain{{background:#f3f6fb;border-left:3px solid #6b8fd6;padding:.5rem .75rem;margin:.4rem 0 .8rem;font-size:.85rem;border-radius:4px}}
.lsb-tiles{{display:flex;flex-wrap:wrap;gap:.5rem;margin:.4rem 0}}
.lsb-tile{{flex:1 1 140px;background:#f6f8fa;border:1px solid #d0d7de;border-radius:6px;padding:.5rem .6rem}}
.lsb-k{{font-size:.72rem;color:#57606a}}
.lsb-v{{font-size:1rem;font-weight:600;margin-top:.15rem}}
.lsb-sub{{font-size:.72rem;color:#57606a;margin-top:.2rem}}
.lsb-table{{width:100%;border-collapse:collapse;margin:.5rem 0 1rem;font-size:.82rem}}
.lsb-table th,.lsb-table td{{border-bottom:1px solid #eaeef2;padding:.3rem .5rem;text-align:left}}
.lsb-table td.num,.lsb-table th.num{{text-align:right;font-variant-numeric:tabular-nums}}
.lsb-note{{font-size:.8rem;color:#57606a}}
.lsb-gap{{background:#fff0ee;border:2px solid #cf222e;color:#82181f;padding:.6rem .8rem;margin:.4rem 0 .8rem;border-radius:4px;font-size:.85rem;font-weight:600}}
.lsb-gap ul{{margin:.3rem 0 0;padding-left:1.2rem;font-weight:400}}
.lsb-adopt{{background:#fff8e6;border-left:3px solid #9a6700;color:#4d3800;padding:.5rem .75rem;margin:.4rem 0 .8rem;font-size:.85rem;border-radius:4px}}
details.lsb-prereg summary{{cursor:pointer;font-size:.82rem;color:#57606a;margin:.6rem 0 .3rem}}
details.lsb-prereg pre{{max-height:280px;overflow:auto;background:#f6f8fa;border:1px solid #d0d7de;border-radius:6px;padding:.6rem;font-size:.72rem;white-space:pre-wrap}}
/* 2026-12-08 美術改版 D（深藍典藏，持有人拍板）：只換長相，色用 --imq-* 加 D 後備值；/long-track/ 切走這段樣式時同樣適用 */
body{{background:var(--imq-paper,#f5f1e8);color:var(--imq-ink,#0c1a30);font-family:var(--imq-f-body,'Inter','Noto Sans TC',sans-serif)}}
h3{{font-family:var(--imq-f-display,'Noto Serif TC',serif);font-size:17px;font-weight:700;color:var(--imq-ink,#0c1a30);margin:18px 0 10px}}
.lsb-tiles{{gap:12px}}
.lsb-tile{{background:var(--imq-surface,#fffdf8);border:1px solid var(--imq-line,#e3dccd);border-top:3px solid var(--imq-navy,#0a1d3b);border-radius:6px;
  box-shadow:var(--imq-sh,0 1px 2px rgba(10,29,59,.05),0 10px 30px rgba(10,29,59,.07));padding:12px 14px}}
.lsb-k,.lsb-sub,.lsb-note{{color:var(--imq-ink2,#4c5a72)}}
.lsb-v{{font-family:var(--imq-f-num,'IBM Plex Mono',monospace);color:var(--imq-navy,#0a1d3b);font-weight:500}}
.lsb-table th{{background:var(--imq-navy,#0a1d3b);color:rgba(255,255,255,.85);letter-spacing:.06em;font-size:12px;border-bottom:0}}
.lsb-table td{{border-bottom-color:var(--imq-line,#e3dccd)}}
.lsb-table tbody tr:nth-child(even) td{{background:var(--imq-zebra,#faf6ec)}}
.lsb-table td.num{{font-family:var(--imq-f-num,'IBM Plex Mono',monospace)}}
.lsb-plain,.lsb-adopt{{background:var(--imq-surface,#fffdf8);border-left:3px solid var(--imq-brass,#b8924a);border-radius:0 6px 6px 0;
  box-shadow:var(--imq-sh,0 1px 2px rgba(10,29,59,.05),0 10px 30px rgba(10,29,59,.07));color:var(--imq-ink2,#4c5a72)}}
.lsb-gap{{background:rgba(184,58,46,.07);border-color:var(--imq-down,#b83a2e);color:var(--imq-down,#b83a2e);border-radius:6px}}
details.lsb-prereg summary{{color:var(--imq-brass-ink,#9a7430);font-weight:600}}
details.lsb-prereg pre{{background:var(--imq-zebra,#faf6ec);border-color:var(--imq-line,#e3dccd)}}
</style></head>
<body>
{top_html}
{us_sec}
{tw_sec}
{combined_note}
{shadow_intro}
{us_shadow_sec}
{tw_shadow_sec}
<details class="lsb-prereg"><summary>{prereg_summary}</summary><pre>{esc(prereg_json)}</pre></details>
<p class="lsb-note">{footer}</p>
</body></html>
"""


# ═══════════════════════════════════════════════════════════════════════
# Main
# ═══════════════════════════════════════════════════════════════════════

def build():
    if "--w52" not in sys.argv:
        return build_st()
    gaps, judgment_calls = [], []
    judgment_calls.append(
        "NAV inception：以每市場第一筆 source=='live' 紀錄日為 NAV=100 基準日（該日不計報酬，"
        "作為 t-1 錨點），非規格明文逐字規定但與 exposure_track.py inception=100 慣例一致。"
    )
    judgment_calls.append(
        "月末再平衡＋7bps 成本的實作：見 PREREG['benchmarks']['rebalance']（月末以當日已計入市場"
        "變動的淨值為基礎再平衡回 k，成本＝|實際權重−k|×7bps×淨值）。"
    )

    state = load_json(STATE_JSON)
    if not state:
        raise FailSafeAbort(f"{STATE_JSON} 讀不到或為空")

    prior_out = load_json(OUT_JSON_W52) or {}
    prior_sprt_map = {}
    for mk in ("us", "tw"):
        m = (prior_out.get("markets") or {}).get(mk) or {}
        prior_sprt_map[mk] = {"sprt_cagr": m.get("sprt_b_cagr"), "sprt_mdd": m.get("sprt_b_mdd")}
    state["_live_scoreboard_prior"] = prior_sprt_map

    # F4(a) 修法（LIVE_LONGTRACK.md 一之7）：不再吞掉 build_market 的例外——原本
    # try/except 會把任一市場的失敗（含 FailSafeAbort）都吞成一筆 gap、該市場記 None，
    # 讓另一市場「照常」寫出新頁；現在任何一個市場失敗就整份輸出都不寫（見 main()）。
    markets_out = {}
    for mkt in MARKETS:
        markets_out[mkt["key"]] = build_market(mkt, state, gaps, judgment_calls)

    combined = build_combined_twd(markets_out.get("us"), markets_out.get("tw"), gaps, judgment_calls)
    backtest_prior = load_backtest_prior(gaps)

    prior_shadows = prior_out.get("shadows") or {}
    shadows_out = {}
    for mk in ("us", "tw"):
        m = markets_out.get(mk)
        if not m:
            continue
        shadows_out[mk] = build_shadows_for_market(mk, m, prior_shadows.get(mk) or {}, gaps, judgment_calls)

    as_of = max((m["data_through"] for m in markets_out.values() if m), default=date.today().isoformat())

    out = {
        "schema": SCHEMA,
        "prereg": PREREG,
        "as_of": as_of,
        "markets": markets_out,
        "combined_twd": combined,
        "shadows": shadows_out,
        "backtest_prior": backtest_prior,
        "data_gaps": gaps,
        "judgment_calls": judgment_calls,
        "built_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    return out


def main():
    # F4(a) 判斷（LIVE_LONGTRACK.md 一之7）：F4(a) 字面要求「非零退出」，但這裡刻意保留
    # exit(0)——本檔在 .github/workflows/update_long_track_w52_adaptive.yml 的同一 job
    # 裡跑在 update_long_track_w52_adaptive.py 之後、leverage/tw-semivol 更新與最終
    # commit&push 之前，且該步驟沒有 continue-on-error；若改 exit(1)，本檔任何一次資料
    # 缺口都會讓同一 job 後面所有步驟（含其餘完全無關腳本的 commit）整批失敗，這是比
    # 現況更大的副作用，而且該 workflow yaml 不在本次白名單內、無法一併補 continue-
    # on-error。「禁止覆寫既有頁」（本函式從不寫 OUT_JSON/OUT_BODY）才是這裡真正的安全
    # 保證，已由上面 build_market 的 raise FailSafeAbort 落實；exit code 是否改為非零，
    # 留給 owner 在檢視 workflow 後決定。
    try:
        out = build()
    except FailSafeAbort as e:
        print(f"  ✗ fail-safe triggered: {e} — outputs left unchanged")
        sys.exit(0)
    except Exception as e:  # noqa: BLE001
        print(f"  ✗ build failed ({type(e).__name__}: {e}) — outputs left unchanged")
        sys.exit(0)

    w52 = "--w52" in sys.argv
    o_json, o_body = (OUT_JSON_W52, OUT_BODY_W52) if w52 else (OUT_JSON, OUT_BODY)
    o_json.parent.mkdir(parents=True, exist_ok=True)
    o_json.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"  ✓ wrote {o_json.relative_to(ROOT)}")

    o_body.parent.mkdir(parents=True, exist_ok=True)
    o_body.write_text(render_body(out), encoding="utf-8")
    print(f"  ✓ wrote {o_body.relative_to(ROOT)}")

    for mk, m in out["markets"].items():
        if not m:
            print(f"  ⚠ market {mk}: no data")
            continue
        print(f"  {mk}: inception={m['inception']} data_through={m['data_through']} "
              f"n_live_days={m['n_live_days']} n_closed_months={m['n_closed_months']} "
              f"sprt_mdd={m['sprt_b_mdd']['status']} sprt_cagr={m['sprt_b_cagr']['status']} "
              f"nav_sys={m['nav_sys'][-1]['nav'] if m['nav_sys'] else None} "
              f"nav_b_mdd={m['nav_b_mdd'][-1]['nav'] if m['nav_b_mdd'] else None} "
              f"nav_b_cagr={m['nav_b_cagr'][-1]['nav'] if m['nav_b_cagr'] else None}")
    if out["data_gaps"]:
        print(f"  data_gaps: {len(out['data_gaps'])}")


if __name__ == "__main__":
    main()
