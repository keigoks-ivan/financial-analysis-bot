"""
Price-Momentum (P10) weekly paper-track builder — feeds
docs/research/price-momentum/track.json.

WHAT THIS IS
------------
P10 is a zero-fundamentals, fully mechanical, self-accounting-NAV pure
price-momentum paper track — deliberately the fourth, separate lens
alongside the RS+VCP screener (discovery radar), QGM (quality-gated
momentum) and Momentum-5/shadow (EPS-revision momentum). It is NOT a
convergence surface: it does not feed the DD verdict chain, does not enter
picks/GRP/three-track/cockpit, and must not be cited by any other session
as "ticker X is on P10" grounds for a position decision. There is zero
human intervention at the single-name level; the only human touchpoints
are this file's PREREG review points and kill conditions.

As of the 2026-09-01 two-line expansion (PREREG §11, folded into the same
v0 freeze before first commit), P10 runs TWO independent mechanical lines
side by side on the SAME universe/data to answer "slow momentum vs fast
momentum": L12 (12-1 lookback, the original §2-§8 spec, unchanged) and L6
(6-1 lookback — the ONLY variable that differs from L12; everything else —
eligibility shape, heat flag, buy/hold buffer, monthly rebalance,
equal-weight reset, cash seats, turnover accounting — is byte-identical
code shared by both lines).

FROZEN SPEC (PREREG'd 2026-09-01 — LOCKED, do not tune here)
--------------------------------------------------------------
Universe  : S&P 500 constituents (Wikipedia scrape, browser UA, `.` -> `-`,
            identical approach to build_momentum5.py) UNION NQ100_EXTRAS
            (24 tickers copied verbatim from scripts/screener.py — see
            below). On overlap the S&P sector wins. SAME universe feeds
            BOTH lines (§11: the data-sufficiency floor stays >=253 closes
            for both lines deliberately, so lookback is the only variable).
Signal (L12, slow line — §2, unchanged):
              c = a ticker's dropna'd adjusted-close series (>= 253 closes,
              else excluded from coverage).
              ret_12_1 = c.iloc[-22] / c.iloc[-253] - 1   (12-1 momentum:
                the standard skip-most-recent-month 11-month return)
              win = c.iloc[-253:-21]
              vol = win.pct_change().dropna().std() * sqrt(252)  (annualized
                vol over the SAME window as the return)
              score = ret_12_1 / vol.  vol == 0 or NaN -> excluded from L12.
Signal (L6, fast line — §11, 2026-09-01 addition): the ONLY delta from L12
  is the lookback window; everything else below is shared.
              ret_6_1 = c.iloc[-22] / c.iloc[-127] - 1   (6-1 momentum:
                skip-most-recent-month 5-month return; 127 mirrors
                build_momentum5.py's spy6 convention)
              win = c.iloc[-127:-21]
              vol = win.pct_change().dropna().std() * sqrt(252)
              score = ret_6_1 / vol.  vol == 0 or NaN -> excluded from L6.
Eligibility (all price-only, zero fundamentals; deliberately no +250%
veto and no revision/earnings/valuation gate — PREREG says so explicitly;
shared shape, evaluated independently per line off that line's own ret):
  1. ret_{12,6}_1 > 0                  (absolute-momentum bear-market valve)
  2. c.iloc[-1] > 200DMA (< 200 closes -> excluded; structurally unreachable
     here since the >=253 coverage floor already implies >= 200) — SAME
     200DMA gate for both lines.
  Heat flag (informational only, NOT a veto, shared by both lines — it is a
  property of the NAME, not of a line, per §11): plain 12M return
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
    same day. NAV = 100.0 for each line; nav_spy normalized to 100 the
    same day off SPY's close (one shared SPY series/benchmark).
  - Every run (weekly) marks each line to market: NAV = cash + sum(units *
    that ticker's latest close). SPY tracked once, shared.
  - Rebalance trigger: this run's calendar month != last_rebalance_month
    -> mark BOTH lines to market FIRST (on their outgoing holdings), THEN
    execute each line's rebalance at that same day's close. ONE shared
    last_rebalance_month drives both lines (same last_rebalance_month
    convention as build_momentum5_shadow.py).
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
  2028-09-01 / 24 months, with turnover (#3) allowed to fire early; per
  §11 these now apply INDEPENDENTLY to each line):
  1. 24-month NAV trails SPY AND max drawdown is worse than SPY -> close
     (per line).
  2. Reconciled against Momentum-5 shadow line C over the overlapping
     window; behind at BOTH the 12M and 24M checkpoints -> record "in this
     universe, revision momentum beat price momentum" and close (per line).
  3. turnover_12m_annualized > 300% -> the buffer-band design has failed,
     back to the drawing board (may fire before 24 months); 300% is a
     shared cost-viability threshold for BOTH lines, not a fairness knob —
     if L6 structurally can't stay under 300% turnover, that itself is the
     finding (fast momentum isn't investable at this seat count/buffer).
Multiple-testing honesty (§11, mirrors momentum5_shadow.py's culture):
  running two lines raises the odds one "wins" by luck alone. Winning
  requires beating BOTH SPY AND the other line, with max drawdown no
  worse. A losing line is recorded and closed — no re-tuning, no re-adding
  it later.
50/50 blend (§11): a derived quantity computable at any time straight off
  the two nav_series — never a third line, never promoted to a formal rule
  without a fresh PREREG.

FAIL-SAFE (mirrors scripts/build_momentum5.py culture)
-------------------------------------------------------
Any of the following -> print a warning, exit 0, and leave track.json
completely untouched:
  - Wikipedia scrape fails, or yields < 400 constituents.
  - Fewer than 400 tickers clear the >=253-close price-sufficiency floor
    (shared floor — gates both lines at once), AFTER exhausting the
    download retry budget below.
  - Any uncaught exception anywhere in the build (top-level try/except
    around main()).

DOWNLOAD RESILIENCE (2026-09-07 fix — plumbing only, no judgment change)
--------------------------------------------------------------------------
The 2026-09-05 run showed a single ~512-ticker yf.download burst, landing
13s after build_momentum5.py's own ~490-ticker burst in the same job, can
trip Yahoo's 429 rate limit (SPY comes back empty). To make that survivable
without touching any threshold, price value, or download parameter:
  - tickers + ['SPY'] is downloaded in ~100-ticker batches (identical
    download kwargs per batch, byte-identical to the old single call),
    concatenated into one DataFrame with the exact same
    px[ticker]['Close'] access shape the rest of the file already relies
    on.
  - The whole batched download is retried up to 4 attempts total, with
    exponential backoff + jitter (~20s / 60s / 150s) between attempts,
    whenever SPY comes back empty OR price coverage on that attempt is
    below MIN_PRICE_COVERAGE.
  - Only after all attempts fail does this escalate to the FAIL-SAFE abort
    above (exit 0, track.json untouched) — same fail-safe semantics, just
    given more chances to succeed first before giving up.
  - When running under GitHub Actions (GITHUB_ACTIONS env var set), a
    fail-safe abort or any uncaught exception also emits a
    `::warning title=P10 build skipped::...` annotation (and a
    GITHUB_STEP_SUMMARY line when available) naming the reason and the
    stale as_of date left in track.json, so a skipped run is visible in
    the Actions run summary instead of silently no-op'ing green.

ELIGIBILITY DISCLOSURE (2026-09-08 fix — presentation honesty, no judgment change)
------------------------------------------------------------------------------------
process_line_update()'s non-rebalance-week informational refresh only ever
recomputed rank/score/heat for holdings still present in that week's
eligible ranking. A holding that had since turned ineligible (its line's
ret_{12,6}_1 <= 0, or it fell below its 200DMA) was silently skipped by
that loop, so the page kept rendering its LAST eligible-week rank/score
untouched with no indication anything had changed (first observed
2026-09-07: CIEN on L12 fell below its 200DMA but still displayed its
stale 09-01 rank/score, colliding with AMAT's live rank 6). Every holding
(both lines, both the rebalance path and the informational-refresh path)
now carries an explicit `eligible` bool. Eligible holdings refresh
rank/score/heat as before; ineligible holdings keep their last-known
rank/score/heat UNCHANGED (staleness is carried by the flag, not by
blanking the values) — the front end reads this flag to disclose that the
number shown is stale and that the position sells at the NEXT monthly
rebalance (sell timing itself is unchanged — still governed by the
existing top-40 / ineligibility rule, never immediate). The judgment
layer (who gets sold, when, and why) is completely untouched; this is
presentation-layer honesty only.

Runs in the weekly-market-update GitHub Actions workflow (wired by
maintainer), same step family as build_momentum5.py.

DAILY MARK-ONLY (2026-10-30, plumbing only — no PREREG change)
---------------------------------------------------------------
`--mark-only` (daily-price-momentum workflow, Mon–Thu after the US close;
Friday's close comes from the Saturday full build) downloads only the held
names + SPY and re-marks both lines on that close: holdings, units, cash and
ranks are untouched and it never rebalances — the monthly rebalance still
happens only in the weekly full build above. nav_series rows are dated by the
close (price_as_of) rather than the run date from 2026-10-30 on; trading days
a missed run skipped are backfilled on the then-current holdings.
as_of keeps meaning "last full build".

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
from datetime import datetime, timezone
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
TRACK_JSON = ROOT / 'docs' / 'research' / 'price-momentum' / 'track.json'

WIKI_URL = 'https://en.wikipedia.org/wiki/List_of_S%26P_500_companies'
BROWSER_UA = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)'

# NQ100_EXTRAS — copied verbatim from scripts/screener.py (as of 2026-09-01),
# ticker -> sector. PREREG requires a straight copy, not an import, so this
# builder stays self-contained (see docstring / handoff spec §1, §9).
NQ100_EXTRAS = {
    'ARM':'Technology','MSTR':'Technology','SMCI':'Technology','APP':'Technology',
    'COIN':'Financials','DASH':'Consumer Disc','DDOG':'Technology','MNDY':'Technology',
    'TEAM':'Technology','TTD':'Technology','ZS':'Technology','RIVN':'Consumer Disc',
    'MELI':'Consumer Disc','GFS':'Technology','GEHC':'Health Care','WBD':'Communication',
    'LULU':'Consumer Disc','MRNA':'Health Care','CPRT':'Industrials','TTWO':'Communication',
    'WDAY':'Technology','ABNB':'Consumer Disc','PYPL':'Financials','PCAR':'Industrials',
}

# ── frozen thresholds (PREREG'd 2026-09-01, LOCKED — do not tune) ──
MIN_CLOSES = 253            # per-ticker data-sufficiency floor, SHARED by both lines (§1, §11)
MA_WINDOW = 200              # 200DMA eligibility gate, shared by both lines (§3)
VOL_ANNUALIZE = float(np.sqrt(252))
HEAT_RET12 = 2.5             # plain 12M return > +250% -> informational heat flag, shared (§3, §11)
FAR_IDX_L12 = -253           # L12 (slow line) far anchor — 12-1 momentum (§2)
FAR_IDX_L6 = -127            # L6 (fast line) far anchor — 6-1 momentum (§11)
TOP_BUY = 10                 # buy zone (documented; buys are drawn from the
                              # eligible ranking generally, see do_rebalance)
TOP_HOLD = 40                # hold zone / sell buffer (§4)
# 2026-12-04 持有人拍板：L6（快線）自 2026-12 換倉起，持有區改為全部合格名單（6-1 報酬 > 0 且收盤在
# 200 日線上就續抱），不再限前 40 名；買進、等權重置、換倉時點不變。L12 與台股不變。理由是降低換手
# （回放 2010–2026：每席每年賣出 4.07 → 1.48 次），不是績效。
L6_HOLD_ALL_FROM = '2026-12'
N_SEATS = 10
MIN_CONSTITUENTS = 400       # fail-safe floor on raw Wikipedia scrape (§7)
MIN_PRICE_COVERAGE = 400     # fail-safe floor on >=253-close ticker count (§7), shared by both lines
TURNOVER_WINDOW = 12         # trailing rebalances for turnover_12m_annualized (§6)
TURNOVER_KILL_PCT = 300.0    # kill condition #3 watch threshold (§8), same for both lines (§11)
LINE_KEYS = ('L12', 'L6')
# 2026-12-07 持有人要求：快線舊規則對照線（只有前 40 名才續抱，即 12-04 改規則前的做法），從 2026-12-05
# 換倉起跟正式快線分開記帳。用快線同一份排名、同一時點換倉、同一套記帳。存在 track.json 的
# shadow_lines，不放 lines：dd-screener、Koyfin 自選、自動 DD 讀 lines 的持股，對照線不能混進去。
SHADOW_KEY = 'L6T40'
SHADOW_SOURCE = {'L6T40': 'L6'}   # 對照線用哪一條正式線的排名


def all_lines(state):
    """正式線加對照線（對照線還沒建立時只有正式線）。"""
    out = dict(state['lines'])
    out.update(state.get('shadow_lines') or {})
    return out


def mark_keys(state):
    return LINE_KEYS + tuple(state.get('shadow_lines') or {})


def lines_view(state):
    """給 p10_price_integrity 用的唯讀視角：lines 裡多放對照線，算淨值列時一起算。"""
    v = dict(state)
    v['lines'] = all_lines(state)
    return v
# 2026-12-03: 收盤定稿時間（交易所當地）。還沒到就只用到前一天的收盤（PI.settled_cap）。
MARKET_TZ = 'America/New_York'
SETTLE_LOCAL = '16:30'
DEPLOY_NOTE_20261203 = (
    "2026-12-03 換倉時點改變（持有人 12-03 拍板，不是依績效挑選）：2027-01 起每月第一個交易日換倉，"
    "遇假日順延到下一個交易日；排名與資格用上個月最後一個交易日的收盤算，成交用每月第一個交易日的收盤。"
    "2026-12 那次照舊規則（第一次週六建置、前一個交易日收盤排名並成交），不補記、不跳過。"
    "同日加收盤定稿檢查：交易所當地時間還沒過定稿時刻，當天那根視為盤中價不用（12-02 美股每日排程"
    "被延到美東 12:40 才跑，盤中價被當成收盤寫入；下一次執行整段重算時自動改正）。選股、資格、"
    "緩衝、等權、記帳規則都不變。"
)
DEPLOY_NOTE_20261204 = (
    "2026-12-04 快線（L6）續抱條件改變（持有人 12-04 拍板，理由是降低換手，不是績效）：2026-12 換倉起，"
    "快線已持有的股票只要還在合格名單內（6-1 報酬大於 0、收盤在 200 日均線上）就續抱，不再限前 40 名。"
    "買進、等權重置、換倉時點都不變。慢線（L12）不變。歷史回放（2010 年至 2026-10，扣成本）："
    "原規則年化 21.2%、最大跌幅 −36.8%、每席每年賣出 4.07 次；新規則 20.9%、−34.0%、1.48 次。"
    "2010–2017 年新規則報酬較低（15.4% 對 19.7%），兩者月報酬差在統計上分不開。不設退回條件，"
    "關閉條件 ①②③ 照舊適用。"
)
DEPLOY_NOTE_20261207 = (
    "2026-12-07 加快線舊規則對照線（持有人要求，只供對照，不是第三條正式線）：從 2026-12-05 換倉起，"
    "另記一條「快線舊規則」，已持有的股票要在合格名單前 40 名內才續抱（12-04 改規則前的做法），"
    "其餘跟快線完全相同（同一份 6-1 排名、同一時點換倉、等權重置、記帳）。12-05 以前兩者是同一條，"
    "淨值相同。對照線不進任何清單，也不套用關閉條件。"
)

# One-time changelog note for the 2026-09-07 fetch-resilience + failure-
# visibility fix (see build()'s shared tail for the idempotency guard).
# Plumbing only — not a PREREG change, so it lives outside the PREREG dict.
DEPLOY_NOTE_20260907 = (
    "2026-09-07 抓取韌性與失敗可見性修復：yf.download 改分批（每批約 100 檔）＋整批重試"
    "（最多 4 次、指數退避＋jitter），並在 GitHub Actions 失敗時新增 ::warning:: 標註與 "
    "step summary 一行，讓中止不再靜默綠燈。純機械層 plumbing——未變動任何 PREREG 門檻常數、"
    "訊號/資格/排序/換倉/NAV 記帳/turnover 計算邏輯或 kill conditions。"
)

# One-time changelog note for the 2026-09-08 stale-rank disclosure fix (see
# process_line_update()'s informational-refresh branch and build()'s shared
# tail for the idempotency guard). Presentation-layer honesty only — not a
# PREREG change, so it lives outside the PREREG dict.
DEPLOY_NOTE_20260908 = (
    "2026-09-08 呈現誠實性修正：process_line_update 非換倉週的資訊性刷新過去只更新還在 "
    "eligible 名單內的持股（rank/score/heat），跌出資格的持股整檔被跳過、頁面照樣顯示凍結的舊 "
    "排名無任何標示（09-07 首例：CIEN 跌破 200DMA 仍顯示 09-01 舊排名，與 AMAT 撞號）。現在每 "
    "檔持股皆帶明確 eligible 旗標：合格持股照舊刷新，不合格持股保留最後已知 rank/score/heat（數 "
    "值不清空，staleness 由旗標承載），頁面對 eligible=false 的持股標示「排名／Score 為最後合格 "
    "時的舊值，將於下一次月度換倉賣出」。未變動任何裁決邏輯——賣出仍由既有 top-40／資格規則與 "
    "月度換倉時點決定，不是立即賣出。"
)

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
    "起因：台股 11-02 那列誤用前一交易日的持股收盤，美股同一套程式一併修正。"
    "S&P 500 成分股抓取失敗改為自動重試三次。只動資料處理，選股與換股規則不變。"
)
KEYS = ('nav_spy', 'spy_close', 'spy_close_inception')
LISTING_RETRY_WAIT = (0.0, 20.0, 60.0)  # 成分股抓取：第 1、2、3 次前的等待秒數（2026-11-03）

PREREG = {
    "title": "P10 純價格動能 paper track — v0（雙線 L12/L6，PREREG，2026-09-01 凍結）",
    "frozen_date": "2026-09-01",
    "positioning": (
        "P10 是零基本面成分、全機械、自帶 NAV 的純價格動能 paper track——"
        "與 RS+VCP screener（發現雷達）、QGM（品質閘門後動能）、Momentum-5/shadow"
        "（EPS 修正動能）刻意分離的第四條線。它不是收斂面：不回饋 DD 裁決鏈、"
        "不進 picks/GRP/三軌/cockpit 任何清單，不得被其他 session 引用為"
        "「某檔在 P10 上」的選股依據。個股層零人為干預；唯一人類接觸點是 "
        "prereg 的 review points 與 kill conditions。"
    ),
    "universe_and_data": {
        "universe": "S&P 500 成分（Wikipedia scrape，瀏覽器 UA，完全照抄 build_momentum5.py 做法，`.`→`-`），加上 NQ100_EXTRAS（copy scripts/screener.py 的 NQ100_EXTRAS dict，24 檔，ticker→sector），與 S&P 名單 union 去重（若某 extra 已入 S&P 以 S&P 的 sector 為準）。",
        "prices": "把 tickers + ['SPY'] 切成每批約 100 檔，逐批呼叫 yf.download(period='2y', interval='1d', auto_adjust=True, group_by='ticker', threads=True)（下載參數逐字不變，同 build_momentum5 模式），批間 sleep 後合併回同一份 DataFrame；整批下載（SPY 序列是否成功、≥253-close 覆蓋率是否達標）失敗即指數退避重試，最多 4 次嘗試（約 20s／60s／150s 遞增＋jitter）。此改動僅為抓取韌性（2026-09-07，因與 build_momentum5 同一次 job 內連續發送大批 yf.download 曾觸發 Yahoo 429）——下載參數、資料來源與價格數值本身不變，不使用任何快取或延遲價格。",
        "sufficiency_floor": "個股資料充足門檻：dropna 後 close series 長度 ≥ 253，否則排除（記入 coverage 統計）。",
    },
    "signal": {
        "definition": "c＝該 ticker dropna 後的 adjusted close series，最後一筆為 t。",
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
        "inception": "Inception：首次執行日 = 首次 rebalance，NAV = 100.0；nav_spy 同日以 SPY 收盤 normalize 至 100。",
        "mark_to_market": "每次執行（週更）mark to market：NAV = cash + Σ units × 該檔最新收盤；SPY 同步。",
        "rebalance_trigger": "Rebalance 觸發：2026-12 以前，本次執行的日曆月份 ≠ last_rebalance_month → 先 mark to market，再以當日收盤執行 rebalance（與 shadow 的 last_rebalance_month 慣例一致）。2027-01 起（2026-12-03 改）：每月第一個交易日換倉，遇假日順延到下一個交易日；排名與資格用上個月最後一個交易日的收盤，先以舊持股 mark to market 到換倉日收盤，再以換倉日收盤成交。",
        "idempotency": "同日重跑冪等：nav_series 同日期覆蓋不重複 append；同日重跑 rebalance 則以確定性結果覆蓋當日那筆 rebalance_history。",
        "rebalance_history_fields": "rebalance_history 每筆記：date、sells、buys、期末 holdings（ticker/rank/score/units）、eligible 數、現金席位數。",
    },
    "turnover": {
        "definition": "每次 rebalance 記 n_sells。turnover_12m_annualized = 近 12 次 rebalance 的 Σ n_sells / 10（不足 12 次先照實際次數年化，標註 partial: true）。",
    },
    "fail_safe": (
        "以下任一 → print warning、exit 0、完全不動 track.json：Wikipedia scrape 失敗或成分 < 400；"
        "價格資料充足（≥253 closes）的 ticker 數 < 400；任何未捕捉例外（top-level try/except 包 main）。"
    ),
    "kill_conditions": {
        "evaluation_point": "正式評估點 2028-09-01（24 個月）；期中讀數（如 2027-09-01）可看、不具裁決力。No re-tuning、no re-adding、closed stays closed。",
        "kill_1": "24 個月 NAV 落後 SPY 且 Max DD 比 SPY 深 → 關閉。",
        "kill_2": "與 shadow line C 在重疊窗口對帳，12M 與 24M 檢查點皆落後 → 記錄「本宇宙中獲利修正動能 > 價格動能」結論後關閉。",
        "kill_3": "turnover_12m_annualized > 300%（即 12 個月 Σ n_sells > 30）→ 緩衝帶設計失敗，回爐（此條可提前觸發）。",
    },
    "disclosure": (
        "誠實標注：paper track、無交易成本、機械式、非投資建議。不是收斂面，不進任何裁決鏈"
        "（picks/GRP/三軌/cockpit）。個股層零人為干預；唯一人類接觸點是本 prereg 的 review points 與 kill conditions。"
    ),
    "two_line_expansion": {
        "title": "雙線擴建（2026-09-01 持有人拍板，commit 前納入 v0 凍結範圍）",
        "objective": "P10 track 擴為兩條線並跑，回答「慢動能 vs 快動能誰對」。",
        "l12": "L12（慢線）：即上述 §2–§8（signal/eligibility/selection_buffer_weight/nav_accounting/turnover/fail_safe/kill_conditions）全部規格，原樣不動。",
        "l6": (
            "L6（快線）：與 L12 的唯一變數是 lookback，其餘 byte-identical：ret_6_1 = "
            "c.iloc[-22] / c.iloc[-127] - 1（6-1 動能：跳過最近 21 個交易日的 5 個月報酬；"
            "127 與 build_momentum5.py 的 spy6 慣例一致）；win = c.iloc[-127:-21]；"
            "vol = win.pct_change().dropna().std() * sqrt(252)；score = ret_6_1 / vol。"
            "資格：ret_6_1 > 0 + 同一條 200DMA 閘。資料充足門檻維持 ≥253（刻意：兩線 universe "
            "必須完全相同，否則 lookback 不是唯一變數）。Heat flag 定義不變（plain 12M > "
            "+250%，是名字的屬性非訊號的屬性，兩線共用）。top10/top40 緩衝、月度換倉、等權重置、"
            "現金席位、換手統計：全部與 L12 同一套規則、同一套程式路徑。"
        ),
        "inception": "兩線同日 inception、各自 NAV=100、各自持股/現金/換手記帳，完全獨立。",
        "tie_break": "排序 tie-break：score 同分以 ticker 字母序（穩定排序）——兩線同規則。",
        "turnover_kill_watch_note": "turnover kill watch：僅在滿 12 次 rebalance 窗口觸發——兩線同規則。",
        "multiple_testing_honesty": (
            "多重檢定誠實（比照 shadow.json）：兩條線並跑提高其中一條靠運氣贏的機率。"
            "「贏」的定義＝同時打敗 SPY 與另一條線，且 Max DD 不更差。輸的線記錄結論後關閉，"
            "不重調、不復活。"
        ),
        "per_line_kill_conditions": (
            "Kill conditions 逐線獨立適用：kill ①（vs SPY）與 kill ③（換手 >300%）每條線各自評；"
            "kill ③ 門檻兩線同為 300%——這是成本可行性判準不是公平性判準，若 6-1 天生活不過 300% "
            "換手，那本身就是結論（快動能在此席位數/緩衝帶下不可投資）。kill ②（vs shadow line C）"
            "亦逐線對帳。"
        ),
        "l6_hold_change": (
            "2026-12-04 修改（持有人拍板，2026-12 換倉起生效）：L6 持有區改為全部合格名單——已持有的股票只要 "
            "ret_6_1 > 0 且收盤在 200DMA 上就續抱，不再限 top 40；買進區、等權重置、換倉時點、記帳不變。L12 不變。"
            "自此兩線差異為回看窗口加 L6 的持有區。理由是降低換手（kill ③），不是績效；不設退回條件，kill ①②③ 照舊。"
        ),
        "blend_clause": (
            "50/50 混合 NAV 是事後衍生物：隨時可從兩條 nav_series 直接計算，不另立第三條線、"
            "不是收斂面；prereg 明文禁止未來 session 以「混合表現好」為由把混合升格為正式線"
            "（那是新規格，須重走 prereg）。"
        ),
    },
}


class FailSafeAbort(Exception):
    """Raised for any of the three PREREG'd fail-safe conditions (§7) — caught
    in main() to print a warning and exit 0 without touching track.json."""


def scrape_sp500():
    """S&P 500 constituents from Wikipedia — identical approach to
    scripts/build_momentum5.py (same URL, same browser UA, `.` -> `-`)."""
    last = None
    for attempt, wait in enumerate(LISTING_RETRY_WAIT, start=1):  # 2026-11-03: transient failures retried
        if wait:
            time.sleep(wait + random.uniform(0, 5))
        try:
            html = requests.get(WIKI_URL, headers={'User-Agent': BROWSER_UA}, timeout=60).text
            tables = pd.read_html(io.StringIO(html))
            cons = tables[0]
            cons['yf'] = cons['Symbol'].str.replace('.', '-', regex=False)
            sector = dict(zip(cons['yf'], cons['GICS Sector']))
            tickers = cons['yf'].tolist()
            return tickers, sector
        except Exception as e:
            last = e
            print(f"    ! Wikipedia 成分股第 {attempt} 次抓取失敗（{type(e).__name__}: {e}）")
    raise FailSafeAbort(f"Wikipedia scrape failed ({type(last).__name__}: {last})")


def build_universe():
    """S&P 500 ∪ NQ100_EXTRAS; S&P sector wins on overlap (PREREG §1). Shared
    by both lines (§11)."""
    sp_tickers, sp_sector = scrape_sp500()
    if len(sp_tickers) < MIN_CONSTITUENTS:
        raise FailSafeAbort(
            f"Wikipedia scrape returned only {len(sp_tickers)} constituents (< {MIN_CONSTITUENTS})")
    sector = dict(sp_sector)
    for t, s in NQ100_EXTRAS.items():
        sector.setdefault(t, s)
    tickers = sorted(sector.keys())
    return tickers, sector


def compute_line_signal(c, far_idx):
    """far_idx = FAR_IDX_L12 (-253, 12-1 momentum, §2) or FAR_IDX_L6 (-127,
    6-1 momentum, §11) — the ONLY variable that differs between the two
    lines. Near anchor is always -22 (skip most-recent 21 trading days);
    vol window is c.iloc[far_idx:-21]. Returns None if vol is 0/NaN (the
    only compute-time exclusion)."""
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
    of a line, per §11); sig_l12/sig_l6 = that line's (ret, vol, score),
    or None if that line's vol is 0/NaN."""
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
    since rows were inserted in alphabetical ticker order; PREREG §4/§11)."""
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
    """turnover_12m_annualized_pct (§6): sum(n_sells) over the trailing
    TURNOVER_WINDOW rebalances / N_SEATS, expressed as a percent; with fewer
    than TURNOVER_WINDOW rebalances on record, annualize off the actual
    count instead and flag partial: true. Shared by the inception and
    weekly-update paths (and by both lines) so a same-day rerun is fully
    idempotent.

    turnover_kill_watch only arms on a FULL 12-rebalance window: kill
    condition #3 is defined on 12 個月 Σ n_sells > 30 (see PREREG kill_3), and
    annualizing a partial window extrapolates noise (3 sells at the second
    rebalance would read as 360%)."""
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


# ── download resilience (2026-09-07 fix, plumbing only — see docstring
#    "DOWNLOAD RESILIENCE" section). None of these are PREREG'd judgment
#    thresholds; they only govern how the SAME yf.download call is chunked
#    and retried. ──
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
    """One attempt: download all_tickers (already includes 'SPY') in
    DOWNLOAD_BATCH_SIZE-sized chunks with the SAME yf.download kwargs the
    old single-shot call used, then concat into one DataFrame with the
    same px[ticker]['Close'] column shape. A chunk that raises is skipped
    (not fatal by itself) — the resulting SPY/coverage check in the caller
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
    with exponential backoff + jitter whenever SPY comes back empty or
    price coverage is short (see docstring). Returns (px, spy) on success;
    raises FailSafeAbort after the retry budget is exhausted — same
    fail-safe semantics as before, just with more chances to succeed
    first."""
    all_tickers = tickers + ['SPY']
    last_reason = None
    for attempt in range(1, MAX_DOWNLOAD_ATTEMPTS + 1):
        print(f"  · price download attempt {attempt}/{MAX_DOWNLOAD_ATTEMPTS} "
              f"({len(all_tickers)} tickers incl. SPY, batches of {DOWNLOAD_BATCH_SIZE})")
        try:
            px = _download_prices_once(all_tickers)
            spy = px['SPY']['Close'].dropna()
        except Exception as e:
            last_reason = f"attempt {attempt} raised {type(e).__name__}: {e}"
            print(f"    ! {last_reason}")
        else:
            if spy.empty:
                last_reason = f"attempt {attempt}: SPY price series empty after download"
                print(f"    ! {last_reason}")
            else:
                n_sufficient = _count_price_sufficient(px, tickers)
                if n_sufficient < MIN_PRICE_COVERAGE:
                    last_reason = (f"attempt {attempt}: price coverage {n_sufficient} "
                                    f"< {MIN_PRICE_COVERAGE}")
                    print(f"    ! {last_reason}")
                else:
                    print(f"    ✓ attempt {attempt} succeeded: SPY ok, "
                          f"coverage {n_sufficient} >= {MIN_PRICE_COVERAGE}")
                    return px, spy
        if attempt < MAX_DOWNLOAD_ATTEMPTS:
            backoff = RETRY_BACKOFF_SECONDS[attempt - 1] + random.uniform(0, 5)
            print(f"    … retrying in {backoff:.0f}s")
            time.sleep(backoff)
    raise FailSafeAbort(
        f"price download failed after {MAX_DOWNLOAD_ATTEMPTS} attempts (last: {last_reason})")


# ── daily mark-only mode (2026-10-30, plumbing only — see DEPLOY_NOTE_20261030).
#    Between monthly rebalances holdings/units/cash are fixed, so a daily NAV
#    needs only the held names' closes plus SPY: no universe download, no
#    signal/rank refresh, no rebalance. ──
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
    for lk, line in all_lines(state).items():
        for h in line['holdings']:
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
    """Held names (plus rebalance candidates in a full build) + SPY.
    2026-11-03: auto_adjust=False — Close is split adjusted but not dividend
    adjusted, so re-marked past rows stay price-return; the latest bar is
    identical to the full build's auto_adjust=True close. Same retry/backoff
    budget; raises FailSafeAbort if SPY never comes back."""
    all_tickers = sorted(set(tickers)) + ['SPY']
    last_reason = None
    for attempt in range(1, MAX_DOWNLOAD_ATTEMPTS + 1):
        try:
            px = yf.download(all_tickers, period=MARK_ONLY_PERIOD, interval='1d', auto_adjust=False,
                             group_by='ticker', progress=False, threads=True)
            spy = px['SPY']['Close'].dropna()
        except Exception as e:
            last_reason = f"attempt {attempt} raised {type(e).__name__}: {e}"
        else:
            if not spy.empty:
                return px, spy
            last_reason = f"attempt {attempt}: SPY price series empty after download"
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


def do_rebalance(nav, holdings, elig, price_now, as_of, hold_all=False):
    """Sell anything not in this month's eligible top-40 (hold_all=True: not
    eligible at all — L6 from L6_HOLD_ALL_FROM, 2026-12-04); backfill empty
    seats with the highest-ranked unheld eligible names; reset the WHOLE
    resulting holding set to equal weight NAV/N_SEATS (PREREG §4). Shared
    code path for both lines — the caller passes in that line's own elig
    ranking."""
    top40 = set(elig.index) if hold_all else set(elig.head(TOP_HOLD).index)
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


def process_line_inception(elig, price_now, as_of, eligible_count):
    """Build one line's inception state (NAV=100, first rebalance). Shared
    by both L12 and L6 — see build()."""
    nav = 100.0
    holdings, cash, sells, buys, cash_seats = do_rebalance(nav, [], elig, price_now, as_of)
    for h in holdings:
        h['eligible'] = True  # rebalance-fresh holdings are always eligible by construction (§1c, 2026-09-08)
    rebalance_history = [{
        'date': as_of, 'event': 'inception', 'sells': [], 'buys': buys,
        'holdings': [{'ticker': h['ticker'], 'rank': h['rank'], 'score': h['score'],
                      'units': round(h['units'], 6)} for h in holdings],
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
                         eligible_count, data_gaps_out):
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
            nav_pre, holdings, elig, price_now, as_of,
            hold_all=(line_key == 'L6' and month_of(as_of) >= L6_HOLD_ALL_FROM))
        for h in new_holdings:
            h['eligible'] = True  # rebalance-fresh holdings are always eligible by construction (§1c, 2026-09-08)
        rebalance_entry = {
            'date': as_of, 'event': 'rebalance', 'sells': sells, 'buys': buys,
            'holdings': [{'ticker': h['ticker'], 'rank': h['rank'], 'score': h['score'],
                          'units': round(h['units'], 6)} for h in new_holdings],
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
        # 2026-09-08 fix (§1c): every holding now gets an explicit `eligible` flag. A
        # holding that dropped out of this line's elig ranking (ret<=0 or below 200DMA)
        # keeps its LAST KNOWN rank/score/heat (staleness carried by the flag, not by
        # blanking the values) instead of being silently skipped.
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
    print(f"=== Price-Momentum (P10) Build: {as_of} ===")

    tickers, sector = build_universe()
    print(f"universe (S&P500 ∪ NQ100_EXTRAS): {len(tickers)}")

    px, spy = download_prices_with_retry(tickers)
    # 2026-12-03: only settled closes (upto); in a first-trading-day rebalance month,
    # also cap at the rebalance day and rank on the signal day (PI.firstday_plan).
    plan, roll_forward = None, False
    if upto:
        px, spy = PI.cap_frame(px, upto), PI.cap_frame(spy, upto)
        if spy.empty:
            raise FailSafeAbort(f"no SPY close on or before {upto}")
    px_date = PI.day(spy.index[-1])
    plan = PI.firstday_plan(load_state(), PI.trading_days(px, 'SPY', spy), px_date)
    if plan:
        exec_date, signal_date = plan
        if px_date > exec_date:
            px, spy = PI.cap_frame(px, exec_date), PI.cap_frame(spy, exec_date)
            px_date, roll_forward = exec_date, True
        as_of = exec_date  # the rebalance is recorded on the day it trades
        print(f"  · 每月第一個交易日換倉：{signal_date} 收盤排名，{exec_date} 收盤成交")
    sig_px = PI.cap_frame(px, plan[1]) if plan else px  # ranks/eligibility on the signal day
    spy_close = float(spy.iloc[-1])

    price_now = {}
    rows_l12 = {}
    rows_l6 = {}
    n_sufficient = 0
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
        n_sufficient += 1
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
    print(f"price-sufficient (>=253 closes, shared floor for both lines): {n_sufficient}")
    print(f"L12 scored (vol computable): {len(rows_l12)}")
    print(f"L6 scored (vol computable): {len(rows_l6)}")

    if n_sufficient < MIN_PRICE_COVERAGE:
        raise FailSafeAbort(f"price coverage {n_sufficient} < {MIN_PRICE_COVERAGE}")

    elig = {
        'L12': build_elig(rows_l12),
        'L6': build_elig(rows_l6),
    }

    coverage = dict(
        universe=len(tickers), price_sufficient=n_sufficient,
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
        held = sorted({h['ticker'] for ln in all_lines(state).values() for h in ln['holdings']})
        cands = (sorted({t for lk in LINE_KEYS for t in elig[lk].head(2 * N_SEATS).index} - set(held))
                 if is_new_month else [])
        rpx, rspy = download_holdings_prices(held + cands)
        if PI.day(rspy.index[-1]) < px_date:
            raise FailSafeAbort(f"unadjusted SPY close for {px_date} missing")
        trading = PI.trading_days(rpx, 'SPY', rspy)
        trade_date = [d for d in trading if d <= px_date][-1]
        rdates = PI.plan_dates(state, trading, start, px_date)
        raw = {t: _close_series(rpx, t) for t in held + cands}
        raw = PI.ensure_exact(raw, held, [d for d, _ in rdates], MARK_ONLY_PERIOD, False, 'P10 持股')
        if cands:
            raw = PI.ensure_exact(raw, cands, [trade_date], MARK_ONLY_PERIOD, False, 'P10 換股候選')
        for t in held + cands:
            p = PI.close_on(raw.get(t), trade_date)
            if p is not None:
                price_now[t] = p
            elif t in price_now:
                del price_now[t]  # never mark or trade on an older close
        pre_rows = PI.mark_rows(lines_view(state), mark_keys(state), raw, rspy, rdates, KEYS) if rdates else []
        if is_new_month and pre_rows and pre_rows[-1].get('provisional'):
            raise FailSafeAbort(f"rebalance needs {trade_date} closes; missing for held {pre_rows[-1]['provisional']}")

    if state is None:
        # ── INCEPTION (both lines, same day) ──
        print(f"  · no existing track.json — building inception ({as_of}), both lines")
        lines_state = {}
        for lk in LINE_KEYS:
            line_state, nav = process_line_inception(elig[lk], price_now, as_of, coverage[lk]['eligible'])
            lines_state[lk] = line_state
            nav_now[lk] = nav
            print(f"    {lk} holdings: {[h['ticker'] for h in line_state['holdings']]}")
        state = {
            'schema': 'price-momentum-v2',
            'prereg': PREREG,
            'as_of': as_of,
            'inception_date': as_of,
            'spy_close_inception': round(spy_close, 2),
            'last_rebalance_month': month_of(as_of),
            'nav_series': [],
            'lines': lines_state,
            'data_gaps': [],
            'changelog': [{
                'date': as_of,
                'event': 'P10 雙線（L12/L6）PREREG 凍結（2026-09-01），兩線同日 inception。',
            }],
        }
    else:
        # ── WEEKLY UPDATE (both lines, shared last_rebalance_month trigger) ──
        is_new_month = bool(plan) or PI.old_rule_due(state, as_of)
        changelog_events = []
        for lk in LINE_KEYS:
            nav, event = process_line_update(
                lk, elig[lk], price_now, as_of, is_new_month,
                state['lines'][lk], coverage[lk]['eligible'], data_gaps)
            nav_now[lk] = nav
            if event:
                changelog_events.append(event)
        for sk, ls in (state.get('shadow_lines') or {}).items():
            src = SHADOW_SOURCE[sk]
            nav, event = process_line_update(
                sk, elig[src], price_now, as_of, is_new_month, ls, coverage[src]['eligible'], data_gaps)
            nav_now[sk] = nav
            if event:
                changelog_events.append(event)
        if is_new_month:
            lacking = sorted({h['ticker'] for ln in all_lines(state).values() for h in ln['holdings']
                              if PI.close_on(raw.get(h['ticker']), trade_date) is None})
            if lacking:
                raise FailSafeAbort(f"rebalance needs {trade_date} closes; missing for buys {lacking}")
            state['last_rebalance_month'] = month_of(as_of)
            if plan:
                for ln in all_lines(state).values():
                    ln['rebalance_history'][-1]['signal_date'] = plan[1]
            for event in changelog_events:
                state['changelog'].append({'date': as_of, 'event': event})

    # ── shared tail: nav_series upsert by close date — runs for BOTH inception
    #    and weekly-update so a same-day rerun is fully idempotent ──
    nav_spy = round(100.0 * spy_close / state['spy_close_inception'], 2)
    nav_entry = {
        'date': px_date, 'nav_L12': round(nav_now['L12'], 2), 'nav_L6': round(nav_now['L6'], 2),
        'nav_spy': nav_spy, 'spy_close': round(spy_close, 2),
    }
    for sk in (state.get('shadow_lines') or {}):
        if sk in nav_now:
            nav_entry[f'nav_{sk}'] = round(nav_now[sk], 2)
    # A row dated after this build's close can only come from a daily
    # mark-only run that saw a newer close (Yahoo's latest bar can lag at
    # build time). Drop it so the next daily run re-marks it on the holdings
    # this build leaves behind — otherwise a rebalance week keeps a row
    # marked on the outgoing holdings.
    state['nav_series'] = [r for r in state['nav_series'] if r['date'] <= px_date]
    if pre_rows:
        PI.merge_rows(state, pre_rows, mark_keys(state), 'nav_spy')
        PI.add_gaps(state, PI.provisional_gaps(pre_rows, 'price not yet published (full build)'))
        nav_entry = pre_rows[-1]
    else:
        _upsert_nav_row(state, nav_entry)  # inception, or a same-day rerun right after a rebalance
    state['as_of'] = as_of
    state['price_as_of'] = trade_date if state.get('nav_series') and pre_rows else px_date
    state['prereg'] = PREREG  # numbers are frozen; keep the verbatim block in sync regardless
    state['data_gaps'] = (state.get('data_gaps') or []) + data_gaps

    # ── one-time deployment note (2026-09-07 fetch-resilience + failure-
    #    visibility fix). Idempotent by marker text, not by date, since this
    #    code runs on every future weekly build too — must not re-append
    #    forever. Plumbing only: no PREREG threshold/signal/eligibility/
    #    selection/nav/turnover rule changed. ──
    if not any(e.get('event') == DEPLOY_NOTE_20260907 for e in state.get('changelog', [])):
        state.setdefault('changelog', []).append({'date': '2026-09-07', 'event': DEPLOY_NOTE_20260907})

    # ── one-time deployment note (2026-09-08 stale-rank disclosure fix, §1c
    #    above). Idempotent by marker text, same pattern as the 2026-09-07
    #    note above — must not re-append on every future weekly build. ──
    if not any(e.get('event') == DEPLOY_NOTE_20260908 for e in state.get('changelog', [])):
        state.setdefault('changelog', []).append({'date': '2026-09-08', 'event': DEPLOY_NOTE_20260908})
    _add_deploy_notes(state)
    for event in split_events:
        state['changelog'].append({'date': px_date, 'event': event})

    print(f"    {nav_entry['date']}: nav_L12={nav_entry['nav_L12']:.2f}  nav_L6={nav_entry['nav_L6']:.2f}  "
          f"nav_spy={nav_entry['nav_spy']:.2f}{'  暫估 ' + str(nav_entry['provisional']) if nav_entry.get('provisional') else ''}")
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
                    ('2026-12-03', DEPLOY_NOTE_20261203), ('2026-12-04', DEPLOY_NOTE_20261204),
                    ('2026-12-07', DEPLOY_NOTE_20261207)):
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
    for re-running while the market is open."""
    state = load_state()
    if state is None or not state.get('nav_series'):
        raise FailSafeAbort("no track.json yet — inception needs a full build")
    held = sorted({h['ticker'] for ln in all_lines(state).values() for h in ln['holdings']})
    print(f"=== Price-Momentum (P10) mark-only: {len(held)} held tickers + SPY ===")

    px, spy = download_holdings_prices(held)
    if upto:
        spy = spy[spy.index.strftime('%Y-%m-%d') <= upto]
        if spy.empty:
            raise FailSafeAbort(f"no SPY close on or before {upto}")
    px_date = PI.day(spy.index[-1])
    last_date = state['nav_series'][-1]['date']
    if px_date < last_date:
        raise FailSafeAbort(f"latest SPY close {px_date} is older than the last nav row {last_date}")

    start = PI.window_start(state, LINE_KEYS)
    trading = PI.trading_days(px, 'SPY', spy)
    plan = PI.firstday_plan(state, trading, px_date)
    if plan:
        raise PI.RebalanceDue(plan[0], px_date)  # main() runs the full build capped at that close
    dates = PI.plan_dates(state, trading, start, px_date)
    split_events = apply_splits(state, px_date)
    closes = {t: _close_series(px, t) for t in held}
    closes = PI.ensure_exact(closes, held, [d for d, _ in dates], MARK_ONLY_PERIOD, False, 'P10')
    rows = PI.mark_rows(lines_view(state), mark_keys(state), closes, spy, dates, KEYS)
    changes = PI.merge_rows(state, rows, mark_keys(state), 'nav_spy')
    for ln in all_lines(state).values():
        for h in ln['holdings']:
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
    print(f"    {last['date']}: nav_L12={last['nav_L12']:.2f}  nav_L6={last['nav_L6']:.2f}  nav_spy={last['nav_spy']:.2f}"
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
    """Failure-visibility fix (2026-09-07): a fail-safe abort or uncaught
    exception used to be a silent exit 0 (green workflow run, no trace).
    When running under GitHub Actions, also emit a `::warning::` workflow
    command so it shows up in the run summary, plus a GITHUB_STEP_SUMMARY
    line when available. No-op on a local run (keeps local output clean)."""
    if not os.environ.get('GITHUB_ACTIONS'):
        return
    stale_as_of = _existing_track_as_of() or '（無既有 track.json）'
    msg = f"{reason}；track.json 未更新，本週資料停在 {stale_as_of}"
    print(f"::warning title=P10 build skipped::{msg}")
    summary_path = os.environ.get('GITHUB_STEP_SUMMARY')
    if summary_path:
        try:
            with open(summary_path, 'a', encoding='utf-8') as f:
                f.write(f"- ⚠️ **P10 build skipped** — {msg}\n")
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
              f"{[(h['ticker'], h['rank'], h['score'], h.get('heat')) for h in ls['holdings']]}")
        print(f"    {lk} flags: {ls['flags']}")
    if coverage.get('provisional'):
        PI.gh_annotate('warning', 'P10 暫估',
                       f"{state['price_as_of']} 缺當天收盤，先用前一筆暫代：{coverage['provisional']}；下次執行自動補正")
    if coverage.get('stale_provisional'):
        PI.gh_annotate('error', 'P10 暫估太久',
                       f"這些日期的淨值到現在還在用舊收盤：{coverage['stale_provisional']}")
        sys.exit(PI.EXIT_DATA_WARNING)


if __name__ == '__main__':
    main()
