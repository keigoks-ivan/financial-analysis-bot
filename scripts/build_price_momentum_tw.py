"""
Price-Momentum TW (P10-TW) weekly paper-track builder — feeds
docs/research/price-momentum-tw/track.json.

WHAT THIS IS
------------
P10-TW is the Taiwan-market mirror of P10 (scripts/build_price_momentum.py):
the same zero-fundamentals, fully mechanical, self-accounting-NAV pure
price-momentum paper track, run on TWSE-listed common stocks against a
0050.TW (元大台灣50) benchmark instead of the S&P 500 / SPY. Per design spec
(notes/site-internal/root/_p10_tw_design_spec_20260916.md §二), only THREE
things differ from the US line: (1) the stock universe — source, plus a
liquidity gate the US line gets for free from S&P 500 membership; (2) the
benchmark; (3) kill condition #2, which has no TW analogue and is marked
not applicable. Every other rule, threshold, formula and code path below is
copied byte-identical from build_price_momentum.py. Like the US line, this
is NOT a convergence surface: zero human intervention at the single-name
level, does not feed the DD verdict chain, does not enter picks/GRP/
three-track/cockpit, must not be cited as "ticker X is on P10-TW" grounds
for a position decision.

P10-TW runs TWO independent mechanical lines side by side from inception
(no retrofit history to narrate here, unlike the US line's 2026-09-01
L12->L12+L6 expansion): L12 (12-1 lookback) and L6 (6-1 lookback) — the
ONLY variable that differs between them; everything else (eligibility
shape, heat flag, buy/hold buffer, monthly rebalance, equal-weight reset,
cash seats, turnover accounting) is byte-identical code shared by both
lines.

FROZEN SPEC (PREREG'd 2026-09-16 — LOCKED, do not tune here)
--------------------------------------------------------------
Universe  : TWSE-listed (證交所 OpenAPI t187ap03_L) UNION TPEx-listed
            (櫃買中心 OpenAPI mopsfin_t187ap03_O) companies — browser UA,
            requests, timeout 60; yfinance suffix .TW / .TWO. Keep 4-digit
            numeric codes only (excludes ETF/warrants/preferred shares);
            financials are KEPT (P10 is a pure-price series — the US line
            doesn't exclude any GICS sector either). Excluded (2026-09-16
            same-day amendments, before any rebalance): 創新板 names (簡稱
            ends in -創) and names listed < 365 days by the exchange's own
            listing date (yfinance history includes 興櫃 prices). Each name
            carries `name` (公司簡稱) and `sector` (產業別 code -> Chinese
            name via a hardcoded table; codes not in the table -> '未分類').
            A liquidity gate then narrows the >=253-close-sufficient names
            to this week's SCORING universe: rank by the trailing
            120-session median of Close*Volume, descending (ties broken by
            ticker code ascending), keep the top 300 — the TW-side
            mechanical analogue of the US line's "S&P 500 membership"
            large-cap proxy. Only these 300 names score on L12/L6 each
            week; a name that drops out of the top 300 is simply absent
            from that week's eligible set, same treatment as an index
            deletion on the US line (§11 of the design spec).
Signal (L12, slow line — unchanged from US line):
              c = a ticker's dropna'd adjusted-close series (>= 253 closes,
              else excluded from coverage).
              ret_12_1 = c.iloc[-22] / c.iloc[-253] - 1   (12-1 momentum:
                the standard skip-most-recent-month 11-month return)
              win = c.iloc[-253:-21]
              vol = win.pct_change().dropna().std() * sqrt(252)  (annualized
                vol over the SAME window as the return)
              score = ret_12_1 / vol.  vol == 0 or NaN -> excluded from L12.
Signal (L6, fast line): the ONLY delta from L12 is the lookback window;
  everything else below is shared.
              ret_6_1 = c.iloc[-22] / c.iloc[-127] - 1   (6-1 momentum:
                skip-most-recent-month 5-month return; 127 mirrors the US
                line's build_momentum5.py-derived convention)
              win = c.iloc[-127:-21]
              vol = win.pct_change().dropna().std() * sqrt(252)
              score = ret_6_1 / vol.  vol == 0 or NaN -> excluded from L6.
Eligibility (all price-only, zero fundamentals; deliberately no +250%
veto and no revision/earnings/valuation gate; shared shape, evaluated
independently per line off that line's own ret):
  1. ret_{12,6}_1 > 0                  (absolute-momentum bear-market valve)
  2. c.iloc[-1] > 200DMA (< 200 closes -> excluded; structurally unreachable
     here since the >=253 coverage floor already implies >= 200) — SAME
     200DMA gate for both lines.
  Heat flag (informational only, NOT a veto, shared by both lines — a
  property of the NAME, not of a line): plain 12M return
  c.iloc[-1]/c.iloc[-253] - 1 > 2.5 -> flagged 'heat' on the holding.
Selection / buffer / weight (shared rules, shared code path, applied
independently per line):
  - Rank that line's eligible list by its score, descending; score ties
    break by ticker alphabetical order (stable sort over the alphabetized
    universe) so the ranking is fully deterministic.
  - Buy zone = top 10.  Hold zone = top 40 (fall out of top 40, or turn
    ineligible, -> sell).
  - Monthly rebalance: sell anything not in this month's eligible top 40
    (ineligible names are automatically absent from that set — same rule,
    no separate branch); backfill empty seats with the highest-ranked
    unheld eligible names in rank order, up to 10 seats or until the
    eligible list is exhausted; unfillable seats stay CASH (0 return) —
    never force-filled.
  - On every rebalance the WHOLE line resets to equal weight: each held
    ticker's weight = NAV/10, converted to units at that day's close;
    cash = NAV * (10 - held_count) / 10.
NAV accounting (shared code path, independent bookkeeping per line):
  - Inception = the first run ever = the first rebalance for BOTH lines,
    same day. NAV = 100.0 for each line; nav_bench normalized to 100 the
    same day off 0050.TW's close (one shared benchmark series).
  - Every run (weekly) marks each line to market: NAV = cash + sum(units *
    that ticker's latest close). 0050.TW tracked once, shared.
  - Rebalance trigger: this run's calendar month != last_rebalance_month
    -> mark BOTH lines to market FIRST (on their outgoing holdings), THEN
    execute each line's rebalance at that same day's close. ONE shared
    last_rebalance_month drives both lines.
  - Same-day reruns are idempotent: a nav_series row for a date already
    present is overwritten in place, never duplicated; ditto for each
    line's rebalance_history.
Turnover (kill condition #3's data basis, evaluated independently per
  line): every rebalance records n_sells for that line.
  turnover_12m_annualized = (sum of n_sells over the trailing 12
  rebalances) / 10, expressed as a percent; with fewer than 12 rebalances
  on record it is annualized off the actual count instead and flagged
  partial: true. turnover_kill_watch only arms on a FULL 12-rebalance
  window (annualizing a partial window extrapolates noise).
Kill conditions (verbatim in track.json's prereg block; NOT auto-enforced
  by this script — they are human review triggers, evaluated formally at
  2028-09-16 / 24 months, with turnover (#3) allowed to fire early; these
  apply INDEPENDENTLY to each line):
  1. 24-month NAV trails 0050.TW AND max drawdown is worse than 0050.TW ->
     close (per line).
  2. NOT APPLICABLE — no Momentum-5/shadow (revision-momentum) analogue
     exists on the TW side to reconcile against.
  3. turnover_12m_annualized > 300% -> the buffer-band design has failed,
     back to the drawing board (may fire before 24 months); 300% is a
     shared cost-viability threshold for BOTH lines, not a fairness knob.
Multiple-testing honesty: running two lines raises the odds one "wins" by
  luck alone. Winning requires beating BOTH 0050.TW AND the other line,
  with max drawdown no worse. A losing line is recorded and closed — no
  re-tuning, no re-adding it later.
50/50 blend: a derived quantity computable at any time straight off the
  two nav_series — never a third line, never promoted to a formal rule
  without a fresh PREREG.
Trading-calendar note: TW trades roughly 245 sessions/year vs. the US
  line's ~252; MIN_CLOSES=253 is deliberately left untouched (not tuned
  down for TW) — it works out to about 12.4 months of TW sessions, and the
  page discloses this rather than adjusting the constant.

FAIL-SAFE
---------
Any of the following -> print a warning, exit 0, and leave track.json
completely untouched:
  - TWSE OpenAPI t187ap03_L fetch fails, or yields < 700 four-digit codes.
  - Fewer than 250 tickers (across ALL TWSE-listed 4-digit codes, not just
    the liquidity-gated top 300) clear the >=253-close price-sufficiency
    floor, AFTER exhausting the download retry budget below.
  - 0050.TW's price series comes back empty after exhausting the retry
    budget.
  - Any uncaught exception anywhere in the build (top-level try/except
    around main()).

DOWNLOAD RESILIENCE (copied verbatim from build_price_momentum.py)
--------------------------------------------------------------------------
tickers + ['0050.TW'] is downloaded in ~100-ticker batches (identical
download kwargs per batch), concatenated into one DataFrame with the exact
same px[ticker]['Close'] access shape. The whole batched download is
retried up to 4 attempts total, with exponential backoff + jitter (~20s /
60s / 150s) between attempts, whenever 0050.TW comes back empty OR price
coverage on that attempt is below MIN_PRICE_COVERAGE_TW. Only after all
attempts fail does this escalate to the FAIL-SAFE abort above. When running
under GitHub Actions (GITHUB_ACTIONS env var set), a fail-safe abort or any
uncaught exception also emits a `::warning title=P10-TW build skipped::...`
annotation (and a GITHUB_STEP_SUMMARY line when available).

Runs in the weekly-price-momentum-tw GitHub Actions workflow.

DAILY MARK-ONLY (2026-10-30, plumbing only — no PREREG change)
---------------------------------------------------------------
`--mark-only` (daily-price-momentum workflow, every TW trading day after the
close) downloads only the held names + BENCH_TICKER and re-marks both lines
on that close: holdings, units, cash and ranks are untouched and it never
rebalances — the monthly rebalance still happens only in the weekly full
build above. nav_series rows are dated by the close (price_as_of) rather than
the run date from 2026-10-30 on; trading days a missed run skipped are
backfilled on the then-current holdings. as_of keeps meaning
"last full build".

PRICE INTEGRITY (2026-11-03, plumbing only — no PREREG change)
---------------------------------------------------------------
Every row since the last rebalance is re-marked on each run with closes dated
exactly on that day (unadjusted for dividends); a missing close is refetched,
then carried forward with the row flagged `provisional` until a later run
finds it. A rebalance needs this close for every held name and buy, or it
aborts. See scripts/p10_price_integrity.py.

FIRST-TRADING-DAY REBALANCE (2026-12-03, owner's call — timing only)
--------------------------------------------------------------------
From 2027-01 the monthly rebalance happens on the first trading day of the
month (a holiday rolls it to the next trading day; trading days = benchmark
bars with volume). Ranks, eligibility (and the TW liquidity top 300) use the
previous trading day's close — the last session of the prior month; the
outgoing holdings are marked to the rebalance day's close and the new ones
bought at it. Whichever run first sees that close does it: the daily
`--mark-only` raises PI.RebalanceDue and main() switches to a full build
capped at that day; the Saturday build does it itself when the day was a
Friday or earlier runs were missed. A late run rebalances at the right close,
then marks the days after it on the new holdings. Through 2026-12 the old
trigger (first Saturday build of a calendar month) still applies, so the
2026-12-05 rebalance is unchanged. Every run also caps prices at the last
settled close (PI.settled_cap, MARKET_TZ / SETTLE_LOCAL): a run that starts
during the session never records the intraday bar as a close.
"""

import io
import json
import os
import random
import sys
import time
import warnings
from datetime import date, datetime, timezone
from pathlib import Path

warnings.filterwarnings('ignore')

import numpy as np
import pandas as pd

try:
    import yfinance as yf
except ImportError:
    import subprocess
    subprocess.check_call([sys.executable, "-m", "pip", "install", "yfinance", "-q"])
    import yfinance as yf

import requests

import p10_price_integrity as PI

ROOT = Path(__file__).resolve().parent.parent
TRACK_JSON = ROOT / 'docs' / 'research' / 'price-momentum-tw' / 'track.json'

TWSE_LISTED_URL = 'https://openapi.twse.com.tw/v1/opendata/t187ap03_L'
TPEX_LISTED_URL = 'https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap03_O'
BROWSER_UA = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)'
BENCH_TICKER = '0050.TW'

# 證交所「產業別」代碼 -> 中文名稱，寫死於此（design spec §2.1 指定表）。不在表內
# 的代碼（例如 91＝存託憑證等非上市公司分類）一律歸「未分類」。
SECTOR_MAP = {
    '01': '水泥', '02': '食品', '03': '塑膠', '04': '紡織纖維', '05': '電機機械',
    '06': '電器電纜', '08': '玻璃陶瓷', '09': '造紙', '10': '鋼鐵', '11': '橡膠',
    '12': '汽車', '14': '建材營造', '15': '航運', '16': '觀光餐旅', '17': '金融保險',
    '18': '貿易百貨', '19': '綜合', '20': '其他', '21': '化學', '22': '生技醫療',
    '23': '油電燃氣', '24': '半導體', '25': '電腦及週邊設備', '26': '光電',
    '27': '通信網路', '28': '電子零組件', '29': '電子通路', '30': '資訊服務',
    '31': '其他電子', '32': '文化創意', '33': '農業科技', '34': '電子商務',
    '35': '綠能環保', '36': '數位雲端', '37': '運動休閒', '38': '居家生活',
}

# ── frozen thresholds (byte-identical to build_price_momentum.py — LOCKED,
#    do not tune) ──
MIN_CLOSES = 253            # per-ticker data-sufficiency floor, SHARED by both lines
MA_WINDOW = 200              # 200DMA eligibility gate, shared by both lines
VOL_ANNUALIZE = float(np.sqrt(252))
HEAT_RET12 = 2.5             # plain 12M return > +250% -> informational heat flag, shared
FAR_IDX_L12 = -253           # L12 (slow line) far anchor — 12-1 momentum
FAR_IDX_L6 = -127            # L6 (fast line) far anchor — 6-1 momentum
TOP_BUY = 10                 # buy zone (documented; buys are drawn from the
                              # eligible ranking generally, see do_rebalance)
TOP_HOLD = 40                # hold zone / sell buffer
N_SEATS = 10
TURNOVER_WINDOW = 12         # trailing rebalances for turnover_12m_annualized
TURNOVER_KILL_PCT = 300.0    # kill condition #3 watch threshold, same for both lines
LINE_KEYS = ('L12', 'L6')
# 2026-12-03: 收盤定稿時間（交易所當地）。還沒到就只用到前一天的收盤（PI.settled_cap）。
MARKET_TZ = 'Asia/Taipei'
SETTLE_LOCAL = '14:30'
DEPLOY_NOTE_20261203 = (
    "2026-12-03 換倉時點改變（持有人 12-03 拍板，不是依績效挑選）：2027-01 起每月第一個交易日換倉，"
    "遇假日順延到下一個交易日；排名與資格用上個月最後一個交易日的收盤算，成交用每月第一個交易日的收盤。"
    "2026-12 那次照舊規則（第一次週六建置、前一個交易日收盤排名並成交），不補記、不跳過。"
    "同日加收盤定稿檢查：交易所當地時間還沒過定稿時刻，當天那根視為盤中價不用（12-02 美股每日排程"
    "被延到美東 12:40 才跑，盤中價被當成收盤寫入；下一次執行整段重算時自動改正）。選股、資格、"
    "緩衝、等權、記帳規則都不變。"
)

# ── TW-specific universe thresholds (design spec §五 — the "換掉的三樣東西"
#    part of the spec, not a tuning of the frozen thresholds above) ──
MIN_LISTED_TW = 700          # fail-safe floor on TWSE OpenAPI 4-digit listed-code count
MIN_LISTED_TPEX = 500        # fail-safe floor on TPEx OpenAPI 4-digit listed-code count
                              # (2026-09-16 day-2 amendment — universe widened to TWSE ∪ TPEx)
MIN_PRICE_COVERAGE_TW = 250  # fail-safe floor on >=253-close ticker count, ACROSS ALL
                              # TWSE-listed codes (not just the liquidity-gated 300);
                              # also the download-retry gate threshold
LIQUIDITY_WINDOW = 120       # trailing sessions for the median $-volume liquidity gate
LIQUIDITY_TOP_N = 300        # weekly scoring universe size after the liquidity gate
MIN_LISTING_DAYS = 365       # 上市日期 must be >= this many days before as_of (2026-09-16 day-1 amendment)
INNOVATION_BOARD_SUFFIX = '-創'  # 創新板 names carry this 公司簡稱 suffix; excluded (2026-09-16 day-1 amendment)

# One-time changelog note for the 2026-10-30 daily mark-to-market mode (see
# build_mark_only()). Plumbing only — not a PREREG change.
DEPLOY_NOTE_20261030 = (
    "2026-10-30 起淨值改成每天更新：每個交易日收盤後，用當天收盤價重算兩條線的淨值，"
    "持股、單位數、現金都不動，也不重算排名。換股規則不變，仍是每月一次，只在週六完整建置時判斷。"
    "淨值序列的日期從這天起標收盤日（之前標的是執行日，通常是週六，對應週五收盤）；"
    "漏跑的交易日，下次執行時用當時的持股補算。"
)
DEPLOY_NOTE_20261103 = (
    "2026-11-03 起淨值只用當天的收盤：持股缺當天收盤時先重抓，仍缺就用前一筆暫代並標「暫估」，"
    "之後每次執行把上次換股以來的每一列整段重算，資料出來就改成正式值；重算用不含股息還原的收盤（價格報酬口徑）。"
    "換股當天持股或要買進的股票缺當天收盤就不換股，排程重試。"
    "起因：11-02 那列兩線淨值誤用 10-30 的持股收盤（L12 寫 100.78、實際 99.77；L6 寫 105.61、實際 103.19），已由這次重算改正。"
    "上市櫃名冊抓取失敗改為自動重試三次。只動資料處理，選股與換股規則不變。"
)
KEYS = ('nav_bench', 'bench_close', 'bench_close_inception')
LISTING_RETRY_WAIT = (0.0, 20.0, 60.0)  # 名冊抓取：第 1、2、3 次前的等待秒數（2026-11-03）


def _get_json_with_retry(url, label):
    """證交所／櫃買中心 OpenAPI 偶爾中途斷線（2026-10-31 TPEx ChunkedEncodingError），
    重試 len(LISTING_RETRY_WAIT) 次；全部失敗才往上丟，由呼叫端轉成 FailSafeAbort。"""
    last = None
    for attempt, wait in enumerate(LISTING_RETRY_WAIT, start=1):
        if wait:
            time.sleep(wait + random.uniform(0, 5))
        try:
            return requests.get(url, headers={'User-Agent': BROWSER_UA}, timeout=60).json()
        except Exception as e:
            last = e
            print(f"    ! {label} 名冊第 {attempt} 次抓取失敗（{type(e).__name__}: {e}）")
    raise last


PREREG = {
    "title": "P10 台股 · 純價格動能 paper track — v0（雙線 L12/L6，PREREG，2026-09-16 凍結）",
    "frozen_date": "2026-09-16",
    "positioning": (
        "P10 台股版是零基本面成分、全機械、自帶 NAV 的純價格動能 paper track——"
        "鏡射美股版 P10（/research/price-momentum/）於台股市場：除股票名單、"
        "基準與資料來源三處外，規則、門檻與程式路徑逐字相同，用意是把兩個市場"
        "的表現差異歸因到市場本身，而不是規則本身。它不是收斂面：不回饋 DD 裁決"
        "鏈、不進 picks/GRP/三軌/cockpit 任何清單，不得被其他 session 引用為"
        "「某檔在 P10 台股上」的選股依據。個股層零人為干預；唯一人類接觸點是 "
        "prereg 的 review points 與 kill conditions。"
    ),
    "universe_and_data": {
        "universe": (
            "上市普通股加上上櫃普通股（2026-09-16 同日第二次修正，原設計僅上市，見下）。"
            "上市來源：證交所 OpenAPI t187ap03_L（上市公司基本資料，requests、瀏覽器 UA、"
            "timeout 60）；上櫃來源：櫃買中心 OpenAPI mopsfin_t187ap03_O（上櫃公司基本資料，"
            "同樣的抓法）。兩邊都只保留公司代號為 4 位數字者（排除 ETF、權證、特別股），"
            "金融股保留——P10 是純價格序列，美股版也未排除任何 GICS 產業。每檔記 name"
            "（公司簡稱）與 sector（產業別代碼轉中文，上市上櫃共用同一張對照表，兩個交易所"
            "的產業別編碼體系相同）。創新板不納入（公司簡稱以「-創」結尾者；API 無板別欄位，"
            "用簡稱慣例辨識，上市上櫃同一條規則，上櫃目前查無此類名字）。上市或上櫃日期距"
            "執行日不足 365 天者不納入——上市用證交所「上市日期」、上櫃用櫃買中心"
            "「DateOfListing」，都不用價格筆數算，因為 yfinance 的歷史可能含興櫃時期價格。"
            "同一代號若兩邊都出現（理論上不會發生），以上市資料優先。"
            "（創新板與上市未滿一年兩條排除規則為 2026-09-16 第一天修正：首次 inception 後"
            "同日、任何換倉前撤回重建，起因是 7610 聯友金屬-創 以 2025-09-09 上市之姿排兩線"
            "第一。名單擴為上市 ∪ 上櫃為同日第二次修正：原先上櫃不納入，本次撤回重建改為"
            "納入，同樣在任何換倉前完成，未發生任何換倉。）"
        ),
        "liquidity_gate": (
            "流動性閘（美股版沒有的一步，因為美股版直接借用 S&P 500 成分當大型股"
            "代理）：在通過 253 筆收盤門檻的名字中，計算最近 120 個交易日「收盤 "
            "× 成交股數」的中位數，降冪排序取前 300 名為本週 universe（同分以代號"
            "字母序 tie-break）。只有這 300 檔進入 L12/L6 計分；掉出前 300 名視為"
            "不合格，於下一次月度換倉賣出，與美股版指數剔除的處理邏輯一致。"
        ),
        "prices": (
            "把全部 4 位數字代號（yfinance 代碼 {代號}.TW）+ 0050.TW 切成每批約 "
            "100 檔，逐批呼叫 yf.download(period='2y', interval='1d', "
            "auto_adjust=True, group_by='ticker', threads=True)（下載參數、批次"
            "與重試邏輯逐字沿用美股版做法），批間 sleep 後合併回同一份 "
            "DataFrame；整批下載失敗（0050 序列是否成功、≥253-close 覆蓋率是否"
            "達標）即指數退避重試，最多 4 次嘗試（約 20s／60s／150s 遞增＋"
            "jitter）。"
        ),
        "sufficiency_floor": "個股資料充足門檻：dropna 後 close series 長度 ≥ 253，否則排除（記入 coverage 統計）。",
    },
    "signal": {
        "definition": "c＝該 ticker dropna 後的還原收盤 series，最後一筆為 t。",
        "ret_12_1": "ret_12_1 = c.iloc[-22] / c.iloc[-253] - 1（12-1 動能：跳過最近 21 個交易日的 11 個月報酬，這是文獻標準定義）。",
        "vol": "win = c.iloc[-253:-21]；vol = win.pct_change().dropna().std() * sqrt(252)（與報酬同窗的年化波動）。",
        "score": "score = ret_12_1 / vol。vol 為 0 或 NaN → 排除。",
    },
    "eligibility": {
        "gate_1": "ret_12_1 > 0（絕對動能——內建熊市閥）。",
        "gate_2": "c.iloc[-1] > 200DMA（最近 200 筆 close 的簡單平均；不足 200 筆 → 排除）。",
        "no_extra_vetoes": "沒有 +250% 過熱否決、沒有任何 revision/獲利/估值條件——這是刻意的，prereg 已明文。",
        "heat_flag": "Heat flag（純資訊、非否決）：plain 12M 報酬 c.iloc[-1]/c.iloc[-253] - 1 > 2.5 → 該持股掛 heat flag。",
    },
    "selection_buffer_weight": {
        "ranking": "對 eligible 名單按 score 降冪排名；score 同分以 ticker 字母序 tie-break（穩定排序疊在字母序 universe 上），排名完全確定性。",
        "zones": "買進區 = top 10；持有區 = top 40（eligible 排名；跌出 top 40 或變不合格 → 賣）。",
        "monthly_rebalance": (
            "每月 rebalance：先賣出「不在 eligible top 40 內」的持股（變不合格者自然不在名單內，"
            "同一條規則覆蓋）；空出的席位由排名最高的未持有 eligible 名字依序補入，補到 10 席或"
            "名單耗盡；補不滿的席位留現金（報酬 0），不硬湊。"
        ),
        "weight_reset": "Rebalance 時全組合重置等權：每檔持股權重 = NAV/10 ÷ 該日收盤價 → 換算成 units 記帳；現金 = NAV × (10 − 持股數)/10。",
    },
    "nav_accounting": {
        "inception": "Inception：首次執行日 = 首次 rebalance，NAV = 100.0；nav_bench 同日以 0050.TW 收盤 normalize 至 100。",
        "mark_to_market": "每次執行（週更）mark to market：NAV = cash + Σ units × 該檔最新收盤；0050.TW 同步。",
        "rebalance_trigger": "Rebalance 觸發：2026-12 以前，本次執行的日曆月份 ≠ last_rebalance_month → 先 mark to market，再以當日收盤執行 rebalance。2027-01 起（2026-12-03 改）：每月第一個交易日換倉，遇台股休市順延到下一個交易日；排名、資格與流動性前 300 名用上個月最後一個交易日的收盤，先以舊持股 mark to market 到換倉日收盤，再以換倉日收盤成交。",
        "idempotency": "同日重跑冪等：nav_series 同日期覆蓋不重複 append；同日重跑 rebalance 則以確定性結果覆蓋當日那筆 rebalance_history。",
        "rebalance_history_fields": "rebalance_history 每筆記：date、sells、buys、期末 holdings（ticker/name/rank/score/units）、eligible 數、現金席位數。",
    },
    "turnover": {
        "definition": "每次 rebalance 記 n_sells。turnover_12m_annualized = 近 12 次 rebalance 的 Σ n_sells / 10（不足 12 次先照實際次數年化，標註 partial: true）。",
    },
    "fail_safe": (
        "以下任一 → print warning、exit 0、完全不動 track.json：TWSE OpenAPI 抓取失敗，或 "
        "4 位數字代碼少於 700 筆；TPEx OpenAPI 抓取失敗，或 4 位數字代碼少於 500 筆——兩邊"
        "任一縮水都中止，不准只用單邊資料靜默跑完；價格資料充足（≥253 closes）的 ticker 數"
        "少於 250（涵蓋全部上市 ∪ 上櫃代碼，非僅流動性前 300）；0050.TW 序列為空；任何未捕捉"
        "例外（top-level try/except 包 main）。"
    ),
    "kill_conditions": {
        "evaluation_point": "正式評估點 2028-09-16（24 個月）；期中讀數可看、不具裁決力。No re-tuning、no re-adding、closed stays closed。",
        "kill_1": "24 個月 NAV 落後 0050.TW 且 Max DD 比 0050.TW 深 → 關閉。",
        "kill_2": "不適用：台股沒有可對帳的 revision-momentum 對照線（美股版對 Momentum-5 shadow line C），本條直接標示不適用，不生成替代條件。",
        "kill_3": "turnover_12m_annualized > 300%（即 12 個月 Σ n_sells > 30）→ 緩衝帶設計失敗，回爐（此條可提前觸發）。",
    },
    "disclosure": (
        "誠實標注：paper track、無交易成本、機械式、非投資建議。不是收斂面，不進任何裁決鏈"
        "（picks/GRP/三軌/cockpit）。個股層零人為干預；唯一人類接觸點是本 prereg 的 review "
        "points 與 kill conditions。本序列與美股版 P10 為同一套規則在不同市場的對照組，差異"
        "只在名單、基準與資料來源三處。"
    ),
    "two_line_expansion": {
        "title": "雙線設計（L12/L6，台股版自 inception 起即雙線並跑，與美股版同一套規則）",
        "objective": "P10 台股版兩條線並跑，回答「慢動能 vs 快動能誰對」，在台股市場對照美股版的同一問題。",
        "l12": "L12（慢線）：即上述訊號/資格/選股緩衝權重/NAV 記帳/換手/fail-safe/kill conditions 全部規格。",
        "l6": (
            "L6（快線）：與 L12 的唯一變數是 lookback，其餘 byte-identical：ret_6_1 = "
            "c.iloc[-22] / c.iloc[-127] - 1（6-1 動能：跳過最近 21 個交易日的 5 個月報酬）；"
            "win = c.iloc[-127:-21]；vol = win.pct_change().dropna().std() * sqrt(252)；"
            "score = ret_6_1 / vol。資格：ret_6_1 > 0 + 同一條 200DMA 閘。資料充足門檻維持 "
            "≥253（刻意：兩線 universe 必須完全相同，否則 lookback 不是唯一變數）。Heat flag "
            "定義不變（plain 12M > +250%，是名字的屬性非訊號的屬性，兩線共用）。top10/top40 "
            "緩衝、月度換倉、等權重置、現金席位、換手統計：全部與 L12 同一套規則、同一套程式"
            "路徑。"
        ),
        "inception": "兩線同日 inception、各自 NAV=100、各自持股/現金/換手記帳，完全獨立。",
        "tie_break": "排序 tie-break：score 同分以 ticker 字母序（穩定排序）——兩線同規則。",
        "turnover_kill_watch_note": "turnover kill watch：僅在滿 12 次 rebalance 窗口觸發——兩線同規則。",
        "multiple_testing_honesty": (
            "多重檢定誠實：兩條線並跑提高其中一條靠運氣贏的機率。「贏」的定義＝同時打敗 "
            "0050.TW 與另一條線，且 Max DD 不更差。輸的線記錄結論後關閉，不重調、不復活。"
        ),
        "per_line_kill_conditions": (
            "Kill conditions 逐線獨立適用：kill ①（vs 0050.TW）與 kill ③（換手 >300%）每條線"
            "各自評，kill ③ 門檻兩線同為 300%——這是成本可行性判準不是公平性判準。kill ②"
            "（vs revision-momentum 對照線）在台股版不適用，兩線皆同。"
        ),
        "blend_clause": (
            "50/50 混合 NAV 是事後衍生物：隨時可從兩條 nav_series 直接計算，不另立第三條線、"
            "不是收斂面；prereg 明文禁止未來 session 以「混合表現好」為由把混合升格為正式線"
            "（那是新規格，須重走 prereg）。"
        ),
    },
    "market_adaptation": {
        "title": "市場調整（台股版與美股版的三處差異；其餘規格逐字相同）",
        "universe_swap": (
            "名單來源由 Wikipedia S&P 500 + NQ100_EXTRAS 換成證交所 OpenAPI 上市公司名冊 "
            "∪ 櫃買中心 OpenAPI 上櫃公司名冊（4 位數字代碼、金融股保留、創新板不納入、"
            "上市或上櫃未滿 365 天不納入；同代號兩邊都有時以上市優先，理論上不會發生），"
            "並加一道美股版沒有的流動性閘：對通過 253 筆收盤門檻的名字，取最近 120 個交易日"
            "「收盤 × 成交股數」中位數，降冪取前 300 名為本週 universe——這是用價量資料機械"
            "代理「大型股」，功能等同美股版用 S&P 500 成分篩大型股。（原設計僅納入上市、"
            "上櫃不納入；2026-09-16 同日第二次修正改為上市 ∪ 上櫃——P10 是市場純價格動能的"
            "機械測試，沒有理由只涵蓋半個市場。本次修正在首次 inception 後、任何換倉前完成，"
            "未發生任何換倉。）"
        ),
        "benchmark_swap": (
            "基準由 SPY 換成元大台灣 50（0050.TW）還原收盤——0050 對台股的代表性等同 SPY "
            "對美股，但集中度更高（成分股中台積電占比約五成到六成）；加權指數 ^TWII 不含"
            "股利、會讓基準變好打，故不用。名單納入上櫃後，與基準的母體已不完全對齊——"
            "0050 成分股全部是上市股，不含任何上櫃股；這是已知取捨，不因此換基準。"
        ),
        "kill_2_swap": (
            "kill ②（與 Momentum-5 shadow line C 對帳）不適用——台股沒有對應的 "
            "revision-momentum 對照線可供對帳，本條在台股版直接標示不適用，不生成替代條件。"
        ),
        "trading_calendar_note": (
            "台股一年約 245 個交易日，MIN_CLOSES=253 筆收盤約等於 12.4 個月，比美股（一年約 "
            "252 個交易日）略長；此常數刻意不因市場調整，維持與美股版逐字相同的資料充足門檻。"
        ),
    },
}


class FailSafeAbort(Exception):
    """Raised for any of the fail-safe conditions above — caught in main()
    to print a warning and exit 0 without touching track.json."""


def fetch_twse_listed(as_of_date):
    """TWSE 上市公司名冊 — OpenAPI t187ap03_L（requests、瀏覽器 UA、timeout
    60），與 minervini-quality-backtest 的 universe_builder.py::fetch_twse_tickers()
    同一種抓法（見 data/universe_builder.py 第 85-105 行）。只保留公司代號為 4
    位數字者（排除 ETF/權證/特別股）；金融股保留（P10 是純價格序列，不排除任何
    產業）。產業別代碼經 SECTOR_MAP 轉中文，不在表內者記「未分類」。回傳
    (code_map, listed_raw)：code_map = {code: {'name': 公司簡稱, 'sector': ...,
    'market': 'TWSE'}}，listed_raw = API 原始筆數（4 位數字過濾前），供 coverage
    揭露用。少於 MIN_LISTED_TW 筆 4 位數字代碼 → FailSafeAbort。

    2026-09-16 day-1 amendment（首次 inception 後同日、任何換倉前撤回重建）：
    另排除兩類——(a) 創新板：公司簡稱以「-創」結尾（API 無板別欄位，這是證交所
    的簡稱慣例）；(b) 上市未滿 MIN_LISTING_DAYS 天：以 API 的「上市日期」計，
    因 yfinance 的 .TW 歷史含興櫃時期價格，253 筆收盤不能代表上市年資（首例
    7610 聯友金屬-創，2025-09-09 上市卻有 852 筆收盤）。

    2026-09-16 day-2 amendment（同一天再次修正，見 fetch_tpex_listed() 與
    PREREG['market_adaptation']['universe_swap']）：universe 由「僅上市」擴為
    「上市 ∪ 上櫃」，`market` 欄位即為這次修正新增，供 build() 合併與 holdings
    標記市場用。"""
    try:
        data = _get_json_with_retry(TWSE_LISTED_URL, 'TWSE')
    except Exception as e:
        raise FailSafeAbort(f"TWSE OpenAPI t187ap03_L fetch failed ({type(e).__name__}: {e})")

    listed_raw = len(data)
    code_map = {}
    for row in data:
        code = str(row.get('公司代號', '')).strip()
        if not (len(code) == 4 and code.isdigit()):
            continue
        name = str(row.get('公司簡稱', '')).strip()
        if name.endswith(INNOVATION_BOARD_SUFFIX):
            continue  # 創新板 excluded (2026-09-16 amendment)
        listed_str = str(row.get('上市日期', '')).strip()
        try:
            listed_on = datetime.strptime(listed_str, '%Y%m%d').date()
        except ValueError:
            continue  # unparsable listing date -> treated as not yet seasoned
        if (as_of_date - listed_on).days < MIN_LISTING_DAYS:
            continue  # listed < MIN_LISTING_DAYS ago (2026-09-16 amendment)
        ind_code = str(row.get('產業別', '')).strip()
        code_map[code] = {'name': name, 'sector': SECTOR_MAP.get(ind_code, '未分類'),
                          'listed': listed_on.isoformat(), 'market': 'TWSE'}

    if len(code_map) < MIN_LISTED_TW:
        raise FailSafeAbort(
            f"TWSE listed 4-digit codes only {len(code_map)} (< {MIN_LISTED_TW})")
    return code_map, listed_raw


def fetch_tpex_listed(as_of_date):
    """TPEx 上櫃公司名冊 — OpenAPI mopsfin_t187ap03_O（requests、瀏覽器 UA、
    timeout 60）。2026-09-16 day-2 amendment：universe 由「僅上市」擴為「上市 ∪
    上櫃」，本函式與 fetch_twse_listed() 並列，過濾規則逐字相同，只是欄位名換成
    該 API 的英文欄位：SecuritiesCompanyCode（代號）、CompanyAbbreviation（簡
    稱）、SecuritiesIndustryCode（產業別代碼，與證交所同一套編碼體系）、
    DateOfListing（上櫃日期，格式同為 YYYYMMDD，已實測確認）。只保留代號為 4
    位數字者；簡稱以「-創」結尾者排除（上櫃理論上沒有創新板名字，規則仍與上市
    一致）；上櫃日期距 as_of_date 不足 MIN_LISTING_DAYS 天者排除；產業別代碼查
    同一張 SECTOR_MAP，查不到記「未分類」。回傳 (code_map, listed_raw)：
    code_map = {code: {'name': 公司簡稱, 'sector': ..., 'market': 'TPEx'}}，
    listed_raw = API 原始筆數（4 位數字過濾前）。少於 MIN_LISTED_TPEX 筆 4 位
    數字代碼 → FailSafeAbort。API 抓取失敗同樣 → FailSafeAbort（不准只用上市單
    邊靜默縮水，見 PREREG['fail_safe']）。"""
    try:
        data = _get_json_with_retry(TPEX_LISTED_URL, 'TPEx')
    except Exception as e:
        raise FailSafeAbort(f"TPEx OpenAPI mopsfin_t187ap03_O fetch failed ({type(e).__name__}: {e})")

    listed_raw = len(data)
    code_map = {}
    for row in data:
        code = str(row.get('SecuritiesCompanyCode', '')).strip()
        if not (len(code) == 4 and code.isdigit()):
            continue
        name = str(row.get('CompanyAbbreviation', '')).strip()
        if name.endswith(INNOVATION_BOARD_SUFFIX):
            continue  # 創新板 excluded (rule parity with TWSE side; TPEx has none today)
        listed_str = str(row.get('DateOfListing', '')).strip()
        try:
            listed_on = datetime.strptime(listed_str, '%Y%m%d').date()
        except ValueError:
            continue  # unparsable listing date -> treated as not yet seasoned
        if (as_of_date - listed_on).days < MIN_LISTING_DAYS:
            continue  # listed < MIN_LISTING_DAYS ago
        ind_code = str(row.get('SecuritiesIndustryCode', '')).strip()
        code_map[code] = {'name': name, 'sector': SECTOR_MAP.get(ind_code, '未分類'),
                          'listed': listed_on.isoformat(), 'market': 'TPEx'}

    if len(code_map) < MIN_LISTED_TPEX:
        raise FailSafeAbort(
            f"TPEx listed 4-digit codes only {len(code_map)} (< {MIN_LISTED_TPEX})")
    return code_map, listed_raw


def compute_line_signal(c, far_idx):
    """far_idx = FAR_IDX_L12 (-253, 12-1 momentum) or FAR_IDX_L6 (-127,
    6-1 momentum) — the ONLY variable that differs between the two lines.
    Near anchor is always -22 (skip most-recent 21 trading days); vol
    window is c.iloc[far_idx:-21]. Returns None if vol is 0/NaN (the only
    compute-time exclusion)."""
    ret = c.iloc[-22] / c.iloc[far_idx] - 1.0
    win = c.iloc[far_idx:-21]
    vol = win.pct_change().dropna().std() * VOL_ANNUALIZE
    if vol == 0 or pd.isna(vol):
        return None
    return dict(ret=float(ret), vol=float(vol), score=float(ret / vol))


def compute_ticker(c):
    """c: dropna'd adjusted-close Series (ascending by date), already gated
    by the caller to len(c) >= MIN_CLOSES. Returns (base, sig_l12, sig_l6):
    base = lookback-independent metrics shared by both lines (price,
    above200 200DMA gate, heat flag — heat is a property of the NAME, not
    of a line); sig_l12/sig_l6 = that line's (ret, vol, score), or None if
    that line's vol is 0/NaN."""
    ma200 = c.rolling(MA_WINDOW).mean().iloc[-1] if len(c) >= MA_WINDOW else np.nan
    above200 = bool(c.iloc[-1] > ma200) if pd.notna(ma200) else False
    ret12_plain = c.iloc[-1] / c.iloc[-253] - 1.0
    heat = bool(ret12_plain > HEAT_RET12)
    base = dict(price=float(c.iloc[-1]), above200=above200, heat=heat)

    sig_l12 = compute_line_signal(c, FAR_IDX_L12)
    sig_l6 = compute_line_signal(c, FAR_IDX_L6)
    return base, sig_l12, sig_l6


def build_elig(rows):
    """rows: {ticker: {price, above200, heat, ret, vol, score, eligible}}
    for ONE line. Returns the eligible subset, ranked by score descending
    (stable mergesort — score ties break by ticker alphabetical order,
    since rows were inserted in alphabetical ticker order)."""
    if not rows:
        return pd.DataFrame(columns=['price', 'above200', 'heat', 'ret', 'vol', 'score', 'eligible', 'rank'])
    df = pd.DataFrame(rows).T
    elig = df[df['eligible'].astype(bool)].sort_values(
        'score', ascending=False, kind='mergesort').copy()
    elig['rank'] = range(1, len(elig) + 1)
    return elig


def month_of(date_str):
    return date_str[:7]


def compute_turnover_flags(rebalance_history):
    """turnover_12m_annualized_pct: sum(n_sells) over the trailing
    TURNOVER_WINDOW rebalances / N_SEATS, expressed as a percent; with fewer
    than TURNOVER_WINDOW rebalances on record, annualize off the actual
    count instead and flag partial: true. Shared by the inception and
    weekly-update paths (and by both lines) so a same-day rerun is fully
    idempotent.

    turnover_kill_watch only arms on a FULL 12-rebalance window: kill
    condition #3 is defined on 12 個月 Σ n_sells > 30, and annualizing a
    partial window extrapolates noise (3 sells at the second rebalance
    would read as 360%)."""
    rebal_events = [r for r in rebalance_history if r['event'] in ('inception', 'rebalance')]
    window = rebal_events[-TURNOVER_WINDOW:]
    n_events = len(window)
    turnover_sum = sum(r.get('n_sells', 0) for r in window)
    if n_events == 0:
        turnover_pct, partial = None, True
    elif n_events >= TURNOVER_WINDOW:
        turnover_pct, partial = round(turnover_sum / N_SEATS * 100, 1), False
    else:
        annualized_sells = turnover_sum / n_events * TURNOVER_WINDOW
        turnover_pct, partial = round(annualized_sells / N_SEATS * 100, 1), True
    return {
        'turnover_12m_annualized_pct': turnover_pct,
        'turnover_partial': partial,
        'turnover_kill_watch': bool(turnover_pct is not None and not partial
                                    and turnover_pct > TURNOVER_KILL_PCT),
    }


# ── download resilience (byte-identical to build_price_momentum.py) ──
DOWNLOAD_BATCH_SIZE = 100
MAX_DOWNLOAD_ATTEMPTS = 4
RETRY_BACKOFF_SECONDS = (20.0, 60.0, 150.0)  # before attempts 2, 3, 4 respectively


def _count_price_sufficient(px, tickers):
    """How many of `tickers` have >=MIN_CLOSES dropna'd closes in `px`.
    Shared by the download-retry gate and build()'s own per-ticker loop so
    both use identical counting logic."""
    n = 0
    for t in tickers:
        try:
            c = px[t]['Close'].dropna()
        except Exception:
            continue
        if len(c) >= MIN_CLOSES:
            n += 1
    return n


def _download_prices_once(all_tickers):
    """One attempt: download all_tickers (already includes BENCH_TICKER) in
    DOWNLOAD_BATCH_SIZE-sized chunks with the SAME yf.download kwargs the
    US line uses, then concat into one DataFrame with the same
    px[ticker]['Close'] column shape. A chunk that raises is skipped (not
    fatal by itself) — the resulting bench/coverage check in the caller
    decides whether this whole attempt counts as a failure."""
    frames = []
    n_chunks = (len(all_tickers) + DOWNLOAD_BATCH_SIZE - 1) // DOWNLOAD_BATCH_SIZE
    for i in range(0, len(all_tickers), DOWNLOAD_BATCH_SIZE):
        chunk = all_tickers[i:i + DOWNLOAD_BATCH_SIZE]
        chunk_no = i // DOWNLOAD_BATCH_SIZE + 1
        try:
            frames.append(yf.download(chunk, period='2y', interval='1d', auto_adjust=True,
                                       group_by='ticker', progress=False, threads=True))
        except Exception as e:
            print(f"      ! batch {chunk_no}/{n_chunks} ({len(chunk)} tickers) raised "
                  f"{type(e).__name__}: {e} — skipped this batch")
        if chunk_no < n_chunks:
            time.sleep(3)
    if not frames:
        raise RuntimeError("all download batches failed")
    return pd.concat(frames, axis=1)


def download_prices_with_retry(tickers):
    """Retry the whole batched download up to MAX_DOWNLOAD_ATTEMPTS times
    with exponential backoff + jitter whenever 0050.TW comes back empty or
    price coverage is short. Returns (px, bench) on success; raises
    FailSafeAbort after the retry budget is exhausted."""
    all_tickers = tickers + [BENCH_TICKER]
    last_reason = None
    for attempt in range(1, MAX_DOWNLOAD_ATTEMPTS + 1):
        print(f"  · price download attempt {attempt}/{MAX_DOWNLOAD_ATTEMPTS} "
              f"({len(all_tickers)} tickers incl. {BENCH_TICKER}, batches of {DOWNLOAD_BATCH_SIZE})")
        try:
            px = _download_prices_once(all_tickers)
            bench = px[BENCH_TICKER]['Close'].dropna()
        except Exception as e:
            last_reason = f"attempt {attempt} raised {type(e).__name__}: {e}"
            print(f"    ! {last_reason}")
        else:
            if bench.empty:
                last_reason = f"attempt {attempt}: {BENCH_TICKER} price series empty after download"
                print(f"    ! {last_reason}")
            else:
                n_sufficient = _count_price_sufficient(px, tickers)
                if n_sufficient < MIN_PRICE_COVERAGE_TW:
                    last_reason = (f"attempt {attempt}: price coverage {n_sufficient} "
                                    f"< {MIN_PRICE_COVERAGE_TW}")
                    print(f"    ! {last_reason}")
                else:
                    print(f"    ✓ attempt {attempt} succeeded: {BENCH_TICKER} ok, "
                          f"coverage {n_sufficient} >= {MIN_PRICE_COVERAGE_TW}")
                    return px, bench
        if attempt < MAX_DOWNLOAD_ATTEMPTS:
            backoff = RETRY_BACKOFF_SECONDS[attempt - 1] + random.uniform(0, 5)
            print(f"    … retrying in {backoff:.0f}s")
            time.sleep(backoff)
    raise FailSafeAbort(
        f"price download failed after {MAX_DOWNLOAD_ATTEMPTS} attempts (last: {last_reason})")


# ── daily mark-only mode (2026-10-30, plumbing only — see DEPLOY_NOTE_20261030).
#    Between monthly rebalances holdings/units/cash are fixed, so a daily NAV
#    needs only the held names' closes plus the benchmark: no universe
#    download, no TWSE/TPEx listing fetch, no signal/rank refresh, no
#    rebalance. ──
MARK_ONLY_PERIOD = '3mo'     # long enough to backfill trading days a missed run skipped


def _close_series(px, t):
    """A ticker's dropna'd close series from a group_by='ticker' frame, or None."""
    try:
        c = px[t]['Close'].dropna()
    except Exception:
        return None
    return c if len(c) else None


def _close_on_or_before(c, date_str):
    """Latest close at or before date_str (compared as YYYY-MM-DD), or None."""
    if c is None:
        return None
    c = c[c.index.strftime('%Y-%m-%d') <= date_str]
    return float(c.iloc[-1]) if len(c) else None


def _upsert_nav_row(state, entry):
    """A row for a date already present is overwritten in place, never
    duplicated; nav_series stays in date order."""
    rows = [r for r in state['nav_series'] if r['date'] != entry['date']]
    rows.append(entry)
    rows.sort(key=lambda r: r['date'])
    state['nav_series'] = rows


def apply_splits(state, upto_date):
    """Splits / capital reductions (Yahoo `splits`; ratio = new shares per old
    share) dated after a holding's entry and on or before upto_date: units are
    multiplied by the ratio and entry/last price divided by it, so units *
    price keeps marking the same position on Yahoo's split-adjusted closes.
    Each split date is applied once per holding (splits_applied), so a split
    Yahoo lists late is still picked up on a later run. Cash returned with a
    capital reduction is not added — same price-return basis as dividends.
    Added 2026-10-30 after 6173.TWO's 0.94 reduction (10-07) was marked on the
    pre-reduction share count. Returns changelog lines."""
    events = []
    cache = {}
    for lk in LINE_KEYS:
        for h in state['lines'][lk]['holdings']:
            t = h['ticker']
            if t not in cache:
                try:
                    cache[t] = [(ts.strftime('%Y-%m-%d'), float(r)) for ts, r in yf.Ticker(t).splits.items()]
                except Exception as e:
                    print(f"    ! splits lookup failed for {t}: {type(e).__name__}: {e}")
                    cache[t] = []
            done = h.get('splits_applied', [])
            for d, ratio in cache[t]:
                if d <= h['entry_date'] or d > upto_date or d in done or ratio <= 0:
                    continue
                h['units'] = h['units'] * ratio
                h['entry_price'] = round(h['entry_price'] / ratio, 2)
                if h.get('last_price') is not None:
                    h['last_price'] = h['last_price'] / ratio
                done = done + [d]
                h['splits_applied'] = done
                events.append(f"[{lk}] {t} {d} 拆股／減資，股數乘 {ratio}，進場價與最新價除以 {ratio}。")
                print(f"    · [{lk}] {t}: split {ratio} on {d} applied to units")
    return events


def download_holdings_prices(tickers):
    """Held names (plus rebalance candidates in a full build) + BENCH_TICKER.
    2026-11-03: auto_adjust=False — Close is split/capital-reduction adjusted
    but not dividend adjusted, so re-marked past rows stay price-return; the
    latest bar is identical to the full build's auto_adjust=True close. Same
    retry/backoff budget; raises FailSafeAbort if the benchmark never comes back."""
    all_tickers = sorted(set(tickers)) + [BENCH_TICKER]
    last_reason = None
    for attempt in range(1, MAX_DOWNLOAD_ATTEMPTS + 1):
        try:
            px = yf.download(all_tickers, period=MARK_ONLY_PERIOD, interval='1d', auto_adjust=False,
                             group_by='ticker', progress=False, threads=True)
            bench = px[BENCH_TICKER]['Close'].dropna()
        except Exception as e:
            last_reason = f"attempt {attempt} raised {type(e).__name__}: {e}"
        else:
            if not bench.empty:
                return px, bench
            last_reason = f"attempt {attempt}: {BENCH_TICKER} price series empty after download"
        print(f"    ! {last_reason}")
        if attempt < MAX_DOWNLOAD_ATTEMPTS:
            backoff = RETRY_BACKOFF_SECONDS[attempt - 1] + random.uniform(0, 5)
            print(f"    … retrying in {backoff:.0f}s")
            time.sleep(backoff)
    raise FailSafeAbort(
        f"mark-only price download failed after {MAX_DOWNLOAD_ATTEMPTS} attempts (last: {last_reason})")


def load_state():
    if TRACK_JSON.exists():
        return json.loads(TRACK_JSON.read_text(encoding='utf-8'))
    return None


def mark_to_market(cash, holdings, price_now):
    """NAV = cash + sum(units * latest close). Falls back to the last known
    price (stale carry-forward) when a held ticker is missing this run."""
    total = float(cash)
    stale = []
    for h in holdings:
        p = price_now.get(h['ticker'])
        if p is None:
            p = h.get('last_price', h['entry_price'])
            stale.append(h['ticker'])
        else:
            h['last_price'] = p
        total += h['units'] * p
    return total, stale


def do_rebalance(nav, holdings, elig, price_now, as_of, name_map, market_map):
    """Sell anything not in this month's eligible top-40; backfill empty
    seats with the highest-ranked unheld eligible names; reset the WHOLE
    resulting holding set to equal weight NAV/N_SEATS. Shared code path for
    both lines — the caller passes in that line's own elig ranking.
    name_map = {ticker: 公司簡稱} — TW-only addition so each holding also
    carries a display name (design spec §四). market_map = {ticker: 'TWSE'|
    'TPEx'} — 2026-09-16 day-2 amendment, so each holding also carries which
    market it trades on."""
    top40 = set(elig.head(TOP_HOLD).index)
    held_tickers = [h['ticker'] for h in holdings]
    survivors = [t for t in held_tickers if t in top40]
    sells = [t for t in held_tickers if t not in top40]

    held_set = set(survivors)
    buys = []
    for t in elig.index:  # already rank-sorted, best first
        if len(survivors) + len(buys) >= N_SEATS:
            break
        if t in held_set:
            continue
        buys.append(t)
        held_set.add(t)

    new_tickers = survivors + buys
    seat_value = nav / N_SEATS
    new_holdings = []
    for t in new_tickers:
        p = price_now.get(t)
        if p is None or p <= 0:
            continue  # shouldn't happen — t is drawn from elig, itself priced off price_now
        row = elig.loc[t]
        units = seat_value / p
        new_holdings.append({
            'ticker': t,
            'name': name_map.get(t, ''),
            'market': market_map.get(t, ''),
            'entry_date': as_of,
            'entry_price': round(float(p), 2),
            'rank': int(row['rank']),
            'score': round(float(row['score']), 2),
            'heat': bool(row['heat']),
            'units': float(units),
            'last_price': float(p),
        })
    cash_seats = N_SEATS - len(new_holdings)
    cash = nav * cash_seats / N_SEATS
    return new_holdings, cash, sells, buys, cash_seats


def process_line_inception(elig, price_now, as_of, eligible_count, name_map, market_map):
    """Build one line's inception state (NAV=100, first rebalance). Shared
    by both L12 and L6 — see build()."""
    nav = 100.0
    holdings, cash, sells, buys, cash_seats = do_rebalance(nav, [], elig, price_now, as_of, name_map, market_map)
    for h in holdings:
        h['eligible'] = True  # rebalance-fresh holdings are always eligible by construction
    rebalance_history = [{
        'date': as_of, 'event': 'inception', 'sells': [], 'buys': buys,
        'holdings': [{'ticker': h['ticker'], 'name': h.get('name', ''), 'market': h.get('market', ''),
                      'rank': h['rank'], 'score': h['score'], 'units': round(h['units'], 6)} for h in holdings],
        'eligible_count': eligible_count, 'cash_seats': cash_seats, 'n_sells': 0,
    }]
    line_state = {
        'cash': cash,
        'holdings': holdings,
        'rebalance_history': rebalance_history,
        # computed off the just-built rebalance_history (not []) so a same-day
        # rerun is idempotent from the very first write — flags must not
        # change between the inception write and the next run's recompute.
        'flags': compute_turnover_flags(rebalance_history),
    }
    return line_state, nav


def process_line_update(line_key, elig, price_now, as_of, is_new_month, line_state,
                         eligible_count, data_gaps_out, name_map, market_map):
    """Mark-to-market (and rebalance, if is_new_month) one line's existing
    state in place. Shared by both L12 and L6 — see build(). Returns
    (nav_now, changelog_event_or_None)."""
    cash = line_state['cash']
    holdings = line_state['holdings']

    if is_new_month:
        nav_pre, stale = mark_to_market(cash, holdings, price_now)
        if stale:
            print(f"    ! [{line_key}] stale price carried forward pre-rebalance for {stale}")
            data_gaps_out.append({'date': as_of, 'line': line_key,
                                  'reason': 'stale price pre-rebalance', 'tickers': stale})
        new_holdings, new_cash, sells, buys, cash_seats = do_rebalance(
            nav_pre, holdings, elig, price_now, as_of, name_map, market_map)
        for h in new_holdings:
            h['eligible'] = True  # rebalance-fresh holdings are always eligible by construction
        rebalance_entry = {
            'date': as_of, 'event': 'rebalance', 'sells': sells, 'buys': buys,
            'holdings': [{'ticker': h['ticker'], 'name': h.get('name', ''), 'market': h.get('market', ''),
                          'rank': h['rank'], 'score': h['score'], 'units': round(h['units'], 6)} for h in new_holdings],
            'eligible_count': eligible_count, 'cash_seats': cash_seats, 'n_sells': len(sells),
        }
        if line_state['rebalance_history'] and line_state['rebalance_history'][-1]['date'] == as_of:
            line_state['rebalance_history'][-1] = rebalance_entry
        else:
            line_state['rebalance_history'].append(rebalance_entry)
        line_state['holdings'] = new_holdings
        line_state['cash'] = new_cash
        nav_now = nav_pre  # equal-weight reset conserves total NAV, no transaction cost
        event = (f"[{line_key}] 月度機械換倉：賣出 {sells or ['無']}，買入 {buys or ['無']}，"
                 f"持股 {[h['ticker'] for h in new_holdings]}，現金席位 {cash_seats}。")
    else:
        nav_now, stale = mark_to_market(cash, holdings, price_now)
        if stale:
            print(f"    ! [{line_key}] stale price carried forward for {stale}")
            data_gaps_out.append({'date': as_of, 'line': line_key, 'reason': 'stale price', 'tickers': stale})
        # informational refresh only (rank/score/heat) — composition/units/cash untouched.
        # every holding carries an explicit `eligible` flag: a holding that dropped out
        # of this line's elig ranking (ret<=0 or below 200DMA) keeps its LAST KNOWN
        # rank/score/heat (staleness carried by the flag, not by blanking the values)
        # instead of being silently skipped.
        for h in holdings:
            h['eligible'] = bool(h['ticker'] in elig.index)
            if h['eligible']:
                row = elig.loc[h['ticker']]
                h['rank'] = int(row['rank'])
                h['score'] = round(float(row['score']), 2)
                h['heat'] = bool(row['heat'])
        line_state['holdings'] = holdings
        line_state['cash'] = cash
        event = None

    line_state['flags'] = compute_turnover_flags(line_state['rebalance_history'])
    return nav_now, event


def build(upto=None):
    now = datetime.now(timezone.utc)
    as_of = now.strftime('%Y-%m-%d')
    print(f"=== Price-Momentum TW (P10-TW) Build: {as_of} ===")

    # ── universe (2026-09-16 day-2 amendment): TWSE ∪ TPEx. Any single API
    #    failure aborts the whole build — never silently shrink to one side. ──
    code_map_twse, listed_raw_twse = fetch_twse_listed(now.date())
    code_map_tpex_raw, listed_raw_tpex = fetch_tpex_listed(now.date())
    # TWSE takes priority on a code collision (theoretical only — see spec).
    code_map_tpex = {c: info for c, info in code_map_tpex_raw.items() if c not in code_map_twse}
    n_tpex_dropped_dupe = len(code_map_tpex_raw) - len(code_map_tpex)

    twse_codes = sorted(code_map_twse.keys())
    tpex_codes = sorted(code_map_tpex.keys())
    # combined ticker list, kept fully alphabetical (by full ticker string) so
    # the existing score-tie-break-by-ticker-alphabetical-order convention
    # extends unchanged across both markets (see build_elig()).
    tickers = sorted([f"{c}.TW" for c in twse_codes] + [f"{c}.TWO" for c in tpex_codes])
    name_map = {f"{c}.TW": info['name'] for c, info in code_map_twse.items()}
    name_map.update({f"{c}.TWO": info['name'] for c, info in code_map_tpex.items()})
    market_map = {f"{c}.TW": 'TWSE' for c in twse_codes}
    market_map.update({f"{c}.TWO": 'TPEx' for c in tpex_codes})
    print(f"TWSE listed 4-digit codes, ex-創新板, listed >= {MIN_LISTING_DAYS}d: {len(twse_codes)} (raw API rows: {listed_raw_twse})")
    print(f"TPEx listed 4-digit codes, ex-創新板, listed >= {MIN_LISTING_DAYS}d: {len(tpex_codes)} (raw API rows: {listed_raw_tpex}"
          f"{f'; {n_tpex_dropped_dupe} dropped as TWSE-code duplicates' if n_tpex_dropped_dupe else ''})")
    print(f"combined universe (TWSE ∪ TPEx) 4-digit codes: {len(tickers)}")

    px, bench = download_prices_with_retry(tickers)
    # 2026-12-03: only settled closes (upto); in a first-trading-day rebalance month,
    # also cap at the rebalance day and rank on the signal day (PI.firstday_plan).
    plan, roll_forward = None, False
    if upto:
        px, bench = PI.cap_frame(px, upto), PI.cap_frame(bench, upto)
        if bench.empty:
            raise FailSafeAbort(f"no {BENCH_TICKER} close on or before {upto}")
    px_date = PI.day(bench.index[-1])
    plan = PI.firstday_plan(load_state(), PI.trading_days(px, BENCH_TICKER, bench), px_date)
    if plan:
        exec_date, signal_date = plan
        if px_date > exec_date:
            px, bench = PI.cap_frame(px, exec_date), PI.cap_frame(bench, exec_date)
            px_date, roll_forward = exec_date, True
        as_of = exec_date  # the rebalance is recorded on the day it trades
        print(f"  · 每月第一個交易日換倉：{signal_date} 收盤排名，{exec_date} 收盤成交")
    sig_px = PI.cap_frame(px, plan[1]) if plan else px  # ranks/eligibility on the signal day
    bench_close = float(bench.iloc[-1])

    price_now = {}
    price_sufficient = []
    n_price_sufficient_all = 0
    for t in tickers:
        try:
            c = px[t]['Close'].dropna()
        except Exception:
            continue
        p = _close_on_or_before(c, px_date)  # same close date as the benchmark (2026-10-30)
        if p is not None:
            price_now[t] = p
        if plan:
            c = sig_px[t]['Close'].dropna()
        if len(c) < MIN_CLOSES:
            continue
        n_price_sufficient_all += 1
        price_sufficient.append(t)
    print(f"price-sufficient (>=253 closes, ALL TWSE+TPEx listed): {n_price_sufficient_all}")

    if n_price_sufficient_all < MIN_PRICE_COVERAGE_TW:
        raise FailSafeAbort(f"price coverage {n_price_sufficient_all} < {MIN_PRICE_COVERAGE_TW}")

    # ── liquidity gate (design spec §2.1): among price-sufficient names,
    #    rank by trailing 120-session median Close*Volume, descending; keep
    #    top LIQUIDITY_TOP_N. Ties broken by ticker code ascending — built
    #    by iterating price_sufficient in alphabetical order (already sorted
    #    from `tickers`) then a stable sort, per the same tie-break
    #    convention build_elig() uses. ──
    liq_rows = []
    for t in price_sufficient:  # already alphabetical (derived from sorted codes)
        try:
            dv = (sig_px[t]['Close'] * sig_px[t]['Volume']).dropna()
        except Exception:
            continue
        if dv.empty:
            continue
        liq_rows.append((t, float(dv.iloc[-LIQUIDITY_WINDOW:].median())))
    liq_rows.sort(key=lambda x: x[1], reverse=True)  # stable: ties keep alphabetical order
    universe = [t for t, _ in liq_rows[:LIQUIDITY_TOP_N]]
    print(f"liquidity universe (top {LIQUIDITY_TOP_N} by {LIQUIDITY_WINDOW}d median $ volume): {len(universe)}")

    rows_l12 = {}
    rows_l6 = {}
    for t in universe:
        c = sig_px[t]['Close'].dropna()
        base, sig_l12, sig_l6 = compute_ticker(c)
        if sig_l12 is not None:
            row = dict(base)
            row.update(sig_l12)
            row['eligible'] = bool(sig_l12['ret'] > 0 and base['above200'])
            rows_l12[t] = row
        if sig_l6 is not None:
            row = dict(base)
            row.update(sig_l6)
            row['eligible'] = bool(sig_l6['ret'] > 0 and base['above200'])
            rows_l6[t] = row
    print(f"L12 scored (vol computable): {len(rows_l12)}")
    print(f"L6 scored (vol computable): {len(rows_l6)}")

    elig = {
        'L12': build_elig(rows_l12),
        'L6': build_elig(rows_l6),
    }

    coverage = dict(
        listed_raw=listed_raw_twse,
        listed_raw_tpex=listed_raw_tpex,
        twse_codes=len(twse_codes),
        tpex_codes=len(tpex_codes),
        price_sufficient_all=n_price_sufficient_all,
        universe=len(universe),
        universe_tpex=sum(1 for t in universe if market_map.get(t) == 'TPEx'),
        L12=dict(scored=len(rows_l12), eligible=int(len(elig['L12']))),
        L6=dict(scored=len(rows_l6), eligible=int(len(elig['L6']))),
    )
    print(f"coverage: {coverage}")

    state = load_state()
    data_gaps = []
    nav_now = {}
    split_events = apply_splits(state, px_date) if state else []
    # 2026-11-03: every row since the last rebalance, up to this build's close,
    # is (re)marked on the PRE-rebalance holdings with closes dated exactly on
    # each day (p10_price_integrity) — computed before process_line_update
    # touches any state. Held names and (in a rebalance month) the buy
    # candidates must have this close's own price, never an older one.
    pre_rows, raw = [], {}
    if state:
        is_new_month = bool(plan) or PI.old_rule_due(state, as_of)
        start = PI.window_start(state, LINE_KEYS)
        held = sorted({h['ticker'] for lk in LINE_KEYS for h in state['lines'][lk]['holdings']})
        cands = (sorted({t for lk in LINE_KEYS for t in elig[lk].head(2 * N_SEATS).index} - set(held))
                 if is_new_month else [])
        rpx, rbench = download_holdings_prices(held + cands)
        if PI.day(rbench.index[-1]) < px_date:
            raise FailSafeAbort(f"unadjusted {BENCH_TICKER} close for {px_date} missing")
        trading = PI.trading_days(rpx, BENCH_TICKER, rbench)
        # a zero-volume bar (market closed, e.g. a typhoon Friday) carries the
        # previous session's prices; that session is this build's real close
        trade_date = [d for d in trading if d <= px_date][-1]
        rdates = PI.plan_dates(state, trading, start, px_date)
        raw = {t: _close_series(rpx, t) for t in held + cands}
        raw = PI.ensure_exact(raw, held, [d for d, _ in rdates], MARK_ONLY_PERIOD, False, 'P10-TW 持股')
        if cands:
            raw = PI.ensure_exact(raw, cands, [trade_date], MARK_ONLY_PERIOD, False, 'P10-TW 換股候選')
        for t in held + cands:
            p = PI.close_on(raw.get(t), trade_date)
            if p is not None:
                price_now[t] = p
            elif t in price_now:
                del price_now[t]  # never mark or trade on an older close
        pre_rows = PI.mark_rows(state, LINE_KEYS, raw, rbench, rdates, KEYS) if rdates else []
        if is_new_month and pre_rows and pre_rows[-1].get('provisional'):
            raise FailSafeAbort(f"rebalance needs {trade_date} closes; missing for held {pre_rows[-1]['provisional']}")

    if state is None:
        # ── INCEPTION (both lines, same day) ──
        print(f"  · no existing track.json — building inception ({as_of}), both lines")
        lines_state = {}
        for lk in LINE_KEYS:
            line_state, nav = process_line_inception(
                elig[lk], price_now, as_of, coverage[lk]['eligible'], name_map, market_map)
            lines_state[lk] = line_state
            nav_now[lk] = nav
            print(f"    {lk} holdings: {[h['ticker'] for h in line_state['holdings']]}")
        state = {
            'schema': 'price-momentum-tw-v1',
            'benchmark': BENCH_TICKER,
            'prereg': PREREG,
            'as_of': as_of,
            'inception_date': as_of,
            'bench_close_inception': round(bench_close, 2),
            'last_rebalance_month': month_of(as_of),
            'nav_series': [],
            'lines': lines_state,
            'data_gaps': [],
            'changelog': [{
                'date': as_of,
                'event': 'P10 台股（雙線 L12/L6）PREREG 凍結（2026-09-16），兩線同日 inception。2026-09-15 的首次 inception 於同日撤回重建：名單加排創新板與上市未滿 365 天者（起因 7610 聯友金屬-創），撤回時尚未發生任何換倉。同日第二次修正：名單由僅上市擴為上市 ∪ 上櫃（合併後同一道流動性閘取前 300 名），同樣在任何換倉前撤回重建，未發生任何換倉。',
            }],
        }
    else:
        # ── WEEKLY UPDATE (both lines, shared last_rebalance_month trigger) ──
        is_new_month = bool(plan) or PI.old_rule_due(state, as_of)
        changelog_events = []
        for lk in LINE_KEYS:
            nav, event = process_line_update(
                lk, elig[lk], price_now, as_of, is_new_month,
                state['lines'][lk], coverage[lk]['eligible'], data_gaps, name_map, market_map)
            nav_now[lk] = nav
            if event:
                changelog_events.append(event)
        if is_new_month:
            lacking = sorted({h['ticker'] for lk in LINE_KEYS for h in state['lines'][lk]['holdings']
                              if PI.close_on(raw.get(h['ticker']), trade_date) is None})
            if lacking:
                raise FailSafeAbort(f"rebalance needs {trade_date} closes; missing for buys {lacking}")
            state['last_rebalance_month'] = month_of(as_of)
            if plan:
                for lk in LINE_KEYS:
                    state['lines'][lk]['rebalance_history'][-1]['signal_date'] = plan[1]
            for event in changelog_events:
                state['changelog'].append({'date': as_of, 'event': event})

    # ── shared tail: nav_series upsert by close date — runs for BOTH inception
    #    and weekly-update so a same-day rerun is fully idempotent ──
    nav_bench = round(100.0 * bench_close / state['bench_close_inception'], 2)
    nav_entry = {
        'date': px_date, 'nav_L12': round(nav_now['L12'], 2), 'nav_L6': round(nav_now['L6'], 2),
        'nav_bench': nav_bench, 'bench_close': round(bench_close, 2),
    }
    # A row dated after this build's close can only come from a daily
    # mark-only run that saw a newer close (Yahoo's latest bar can lag at
    # build time). Drop it so the next daily run re-marks it on the holdings
    # this build leaves behind — otherwise a rebalance week keeps a row
    # marked on the outgoing holdings.
    state['nav_series'] = [r for r in state['nav_series'] if r['date'] <= px_date]
    if pre_rows:
        PI.merge_rows(state, pre_rows, LINE_KEYS, 'nav_bench')
        PI.add_gaps(state, PI.provisional_gaps(pre_rows, 'price not yet published (full build)'))
        nav_entry = pre_rows[-1]
    else:
        _upsert_nav_row(state, nav_entry)  # inception, or a same-day rerun right after a rebalance
    state['as_of'] = as_of
    state['price_as_of'] = trade_date if state.get('nav_series') and pre_rows else px_date
    state['prereg'] = PREREG  # numbers are frozen; keep the verbatim block in sync regardless
    state['data_gaps'] = (state.get('data_gaps') or []) + data_gaps
    _add_deploy_notes(state)
    for event in split_events:
        state['changelog'].append({'date': px_date, 'event': event})

    print(f"    {nav_entry['date']}: nav_L12={nav_entry['nav_L12']:.2f}  nav_L6={nav_entry['nav_L6']:.2f}  "
          f"nav_bench={nav_bench:.2f}{'  暫估 ' + str(nav_entry['provisional']) if nav_entry.get('provisional') else ''}")
    for lk in LINE_KEYS:
        ls = state['lines'][lk]
        print(f"    {lk}: cash={ls['cash']:.2f}  holdings={[h['ticker'] for h in ls['holdings']]}  "
              f"flags={ls['flags']}")

    if plan:
        coverage['rebalance'] = {'signal_date': plan[1], 'exec_date': plan[0]}
        coverage['roll_forward'] = roll_forward
    if pre_rows:
        coverage['stale_provisional'] = PI.stale_provisional(state, [r['date'] for r in pre_rows], start)
        coverage['provisional'] = nav_entry.get('provisional')
    return state, coverage


def _add_deploy_notes(state):
    log = state.setdefault('changelog', [])
    for d, note in (('2026-10-30', DEPLOY_NOTE_20261030), ('2026-11-03', DEPLOY_NOTE_20261103),
                    ('2026-12-03', DEPLOY_NOTE_20261203)):
        if not any(e.get('event') == note for e in log):
            log.append({'date': d, 'event': note})


def build_mark_only(upto=None):
    """Daily mark-to-market (2026-10-30, `--mark-only`). Only nav_series, each
    holding's last_price, price_as_of and data_gaps change; holdings, units,
    cash, ranks, last_rebalance_month and as_of stay exactly as the last full
    build wrote them. Never rebalances — the monthly rebalance stays with the
    weekly full build.

    2026-11-03: re-marks EVERY row since the last rebalance (holdings are
    unchanged over that window) with closes dated exactly on each day; a
    missing close is refetched, then carried forward and the row flagged
    `provisional` until a later run finds the real close (p10_price_integrity).
    `upto` (YYYY-MM-DD, `--upto`) caps the latest close used — for audits and
    for re-running after the market has opened."""
    state = load_state()
    if state is None or not state.get('nav_series'):
        raise FailSafeAbort("no track.json yet — inception needs a full build")
    held = sorted({h['ticker'] for lk in LINE_KEYS for h in state['lines'][lk]['holdings']})
    print(f"=== Price-Momentum TW (P10-TW) mark-only: {len(held)} held tickers + {BENCH_TICKER} ===")

    px, bench = download_holdings_prices(held)
    if upto:
        bench = bench[bench.index.strftime('%Y-%m-%d') <= upto]
        if bench.empty:
            raise FailSafeAbort(f"no {BENCH_TICKER} close on or before {upto}")
    px_date = PI.day(bench.index[-1])
    last_date = state['nav_series'][-1]['date']
    if px_date < last_date:
        raise FailSafeAbort(f"latest {BENCH_TICKER} close {px_date} is older than the last nav row {last_date}")

    start = PI.window_start(state, LINE_KEYS)
    trading = PI.trading_days(px, BENCH_TICKER, bench)
    plan = PI.firstday_plan(state, trading, px_date)
    if plan:
        raise PI.RebalanceDue(plan[0], px_date)  # main() runs the full build capped at that close
    dates = PI.plan_dates(state, trading, start, px_date)
    split_events = apply_splits(state, px_date)
    closes = {t: _close_series(px, t) for t in held}
    closes = PI.ensure_exact(closes, held, [d for d, _ in dates], MARK_ONLY_PERIOD, False, 'P10-TW')
    rows = PI.mark_rows(state, LINE_KEYS, closes, bench, dates, KEYS)
    changes = PI.merge_rows(state, rows, LINE_KEYS, 'nav_bench')
    for lk in LINE_KEYS:
        for h in state['lines'][lk]['holdings']:
            p = PI.close_on(closes.get(h['ticker']), dates[-1][0]) if dates else None
            if p is not None:
                h['last_price'] = p

    state['price_as_of'] = dates[-1][0] if dates else px_date
    PI.add_gaps(state, PI.provisional_gaps(rows, 'price not yet published (mark-only)'))
    _add_deploy_notes(state)
    for event in split_events:
        state['changelog'].append({'date': px_date, 'event': event})

    last = rows[-1] if rows else state['nav_series'][-1]
    print(f"    re-marked {len(rows)} rows since {start}; {len(changes)} changed")
    print(f"    {last['date']}: nav_L12={last['nav_L12']:.2f}  nav_L6={last['nav_L6']:.2f}  nav_bench={last['nav_bench']:.2f}"
          f"{'  暫估 ' + str(last['provisional']) if last.get('provisional') else ''}")
    return state, {'mode': 'mark-only', 'price_as_of': state['price_as_of'], 'remarked': len(rows), 'changed': changes,
                   'provisional': last.get('provisional'),
                   'stale_provisional': PI.stale_provisional(state, [r['date'] for r in rows], start)}


def _existing_track_as_of():
    """Best-effort read of the current track.json's as_of, for the GH
    Actions warning annotation below. Must never raise — a missing or
    corrupt file just reads as unknown."""
    try:
        if TRACK_JSON.exists():
            return json.loads(TRACK_JSON.read_text(encoding='utf-8')).get('as_of')
    except Exception:
        pass
    return None


def _emit_gh_skip_warning(reason):
    """A fail-safe abort or uncaught exception used to be a silent exit 0
    (green workflow run, no trace). When running under GitHub Actions, also
    emit a `::warning::` workflow command so it shows up in the run
    summary, plus a GITHUB_STEP_SUMMARY line when available. No-op on a
    local run (keeps local output clean)."""
    if not os.environ.get('GITHUB_ACTIONS'):
        return
    stale_as_of = _existing_track_as_of() or '（無既有 track.json）'
    msg = f"{reason}；track.json 未更新，本週資料停在 {stale_as_of}"
    print(f"::warning title=P10-TW build skipped::{msg}")
    summary_path = os.environ.get('GITHUB_STEP_SUMMARY')
    if summary_path:
        try:
            with open(summary_path, 'a', encoding='utf-8') as f:
                f.write(f"- ⚠️ **P10-TW build skipped** — {msg}\n")
        except Exception:
            pass


def _write_track(state):
    TRACK_JSON.parent.mkdir(parents=True, exist_ok=True)
    TRACK_JSON.write_text(json.dumps(state, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(f"  ✓ wrote {TRACK_JSON.relative_to(ROOT)}")


def main():
    # Exit codes (2026-11-03; previously always 0, so a skipped build showed as
    # a green run): 0 ok · PI.EXIT_ABORT nothing written, the workflow retries
    # and turns red · PI.EXIT_DATA_WARNING written, but a row has stayed
    # provisional too long (needs a human).
    args = sys.argv[1:]
    mark_only = '--mark-only' in args
    upto = args[args.index('--upto') + 1] if '--upto' in args else None
    # 2026-12-03: never take an intraday bar as a close, whatever time the
    # (often delayed) scheduled run actually starts.
    cap = PI.settled_cap(MARKET_TZ, SETTLE_LOCAL)
    if upto is None or upto > cap:
        print(f"  · 收盤用到 {cap}（當地 {SETTLE_LOCAL} 以後才算當天收盤）")
        upto = cap
    wrote = False
    try:
        try:
            result = build_mark_only(upto) if mark_only else build(upto)
            roll = bool(result[1].get('roll_forward'))
        except PI.RebalanceDue as rd:
            # first trading day of the month: rank on the previous close, trade on this one
            print(f"  · {rd} — 改跑完整建置，收盤用到 {rd.exec_date}")
            result = build(rd.exec_date)
            roll = rd.latest > rd.exec_date
        if roll:
            # the run came late: write the rebalance, then mark the days after it on the new holdings
            _write_track(result[0])
            wrote = True
            print(f"  · 換倉日之後還有收盤，用新持股補到 {upto}")
            result = build_mark_only(upto)
    except FailSafeAbort as e:
        left = '換倉已寫入、之後的每日淨值沒補' if wrote else 'track.json left unchanged'
        print(f"  ✗ fail-safe triggered: {e} — {left}")
        _emit_gh_skip_warning(f"fail-safe triggered: {e}")
        sys.exit(PI.EXIT_ABORT)
    except Exception as e:
        left = '換倉已寫入、之後的每日淨值沒補' if wrote else 'track.json left unchanged'
        print(f"  ✗ build failed ({type(e).__name__}: {e}) — {left}")
        _emit_gh_skip_warning(f"build failed ({type(e).__name__}: {e})")
        sys.exit(PI.EXIT_ABORT)

    state, coverage = result
    _write_track(state)
    print(f"    coverage: {coverage}")
    for lk in LINE_KEYS:
        ls = state['lines'][lk]
        print(f"    {lk} holdings ({len(ls['holdings'])}): "
              f"{[(h['ticker'], h['name'], h.get('market'), h['rank'], h['score'], h.get('heat')) for h in ls['holdings']]}")
        print(f"    {lk} flags: {ls['flags']}")
    if coverage.get('provisional'):
        PI.gh_annotate('warning', 'P10-TW 暫估',
                       f"{state['price_as_of']} 缺當天收盤，先用前一筆暫代：{coverage['provisional']}；下次執行自動補正")
    if coverage.get('stale_provisional'):
        PI.gh_annotate('error', 'P10-TW 暫估太久',
                       f"這些日期的淨值到現在還在用舊收盤：{coverage['stale_provisional']}")
        sys.exit(PI.EXIT_DATA_WARNING)


if __name__ == '__main__':
    main()
