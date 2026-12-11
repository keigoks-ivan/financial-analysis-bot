#!/usr/bin/env python3
"""DD Screener Phase 1 — stateless orchestrator.

Pipeline:
  Step 1-2  load 98 DDs + latest DCA per ticker  (dd_screener_dd_loader)
  Step 3    hybrid quality data (QGM + yfinance)  (dd_screener_quality)
  Step 4    MA snapshot                            (dd_screener_ma)
  Step 5    compute pass/fail per criterion
  Step 6    write docs/dd-screener/latest.json

Output schema: scripts/dd_screener_schema.md (locked v1.0)

Usage:
  python3 scripts/build_dd_screener.py             # full universe, ~6-8 min
  python3 scripts/build_dd_screener.py --top 10    # smoke-test first 10 tickers
  python3 scripts/build_dd_screener.py --dry-run   # don't write file
  python3 scripts/build_dd_screener.py --no-ma     # skip MA fetch (faster smoke)

Timing fallback (added 2026-05-17):
  DD tickers not in the S&P500/NQ100 screener universe (e.g. ALAB, MRVL, SPOT,
  TW/JP local listings) receive timing data from a yfinance batch fetch instead of
  docs/screener/latest.json.

  rs_score methodology for fallback tickers:
    - Fetch 300d daily closes for all missing tickers in one yf.download() call.
    - Use docs/screener/latest.json rankings as the reference population: each
      ranking entry already carries rs_1w/rs_4w/rs_13w (EMA-smoothed percentile
      scores). These are treated as the "anchored" distribution.
    - For each missing ticker compute raw r1w/r4w/r13w returns, then percentile-rank
      them against the union of (screener smoothed scores + missing ticker raw scores).
      This is an approximation (no EMA smoothing for fallback tickers) but consistent
      with the page's existing framing (all scores are relative to the same ~511-stock
      US universe).
    - TW/JP local-listings (2330.TW, etc.) are ranked against the same US universe.
      This is noisy because of JPY/TWD FX effects but chosen for consistency over a
      parallel methodology. The timing_source field is set to "yfinance_fallback" for
      all fallback tickers so the FE can surface caveats if needed.
    - Tickers that yfinance refuses to serve for any metric get timing=null for that
      metric (never raises, graceful degradation).
"""
from __future__ import annotations

import argparse
import json
import logging
import statistics
import sys
import threading
import time
import warnings
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone, timedelta
from pathlib import Path

warnings.filterwarnings("ignore")

try:
    import numpy as np
    import pandas as pd
    import yfinance as yf
except ImportError:
    import subprocess
    subprocess.check_call([sys.executable, "-m", "pip", "install",
                           "yfinance>=0.2.40", "pandas", "numpy", "-q"])
    import numpy as np
    import pandas as pd
    import yfinance as yf

logging.getLogger("yfinance").setLevel(logging.CRITICAL)
logging.getLogger("urllib3").setLevel(logging.CRITICAL)
logging.getLogger("peewee").setLevel(logging.CRITICAL)

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

from dd_screener_dd_loader import (  # noqa: E402
    load_dd_universe,
    load_non_dd_universe,
    _norm_dca_role,
    _DD_ONLY_FIELDS,
)
from dd_screener_quality import (  # noqa: E402
    EU_SUFFIX_MAP,
    TICKER_YF_OVERRIDE,
    get_quality_for_ticker,
    load_qgm_durability_index,
    load_qgm_index,
)
from dd_screener_ma import compute_ma_snapshot  # noqa: E402
# v5 席位引擎 (2026-09-17, knowledge/rule_ledger.md「v5 席位引擎」列)：耐久一致性
# 判準單一權威實作在 engine.grp（見該模組 durable_5y_v5() docstring），避免同一條
# 判準在 screener／engine 兩層各抄一份而日後漂移（QC-7 教訓）。
from engine.grp import durable_5y_v5 as grp_durable_5y_v5  # noqa: E402
from engine.grp import market_ok as grp_market_ok  # noqa: E402
# VCP 深度 1 (2026-09-18, notes/site-internal/root/_seat_engine_v5_1_20260918.md
# §3 / knowledge/rule_ledger.md「VCP 深度 1」列): calc_vcp()/VCP_MIN_BARS moved
# out of scripts/screener.py into scripts/vcp_core.py (screener.py has an
# import-time side effect, see vcp_core.py docstring) so it's safe to import
# here. ATH_RED_DIST reused (not re-hardcoded as -10.0) — same "single source
# of truth" rationale as the durable_5y_v5/market_ok imports above: it's the
# same -10% cutoff timing_lamp() uses for red/yellow, and VCP scope is defined
# to line up with it (see compute_vcp_tag() docstring below).
from engine.grp import ATH_RED_DIST as GRP_ATH_RED_DIST  # noqa: E402
from vcp_core import calc_vcp, VCP_MIN_BARS  # noqa: E402
from peg_unified import compute_peg_unified, price_currency  # noqa: E402
from update_dd_index import (  # noqa: E402
    collect_dca_ev_map,
    collect_dca_moat_trend_map,
    compute_dca_irr,
)
from load_eps_estimates_xlsx import (  # noqa: E402
    ExcelSnapshot,
    SKIP_TICKERS,
    apply_adr_ratio,
    find_latest_excel,
    load_latest_excel,
    KoyfinCarry,
    resolve_koyfin_roic_fcf,
)
from eps_fx_normalize import (  # noqa: E402
    compute_fx_normalized_revision,
    get_fx_rate,
    get_reporting_currency,
    load_fx_daily_cache,
    load_reporting_currency_cache,
    save_fx_daily_cache,
    save_reporting_currency_cache,
)

from eps_fy_shift import (  # noqa: E402
    SHIFTED_BASELINE_KEY,
    calendar_year_columns,
    check_numbers_agree,
    condition_calendar_years,
    display_calendar_years,
    snapshot_fy1_end,
    fy_shift,
    get_last_fye,
    load_fye_cache,
    roll_fye_forward,
    _to_date as _fye_to_date,
    save_fye_cache,
)
from tw_filing_calendar import latest_due_quarter_start  # noqa: E402
import tw_mops_earnings  # noqa: E402
import eps_daily  # noqa: E402  (2026-10-21 每日快照：財報前基準、財報後第 k 天)

OUTPUT_DIR = ROOT / "docs" / "dd-screener"
OUTPUT_PATH = OUTPUT_DIR / "latest.json"
SCREENER_LATEST = ROOT / "docs" / "screener" / "latest.json"

# v5 smallcap pool (2026-09-17, second Koyfin universe — see notes/site-internal/
# root/_koyfin_smallcap_watchlist_20260917.md and .claude/skills/
# refresh-eps-screener-web/SKILL.md): `--universe smallcap` writes to an isolated
# output dir / xlsx family / snapshot dir so the main dd-universe build stays
# byte-for-byte unchanged. UNIVERSE_MODE is a process-global set once in main()
# and never mutated mid-run — safe because a single CLI invocation only ever
# builds one universe. It's a global (not threaded through every helper's
# signature) because several snapshot-loader helpers below (_load_prev_month_
# snapshot / _load_eps_rev_3m_baseline / _load_all_monthly_snapshots /
# _load_eps_fy1_baselines) are called both at top-level in build() and reused
# unchanged by enrich_ticker()'s per-ticker thread workers — widening a dozen
# call signatures to carry an explicit mode param would be far more invasive
# than one global consulted by a handful of path-resolving helpers.
UNIVERSE_MODE = "dd"  # "dd" | "smallcap" | "tw"
SMALLCAP_XLSX_FAMILY = "DD_smallcap_EPS_estimates_"
SMALLCAP_OUTPUT_DIR = OUTPUT_DIR / "smallcap"
SMALLCAP_OUTPUT_PATH = SMALLCAP_OUTPUT_DIR / "latest.json"
_DD_SNAPSHOT_DIR = OUTPUT_DIR / "eps-estimates-snapshots"
SMALLCAP_SNAPSHOT_DIR = SMALLCAP_OUTPUT_DIR / "eps-estimates-snapshots"

# TW pool (2026-10-09, fourth Koyfin universe — see notes/site-internal/root/
# _koyfin_tw_watchlist_20261009.md): `--universe tw` is a second isolated mode
# on the smallcap pattern (own xlsx family / output dir / snapshot dir), so the
# main dd-universe build and the US engine never see these rows. Koyfin
# exports bare codes ("2330"); tw_listing_suffix.resolve_tw_codes() turns them
# into yfinance tickers (.TW 上市 / .TWO 上櫃) before anything touches
# yfinance. Timing is ranked against the TW screener (docs/screener/
# tw_latest.json), not the US one.
TW_XLSX_FAMILY = "DD_tw_EPS_estimates_"
TW_OUTPUT_DIR = OUTPUT_DIR / "tw"
TW_OUTPUT_PATH = TW_OUTPUT_DIR / "latest.json"
TW_SNAPSHOT_DIR = TW_OUTPUT_DIR / "eps-estimates-snapshots"
TW_SCREENER_LATEST = ROOT / "docs" / "screener" / "tw_latest.json"

# v5.1 largecap pool (2026-09-18, third Koyfin universe — see notes/site-internal/
# root/_seat_engine_v5_1_20260918.md §2 and notes/site-internal/root/
# _koyfin_largecap_watchlist_20260918.md): unlike the smallcap pool above, this
# is NOT an isolated UNIVERSE_MODE — it's a third ticker source merged straight
# into the main dd-universe build (UNIVERSE_MODE == "dd") alongside the QGM
# non-DD rows, so it always writes to the main OUTPUT_PATH/_DD_SNAPSHOT_DIR, not
# its own subtree. Only the xlsx family differs, hence a bare constant (no
# _output_dir()/_snapshot_dir()-style mode switch needed).
LARGECAP_XLSX_FAMILY = "DD_largecap_EPS_estimates_"

# 2026-12-04：第四個母體來源＝手動名單（見 Step 1-2e）。
MANUAL_UNIVERSE_PATH = ROOT / "knowledge" / "dd_screener_manual.json"


def _manual_universe_entries(existing_tickers: set[str]) -> list[dict]:
    """手動名單 → 非 DD 列（同 _smallcap_universe_entries 的列格式）。
    檔案格式：{"tickers": [{"ticker": "OKTA", "added": "2026-12-04", "reason": "..."}]}。
    已在母體（DD／品質池／大市值）的跳過；讀不到或格式錯回空清單。"""
    if not MANUAL_UNIVERSE_PATH.exists():
        return []
    try:
        rows = json.loads(MANUAL_UNIVERSE_PATH.read_text(encoding="utf-8")).get("tickers", [])
        tickers = sorted({str(r["ticker"]).strip() for r in rows if str(r.get("ticker", "")).strip()})
    except Exception as e:  # noqa: BLE001
        print(f"  Step 1-2e manual universe: 讀取 {MANUAL_UNIVERSE_PATH} 失敗（{e}），跳過")
        return []
    return [
        {
            "ticker": t, "name": t, "sector": "",
            **{f: None for f in _DD_ONLY_FIELDS},
            "dd_status": "none",
            "universe_source": "manual",
            "qgm_seed": None,
        }
        for t in tickers
        if grp_market_ok(t) and t not in existing_tickers
    ]


# 2026-12-04：第五個母體來源＝P10 價格動能兩條線（L12、L6）的現任持股（見 Step 1-2f）。
P10_TRACK_PATH = ROOT / "docs" / "research" / "price-momentum" / "track.json"


def _p10_universe_entries(existing_tickers: set[str]) -> list[dict]:
    """P10 track.json 各線 holdings 的 ticker → 非 DD 列（universe_source="momentum-p10"）。
    換倉後自動跟著變。已在母體的跳過；讀不到或格式錯回空清單。"""
    if not P10_TRACK_PATH.exists():
        return []
    try:
        lines = json.loads(P10_TRACK_PATH.read_text(encoding="utf-8")).get("lines", {})
        tickers = sorted({str(h["ticker"]).strip()
                          for ln in lines.values() for h in (ln.get("holdings") or [])
                          if str(h.get("ticker", "")).strip()})
    except Exception as e:  # noqa: BLE001
        print(f"  Step 1-2f P10 universe: 讀取 {P10_TRACK_PATH} 失敗（{e}），跳過")
        return []
    return [
        {
            "ticker": t, "name": t, "sector": "",
            **{f: None for f in _DD_ONLY_FIELDS},
            "dd_status": "none",
            "universe_source": "momentum-p10",
            "qgm_seed": None,
        }
        for t in tickers
        if grp_market_ok(t) and t not in existing_tickers
    ]


def _ma_uses_cache() -> bool:
    """data/weekly_cache is the US DD pool's weekly-bar store; two readers glob
    the whole directory (build_pipeline_page 回看鏡, build_dd_verdict_base_rates
    p_clim), so TW pool names must not be written there (2026-10-10). The TW
    run pulls 5y from yfinance each time; on failure enrich_ticker falls back to
    the previous latest.json MA as for any other outage."""
    return UNIVERSE_MODE != "tw"


def _output_dir() -> Path:
    if UNIVERSE_MODE == "tw":
        return TW_OUTPUT_DIR
    return SMALLCAP_OUTPUT_DIR if UNIVERSE_MODE == "smallcap" else OUTPUT_DIR


def _output_path() -> Path:
    if UNIVERSE_MODE == "tw":
        return TW_OUTPUT_PATH
    return SMALLCAP_OUTPUT_PATH if UNIVERSE_MODE == "smallcap" else OUTPUT_PATH


def _snapshot_dir() -> Path:
    if UNIVERSE_MODE == "tw":
        return TW_SNAPSHOT_DIR
    return SMALLCAP_SNAPSHOT_DIR if UNIVERSE_MODE == "smallcap" else _DD_SNAPSHOT_DIR


def _excel_family() -> str:
    if UNIVERSE_MODE == "tw":
        return TW_XLSX_FAMILY
    return SMALLCAP_XLSX_FAMILY if UNIVERSE_MODE == "smallcap" else "DD_universe_EPS_estimates_"


def _find_latest_excel_for_mode():
    return find_latest_excel(family=_excel_family())


def _smallcap_universe_entries(excel_snapshot, *, source: str = "smallcap-koyfin",
                                existing_tickers: set[str] | None = None) -> list[dict]:
    """v5 smallcap pool (2026-09-17): build universe entries straight from an
    xlsx's own tickers — no DD pool / QGM assumptions. Shaped identically to
    dd_screener_dd_loader.load_non_dd_universe()'s output (dd_status="none",
    every DD-only field None, `universe_source` distinct) so enrich_ticker()'s
    existing non-DD code path (already exercised in prod via --include-non-dd)
    handles these rows unchanged — this is a pure function (no I/O) precisely
    so it's unit-testable without a real xlsx or network access; see
    scripts/tests/test_smallcap_universe.py.

    Generalized 2026-09-18 (v5.1 largecap pool, third Koyfin source — see
    notes/site-internal/root/_seat_engine_v5_1_20260918.md §2) with two kwargs
    so the largecap pool reuses this helper instead of a copy-pasted variant:
      `source` — universe_source tag ("smallcap-koyfin" default,
                 "largecap-koyfin" for the new source).
      `existing_tickers` — when given, tickers already in the caller's universe
                 (DD ∪ QGM) are skipped so the largecap pool only ADDS names,
                 never duplicates one already present. The smallcap pool never
                 passes this (its own isolated universe has no prior tickers
                 to dedupe against), so the default None preserves its exact
                 pre-existing behaviour."""
    return [
        {
            "ticker": t, "name": t, "sector": "",
            **{f: None for f in _DD_ONLY_FIELDS},
            "dd_status": "none",
            "universe_source": source,
            "qgm_seed": None,
        }
        for t in sorted(excel_snapshot.tickers)
        if grp_market_ok(t) and (existing_tickers is None or t not in existing_tickers)
    ]


_TW_LISTING_REPORT: dict = {}
# 台股 code -> {"2026Q2": "2026-08-13", ...}: MOPS 董事會通過財報日, filled once in
# Step 0 for TW names whose yfinance date is missing/stale (tw_mops_earnings.py).
_TW_MOPS_APPROVALS: dict = {}
# 2026-10-10 持有人決定：金融保險業不列入（營業現金流混著存放款與保費進出，
# 品質閘的營業現金流利潤率對銀行、保險沒有意義）；興櫃不列入（沒有漲跌幅限制、
# 成交量小，部分只出半年報）。興櫃轉上市或上櫃後名冊市場別會變，下次 build 自動納入。
TW_EXCLUDED_INDUSTRIES = frozenset({"金融保險業"})
TW_EXCLUDED_MARKETS = frozenset({"TPEx-emerging"})


def _tw_excluded(r: dict) -> bool:
    return r.get("industry") in TW_EXCLUDED_INDUSTRIES or r.get("market") in TW_EXCLUDED_MARKETS


def _tw_universe_entries(excel_snapshot, resolved: dict[str, dict]) -> list[dict]:
    """TW pool (2026-10-09): same non-DD row shape as _smallcap_universe_entries(),
    but keyed by the resolved yfinance ticker ("2330.TW" / "5274.TWO") instead
    of the xlsx's bare code, named from the TWSE/TPEx roster, and deliberately
    NOT filtered through grp_market_ok() — that filter exists to keep .TW out
    of the US engine, and this isolated pool is all-TW by construction. Codes
    missing from `resolved` (see tw_listing_suffix.resolve_tw_codes) are
    dropped by the caller's report, never passed through bare. Financials and
    興櫃 names (_tw_excluded) are left out; the caller lists them. Pure
    function, no I/O."""
    out = []
    for code in sorted(excel_snapshot.tickers):
        r = resolved.get(code)
        if not r or _tw_excluded(r):
            continue
        out.append({
            "ticker": r["ticker"], "name": r.get("name") or r["ticker"], "sector": "",
            **{f: None for f in _DD_ONLY_FIELDS},
            "dd_status": "none",
            "universe_source": "tw-koyfin",
            "tw_market": r.get("market"),
            "tw_industry": r.get("industry"),   # TWSE/TPEx 官方產業別（2026-10-10）
            "qgm_seed": None,
        })
    return out


def load_tw_timing_reference() -> dict[str, dict]:
    """TW pool timing reference population: the TW screener's tickers
    (docs/screener/tw_latest.json, 0050+0051+006201 constituents, .TW/.TWO).
    compute_yfinance_timing_fallback() only reads the keys, so every TW-pool
    name gets the same yfinance-computed fields, ranked against TW peers
    instead of the US screener. tw_latest's own fields (dist_from_high_pct
    has VCP semantics) are deliberately not joined."""
    if not TW_SCREENER_LATEST.exists():
        print(f"  WARN: {TW_SCREENER_LATEST} not found — TW rs_score ranks against pool only",
              file=sys.stderr)
        return {}
    try:
        data = json.loads(TW_SCREENER_LATEST.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        print(f"  WARN: failed to parse {TW_SCREENER_LATEST}: {exc}", file=sys.stderr)
        return {}
    return {r["ticker"]: {} for r in data.get("rankings", []) or [] if r.get("ticker")}


def _tw_dd_overlay(universe: list[dict], main_rows: list[dict]) -> list[str]:
    """TW pool: copy DD fields onto pool names that already have a DD report.

    The main build (docs/dd-screener/latest.json) is where TW DD reports are
    parsed. Its TW tickers are always ".TW", even for TPEx names (5274.TW,
    8299.TW are mapped through TICKER_YF_OVERRIDE at fetch time), so the join
    is by bare code. Only the DD-report fields plus dd_status move across;
    prices, EPS and every computed column stay this build's own. Rows are not
    added: a TW DD name outside the Koyfin screen stays on the main page only.
    Mutates `universe` in place and returns the matched tickers. Pure: the
    caller does the file read."""
    dd_by_code = {}
    for r in main_rows or []:
        t = str(r.get("ticker") or "")
        if r.get("dd_status") == "dd" and t.upper().endswith((".TW", ".TWO")):
            dd_by_code[t.split(".")[0]] = r
    matched = []
    for e in universe:
        src = dd_by_code.get(e["ticker"].split(".")[0])
        if src is None:
            continue
        for f in _DD_ONLY_FIELDS:
            e[f] = src.get(f)
        if src.get("sector"):
            e["sector"] = src["sector"]
        e["dd_status"] = "dd"
        e["dd_overlay_from"] = src.get("ticker")
        matched.append(e["ticker"])
    return matched


def _tw_eps_to_local(rows: list[dict], local_per_usd: float | None) -> int:
    """TW pool: show EPS in TWD, the way the main build already shows its TW
    DD names (v1.8.5 path in the per-ticker EPS block, which non-DD rows skip).

    Koyfin's USD toggle converts every TW name at one spot rate, so this uses
    one rate (the xlsx date's TWD per USD) instead of the main path's
    per-ticker implied rate. Runs after the revision math, which compares USD
    with the USD snapshot; *_usd_orig keeps the Koyfin values. Growth and
    CAGR percentages do not depend on currency and are left alone. Returns the
    number of rows converted."""
    if not local_per_usd or local_per_usd <= 0:
        return 0
    n = 0
    for r in rows:
        if r.get("eps_display_currency", "USD") != "USD":
            continue
        for f in ("eps_fy_curr", "eps_fy_next", "eps_fy3"):
            v = r.get(f)
            r[f + "_usd_orig"] = v
            if v is not None:
                r[f + "_local"] = round(v * local_per_usd, 2)
                r[f] = r[f + "_local"]
        r["eps_display_currency"] = "TWD"
        r["eps_fx_rate"] = round(float(local_per_usd), 4)
        n += 1
    return n
# P1: 機器抽取的 v12 舊 DD 裁決 overlay（僅補 dd-meta 沒有原生 dca_verdict 的 ticker）。
# 缺檔／壞檔一律靜默降級（見 apply_verdict_overlay），screener 行為回到現狀。
VERDICT_OVERLAY_PATH = ROOT / "docs" / "dd" / "verdict_overlay.json"

# Locked v1.0 criteria — matches scripts/dd_screener_schema.md
#
# 2026-07-03（Task 1）：D/E 退出 pass_count 計分，降為 advisory（`advisory: True`）。
# 持有人 2026-06-11 拍板的質量五條件並無 D/E —— D/E≤0.7 是實作私加的第五條，
# 在成長 / 循環贏家樣本誤殺 AVGO / LLY / APP / SEZL / STX（皆槓桿或資本結構因子，
# 非品質本體缺陷）。改法：欄位照算照顯示，但 (1) 不計入 pass_count / fail_criteria
# (2) 不進 FunnelRank QualityGate 分母 (3) 前端改成 D/E>0.7 顯示 ⚠ 警示 badge、不擋閘。
# 質量閘回歸「四條件（FCF / ROIC / EPS CAGR / PEG）＋護城河 veto」。護城河 veto
# （grade∉{C,X} 且 trend≠↓）在 sop_funnel.engine.quality_check 實作，故 pass_count
# 維持四條件；前端文案如實寫「4 條件＋護城河 veto」。
CRITERIA = [
    {"key": "fcf",   "label": "FCF≥10%",  "threshold": 10.0, "invert": False, "unit": "%"},
    {"key": "roic",  "label": "ROIC≥15%", "threshold": 15.0, "invert": False, "unit": "%"},
    {"key": "eps2y", "label": "FY+1→FY+3 CAGR≥15%",  "threshold": 15.0, "invert": False, "unit": "%"},
    {"key": "peg",   "label": "PEG≤2.0",  "threshold": 2.0,  "invert": True,  "unit": "x"},
    {"key": "de",    "label": "D/E≤0.7",  "threshold": 0.7,  "invert": True,  "unit": "x",
     "advisory": True},
]

# 進 pass_count / fail_criteria / QualityGate 計分的條件（排除 advisory 的 D/E）。
SCORED_CRITERIA = [c for c in CRITERIA if not c.get("advisory")]

PRESETS = {
    "MLB": {"fcf": 10.0, "roic": 15.0, "eps2y": 15.0, "peg": 2.0, "de": 0.7},
}

DEFAULT_FILTER = {"moat_min": 9.5, "directions": ["↑", "→"]}

# ---------------------------------------------------------------------------
# FunnelRank (v1.3) — 漏斗綜合排序分
# ---------------------------------------------------------------------------
# 把「QGM 5/5 → Moat → 修正動能 → 時機」四層人工漏斗的前三層（基本面）固化成
# 一個 0–1 排序鍵。時機（第四層）維持 filter 不進排序分 —— 與 entry-state 的
# 「基本面排序、時機另看」哲學一致。
#
#   FunnelRank = w_quality·QualityGate + w_moat·MoatScore + w_revision·RevisionScore
#
# 全部用既有欄位合成，不新增任何外部資料抓取。權重與映射值集中於此，方便調參。
FUNNEL_WEIGHTS = {"quality": 0.40, "moat": 0.30, "revision": 0.30}

# QualityGate 映射 — 帶「可原諒條件」：PEG fail 視為估值問題，非品質本體缺陷，
# 扣分較輕；FCF / ROIC / EPS CAGR fail 是品質本體缺陷，重扣。
# 2026-07-03：D/E 退出計分（advisory），故不再列為 forgivable fail —— 它根本不進
# QualityGate 分母。滿分現為四條件全過（ratio 1.0），唯一 fail 在 PEG → forgivable。
FUNNEL_QUALITY_MAP = {
    "pass5": 1.00,              # 四條件全過（key 名沿用歷史，不改以維持下游相容）
    "pass4_forgivable": 0.85,   # 唯一 fail 在 PEG
    "pass4_core": 0.50,         # fail 在 FCF / ROIC / EPS CAGR
    "pass3": 0.30,
    "pass_le2": 0.10,
}
FUNNEL_FORGIVABLE_FAILS = {"peg"}

# MoatScore：base = moat_score/10，再乘趨勢乘數，cap 1.0。
FUNNEL_MOAT_TREND_MULT = {"↑": 1.10, "→": 1.00, "↓": 0.80}
FUNNEL_MOAT_NO_DATA = 0.50

# RevisionScore：FY1/FY2/FY3 各自上修(+1)/持平(0)/下修(-1)，FY3 權重最大
# （成長曲線後段）。raw ∈ [-1, +1] → (raw+1)/2 ∈ [0, 1]。
FUNNEL_REVISION_THRESHOLD = 0.5   # |diff| ≥ 0.5% 才算上修/下修
FUNNEL_REVISION_FY_WEIGHTS = {"fy1": 0.2, "fy2": 0.3, "fy3": 0.5}
FUNNEL_REVISION_STEEPENING_BONUS = 0.05   # FY3 上修幅度 > FY1 上修幅度 → 加分
FUNNEL_REVISION_NO_BASELINE = 0.50        # 「新」chip / 無 baseline → 中性

# Hard veto / cap（不進加權公式，直接處置）。
FUNNEL_MOAT_DOWN_CAP = 0.50   # moat trend ↓ 且非四條件全過 → FunnelRank cap

# 2026-09-17（owner 拍板）：體質五項 veto（compute_fundamental_gates 的
# quality_veto_level）與衰退訊號（decline_signal_light）併入 FunnelRank —— 見
# compute_funnel_rank() docstring「四道處置」。
FUNNEL_QUALITY_REJECT_CAP = 0.30      # quality_veto_level == "拒絕" → cap
FUNNEL_QUALITY_DOWNGRADE_CAP = 0.60   # quality_veto_level == "降一級" → cap


def compute_quality_gate(quality: dict) -> tuple[float, bool]:
    """QualityGate (0–1) with forgivable-fail logic + partial-data scaling.

    Returns (gate, partial). `partial` is True when any of the 5 criteria has
    no data (null) — that criterion drops out of the denominator and the pass
    *ratio* over the present criteria is mapped through the same anchor points,
    so a full-data 4/5 and a partial 3/4 (both ratio 0.75) score alike.

    Anchor points (ratio → score) reproduce the full-data mapping exactly.
    2026-07-03: scoring is over SCORED_CRITERIA (4 conditions — D/E excluded);
    "forgivable" now means the sole fail is PEG.
        ratio 1.0          → 1.00
        ratio [0.7, 1.0)   → 0.85 (forgivable: only PEG failed) else 0.50
        ratio [0.5, 0.7)   → 0.30
        ratio < 0.5        → 0.10
    """
    # 2026-07-03: score over SCORED_CRITERIA only (D/E advisory 已排除)。
    present = [c for c in SCORED_CRITERIA if quality.get(c["key"]) is not None]
    n_present = len(present)
    if n_present == 0:
        # No quality data at all — bottom bucket, flagged partial.
        return FUNNEL_QUALITY_MAP["pass_le2"], True

    fails_present: list[str] = []
    for c in present:
        v = quality[c["key"]]
        ok = (v <= c["threshold"]) if c["invert"] else (v >= c["threshold"])
        if not ok:
            fails_present.append(c["key"])
    n_pass = n_present - len(fails_present)
    partial = n_present < len(SCORED_CRITERIA)

    forgivable = bool(fails_present) and set(fails_present) <= FUNNEL_FORGIVABLE_FAILS
    ratio = n_pass / n_present

    if ratio >= 1.0 - 1e-9:
        gate = FUNNEL_QUALITY_MAP["pass5"]
    elif ratio >= 0.7:
        gate = FUNNEL_QUALITY_MAP["pass4_forgivable"] if forgivable \
            else FUNNEL_QUALITY_MAP["pass4_core"]
    elif ratio >= 0.5:
        gate = FUNNEL_QUALITY_MAP["pass3"]
    else:
        gate = FUNNEL_QUALITY_MAP["pass_le2"]
    return gate, partial


def compute_moat_score_adj(moat_score, moat_trend: str) -> tuple[float, bool]:
    """MoatScore (0–1) = (moat_score/10) × trend-multiplier, cap 1.0.

    Returns (score, no_data). no_data=True (→ 0.50) when moat_score is absent
    (rare — loader requires it, but guard anyway).
    """
    if moat_score is None:
        return FUNNEL_MOAT_NO_DATA, True
    base = float(moat_score) / 10.0
    mult = FUNNEL_MOAT_TREND_MULT.get(moat_trend, 1.0)
    return min(1.0, base * mult), False


def _revision_signal(diff) -> int:
    """+1 上修 / 0 持平 or 無資料 / -1 下修."""
    if diff is None:
        return 0
    if diff >= FUNNEL_REVISION_THRESHOLD:
        return 1
    if diff <= -FUNNEL_REVISION_THRESHOLD:
        return -1
    return 0


def compute_revision_score(rev_fy1, rev_fy2, rev_fy3) -> tuple[float, bool]:
    """RevisionScore (0–1) from FY1/FY2/FY3 EPS revision % vs prior snapshot.

    Returns (score, no_baseline). no_baseline=True (→ 0.50 中性) when ALL three
    FY revision values are None (ticker new to snapshot, or no baseline yet).
    When a baseline exists but a single FY column is missing, that column is
    treated as a neutral (0) signal rather than collapsing the whole score —
    this is the edge case most prone to error, kept explicit on purpose.
    """
    if rev_fy1 is None and rev_fy2 is None and rev_fy3 is None:
        return FUNNEL_REVISION_NO_BASELINE, True

    s1 = _revision_signal(rev_fy1)
    s2 = _revision_signal(rev_fy2)
    s3 = _revision_signal(rev_fy3)
    w = FUNNEL_REVISION_FY_WEIGHTS
    raw = w["fy1"] * s1 + w["fy2"] * s2 + w["fy3"] * s3   # ∈ [-1, +1]
    score = (raw + 1.0) / 2.0

    # Steepening bonus: FY3 上修幅度 > FY1 上修幅度（成長曲線後段變陡），須兩者皆上修。
    if (rev_fy1 is not None and rev_fy3 is not None
            and s1 == 1 and s3 == 1 and rev_fy3 > rev_fy1):
        score = min(1.0, score + FUNNEL_REVISION_STEEPENING_BONUS)
    return score, False


def compute_funnel_rank(
    quality: dict,
    pass_count: int,
    moat_score,
    moat_trend: str,
    rev_fy1,
    rev_fy2,
    rev_fy3,
    quality_veto_level: str | None = None,
    decline_signal_light: str | None = None,
) -> dict:
    """Compose FunnelRank (0–1) from the three fundamental sub-scores + vetoes.

    Four processes outside the weighted formula (max-severity wins — a hard 0
    always stays 0 regardless of what the soft caps below would have computed):
      1. FY1/FY2/FY3 三欄全部下修 → FunnelRank 強制歸 0（領先指標壓過落後的品質分），
         該列沉底 + veto_all_downgrade=True（FE 顯示 ⛔）。三欄須皆有資料且皆下修。
      2. moat trend ↓ 且非四條件全過（pass_count < len(SCORED_CRITERIA)）→ FunnelRank cap 0.50。
      3. （2026-09-17 owner 拍板）decline_signal_light == "⛔"（compute_fundamental_gates
         的衰退訊號 6 項機械指標命中 ≥5 項）→ FunnelRank 同樣強制歸 0，
         veto_decline_signal=True——衰退訊號跟 FY 下修一樣屬領先指標，一併壓過落後的
         品質分。
      4. （2026-09-17 owner 拍板）quality_veto_level（compute_fundamental_gates 的
         體質五項 veto）="拒絕" → cap 0.30；="降一級" → cap 0.60，
         funnel_cap_quality=True + funnel_cap_quality_level 記錄命中的級別。
         但當 rev_fy1/rev_fy2/rev_fy3 三欄皆有資料且皆 ≥ +0.5%（FUNNEL_REVISION_THRESHOLD，
         全部上修）時，此封頂不生效（quality_cap_overridden_by_revision=True）——
         上修同樣是領先指標，壓過落後的體質評等。

    Returns a dict of all funnel fields (rounded to 4dp so the FE can re-derive
    the weighted sum within < 0.001 for non-veto, non-capped rows).
    """
    quality_gate, q_partial = compute_quality_gate(quality)
    moat_adj, moat_missing = compute_moat_score_adj(moat_score, moat_trend)
    revision_score, no_baseline = compute_revision_score(rev_fy1, rev_fy2, rev_fy3)

    quality_gate = round(quality_gate, 4)
    moat_adj = round(moat_adj, 4)
    revision_score = round(revision_score, 4)

    w = FUNNEL_WEIGHTS
    funnel = (w["quality"] * quality_gate
              + w["moat"] * moat_adj
              + w["revision"] * revision_score)

    # Veto 1: all three FY downgraded (each present and ≤ -0.5%).
    all_down = (
        rev_fy1 is not None and rev_fy2 is not None and rev_fy3 is not None
        and rev_fy1 <= -FUNNEL_REVISION_THRESHOLD
        and rev_fy2 <= -FUNNEL_REVISION_THRESHOLD
        and rev_fy3 <= -FUNNEL_REVISION_THRESHOLD
    )
    # Veto 3 (new): decline-signal light at ⛔ (≥5 of 6 mechanical hits).
    veto_decline_signal = decline_signal_light == "⛔"

    # Override (c): leading revisions (all three FY, each ≥ +0.5%) override the
    # lagging quality-cap in (b) — same FX-normalized inputs as veto 1 above.
    revisions_all_up = (
        rev_fy1 is not None and rev_fy2 is not None and rev_fy3 is not None
        and rev_fy1 >= FUNNEL_REVISION_THRESHOLD
        and rev_fy2 >= FUNNEL_REVISION_THRESHOLD
        and rev_fy3 >= FUNNEL_REVISION_THRESHOLD
    )
    quality_cap_overridden_by_revision = (
        quality_veto_level in ("拒絕", "降一級") and revisions_all_up
    )

    cap_moat_down = False
    funnel_cap_quality = False
    funnel_cap_quality_level = None
    if all_down or veto_decline_signal:
        funnel = 0.0
    else:
        if moat_trend == "↓" and pass_count < len(SCORED_CRITERIA):
            # Cap 2: weakening moat WITHOUT a clean full pass → cap.
            # 2026-07-03: max pass_count 由 5→4（D/E 退出計分）。原條件硬編 `<= 4`
            # ＝「非 5/5」；現改 `< len(SCORED_CRITERIA)`（＝「非 4/4」）以維持相同語義
            # ——四條件全過的 ↓-trend 名字不被 cap，未全過的才 cap。
            cap_moat_down = funnel > FUNNEL_MOAT_DOWN_CAP
            funnel = min(funnel, FUNNEL_MOAT_DOWN_CAP)

        if not quality_cap_overridden_by_revision:
            cap_value = None
            if quality_veto_level == "拒絕":
                cap_value = FUNNEL_QUALITY_REJECT_CAP
            elif quality_veto_level == "降一級":
                cap_value = FUNNEL_QUALITY_DOWNGRADE_CAP
            if cap_value is not None:
                funnel_cap_quality = funnel > cap_value
                funnel = min(funnel, cap_value)
                if funnel_cap_quality:
                    funnel_cap_quality_level = quality_veto_level

    return {
        "funnel_rank": round(funnel, 4),
        "quality_gate": quality_gate,
        "moat_score_adj": moat_adj,
        "revision_score": revision_score,
        "veto_all_downgrade": all_down,
        "funnel_cap_moat_down": cap_moat_down,
        "veto_decline_signal": veto_decline_signal,
        "funnel_cap_quality": funnel_cap_quality,
        "funnel_cap_quality_level": funnel_cap_quality_level,
        "quality_cap_overridden_by_revision": quality_cap_overridden_by_revision,
        "quality_gate_partial": q_partial,
        "moat_no_data": moat_missing,
        "revision_no_baseline": no_baseline,
    }


# ---------------------------------------------------------------------------
# FunnelRank v2 (2026-09-22) — 四層側寫逐層排序法，取代 v1 加權合成分
# ---------------------------------------------------------------------------
# 設計稿：notes/site-internal/root/_funnel_v2_design_20260922.md
# 持有人拍板直接換掉主排序鍵，不做影子並行；v1（上方 FUNNEL_* 常數與
# compute_funnel_rank()）整段保留不動，供對照一版，下一版才移除。
#
# 四層＝在全部 stocks（本次建置的完整母體）裡的名次百分位，越高越好。
# 排序＝逐層 tier 比較（見 compute_funnel_v2() docstring），不是加權合成。
#
# 護城河不進排序；護城河三題制已於 2026-09-22 放棄，不再有任何護城河顯示
# 欄位。同日稍早的護城河層各版草案（三來源鏈＋換算、單一來源＋絕對分層＋
# 過渡開關、後來的純顯示連結 moat_questions_url/moat_review_due）皆已刪除，
# 相關函式／常數／summary 欄位一併移除。

# 四層裡至少要有幾層非 null 才排名（見設計稿 §3.1）。
FUNNEL_V2_MIN_LAYERS = 3

FUNNEL_V2_LAYER_ORDER = ("quality", "engine", "gap", "price")

# 2026-09-23 修正：排序法改「最弱層先比」（leximin），見 _sort_tuple() 與設計稿
# §3（原文字說「先比最弱的那個面向」，程式先前卻是固定順序 quality→engine→
# gap→price，兩者不符——固定順序下品質一層就決定大半名次）。缺層（tier -1）在
# 排序時視為此中性值，不獎不罰，避免「剛好缺一層資料」的股票被系統性推到最前
# 或最後。
FUNNEL_V2_MISSING_TIER_AS = 2

# 2026-09-23 修正：quality 層的 fcf_ni_ratio 封頂——原本沒封頂時，GAAP 淨利被
# SBC／一次性費用壓得很小的公司（CRWD 35.9／PANW 13.4／MDB 11.2）在這一項幾乎
# 穩拿滿分，但那反映的是分母失真不是品質更好。封頂後 ≥0.8 一律當作「現金轉換
# 沒問題」打平，只有低於門檻的才繼續往下扣分（v2 設計稿「懲罰過低不獎勵過
# 高」）。只影響這一層的百分位輸入，不動原始 `fcf_ni_ratio` 欄位或既有 veto
# 判準（<0.7 fail、decline signal <0.75 仍讀未封頂的原始值）。
FUNNEL_V2_FCF_NI_CAP = 0.8


def _funnel_v2_fund(row: dict, key: str):
    return (row.get("fund") or {}).get(key)


def _funnel_v2_incremental_roic(row: dict):
    """engine 層的 incremental_roic_pct — 極端值哨兵或「資本縮減」註記時視為缺值
    （見設計稿 §2.3；夾住的哨兵值/縮減比率不是真實速率，不該進百分位平均）。"""
    if row.get("incremental_roic_clamped"):
        return None
    if row.get("incremental_roic_note") == "資本縮減":
        return None
    return row.get("incremental_roic_pct")


def _funnel_v2_growth_gap(row: dict):
    """gap 層的機械成長天花板 − 共識三年 CAGR；任一缺值則這個衍生欄位缺值。"""
    implied = row.get("implied_growth_pct")
    est = _funnel_v2_fund(row, "est_eps_cagr_3y_pct")
    if implied is None or est is None:
        return None
    return implied - est


def _funnel_v2_fcf_ni_capped(row: dict):
    """quality 層的 fcf_ni_ratio 輸入——封頂 FUNNEL_V2_FCF_NI_CAP（見該常數註解：
    懲罰過低，不獎勵過高）。原始 `fcf_ni_ratio` 欄位與 veto 判準不受影響。"""
    v = row.get("fcf_ni_ratio")
    if v is None:
        return None
    return min(v, FUNNEL_V2_FCF_NI_CAP)


# 層名 → [(欄位標籤, 存取器, invert)]。invert=True 表示原始值越低、百分位越高
# （price 層的「越便宜排名越高」）。moat 層有三條來源鏈，另外處理，不在此表。
FUNNEL_V2_LAYER_FIELDS = {
    "quality": [
        ("roic_5y_avg_pct", lambda r: r.get("roic_5y_avg_pct"), False),
        ("fcf", lambda r: r.get("fcf"), False),
        ("fcf_ni_ratio", _funnel_v2_fcf_ni_capped, False),
        ("ni_margin_ltm_pct", lambda r: _funnel_v2_fund(r, "ni_margin_ltm_pct"), False),
    ],
    "engine": [
        ("implied_growth_pct", lambda r: r.get("implied_growth_pct"), False),
        ("incremental_roic_pct", _funnel_v2_incremental_roic, False),
        ("eps_fy1_fy3_cagr_pct", lambda r: r.get("eps_fy1_fy3_cagr_pct"), False),
    ],
    "gap": [
        ("eps_rev_3m_pct", lambda r: r.get("eps_rev_3m_pct"), False),
        ("eps_rev_since_earnings_pct", lambda r: r.get("eps_rev_since_earnings_pct"), False),
        ("growth_expectation_gap_pct", _funnel_v2_growth_gap, False),
    ],
    # 2026-09-23 修正：拿掉 pct_5y——它是寫 DD 當下從報告抄來的欄位，寫報告之後
    # 就凍結不動（stale），而且 87 檔非 DD 個股完全沒有這個欄位。價格層改成
    # pe_vs_5y_x／live_peg 兩個反向欄位＋target_upside_pct 一個正向欄位。
    # pct_5y 欄位本身仍照算輸出，只是不再進這一層的百分位平均。
    "price": [
        ("pe_vs_5y_x", lambda r: r.get("pe_vs_5y_x"), True),
        ("live_peg", lambda r: r.get("live_peg"), True),
        ("target_upside_pct", lambda r: r.get("target_upside_pct"), False),
    ],
}


# 2026-10-09 台股池現金流條件。持有人：「台股的很多是較重的資本投入，fcf margin
# 應該要調整」。只在 --universe tw 生效（main() 呼叫 _apply_tw_cash_criteria()），
# 美股主檔／smallcap／largecap 不受影響。
#   * 四條件的 FCF≥10% 換成 OCF≥10%：營業現金流利潤率＝FCF 利潤率＋資本支出占營收，
#     也就是扣資本支出之前的現金流。門檻數字不變；資本支出划不划算交給 ROIC≥15%。
#   * FunnelRank v2 quality 層的 fcf／fcf_ni_ratio 同步換成 ocf／ocf_ni_ratio
#     （封頂沿用 FUNNEL_V2_FCF_NI_CAP：只懲罰現金轉換差的，不獎勵高的）。
#   * 體質 veto 的現金對淨利一項（key 仍叫 fcf_ni）與衰退訊號「FCF 遜於淨利」也改看
#     營業現金流（持有人同日第二次決定，CASH_BASIS）：照 FCF 算會對擴產股重複扣分。
#     門檻 0.7／0.75 不變，標籤改成「OCF/淨利」「營業現金流遜於淨利」。輸出欄
#     fcf_ni_ratio 仍是 FCF／淨利。「資本支出侵蝕 FCF」照舊，它描述的就是資本支出本身。
# 為什麼不直接降 FCF 門檻：2026-10-09 台股池 69 檔有 21 檔 FCF<10%，其中 17 檔
# OCF≥10%（聯亞、嘉澤、金像電等擴產名字）。降門檻會先救到不是資本支出造成的
# （創意、旭隼），擴產最重的反而仍然不過。
TW_OCF_CRITERION = {"key": "ocf", "label": "OCF≥10%", "threshold": 10.0, "invert": False, "unit": "%"}
CASH_BASIS = "fcf"  # compute_fundamental_gates() 的現金對淨利口徑；台股池為 "ocf"
TW_DECLINE_CASH_LABEL = "營業現金流遜於淨利"


def _funnel_v2_ocf_ni_capped(row: dict):
    """台股池 quality 層的 ocf_ni_ratio 輸入，封頂同 _funnel_v2_fcf_ni_capped()。"""
    v = row.get("ocf_ni_ratio")
    if v is None:
        return None
    return min(v, FUNNEL_V2_FCF_NI_CAP)


def _tw_cash_fields(rec: dict, fcf_margin) -> dict:
    """台股池的 ocf / capex_pct_sales / ocf_ni_ratio（皆為 %，比值除外）。

    Koyfin 的 Capex LTM 是負數、與 Sales LTM 同為美元百萬，比值與幣別無關。
    2026-10-09 驗算：69 檔 Koyfin FCF Margin % 與 FCF LTM / Sales LTM 差距全在
    1pp 內，所以 OCF 利潤率直接用 FCF 利潤率＋資本支出占營收。資本支出缺值時
    以 FCF 利潤率代替（ocf_basis="fcf"）：OCF ≥ FCF，所以只會低估、不會誤放行。
    """
    def _f(key):
        v = rec.get(key)
        return float(v) if isinstance(v, (int, float)) else None

    capex, sales, ni = _f("capex_ltm"), _f("sales_ltm"), _f("ni_margin_ltm_pct")
    capex_pct = abs(capex) / sales * 100 if capex is not None and sales and sales > 0 else None
    if fcf_margin is None:
        ocf, basis = None, None
    elif capex_pct is None:
        ocf, basis = fcf_margin, "fcf"
    else:
        ocf, basis = fcf_margin + capex_pct, "fcf+capex"
    ocf_ni = ocf / ni if ocf is not None and ni is not None and ni > 0 else None

    def _r2(x):
        return round(x, 2) if x is not None else None

    return {"ocf": _r2(ocf), "ocf_basis": basis, "capex_pct_sales": _r2(capex_pct),
            "ocf_ni_ratio": _r2(ocf_ni)}


def _apply_tw_cash_criteria() -> None:
    """--universe tw：把 FCF 條件換成 OCF 條件（見 TW_OCF_CRITERION 上方註解）。"""
    global CRITERIA, SCORED_CRITERIA, PRESETS, CASH_BASIS, QUALITY_VETO_LABELS
    CASH_BASIS = "ocf"
    QUALITY_VETO_LABELS = {**QUALITY_VETO_LABELS, "fcf_ni": "OCF/淨利"}
    CRITERIA = [dict(TW_OCF_CRITERION) if c["key"] == "fcf" else c for c in CRITERIA]
    SCORED_CRITERIA = [c for c in CRITERIA if not c.get("advisory")]
    PRESETS = {name: {**p, "ocf": p["fcf"]} for name, p in PRESETS.items()}
    swap = {"fcf": ("ocf", lambda r: r.get("ocf"), False),
            "fcf_ni_ratio": ("ocf_ni_ratio", _funnel_v2_ocf_ni_capped, False)}
    FUNNEL_V2_LAYER_FIELDS["quality"] = [swap.get(name, (name, getter, inv))
                                         for name, getter, inv in FUNNEL_V2_LAYER_FIELDS["quality"]]


# 2026-10-09 EPS 成長條件改由 Koyfin EPS 直接算。Koyfin 從 2026-06-23 的匯出起，
# 預先算好的三個成長欄（FY1→FY2、FY2→FY3、FY1→FY3 CAGR）整欄空白，v1.9 的 eps2y
# 覆寫因此一直沒生效：條件實際讀的是 yfinance「上一財年實際 → FY+1」兩年年化，
# 跟條件名稱、頁面顯示的 Koyfin FY+1→FY+3 CAGR 都不同。欄位空白時改用 FY1／FY2／FY3
# 自己算（公式同 _fetch_live_fy_eps() 與 snapshot_eps_estimates.py 的 fallback）。
#   * 美股各池：FY+1→FY+3 年化，跟條件名稱一致。原本缺 FY3 時退回 yfinance，持有人
#     2026-10-09 決定刪掉這條退路：Koyfin 算不出就是缺值，這一條算不過（主檔 21 檔、
#     小市值池 25 檔）。整份 xlsx 讀不到時（excel_snapshot 為 None）仍用 yfinance。
#   * 台股池（持有人 2026-10-09 決定）：FY+1→FY+2 單年成長，只用 Koyfin，缺值就是缺值。
#     2026-10-09 台股 69 檔有 FY2 的 53 檔、有 FY3 的只有 45 檔。
EPS_GROWTH_SPAN = "fy1_fy3"
TW_EPS_GROWTH_LABEL = "FY+1→FY+2 成長≥15%"


def _koyfin_eps_growth(rec: dict, span: str):
    """Koyfin 記錄的 EPS 成長率（%）。span＝"fy1_fy3"（年化）或 "fy1_fy2"（單年）。"""
    if span == "fy1_fy2":
        v = rec.get("growth_fy1_fy2_pct")
        f1, f2 = rec.get("fy1"), rec.get("fy2")
        if v is None and f1 is not None and f2 is not None and f1 > 0:
            v = (f2 / f1 - 1) * 100
    else:
        v = rec.get("cagr_fy1_fy3_pct")
        f1, f3 = rec.get("fy1"), rec.get("fy3")
        if v is None and f1 and f3 and f1 > 0 and f3 > 0:
            v = ((f3 / f1) ** 0.5 - 1) * 100
    return round(float(v), 2) if v is not None else None


def _apply_tw_growth_criterion() -> None:
    """--universe tw：EPS 成長條件改看 FY+1→FY+2（見 EPS_GROWTH_SPAN 上方註解）。"""
    global CRITERIA, SCORED_CRITERIA, EPS_GROWTH_SPAN
    EPS_GROWTH_SPAN = "fy1_fy2"
    CRITERIA = [dict(c, label=TW_EPS_GROWTH_LABEL) if c["key"] == "eps2y" else c for c in CRITERIA]
    SCORED_CRITERIA = [c for c in CRITERIA if not c.get("advisory")]


def _percentile_rank(raw: dict, invert: bool = False) -> dict:
    """Rank-based percentile 0–100 for each key's value among all present
    (non-None) values in `raw`. Ties share the same percentile (average-rank
    method). invert=True flips direction so a LOWER raw value gets a HIGHER
    percentile (used by the price layer's reverse fields). Keys whose value
    is None are dropped — they don't participate in the ranking population,
    matching every layer's "缺值不參與該層排名" rule.

    O(n²) — fine at n≈339 (single build-time pass), avoids a scipy dependency.
    """
    present = {k: v for k, v in raw.items() if v is not None}
    n = len(present)
    if n == 0:
        return {}
    if n == 1:
        return {next(iter(present)): 50.0}
    vals = sorted(present.values())
    out = {}
    for k, v in present.items():
        less = sum(1 for x in vals if x < v)
        equal = sum(1 for x in vals if x == v)
        avg_rank = less + (equal - 1) / 2.0
        pct = avg_rank / (n - 1) * 100.0
        out[k] = (100.0 - pct) if invert else pct
    return out


def compute_funnel_v2(enriched: list[dict]) -> dict:
    """FunnelRank v2 — 四層側寫逐層排序法（設計稿 §2-§4）。

    Mutates every row in `enriched` in place, adding: `funnel_v2_profile`
    (4 個母體百分位 0-100, quality→engine→gap→price 順序), `funnel_v2_tiers`
    (4 個 tier, 同順序, null→-1), `funnel_v2_median` (4 層百分位的中位數，
    忽略 null), `funnel_v2_top_tier_count`, `funnel_v2_veto` (list, 命中的
    硬否決旗標), `funnel_v2_rank` (1..N 或 None), `funnel_v2_note` (資料不
    足時的說明, 否則 None).

    護城河不進排序；護城河三題制已於 2026-09-22 放棄，不再有任何護城河顯示
    欄位。同日稍早的三版護城河層設計（三來源鏈＋換算、單一來源＋絕對分層＋
    過渡開關、純顯示連結 moat_questions_url/moat_review_due）皆已刪除，
    `moat` 不是 `FUNNEL_V2_LAYER_ORDER` 的成員，排序鍵是四層 tier。

    2026-09-23 修正：排序法是「最弱層先比」（leximin，見 `_sort_tuple()`），
    不是固定順序 quality→engine→gap→price——四個 tier（缺層 -1 視為中性值
    `FUNNEL_V2_MISSING_TIER_AS`）由小到大排序後逐一比較，最小（最弱）那個先
    比，同分再比次弱，以此類推；全部打平才比 `funnel_v2_median`，再打平比
    ticker。原設計稿文字說的就是這個，但先前實作成固定順序，品質一層獨力決
    定了大半名次。

    硬否決（沿用 v1 既有旗標，見設計稿 §4）與資料不足（<3/4 層非 null）都讓
    `funnel_v2_rank=None` 並沉底，但兩者是不同的失敗模式，分別記在
    `funnel_v2_veto` / `funnel_v2_note`——一列若兩者都命中，以否決優先
    （否決是判斷層結論，資料不足是資料品質問題，判斷層結論優先）。

    Returns a summary dict for the build() step's console banner + the
    top-level `funnel_v2_summary`/`funnel_v2_config` latest.json blocks.
    """
    # ---- quality / engine / gap / price layers (percentile) ------------------
    layer_pct: dict[str, dict[str, float]] = {}
    for layer, fields in FUNNEL_V2_LAYER_FIELDS.items():
        field_pcts = [_percentile_rank({r["ticker"]: getter(r) for r in enriched}, invert=invert)
                      for _, getter, invert in fields]
        combined: dict[str, float] = {}
        for r in enriched:
            t = r["ticker"]
            vals = [fp[t] for fp in field_pcts if t in fp]
            if vals:
                combined[t] = sum(vals) / len(vals)
        layer_pct[layer] = combined

    # ---- per-ticker profile / tiers / sufficiency / veto ---------------------
    def _tier(pct):
        if pct is None:
            return -1
        if pct >= 80:
            return 4
        if pct >= 60:
            return 3
        if pct >= 40:
            return 2
        if pct >= 20:
            return 1
        return 0

    eligible: list[dict] = []
    veto_count = 0
    insufficient_count = 0
    top_tier_counts: Counter = Counter()
    for r in enriched:
        t = r["ticker"]

        profile = [layer_pct[layer].get(t) for layer in FUNNEL_V2_LAYER_ORDER]
        tiers = [_tier(p) for p in profile]
        present = [p for p in profile if p is not None]
        median = statistics.median(present) if present else None
        n_present = len(present)
        top_tier_count = sum(1 for tv in tiers if tv == 4)

        r["funnel_v2_profile"] = [round(p, 2) if p is not None else None for p in profile]
        r["funnel_v2_tiers"] = tiers
        r["funnel_v2_median"] = round(median, 2) if median is not None else None
        r["funnel_v2_top_tier_count"] = top_tier_count
        top_tier_counts[top_tier_count] += 1

        veto_reasons = []
        if r.get("quality_veto_level") == "拒絕":
            veto_reasons.append("quality_veto_level=拒絕")
        if r.get("decline_signal_light") == "⛔":
            veto_reasons.append("decline_signal_light=⛔")
        if r.get("veto_all_downgrade"):
            veto_reasons.append("veto_all_downgrade")
        r["funnel_v2_veto"] = veto_reasons

        if veto_reasons:
            veto_count += 1
            r["funnel_v2_rank"] = None
            r["funnel_v2_note"] = None
        elif n_present < FUNNEL_V2_MIN_LAYERS:
            insufficient_count += 1
            r["funnel_v2_rank"] = None
            r["funnel_v2_note"] = f"資料不足（{n_present}/4 層）"
        else:
            r["funnel_v2_note"] = None
            eligible.append(r)

    def _sort_tuple(r):
        """Leximin：最弱層先比。缺層（-1）當作中性值 FUNNEL_V2_MISSING_TIER_AS
        （不獎不罰），四個 tier 由小到大排序後逐一比較——weakest 相同才比第二
        弱，以此類推。負號是為了讓 Python 的預設遞增排序把「較好」的列排在
        前面（tier 越大＝越好，取負後數值越小＝排序越前）。全部打平再比
        `funnel_v2_median`（數值越大越好，同樣取負），最後比 ticker。"""
        mapped = sorted(FUNNEL_V2_MISSING_TIER_AS if tv == -1 else tv for tv in r["funnel_v2_tiers"])
        median = r["funnel_v2_median"]
        return (*[-v for v in mapped], -(median if median is not None else -1.0), r["ticker"])

    eligible.sort(key=_sort_tuple)
    for i, r in enumerate(eligible, start=1):
        r["funnel_v2_rank"] = i

    return {
        "layer_config": {
            "min_layers": FUNNEL_V2_MIN_LAYERS,
            "layer_order": list(FUNNEL_V2_LAYER_ORDER),
            "layer_fields": {layer: [f[0] for f in fields] for layer, fields in FUNNEL_V2_LAYER_FIELDS.items()},
        },
        "ranked_count": len(eligible),
        "veto_count": veto_count,
        "insufficient_count": insufficient_count,
        "universe_size": len(enriched),
        "top_tier_distribution": dict(sorted(top_tier_counts.items())),
    }


# ---------------------------------------------------------------------------
# Step 5: pass/fail
# ---------------------------------------------------------------------------


def evaluate_criteria(quality: dict) -> tuple[int, list[str]]:
    """Return (pass_count, fail_criteria) using locked MLB thresholds.

    2026-07-03 (Task 1): scored over SCORED_CRITERIA — the four quality
    conditions (FCF / ROIC / EPS CAGR / PEG). D/E is advisory and never
    enters pass_count or fail_criteria (surfaced separately via
    `de_advisory_flag()` so the FE renders a ⚠ badge, not a red fail cell).
    pass_count therefore tops out at 4; the 5th condition (moat grade/trend
    veto) lives in sop_funnel.engine.quality_check, not here.

    A null field is treated as a failed criterion (can't verify), recorded
    in fail_criteria so the front-end can show "—" rather than red.

    2026-10-21 PEG 口徑統一：PEG 條件讀 quality["live_peg"]（現價 ÷ 明年預估 EPS ÷
    三年成長；缺值＝算不出來＝不通過），不再讀 quality["peg"]（舊 QGM／yfinance 值）。
    """
    fails: list[str] = []
    passes = 0
    for c in SCORED_CRITERIA:
        v = quality.get("live_peg" if c["key"] == "peg" else c["key"])
        if v is None:
            fails.append(c["key"])
            continue
        ok = (v <= c["threshold"]) if c["invert"] else (v >= c["threshold"])
        if ok:
            passes += 1
        else:
            fails.append(c["key"])
    return passes, fails


def de_advisory_flag(quality: dict) -> bool:
    """True when D/E is present and breaches the advisory threshold (>0.7).

    Advisory only — does NOT affect pass_count / fail_criteria. The FE turns
    this into a ⚠ badge on the D/E cell (warn, don't gate).
    """
    de_crit = next((c for c in CRITERIA if c["key"] == "de"), None)
    if de_crit is None:
        return False
    v = quality.get("de")
    if v is None:
        return False
    # de is an "invert" criterion (pass = v <= threshold); advisory warn = fail side.
    return v > de_crit["threshold"]


# ---------------------------------------------------------------------------
# Step 7: orchestrate
# ---------------------------------------------------------------------------


def _sort_key(s: dict) -> tuple:
    # 2026-09-22: default ordering is now FunnelRank v2 (逐層法) ascending —
    # rank 1 = best, None (veto'd / insufficient data) sinks to the bottom.
    # Tie-break for None-rank rows preserves the v1.3 legacy chain (funnel_rank
    # desc → pass_count → moat_score → 5Y IRR → ticker) so veto'd/insufficient
    # rows still have a stable, sensible relative order among themselves.
    v2_rank = s.get("funnel_v2_rank")
    funnel = s.get("funnel_rank")
    irr = s.get("ev5y_pct")
    return (
        v2_rank if v2_rank is not None else float("inf"),
        -(funnel if funnel is not None else -1.0),
        -s["pass_count"],
        -(s.get("moat_score") or 0),
        -(irr if irr is not None else -1e9),
        s["ticker"],
    )


def _yf_ticker_for_ma(dd_ticker: str) -> str:
    """Same resolution as quality module: explicit override → EU suffix → pass-through."""
    if dd_ticker in TICKER_YF_OVERRIDE:
        return TICKER_YF_OVERRIDE[dd_ticker]
    if dd_ticker in EU_SUFFIX_MAP:
        return f"{dd_ticker}{EU_SUFFIX_MAP[dd_ticker]}"
    return dd_ticker


def _empty_ma() -> dict:
    return {
        "price": None, "w52": None, "w104": None, "w250": None,
        "slope_w250_pct": None, "drift_4w_pct": None,
        "above_w52": None, "above_w250": None,
        # v1.6: 5y cycle context for entry-state-machine (additive, all None on failure)
        "high_250w_price": None, "dist_250w_high_pct": None,
        "weeks_since_250w_high": None, "is_full_5y": None,
        "drift_4w_min_in_8w": None,
    }


def load_ma_cache(path: Path) -> dict[str, dict]:
    """v1.4: Read existing latest.json's MA snapshots so they can be reused
    when yfinance fails (rate-limit, network blip). Each cache entry carries
    `_stamp` = date of the snapshot it came from, for FE staleness display.

    Without this, a single failed yfinance batch wipes all MA data; with it,
    we degrade gracefully to last known value.
    """
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    stamp = data.get("as_of") or "unknown"
    cache: dict[str, dict] = {}
    for s in data.get("stocks", []) or []:
        t = s.get("ticker")
        ma = s.get("ma") or {}
        # Only cache rows where at least the price + w250 came through last time
        if t and ma.get("price") is not None and ma.get("w250") is not None:
            cache[t] = {**ma, "_stamp": stamp}
    return cache


_QUALITY_FIELDS = ("fcf", "roic", "eps2y", "peg", "de")


def load_quality_cache(path: Path) -> dict[str, dict]:
    """v1.5: Read existing latest.json's quality fields (fcf/roic/eps2y/peg/de)
    so they can be reused when yfinance fails for the quality fetch path.

    Mirrors load_ma_cache(). Only caches yfinance-source rows where at least
    one of the 5 fields was non-None last run (i.e. previous fetch wasn't
    itself a total wipe). QGM-sourced rows are skipped — those load from
    QGM JSON on disk and don't need cache fallback. koyfin-xlsx rows (roic/fcf
    override, 2026-09-09) are skipped for the same reason: they're re-derived
    fresh from the Excel snapshot on every build, not fetched over the
    network, so there's no outage signature to cache against.

    To avoid recursive cache pollution after multi-day outages, we still
    cache rows previously served from cache, but propagate the original
    `_cache_stamp` instead of bumping it — so FE always shows the true
    freshness of the underlying yfinance data.
    """
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    stamp = data.get("as_of") or "unknown"
    cache: dict[str, dict] = {}
    for s in data.get("stocks", []) or []:
        t = s.get("ticker")
        if not t:
            continue
        src = s.get("quality_source") or ""
        # Only cache yfinance-path rows (QGM rows load from JSON, no need)
        if not src.startswith("yfinance"):
            continue
        quality = {k: s.get(k) for k in _QUALITY_FIELDS}
        non_null = sum(1 for v in quality.values() if v is not None)
        if non_null == 0:
            continue
        # Preserve original cache stamp if previous run was already cached
        existing_stamp = s.get("quality_cache_stamp")
        cache[t] = {
            **quality,
            "_stamp": existing_stamp or stamp,
            "_was_cached": bool(s.get("quality_from_cache")),
        }
    return cache


def load_screener_timing_map() -> dict[str, dict]:
    """Build {ticker: {dist_52w_high_pct, ma50_pct, vs_200ma_pct, rs_score,
    rs_1w, rs_4w, rs_13w, timing_source}} from `docs/screener/latest.json`.

    Also carries rs_1w/rs_4w/rs_13w so compute_yfinance_timing_fallback() can
    use the screener's EMA-smoothed sub-scores as the reference population for
    percentile-ranking the 34 DD tickers that aren't in the screener universe.

    Non-US DD tickers (TW/JP/EU) will not appear here — caller falls back to
    compute_yfinance_timing_fallback() for them.
    """
    if not SCREENER_LATEST.exists():
        print(f"  WARN: {SCREENER_LATEST} not found — timing fields will be null", file=sys.stderr)
        return {}
    try:
        data = json.loads(SCREENER_LATEST.read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"  WARN: failed to parse {SCREENER_LATEST}: {exc}", file=sys.stderr)
        return {}
    out: dict[str, dict] = {}
    for r in data.get("rankings", []) or []:
        t = r.get("ticker")
        if not t:
            continue
        out[t] = {
            "dist_52w_high_pct": r.get("dist_52w_high_pct"),
            "ma50_pct": r.get("ma50_pct"),
            "vs_200ma_pct": r.get("vs_200ma_pct"),
            "rs_score": r.get("rs_score"),
            # Sub-scores for RS reference population (used by fallback only)
            "rs_1w": r.get("rs_1w"),
            "rs_4w": r.get("rs_4w"),
            "rs_13w": r.get("rs_13w"),
            "timing_source": "screener",
        }
    return out


def _calc_return(closes: "pd.Series", days: int) -> float | None:
    """Return % return over last N trading days; None if insufficient history."""
    if len(closes) < days + 1:
        return None
    v = float(closes.iloc[-1])
    vn = float(closes.iloc[-(days + 1)])
    if vn == 0:
        return None
    return (v / vn - 1) * 100.0


def _percentile_rank_value(val: float, population: list[float]) -> float:
    """Percentile rank (0-100) of val within population (including val itself)."""
    if not population:
        return 50.0
    return sum(1 for x in population if x <= val) / len(population) * 100.0


def _chunked_download_with_retry(
    tickers: list[str],
    period: str = "300d",
    interval: str = "1d",
    chunk_size: int = 50,
    max_retries: int = 3,
    backoff_seconds: tuple[int, ...] = (15, 60, 180),
) -> "pd.DataFrame":
    """Batch-fetch daily OHLC for many tickers, robust to yfinance rate-limits.

    Splits the ticker list into chunks of ``chunk_size`` and downloads each
    chunk independently. If a chunk raises ``YFRateLimitError`` or returns an
    empty frame, it is retried up to ``max_retries`` times with exponential
    backoff per ``backoff_seconds``. Successful chunks are concatenated into
    a single multi-index DataFrame (columns = MultiIndex(ticker, ohlc)) that
    matches the shape of ``yf.download(group_by='ticker')``.

    Failed chunks are silently dropped — downstream callers handle missing
    tickers via ``_get_closes() returning None``. Never raises.
    """
    if not tickers:
        return pd.DataFrame()

    chunks: list[pd.DataFrame] = []
    n_chunks = (len(tickers) + chunk_size - 1) // chunk_size
    failed_tickers: list[str] = []

    for chunk_idx in range(n_chunks):
        chunk_tickers = tickers[chunk_idx * chunk_size:(chunk_idx + 1) * chunk_size]
        chunk_df: pd.DataFrame | None = None

        for attempt in range(max_retries):
            try:
                df = yf.download(
                    chunk_tickers,
                    period=period,
                    interval=interval,
                    group_by="ticker",
                    progress=False,
                    threads=True,
                    auto_adjust=True,
                )
                # Empty frame = rate-limited or all tickers invalid — retry.
                if df is None or df.empty:
                    raise RuntimeError("empty frame returned (likely rate-limited)")
                chunk_df = df
                break
            except Exception as exc:
                exc_name = type(exc).__name__
                if attempt < max_retries - 1:
                    delay = backoff_seconds[min(attempt, len(backoff_seconds) - 1)]
                    print(
                        f"  [chunked] chunk {chunk_idx + 1}/{n_chunks} "
                        f"attempt {attempt + 1}/{max_retries} failed "
                        f"({exc_name}); sleeping {delay}s ...",
                        file=sys.stderr,
                    )
                    time.sleep(delay)
                else:
                    print(
                        f"  [chunked] chunk {chunk_idx + 1}/{n_chunks} "
                        f"exhausted {max_retries} retries ({exc_name}); "
                        f"dropping {len(chunk_tickers)} tickers",
                        file=sys.stderr,
                    )
                    failed_tickers.extend(chunk_tickers)

        if chunk_df is not None:
            chunks.append(chunk_df)
            # Small inter-chunk delay to be gentle on yfinance even on success.
            if chunk_idx < n_chunks - 1:
                time.sleep(2)

    if not chunks:
        print(f"  [chunked] all {n_chunks} chunks failed", file=sys.stderr)
        return pd.DataFrame()

    # Concat along columns axis; pandas will align ticker MultiIndex correctly.
    try:
        combined = pd.concat(chunks, axis=1)
    except Exception as exc:
        print(f"  [chunked] concat failed: {exc}", file=sys.stderr)
        return pd.DataFrame()

    succeeded = len(tickers) - len(failed_tickers)
    print(
        f"  [chunked] Done: {succeeded}/{len(tickers)} tickers fetched "
        f"across {n_chunks} chunks (chunk_size={chunk_size})",
        file=sys.stderr,
    )
    return combined


def compute_yfinance_timing_fallback(
    missing_tickers: list[str],
    screener_data: dict[str, dict],
) -> dict[str, dict]:
    """Batch-fetch timing fields for DD tickers not in the screener universe.

    For dist_52w_high_pct / ma50_pct / vs_200ma_pct: computed directly from
    ~300d daily closes via yfinance.

    For rs_score: each missing ticker's r1w/r4w/r13w **raw % returns** are
    percentile-ranked against **raw % returns** from the full screener universe
    (~511 tickers), fetched via yfinance in the same batch.  This is
    methodologically correct — apples-to-apples raw vs raw — unlike the
    previous approach that mixed raw returns against screener's already-EMA-
    smoothed percentile-rank values (0-100 range vs -50/+50 range).

    No EMA smoothing is applied to fallback tickers (no prior history).
    Fallback tickers get timing_source="yfinance_fallback".

    TW/JP local listings are ranked against the same US universe by design
    (consistent methodology; FX noise documented in module docstring).

    Never raises — returns empty dict for tickers that yfinance fails on.
    """
    if not missing_tickers:
        return {}

    # Resolve yfinance tickers (EU suffix mapping) for missing DD tickers
    yf_map: dict[str, str] = {}  # dd_ticker -> yf_ticker
    for t in missing_tickers:
        yf_map[t] = _yf_ticker_for_ma(t)

    # Build full universe: screener tickers + missing DD tickers
    screener_tickers: list[str] = list(screener_data.keys())
    all_yf_tickers = list(set(list(yf_map.values()) + screener_tickers))
    print(
        f"  [fallback] Fetching {len(all_yf_tickers)} tickers "
        f"({len(screener_tickers)} screener universe + {len(yf_map)} missing) ...",
        file=sys.stderr,
    )

    # Chunked download with retry/backoff (added 2026-05-24).
    # Yahoo Finance tightened rate-limits in 2024-2025; a single batch of
    # 500+ tickers reliably trips YFRateLimitError, wiping the entire
    # timing column. Chunks of 50 with exponential backoff make the build
    # resilient without re-runs.
    raw = _chunked_download_with_retry(
        all_yf_tickers,
        period="300d",
        interval="1d",
        chunk_size=50,
        max_retries=3,
        backoff_seconds=(15, 60, 180),
    )
    if raw is None or raw.empty:
        print(f"  [fallback] yf.download returned empty after retries", file=sys.stderr)
        return {}

    # Helper: extract Close series for a yf ticker from the multi-ticker frame.
    # Captures `raw` (the yfinance DataFrame) and `all_yf_tickers` from enclosing scope.
    # IMPORTANT: never use `raw` as a local variable name in this function's outer
    # scope after this point — it would shadow the DataFrame for this closure.
    def _get_closes(yf_ticker: str) -> "pd.Series | None":
        try:
            if len(all_yf_tickers) == 1:
                # Single-ticker download returns flat columns
                closes = raw["Close"].dropna()
            else:
                # Multi-ticker: top level is ticker name
                closes = raw[yf_ticker]["Close"].dropna()
            if closes.empty:
                return None
            return closes
        except (KeyError, TypeError):
            return None

    # Compute raw returns for the full screener universe to use as reference population.
    # These are raw % returns (apples-to-apples with missing tickers' raw returns).
    ref_r1w: list[float] = []
    ref_r4w: list[float] = []
    ref_r13w: list[float] = []
    for sc_t in screener_tickers:
        closes = _get_closes(sc_t)
        if closes is None:
            continue
        v1 = _calc_return(closes, 5)
        v4 = _calc_return(closes, 21)
        v13 = _calc_return(closes, 63)
        if v1 is not None and v4 is not None and v13 is not None:
            ref_r1w.append(v1)
            ref_r4w.append(v4)
            ref_r13w.append(v13)
    print(
        f"  [fallback] Reference population: {len(ref_r1w)} tickers with full raw returns",
        file=sys.stderr,
    )

    # Compute raw returns for missing tickers
    missing_raw: dict[str, dict] = {}  # dd_ticker -> {r1w, r4w, r13w}
    for dd_t, yf_t in yf_map.items():
        closes = _get_closes(yf_t)
        if closes is None:
            continue
        r1w = _calc_return(closes, 5)
        r4w = _calc_return(closes, 21)
        r13w = _calc_return(closes, 63)
        if r1w is not None and r4w is not None and r13w is not None:
            missing_raw[dd_t] = {"r1w": r1w, "r4w": r4w, "r13w": r13w}

    # Combined reference population: screener universe raw returns + missing tickers' raw returns.
    # Both sides are now raw % returns — methodologically correct.
    all_r1w = ref_r1w + [v["r1w"] for v in missing_raw.values()]
    all_r4w = ref_r4w + [v["r4w"] for v in missing_raw.values()]
    all_r13w = ref_r13w + [v["r13w"] for v in missing_raw.values()]

    # Build output
    out: dict[str, dict] = {}
    for dd_t, yf_t in yf_map.items():
        closes = _get_closes(yf_t)
        timing: dict = {
            "dist_52w_high_pct": None,
            "ma50_pct": None,
            "vs_200ma_pct": None,
            "rs_score": None,
            "timing_source": "yfinance_fallback",
        }

        if closes is not None and len(closes) > 1:
            price = float(closes.iloc[-1])

            # dist_52w_high_pct: last close vs trailing 252-day max
            window = min(252, len(closes))
            high_52w = float(closes.iloc[-window:].max())
            if high_52w > 0:
                timing["dist_52w_high_pct"] = round((price / high_52w - 1) * 100, 1)

            # ma50_pct: last close vs 50-day SMA
            if len(closes) >= 50:
                ma50 = float(closes.iloc[-50:].mean())
                if ma50 > 0:
                    timing["ma50_pct"] = round((price / ma50 - 1) * 100, 1)

            # vs_200ma_pct: last close vs 200-day SMA
            if len(closes) >= 200:
                ma200 = float(closes.iloc[-200:].mean())
                if ma200 > 0:
                    timing["vs_200ma_pct"] = round((price / ma200 - 1) * 100, 1)

        # rs_score via percentile rank against combined population
        if dd_t in missing_raw and all_r1w:
            _raw_ret = missing_raw[dd_t]  # renamed to avoid shadowing outer `raw` DataFrame
            pr1w = _percentile_rank_value(_raw_ret["r1w"], all_r1w)
            pr4w = _percentile_rank_value(_raw_ret["r4w"], all_r4w)
            pr13w = _percentile_rank_value(_raw_ret["r13w"], all_r13w)
            # Persistence formula matches screener.py (no EMA — no prior history)
            persistence = pr1w * 0.2 + pr4w * 0.3 + pr13w * 0.5
            # Trend bonus (matches screener.py logic)
            if pr1w > pr4w > pr13w:
                bonus = 5.0
            elif pr1w >= pr4w >= pr13w:
                bonus = 2.0
            elif pr1w < pr4w < pr13w:
                bonus = -5.0
            else:
                bonus = 0.0
            timing["rs_score"] = round(min(100.0, persistence + bonus), 1)

        out[dd_t] = timing

    succeeded = sum(1 for v in out.values() if v.get("dist_52w_high_pct") is not None)
    print(f"  [fallback] Done: {succeeded}/{len(missing_tickers)} tickers got dist_52w_high_pct", file=sys.stderr)
    return out


def compute_daily_5y_highs(dd_tickers: list[str]) -> tuple[dict[str, dict], dict[str, dict]]:
    """Batch-fetch 5y DAILY closes and compute true 5Y daily high per ticker.

    Returns (out, ohlcv_map):
      out — {dd_ticker: {high_5y_daily_price, dist_5y_high_daily_pct, days_since_5y_high}}.
      Tickers yfinance can't fetch are omitted; merge code defaults them to None.

    Why this exists: dd_screener_ma.compute_ma_snapshot() pulls 5y WEEKLY closes
    (cached in data/weekly_cache/). Weekly highs compress intraweek peaks out and
    can be up to 7 days stale between Friday closes. For the ATH spotlight
    surfaced above the main table, we want today-fresh DAILY granularity over
    the same 5y window — meaningful "did this ticker just print a new ATH" vs.
    "what was Friday's peak weekly close."

    Cost: one chunked yf.download per build (~30-60s for 200 tickers, chunk_size=50).
    Reuses _chunked_download_with_retry() infrastructure so rate-limit handling
    matches the timing-fallback path.

    ohlcv_map (2026-09-18, VCP depth 1 — see notes/site-internal/root/
    _seat_engine_v5_1_20260918.md §3 / knowledge/rule_ledger.md「VCP 深度 1」列):
    {dd_ticker: {"close"/"high"/"low"/"volume": pd.Series}}, sliced from the
    SAME chunked 5y download as `out` above (`raw` already carries the full
    OHLCV columns — this function used to throw High/Low/Volume away right
    after extracting Close). vcp_core.calc_vcp() needs >=VCP_MIN_BARS (221)
    daily bars of all four fields; the 300-day daily snapshot used elsewhere
    in this build (dd_screener_ma's MA snapshot, ~206 bars) is not enough, and
    a THIRD universe-wide download just for VCP was ruled out — this is the
    reuse path instead. Kept in-process only: never merged into `row["ma"]`,
    never JSON-serialized (unlike `out`). A ticker missing here (fetch failed,
    or <50 valid daily bars) is not an error — main()'s VCP step treats it as
    vcp_scope="insufficient_bars" same as a too-short series.
    """
    if not dd_tickers:
        return {}, {}

    yf_map: dict[str, str] = {t: _yf_ticker_for_ma(t) for t in dd_tickers}
    yf_tickers = list(set(yf_map.values()))
    print(
        f"  [daily-5y] Fetching {len(yf_tickers)} tickers (5y daily) for ATH high ...",
        file=sys.stderr,
    )
    raw = _chunked_download_with_retry(
        yf_tickers,
        period="5y",
        interval="1d",
        chunk_size=50,
        max_retries=3,
        backoff_seconds=(15, 60, 180),
    )
    if raw is None or raw.empty:
        print("  [daily-5y] yf.download returned empty after retries", file=sys.stderr)
        return {}, {}

    def _get_closes(yf_ticker: str):
        try:
            if len(yf_tickers) == 1:
                s = raw["Close"].dropna()
            else:
                s = raw[yf_ticker]["Close"].dropna()
            return s if not s.empty else None
        except (KeyError, TypeError):
            return None

    out: dict[str, dict] = {}
    ohlcv_map: dict[str, dict] = {}
    for dd_t, yf_t in yf_map.items():
        closes = _get_closes(yf_t)
        if closes is None or len(closes) < 50:
            continue
        try:
            high = float(closes.max())
            argmax = int(closes.values.argmax())
            last = float(closes.iloc[-1])
            if high <= 0:
                continue
            out[dd_t] = {
                "high_5y_daily_price": round(high, 2),
                "dist_5y_high_daily_pct": round((last - high) / high * 100, 2),
                "days_since_5y_high": len(closes) - argmax - 1,
            }
        except Exception:
            continue
        # VCP raw material (2026-09-18) — same download, just keep High/Low/
        # Volume too. Jointly dropna across all four OHLCV columns (rather
        # than each field's own independent dropna like _get_closes above)
        # so calc_vcp()'s positional/rolling math never sees a High/Low/Volume
        # gap that Close doesn't have. Pure addition — doesn't touch `out`.
        try:
            frame = (raw if len(yf_tickers) == 1 else raw[yf_t])
            frame = frame[["High", "Low", "Close", "Volume"]].dropna()
            if not frame.empty:
                ohlcv_map[dd_t] = {
                    "close": frame["Close"], "high": frame["High"],
                    "low": frame["Low"], "volume": frame["Volume"],
                }
        except (KeyError, TypeError):
            pass
    print(
        f"  [daily-5y] Computed for {len(out)}/{len(dd_tickers)} tickers "
        f"(VCP OHLCV retained for {len(ohlcv_map)})",
        file=sys.stderr,
    )
    return out, ohlcv_map


ATH_CACHE_PATH = ROOT / "data" / "ath_cache.json"
ATH_CACHE_TTL_DAYS = 7   # v5 席位引擎 (2026-09-17)：全歷史還原權息 ATH 快取 TTL


def _load_ath_cache() -> dict:
    try:
        return json.loads(ATH_CACHE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _save_ath_cache(cache: dict) -> None:
    try:
        ATH_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        ATH_CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass


def compute_ath_highs(dd_tickers: list[str], price_map: dict[str, float],
                       daily_5y_map: dict[str, dict] | None = None) -> dict[str, dict]:
    """v5 席位引擎 (2026-09-17, knowledge/rule_ledger.md「v5 席位引擎」列)：全歷史
    還原權息新高（`ath_adj_price`／`ath_adj_date`／`dist_ath_pct`／`ath_source`），
    是 v5 timing_lamp() 板機（engine/grp.py 檔頭 v5 段第 5 點）的原料。

    Cache（`data/ath_cache.json`，{dd_ticker: {ath_price, ath_date, checked_date}}）
    採「7 天 TTL + 高水位每日刷新」兩層機制，避免每天對全母體重抓全歷史每日線：
      1. cache 缺該 ticker，或 `checked_date` 距今 >= ATH_CACHE_TTL_DAYS 天（過期）
         → 這批 ticker 一次性 chunked `yf.download(period="max", auto_adjust=True)`
         真正重算全歷史最高收盤價與日期，`checked_date` 更新為今天。
      2. 其餘（cache 新鮮）→ 只用當下價格（`price_map`，來自本輪已算好的
         `row["ma"]["price"]`，週線快取為準）做高水位比較：現價 > 快取的 ath_price
         → 視為當日創新高，ath_price/ath_date 更新為現價/今天，但**不**更新
         `checked_date`（TTL 時鐘只認真正的全歷史重算，不能被每日高水位更新
         無限順延）。
      3. 兩者皆失敗（yfinance 掛掉且無舊 cache）→ fallback 用 `daily_5y_map`
         （`compute_daily_5y_highs()` 產出的 `high_5y_daily_price`）當替代
         ATH，`ath_source="5y"` 標示這是代理值而非真正全歷史新高，`ath_adj_date`
         留 None（5y 高不含精確日期不同源，不假裝有）。查無任何來源者整筆略過
         （下游優雅退回「—」，不假造數字，同 `compute_daily_5y_highs()` 慣例）。
    絕不中止 build——任何一步失敗都吞例外、留給下一層 fallback 或整筆略過。
    """
    if not dd_tickers:
        return {}
    cache = _load_ath_cache()
    today_dt = datetime.now(timezone.utc)
    today = today_dt.strftime("%Y-%m-%d")

    def _stale(t: str) -> bool:
        entry = cache.get(t)
        if not entry or not entry.get("checked_date") or not entry.get("ath_price"):
            return True
        try:
            checked = datetime.strptime(entry["checked_date"], "%Y-%m-%d")
        except (TypeError, ValueError):
            return True
        return (today_dt.replace(tzinfo=None) - checked).days >= ATH_CACHE_TTL_DAYS

    need_full = [t for t in dd_tickers if _stale(t)]
    if need_full:
        yf_map: dict[str, str] = {t: _yf_ticker_for_ma(t) for t in need_full}
        yf_tickers = list(set(yf_map.values()))
        print(f"  [ath] Full-history pull for {len(yf_tickers)} tickers (cache stale/missing) ...",
              file=sys.stderr)
        try:
            raw = _chunked_download_with_retry(yf_tickers, period="max", interval="1d",
                                                chunk_size=50, max_retries=3,
                                                backoff_seconds=(15, 60, 180))
        except Exception as exc:   # noqa: BLE001 — never abort the build over ATH
            print(f"  [ath] full-history pull raised {exc!r}, skipping this batch", file=sys.stderr)
            raw = None
        if raw is not None and not raw.empty:
            for t, yf_t in yf_map.items():
                try:
                    s = raw["Close"].dropna() if len(yf_tickers) == 1 else raw[yf_t]["Close"].dropna()
                except (KeyError, TypeError):
                    continue
                if s.empty:
                    continue
                try:
                    high = float(s.max())
                    if high <= 0:
                        continue
                    high_date = s.index[int(s.values.argmax())]
                    cache[t] = {"ath_price": round(high, 2),
                                "ath_date": high_date.strftime("%Y-%m-%d"),
                                "checked_date": today}
                except Exception:   # noqa: BLE001
                    continue
        succeeded = sum(1 for t in need_full if cache.get(t, {}).get("checked_date") == today)
        print(f"  [ath] Done: {succeeded}/{len(need_full)} tickers refreshed", file=sys.stderr)

    out: dict[str, dict] = {}
    for t in dd_tickers:
        entry = cache.get(t)
        px = price_map.get(t)
        if entry is None or not entry.get("ath_price"):
            d5y = (daily_5y_map or {}).get(t)
            if d5y and d5y.get("high_5y_daily_price"):
                high = d5y["high_5y_daily_price"]
                dist = round((px - high) / high * 100, 2) if px else d5y.get("dist_5y_high_daily_pct")
                out[t] = {"ath_adj_price": high, "ath_adj_date": None,
                          "dist_ath_pct": dist, "ath_source": "5y"}
            continue
        # 高水位每日刷新（見 docstring）：現價超過快取 ATH → 今天就是新高，不用等下次
        # 全歷史重算；checked_date 原樣保留（TTL 時鐘只認真正的全歷史重算）。
        if px is not None and px > entry["ath_price"]:
            entry = dict(entry, ath_price=round(float(px), 2), ath_date=today)
            cache[t] = {**cache[t], "ath_price": entry["ath_price"], "ath_date": entry["ath_date"]}
        dist = round((px - entry["ath_price"]) / entry["ath_price"] * 100, 2) if px else None
        out[t] = {"ath_adj_price": entry["ath_price"], "ath_adj_date": entry["ath_date"],
                  "dist_ath_pct": dist, "ath_source": "full"}
    _save_ath_cache(cache)
    return out


# VCP 深度 1 (2026-09-18): only compute for rows within 10% of the adjusted
# all-time high — the same cutoff timing_lamp() uses for its red/yellow split
# (grp.ATH_RED_DIST, imported above as GRP_ATH_RED_DIST), so VCP's own 260-bar
# base-high window is reading off the same all-time-high point as the board's
# trigger, not some other 260-day local high. See compute_vcp_tag() docstring.
VCP_ATH_SCOPE_MIN = GRP_ATH_RED_DIST


def compute_vcp_tag(dist_ath_pct: float | None, ohlcv: dict | None) -> dict:
    """VCP depth 1 (2026-09-18, tag-and-sort only — see notes/site-internal/root/
    _seat_engine_v5_1_20260918.md §3 / knowledge/rule_ledger.md「VCP 深度 1」列).
    Pure per-row wrapper around vcp_core.calc_vcp(): decides vcp_scope, then
    either maps calc_vcp()'s output into the vcp_* row fields or leaves them
    null. Tag-and-sort only — does NOT feed timing_lamp()/grp_score()/
    LAMP_ACTION (those stay untouched; see build_arena.py's use of these
    fields for the ③ 等待池 🟡-group sort and the 「底部」 display column).

    `dist_ath_pct` — row["ma"]["dist_ath_pct"] (None when ATH computation
    didn't run, e.g. skip_ma). `ohlcv` — vcp_ohlcv_map.get(ticker) from
    compute_daily_5y_highs(): a dict with "close"/"high"/"low"/"volume"
    pd.Series, or None if that ticker's 5y daily fetch failed / yielded too
    few valid bars.

    Scope:
      - dist_ath_pct is None → vcp_scope=None (no ATH data to test the 10%
        cutoff against at all).
      - dist_ath_pct < VCP_ATH_SCOPE_MIN (-10%) → "far_from_ath": skipped
        rather than computed against a base high that isn't the one the
        board's ATH trigger cares about.
      - ohlcv missing, or fewer than VCP_MIN_BARS (221) daily bars →
        "insufficient_bars" (the 300-day MA snapshot elsewhere in this build
        only yields ~206 bars — not enough; this function only ever sees the
        5y daily frame, which is either long enough or the ticker is missing).
      - otherwise → "computed": vcp_core.calc_vcp() runs; vcp_gate/score/
        pullback_count/last_pullback_pct/vol_dryup_ratio/base_age_days map
        straight through; vcp_tight = (vcp_gate == "pass").

    Returns exactly the 8 row fields the caller merges in: vcp_scope/
    vcp_gate/vcp_score/vcp_pullback_count/vcp_last_pullback_pct/
    vcp_vol_dryup_ratio/vcp_base_age_days/vcp_tight. Never raises on bad
    `ohlcv` shape by itself — calc_vcp()'s own inputs are always well-formed
    pd.Series coming from compute_daily_5y_highs(); main()'s call site still
    wraps this in try/except (additive field, never aborts the build).
    """
    empty = {
        "vcp_scope": None, "vcp_gate": None, "vcp_score": None,
        "vcp_pullback_count": None, "vcp_last_pullback_pct": None,
        "vcp_vol_dryup_ratio": None, "vcp_base_age_days": None, "vcp_tight": False,
    }
    if dist_ath_pct is None:
        return dict(empty)
    if dist_ath_pct < VCP_ATH_SCOPE_MIN:
        return {**empty, "vcp_scope": "far_from_ath"}
    close_series = ohlcv.get("close") if ohlcv else None
    # `close_series is None` (not `not close_series`/`or`) — a non-empty
    # pd.Series raises ValueError on bool() coercion ("truth value of a
    # Series is ambiguous"), which `x or default` and `not x` both trigger.
    if close_series is None or len(close_series) < VCP_MIN_BARS:
        return {**empty, "vcp_scope": "insufficient_bars"}
    vcp = calc_vcp(ohlcv["close"], ohlcv["high"], ohlcv["low"], ohlcv["volume"])
    return {
        "vcp_scope": "computed",
        "vcp_gate": vcp["vcp_gate"],
        "vcp_score": vcp["score"],
        "vcp_pullback_count": vcp["pullback_count"],
        "vcp_last_pullback_pct": vcp["last_pullback_pct"],
        "vcp_vol_dryup_ratio": vcp["vol_dryup_ratio"],
        "vcp_base_age_days": vcp["base_age_days"],
        "vcp_tight": vcp["vcp_gate"] == "pass",
    }


def _ev5y_for(ticker: str, dca_ev_map: dict) -> float | None:
    """Resolve DCA §4 5Y EV → annualized IRR (%) for one ticker.

    `dca_ev_map` keys are filename-normalized (no dots, e.g. "2330TW"), so
    "2330.TW" must fall back to the dot-stripped form.
    """
    ev = dca_ev_map.get(ticker)
    if ev is None:
        ev = dca_ev_map.get(ticker.replace(".", ""))
    if ev is None:
        return None
    return round(compute_dca_irr(ev), 2)


def _moat_trend_for(ticker: str, dca_trend_map: dict, fallback: str) -> str:
    """Resolve moat trend arrow per DCA Phase A1; fallback when no DCA arrow.

    `dca_trend_map` keys are normalized (no dots, e.g. "2330TW").
    """
    arrow = dca_trend_map.get(ticker)
    if arrow is None:
        arrow = dca_trend_map.get(ticker.replace(".", ""))
    return arrow or fallback


def _fetch_live_fy_eps(
    yf_ticker: str,
    p_at_dd: float,
    fpe_fy2: float,
    excel_record: dict | None = None,
    dd_ticker: str | None = None,
) -> dict:
    """v1.7.1: fetch fresh FY EPS estimate from yfinance, auto-match the FY
    row that the DD anchored on, AND return raw 0y/+1y values + trailingEps
    for proper 2Y CAGR computation.

    v1.8: when `excel_record` is provided (Excel row for this ticker),
    override eps_0y_raw / eps_1y_raw with Excel values. yearAgoEps + trailingEps
    still come from yfinance (historical actual). FY-match (eps_now) is
    recomputed against Excel values. Adds Excel-only fields eps_fy3 +
    growth_fy1_fy2_pct + growth_fy2_fy3_pct + cagr_fy1_fy3_pct.

    DD label "FY+1" vs "FY+2" semantics vary by writer (some count from last
    fiscal year-end, some from current ongoing FY). Instead of guessing, we
    reverse-engineer the implied EPS at DD time (price_at_dd / fpe_fy2) and
    pick whichever yfinance annual row (0y / +1y) is closest. This works
    per-ticker without needing labels.

    2Y CAGR caveat (v1.7.2 fix): yfinance's "0y" and "+1y" rows are 1 year
    apart (current FY vs next FY). The proper 2Y CAGR end is +1y, but the
    base must be on the **same accounting basis** as the estimate (non-GAAP
    for SaaS analysts). info.trailingEps is GAAP TTM — for high-SBC names
    (DDOG, NET, CRWD, MDB, SNOW…) GAAP TTM ≪ non-GAAP forward, which inflates
    the CAGR by 5-10×. We now prefer earnings_estimate's "0y" yearAgoEps
    (last FY actual, same non-GAAP basis as the +1y estimate) and fall back
    to trailingEps only when yearAgoEps is missing.

    Returns dict with:
      live_fpe_real:    price_now / yf_eps_matched (None on failure)
      yf_fy_label:      "0y" | "+1y" — which yfinance row was matched
      eps_at_dd:        DD-implied EPS (price_at_dd / fpe_fy2)
      eps_now:          fresh consensus EPS for matched FY
      eps_revision_pct: (eps_now - eps_at_dd) / eps_at_dd × 100
      eps_0y_raw:       raw 0y avg EPS (current FY estimate) — kept for audit
      eps_1y_raw:       raw +1y avg EPS (next FY estimate) — used as CAGR end
      eps_year_ago:     0y.yearAgoEps (last FY actual, same basis as estimate)
      trailing_eps:     info.trailingEps — GAAP TTM fallback CAGR base
    """
    out = {
        "live_fpe_real": None,
        "yf_fy_label": None,
        "eps_at_dd": None,
        "eps_now": None,
        "eps_revision_pct": None,
        # v1.7: raw values for 2Y CAGR computation (independent of DD match)
        "eps_0y_raw": None,
        "eps_1y_raw": None,
        # v1.7.2: yearAgoEps — same-basis CAGR base (preferred over GAAP TTM)
        "eps_year_ago": None,
        # v1.7.1: trailing EPS — GAAP TTM fallback when yearAgoEps missing
        "trailing_eps": None,
        # v1.8: Excel-derived fields (None when no Excel record for ticker)
        "eps_fy3": None,
        "growth_fy1_fy2_pct": None,
        "growth_fy2_fy3_pct": None,
        "cagr_fy1_fy3_pct": None,
        "eps_source": "yfinance",
        # v1.8.2: True when Excel covers ticker AND yfinance.info.currency !=
        # info.financialCurrency (e.g., TSM ADR USD vs TWD-reported earnings).
        # When True, _compute_live_eps_cagr() switches eps2y_live to use Excel's
        # own forward CAGR (cagr_fy1_fy3_pct) to avoid FX-ratio nonsense.
        "currency_mismatch_xlsx_yf": False,
        # v1.8.5: foreign-listing native-currency display. For .TW/.T/.HK/.KS
        # tickers, Excel reports in USD but local investors think in TWD/JPY/etc.
        # We back-compute an implicit FX from yfinance (financialCurrency) ÷ Excel
        # (USD) for the same FY, then surface local-currency values for display.
        # ADRs (TSM/ASML/LVMH ADR forms) are NOT converted — ADR holders trade USD.
        "eps_display_currency": "USD",
        "eps_fx_rate": None,
        "eps_fy_curr_local": None,
        "eps_fy_next_local": None,
        "eps_fy3_local": None,
        "eps_fy_curr_usd_orig": None,  # original Excel USD value (audit)
        "eps_fy_next_usd_orig": None,
        "eps_fy3_usd_orig": None,
        # 2026-09-12: set only when excel_record went through apply_adr_ratio()
        # (data/adr_ratios.json 表列 ticker，如 TSM) — None for the vast majority
        # of tickers, matching every other field's "not applicable" default here.
        "eps_basis": None,
    }
    if not (p_at_dd and fpe_fy2 and p_at_dd > 0 and fpe_fy2 > 0):
        return out
    implied = p_at_dd / fpe_fy2
    out["eps_at_dd"] = round(implied, 4)

    # v1.8: Excel takes priority for FY1/FY2/FY3 + growth fields.
    # yearAgoEps + trailingEps still come from yfinance (historical actuals).
    if excel_record is not None:
        out["eps_source"] = "xlsx"
        out["eps_0y_raw"] = excel_record.get("fy1")
        out["eps_1y_raw"] = excel_record.get("fy2")
        out["eps_fy3"] = excel_record.get("fy3")
        out["growth_fy1_fy2_pct"] = excel_record.get("growth_fy1_fy2_pct")
        out["growth_fy2_fy3_pct"] = excel_record.get("growth_fy2_fy3_pct")
        out["cagr_fy1_fy3_pct"] = excel_record.get("cagr_fy1_fy3_pct")
        out["eps_basis"] = excel_record.get("eps_basis")
        # Fallback: compute growth/CAGR from FY1/FY2/FY3 when the Excel drops the
        # pre-computed columns (2026-06-23 Koyfin export left cols 5/6/7 blank for
        # the whole universe). Without this the xlsx_forward eps2y fallback and
        # live PEG go dark whenever yfinance is also rate-limited. Same formulas
        # as the yfinance-source path below (line ~1015).
        _xf1, _xf2, _xf3 = excel_record.get("fy1"), excel_record.get("fy2"), excel_record.get("fy3")
        if out["growth_fy1_fy2_pct"] is None and _xf1 and _xf2 and _xf1 > 0:
            out["growth_fy1_fy2_pct"] = round((_xf2 / _xf1 - 1) * 100, 4)
        if out["growth_fy2_fy3_pct"] is None and _xf2 and _xf3 and _xf2 > 0:
            out["growth_fy2_fy3_pct"] = round((_xf3 / _xf2 - 1) * 100, 4)
        if out["cagr_fy1_fy3_pct"] is None and _xf1 and _xf3 and _xf1 > 0 and _xf3 > 0:
            out["cagr_fy1_fy3_pct"] = round(((_xf3 / _xf1) ** 0.5 - 1) * 100, 4)

    # v1.8.1: ALWAYS fetch yfinance 0y/+1y into local vars (independent of Excel
    # override). Used for:
    #   (1) FY-match → eps_now → eps_revision_pct (vs DD-time anchor) — kept on
    #       yfinance baseline for backward compat with v1.7.x (consistent input
    #       to breakout / bottom-out scoring; avoids Excel-vs-yfinance consensus
    #       mean drift falsely showing as "EPS revision").
    #   (2) yearAgoEps (historical actual) — never overridden by Excel.
    #   Excel still overrides eps_0y_raw / eps_1y_raw / eps_fy3 / growth fields
    #   in `out` for DISPLAY purposes only.
    yf_eps_0y = None
    yf_eps_1y = None
    yf_eps_2y = None
    try:
        tk = yf.Ticker(yf_ticker)
        ee = tk.earnings_estimate
        if ee is None or getattr(ee, "empty", True):
            ee = None

        if ee is not None:
            # Always read yfinance 0y / +1y / +2y avg into a dict (audit baseline,
            # never overridden by Excel — used for FY-match below)
            _yf = {"0y": None, "+1y": None, "+2y": None}
            for row_label in _yf:
                try:
                    if row_label in ee.index:
                        val = ee.loc[row_label].get("avg")
                        if val is not None and float(val) > 0:
                            _yf[row_label] = round(float(val), 4)
                except Exception:
                    pass
            yf_eps_0y = _yf["0y"]
            yf_eps_1y = _yf["+1y"]
            yf_eps_2y = _yf["+2y"]

            # Populate display fields: Excel overrides win for eps_0y_raw / eps_1y_raw / eps_fy3
            if out["eps_source"] != "xlsx":
                # yfinance fallback path: copy yfinance locals into display fields
                out["eps_0y_raw"] = yf_eps_0y
                out["eps_1y_raw"] = yf_eps_1y
                if out["eps_fy3"] is None:
                    out["eps_fy3"] = yf_eps_2y
                # Compute growth/CAGR for yfinance-sourced rows
                _fy1 = out["eps_0y_raw"]
                _fy2 = out["eps_1y_raw"]
                _fy3 = out["eps_fy3"]
                if _fy1 and _fy2 and _fy1 > 0:
                    out["growth_fy1_fy2_pct"] = round((_fy2 / _fy1 - 1) * 100, 4)
                if _fy2 and _fy3 and _fy2 > 0:
                    out["growth_fy2_fy3_pct"] = round((_fy3 / _fy2 - 1) * 100, 4)
                if _fy1 and _fy3 and _fy1 > 0 and _fy3 > 0:
                    out["cagr_fy1_fy3_pct"] = round(((_fy3 / _fy1) ** 0.5 - 1) * 100, 4)
            # else: Excel already wrote eps_0y_raw / eps_1y_raw / eps_fy3 + growth/CAGR

            # yearAgoEps (always from yfinance — historical actual, never Excel)
            try:
                if "0y" in ee.index:
                    yag = ee.loc["0y"].get("yearAgoEps")
                    if yag is not None and float(yag) > 0:
                        out["eps_year_ago"] = round(float(yag), 4)
                        # v1.6 (2026-09-25): yfinance 自己的 0y 預估（Excel 覆寫前），
                        # 跟 eps_year_ago 同列同幣別；stock-dash 用它核對財年與幣別。
                        out["eps_year_ago_0y_avg"] = yf_eps_0y
            except Exception:
                pass

        # trailingEps fallback (always yfinance) +
        # v1.8.3: for Excel-covered tickers, probe info.financialCurrency to
        # detect currency mismatch. Excel is *always* in USD (Koyfin export
        # convention), so any ticker whose yfinance financialCurrency ≠ USD
        # has its yearAgoEps in a foreign currency — dividing Excel USD by
        # foreign yearAgo gives FX-ratio nonsense. Covers BOTH:
        #   (a) ADRs where info.currency=USD but financialCurrency=EUR/TWD/CHF
        #       (TSM, ASML, ONON, SPOT)
        #   (b) Foreign local listings where both = TWD/JPY but Excel = USD
        #       (2330.TW, 2454.TW, 2308.TW, etc.)
        # Cost: ~134 extra info calls per build (cached client-side).
        need_info = (
            (out["eps_1y_raw"] is not None and out["eps_year_ago"] is None)
            or excel_record is not None
        )
        if need_info:
            try:
                info = tk.info
                trailing = info.get("trailingEps")
                if trailing is not None and float(trailing) > 0:
                    out["trailing_eps"] = round(float(trailing), 4)
                if excel_record is not None:
                    fc = info.get("financialCurrency")
                    if fc and fc.upper() != "USD":
                        out["currency_mismatch_xlsx_yf"] = True
            except Exception:
                pass

        # v1.8.1: FY-match against yfinance values (NOT Excel) so eps_revision_pct
        # remains apples-to-apples vs DD-time anchor (which was reverse-engineered
        # from frozen price_at_dd / fpe_fy2 — typically anchored on yfinance-era
        # consensus). Mixing Excel (Koyfin-source) consensus with yfinance-anchored
        # DD value introduces ~1-4pp systematic bias that misleads breakout /
        # bottom-out scoring (real-world: 5 ticker demoted out of breakout tier_a).
        best = None
        candidates = [("0y", yf_eps_0y), ("+1y", yf_eps_1y)]
        for row_label, eps in candidates:
            if eps and eps > 0:
                err = abs(eps - implied) / implied
                if best is None or err < best[1]:
                    best = (row_label, err, float(eps))
        if best is None:
            return out
        if best[1] > 0.30:
            return out
        out["yf_fy_label"] = best[0]
        out["eps_now"] = round(best[2], 4)
        out["eps_revision_pct"] = round((best[2] - implied) / implied * 100, 1)
    except Exception:
        pass

    # v1.8.5: foreign-listing native-currency conversion.
    # For .TW/.T/.HK/.KS/.SS/.SZ tickers: Excel reports USD per ord share but
    # local investors think in TWD/JPY/HKD/KRW/etc. Back-compute implicit FX
    # using yfinance native value (in financialCurrency) vs Excel USD value
    # for the same FY (typically FY+1, the "0y" row). Then convert FY1/FY2/FY3.
    # ADRs (no foreign suffix on DD ticker) are skipped — USD is the natural unit.
    _FOREIGN_SUFFIXES_DISPLAY = (".TW", ".T", ".HK", ".KS", ".KQ", ".SS", ".SZ", ".JP")
    if (
        excel_record is not None
        and dd_ticker
        and any(dd_ticker.endswith(s) for s in _FOREIGN_SUFFIXES_DISPLAY)
    ):
        # FX = yfinance native (financialCurrency) ÷ Excel USD, for "0y" FY
        # Prefer yf_eps_0y / excel.fy1; fall back to yf_eps_1y / excel.fy2 if 0y unavailable.
        xlsx_usd_fy1 = excel_record.get("fy1")
        xlsx_usd_fy2 = excel_record.get("fy2")
        xlsx_usd_fy3 = excel_record.get("fy3")
        fx = None
        if yf_eps_0y and xlsx_usd_fy1 and xlsx_usd_fy1 > 0:
            fx = yf_eps_0y / xlsx_usd_fy1
        elif yf_eps_1y and xlsx_usd_fy2 and xlsx_usd_fy2 > 0:
            fx = yf_eps_1y / xlsx_usd_fy2
        # Fallback: yfinance.info.epsCurrentYear / forwardEps (separate endpoint
        # bucket — survives earnings_estimate rate-limit). Both are in local
        # currency (financialCurrency). epsCurrentYear matches Excel fy1 semantics
        # most closely; forwardEps is NTM and slightly biased toward fy2.
        if (not fx or fx <= 0) and xlsx_usd_fy1 and xlsx_usd_fy1 > 0:
            try:
                _info = yf.Ticker(yf_ticker).info
                _eps_cy = _info.get("epsCurrentYear")
                _eps_fw = _info.get("forwardEps")
                if _eps_cy and float(_eps_cy) > 0:
                    fx = float(_eps_cy) / xlsx_usd_fy1
                elif _eps_fw and float(_eps_fw) > 0:
                    fx = float(_eps_fw) / xlsx_usd_fy1
            except Exception:
                pass
        if fx and fx > 0:
            # Try to read financialCurrency from yfinance info (typically already
            # fetched above for currency_mismatch detection; this is best-effort).
            local_ccy = None
            try:
                local_ccy = yf.Ticker(yf_ticker).info.get("financialCurrency")
            except Exception:
                pass
            if not local_ccy:
                # Suffix-based default (covers most cases without an extra API call)
                local_ccy = {
                    ".TW": "TWD", ".T": "JPY", ".JP": "JPY",
                    ".HK": "HKD", ".KS": "KRW", ".KQ": "KRW",
                    ".SS": "CNY", ".SZ": "CNY",
                }.get(next(s for s in _FOREIGN_SUFFIXES_DISPLAY if dd_ticker.endswith(s)), "USD")
            out["eps_display_currency"] = local_ccy
            out["eps_fx_rate"] = round(float(fx), 4)
            # Stash USD originals (audit) before overwriting display fields
            out["eps_fy_curr_usd_orig"] = xlsx_usd_fy1
            out["eps_fy_next_usd_orig"] = xlsx_usd_fy2
            out["eps_fy3_usd_orig"] = xlsx_usd_fy3
            # Compute local-currency values
            if xlsx_usd_fy1 is not None:
                out["eps_fy_curr_local"] = round(xlsx_usd_fy1 * fx, 2)
            if xlsx_usd_fy2 is not None:
                out["eps_fy_next_local"] = round(xlsx_usd_fy2 * fx, 2)
            if xlsx_usd_fy3 is not None:
                out["eps_fy3_local"] = round(xlsx_usd_fy3 * fx, 2)
            # OVERWRITE display fields with local-currency values so downstream
            # (latest.json + UI) consistently shows TWD/JPY/etc. for foreign listings.
            # Growth/CAGR percentages are currency-agnostic — leave unchanged.
            if out["eps_fy_curr_local"] is not None:
                out["eps_0y_raw"] = out["eps_fy_curr_local"]
            if out["eps_fy_next_local"] is not None:
                out["eps_1y_raw"] = out["eps_fy_next_local"]
            if out["eps_fy3_local"] is not None:
                out["eps_fy3"] = out["eps_fy3_local"]

    return out


# 不收 1.5／2/3：加幣、星幣等匯率比落在 1.35–1.45，會被誤當 3 拆 2（TD、BMO DD 價為加幣）
_SPLIT_FACTORS = (2, 3, 4, 5, 10, 0.5, 1 / 3, 0.25, 0.2, 0.1, 20, 8, 6, 15)


def _split_adjust_p_dd(yf_ticker: str, p_dd, dd_date) -> tuple:
    """Return (p_dd_adj, factor). price_at_dd is the raw price on the DD date, but
    ma["price"] comes from split-adjusted weekly_cache bars; after a split the two
    are in different units (APH 2026-07: 150.31 vs ~86). Compare p_dd with the
    cache close of the week containing dd_date: deviation > 25% can't be dividends,
    so treat as a split only if the ratio sits within 8% of a common split factor
    (a real 35%+ move in a week must not be mistaken for a 3-for-2 split); otherwise
    keep p_dd as is. factor None = no adjustment (incl. cache missing / bad input).
    No network calls."""
    if not p_dd or p_dd <= 0 or not dd_date:
        return p_dd, None
    try:
        from scripts.lib import weekly_cache as _wc
        bars = (_wc.read_ticker_cache(yf_ticker) or {}).get("weekly_bars") or []
        prior = [b for b in bars if b.get("week_end") and b["week_end"] <= dd_date
                 and (b.get("close") or 0) > 0]
        if not prior:
            return p_dd, None
        ratio = p_dd / prior[-1]["close"]
        if 0.75 <= ratio <= 1.25:
            return p_dd, None
        best = min(_SPLIT_FACTORS, key=lambda f: abs(ratio / f - 1))
        if abs(ratio / best - 1) <= 0.08:
            return p_dd / best, round(best, 4)
        return p_dd, None
    except Exception:
        return p_dd, None


def _compute_live_pe_drift(
    entry: dict, ma: dict, live_fy_result: dict | None = None,
    reporting_ccy_cache: dict | None = None, fx_cache: dict | None = None,
) -> dict:
    """Compute live FwdPE — preferring fresh yfinance EPS over price-drift heuristic.

    Primary path (v1.6): live_fpe_real = price_now / yfinance FY EPS estimate
      Captures both price drift AND analyst EPS revisions since DD. Auto-matches
      the right FY row by implied EPS (DD writers use FY+1 vs FY+2 differently).

    Fallback path (v1.3): live_fpe_heur = fpe_fy2 × (price_now / price_at_dd)
      Assumes EPS unchanged since DD. Used when yfinance has no earnings_estimate
      or the match is off (BESI etc).

    v1.7: accepts optional pre-fetched `live_fy_result` to avoid duplicate
    yfinance calls when enrich_ticker also needs eps_0y_raw / eps_1y_raw.
    If not provided, calls _fetch_live_fy_eps() internally (backward-compat).

    Returns dict with:
      live_fpe_est: live FwdPE (real if matched, heuristic otherwise), None if inputs missing
      pe_drift_pct: % change from DD-time fpe_fy2 (combines price drift + EPS revision when method=eps)
      dd_age_days: days since DD write date
      live_pct_5y_est: heuristic current 5Y FwdPE percentile (60% relative range)
      live_fpe_method: "eps" (real path) | "drift" (heuristic) | None
      eps_revision_pct: % change in FY EPS estimate since DD (only when method=eps)
      yf_fy_label: "0y" | "+1y" — which yfinance row was matched (only when method=eps)
    """
    out = {
        "live_fpe_est": None,
        "pe_drift_pct": None,
        "dd_age_days": None,
        "live_pct_5y_est": None,
        "live_fpe_method": None,
        "eps_revision_pct": None,
        "yf_fy_label": None,
        "split_adj": None,
        "live_fpe_fx": None,
    }
    fpe = entry.get("fpe_fy2")
    p_dd = entry.get("price_at_dd")
    p_now = ma.get("price") if ma else None
    pct_5y = entry.get("pct_5y")
    dd_date = entry.get("dd_date")

    if dd_date:
        try:
            d = datetime.strptime(dd_date, "%Y-%m-%d").date()
            out["dd_age_days"] = (datetime.now().date() - d).days
        except (TypeError, ValueError):
            pass

    if fpe is None or p_dd is None or p_now is None or p_dd <= 0 or fpe <= 0:
        return out

    # 拆股校正：p_dd 為原始價、p_now 為還原價，單位不同會造出假去評價（APH）
    p_dd, out["split_adj"] = _split_adjust_p_dd(
        _yf_ticker_for_ma(entry["ticker"]), p_dd, dd_date)

    # Primary: real EPS path — use pre-fetched result if provided (v1.7 no-dupe)
    real = live_fy_result if live_fy_result is not None else _fetch_live_fy_eps(
        _yf_ticker_for_ma(entry["ticker"]), p_dd, fpe
    )
    if real["eps_now"] is not None and real["eps_now"] > 0:
        eps_px = real["eps_now"]
        # 美國掛牌、財報非美元（TD／BMO 加幣、ASML／SPOT／RACE 歐元、ONON 瑞郎）：
        # yfinance 預估是財報幣別、p_now 是美元，倍數差一個匯率。只在 yfinance 對
        # Excel（美元）同財年的比值貼近市場匯率（±10%）時換算——TSM 的 yfinance
        # 已是每 ADR 美元、VALE 比值不像匯率，都不動；歐洲掛牌（.PA/.AS）價格本就是歐元。
        yf_t = _yf_ticker_for_ma(entry["ticker"])
        xl = real.get("eps_0y_raw") if real.get("yf_fy_label") == "0y" else real.get("eps_1y_raw")
        if ("." not in yf_t and real.get("eps_source") == "xlsx" and xl and xl > 0
                and reporting_ccy_cache is not None and fx_cache is not None):
            ccy = get_reporting_currency(entry["ticker"], yf_t, reporting_ccy_cache)
            if ccy and ccy != "USD":
                fx = get_fx_rate(ccy, datetime.now().strftime("%Y-%m-%d"), fx_cache)
                if fx and fx > 0 and abs(eps_px / xl / fx - 1) <= 0.10:
                    eps_px = eps_px / fx
                    out["live_fpe_fx"] = round(fx, 4)
        out["live_fpe_est"] = round(p_now / eps_px, 2)
        out["pe_drift_pct"] = round((out["live_fpe_est"] / fpe - 1) * 100, 1)
        out["live_fpe_method"] = "eps"
        out["eps_revision_pct"] = real["eps_revision_pct"]
        out["yf_fy_label"] = real["yf_fy_label"]
    else:
        # Fallback: price-drift heuristic
        drift_factor = p_now / p_dd
        out["live_fpe_est"] = round(fpe * drift_factor, 2)
        out["pe_drift_pct"] = round((drift_factor - 1) * 100, 1)
        out["live_fpe_method"] = "drift"

    # Heuristic live pct_5y: assume the 5Y FwdPE range has relative width ~60%
    # centered on fpe_dd, so [low, high] = [fpe·(1−0.6·pct/100), fpe·(1+0.6·(1−pct/100))].
    # Then live_pct_5y = (live_fpe − low) / (high − low) × 100, clamped [0, 100].
    # Caveat: cyclicals / high-growth stocks have much wider ranges.
    if pct_5y is not None and 0 <= pct_5y <= 100:
        REL_WIDTH = 0.6
        low = fpe * (1 - REL_WIDTH * pct_5y / 100)
        high = fpe * (1 + REL_WIDTH * (100 - pct_5y) / 100)
        if high > low:
            live_pct = (out["live_fpe_est"] - low) / (high - low) * 100
            out["live_pct_5y_est"] = round(max(0, min(100, live_pct)), 1)
    return out


# ---------------------------------------------------------------------------
# EPS 2Y CAGR live compute helpers (v1.7 — EPS revision momentum)
# ---------------------------------------------------------------------------

def _compute_live_eps_cagr(entry: dict, live_fy_result: dict) -> dict:
    """Compute live 2Y EPS CAGR from yfinance earnings_estimate.

    v1.7.2 fix: prior trailingEps-based formula mixed GAAP TTM (denominator)
    with non-GAAP forward estimate (numerator) for high-SBC SaaS names,
    inflating CAGR 5-10× (DDOG observed at 170% vs DD 17.8%). Now prefers
    0y.yearAgoEps — the last FY actual on the same accounting basis as the
    analysts' forward estimate — and falls back to trailingEps only when
    yearAgoEps is missing.

    Formula:
      base = eps_year_ago (preferred) or trailing_eps (fallback)
      cagr = ((eps_+1y / base) ** 0.5 - 1) * 100

    v1.8.2 fix: for Excel-covered ADRs whose ADR currency differs from yfinance
    financialCurrency (TSM USD vs TWD, ASML/SPOT USD vs EUR, ONON USD vs CHF),
    dividing Excel FY+1 (USD) by yfinance yearAgoEps (foreign currency) gives
    FX-ratio nonsense (TSM observed −39.8% vs Excel forward CAGR +25%). When
    `currency_mismatch_xlsx_yf` flag is set upstream, switch to Excel's own
    `cagr_fy1_fy3_pct` (FY+1 → FY+3 forward 2Y CAGR — currency-safe).

    Writes:
      eps2y_live:         live 2Y EPS CAGR % (None on failure)
      eps2y_live_method:  "yearago" (yearAgoEps + +1y, same-basis, preferred)
                          | "xlsx_forward" (Excel FY+1→FY+3 — ADR currency-mismatch path)
                          | "trailing" (trailingEps + +1y, GAAP/non-GAAP risk)
                          | "missing"
    """
    eps_1y = live_fy_result.get("eps_1y_raw")
    year_ago = live_fy_result.get("eps_year_ago")
    trailing = live_fy_result.get("trailing_eps")
    currency_mismatch = live_fy_result.get("currency_mismatch_xlsx_yf", False)
    xlsx_forward_cagr = live_fy_result.get("cagr_fy1_fy3_pct")

    # v1.8.2: ADR currency-mismatch path — use Excel's own forward CAGR
    if currency_mismatch and xlsx_forward_cagr is not None:
        return {
            "eps2y_live": round(float(xlsx_forward_cagr), 2),
            "eps2y_live_method": "xlsx_forward",
        }

    if eps_1y is not None and year_ago is not None and year_ago > 0 and eps_1y > 0:
        cagr = ((eps_1y / year_ago) ** 0.5 - 1) * 100
        return {
            "eps2y_live": round(cagr, 2),
            "eps2y_live_method": "yearago",
        }
    if eps_1y is not None and trailing is not None and trailing > 0 and eps_1y > 0:
        cagr = ((eps_1y / trailing) ** 0.5 - 1) * 100
        return {
            "eps2y_live": round(cagr, 2),
            "eps2y_live_method": "trailing",
        }
    # v1.8.4: last-resort — Excel covers the ticker but yfinance returned no
    # earnings_estimate / info (e.g., LVMH ticker not in yfinance; LVMUY would
    # be). With no yearAgoEps available we can't compute the anchored CAGR,
    # but Excel's own forward CAGR is still currency-safe and usable.
    if xlsx_forward_cagr is not None:
        return {
            "eps2y_live": round(float(xlsx_forward_cagr), 2),
            "eps2y_live_method": "xlsx_forward",
        }
    return {
        "eps2y_live": None,
        "eps2y_live_method": "missing",
    }


# Module-level cache: avoid re-reading snapshot file on every per-ticker call.
_PREV_MONTH_SNAPSHOT_CACHE: dict = {}
_PREV_MONTH_SNAPSHOT_LOADED: bool = False


def _load_prev_month_snapshot() -> dict:
    """Load the previous EPS snapshot used as baseline for revision computation.

    Lookup order:
      1. Intra-month dated baseline within current Excel's month:
         eps-estimates-snapshots/{YYYY-MM}-DD.json with DD < current Excel date.
         Picks the most recent one — supports multiple intra-month refreshes
         (e.g. 5/20 Excel then 5/25 Excel: 5/25 build compares vs 5/20).
      2. Existing month-back fallback: 1 then 2 months back from wall clock,
         {YYYY-MM}.json (canonical month-end snapshot).
    Returns the full snapshot dict (with "tickers" key), or {} if not found.
    Cached at module level so subsequent per-ticker calls don't re-read disk.
    """
    global _PREV_MONTH_SNAPSHOT_CACHE, _PREV_MONTH_SNAPSHOT_LOADED
    if _PREV_MONTH_SNAPSHOT_LOADED:
        return _PREV_MONTH_SNAPSHOT_CACHE

    _PREV_MONTH_SNAPSHOT_LOADED = True
    snapshot_dir = _snapshot_dir()

    # Step 1: intra-month dated baseline. Derive current Excel snapshot date
    # from data/eps-estimates/ filename (DD_universe_EPS_estimates_YYYYMMDD.xlsx).
    try:
        latest_xlsx = _find_latest_excel_for_mode()
    except Exception:
        latest_xlsx = None
    if latest_xlsx is not None:
        import re
        m = re.search(r"_(\d{4})(\d{2})(\d{2})\.xlsx$", latest_xlsx.name)
        if m:
            cy, cm, cd = m.group(1), m.group(2), m.group(3)
            current_date_iso = f"{cy}-{cm}-{cd}"
            current_month = f"{cy}-{cm}"
            # Find dated baselines in the same month, strictly older
            dated_re = re.compile(rf"^{current_month}-(\d{{2}})\.json$")
            candidates = []
            if snapshot_dir.exists():
                for p in snapshot_dir.iterdir():
                    mm = dated_re.match(p.name)
                    if mm and mm.group(1) < cd:
                        candidates.append(p)
            if candidates:
                pick = sorted(candidates, key=lambda p: p.name)[-1]
                try:
                    data = json.loads(pick.read_text(encoding="utf-8"))
                    _PREV_MONTH_SNAPSHOT_CACHE = data
                    print(f"  EPS baseline: intra-month {pick.name} "
                          f"(current Excel {current_date_iso})", file=sys.stderr)
                    return _PREV_MONTH_SNAPSHOT_CACHE
                except Exception as exc:
                    print(f"  WARN: failed to load intra-month baseline {pick}: {exc}",
                          file=sys.stderr)

    # Step 2: existing month-back fallback
    now = datetime.now(timezone(timedelta(hours=8)))  # Taipei TZ
    for months_back in (1, 2):
        # Compute YYYY-MM for (now - N months)
        m = now.month - months_back
        y = now.year
        while m <= 0:
            m += 12
            y -= 1
        candidate = snapshot_dir / f"{y:04d}-{m:02d}.json"
        if candidate.exists():
            try:
                data = json.loads(candidate.read_text(encoding="utf-8"))
                _PREV_MONTH_SNAPSHOT_CACHE = data
                return _PREV_MONTH_SNAPSHOT_CACHE
            except Exception as exc:
                print(f"  WARN: failed to load EPS snapshot {candidate}: {exc}", file=sys.stderr)

    _PREV_MONTH_SNAPSHOT_CACHE = {}
    return _PREV_MONTH_SNAPSHOT_CACHE


# Module-level cache for the v4 席位引擎 3-month revision baseline (see
# _load_eps_rev_3m_baseline()) — same pattern as _PREV_MONTH_SNAPSHOT_CACHE.
_EPS_REV_3M_BASELINE_CACHE: dict = {}
_EPS_REV_3M_BASELINE_LOADED: bool = False


def _load_eps_rev_3m_baseline() -> dict:
    """v4 席位引擎 (2026-09-17): load the canonical monthly EPS snapshot closest
    to 90 days before the current Excel snapshot date — baseline for
    `eps_rev_3m_pct` (own_score v4 revision percentile input, see
    knowledge/rule_ledger.md v4 席位引擎列). Only considers canonical
    month-end snapshots (`{YYYY-MM}.json`), not intra-month dated refreshes
    (`{YYYY-MM}-DD.json`) — a "3-month-ago roster", not "last refresh before
    today". Cached at module level, same pattern as _load_prev_month_snapshot().
    Returns the full snapshot dict (with "tickers" key), or {} if none found.
    """
    global _EPS_REV_3M_BASELINE_CACHE, _EPS_REV_3M_BASELINE_LOADED
    if _EPS_REV_3M_BASELINE_LOADED:
        return _EPS_REV_3M_BASELINE_CACHE
    _EPS_REV_3M_BASELINE_LOADED = True
    snapshot_dir = _snapshot_dir()

    import re

    try:
        latest_xlsx = _find_latest_excel_for_mode()
    except Exception:
        latest_xlsx = None
    current_date = None
    if latest_xlsx is not None:
        m = re.search(r"_(\d{4})(\d{2})(\d{2})\.xlsx$", latest_xlsx.name)
        if m:
            try:
                current_date = datetime(int(m.group(1)), int(m.group(2)), int(m.group(3))).date()
            except ValueError:
                current_date = None
    if current_date is None:
        current_date = datetime.now(timezone(timedelta(hours=8))).date()
    target = current_date - timedelta(days=90)

    canonical_re = re.compile(r"^(\d{4})-(\d{2})\.json$")
    best_path, best_diff, best_data = None, None, None
    if snapshot_dir.exists():
        for p in snapshot_dir.iterdir():
            if not canonical_re.match(p.name):
                continue
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                continue
            sd = data.get("snapshot_date")
            if not sd:
                continue
            try:
                sd_date = datetime.strptime(sd, "%Y-%m-%d").date()
            except ValueError:
                continue
            # 2026-09-17 (v5 smallcap pool first-baseline fix, found during
            # verification): a snapshot must actually be a PAST roster to mean
            # anything as a "3-months-ago" comparison point — without this
            # guard, a brand-new pool's first-ever snapshot (written the same
            # day as its first build, per this task's Step 6 instruction) is
            # the only file that exists, so "closest to target" picks it
            # regardless of how far it actually is from `target`, comparing
            # today's data against itself and silently producing a fake 0.0%
            # revision for every ticker instead of the correct "no baseline
            # yet" None. Every existing multi-month pool (the main dd universe)
            # is unaffected — its real historical snapshots are always closer
            # to `target` than today's own date, so this guard is a no-op there.
            if sd_date >= current_date:
                continue
            diff = abs((sd_date - target).days)
            if best_diff is None or diff < best_diff:
                best_diff, best_path, best_data = diff, p, data

    if best_path is not None:
        _EPS_REV_3M_BASELINE_CACHE = best_data
        print(f"  EPS 3m-revision baseline: {best_path.name} "
              f"(snapshot {best_data.get('snapshot_date')}, target ~{target.isoformat()})",
              file=sys.stderr)
    return _EPS_REV_3M_BASELINE_CACHE


# ---------------------------------------------------------------------------
# 財報錨定上修 (2026-09-17，見 knowledge/rule_ledger.md「上修改為財報後錨定」列)
# ---------------------------------------------------------------------------
# WHY: eps_rev_3m_pct above anchors on a fixed ~90-CALENDAR-day-back baseline
# — unfair across reporting calendars, since an early-July reporter's post-
# earnings upgrade ages out of that window a month later for purely calendar
# reasons, while a name that hasn't reported yet this cycle sits near zero.
# Fix: anchor each ticker's revision baseline to ITS OWN most recent earnings
# date instead of a universe-wide calendar offset. eps_rev_3m_pct itself is
# untouched (still displayed/used elsewhere); this adds a parallel
# eps_rev_since_earnings_pct field (see enrich_ticker's call site) that the
# seat engine (scripts/engine/grp.py) now prefers, falling back to
# eps_rev_3m_pct when the earnings anchor can't be resolved.

EARNINGS_CALENDAR_CACHE_PATH = ROOT / "data" / "earnings_calendar_cache.json"
# Refresh cadence: short enough to pick up a ticker that JUST reported (so
# last_earnings_date flips promptly and the new baseline kicks in), long
# enough that a full-universe daily rebuild doesn't re-hit yfinance for every
# ticker on every run. No existing cache in data/ covers the full DD-screener
# universe with both last/next earnings dates (data/flowmap_earnings_cache.json
# is next-only and scoped to the S&P-100-by-market-cap subset — misses ASML/
# TER/JBL/CLS/CAH/DELL/STX etc.), so this is a new persistent cache, same
# load/save/thread-lock pattern as eps_fx_normalize.py's reporting-currency
# cache (get_reporting_currency()).
EARNINGS_CALENDAR_CACHE_MAX_AGE_DAYS = 3
_earnings_calendar_lock = threading.Lock()


def load_earnings_calendar_cache(path: Path | None = None) -> dict:
    p = path or EARNINGS_CALENDAR_CACHE_PATH
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_earnings_calendar_cache(cache: dict, path: Path | None = None) -> None:
    p = path or EARNINGS_CALENDAR_CACHE_PATH
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cache, ensure_ascii=False, indent=2, sort_keys=True),
                 encoding="utf-8")


def get_earnings_calendar(dd_ticker: str, yf_ticker: str, cache: dict) -> dict:
    """Per-ticker {last_earnings_date, next_earnings_date, past_earnings_dates}
    (YYYY-MM-DD strings; past_earnings_dates is a sorted list of every reported
    row in the fetched window; None/empty when unknown/not yet resolved).

    Same yfinance get_earnings_dates() pattern already used elsewhere in this
    repo (build_momentum5.py's report_date fetch, dd_numbers_extra.py's
    compute_price_and_earnings_recency()): the most recent PAST row with a
    non-null "Reported EPS" is last_earnings_date; the nearest FUTURE row
    (estimated, "Reported EPS" still null) is next_earnings_date — one call
    gets both instead of two separate lookups.

    Thread-safe (enrich_ticker runs inside a ThreadPoolExecutor) via the
    module-level lock, mutates `cache` in place, persisted to disk once by
    the caller after the enrichment loop (save_earnings_calendar_cache()) —
    same convention as reporting_ccy_cache/fx_cache. Never raises: any
    yfinance failure returns the previously cached value (possibly all-None
    on first ever fetch) rather than aborting the build.
    """
    today = datetime.now(timezone(timedelta(hours=8))).date()
    with _earnings_calendar_lock:
        hit = dict(cache.get(dd_ticker) or {})
    def _from(h):
        return {"last_earnings_date": h.get("last_earnings_date"),
                "next_earnings_date": h.get("next_earnings_date"),
                "past_earnings_dates": h.get("past_earnings_dates"),
                "last_earnings_time": h.get("last_earnings_time")}

    # 2026-10-08: entries without past_earnings_dates predate the fiscal-year
    # rollover fix (eps_fy_shift.py) -> treated as stale, refetched once.
    # 2026-10-21: entries without last_earnings_time (BMO/AMC) predate the post-earnings
    # tracking section -> refetched once.
    if hit.get("checked") and "past_earnings_dates" in hit and "last_earnings_time" in hit:
        try:
            checked = datetime.strptime(hit["checked"], "%Y-%m-%d").date()
            if (today - checked).days < EARNINGS_CALENDAR_CACHE_MAX_AGE_DAYS:
                return _from(hit)
        except ValueError:
            pass
    last_ed = next_ed = None
    last_time = None
    past_dates: list[str] = []
    try:
        ed = yf.Ticker(yf_ticker).get_earnings_dates(limit=12)
        if ed is not None and not ed.empty:
            idx = ed.index
            if getattr(idx, "tz", None) is not None:
                idx = idx.tz_localize(None)
            today_ts = pd.Timestamp(today)
            if "Reported EPS" in ed.columns:
                reported_mask = ed["Reported EPS"].notna().to_numpy()
            else:
                reported_mask = np.zeros(len(ed), dtype=bool)
            past = idx[(idx <= today_ts) & reported_mask]
            if len(past):
                last_ed = past.max().date().isoformat()
                past_dates = sorted({ts.date().isoformat() for ts in past})
                # 2026-10-21: 盤前／盤後（同 build_earnings_reaction.classify：16:00 以後算盤後；
                # 00:00 視為只知日期，不判斷）。index 已去掉時區，時間是交易所當地時間。
                _lt = past.max()
                if not (_lt.hour == 0 and _lt.minute == 0):
                    last_time = "AMC" if _lt.hour + _lt.minute / 60 >= 16 else "BMO"
            future = idx[idx > today_ts]
            if len(future):
                next_ed = future.min().date().isoformat()
    except Exception:
        # Never abort the build — fall back to whatever was cached before
        # (None the first time a ticker is ever seen).
        return _from(hit)
    with _earnings_calendar_lock:
        cache[dd_ticker] = {"last_earnings_date": last_ed, "next_earnings_date": next_ed,
                             "past_earnings_dates": past_dates,
                             "last_earnings_time": last_time,
                             "checked": today.isoformat()}
    return _from(cache[dd_ticker])


# Module-level cache: every canonical month-end EPS snapshot on disk, for
# pick_strictly_before_baseline() below — distinct from
# _load_eps_rev_3m_baseline() (single snapshot closest to a 90-day-back
# target) and _load_eps_fy1_baselines() (fixed 3-month list): the earnings
# anchor needs ALL canonical months available so the picker can choose per-
# ticker against THAT ticker's own last_earnings_date, not one shared target.
_ALL_MONTHLY_SNAPSHOTS_CACHE: dict | None = None


def _load_all_monthly_snapshots() -> dict:
    """Load every canonical month-end snapshot ({YYYY-MM}.json — NOT the
    intra-month {YYYY-MM}-DD.json dated refreshes, same canonical-only
    convention as _load_eps_rev_3m_baseline()/_load_eps_fy1_baselines())
    under docs/dd-screener/eps-estimates-snapshots/, keyed by month string.
    Cached at module level, same pattern as this file's other _load_*
    snapshot loaders."""
    global _ALL_MONTHLY_SNAPSHOTS_CACHE
    if _ALL_MONTHLY_SNAPSHOTS_CACHE is not None:
        return _ALL_MONTHLY_SNAPSHOTS_CACHE
    import re
    snapshot_dir = _snapshot_dir()
    canonical_re = re.compile(r"^(\d{4}-\d{2})\.json$")
    out: dict = {}
    if snapshot_dir.exists():
        for p in snapshot_dir.iterdir():
            m = canonical_re.match(p.name)
            if not m:
                continue
            try:
                out[m.group(1)] = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
    _ALL_MONTHLY_SNAPSHOTS_CACHE = out
    return out


_ALL_DAILY_SNAPSHOTS_CACHE: dict | None = None


def _load_all_daily_snapshots() -> dict:
    """2026-10-21: every daily EPS snapshot (data/eps-estimates/daily/{dd,smallcap,tw}/YYYY-MM-DD.json,
    written by koyfin_refresh_all.py; see eps_daily.py) keyed by date. Kept outside the monthly
    snapshot dir so the 1m / 3m / monthly loaders above never see them, and outside docs/ so
    they are not published. Cached at module level like the other snapshot loaders."""
    global _ALL_DAILY_SNAPSHOTS_CACHE
    if _ALL_DAILY_SNAPSHOTS_CACHE is None:
        group = "tw" if UNIVERSE_MODE == "tw" else ("smallcap" if UNIVERSE_MODE == "smallcap" else "dd")
        _ALL_DAILY_SNAPSHOTS_CACHE = eps_daily.load_daily_snapshots(eps_daily.daily_dir(group))
    return _ALL_DAILY_SNAPSHOTS_CACHE


def pick_strictly_before_baseline(snapshots: dict, target_date: str | None) -> dict | None:
    """Pure function (2026-09-17 財報錨定上修): among `snapshots` (any mapping
    of key -> snapshot dict, each expected to carry a `snapshot_date`
    "YYYY-MM-DD" string, possibly with a trailing descriptive suffix like
    "2026-05-26 (incremental updates over 2026-05-25 base)" — only the first
    10 chars are parsed), return the snapshot dict whose snapshot_date is the
    LATEST one STRICTLY BEFORE `target_date` (also "YYYY-MM-DD").

    This is the earnings-anchor rule: `target_date` is a ticker's own
    last_earnings_date, and the baseline we want is "what consensus looked
    like right before this ticker actually reported" — never a snapshot
    taken ON OR AFTER the earnings date itself (that could already contain
    the post-earnings revision being measured).

    Returns None when `target_date` is falsy/unparseable, or no snapshot
    qualifies (e.g. the ticker hasn't reported yet this cycle, or every
    available snapshot postdates the earnings date) — callers use None to
    trigger the calendar-3m fallback (see _compute_eps_rev_since_earnings()).
    """
    if not target_date:
        return None
    try:
        target = datetime.strptime(target_date[:10], "%Y-%m-%d").date()
    except ValueError:
        return None
    best_date, best_snap = None, None
    for snap in snapshots.values():
        sd = (snap or {}).get("snapshot_date")
        if not sd:
            continue
        try:
            sd_date = datetime.strptime(sd[:10], "%Y-%m-%d").date()
        except ValueError:
            continue
        if sd_date < target and (best_date is None or sd_date > best_date):
            best_date, best_snap = sd_date, snap
    return best_snap


def _compute_eps_revision(entry: dict, eps2y_live: float | None, prev_snapshot: dict) -> dict:
    """Compute EPS revision momentum vs last month's snapshot.

    revision_dir:
      "新增"  — ticker not in last month's snapshot (new to universe or snapshot missing)
      "持平"  — |revision_pp| < 0.5pp
      "上修"  — revision_pp > 0
      "下修"  — revision_pp < 0

    Writes:
      eps2y_prev_month:      last month's eps_cagr_2y value (float or None)
      eps2y_prev_month_date: month key string e.g. "2026-05" (or None)
      eps2y_revision_pp:     eps2y_live - eps2y_prev_month (float or None)
      eps2y_revision_dir:    "新增" | "持平" | "上修" | "下修" | None
    """
    ticker = entry.get("ticker")
    out = {
        "eps2y_prev_month": None,
        "eps2y_prev_month_date": None,
        "eps2y_revision_pp": None,
        "eps2y_revision_dir": None,
    }

    if eps2y_live is None:
        # Can't compute revision without live value
        return out

    if not prev_snapshot:
        # No snapshot at all — can't classify
        return out

    for_month = prev_snapshot.get("for_month")
    prev_tickers = prev_snapshot.get("tickers") or {}
    prev_row = prev_tickers.get(ticker)

    if prev_row is None:
        out["eps2y_revision_dir"] = "新增"
        out["eps2y_prev_month_date"] = for_month
        return out

    prev_cagr = prev_row.get("eps_cagr_2y")
    out["eps2y_prev_month_date"] = for_month

    if prev_cagr is None:
        out["eps2y_revision_dir"] = "新增"
        return out

    out["eps2y_prev_month"] = prev_cagr
    pp = eps2y_live - prev_cagr
    out["eps2y_revision_pp"] = round(pp, 2)

    if abs(pp) < 0.5:
        out["eps2y_revision_dir"] = "持平"
    elif pp > 0:
        out["eps2y_revision_dir"] = "上修"
    else:
        out["eps2y_revision_dir"] = "下修"

    return out


def _compute_live_peg(ticker: str, ma: dict | None, live_fy_result: dict | None,
                      fx_cache: dict | None = None, fx_date: str | None = None,
                      fx_for=None) -> dict:
    """全站統一 PEG（2026-10-21，持有人指示「PEG 口徑統一處理」）。

    fpe_next ＝ 現價（ma.price）÷ 明年預估 EPS（eps_fy_next）；
    live_peg ＝ fpe_next ÷ eps_fy1_fy3_cagr_pct（Koyfin 今年到後年的年化成長）。
    不分有沒有 DD、不分主名單／小型股／台股；算不出來就是 None，不退回 QGM／yfinance
    的 PEG，也不再用 live_fpe_est 或 eps2y_live。幣別換算規則見 peg_unified.py。

    Writes: live_peg, fpe_next。
    """
    lfy = live_fy_result or {}
    p_ccy = price_currency(ticker)
    e_ccy = lfy.get("eps_display_currency", "USD")
    fx = None
    if p_ccy and p_ccy != "USD" and (e_ccy or "USD").upper() == "USD":
        try:
            if fx_for is not None:
                fx = fx_for(p_ccy)
            elif fx_cache is not None:
                fx = get_fx_rate(p_ccy, fx_date or datetime.now().strftime("%Y-%m-%d"), fx_cache)
        except Exception:
            fx = None
    return compute_peg_unified(
        ticker, (ma or {}).get("price"), lfy.get("eps_1y_raw"), lfy.get("cagr_fy1_fy3_pct"),
        eps_ccy=e_ccy, fx_per_usd=fx, eps_reliable=(lfy.get("eps_source") == "xlsx"))


def _compute_live_ev5y(entry: dict, ma: dict) -> dict:
    """Heuristic live 5Y IRR, adjusting for price drift since DD.

    Formula (heuristic — terminal value assumed unchanged):
      live_ev5y = ((1 + ev5y_pct/100) * (price_at_dd / price_now) ** (1/5) - 1) * 100

    This approximates: if price rose but terminal value (EV at year 5) stayed
    the same, the annualized IRR from current price is lower.

    Writes:
      live_ev5y_pct:    adjusted 5Y annualized IRR % (None if inputs missing)
      live_ev5y_method: "heur" (always; indicates heuristic, not re-modelled)
    """
    ev5y = entry.get("ev5y_pct")
    p_dd = entry.get("price_at_dd")
    p_now = ma.get("price") if ma else None

    if ev5y is not None and p_dd and p_now and p_dd > 0 and p_now > 0:
        adj = ((1 + ev5y / 100) * (p_dd / p_now) ** 0.2 - 1) * 100
        return {
            "live_ev5y_pct": round(adj, 2),
            "live_ev5y_method": "heur",
        }
    return {
        "live_ev5y_pct": None,
        "live_ev5y_method": None,
    }


def compute_asym_flag(row: dict) -> str | None:
    """正不對稱三級標記（◆ 好球帶／★★／★）— 純下游機械描述器，非裁決。

    單一權威實作。全部從既有欄位機械算，現價重算值優先：
      ar_live         — 現價重算的不對稱比（§11.5 asymmetry ratio at today's price）
      live_ev5y_pct   — 現價重算的 5Y 年化 IRR %（本檔已是年化，非累積 EV；
                        源自 _ev5y_for→compute_dca_irr 已年化，再經 _compute_live_ev5y
                        依股價漂移重新年化，值域 13-18 即年化 IRR，直接用）
      trap / moat_trend / dca_verdict / dd_age_days — dd-meta 決策層欄位

    三級門檻（PREREG 凍結至 2026-10；見 knowledge/rule_ledger.md）：
      ◆（好球帶·重壓複審候選）: ar_live≥9 且 liveIRR≥13 且 trap=🟢
                                 且 moat_trend≠↓ 且 dca_verdict=進場 且報告齡≤90 天
      ★★（乾淨不對稱）        : ar_live≥6 且 liveIRR≥12 且 trap=🟢 且 moat_trend≠↓
      ★（不對稱但陷阱疑慮未決）: ar_live≥4 且 liveIRR≥10 且 trap≠🔴 且 moat_trend≠↓

    取最高符合級。判定欄位（ar_live/liveIRR/trap/moat_trend）缺任一 → 無標記（None）。
    描述器非加倉指令：只描述現價下的不對稱狀態，不下買賣單。
    """
    ar = row.get("ar_live")
    irr = row.get("live_ev5y_pct")
    trap = row.get("trap")
    moat_trend = row.get("moat_trend")
    # 判定欄位缺任一 → 無標記
    if ar is None or irr is None or trap is None or moat_trend is None:
        return None
    if moat_trend == "↓":
        return None
    verdict = row.get("dca_verdict")
    age = row.get("dd_age_days")
    # ◆ 好球帶（最嚴）
    if (ar >= 9 and irr >= 13 and trap == "🟢"
            and verdict == "進場"
            and age is not None and age <= 90):
        return "◆"
    # ★★ 乾淨不對稱
    if ar >= 6 and irr >= 12 and trap == "🟢":
        return "★★"
    # ★ 不對稱但陷阱疑慮未決
    if ar >= 4 and irr >= 10 and trap != "🔴":
        return "★"
    return None


def _compute_fy_eps_revision(ticker: str, yf_ticker: str, eps_curr: float | None,
                              eps_next: float | None, eps_fy3: float | None,
                              prev_snapshot: dict, current_snapshot_date: str | None,
                              reporting_ccy_cache: dict, fx_cache: dict,
                              last_fye: str | None = None,
                              last_earnings_date: str | None = None,
                              past_earnings_dates: list | None = None,
                              current_source: str | None = None) -> dict:
    """Compute period-over-period FY1 / FY2 / FY3 EPS revision % vs prev snapshot.

    2026-09-17: two fixes on top of the plain (eps_curr/prev_curr - 1) ratio:

      1. ADR ratio — baseline snapshots (docs/dd-screener/eps-estimates-
         snapshots/*.json, written by snapshot_eps_estimates.py) always store
         raw Koyfin ordinary-share EPS, never ADR-adjusted, whereas `eps_curr`
         /`eps_next`/`eps_fy3` here already went through apply_adr_ratio() at
         the call site (build_dd_screener.py's excel_record). Re-apply the
         same ratio to the baseline row so e.g. TSM's 3.40/4.49/5.70 baseline
         is compared against its own ADR basis (17.0/22.45/28.5), not against
         the current ADR-adjusted value (which made TSM show a fake +397%).
      2. FX normalization — both snapshots' EPS are USD-converted by Koyfin at
         each export's own FX rate, so a non-USD reporter (ASML/EUR,
         2330.TW/TWD, RACE/EUR, ...) shows a fake revision whenever the FX
         rate moved between the two dates. Compare in the reporting currency
         instead (see eps_fx_normalize.py); falls back to the raw USD ratio
         (flagged via eps_revision_fx_normalized=False) when the reporting
         currency or either day's FX rate can't be resolved.

    Returns dict with eps_fy_curr_revision_pct, eps_fy_next_revision_pct,
    eps_fy3_revision_pct, eps_revision_baseline_date, eps_revision_currency,
    eps_revision_fx_normalized. Revision % values are None when previous
    snapshot is missing or ticker wasn't in prior snapshot (new addition).

    2026-10-08 fiscal-year rollover fix (see eps_fy_shift.py): after a company
    files its annual report Koyfin rolls FY1 forward one year, so comparing
    FY1-vs-FY1 across a rollover reports a fake revision. When fy_shift()
    says the rollover fell between the baseline and the current export
    (`last_fye` + `last_earnings_date` decide, by date), current FY1 is
    compared against baseline FY2, FY2 against baseline FY3, and FY3 gets no
    baseline (None). Also returns eps_revision_fy_shift (0/1) and
    eps_revision_fy_shift_status (shifted | shifted_numbers_disagree |
    no_shift | ambiguous | unknown).
    """
    out = {
        "eps_fy_curr_revision_pct": None,
        "eps_fy_next_revision_pct": None,
        "eps_fy3_revision_pct": None,
        "eps_revision_baseline_date": None,
        "eps_revision_currency": None,
        "eps_revision_fx_normalized": None,
        "eps_revision_fy_shift": 0,
        "eps_revision_fy_shift_status": None,
    }
    if not prev_snapshot:
        return out
    prev_tickers = prev_snapshot.get("tickers") or {}
    prev_row = prev_tickers.get(ticker)
    baseline_date = prev_snapshot.get("snapshot_date") or prev_snapshot.get("for_month")
    out["eps_revision_baseline_date"] = baseline_date
    if prev_row is None:
        return out
    prev_curr_raw = prev_row.get("eps_fy_curr") or prev_row.get("eps_0y")
    prev_next_raw = prev_row.get("eps_fy_next") or prev_row.get("eps_1y")
    prev_fy3_raw = prev_row.get("eps_fy3")
    # Fix 1: ADR-adjust the baseline the same way the current side already was.
    _prev_adr = apply_adr_ratio(ticker, {"fy1": prev_curr_raw, "fy2": prev_next_raw,
                                          "fy3": prev_fy3_raw})
    prev_curr = _prev_adr.get("fy1")
    prev_next = _prev_adr.get("fy2")
    prev_fy3 = _prev_adr.get("fy3")

    # Fix 3 (2026-10-08): fiscal-year rollover between baseline and now.
    # Source-aware: yfinance snapshots roll at FYE, Koyfin after the annual report.
    shift, shift_status = fy_shift(last_fye, last_earnings_date, baseline_date,
                                   current_snapshot_date, past_earnings_dates,
                                   baseline_source=prev_row.get("source"),
                                   current_source=current_source)
    if shift == 1:
        if not check_numbers_agree(eps_curr, prev_curr, prev_next):
            shift_status = shift_status.replace("shifted", "shifted_numbers_disagree", 1)
            print(f"  [fy-shift] {ticker}: date rule says FY rolled (fye={last_fye}, "
                  f"report={last_earnings_date}, baseline={baseline_date}) but numbers disagree "
                  f"(cur FY1 {eps_curr} closer to base FY1 {prev_curr} than FY2 {prev_next})")
        prev_curr, prev_next, prev_fy3 = prev_next, prev_fy3, None
    elif shift == -1:
        # Baseline already rolled, current not: cur FY2 vs base FY1, cur FY3 vs base FY2,
        # cur FY1 has no baseline.
        if not check_numbers_agree(eps_next, prev_next, prev_curr):
            shift_status = shift_status.replace("shifted", "shifted_numbers_disagree", 1)
            print(f"  [fy-shift] {ticker}: date rule says baseline FY rolled ahead of current "
                  f"(fye={last_fye}, baseline={baseline_date}) but numbers disagree "
                  f"(cur FY2 {eps_next} closer to base FY2 {prev_next} than FY1 {prev_curr})")
        prev_curr, prev_next, prev_fy3 = None, prev_curr, prev_next
    out["eps_revision_fy_shift"] = shift
    out["eps_revision_fy_shift_status"] = shift_status

    # Fix 2: FX-normalize to the reporting currency. Resolved once per ticker
    # (same currency/dates for all three FY buckets).
    currency = get_reporting_currency(ticker, yf_ticker, reporting_ccy_cache)
    fx_current = fx_baseline = None
    if currency and currency.upper() != "USD":
        # Prefer the baseline snapshot's own stored rate (fx_local_per_usd,
        # written by snapshot_eps_estimates.py from 2026-09 onward) over a
        # fresh history lookup — deterministic, and the correct "as of that
        # export" rate rather than whatever a later re-derivation would find.
        fx_baseline = (prev_snapshot.get("fx_local_per_usd") or {}).get(currency)
        if fx_baseline is None and baseline_date:
            fx_baseline = get_fx_rate(currency, baseline_date, fx_cache)
        if current_snapshot_date:
            fx_current = get_fx_rate(currency, current_snapshot_date, fx_cache)

    fx_normalized_flags = []
    for cur_val, prev_val, out_key in (
        (eps_curr, prev_curr, "eps_fy_curr_revision_pct"),
        (eps_next, prev_next, "eps_fy_next_revision_pct"),
        (eps_fy3, prev_fy3, "eps_fy3_revision_pct"),
    ):
        if not cur_val or not prev_val or prev_val <= 0:
            continue
        pct, normalized = compute_fx_normalized_revision(
            cur_val, prev_val, currency, fx_current, fx_baseline
        )
        if pct is not None:
            out[out_key] = round(pct, 2)
            fx_normalized_flags.append(normalized)

    out["eps_revision_currency"] = currency
    if fx_normalized_flags:
        out["eps_revision_fx_normalized"] = all(fx_normalized_flags)
    return out


# FY weights for eps_rev_3m_pct — see _compute_eps_rev_3m() (v4 席位引擎, 2026-09-17).
EPS_REV_3M_FY_WEIGHTS = {
    "eps_fy_curr_revision_pct": 0.2,
    "eps_fy_next_revision_pct": 0.3,
    "eps_fy3_revision_pct": 0.5,
}


def _fold_eps_rev_fy_weighted(rev: dict) -> float | None:
    """Fold _compute_fy_eps_revision()'s three per-FY revision %s into a
    single 0.2/0.3/0.5 (FY1/FY2/FY3) weighted number, renormalizing over
    whichever FYs are present (e.g. FY3 missing -> weight over FY1/FY2 only).
    None when none of the three are present.

    Factored out of _compute_eps_rev_3m() (2026-09-17 財報錨定上修) so
    _compute_eps_rev_since_earnings() can reuse the exact same fold without
    duplicating it — only the baseline picker differs between the two.
    """
    parts, weight_sum = [], 0.0
    for key, w in EPS_REV_3M_FY_WEIGHTS.items():
        v = rev.get(key)
        if v is not None:
            parts.append(v * w)
            weight_sum += w
    return round(sum(parts) / weight_sum, 2) if weight_sum > 0 else None


def _fy_triplet(rev: dict) -> list:
    """Per-FY revision %s [FY1, FY2, FY3] from _compute_fy_eps_revision() output
    (private key, consumed and popped by compute_pe_compression())."""
    return [rev.get("eps_fy_curr_revision_pct"), rev.get("eps_fy_next_revision_pct"),
            rev.get("eps_fy3_revision_pct")]


def _compute_eps_rev_3m(ticker: str, yf_ticker: str, eps_curr: float | None,
                         eps_next: float | None, eps_fy3: float | None,
                         baseline_snapshot: dict, current_snapshot_date: str | None,
                         reporting_ccy_cache: dict, fx_cache: dict,
                         last_fye: str | None = None,
                         last_earnings_date: str | None = None,
                         past_earnings_dates: list | None = None,
                         current_source: str | None = None) -> dict:
    """v4 席位引擎 (2026-09-17): FY-weighted (0.2/0.3/0.5) FX-normalized EPS
    revision of the current xlsx vs a ~90-day-back monthly baseline (see
    _load_eps_rev_3m_baseline()) — own_score v4's revision percentile input
    (knowledge/rule_ledger.md v4 席位引擎列). Reuses _compute_fy_eps_revision()
    verbatim (same ADR-adjust + eps_fx_normalize machinery) against the 3m
    baseline instead of the 1-month-back one, then folds the three per-FY
    revision %s into a single weighted number via _fold_eps_rev_fy_weighted().

    Returns eps_rev_3m_pct / eps_rev_3m_baseline_date / eps_rev_3m_fx_normalized.
    All None when the baseline snapshot lacks the ticker (see
    _compute_fy_eps_revision's own prev_row is None short-circuit).
    """
    rev = _compute_fy_eps_revision(
        ticker, yf_ticker, eps_curr, eps_next, eps_fy3, baseline_snapshot,
        current_snapshot_date, reporting_ccy_cache, fx_cache,
        last_fye=last_fye, last_earnings_date=last_earnings_date,
        past_earnings_dates=past_earnings_dates, current_source=current_source,
    )
    return {
        "eps_rev_3m_pct": _fold_eps_rev_fy_weighted(rev),
        "eps_rev_3m_baseline_date": rev.get("eps_revision_baseline_date"),
        "eps_rev_3m_fx_normalized": rev.get("eps_revision_fx_normalized"),
        "eps_rev_3m_fy_shift": rev.get("eps_revision_fy_shift"),
        "eps_rev_3m_fy_shift_status": rev.get("eps_revision_fy_shift_status"),
        "_eps_rev_3m_fy": _fy_triplet(rev),
    }


def _compute_eps_rev_since_earnings(ticker: str, yf_ticker: str, eps_curr: float | None,
                                     eps_next: float | None, eps_fy3: float | None,
                                     last_earnings_date: str | None,
                                     current_snapshot_date: str | None,
                                     reporting_ccy_cache: dict, fx_cache: dict,
                                     eps_rev_3m_result: dict,
                                     monthly_snapshots: dict | None = None,
                                     last_fye: str | None = None,
                                     past_earnings_dates: list | None = None,
                                     current_source: str | None = None,
                                     quarter_anchor_date: str | None = None,
                                     daily_snapshots: dict | None = None,
                                     market: str = "US") -> dict:
    """v4 席位引擎財報錨定上修 (2026-09-17 owner decision — see
    knowledge/rule_ledger.md「上修改為財報後錨定」列 for the calendar-window
    unfairness this fixes): like _compute_eps_rev_3m(), but the baseline
    snapshot is picked by pick_strictly_before_baseline() against THIS
    ticker's own `last_earnings_date`, not a fixed ~90-day-back target shared
    by the whole universe. Reuses _compute_fy_eps_revision() verbatim (same
    ADR-adjust + FX-normalize machinery) and _fold_eps_rev_fy_weighted()
    (same 0.2/0.3/0.5 FY weights) — only the baseline picker differs; no
    duplicated FX/ADR/fold logic.

    Falls back to `eps_rev_3m_result` (the caller's already-computed
    _compute_eps_rev_3m() output for this ticker — not recomputed here) when
    last_earnings_date is unknown, or no canonical monthly snapshot strictly
    predates it (ticker hasn't reported yet this cycle / every snapshot
    postdates the earnings date).

    Returns:
      eps_rev_since_earnings_pct           — the FY-weighted revision % (or
                                              the calendar-3m fallback value)
      eps_rev_since_earnings_baseline_date — snapshot_date actually used
      eps_rev_anchor                       — "earnings" | "earnings_pending" |
                                              "quarter_end" | "calendar_3m"
      eps_rev_since_earnings_anchor_date   — the date the baseline was picked
                                              against (None on calendar_3m)

    財報空窗（2026-10-10 owner decision, rule_ledger「財報空窗」row):
      earnings_pending — the latest Koyfin import (current_snapshot_date) is
        on or before last_earnings_date, so it can't contain this report's
        revisions yet. Measuring against the pre-report snapshot would read
        ~0 and drop the name from the pool for a reason that is only export
        timing. Instead keep the previous report: anchor on the latest
        past_earnings_dates entry strictly before the import date. The first
        import dated after the report switches it back to "earnings".
        Not applied when current_source == "yfinance" (live numbers).
      quarter_end — TW only, set by the caller via `quarter_anchor_date`
        when yfinance has no usable earnings date (see
        tw_quarter_anchor_date()): baseline is the snapshot before the
        quarter's earliest possible report date.
      eps_rev_since_earnings_days          — days between the baseline
                                              snapshot actually used and
                                              TODAY (how stale the anchor is,
                                              regardless of which anchor won)
      eps_rev_since_earnings_baseline      — {"date", "kind"}; kind "daily" (the last daily
                                              snapshot taken before the report, 2026-10-21) or
                                              "monthly" (the monthly picker above; also the
                                              calendar-3m fallback). The daily snapshot is used
                                              when its scraped_at_utc is before the earnings
                                              day's cutoff (10:00 UTC, TW 05:30 UTC) and its
                                              date is within 10 days of the report; anchors
                                              "earnings" / "earnings_pending" only.
      eps_rev_since_earnings_baseline_kind — same as baseline["kind"], flat for readers.

    `monthly_snapshots` is injectable (defaults to _load_all_monthly_
    snapshots(), same convention as compute_eps_fy1_consec_down()'s
    `baselines` param) so tests can supply synthetic snapshots without
    touching disk.
    """
    today = datetime.now(timezone(timedelta(hours=8))).date()
    monthly_snapshots = (monthly_snapshots if monthly_snapshots is not None
                         else _load_all_monthly_snapshots())

    def _days_since(baseline_date):
        if not baseline_date:
            return None
        try:
            return (today - datetime.strptime(baseline_date[:10], "%Y-%m-%d").date()).days
        except ValueError:
            return None

    def _d(s):
        try:
            return datetime.strptime(s[:10], "%Y-%m-%d").date() if s else None
        except ValueError:
            return None

    anchor_date, anchor = last_earnings_date, "earnings"
    cur_d, last_d = _d(current_snapshot_date), _d(last_earnings_date)
    if quarter_anchor_date:
        anchor_date, anchor = quarter_anchor_date, "quarter_end"
    elif current_source != "yfinance" and cur_d and last_d and cur_d <= last_d:
        prior = sorted(d for d in (_d(x) for x in (past_earnings_dates or [])) if d and d < cur_d)
        anchor_date = prior[-1].isoformat() if prior else None
        anchor = "earnings_pending"

    baseline, baseline_kind = None, "monthly"
    if anchor in ("earnings", "earnings_pending"):
        baseline = eps_daily.pick_daily_baseline(
            daily_snapshots if daily_snapshots is not None else _load_all_daily_snapshots(),
            anchor_date, market)
        if baseline is not None:
            baseline_kind = "daily"
    if baseline is None:
        baseline = pick_strictly_before_baseline(monthly_snapshots, anchor_date)
    if baseline is None:
        baseline_date = eps_rev_3m_result.get("eps_rev_3m_baseline_date")
        return {
            "eps_rev_since_earnings_pct": eps_rev_3m_result.get("eps_rev_3m_pct"),
            "eps_rev_since_earnings_baseline_date": baseline_date,
            "eps_rev_since_earnings_baseline": {"date": baseline_date, "kind": "monthly"},
            "eps_rev_since_earnings_baseline_kind": "monthly",
            "eps_rev_anchor": "calendar_3m",
            "eps_rev_since_earnings_anchor_date": None,
            "eps_rev_since_earnings_days": _days_since(baseline_date),
            "eps_rev_since_earnings_fy_shift": eps_rev_3m_result.get("eps_rev_3m_fy_shift"),
            "eps_rev_since_earnings_fy_shift_status": eps_rev_3m_result.get("eps_rev_3m_fy_shift_status"),
            "_eps_rev_since_earnings_fy": eps_rev_3m_result.get("_eps_rev_3m_fy"),
        }
    rev = _compute_fy_eps_revision(
        ticker, yf_ticker, eps_curr, eps_next, eps_fy3, baseline,
        current_snapshot_date, reporting_ccy_cache, fx_cache,
        last_fye=last_fye, last_earnings_date=last_earnings_date,
        past_earnings_dates=past_earnings_dates, current_source=current_source,
    )
    baseline_date = rev.get("eps_revision_baseline_date")
    return {
        "eps_rev_since_earnings_pct": _fold_eps_rev_fy_weighted(rev),
        "eps_rev_since_earnings_baseline_date": baseline_date,
        "eps_rev_since_earnings_baseline": {"date": baseline_date, "kind": baseline_kind},
        "eps_rev_since_earnings_baseline_kind": baseline_kind,
        "eps_rev_anchor": anchor,
        "eps_rev_since_earnings_anchor_date": anchor_date,
        "eps_rev_since_earnings_days": _days_since(baseline_date),
        "eps_rev_since_earnings_fy_shift": rev.get("eps_revision_fy_shift"),
        "eps_rev_since_earnings_fy_shift_status": rev.get("eps_revision_fy_shift_status"),
        "_eps_rev_since_earnings_fy": _fy_triplet(rev),
    }


def _market_of_ticker(ticker: str) -> str:
    """"TW" for the TW pool and any .TW/.TWO listing, else "US" (2026-10-21: picks the
    daily-baseline cutoff time and the trading calendar)."""
    return "TW" if UNIVERSE_MODE == "tw" or ticker.endswith((".TW", ".TWO")) else "US"


def tw_quarter_anchor_date(import_date: str | None, last_earnings_date: str | None) -> str | None:
    """台股缺財報日（2026-10-10 owner decision, rule_ledger「財報空窗」row):
    the earnings anchor for a TW name whose yfinance last_earnings_date is
    missing or older than the latest quarter whose filing deadline has
    passed by the import date. Returns that quarter's day-after-quarter-end
    (earliest possible report date, e.g. Q3 -> 10-01, so the baseline is the
    September snapshot), or None when the real date is usable.

    The quarter only advances once its statutory deadline (tw_filing_calendar)
    is before the import, so the import surely contains the report and the
    previous quarter's revision is not dropped early — same idea as
    "earnings_pending" for names that do have a date."""
    try:
        imp = datetime.strptime(import_date[:10], "%Y-%m-%d").date() if import_date else None
    except ValueError:
        imp = None
    start = latest_due_quarter_start(imp) if imp else None
    if start is None:
        return None
    try:
        last = (datetime.strptime(last_earnings_date[:10], "%Y-%m-%d").date()
                if last_earnings_date else None)
    except ValueError:
        last = None
    return start.isoformat() if last is None or last < start else None


# 2026-09-16: default effective tax rate used whenever the xlsx "Tax Rate %"
# column is blank or outside the 0..50 sanity band (see compute_roic_decomposition).
ROIC_DECOMP_DEFAULT_TAX_RATE = 21.0


def compute_roic_decomposition(record: dict | None, roic_pct) -> dict:
    """ROIC 分解 ×存續力 × 增量 ROIC×再投資率 —— 三個機械模組（2026-09-16）。

    Derived entirely from the optional Koyfin xlsx columns documented in
    load_eps_estimates_xlsx.py's module docstring (EBIT Margin % / ROIC 3Y
    Avg % / Tax Rate % / Revenue FY(-3) / EBIT FY(-3) / Invested Capital
    FY(-3)). `record` is the RAW per-ticker dict from ExcelSnapshot.get(t) —
    i.e. `_excel_record_for_eps2y` in enrich_ticker(), NOT the ADR-adjusted
    apply_adr_ratio() version: these are aggregate financials/margins, not
    per-share EPS, so ADR conversion doesn't apply (same rationale as the
    existing roic_pct/fcf_margin_pct/roic_5y_avg_pct reads). `roic_pct` is
    the screener's already-resolved current-period ROIC % (post koyfin-xlsx/
    QGM/yfinance priority — see enrich_ticker), passed in separately so this
    function stays pure/testable without the full enrich_ticker context.

    Pure function — no I/O, no side effects. All outputs None when the
    underlying inputs are missing (record=None or column absent on a legacy
    xlsx), except tax_rate_pct/tax_rate_source which always resolve (falling
    back to the 21% default) since that's the documented behavior for a
    blank/garbage Tax Rate % cell. Every percent value rounded to 2dp.

    Field contract (see 2026-09-16 dd-screener build spec):
      ebit_margin_pct, tax_rate_pct, tax_rate_source ("xlsx"|"default21"),
      nopat_margin_pct, ic_turnover_x, roic_quadrant, roic_quadrant_code,
      roic_3y_avg_pct, roic_vs_5y_x, roic_trend_5y, incremental_roic_pct,
      incremental_roic_note, incremental_roic_clamped, reinvest_rate_pct,
      implied_growth_pct, capital{rev_fy,rev_fy3,ebit_fy,ebit_fy3,ic_fy,ic_fy3}.
    """
    rec = record or {}

    def _num(x):
        return float(x) if isinstance(x, (int, float)) else None

    ebit_margin = _num(rec.get("ebit_margin_pct"))
    tax_rate_raw = _num(rec.get("tax_rate_pct"))
    rev_fy = _num(rec.get("rev_fy"))
    rev_fy3 = _num(rec.get("rev_fy3"))
    ebit_fy = _num(rec.get("ebit_fy"))
    ebit_fy3 = _num(rec.get("ebit_fy3"))
    ic_fy = _num(rec.get("ic_fy"))
    ic_fy3 = _num(rec.get("ic_fy3"))
    roic_3y = _num(rec.get("roic_3y_avg_pct"))
    roic_5y = _num(rec.get("roic_5y_avg_pct"))
    roic_now = _num(roic_pct)

    out = {
        "ebit_margin_pct": round(ebit_margin, 2) if ebit_margin is not None else None,
        "tax_rate_pct": None,
        "tax_rate_source": None,
        "nopat_margin_pct": None,
        "ic_turnover_x": None,
        "roic_quadrant": None,
        "roic_quadrant_code": None,
        "roic_3y_avg_pct": round(roic_3y, 2) if roic_3y is not None else None,
        "roic_vs_5y_x": None,
        "roic_trend_5y": None,
        "incremental_roic_pct": None,
        "incremental_roic_note": None,
        "incremental_roic_clamped": False,
        "reinvest_rate_pct": None,
        "implied_growth_pct": None,
        "capital": {
            "rev_fy": round(rev_fy, 2) if rev_fy is not None else None,
            "rev_fy3": round(rev_fy3, 2) if rev_fy3 is not None else None,
            "ebit_fy": round(ebit_fy, 2) if ebit_fy is not None else None,
            "ebit_fy3": round(ebit_fy3, 2) if ebit_fy3 is not None else None,
            "ic_fy": round(ic_fy, 2) if ic_fy is not None else None,
            "ic_fy3": round(ic_fy3, 2) if ic_fy3 is not None else None,
        },
    }

    # Tax rate: xlsx value sane-checked to [0, 50]; else default 21% (always
    # resolves — see docstring).
    if tax_rate_raw is not None and 0 <= tax_rate_raw <= 50:
        tax_rate = tax_rate_raw
        out["tax_rate_source"] = "xlsx"
    else:
        tax_rate = ROIC_DECOMP_DEFAULT_TAX_RATE
        out["tax_rate_source"] = "default21"
    out["tax_rate_pct"] = round(tax_rate, 2)

    # 1) ROIC decomposition: NOPAT margin × invested-capital turnover, 4-quadrant.
    nopat_margin = None
    if ebit_margin is not None:
        nopat_margin = ebit_margin * (1 - tax_rate / 100.0)
        out["nopat_margin_pct"] = round(nopat_margin, 2)

    ic_turnover = None
    if ic_fy is not None and ic_fy > 0 and rev_fy is not None:
        ic_turnover = rev_fy / ic_fy
        out["ic_turnover_x"] = round(ic_turnover, 2)

    if nopat_margin is not None and ic_turnover is not None:
        high_margin = nopat_margin >= 15
        high_turnover = ic_turnover >= 1.0
        if high_margin and high_turnover:
            out["roic_quadrant"], out["roic_quadrant_code"] = "利厚轉快", "HH"
        elif high_margin:
            out["roic_quadrant"], out["roic_quadrant_code"] = "利厚轉慢", "HL"
        elif high_turnover:
            out["roic_quadrant"], out["roic_quadrant_code"] = "利薄轉快", "LH"
        else:
            out["roic_quadrant"], out["roic_quadrant_code"] = "利薄轉慢", "LL"

    # 2) ROIC persistence: current ROIC vs 5Y average.
    if roic_now is not None and roic_5y is not None and roic_5y > 0:
        ratio = roic_now / roic_5y
        out["roic_vs_5y_x"] = round(ratio, 2)
        if ratio >= 1.10:
            out["roic_trend_5y"] = "上升"
        elif ratio <= 0.90:
            out["roic_trend_5y"] = "下滑"
        else:
            out["roic_trend_5y"] = "持平"

    # 3) Incremental ROIC × reinvestment rate over the last 3 fiscal years.
    delta_ic = None
    if ic_fy is not None and ic_fy3 is not None:
        delta_ic = ic_fy - ic_fy3

    nopat_fy = ebit_fy * (1 - tax_rate / 100.0) if ebit_fy is not None else None
    nopat_fy3 = ebit_fy3 * (1 - tax_rate / 100.0) if ebit_fy3 is not None else None

    if delta_ic is not None and nopat_fy is not None and nopat_fy3 is not None:
        if delta_ic > 0 and ic_fy3 is not None and ic_fy3 > 0:
            incr_roic = (nopat_fy - nopat_fy3) / delta_ic * 100.0
            clamped = False
            if incr_roic > 500:
                incr_roic, clamped = 500.0, True
            elif incr_roic < -200:
                incr_roic, clamped = -200.0, True
            out["incremental_roic_pct"] = round(incr_roic, 2)
            out["incremental_roic_clamped"] = clamped
        elif delta_ic <= 0:
            out["incremental_roic_note"] = "資本縮減"

        denom = 3 * (nopat_fy + nopat_fy3) / 2.0
        if denom > 0:
            reinvest = delta_ic / denom * 100.0
            if reinvest > 200:
                reinvest = 200.0
            elif reinvest < -100:
                reinvest = -100.0
            out["reinvest_rate_pct"] = round(reinvest, 2)

    # implied_growth_pct = incremental_roic_pct × reinvest_rate_pct / 100 —
    # only when both resolved and incremental_roic_pct wasn't saturated by
    # the [-200, 500] clamp (a clamped value is a sentinel, not a real rate).
    if (out["incremental_roic_pct"] is not None
            and out["reinvest_rate_pct"] is not None
            and not out["incremental_roic_clamped"]):
        out["implied_growth_pct"] = round(
            out["incremental_roic_pct"] * out["reinvest_rate_pct"] / 100.0, 2
        )

    return out


# 2026-09-17: 體質五項 veto zh 標籤 — see compute_fundamental_gates() item A.
QUALITY_VETO_LABELS = {
    "gm_3y_decline": "毛利連降",
    "fcf_ni": "FCF/淨利",
    "rev_4q_negative": "營收連四季負",
    "leverage": "槓桿",
    "eps_fy1_consec_down": "FY1連三月下修",
}

# A5 baseline months for eps_fy1_consec_down — canonical month-end snapshots
# under docs/dd-screener/eps-estimates-snapshots/.
_EPS_FY1_BASELINE_MONTHS = ("2026-06", "2026-07", "2026-08")
_eps_fy1_baseline_cache: dict | None = None


def _load_eps_fy1_baselines() -> dict:
    """Load the 3 monthly EPS snapshots used by compute_eps_fy1_consec_down()
    (compute_fundamental_gates item A5). Cached at module level, same pattern
    as _load_prev_month_snapshot()."""
    global _eps_fy1_baseline_cache
    if _eps_fy1_baseline_cache is not None:
        return _eps_fy1_baseline_cache
    snapshot_dir = _snapshot_dir()
    out = {}
    for month in _EPS_FY1_BASELINE_MONTHS:
        try:
            out[month] = json.loads((snapshot_dir / f"{month}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            out[month] = {}
    _eps_fy1_baseline_cache = out
    return out


def compute_eps_fy1_consec_down(ticker: str, yf_ticker: str, eps_fy1_current: float | None,
                                 current_snapshot_date: str | None,
                                 reporting_ccy_cache: dict, fx_cache: dict,
                                 baselines: dict | None = None,
                                 last_fye: str | None = None,
                                 last_earnings_date: str | None = None,
                                 past_earnings_dates: list | None = None,
                                 current_source: str | None = None) -> str | None:
    """體質五項 veto item A5 [timing-appendix §B/H]: fail if FY1 EPS was
    revised down in each of the last 3 monthly baselines (2026-06->07,
    07->08, 08->current xlsx), each step <= -0.5%. FX-normalized (to the
    reporting currency) + ADR-adjusted exactly like _compute_fy_eps_revision
    does, so non-USD names / ADRs aren't false positives from a pure FX or
    share-count-basis move.

    Kept separate from compute_fundamental_gates() (which stays a pure,
    network-free function) because this item alone needs the 3 on-disk
    baseline snapshots + get_reporting_currency()/get_fx_rate() (yfinance-
    backed, cached). `baselines` is injectable so tests can supply synthetic
    snapshots without touching disk/network. Returns None (unknown) when
    any step's data or FX rate can't be resolved — never raises.

    2026-10-08: when a fiscal-year rollover (eps_fy_shift.fy_shift) falls
    between two compared snapshots, the later FY1 is compared against the
    earlier snapshot's FY2 (same fiscal year) instead of its FY1.
    """
    baselines = baselines if baselines is not None else _load_eps_fy1_baselines()
    points = []
    for month in _EPS_FY1_BASELINE_MONTHS:
        snap = baselines.get(month) or {}
        row = (snap.get("tickers") or {}).get(ticker)
        if row is None:
            return None
        raw = row.get("eps_fy_curr") or row.get("eps_0y")
        raw2 = row.get("eps_fy_next") or row.get("eps_1y")
        adj_d = apply_adr_ratio(ticker, {"fy1": raw, "fy2": raw2})
        points.append((snap.get("snapshot_date") or month, adj_d.get("fy1"), adj_d.get("fy2"), row.get("source")))
    points.append((current_snapshot_date, eps_fy1_current, None, current_source))
    if any(p[1] is None for p in points):
        return None

    currency = get_reporting_currency(ticker, yf_ticker, reporting_ccy_cache)
    steps = []
    for (d0, v0, v0_fy2, s0), (d1, v1, _, s1) in zip(points, points[1:]):
        _sh = fy_shift(last_fye, last_earnings_date, d0, d1, past_earnings_dates, s0, s1)[0]
        if _sh == -1:
            return None   # current FY1 has no like-for-like baseline
        if _sh == 1:
            if v0_fy2 is None:
                return None
            v0 = v0_fy2
        fx0 = fx1 = None
        if currency and currency.upper() != "USD":
            fx0 = get_fx_rate(currency, d0, fx_cache) if d0 else None
            fx1 = get_fx_rate(currency, d1, fx_cache) if d1 else None
        pct, _ = compute_fx_normalized_revision(v1, v0, currency, fx1, fx0)
        if pct is None:
            return None
        steps.append(pct)
    return "fail" if all(p <= -0.5 for p in steps) else "pass"


_FUND_RAW_FIELDS = (
    "rev_yoy_fq0_pct", "rev_yoy_fq1_pct", "rev_yoy_fq2_pct", "rev_yoy_fq3_pct",
    "gm_ltm_pct", "gm_fy1_pct", "gm_fy2_pct", "gm_fy3_pct",
    "sales_ltm", "ebit_ltm", "net_debt_ebitda_x",
    "sales_growth_fy_pct", "ebit_growth_fy_pct",
    "dil_shares_fy", "dil_shares_fy3",
    "sbc_ltm", "capex_ltm", "fcf_ltm", "net_debt_ltm", "buyback_ltm",
    "ccc_days", "pe_ntm_x", "pe_ntm_5y_avg_x", "pb_x", "pb_5y_avg_x",
    "rsi14", "price_chg_6m_pct",
    "target_high", "target_low", "target_avg", "last_price_local",
    "ni_margin_ltm_pct", "est_rev_cagr_3y_pct", "est_eps_cagr_3y_pct",
    "below_52w_high_pct",
    # 2026-09-17 (second same-day refresh, 籌碼面): see compute_fundamental_gates()
    # §L below and scripts/load_eps_estimates_xlsx.py docstring "Two more optional
    # columns" section.
    "short_interest_pct_float", "insider_net_buy_3m",
)

# v4.1（2026-09-17，見 knowledge/rule_ledger.md「v4.1 融券比 >10% 只能衛星」列）：
# 融券占流通股比門檻——超過此值只在 GRP 席位引擎（scripts/engine/grp.py）排除核心
# 候選資格（衛星照樣能坐），不是這裡的資格閘，這裡只算旗標供顯示。
SHORT_SQUEEZE_PCT = 10.0
# 2026-12-11：毛利率（Gross Margin LTM %）漏抓時沿用前值的窗口與實例（main 裡建立）。
GM_CARRY_WINDOW_DAYS = 14
_GM_CARRY = None
# 內部人訊號門檻：insider_net_buy_3m（近 3 個月淨買賣股數，Koyfin "Insider
# Transactions, Shares (Net) - 3M"）> 0 視為淨買超（"買"）、< 0 視為淨賣超
# （"賣"）、= 0 或缺值不判定方向（None）——單純看淨股數正負號，不設額外門檻
# （3 個月窗已經是 Koyfin 提供的最短週期，方向本身就是訊號，不疊加大小門檻）。
# 純備註 badge，不是排序因子、不是資格閘。


def compute_fundamental_gates(record: dict | None, roic_quadrant_code: str | None,
                               eps_fy1: float | None,
                               eps_fy1_consec_down: str | None = None) -> dict:
    """DD 技能既有的機械化規則逐字搬進 screener（2026-09-17）——體質五項 veto
    [timing-appendix §B/H] + 六組衍生 gate（營運槓桿 QC-27 / 毛利觸發 QC-26 /
    資本配置機械版 問四 / capex 強度 §1 / 虧損股 gate QC-45 / 衰退訊號 問三 /
    估值對自身歷史 閘3閘5 / 目標價分歧 #23 / 動能 rows 5,8a / CCC）+ §L 籌碼面
    （融券占流通股比旗標 short_squeeze_flag、內部人淨買賣方向 insider_signal，
    2026-09-17 第二次同日更新新增）。不新創門檻，來源見各節內註解。

    `record` is the RAW per-ticker Excel dict (ExcelSnapshot.get(t)) — same
    convention as compute_roic_decomposition(): aggregate financials/margins/
    prices, not per-share EPS, so no ADR adjustment. Target High/Low/Avg and
    Last Price Local are the listing's LOCAL currency and only ever used as
    ratios to each other here (never mixed with USD).

    `eps_fy1_consec_down` (item A5) is computed upstream by
    compute_eps_fy1_consec_down() — needs network/disk I/O, so it's passed in
    as a plain "pass"|"fail"|None to keep this function itself pure and
    unit-testable without network. All outputs None when the underlying
    inputs are missing; every percent/ratio value rounded to 2dp.
    """
    rec = record or {}

    def _n(key):
        v = rec.get(key)
        return float(v) if isinstance(v, (int, float)) else None

    def _r2(x):
        return round(x, 2) if isinstance(x, (int, float)) else None

    fund = {k: _r2(_n(k)) for k in _FUND_RAW_FIELDS}
    out = {"fund": fund}

    gm_ltm, gm_fy1, gm_fy2, gm_fy3 = (fund["gm_ltm_pct"], fund["gm_fy1_pct"],
                                       fund["gm_fy2_pct"], fund["gm_fy3_pct"])
    ni_margin = fund["ni_margin_ltm_pct"]
    fcf_margin = _r2(_n("fcf_margin_pct"))  # pre-existing 2026-09-09 Koyfin column, same record
    net_debt_ebitda = fund["net_debt_ebitda_x"]
    net_debt_ltm = fund["net_debt_ltm"]
    rev_yoy = [fund["rev_yoy_fq0_pct"], fund["rev_yoy_fq1_pct"],
               fund["rev_yoy_fq2_pct"], fund["rev_yoy_fq3_pct"]]
    sales_growth, ebit_growth = fund["sales_growth_fy_pct"], fund["ebit_growth_fy_pct"]
    ebit_ltm = fund["ebit_ltm"]
    dil_fy, dil_fy3 = fund["dil_shares_fy"], fund["dil_shares_fy3"]
    sbc_ltm, capex_ltm, fcf_ltm, buyback_ltm = (fund["sbc_ltm"], fund["capex_ltm"],
                                                 fund["fcf_ltm"], fund["buyback_ltm"])
    sales_ltm = fund["sales_ltm"]

    # --- A. 體質五項 veto ---------------------------------------------------
    veto = {}

    if None not in (gm_ltm, gm_fy1, gm_fy2, gm_fy3):
        monotonic = gm_ltm < gm_fy1 < gm_fy2 < gm_fy3
        veto["gm_3y_decline"] = "fail" if monotonic and (gm_fy3 - gm_ltm) > 2.0 else "pass"
    else:
        veto["gm_3y_decline"] = None

    fcf_ni_ratio = None
    if fcf_margin is not None and ni_margin is not None and ni_margin > 0:
        fcf_ni_ratio = fcf_margin / ni_margin
    # 台股池（CASH_BASIS == "ocf"）：veto 與衰退訊號改看營業現金流／淨利，資本支出
    # 缺值時退回 FCF（同 _tw_cash_fields()）。
    cash_ni_ratio = fcf_ni_ratio
    if CASH_BASIS == "ocf" and fcf_ni_ratio is not None and capex_ltm is not None and sales_ltm and sales_ltm > 0:
        cash_ni_ratio = (fcf_margin + abs(capex_ltm) / sales_ltm * 100) / ni_margin
    if cash_ni_ratio is not None:
        veto["fcf_ni"] = "fail" if cash_ni_ratio < 0.7 else "pass"
    else:
        veto["fcf_ni"] = None

    if all(v is not None for v in rev_yoy):
        veto["rev_4q_negative"] = "fail" if all(v < 0 for v in rev_yoy) else "pass"
    else:
        veto["rev_4q_negative"] = None

    if net_debt_ebitda is not None:
        veto["leverage"] = "fail" if net_debt_ebitda > 3.0 else "pass"
    elif net_debt_ltm is not None:
        veto["leverage"] = "pass" if net_debt_ltm < 0 else None
    else:
        veto["leverage"] = None

    veto["eps_fy1_consec_down"] = eps_fy1_consec_down if eps_fy1_consec_down in ("pass", "fail") else None

    fail_count = sum(1 for v in veto.values() if v == "fail")
    known_count = sum(1 for v in veto.values() if v is not None)
    out.update(veto)
    # v4 席位引擎 (2026-09-17): own_score v4 的品質百分位輸入之一（見 grp.own_raw()）
    # ——之前只在本函式內部算 fcf_ni 的 pass/fail，沒有把比值本身曝出去。
    out["fcf_ni_ratio"] = _r2(fcf_ni_ratio)
    out["quality_veto_fail_count"] = fail_count
    out["quality_veto_fails"] = [QUALITY_VETO_LABELS[k] for k, v in veto.items() if v == "fail"]
    if known_count == 0:
        # No coverage at all (e.g. ticker predates the 2026-09-17 xlsx columns) —
        # None, not a misleading "維持" default (see FE _fundHasAnyData() gate).
        out["quality_veto_level"] = None
    elif fail_count >= 4:
        out["quality_veto_level"] = "拒絕"
    elif fail_count == 3:
        out["quality_veto_level"] = "降一級"
    else:
        out["quality_veto_level"] = "維持"

    # --- B. Operating-leverage divergence [QC-27] ----------------------------
    ol_divergence_pp = None
    ol_divergence_label = None
    if sales_growth is not None and ebit_growth is not None and ebit_ltm is not None and ebit_ltm > 0:
        ol_divergence_pp = sales_growth - ebit_growth
        if ol_divergence_pp < 0:
            ol_divergence_label = "利潤率擴張"
        elif ol_divergence_pp <= 3:
            ol_divergence_label = "接近平衡"
        elif ol_divergence_pp <= 7:
            ol_divergence_label = "壓縮"
        else:
            ol_divergence_label = "嚴重壓縮"
    out["ol_divergence_pp"] = _r2(ol_divergence_pp)
    out["ol_divergence_label"] = ol_divergence_label

    # --- C. Gross-margin trigger [QC-26] --------------------------------------
    gm_yoy_pp = (gm_ltm - gm_fy1) if gm_ltm is not None and gm_fy1 is not None else None
    out["gm_yoy_pp"] = _r2(gm_yoy_pp)
    out["gm_trigger"] = (gm_yoy_pp < -1.5) if gm_yoy_pp is not None else None

    # --- D. Capital allocation, mechanical 2-of-3 [問四] -----------------------
    sbc_dilution_pct_yr = None
    dilution_ok = None
    if dil_fy is not None and dil_fy3 is not None and dil_fy3 > 0 and dil_fy > 0:
        sbc_dilution_pct_yr = ((dil_fy / dil_fy3) ** (1 / 3) - 1) * 100
        dilution_ok = sbc_dilution_pct_yr <= 1.5
    out["sbc_dilution_pct_yr"] = _r2(sbc_dilution_pct_yr)

    buyback_fcf_pct = None
    buyback_ok = None
    if buyback_ltm is not None:
        if buyback_ltm == 0:
            buyback_ok = True
        elif fcf_ltm is not None and fcf_ltm > 0:
            buyback_fcf_pct = abs(buyback_ltm) / fcf_ltm * 100
            buyback_ok = buyback_fcf_pct <= 80
    out["buyback_fcf_pct"] = _r2(buyback_fcf_pct)

    sbc_pct_rev = (sbc_ltm / sales_ltm * 100) if sbc_ltm is not None and sales_ltm is not None and sales_ltm > 0 else None
    out["sbc_pct_rev"] = _r2(sbc_pct_rev)

    leverage_ok = (veto["leverage"] == "pass") if veto["leverage"] is not None else None
    capalloc_items = [x for x in (dilution_ok, buyback_ok, leverage_ok) if x is not None]
    if len(capalloc_items) < 2:
        out["capalloc_mech_grade"] = None
    else:
        passes = sum(1 for x in capalloc_items if x)
        out["capalloc_mech_grade"] = "A" if passes >= 3 else ("B" if passes == 2 else "C")

    # --- E. Capex intensity [§1 預設尺] -----------------------------------------
    capex_pct_rev = (abs(capex_ltm) / sales_ltm * 100) if capex_ltm is not None and sales_ltm is not None and sales_ltm > 0 else None
    out["capex_pct_rev"] = _r2(capex_pct_rev)
    out["capex_intensity_label"] = (
        None if capex_pct_rev is None else ("輕" if capex_pct_rev < 5 else ("中" if capex_pct_rev < 10 else "重"))
    )
    capex_fcf_pct = (abs(capex_ltm) / fcf_ltm * 100) if capex_ltm is not None and fcf_ltm is not None and fcf_ltm > 0 else None
    out["capex_fcf_pct"] = _r2(capex_fcf_pct)

    # --- F. Unprofitable-company gates [QC-45] ---------------------------------
    rule_of_40 = None
    cash_runway_months = None
    unprofitable = (ni_margin is not None and ni_margin < 0) or (eps_fy1 is not None and eps_fy1 < 0)
    if unprofitable:
        if sales_growth is not None and fcf_margin is not None:
            rule_of_40 = sales_growth + fcf_margin
        if fcf_ltm is not None and fcf_ltm < 0 and net_debt_ltm is not None and net_debt_ltm < 0:
            cash_runway_months = (-net_debt_ltm) / (abs(fcf_ltm) / 12)
    out["rule_of_40"] = _r2(rule_of_40)
    out["rule_of_40_flag"] = (rule_of_40 < 20) if rule_of_40 is not None else None
    out["cash_runway_months"] = _r2(cash_runway_months)
    out["cash_runway_flag"] = (cash_runway_months < 12) if cash_runway_months is not None else None

    # --- G. Decline-signal count [問三，6 個機械項] -------------------------------
    est_rev_cagr, est_eps_cagr = fund["est_rev_cagr_3y_pct"], fund["est_eps_cagr_3y_pct"]
    gm_2y_known = gm_ltm is not None and gm_fy1 is not None and gm_fy2 is not None
    eps_engineer_known = est_eps_cagr is not None and est_rev_cagr is not None
    decline_checks = (
        (gm_2y_known, gm_2y_known and gm_ltm < gm_fy1 and gm_fy1 < gm_fy2, "毛利連兩年降"),
        (eps_engineer_known, eps_engineer_known and (est_eps_cagr - est_rev_cagr) > 5, "EPS 成長靠財務工程"),
        (cash_ni_ratio is not None, cash_ni_ratio is not None and cash_ni_ratio < 0.75,
         TW_DECLINE_CASH_LABEL if CASH_BASIS == "ocf" else "FCF 遜於淨利"),
        (sbc_pct_rev is not None, sbc_pct_rev is not None and sbc_pct_rev > 5, "SBC 佔營收偏高"),
        (capex_fcf_pct is not None, capex_fcf_pct is not None and capex_fcf_pct > 60, "資本支出侵蝕 FCF"),
        (veto["rev_4q_negative"] is not None, veto["rev_4q_negative"] == "fail", "營收連四季負"),
    )
    decline_signals = [label for known, hit, label in decline_checks if known and hit]
    out["decline_signal_count"] = len(decline_signals)
    out["decline_signals"] = decline_signals
    if len(decline_signals) == 0:
        out["decline_signal_light"] = "🟢"
    elif len(decline_signals) <= 2:
        out["decline_signal_light"] = "🟡"
    elif len(decline_signals) <= 4:
        out["decline_signal_light"] = "🔴"
    else:
        out["decline_signal_light"] = "⛔"

    # --- H. Valuation vs own history [閘3/閘5] -----------------------------------
    pe_x, pe_5y = fund["pe_ntm_x"], fund["pe_ntm_5y_avg_x"]
    pb_x, pb_5y = fund["pb_x"], fund["pb_5y_avg_x"]
    pe_vs_5y_x = pe_x / pe_5y if pe_x is not None and pe_5y is not None and pe_5y > 0 else None
    pb_vs_5y_x = pb_x / pb_5y if pb_x is not None and pb_5y is not None and pb_5y > 0 else None
    out["pe_vs_5y_x"] = _r2(pe_vs_5y_x)
    out["pe_vs_5y_flag"] = (pe_vs_5y_x > 1.5) if pe_vs_5y_x is not None else None
    out["pb_vs_5y_x"] = _r2(pb_vs_5y_x)
    out["pb_vs_5y_flag"] = (pb_vs_5y_x > 2.0) if pb_vs_5y_x is not None else None

    # --- I. Consensus dispersion [#23] -------------------------------------------
    t_high, t_low, t_avg, last_px = (fund["target_high"], fund["target_low"],
                                      fund["target_avg"], fund["last_price_local"])
    target_range_x = t_high / t_low if t_high is not None and t_low is not None and t_low > 0 else None
    target_upside_pct = ((t_avg / last_px - 1) * 100
                          if t_avg is not None and last_px is not None and last_px > 0 else None)
    out["target_range_x"] = _r2(target_range_x)
    out["target_range_flag"] = (target_range_x > 2.5) if target_range_x is not None else None
    out["target_upside_pct"] = _r2(target_upside_pct)
    # 2026-09-23: provenance for target_upside_pct. This function stays pure/
    # network-free (docstring above), so it only ever records "koyfin" when
    # the Excel record produced a value — the yfinance fallback (for rows
    # where t_avg/last_px is split across the two Koyfin exports, e.g. TSM
    # ADR has last_price_local but no target_avg while 2330.TW is the
    # reverse) is applied by the caller, enrich_ticker(), which overwrites
    # both fields to "yfinance" when it fires. None here means neither
    # source has produced a value yet.
    out["target_upside_source"] = "koyfin" if target_upside_pct is not None else None

    # --- J. Momentum gates [decision-layer rows 5 / 8a] ---------------------------
    rsi14 = fund["rsi14"]
    ret_6m = fund["price_chg_6m_pct"]
    below_52w = fund["below_52w_high_pct"]
    out["rsi14"] = rsi14
    out["rsi_overheated"] = (rsi14 > 70) if rsi14 is not None else None
    out["return_6m_pct"] = ret_6m
    if ret_6m is None:
        out["return_6m_gate"] = None
    elif ret_6m > 150:
        out["return_6m_gate"] = "擋下"
    elif ret_6m >= 100:
        out["return_6m_gate"] = "邊界"
    else:
        out["return_6m_gate"] = "放行"
    out["rsi_usable"] = (abs(below_52w) > 3) if below_52w is not None else None

    # --- K. CCC passthrough + LH note ----------------------------------------------
    ccc = fund["ccc_days"]
    out["ccc_days"] = ccc
    out["ccc_supplier_financed"] = (ccc < 0) if ccc is not None else None
    lh_note = None
    if roic_quadrant_code == "LH" and ccc is not None:
        lh_note = "供應商融資" if ccc < 0 else ("需查 CCC" if ccc > 60 else None)
    out["lh_ccc_note"] = lh_note

    # --- L. Short interest / insider (2026-09-17, 籌碼面) ------------------------
    # 兩者皆純描述器：short_squeeze_flag 不是資格閘（GRP 席位引擎的融券排除核心候選
    # 判定另在 scripts/engine/grp.py grp_score() 讀 short_interest_pct_float 自算，
    # 不讀這個旗標）；insider_signal 只是備註 badge，兩者都不進 funnel_rank 公式。
    si_pct = fund["short_interest_pct_float"]
    out["short_interest_pct_float"] = si_pct
    out["short_squeeze_flag"] = (si_pct > SHORT_SQUEEZE_PCT) if si_pct is not None else None
    insider_net = fund["insider_net_buy_3m"]
    out["insider_net_buy_3m"] = insider_net
    if insider_net is None:
        out["insider_signal"] = None
    elif insider_net > 0:
        out["insider_signal"] = "買"
    elif insider_net < 0:
        out["insider_signal"] = "賣"
    else:
        out["insider_signal"] = None

    return out


def _target_upside_yfinance_fallback(yf_ticker: str) -> float | None:
    """target_upside_pct 的 yfinance 備援（2026-09-23）。

    Koyfin 匯出對一部分名字是分裂的：例如 TSM（ADR）有 `fund.last_price_local`
    卻沒有 `fund.target_avg`，2330.TW 剛好相反——有 `target_avg` 沒有
    `last_price_local`。兩邊湊不出同一支股票的分子分母，`compute_fundamental_
    gates()` 的 §I 只能回 None。這裡改讀 yfinance `Ticker.info` 的
    `targetMeanPrice` 與 `currentPrice`（缺 currentPrice 才退回
    `regularMarketPrice`）——兩個欄位同一次 `.info` 呼叫、同一個報價來源、同一
    種貨幣，比例才有效，不會像 Koyfin 兩欄那樣是兩個不同來源拼出來的假分數。

    只在呼叫端（`enrich_ticker()`）確認 Koyfin 那條路徑失敗（None）時才會被
    呼叫，不對每一檔都多打一次 API。任何例外或缺欄位一律回 None——fail-safe，
    與本檔其餘 yfinance 呼叫（如 `_fetch_live_fy_eps()`）同一慣例。
    """
    try:
        info = yf.Ticker(yf_ticker).info
        target_mean = info.get("targetMeanPrice")
        price = info.get("currentPrice") or info.get("regularMarketPrice")
        if target_mean and price and float(price) > 0:
            return round((float(target_mean) / float(price) - 1) * 100, 2)
    except Exception:
        pass
    return None


# ── EPS 上修 × 本益比壓縮（2026-10-08）──────────────────────────────────────
# 研究清單，不是買進訊號。所有公司用同一組日曆年比較（非各自的明年度／後年度）：
# 條件年（每年 6/1 換）的 EPS 預估兩年都上修 >= 5%，且同一段期間股價落後使
# 隱含本益比下降 >= 10%。兩個窗口（財報後／近 3 個月）各自判斷。
# 門檻由持有人核定，不隨結果調整。
PE_COMPRESS_MIN_REV = 5.0
PE_COMPRESS_MAX_PE_CHG = -10.0
PE_COMPRESS_BIG_MOVE = 100.0
PE_COMPRESS_EARN_STALE_DAYS = 200
PE_COMPRESS_PE5Y_LO, PE_COMPRESS_PE5Y_HI = 0.3, 3.0
_PE_UNJUDGEABLE_STATUS = ("unknown", "ambiguous")


def pe_compress_pe_chg(price_chg, eps_chg):
    if price_chg is None or eps_chg is None or eps_chg <= -99.9:
        return None
    return ((1 + price_chg / 100.0) / (1 + eps_chg / 100.0) - 1) * 100.0


def pe_compress_price_chg(close, base_date, current_price=None):
    """Same convention as build_stock_dash._price_pct_change_since: base = first
    close on/after base_date; current = latest close. Returns pct or None."""
    if close is None or not base_date or len(close) == 0:
        return None
    try:
        since = pd.Timestamp(base_date)
        idx = close.index
        if getattr(idx, "tz", None) is not None:
            since = since.tz_localize(idx.tz)
        sub = close[idx >= since]
        if sub.empty:
            return None
        base = float(sub.iloc[0])
        cur = float(close.iloc[-1]) if current_price is None else float(current_price)
    except Exception:  # noqa: BLE001
        return None
    if base == 0:
        return None
    return (cur / base - 1) * 100.0


def pe_compress_window(fy, shift, status, base_date, close, cols,
                       display_years, condition_years) -> dict:
    """One window on the calendar basis. fy = [FY1, FY2, FY3] revision % already
    re-paired across a rollover (fy_shift); cols = {year: column 1..3 | None}.
    Unknown/ambiguous status, shift outside (0, 1), or a missing triplet -> not
    judgeable (all revs None)."""
    ok_fy = bool(fy) and len(fy) >= 3 and shift in (0, 1) \
        and (status or "") not in _PE_UNJUDGEABLE_STATUS
    revs = {}
    for y in display_years:
        col = cols.get(y)
        revs[str(y)] = fy[col - 1] if (ok_fy and col) else None
    cond = [revs[str(y)] for y in condition_years]
    eps_cond1 = cond[0]
    price = pe_compress_price_chg(close, base_date) if any(v is not None for v in revs.values()) else None
    pe = pe_compress_pe_chg(price, eps_cond1)
    ok = (all(v is not None and v >= PE_COMPRESS_MIN_REV for v in cond)
          and pe is not None and pe <= PE_COMPRESS_MAX_PE_CHG)
    r = lambda v: None if v is None else round(v, 2)
    return {"base_date": base_date, "revs": {k: r(v) for k, v in revs.items()},
            "eps_cond1_chg": r(eps_cond1), "price_chg_pct": r(price),
            "pe_chg_pct": r(pe), "pass": bool(ok)}


def pe_compress_flags(windows: dict, last_earnings_date, ratio, today=None,
                      condition_years=None) -> list:
    flags = []
    if any(abs(v) >= PE_COMPRESS_BIG_MOVE for w in windows.values()
           for k, v in (w.get("revs") or {}).items()
           if v is not None and (condition_years is None or int(k) in condition_years)):
        flags.append("big_move")
    stale = True
    if last_earnings_date:
        try:
            today = today or datetime.now(timezone(timedelta(hours=8))).date()
            d = datetime.strptime(str(last_earnings_date)[:10], "%Y-%m-%d").date()
            stale = (today - d).days > PE_COMPRESS_EARN_STALE_DAYS
        except ValueError:
            stale = True
    if stale:
        flags.append("earnings_date_odd")
    if ratio is not None and (ratio < PE_COMPRESS_PE5Y_LO or ratio > PE_COMPRESS_PE5Y_HI):
        flags.append("pe5y_gap")
    return flags


def compute_pe_compression(row: dict, close, as_of) -> dict:
    """Build row['pe_compression'] on the calendar basis; pops the private
    per-FY triplets. as_of = current EPS snapshot date (not wall-clock)."""
    fy_se = row.pop("_eps_rev_since_earnings_fy", None)
    fy_3m = row.pop("_eps_rev_3m_fy", None)
    dy = display_calendar_years(as_of)
    cy = condition_calendar_years(as_of)
    if dy is None or cy is None:
        raise ValueError("pe_compression needs the EPS snapshot date")
    fy1_end = snapshot_fy1_end(row.get("fiscal_year_end"), as_of,
                               row.get("past_earnings_dates"), row.get("eps_source"),
                               row.get("last_earnings_date"))
    cols = calendar_year_columns(fy1_end, dy)
    fy_codes = {str(y): (f"FY{(fy1_end.year + cols[y] - 1) % 100:02d}" if cols[y] else None)
                for y in dy}
    se = pe_compress_window(fy_se, row.get("eps_rev_since_earnings_fy_shift"),
                            row.get("eps_rev_since_earnings_fy_shift_status"),
                            row.get("eps_rev_since_earnings_baseline_date"), close,
                            cols, dy, cy)
    m3 = pe_compress_window(fy_3m, row.get("eps_rev_3m_fy_shift"),
                            row.get("eps_rev_3m_fy_shift_status"),
                            row.get("eps_rev_3m_baseline_date"), close,
                            cols, dy, cy)
    fund = row.get("fund") or {}
    pe, pe5 = fund.get("pe_ntm_x"), fund.get("pe_ntm_5y_avg_x")
    ratio = round(pe / pe5, 3) if isinstance(pe, (int, float)) and isinstance(pe5, (int, float)) and pe5 > 0 else None
    wins = {"since_earnings": se, "3m": m3}
    mw = [k for k, w in wins.items() if w["pass"]]
    row["pe_compression"] = {
        "display_years": list(dy), "condition_years": list(cy), "fy_codes": fy_codes,
        "since_earnings": se, "3m": m3, "match": bool(mw), "match_windows": mw,
        "pe_vs_5y_ratio": ratio,
        "flags": pe_compress_flags(wins, row.get("last_earnings_date"), ratio,
                                   condition_years=set(cy)),
    }
    return row["pe_compression"]


# 2026-10-08: 前一財年實際 EPS（eps_year_ago）— 全宇宙抓取＋失敗時沿用上次
# ---------------------------------------------------------------------------
# yfinance 的 0y 在財年「結束日」換年，所以 yearAgoEps 對應的財年末日 =
# roll_fye_forward(last_fye, today)。沿用舊值只在同一財年末日成立。
_PREV_YEAR_AGO: dict[str, dict] = {}


def load_prev_year_ago(path: Path) -> dict[str, dict]:
    """Previous latest.json's eps_year_ago rows (+ as_of / fiscal_year_end for
    deriving the fye of rows written before eps_year_ago_fye existed)."""
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    as_of = data.get("as_of")
    out: dict[str, dict] = {}
    for s in data.get("stocks", []) or []:
        t = s.get("ticker")
        if t and s.get("eps_year_ago") is not None:
            out[t] = {
                "eps_year_ago": s.get("eps_year_ago"),
                "eps_year_ago_0y_avg": s.get("eps_year_ago_0y_avg"),
                "eps_year_ago_fye": s.get("eps_year_ago_fye"),
                "fiscal_year_end": s.get("fiscal_year_end"),
                "as_of": as_of,
            }
    return out


def year_ago_fye(last_fye, today) -> str | None:
    """Fiscal-year-end the yfinance 0y.yearAgoEps actual belongs to."""
    fye, cur = _fye_to_date(last_fye), _fye_to_date(today)
    if fye is None or cur is None:
        return None
    return roll_fye_forward(fye, cur).isoformat()


def decide_year_ago_carry(prev_row: dict | None, cur_fye: str | None) -> dict | None:
    """Carry-forward decision. Returns {eps_year_ago, eps_year_ago_0y_avg,
    eps_year_ago_fye} when prev_row refers to the same fiscal year as cur_fye,
    else None (missing prev, unknown fye, or fiscal year rolled)."""
    if not prev_row or prev_row.get("eps_year_ago") is None or not cur_fye:
        return None
    prev_fye = prev_row.get("eps_year_ago_fye") or year_ago_fye(
        prev_row.get("fiscal_year_end"), prev_row.get("as_of"))
    if not prev_fye or prev_fye != cur_fye:
        return None
    return {"eps_year_ago": prev_row["eps_year_ago"],
            "eps_year_ago_0y_avg": prev_row.get("eps_year_ago_0y_avg"),
            "eps_year_ago_fye": cur_fye}


_YA_LOCK = threading.Lock()
_YA_LAST = [0.0]
_YA_MIN_GAP = 0.5  # seconds between light fetches (all workers share one pace)


def _fetch_year_ago_light(yf_ticker: str, retries: int = 4) -> dict:
    """earnings_estimate only (no .info): {eps_year_ago, eps_year_ago_0y_avg}
    or {} when yfinance has nothing / keeps failing. Calls are serialised and
    paced (the main enrichment already hammers yfinance with 8 workers, and an
    un-paced extra call per ticker got the whole run rate-limited)."""
    delays = (4.0, 10.0, 25.0)
    for attempt in range(retries):
        with _YA_LOCK:
            wait = _YA_MIN_GAP - (time.time() - _YA_LAST[0])
            if wait > 0:
                time.sleep(wait)
            try:
                ee = yf.Ticker(yf_ticker).earnings_estimate
                if ee is not None and not getattr(ee, "empty", True) and "0y" in ee.index:
                    yag = ee.loc["0y"].get("yearAgoEps")
                    if yag is not None and float(yag) > 0:
                        avg = ee.loc["0y"].get("avg")
                        return {"eps_year_ago": round(float(yag), 4),
                                "eps_year_ago_0y_avg": round(float(avg), 4)
                                if avg is not None and float(avg) > 0 else None}
                    return {}  # answered, but no yearAgoEps: retrying won't help
            except Exception:
                pass
            finally:
                _YA_LAST[0] = time.time()
        if attempt < retries - 1:
            time.sleep(delays[min(attempt, len(delays) - 1)])
    return {}


def resolve_year_ago(t: str, yf_ticker: str, lfy: dict, last_fye, today=None) -> dict:
    """Final eps_year_ago fields for a row: value from the DD live fetch if
    present, else a light fetch, else carried from previous latest.json."""
    from eps_fy_shift import _taipei_today
    today = today or _taipei_today()
    cur_fye = year_ago_fye(last_fye, today)
    got = {"eps_year_ago": lfy.get("eps_year_ago"),
           "eps_year_ago_0y_avg": lfy.get("eps_year_ago_0y_avg")}
    if got["eps_year_ago"] is None:
        got = _fetch_year_ago_light(yf_ticker) or got
    if got.get("eps_year_ago") is not None:
        return {**got, "eps_year_ago_fye": cur_fye, "eps_year_ago_source": "yfinance"}
    carried = decide_year_ago_carry(_PREV_YEAR_AGO.get(t), cur_fye)
    if carried:
        return {**carried, "eps_year_ago_source": "carried"}
    return {"eps_year_ago": None, "eps_year_ago_0y_avg": None,
            "eps_year_ago_fye": cur_fye, "eps_year_ago_source": None}


def enrich_ticker(
    entry: dict,
    qgm_index: dict,
    dca_ev_map: dict,
    dca_trend_map: dict,
    screener_timing: dict,
    timing_fallback: dict,
    skip_ma: bool,
    ma_cache: dict | None = None,
    quality_cache: dict | None = None,
    prev_snapshot: dict | None = None,
    excel_snapshot: ExcelSnapshot | None = None,
    qgm_durable_index: dict | None = None,
    reporting_ccy_cache: dict | None = None,
    fx_cache: dict | None = None,
    eps_rev_3m_baseline: dict | None = None,
    earnings_calendar_cache: dict | None = None,
    fye_cache: dict | None = None,
    koyfin_carry=None,
) -> dict:
    """Add quality + MA + ev5y_pct + pass_count + fail_criteria + timing to entry.

    Also overrides moat_trend with DCA Phase A1 authoritative arrow (the loader
    defaults all 98 to ↑ because dd-meta rarely carries this field; DCA does).

    `timing` joins `docs/screener/latest.json` by ticker — for tickers not in
    the screener universe (TW/JP/EU + niche US), falls back to `timing_fallback`
    computed by compute_yfinance_timing_fallback() from a yfinance batch fetch.

    v1.3: also computes live_fpe_est / pe_drift_pct / dd_age_days / live_pct_5y_est
    from price drift since DD write (unfreezes valuation columns).

    v1.5: when yfinance returns all-None quality (rate-limit) for a yfinance-
    source ticker, fall back to previous latest.json's cached values + tag
    quality_from_cache=True + carry quality_cache_stamp. QGM rows never touch
    the cache (they load from JSON on disk). Sister to MA cache fallback (v1.4).

    v1.7: fetches _fetch_live_fy_eps() once per ticker and shares result with
    both _compute_live_pe_drift() and _compute_live_eps_cagr() to avoid a
    duplicate yfinance call. Also computes EPS revision momentum vs prev_snapshot
    (monthly snapshot), live_peg, and live_ev5y_pct.

    2026-09-09: source priority for roic/fcf is now koyfin-xlsx (Excel record's
    roic_pct/fcf_margin_pct, scraped by refresh-eps-screener-web) → QGM →
    yfinance. When the Excel record carries either field, it overrides
    quality["roic"]/quality["fcf"] independently, quality_source becomes
    "koyfin-xlsx", and quality_koyfin_stamp records the Excel snapshot date.
    peg/de/eps2y are untouched by this override.

    2026-09-09 (v3 席位資格): also emits `durable_5y` (True/False/None) and
    `durable_source` ("koyfin-xlsx"/"qgm"/None) — core-seat eligibility input
    for scripts/engine/grp.py's route logic. Priority: Excel roic_5y_avg_pct
    (>=15 -> True) first; if absent, QGM roic_5y_stability.pct_above via
    `qgm_durable_index` (>=0.75 -> True); None when neither source has this
    ticker. See knowledge/rule_ledger.md v3 席位資格 row.

    2026-09-17 (財報錨定上修，see knowledge/rule_ledger.md「上修改為財報後錨定」
    row): also emits last_earnings_date/next_earnings_date/
    days_to_next_earnings (get_earnings_calendar()) and
    eps_rev_since_earnings_pct/eps_rev_since_earnings_baseline_date/
    eps_rev_anchor/eps_rev_since_earnings_days
    (_compute_eps_rev_since_earnings()) — the seat engine's revision input
    anchored on this ticker's own last earnings date instead of a fixed
    calendar offset, falling back to the existing eps_rev_3m_pct machinery.
    """
    t = entry["ticker"]
    # 2026-09-17: shared, thread-safe caches for FX-normalized EPS revision
    # (see _compute_fy_eps_revision) — default to a fresh dict when the
    # caller doesn't pass one (e.g. ad-hoc/test calls), same pattern as the
    # other Optional[dict]=None params on this function.
    if reporting_ccy_cache is None:
        reporting_ccy_cache = {}
    if fx_cache is None:
        fx_cache = {}
    if earnings_calendar_cache is None:
        earnings_calendar_cache = {}
    if fye_cache is None:
        fye_cache = {}
    quality, source, quality_meta = get_quality_for_ticker(t, qgm_index)
    # v1.3: peg_fallback — frozen PEG came from yfinance manual forwardPE/CAGR
    # path (denominator not comparable to mainstream forward consensus). The
    # PEG pass/fail is still computed normally; this only annotates provenance.
    # 2026-10-21 PEG 口徑統一：不再有退回的 PEG，peg_fallback 一律 False（舊 quality_meta 旗標不再讀）。
    peg_fallback = False

    # v1.5: quality cache fallback for yfinance-path rows on total-wipe outages.
    # Only triggers when ALL 5 fields are None AND source is yfinance (QGM rows
    # come from local JSON, no outage signature). Per-field substitution
    # preserves any partial fresh data when only some fields fail.
    quality_from_cache = False
    quality_cache_stamp = None
    if source.startswith("yfinance") and quality_cache and t in quality_cache:
        non_null_fresh = sum(1 for v in quality.values() if v is not None)
        if non_null_fresh == 0:
            cached = quality_cache[t]
            for k in _QUALITY_FIELDS:
                v = cached.get(k)
                if v is not None:
                    quality[k] = v
            quality_from_cache = True
            quality_cache_stamp = cached.get("_stamp")

    # v1.9: Override `eps2y` with Excel forward CAGR (eps_fy1_fy3_cagr_pct) BEFORE
    # evaluate_criteria, so the QGM "EPS 2Y CAGR ≥ 15%" rule (now labelled
    # "FY+1→FY+3 CAGR ≥ 15%") anchors on Excel buy-side pure forward consensus
    # instead of yfinance YearAgo→FY+1 mixed window.
    # 2026-10-09：Koyfin 預算欄空白時由 FY1／FY2／FY3 自己算；台股池看 FY+1→FY+2。
    # 各池都只用 Koyfin，算不出就是缺值（見 EPS_GROWTH_SPAN 上方註解）。
    _excel_record_for_eps2y = excel_snapshot.get(t) if excel_snapshot else None
    if excel_snapshot:
        quality["eps2y"] = (_koyfin_eps_growth(_excel_record_for_eps2y, EPS_GROWTH_SPAN)
                            if _excel_record_for_eps2y is not None else None)

    # 2026-09-09: Koyfin-scraped ROIC / FCF Margin override (refresh-eps-
    # screener-web §1/§6, load_eps_estimates_xlsx.py roic_pct/fcf_margin_pct).
    # Owner decision: once these two columns are present in the xlsx, they take
    # priority over QGM/yfinance for those two fields specifically — everything
    # else (peg/de/eps2y, and the QGM vs yfinance path for roic/fcf when the
    # xlsx doesn't carry them) is untouched. Placed AFTER the v1.5 cache-
    # fallback block above so cache-fallback (which only ever fires on a total
    # yfinance wipe, checked against `source` before this block relabels it)
    # can never clobber a Koyfin value landing here — this override always
    # runs last and wins.
    quality_koyfin_stamp = None
    quality_koyfin_carried: list[str] = []
    quality_koyfin_carried_stamp = None
    if _excel_record_for_eps2y is not None:
        # 2026-10-31：今天這列在、但這欄空白（財報公布後 Koyfin 常暫時留白）→ 沿用 10 天內
        # 最近一份有值的前值（KoyfinCarry）。今天整列不存在的 ticker 走不到這裡，不沿用。
        (_koyfin_roic, _koyfin_fcf, quality_koyfin_carried,
         quality_koyfin_carried_stamp) = resolve_koyfin_roic_fcf(
            _excel_record_for_eps2y, koyfin_carry, t)
        koyfin_hit = False
        if _koyfin_roic is not None:
            quality["roic"] = round(float(_koyfin_roic), 2)
            koyfin_hit = True
        if _koyfin_fcf is not None:
            quality["fcf"] = round(float(_koyfin_fcf), 2)
            koyfin_hit = True
        if koyfin_hit:
            source = "koyfin-xlsx"
            quality_koyfin_stamp = excel_snapshot.snapshot_date if excel_snapshot else None

    # 2026-10-09 台股池：OCF 條件的輸入（見 TW_OCF_CRITERION 上方註解）。
    tw_cash: dict = {}
    if UNIVERSE_MODE == "tw" and _excel_record_for_eps2y is not None:
        tw_cash = _tw_cash_fields(_excel_record_for_eps2y, quality.get("fcf"))
        quality["ocf"] = tw_cash.pop("ocf")

    # durable_5y — pool-eligibility durability signal (v5 起是資格閘本體，不再只是
    # 核心/衛星軌別判準，見 engine/grp.py 檔頭 v5 段第 1 點). v3 (2026-09-09):
    # priority Koyfin roic_5y_avg_pct (>=15% -> True) then QGM
    # roic_5y_stability.pct_above (>=75% -> True); v4 (2026-09-17): OR both
    # sources when both cover the ticker. v5 (2026-09-17, knowledge/rule_ledger.md
    # 「v5 席位引擎」列): durable = consistency, not average — the Koyfin path now
    # requires roic_5y_avg_pct AND roic_3y_avg_pct AND the current resolved ROIC
    # (`quality["roic"]`, already resolved via koyfin-xlsx/QGM/yfinance priority
    # above) to ALL clear 15%, not just the 5y average alone — a one-off profit
    # spike can push the 5y average over the bar while the 3y average / current
    # ROIC have already faded. Single authoritative implementation shared with
    # scripts/engine/grp.py's durable_5y_v5() (see that docstring) so the rule
    # isn't hand-copied in two places.
    _qgm_r5y = (qgm_durable_index or {}).get(t)
    _koyfin_r5y = _excel_record_for_eps2y.get("roic_5y_avg_pct") if _excel_record_for_eps2y else None
    _koyfin_r3y = _excel_record_for_eps2y.get("roic_3y_avg_pct") if _excel_record_for_eps2y else None
    durable_5y, durable_source = grp_durable_5y_v5({
        "qgm_roic_5y_stability_pct": round(_qgm_r5y * 100, 1) if _qgm_r5y is not None else None,
        "roic_5y_avg_pct": _koyfin_r5y,
        "roic_3y_avg_pct": _koyfin_r3y,
        "roic": quality.get("roic"),
    })

    # 2026-09-16: ROIC 分解 + 存續力 + 增量 ROIC×再投資率 —— pure derivation,
    # see compute_roic_decomposition() docstring. Uses the resolved current
    # ROIC % (post koyfin-xlsx/QGM/yfinance priority above) + the raw Excel
    # record (roic_5y_avg_pct / roic_3y_avg_pct / EBIT / IC / revenue columns).
    roic_decomp = compute_roic_decomposition(_excel_record_for_eps2y, quality.get("roic"))

    if skip_ma:
        ma = _empty_ma()
        ma_from_cache = False
    else:
        try:
            ma = compute_ma_snapshot(_yf_ticker_for_ma(t), use_cache=_ma_uses_cache())
        except Exception:
            ma = _empty_ma()
        # v1.4: 若 yfinance 抓不到（rate-limit / 網路 hiccup）就用上次 latest.json
        # 的 cached MA — 比顯示空白好，且 FE 可以 surface staleness via ma._stamp
        ma_from_cache = False
        if ma.get("price") is None and ma_cache and t in ma_cache:
            cached = ma_cache[t]
            ma = {k: v for k, v in cached.items() if k != "_stamp"}
            ma["_cache_stamp"] = cached.get("_stamp")
            ma_from_cache = True

    # Override the loader's "↑" default with DCA Phase A1 arrow; "→" when DCA
    # has none (conservative — don't assume strengthening without evidence).
    moat_trend = _moat_trend_for(t, dca_trend_map, fallback="→")

    # Timing: prefer screener (EMA-smoothed, consistent); fall back to yfinance
    # batch for tickers not in the screener universe.
    timing = screener_timing.get(t)
    if timing is None:
        timing = timing_fallback.get(t)  # may still be None if yfinance failed

    # Strip internal sub-score fields from timing dict before storing — they
    # are only needed for RS reference population computation, not for the FE.
    if timing is not None:
        timing = {k: v for k, v in timing.items()
                  if k not in ("rs_1w", "rs_4w", "rs_13w")}

    # v1.7: fetch yfinance EPS once; share with both PE drift + 2Y CAGR helpers.
    # Guard: requires fpe_fy2 + price_at_dd (needed to match the right FY row).
    # p_now is NOT required here — CAGR only needs eps_0y/eps_1y, not current price.
    # PE drift will still degrade gracefully when p_now is None.
    # v1.8: pass excel_record so Excel overrides FY1/FY2/FY3 when ticker is covered.
    fpe = entry.get("fpe_fy2")
    p_dd = entry.get("price_at_dd")
    p_now = ma.get("price") if ma else None
    excel_record = apply_adr_ratio(t, excel_snapshot.get(t)) if excel_snapshot else None
    live_fy_result: dict | None = None
    if fpe and p_dd and fpe > 0 and p_dd > 0:
        # 拆股校正（同 _compute_live_pe_drift）：EPS 配對用還原後的 DD 日價
        p_dd, _ = _split_adjust_p_dd(_yf_ticker_for_ma(t), p_dd, entry.get("dd_date"))
        live_fy_result = _fetch_live_fy_eps(
            _yf_ticker_for_ma(t), p_dd, fpe,
            excel_record=excel_record, dd_ticker=t,
        )
    elif excel_record is not None:
        # No DD anchor — still surface Excel FY1/FY2/FY3 (no eps_now / revision).
        # 2026-09-17 (v5 smallcap pool — bug found during verification, fixed
        # here because it silently starved the v3 席位資格 growth gate for
        # EVERY non-DD ticker, not just this task's new pool): this branch is
        # the ONLY code path for every dd_status="none" ticker (27 existing
        # QGM names + 208 new smallcap names). koyfin_xlsx_from_raw.py's
        # growth/CAGR columns are always None by construction (see that
        # script's docstring: "build 自算，不從 Koyfin 讀" — computed here, not
        # scraped). The sibling `if fpe and p_dd` branch above reaches this
        # same situation via _fetch_live_fy_eps(), which already has a FY1/FY2/
        # FY3 fallback (see that function's lines ~1278-1283) — this branch had
        # been copying excel_record's raw (always-None) fields verbatim with NO
        # fallback, so eps_fy1_fy3_cagr_pct was silently None for 100% of
        # non-DD tickers even when fy1/fy2/fy3 EPS were present (e.g. ADP
        # 12.26→13.4→14.58 — a real, computable CAGR). Same formulas as
        # _fetch_live_fy_eps()'s fallback, kept in sync with it.
        _xf1, _xf2, _xf3 = excel_record.get("fy1"), excel_record.get("fy2"), excel_record.get("fy3")
        _growth_fy1_fy2 = excel_record.get("growth_fy1_fy2_pct")
        if _growth_fy1_fy2 is None and _xf1 and _xf2 and _xf1 > 0:
            _growth_fy1_fy2 = round((_xf2 / _xf1 - 1) * 100, 4)
        _growth_fy2_fy3 = excel_record.get("growth_fy2_fy3_pct")
        if _growth_fy2_fy3 is None and _xf2 and _xf3 and _xf2 > 0:
            _growth_fy2_fy3 = round((_xf3 / _xf2 - 1) * 100, 4)
        _cagr_fy1_fy3 = excel_record.get("cagr_fy1_fy3_pct")
        if _cagr_fy1_fy3 is None and _xf1 and _xf3 and _xf1 > 0 and _xf3 > 0:
            _cagr_fy1_fy3 = round(((_xf3 / _xf1) ** 0.5 - 1) * 100, 4)
        live_fy_result = {
            "live_fpe_real": None, "yf_fy_label": None,
            "eps_at_dd": None, "eps_now": None, "eps_revision_pct": None,
            "eps_0y_raw": _xf1,
            "eps_1y_raw": _xf2,
            "eps_year_ago": None,
            "trailing_eps": None,
            "eps_fy3": _xf3,
            "growth_fy1_fy2_pct": _growth_fy1_fy2,
            "growth_fy2_fy3_pct": _growth_fy2_fy3,
            "cagr_fy1_fy3_pct": _cagr_fy1_fy3,
            "eps_source": "xlsx",
            "eps_basis": excel_record.get("eps_basis"),
        }

    pe_drift = _compute_live_pe_drift(entry, ma, live_fy_result=live_fy_result,
                                      reporting_ccy_cache=reporting_ccy_cache, fx_cache=fx_cache)

    # v1.7: EPS 2Y CAGR live + revision momentum
    eps2y_live_result = _compute_live_eps_cagr(entry, live_fy_result or {})
    eps2y_live = eps2y_live_result.get("eps2y_live")

    # v1.9: revision MoM diff anchors on Excel forward CAGR (eps_fy1_fy3_cagr_pct)
    # instead of yfinance-derived eps2y_live, so the UI's ↑↓pp delta reflects
    # buy-side consensus shift rather than yfinance YearAgo→FY+1 window noise.
    excel_cagr_for_rev = (live_fy_result or {}).get("cagr_fy1_fy3_pct")
    eps_revision = _compute_eps_revision(entry, excel_cagr_for_rev, prev_snapshot or {})
    # 2026-10-21 PEG 口徑統一：現價 ÷ 明年預估 EPS ÷ 三年成長，全部列同一算法；
    # 舊 peg（QGM／yfinance 來源）另存 peg_old_ref 只供查核，peg 欄改成跟 live_peg 同值。
    live_peg = _compute_live_peg(
        t, ma, live_fy_result, fx_cache=fx_cache,
        fx_date=excel_snapshot.snapshot_date if excel_snapshot else None)
    quality["peg_old_ref"] = quality.get("peg")
    quality["live_peg"] = live_peg["live_peg"]
    quality["peg"] = live_peg["live_peg"]
    pass_count, fails = evaluate_criteria(quality)

    # Compute ev5y_pct before passing to live_ev5y helper (entry doesn't carry it yet)
    ev5y_pct = _ev5y_for(t, dca_ev_map)
    # Build a minimal context dict for _compute_live_ev5y (needs ev5y_pct + price_at_dd)
    ev5y_entry = {**entry, "ev5y_pct": ev5y_pct}
    live_ev5y = _compute_live_ev5y(ev5y_entry, ma)

    # v1.7.2: surface raw EPS estimates so the FE can show per-FY EPS columns
    # (current FY / next FY consensus + TTM EPS used as CAGR base).
    _lfy = live_fy_result or {}

    # v1.8: per-FY EPS revision vs previous month's Excel snapshot
    eps_curr_val = _lfy.get("eps_0y_raw")
    eps_next_val = _lfy.get("eps_1y_raw")
    # v1.8.6: revision must compare apples-to-apples in USD. When FX conversion
    # ran (foreign listings), eps_0y_raw / eps_1y_raw are in local currency but
    # the prior snapshot stored raw Excel USD. Use *_usd_orig for the diff so
    # TW/JP/HK don't show absurd ~3000% revisions on currency basis change.
    _rev_curr = _lfy.get("eps_fy_curr_usd_orig") or eps_curr_val
    _rev_next = _lfy.get("eps_fy_next_usd_orig") or eps_next_val
    _rev_fy3 = _lfy.get("eps_fy3_usd_orig") or _lfy.get("eps_fy3")
    # 財報錨定上修 (2026-09-17, owner decision — see knowledge/rule_ledger.md
    # 「上修改為財報後錨定」row): per-ticker last/next earnings date, then the
    # same FY-weighted machinery anchored on THIS ticker's own last earnings
    # date instead of the fixed ~90-day calendar window above (eps_rev_3m
    # untouched, still used as the fallback when the earnings anchor can't be
    # resolved — see _compute_eps_rev_since_earnings() docstring).
    _earnings_cal = get_earnings_calendar(t, _yf_ticker_for_ma(t), earnings_calendar_cache)
    if UNIVERSE_MODE == "tw":
        # 2026-10-10: MOPS board-approval date when yfinance has none / a stale one.
        _earnings_cal = tw_mops_earnings.merge(
            _earnings_cal, _TW_MOPS_APPROVALS.get(t.split(".")[0]),
            datetime.now(timezone(timedelta(hours=8))).date())
    last_earnings_date = _earnings_cal.get("last_earnings_date")
    past_earnings_dates = _earnings_cal.get("past_earnings_dates")
    next_earnings_date = _earnings_cal.get("next_earnings_date")
    days_to_next_earnings = None
    if next_earnings_date:
        try:
            _today = datetime.now(timezone(timedelta(hours=8))).date()
            days_to_next_earnings = (
                datetime.strptime(next_earnings_date, "%Y-%m-%d").date() - _today
            ).days
        except ValueError:
            days_to_next_earnings = None
    # 2026-10-08 fiscal-year rollover (see eps_fy_shift.py): needs the ticker's
    # last FYE + last earnings date BEFORE any of the three revision windows run.
    last_fye = get_last_fye(t, _yf_ticker_for_ma(t), fye_cache)
    _ya = resolve_year_ago(t, _yf_ticker_for_ma(t), _lfy, last_fye)
    fy_revision = _compute_fy_eps_revision(
        t, _yf_ticker_for_ma(t), _rev_curr, _rev_next, _rev_fy3, prev_snapshot or {},
        excel_snapshot.snapshot_date if excel_snapshot else None,
        reporting_ccy_cache, fx_cache,
        last_fye=last_fye, last_earnings_date=last_earnings_date,
        past_earnings_dates=past_earnings_dates,
        current_source=_lfy.get("eps_source"),
    )

    # v4 席位引擎 (2026-09-17): own_score v4 的三月上修輸入 — 同一台機械對 ~90 天前
    # 的月度 baseline 算一次（見 _compute_eps_rev_3m() docstring）。
    eps_rev_3m = _compute_eps_rev_3m(
        t, _yf_ticker_for_ma(t), _rev_curr, _rev_next, _rev_fy3, eps_rev_3m_baseline or {},
        excel_snapshot.snapshot_date if excel_snapshot else None,
        reporting_ccy_cache, fx_cache,
        last_fye=last_fye, last_earnings_date=last_earnings_date,
        past_earnings_dates=past_earnings_dates,
        current_source=_lfy.get("eps_source"),
    )

    eps_rev_since_earnings = _compute_eps_rev_since_earnings(
        t, _yf_ticker_for_ma(t), _rev_curr, _rev_next, _rev_fy3, last_earnings_date,
        excel_snapshot.snapshot_date if excel_snapshot else None,
        reporting_ccy_cache, fx_cache, eps_rev_3m, last_fye=last_fye,
        past_earnings_dates=past_earnings_dates,
        current_source=_lfy.get("eps_source"),
        quarter_anchor_date=(tw_quarter_anchor_date(
            excel_snapshot.snapshot_date if excel_snapshot else None, last_earnings_date)
            if UNIVERSE_MODE == "tw" else None),
        market=_market_of_ticker(t),
    )

    # 2026-09-17: fundamental gates — DD 技能既有機械規則搬進 screener (see
    # compute_fundamental_gates() docstring). eps_fy1_consec_down (item A5)
    # needs the 3 monthly baselines + FX/ADR normalization, so it's computed
    # separately and passed in, keeping compute_fundamental_gates itself pure.
    eps_fy1_consec_down = compute_eps_fy1_consec_down(
        t, _yf_ticker_for_ma(t), _rev_curr,
        excel_snapshot.snapshot_date if excel_snapshot else None,
        reporting_ccy_cache, fx_cache,
        last_fye=last_fye, last_earnings_date=last_earnings_date,
        past_earnings_dates=past_earnings_dates,
        current_source=_lfy.get("eps_source"),
    )
    # 2026-12-11：Koyfin 匯出常把「Gross Margin LTM %」整欄漏抓（每天 22～156 檔空白，
    # 同一檔今天有、明天沒有），毛利觸發與毛利連年下降兩道閘就跟著時有時無。
    # 跟 ROIC／FCF 同一套：今天這列在、只缺這欄 → 沿用最近一份有值的前值。漏抓常集中在
    # 表格最上面幾列、連續好幾天，所以窗口放寬到 14 天（ROIC／FCF 仍是 10 天）。
    _gm_record = _excel_record_for_eps2y
    _gm_carried_stamp = None
    if (_gm_record is not None and _gm_record.get("gm_ltm_pct") is None
            and _GM_CARRY is not None):
        _gm_hit = _GM_CARRY.lookup(t, "gm_ltm_pct")
        if _gm_hit is not None:
            _gm_record = {**_gm_record, "gm_ltm_pct": _gm_hit[0]}
            _gm_carried_stamp = _gm_hit[1]
    fund_gates = compute_fundamental_gates(
        _gm_record, roic_decomp.get("roic_quadrant_code"),
        eps_curr_val, eps_fy1_consec_down,
    )
    if _gm_carried_stamp:
        fund_gates["fund"]["gm_ltm_carried_from"] = _gm_carried_stamp
    # 2026-09-23: target_upside_pct yfinance 備援— only when Koyfin's own §I
    # calc above came back None (see _target_upside_yfinance_fallback()
    # docstring for why the two sources can't just be averaged/mixed).
    if fund_gates.get("target_upside_pct") is None:
        _yf_upside = _target_upside_yfinance_fallback(_yf_ticker_for_ma(t))
        if _yf_upside is not None:
            fund_gates["target_upside_pct"] = _yf_upside
            fund_gates["target_upside_source"] = "yfinance"

    # v1.3: FunnelRank — 漏斗綜合分 (基本面三層: QualityGate + Moat + Revision).
    # 用 per-FY revision %（vs 上一份 snapshot）的 FY1/FY2/FY3 三欄合成 RevisionScore;
    # quality 已含 Excel-overridden eps2y; moat_score 來自 dd-meta (entry); moat_trend
    # 已套 DCA 箭頭。時機 (第四層) 不進公式 — 維持 filter。
    # 2026-09-17: 併入 fund_gates 的 quality_veto_level / decline_signal_light
    # （見 compute_funnel_rank() docstring「四道處置」）。
    funnel = compute_funnel_rank(
        quality,
        pass_count,
        entry.get("moat_score"),
        moat_trend,
        fy_revision.get("eps_fy_curr_revision_pct"),
        fy_revision.get("eps_fy_next_revision_pct"),
        fy_revision.get("eps_fy3_revision_pct"),
        quality_veto_level=fund_gates.get("quality_veto_level"),
        decline_signal_light=fund_gates.get("decline_signal_light"),
    )

    return {
        **entry,
        **quality,
        **tw_cash,
        "moat_trend": moat_trend,
        "pass_count": pass_count,
        "fail_criteria": fails,
        # 2026-07-03: D/E advisory flag (>0.7) — FE 顯示 ⚠ badge，不進 pass_count。
        "de_advisory": de_advisory_flag(quality),
        "peg_fallback": peg_fallback,
        **funnel,   # funnel_rank + 3 sub-scores + veto/cap/partial flags
        "quality_source": source,
        "quality_from_cache": quality_from_cache,
        "quality_cache_stamp": quality_cache_stamp,
        # 2026-09-09: Excel snapshot date the roic/fcf koyfin-xlsx override (if
        # any) came from. None when quality_source != "koyfin-xlsx".
        "quality_koyfin_stamp": quality_koyfin_stamp,
        # 2026-10-31：Koyfin 今天空白、沿用前值的欄位（"roic"／"fcf"）與前值快照日。
        "quality_koyfin_carried": quality_koyfin_carried,
        "quality_koyfin_carried_stamp": quality_koyfin_carried_stamp,
        # 2026-09-09 (v3 席位資格): core-seat durability signal — see docstring.
        "durable_5y": durable_5y,
        "durable_source": durable_source,
        # v4 席位引擎 (2026-09-17): raw durability magnitudes, for the seat-table 耐久
        # column's hover tooltip (engine/build_arena.py) — durable_5y/durable_source
        # alone tell pass/fail + which source, not the underlying number.
        "roic_5y_avg_pct": round(_koyfin_r5y, 2) if _koyfin_r5y is not None else None,
        "qgm_roic_5y_stability_pct": round(_qgm_r5y * 100, 1) if _qgm_r5y is not None else None,
        **roic_decomp,   # ebit_margin_pct/tax_rate_*/nopat_margin_pct/ic_turnover_x/
                         # roic_quadrant*/roic_3y_avg_pct/roic_vs_5y_x/roic_trend_5y/
                         # incremental_roic_*/reinvest_rate_pct/implied_growth_pct/capital
        **fund_gates,    # 2026-09-17: 體質五項 veto/quality_veto_*/ol_divergence_*/
                         # gm_yoy_pp/gm_trigger/capalloc_mech_grade/capex_*/rule_of_40/
                         # cash_runway_months/decline_signal_*/pe_vs_5y_x/pb_vs_5y_x/
                         # target_range_x/target_upside_pct/target_upside_source（2026-09-23
                         # 新增，"koyfin"/"yfinance"/None，見上方 fallback 呼叫）/rsi14/
                         # return_6m_*/ccc_*/fund/short_interest_pct_float/
                         # short_squeeze_flag/insider_net_buy_3m/insider_signal
                         # （皆純描述器，見 compute_fundamental_gates §L）
        "ev5y_pct": ev5y_pct,
        "ma": ma,
        "ma_from_cache": ma_from_cache,
        "timing": timing,
        **pe_drift,         # live_fpe_est, pe_drift_pct, dd_age_days, live_pct_5y_est
        **eps2y_live_result,  # eps2y_live, eps2y_live_method
        **eps_revision,     # eps2y_prev_month, eps2y_prev_month_date, eps2y_revision_pp, eps2y_revision_dir
        **live_peg,         # live_peg, fpe_next（現價 ÷ 明年預估 EPS，同幣別）
        **live_ev5y,        # live_ev5y_pct, live_ev5y_method
        # v1.7.2: raw yfinance EPS estimates (current FY / next FY / TTM)
        "eps_fy_curr": eps_curr_val,
        "eps_fy_next": eps_next_val,
        "eps_trailing": _lfy.get("trailing_eps"),
        # v1.6 (2026-09-25, additive): 前一財年實際 EPS（yfinance earnings_estimate
        # 0y.yearAgoEps，跟 eps_fy_curr 同一路 _fetch_live_fy_eps() 抓的欄位，一直有
        # 算，只是先前沒寫出來）。給 build_stock_dash.py 用，取代它自己重複呼叫
        # Ticker.earnings_estimate（GitHub Actions runner 會被 Yahoo crumb 擋掉）。
        "eps_year_ago": _ya["eps_year_ago"],
        "eps_year_ago_0y_avg": _ya["eps_year_ago_0y_avg"],
        "eps_year_ago_fye": _ya["eps_year_ago_fye"],
        "eps_year_ago_source": _ya["eps_year_ago_source"],
        # v1.8: Excel-derived FY3 + growth/CAGR columns + provenance
        "eps_fy3": _lfy.get("eps_fy3"),
        "eps_fy3_yoy_pct": _lfy.get("growth_fy2_fy3_pct"),
        "eps_fy1_fy3_cagr_pct": _lfy.get("cagr_fy1_fy3_pct"),
        "eps_source": _lfy.get("eps_source", "yfinance"),
        # 2026-09-12: 換算註記（None 除非 ticker 在 data/adr_ratios.json 表列，如 TSM）
        "eps_basis": _lfy.get("eps_basis"),
        # v1.8: month-over-month revision per FY (vs prev Excel snapshot)
        **fy_revision,  # eps_fy_curr_revision_pct, eps_fy_next_revision_pct, eps_fy3_revision_pct,
                        # eps_revision_baseline_date, eps_revision_currency, eps_revision_fx_normalized
        **eps_rev_3m,   # v4 席位引擎: eps_rev_3m_pct, eps_rev_3m_baseline_date, eps_rev_3m_fx_normalized
        # 財報錨定上修 (2026-09-17): per-ticker earnings calendar + the
        # earnings-anchored revision (see _compute_eps_rev_since_earnings()).
        "last_earnings_date": last_earnings_date,
        "last_earnings_time": _earnings_cal.get("last_earnings_time"),   # "BMO" / "AMC" / None（2026-10-21）
        "fiscal_year_end": last_fye,
        "past_earnings_dates": past_earnings_dates,
        "next_earnings_date": next_earnings_date,
        "days_to_next_earnings": days_to_next_earnings,
        **({"earnings_date_source": _earnings_cal["earnings_date_source"]}
           if "earnings_date_source" in _earnings_cal else {}),   # TW only: yfinance / mops_board
        **eps_rev_since_earnings,  # eps_rev_since_earnings_pct, eps_rev_since_earnings_baseline_date,
                                   # eps_rev_anchor, eps_rev_since_earnings_days,
                                   # eps_rev_since_earnings_fy_shift(+_status)
        # v1.8.5: foreign-listing native-currency display (TWD/JPY/etc.)
        "eps_display_currency": _lfy.get("eps_display_currency", "USD"),
        "eps_fx_rate": _lfy.get("eps_fx_rate"),
        "eps_fy_curr_usd_orig": _lfy.get("eps_fy_curr_usd_orig"),
        "eps_fy_next_usd_orig": _lfy.get("eps_fy_next_usd_orig"),
        "eps_fy3_usd_orig": _lfy.get("eps_fy3_usd_orig"),
    }


def apply_verdict_overlay(universe: list[dict]) -> dict:
    """P1: 對 dd-meta 沒有原生 dca_verdict 的 ticker，補上機器抽取自 v12 舊 DD 的裁決。

    每筆 universe entry 一律標 `dca_verdict_source`：
      - dd-meta 原生（v13/v14 報告自帶 dca_verdict）→ "dd_meta"
      - overlay 補上 → "overlay_extracted"（另帶 dca_verdict_confidence）
      - 兩者皆無 → None

    防呆：overlay 以 DD 檔名（file）為鍵比對——只有當 overlay 記錄的 file 與該
    ticker「當前最新 DD 檔名」一致時才生效。未來出了新版 DD（自帶裁決或換檔名）後，
    舊 overlay 記錄自動失效，不會蓋過新報告。

    失敗安全：overlay 檔不存在／解析失敗／格式非預期 → 印一行警告後靜默降級
    （原生裁決照標 dd_meta，其餘留 None），screener 行為回到現狀。

    回傳統計 dict 供 build() 印出。
    """
    stats = {"dd_meta": 0, "overlay_extracted": 0, "none": 0,
             "overlay_stale_skipped": 0, "overlay_loaded": 0}

    # 先為所有 entry 標記來源，確保 overlay 缺檔時行為仍一致（additive、向後相容）。
    for e in universe:
        e["dca_verdict_source"] = "dd_meta" if e.get("dca_verdict") is not None else None
        e.setdefault("dca_verdict_confidence", None)

    index: dict[str, dict] = {}
    try:
        with open(VERDICT_OVERLAY_PATH, encoding="utf-8") as f:
            raw = json.load(f)
        entries = raw.get("entries", {})
        if not isinstance(entries, dict):
            raise ValueError("entries 非物件")
        for rec in entries.values():
            fname = rec.get("file")
            if fname:
                index[fname] = rec
        stats["overlay_loaded"] = len(index)
    except FileNotFoundError:
        print(f"  [overlay] {VERDICT_OVERLAY_PATH.name} 不存在 — 略過 overlay，"
              f"裁決回到現狀", file=sys.stderr)
        return _finalize_overlay_stats(universe, stats)
    except Exception as exc:  # noqa: BLE001 — 任何解析/格式錯誤都必須失敗安全
        print(f"  [overlay] 讀取失敗（{exc}）— 略過 overlay，裁決回到現狀",
              file=sys.stderr)
        return _finalize_overlay_stats(universe, stats)

    for e in universe:
        if e.get("dca_verdict") is not None:
            continue  # 原生裁決優先，overlay 永不覆蓋
        dd_path = e.get("dd_path") or ""
        cur_filename = dd_path.rsplit("/", 1)[-1]
        rec = index.get(cur_filename)
        if rec is None:
            continue
        verdict = rec.get("extracted_verdict")
        if verdict is None:
            continue
        # 防呆已由 file 為鍵天然涵蓋：index 命中即代表 file 與當前 DD 檔名一致。
        e["dca_verdict"] = verdict
        e["dca_role"] = _norm_dca_role(rec.get("extracted_role"))
        e["dca_verdict_source"] = "overlay_extracted"
        e["dca_verdict_confidence"] = rec.get("confidence")

    # 統計 overlay 記錄中「file 與當前 DD 不符」而被跳過的筆數（防呆生效證據）。
    applied_files = {(e.get("dd_path") or "").rsplit("/", 1)[-1]
                     for e in universe if e.get("dca_verdict_source") == "overlay_extracted"}
    stats["overlay_stale_skipped"] = sum(1 for fn in index if fn not in applied_files)
    return _finalize_overlay_stats(universe, stats)


def _finalize_overlay_stats(universe: list[dict], stats: dict) -> dict:
    for e in universe:
        src = e.get("dca_verdict_source")
        if src == "dd_meta":
            stats["dd_meta"] += 1
        elif src == "overlay_extracted":
            stats["overlay_extracted"] += 1
        else:
            stats["none"] += 1
    return stats


def build(top_n: int | None, skip_ma: bool, dry_run: bool, workers: int,
          include_non_dd: bool = False) -> dict:
    print(f"=== DD Screener build · {datetime.now().isoformat(timespec='seconds')} ===\n")
    t0 = time.time()

    # Step 0: v1.4 — load previous latest.json's MA snapshots as fallback cache
    ma_cache = load_ma_cache(_output_path())
    print(f"  Step 0    MA cache from prev latest.json: {len(ma_cache)} tickers")

    # Step 0b: v1.5 — load previous latest.json's quality fields as fallback
    # cache for yfinance-source rows (sister to MA cache, same rate-limit cause)
    quality_cache = load_quality_cache(_output_path())
    _PREV_YEAR_AGO.clear()
    _PREV_YEAR_AGO.update(load_prev_year_ago(_output_path()))
    print(f"  Step 0    quality cache from prev latest.json: {len(quality_cache)} yfinance tickers")

    # Step 1-2
    if UNIVERSE_MODE == "smallcap":
        # v5 smallcap pool (2026-09-17): no DD pool / QGM assumptions — the
        # ticker universe is exactly the smallcap xlsx's own tickers (from a
        # dedicated Koyfin screen+watchlist, see notes/site-internal/root/
        # _koyfin_smallcap_watchlist_20260917.md), shaped identically to
        # load_non_dd_universe()'s output (dd_status="none", every DD-only
        # field None) so enrich_ticker()'s existing non-DD code path (already
        # exercised in prod by --include-non-dd) handles these rows unchanged.
        _smallcap_excel = load_latest_excel(family=_excel_family())
        if _smallcap_excel is None:
            print(f"  Step 1-2  smallcap xlsx NOT FOUND (family={_excel_family()}) "
                  "— empty universe", file=sys.stderr)
            universe = []
        else:
            universe = _smallcap_universe_entries(_smallcap_excel)
        if top_n:
            universe = universe[:top_n]
        print(f"  Step 1-2  smallcap universe (xlsx family={_excel_family()}): "
              f"{len(universe)} tickers")
        # No DD reports exist for these names — verdict overlay is a DD-only
        # enrichment (extracts dca_verdict from docs/dd/), skip it gracefully.
        ov = {"dd_meta": 0, "overlay_extracted": 0, "none": len(universe),
              "overlay_loaded": 0, "overlay_stale_skipped": 0}
        print(f"  Step 1-2  verdict source: skipped (smallcap universe has no DD reports), "
              f"none={ov['none']}")
    elif UNIVERSE_MODE == "tw":
        # TW pool (2026-10-09): universe = the TW xlsx's own codes, resolved to
        # .TW/.TWO. TW names with DD reports are parsed by the main build; this
        # mode never loads the DD pool or the verdict overlay itself. Pool
        # names that have a DD report get their DD fields copied from the main
        # latest.json by bare code (_tw_dd_overlay). DD names outside the
        # Koyfin screen are not added.
        from tw_listing_suffix import resolve_tw_codes
        _tw_excel = load_latest_excel(family=_excel_family())
        if _tw_excel is None:
            print(f"  Step 1-2  TW xlsx NOT FOUND (family={_excel_family()}) "
                  "— empty universe", file=sys.stderr)
            universe = []
        else:
            _tw_resolved, _tw_unresolved = resolve_tw_codes(_tw_excel.tickers)
            _TW_LISTING_REPORT.update({
                "unresolved": _tw_unresolved,
                "probe": sorted(c for c, r in _tw_resolved.items() if r["market"] == "probe"),
                "tpex": sorted(c for c, r in _tw_resolved.items()
                               if r["market"] == "TPEx" and not _tw_excluded(r)),
                # Koyfin names left out of the pool (TW_EXCLUDED_*), listed for the page.
                "excluded_financial": sorted(c for c, r in _tw_resolved.items()
                                             if r.get("industry") in TW_EXCLUDED_INDUSTRIES),
                "excluded_emerging": sorted(c for c, r in _tw_resolved.items()
                                            if r["market"] in TW_EXCLUDED_MARKETS),
            })
            universe = _tw_universe_entries(_tw_excel, _tw_resolved)
            try:
                _main_rows = json.loads(OUTPUT_PATH.read_text(encoding="utf-8")).get("stocks", [])
            except Exception as exc:  # noqa: BLE001 — no DD overlay, pool still builds
                print(f"  WARN: main {OUTPUT_PATH} unreadable ({exc}); TW DD overlay skipped",
                      file=sys.stderr)
                _main_rows = []
            _TW_LISTING_REPORT["dd_overlay"] = _tw_dd_overlay(universe, _main_rows)
            if _tw_unresolved:
                print(f"  Step 1-2  TW codes with no .TW/.TWO listing (dropped): "
                      f"{', '.join(_tw_unresolved)}", file=sys.stderr)
        if top_n:
            universe = universe[:top_n]
        print(f"  Step 1-2  TW universe (xlsx family={_excel_family()}): "
              f"{len(universe)} tickers "
              f"({len(_TW_LISTING_REPORT.get('tpex', []))} TPEx, "
              f"{len(_TW_LISTING_REPORT.get('excluded_financial', []))} financials and "
              f"{len(_TW_LISTING_REPORT.get('excluded_emerging', []))} TPEx emerging left out, "
              f"{len(_TW_LISTING_REPORT.get('probe', []))} via yfinance probe, "
              f"{len(_TW_LISTING_REPORT.get('dd_overlay', []))} with DD from main build)")
        _n_dd = len(_TW_LISTING_REPORT.get("dd_overlay", []))
        ov = {"dd_meta": _n_dd, "overlay_extracted": 0, "none": len(universe) - _n_dd,
              "overlay_loaded": 0, "overlay_stale_skipped": 0}
    else:
        universe = load_dd_universe()
        if top_n:
            universe = universe[:top_n]
        print(f"  Step 1-2  DD universe: {len(universe)} tickers")

        # Step 1-2c (選股系統 v2, 2026-09): optional non-DD universe from QGM quality
        # pools (US + TW) — DD becomes optional. OFF by default so CI/prod build
        # behaviour is unchanged until this is flipped on deliberately; every field
        # that would normally come from dd-meta is null on these rows (dd_status
        # "none"), and Step 5's evaluate_criteria()/enrich_ticker() are already
        # None-safe on those fields (see downstream-risk audit in the PR notes).
        if include_non_dd:
            existing_tickers = {e["ticker"] for e in universe}
            non_dd_universe = load_non_dd_universe(existing_tickers)
            universe = universe + non_dd_universe
            print(f"  Step 1-2c non-DD universe (QGM): +{len(non_dd_universe)} tickers "
                  f"({sum(1 for r in non_dd_universe if r['universe_source'] == 'qgm-us')} US, "
                  f"{sum(1 for r in non_dd_universe if r['universe_source'] == 'qgm-tw')} TW) "
                  f"→ total {len(universe)}")

        # Step 1-2d (v5.1 母體擴充, 2026-09-18 — notes/site-internal/root/
        # _seat_engine_v5_1_20260918.md §2, knowledge/rule_ledger.md「2026-09-18：
        # 主母體加 Koyfin 大市值來源」列): third ticker source — Koyfin
        # dd_largecap_v5 screen (US, mktcap>=$20B, ROIC LTM>=15, FCF Margin
        # LTM>0) for names with no DD report and not already in QGM. Same
        # non-DD row shape as _smallcap_universe_entries() (reused here via its
        # `source`/`existing_tickers` kwargs, not copy-pasted). Unconditional
        # in dd mode — NOT gated behind --include-non-dd, since this is a
        # population source (a third "who's in the universe" input), not the
        # QGM opt-in switch. Missing xlsx family = universe unchanged (same
        # no-op shape as --universe smallcap's NOT-FOUND path above).
        _largecap_excel = load_latest_excel(family=LARGECAP_XLSX_FAMILY)
        if _largecap_excel is None:
            print(f"  Step 1-2d largecap universe NOT FOUND (family={LARGECAP_XLSX_FAMILY}) "
                  "— skipped, universe unchanged")
        else:
            _largecap_existing = {e["ticker"] for e in universe}
            largecap_universe = _smallcap_universe_entries(
                _largecap_excel, source="largecap-koyfin",
                existing_tickers=_largecap_existing)
            universe = universe + largecap_universe
            print(f"  Step 1-2d largecap universe (xlsx family={LARGECAP_XLSX_FAMILY}): "
                  f"+{len(largecap_universe)} tickers → total {len(universe)}")

        # Step 1-2e (2026-12-04 持有人拍板，knowledge/rule_ledger.md 同日條): 第四個
        # 母體來源＝手動名單 knowledge/dd_screener_manual.json，給沒有完整 DD、
        # 也不在品質池與 Koyfin 大市值篩選裡、但持有人要追蹤的股票（第一檔 OKTA）。
        # 列格式同 largecap（非 DD 列、只加不重複）。EPS 不在 Koyfin 表裡就照既有
        # 路徑改用 yfinance。讀不到檔或格式錯就跳過，母體不變。
        manual_universe = _manual_universe_entries({e["ticker"] for e in universe})
        if manual_universe:
            universe = universe + manual_universe
            print(f"  Step 1-2e manual universe ({MANUAL_UNIVERSE_PATH.name}): "
                  f"+{len(manual_universe)} tickers → total {len(universe)}")

        # Step 1-2f (2026-12-04 持有人拍板，rule_ledger 同日條): 第五個來源＝P10 價格
        # 動能兩條線的現任持股（docs/research/price-momentum/track.json），換倉後自動
        # 進出。持有人知情改掉 P10 事前登記「不進任何清單」那一條。
        p10_universe = _p10_universe_entries({e["ticker"] for e in universe})
        if p10_universe:
            universe = universe + p10_universe
            print(f"  Step 1-2f P10 momentum holdings ({P10_TRACK_PATH.name}): "
                  f"+{len(p10_universe)} tickers → total {len(universe)}")

        # Step 1-2b: P1 — 補機器抽取的 v12 舊 DD 裁決（失敗安全；overlay 缺檔則行為回到現狀）
        ov = apply_verdict_overlay(universe)
        print(f"  Step 1-2  verdict source: dd_meta={ov['dd_meta']} "
              f"overlay_extracted={ov['overlay_extracted']} none={ov['none']} "
              f"(overlay 記錄 {ov['overlay_loaded']}，file 不符跳過 {ov['overlay_stale_skipped']})")

    # Step 3 prep
    qgm_index = load_qgm_index()
    print(f"  Step 3    QGM index: {len(qgm_index)} entries ({sum(1 for s,_ in qgm_index.values() if s=='qgm-us')} US, {sum(1 for s,_ in qgm_index.values() if s=='qgm-tw')} TW)")
    # 2026-09-09 (v3 席位資格): QGM roic_5y_stability.pct_above index — enrich_ticker's
    # durable_5y fallback source when the Excel roic_5y_avg_pct column is absent.
    qgm_durable_index = load_qgm_durability_index()
    print(f"  Step 3    QGM durability index: {len(qgm_durable_index)} entries (roic_5y_stability.pct_above)")

    # DCA §4 EV map → 5Y annualized IRR per ticker (96/98 typical coverage)
    dca_ev_map = collect_dca_ev_map()
    print(f"  Step 3    DCA EV map: {len(dca_ev_map)} tickers (for 5Y IRR column)")

    # DCA Phase A1 moat trend arrows (94/98 typical coverage; dd-meta rarely carries this)
    dca_trend_map = collect_dca_moat_trend_map()
    print(f"  Step 3    DCA moat-trend map: {len(dca_trend_map)} tickers")

    # Screener daily-cron timing snapshot — same source as flow/ath-hunter.html.
    # US tickers join here; TW/JP/EU stay null (screener is US-only).
    if UNIVERSE_MODE == "tw":
        # TW pool: no join against the US screener; every name goes through
        # the yfinance fallback, ranked against the TW screener's tickers.
        screener_timing = {}
        timing_reference = load_tw_timing_reference()
        print(f"  Step 3    TW timing reference (tw_latest.json): {len(timing_reference)} tickers")
    else:
        screener_timing = load_screener_timing_map()
        timing_reference = screener_timing
        print(f"  Step 3    screener timing map: {len(screener_timing)} tickers (for 起漲點 detection)")

    # Identify DD tickers missing from the screener universe and compute their
    # timing fields via a yfinance batch fetch (fallback path).
    all_dd_tickers = [e["ticker"] for e in universe]
    missing_from_screener = [t for t in all_dd_tickers if t not in screener_timing]
    print(f"  Step 3    timing fallback needed: {len(missing_from_screener)} tickers not in screener universe")
    timing_fallback: dict[str, dict] = {}
    if missing_from_screener:
        timing_fallback = compute_yfinance_timing_fallback(missing_from_screener, timing_reference)
        fb_ok = sum(1 for v in timing_fallback.values() if v.get("dist_52w_high_pct") is not None)
        print(f"  Step 3    timing fallback: {fb_ok}/{len(missing_from_screener)} tickers backfilled")

    # Step 0c: v1.7 — load previous month's EPS snapshot for revision momentum.
    # Module-level cache (_PREV_MONTH_SNAPSHOT_CACHE) prevents re-read per ticker.
    prev_snapshot = _load_prev_month_snapshot()
    has_prev = bool(prev_snapshot.get("tickers"))
    if has_prev:
        print(f"  Step 0    EPS prev-month snapshot: {prev_snapshot.get('for_month')} "
              f"({prev_snapshot.get('xlsx_covered', prev_snapshot.get('succeeded', '?'))}"
              f"/{prev_snapshot.get('universe_size', '?')} tickers)")
    else:
        print("  Step 0    EPS prev-month snapshot: not found (revision_dir=新增 for all)")

    # v4 席位引擎 (2026-09-17): ~90-day-back monthly baseline for eps_rev_3m_pct.
    eps_rev_3m_baseline = _load_eps_rev_3m_baseline()
    if eps_rev_3m_baseline.get("tickers"):
        print(f"  Step 0    EPS 3m-revision baseline: {eps_rev_3m_baseline.get('snapshot_date')} "
              f"({len(eps_rev_3m_baseline.get('tickers') or {})} tickers)")
    else:
        print("  Step 0    EPS 3m-revision baseline: not found (eps_rev_3m_pct=None for all)")

    # Step 0d: v1.8 — load EPS estimates Excel (primary EPS source)
    excel_snapshot = load_latest_excel(family=_excel_family())
    # v5.1 largecap pool (2026-09-18): merge the largecap xlsx's Koyfin records
    # (roic/fcf/roic_5y_avg/roic_3y_avg/EPS estimates/...) into excel_snapshot
    # so enrich_ticker()'s excel_snapshot.get(t)/.has(t) lookups (keyed only by
    # ticker, see enrich_ticker() below) see largecap-koyfin rows too — not
    # just DD-universe ones. DD_universe snapshot wins on ticker collisions.
    # dd mode only (the isolated `--universe smallcap` build never touches this
    # third source). Missing family here is silent — Step 1-2d above already
    # printed the one NOT-FOUND line for this family; no need to repeat it.
    if UNIVERSE_MODE == "dd":
        _largecap_excel_for_merge = load_latest_excel(family=LARGECAP_XLSX_FAMILY)
        if _largecap_excel_for_merge is not None:
            if excel_snapshot is None:
                excel_snapshot = _largecap_excel_for_merge
            else:
                _merged_tickers = dict(_largecap_excel_for_merge.tickers)
                _merged_tickers.update(excel_snapshot.tickers)
                excel_snapshot.tickers = _merged_tickers
            print(f"  Step 0    largecap Koyfin snapshot merged into main excel_snapshot: "
                  f"{len(_largecap_excel_for_merge.tickers)} tickers "
                  f"(family={LARGECAP_XLSX_FAMILY}, snapshot {_largecap_excel_for_merge.snapshot_date}, "
                  "DD_universe wins on collision)")
    if excel_snapshot is not None:
        all_dd_tk = [e["ticker"] for e in universe]
        us_adr = {t for t in all_dd_tk if "." not in t}
        # v1.8.3: use alias-aware lookup so 2330.TW resolves to Excel '2330'
        covered = sorted(t for t in all_dd_tk if excel_snapshot.has(t))
        # Exclude SKIP_TICKERS from the "naming mismatch" red callout — those
        # are intentionally dropped at load time (known-bad Koyfin rows), not
        # a naming inconsistency. They still appear in fallback_yf below.
        missing_us = sorted(t for t in us_adr
                            if not excel_snapshot.has(t) and t not in SKIP_TICKERS)
        fallback_yf = sorted(t for t in all_dd_tk if not excel_snapshot.has(t))
        print(f"  Step 0    Excel EPS source: {excel_snapshot.source_file} "
              f"(snapshot {excel_snapshot.snapshot_date}, covers {len(covered)}/{len(all_dd_tk)})")
        if missing_us:
            print(f"  Step 0    Excel missing US/ADR ({len(missing_us)}): {', '.join(missing_us)}")
    else:
        print("  Step 0    Excel EPS source: NOT FOUND in data/eps-estimates/ — all tickers fall back to yfinance")
        missing_us = []
        fallback_yf = [e["ticker"] for e in universe]

    # 2026-10-31：Koyfin roic／fcf 空白時沿用前值（10 天內）。族別與當天合併的來源一致。
    koyfin_carry = None
    if excel_snapshot is not None:
        _carry_families = [_excel_family()]
        if UNIVERSE_MODE == "dd":
            _carry_families.append(LARGECAP_XLSX_FAMILY)
        koyfin_carry = KoyfinCarry(_carry_families, excel_snapshot.snapshot_date)
        global _GM_CARRY
        _GM_CARRY = KoyfinCarry(_carry_families, excel_snapshot.snapshot_date,
                                window_days=GM_CARRY_WINDOW_DAYS)

    # Step 0e: 2026-09-17 — persistent caches for FX-normalized EPS revision
    # (reporting currency + daily FX rate; see eps_fx_normalize.py). Loaded
    # once, mutated in place (thread-safe) inside enrich_ticker, saved back
    # after the enrichment loop below so rebuilds don't re-hit yfinance for
    # tickers/dates already resolved.
    reporting_ccy_cache = load_reporting_currency_cache()
    fx_cache = load_fx_daily_cache()
    print(f"  Step 0    reporting-currency cache: {len(reporting_ccy_cache)} tickers known "
          f"({sum(1 for v in fx_cache.values() for _ in v)} FX rate(s) cached)")

    # 財報錨定上修 (2026-09-17): persistent per-ticker last/next earnings date
    # cache (see get_earnings_calendar() docstring) — same load-once/mutate-
    # in-threads/save-once convention as reporting_ccy_cache/fx_cache above.
    earnings_calendar_cache = load_earnings_calendar_cache()
    print(f"  Step 0    earnings-calendar cache: {len(earnings_calendar_cache)} tickers known")
    if UNIVERSE_MODE == "tw":
        # 2026-10-10: MOPS 董事會通過財報日 for TW names the yfinance cache has
        # no current date for (tw_mops_earnings.py). Sequential, 1.2 s apart,
        # 3-day cache; a network failure serves the cached dates.
        _today_tpe = datetime.now(timezone(timedelta(hours=8))).date()
        _need = [e["ticker"].split(".")[0] for e in universe
                 if tw_mops_earnings.needs_fallback(
                     (earnings_calendar_cache.get(e["ticker"]) or {}).get("last_earnings_date"), _today_tpe)]
        _mops_cache = tw_mops_earnings.load_cache()
        _TW_MOPS_APPROVALS.update(tw_mops_earnings.prefetch(_need, _mops_cache, _today_tpe))
        tw_mops_earnings.save_cache(_mops_cache)
        print(f"  Step 0    MOPS earnings dates: {len(_TW_MOPS_APPROVALS)}/{len(_need)} TW names "
              "without a current yfinance date")
    # 2026-10-08: last fiscal-year-end cache (fiscal-year rollover detection).
    fye_cache = load_fye_cache()
    print(f"  Step 0    fiscal-year-end cache: {len(fye_cache)} tickers known")

    # Step 3.5: daily 5y high — single batched yf.download, fresh today for the
    # ATH spotlight on the main page. Weekly ma.high_250w_price stays for
    # backward compat (entry-state.html consumers); the daily fields live
    # alongside it in the same `ma` sub-object.
    daily_5y_map: dict[str, dict] = {}
    vcp_ohlcv_map: dict[str, dict] = {}
    if not skip_ma:
        daily_5y_map, vcp_ohlcv_map = compute_daily_5y_highs(all_dd_tickers)

    # Step 3 + 4 enrichment, parallel
    print(f"  Step 3-4  enriching (workers={workers}, skip_ma={skip_ma}) ...")
    enriched: list[dict] = []
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {
            ex.submit(enrich_ticker, e, qgm_index, dca_ev_map, dca_trend_map, screener_timing, timing_fallback, skip_ma, ma_cache, quality_cache, prev_snapshot, excel_snapshot, qgm_durable_index, reporting_ccy_cache, fx_cache, eps_rev_3m_baseline, earnings_calendar_cache, fye_cache, koyfin_carry): e["ticker"]
            for e in universe
        }
        for i, fut in enumerate(as_completed(futs), 1):
            t = futs[fut]
            try:
                row = fut.result()
                enriched.append(row)
            except Exception as exc:
                print(f"    ERR {t}: {exc}", file=sys.stderr)
            if i % 10 == 0 or i == len(futs):
                elapsed = time.time() - t0
                print(f"    [{i:>3}/{len(futs)}] {elapsed:.0f}s")

    # Step 4.35 (2026-10-21): 近期財報修正——財報公布後第 1、2 天的 EPS 預估逐日變化，
    # 讀每日快照（data/eps-estimates/daily/）。研究檢視，不進任何分數。
    _pe_asof = excel_snapshot.snapshot_date if excel_snapshot else None
    _pe_years = condition_calendar_years(_pe_asof) if _pe_asof else None
    _pe_daily = _load_all_daily_snapshots()
    post_earn = {"tracks": {}, "recent": [], "no_baseline": []}
    if _pe_years:
        post_earn = eps_daily.compute_post_earnings_tracks(
            enriched, daily_snapshots=_pe_daily, years=_pe_years, now_utc=datetime.now(timezone.utc),
            market_for=lambda r: _market_of_ticker(r["ticker"]),
            currency_for=lambda t: (reporting_ccy_cache.get(t) or {}).get("currency"),
            fx_for=lambda c, d: get_fx_rate(c, d, fx_cache))
    for _row in enriched:
        _tr = post_earn["tracks"].get(_row["ticker"])
        if _tr:
            _row["post_earnings_track"] = _tr
    print(f"  [post-earnings] daily snapshots {len(_pe_daily)}, recent reporters with a baseline "
          f"{len(post_earn['recent'])}, without a baseline {len(post_earn['no_baseline'])}")

    # Step 4.4: persist the reporting-currency / FX caches (new tickers/dates
    # resolved during this run) — best-effort, never blocks the build.
    if not dry_run:
        try:
            save_reporting_currency_cache(reporting_ccy_cache)
            save_fx_daily_cache(fx_cache)
        except Exception as exc:
            print(f"  WARN: failed to save FX/reporting-currency cache: {exc}", file=sys.stderr)
        try:
            save_earnings_calendar_cache(earnings_calendar_cache)
        except Exception as exc:
            print(f"  WARN: failed to save earnings-calendar cache: {exc}", file=sys.stderr)
        try:
            save_fye_cache(fye_cache)
        except Exception as exc:
            print(f"  WARN: failed to save fiscal-year-end cache: {exc}", file=sys.stderr)

    # Second chance for rows that came back empty (mostly rate-limit casualties
    # of the parallel pass): single-threaded, after the load has died down.
    _ya_miss = [r for r in enriched if r.get("eps_year_ago_source") is None]
    if _ya_miss:
        time.sleep(20)
        for r in _ya_miss:
            got = _fetch_year_ago_light(_yf_ticker_for_ma(r["ticker"]))
            if got.get("eps_year_ago") is not None:
                r.update(got)
                r["eps_year_ago_source"] = "yfinance"
    _ya_src = [r.get("eps_year_ago_source") for r in enriched]
    print(f"  [eps_year_ago] fetched {_ya_src.count('yfinance')}, "
          f"carried {_ya_src.count('carried')}, missing {_ya_src.count(None)} "
          f"(of {len(enriched)})")

    # 2026-10-08: fiscal-year rollover summary per revision window.
    for _pfx, _label in (("eps_revision", "1m"), ("eps_rev_3m", "3m"),
                         ("eps_rev_since_earnings", "since-earnings")):
        _st = [(r.get(f"{_pfx}_fy_shift_status") or "n/a") for r in enriched]
        print(f"  [fy-shift] {_label}: "
              f"shifted={sum(x.startswith('shifted') for x in _st)} "
              f"(numbers_disagree={sum('numbers_disagree' in x for x in _st)}, "
              f"heuristic={sum(x.startswith('shifted') and x.endswith('_heuristic') for x in _st)}) "
              f"ambiguous={sum(x.startswith('ambiguous') for x in _st)} "
              f"unknown={sum(x == 'unknown' for x in _st)}")

    # Step 4.5: merge daily 5y high fields into ma sub-object (post-enrich so
    # we don't widen enrich_ticker's signature). For tickers whose daily fetch
    # failed, leave keys absent — FE renders the spotlight conservatively.
    if daily_5y_map:
        for row in enriched:
            d5y = daily_5y_map.get(row.get("ticker"))
            if d5y and isinstance(row.get("ma"), dict):
                row["ma"].update(d5y)

    # Step 4.55 (v5 席位引擎, 2026-09-17): 全歷史還原權息新高（ath_adj_price/
    # ath_adj_date/dist_ath_pct/ath_source）——v5 timing_lamp() 板機的原料，見
    # compute_ath_highs() docstring／knowledge/rule_ledger.md「v5 席位引擎」列。
    # 用剛合併好的 ma.price（週線快取為準）當現價，skip_ma 時兩者皆缺、整段略過
    # （同 daily_5y_map 慣例：快照測試不需要真的打網路）。
    if not skip_ma:
        price_map = {row.get("ticker"): (row.get("ma") or {}).get("price") for row in enriched}
        try:
            ath_map = compute_ath_highs(all_dd_tickers, price_map, daily_5y_map)
        except Exception as exc:   # noqa: BLE001 — ATH is additive, never abort the build
            print(f"  WARN: compute_ath_highs failed (non-fatal): {exc}", file=sys.stderr)
            ath_map = {}
        if ath_map:
            for row in enriched:
                d_ath = ath_map.get(row.get("ticker"))
                if d_ath and isinstance(row.get("ma"), dict):
                    row["ma"].update(d_ath)

    # Step 4.57 (VCP depth 1, 2026-09-18 — see notes/site-internal/root/
    # _seat_engine_v5_1_20260918.md §3 / knowledge/rule_ledger.md「VCP 深度 1」
    # 列): tag-and-sort only, must run after the ma.dist_ath_pct merge just
    # above (compute_vcp_tag()'s scope decision reads it) and reuses
    # vcp_ohlcv_map from compute_daily_5y_highs() — no third universe-wide
    # download. Runs for both dd/smallcap universes (same main() body, no
    # UNIVERSE_MODE gate) and even when skip_ma=True (every row just gets
    # vcp_scope=None, same "no data yet" shape a snapshot test expects).
    vcp_scope_counts = Counter()
    for row in enriched:
        ticker = row.get("ticker")
        dist_ath = (row.get("ma") or {}).get("dist_ath_pct")
        try:
            vcp_tag = compute_vcp_tag(dist_ath, vcp_ohlcv_map.get(ticker))
        except Exception as exc:   # noqa: BLE001 — VCP is additive, never abort the build
            print(f"  WARN: compute_vcp_tag failed for {ticker} (non-fatal): {exc}", file=sys.stderr)
            vcp_tag = compute_vcp_tag(None, None)
        row.update(vcp_tag)
        vcp_scope_counts[vcp_tag["vcp_scope"]] += 1
    print(f"  Step 4.57 VCP: computed {vcp_scope_counts.get('computed', 0)}／"
          f"far_from_ath {vcp_scope_counts.get('far_from_ath', 0)}／"
          f"insufficient_bars {vcp_scope_counts.get('insufficient_bars', 0)}／"
          f"no_ath_data {vcp_scope_counts.get(None, 0)}")

    # Step 4.58: EPS 上修 × 本益比壓縮（研究清單）。沿用 Step 3.5 同一批 5 年日線
    # 收盤價（ohlcv_map，auto_adjust），不另抓；skip_ma 時價格為空，只留 EPS 欄位。
    pec_n = Counter()
    for row in enriched:
        try:
            pc = compute_pe_compression(
                row, (vcp_ohlcv_map.get(row.get("ticker")) or {}).get("close"),
                excel_snapshot.snapshot_date if excel_snapshot else None)
        except Exception as exc:   # noqa: BLE001 — additive, never abort the build
            print(f"  WARN: pe_compression failed for {row.get('ticker')} (non-fatal): {exc}", file=sys.stderr)
            row.pop("_eps_rev_since_earnings_fy", None); row.pop("_eps_rev_3m_fy", None)
            continue
        if pc["match"]:
            pec_n["/".join(pc["match_windows"])] += 1
    print(f"  Step 4.58 PE compression match: {dict(pec_n)}")

    # Step 4.6 (v1.9, v14.3 F4): AR Live — recompute the §11.5 asymmetry ratio
    # at today's price for reports that emit bull/bear targets + probabilities.
    # ar_live = (p_bull × upside%) / (p_bear × downside%); breakout_watch fires
    # when a runway-🟢, moat-not-↓ name's pullback pushes ar_live ≥ 4 — the
    # "觀望等回檔" verdict becomes a standing order instead of a memory item.
    ar_live_count = watch_count = 0
    for row in enriched:
        row["ar_live"] = None
        row["breakout_watch"] = False
        price = (row.get("ma") or {}).get("price")
        vals = (price, row.get("bull_5y_price"), row.get("bear_5y_price"),
                row.get("p_bull_pct"), row.get("p_bear_pct"))
        if not all(isinstance(v, (int, float)) and v > 0 for v in vals):
            continue
        price, bull, bear, p_b, p_br = vals
        up, down = bull / price - 1, 1 - bear / price
        if up <= 0 or down <= 0:
            continue  # price outside [bear, bull] band — scenario tree stale, skip
        row["ar_live"] = round((p_b * up) / (p_br * down), 1)
        ar_live_count += 1
        if (row["ar_live"] >= 4
                and row.get("runway_post_y5") == "🟢"
                and row.get("moat_trend") != "↓"):
            row["breakout_watch"] = True
            watch_count += 1
    print(f"  Step 4.6  AR Live: {ar_live_count} tickers computed, {watch_count} on breakout watch")

    # Step 4.7: 正不對稱三級標記（◆/★★/★）— 純機械描述器，須在 ar_live 算完後跑。
    # 單一權威實作在 compute_asym_flag（門檻與 PREREG 見該 docstring + rule_ledger）。
    asym_counts = Counter()
    for row in enriched:
        row["asym_flag"] = compute_asym_flag(row)
        asym_counts[row["asym_flag"]] += 1
    print(f"  Step 4.7  Asym flags: ◆={asym_counts.get('◆', 0)} "
          f"★★={asym_counts.get('★★', 0)} ★={asym_counts.get('★', 0)}")

    # Step 4.8 (2026-09-22): FunnelRank v2 — 四層側寫逐層排序法, replaces v1
    # as the default sort key (v1 fields kept, computed above, unchanged).
    # Must run over the full `enriched` population (population percentiles),
    # so it runs once here rather than per-ticker inside enrich_ticker().
    # 護城河不進排序；護城河三題制已於 2026-09-22 放棄，不再有任何護城河
    # 顯示欄位，故此處不印 moat 覆蓋統計行（已無 summary 欄位可印）。
    funnel_v2_summary = compute_funnel_v2(enriched)
    print(f"  Step 4.8  FunnelRank v2: ranked={funnel_v2_summary['ranked_count']} "
          f"veto={funnel_v2_summary['veto_count']} "
          f"insufficient={funnel_v2_summary['insufficient_count']} "
          f"(of {funnel_v2_summary['universe_size']})")

    # Step 5: sort (pass/fail already computed above)
    enriched.sort(key=_sort_key)

    # Source-tag breakdown
    src_counts = Counter(s["quality_source"] for s in enriched)
    print(f"  Step 5    quality sources: {dict(src_counts)}")
    ma_fresh = sum(1 for s in enriched if (s.get("ma") or {}).get("price") is not None and not s.get("ma_from_cache"))
    ma_cached = sum(1 for s in enriched if s.get("ma_from_cache"))
    ma_missing = len(enriched) - ma_fresh - ma_cached
    print(f"  Step 5    MA snapshot: fresh={ma_fresh} cached={ma_cached} missing={ma_missing}")
    yf_rows = [s for s in enriched if (s.get("quality_source") or "").startswith("yfinance")]
    q_cached = sum(1 for s in yf_rows if s.get("quality_from_cache"))
    q_wipe = sum(1 for s in yf_rows if all(s.get(k) is None for k in _QUALITY_FIELDS))
    q_fresh = len(yf_rows) - q_cached - q_wipe
    print(f"  Step 5    quality (yfinance path): fresh={q_fresh} cached={q_cached} wiped={q_wipe} (of {len(yf_rows)})")
    # 2026-09-09: koyfin-xlsx rows — relabeled by the roic/fcf Excel override in
    # enrich_ticker(), doesn't overlap with the yfinance/QGM buckets above.
    koyfin_rows = [s for s in enriched if s.get("quality_source") == "koyfin-xlsx"]
    if koyfin_rows:
        k_roic = sum(1 for s in koyfin_rows if s.get("roic") is not None)
        k_fcf = sum(1 for s in koyfin_rows if s.get("fcf") is not None)
        print(f"  Step 5    quality (koyfin-xlsx path): rows={len(koyfin_rows)} roic={k_roic} fcf={k_fcf}")
        k_carried = [s["ticker"] for s in koyfin_rows if s.get("quality_koyfin_carried")]
        if k_carried:
            print(f"  Step 5    quality (koyfin 前值沿用): {len(k_carried)} 檔 — {', '.join(k_carried)}")
    print(f"  Step 5    pass distribution: pass5={sum(1 for s in enriched if s['pass_count']==5)} "
          f"pass4={sum(1 for s in enriched if s['pass_count']==4)} "
          f"pass3={sum(1 for s in enriched if s['pass_count']==3)}")

    # 選股系統 v3 (2026-09): universe composition banner — DD vs 待DD (QGM
    # 品質池、dd_status="none") 拆開列印，避免 universe_size 單一數字讓人誤以為
    # 全數都是 DD 報告。
    dd_status_counts = Counter(s.get("dd_status") for s in enriched)
    print(f"  Step 5    universe composition: DD={dd_status_counts.get('dd', 0)} "
          f"待DD={dd_status_counts.get('none', 0)} (total {len(enriched)})")

    # Summary
    pass_counts = Counter(s["pass_count"] for s in enriched)
    no_data = sum(
        1 for s in enriched
        if all(s.get(c["key"]) is None for c in CRITERIA)
    )
    summary = {
        "pass_5":  pass_counts.get(5, 0),
        "pass_4":  pass_counts.get(4, 0),
        "pass_3":  pass_counts.get(3, 0),
        "pass_lt3": sum(v for k, v in pass_counts.items() if k < 3),
        "no_data": no_data,
    }

    # 2026-09-16: ROIC decomposition summary — counts per quadrant, coverage
    # of the incremental-ROIC module, and how many hit "資本縮減" (capital
    # shrank over the 3Y window, e.g. buybacks, so incremental ROIC is
    # undefined). See compute_roic_decomposition().
    quadrant_counts = Counter(s.get("roic_quadrant_code") for s in enriched if s.get("roic_quadrant_code"))
    roic_decomp_summary = {
        "quadrant_hh": quadrant_counts.get("HH", 0),
        "quadrant_hl": quadrant_counts.get("HL", 0),
        "quadrant_lh": quadrant_counts.get("LH", 0),
        "quadrant_ll": quadrant_counts.get("LL", 0),
        "incremental_roic_count": sum(1 for s in enriched if s.get("incremental_roic_pct") is not None),
        "capital_shrink_count": sum(1 for s in enriched if s.get("incremental_roic_note") == "資本縮減"),
    }

    # 2026-09-17: fundamental gates summary — counts per quality_veto_level /
    # decline_signal_light, plus three momentum/valuation flag tallies. See
    # compute_fundamental_gates().
    veto_level_counts = Counter(s.get("quality_veto_level") for s in enriched if s.get("quality_veto_level"))
    decline_light_counts = Counter(s.get("decline_signal_light") for s in enriched if s.get("decline_signal_light"))
    fundamental_gates_summary = {
        "veto_level_maintain": veto_level_counts.get("維持", 0),
        "veto_level_downgrade": veto_level_counts.get("降一級", 0),
        "veto_level_reject": veto_level_counts.get("拒絕", 0),
        "decline_light_green": decline_light_counts.get("🟢", 0),
        "decline_light_yellow": decline_light_counts.get("🟡", 0),
        "decline_light_red": decline_light_counts.get("🔴", 0),
        "decline_light_black": decline_light_counts.get("⛔", 0),
        "pe_vs_5y_high_count": sum(1 for s in enriched if s.get("pe_vs_5y_x") is not None and s["pe_vs_5y_x"] > 1.5),
        "rsi_overheated_count": sum(1 for s in enriched if s.get("rsi14") is not None and s["rsi14"] > 70),
        "return_6m_blocked_count": sum(1 for s in enriched if s.get("return_6m_gate") == "擋下"),
    }

    # 2026-09-17: FunnelRank gate summary — counts for the two new hard/soft
    # processes wired into compute_funnel_rank() (veto_decline_signal /
    # funnel_cap_quality by level / quality_cap_overridden_by_revision).
    quality_cap_level_counts = Counter(
        s.get("funnel_cap_quality_level") for s in enriched if s.get("funnel_cap_quality")
    )
    funnel_gate_summary = {
        "veto_decline_signal_count": sum(1 for s in enriched if s.get("veto_decline_signal")),
        "quality_cap_reject_count": quality_cap_level_counts.get("拒絕", 0),
        "quality_cap_downgrade_count": quality_cap_level_counts.get("降一級", 0),
        "quality_cap_overridden_by_revision_count": sum(
            1 for s in enriched if s.get("quality_cap_overridden_by_revision")
        ),
    }

    # Build final document
    tz_taipei = timezone(timedelta(hours=8))
    now = datetime.now(tz_taipei)
    doc = {
        # v1.3: + FunnelRank (漏斗綜合排序分) per stock — funnel_rank + 3 sub-scores
        # (quality_gate / moat_score_adj / revision_score) + veto/cap/partial flags
        # + peg_fallback. v1 fields kept as legacy (see dd_screener_schema.md v1.3).
        # v1.4 (2026-09-22): + FunnelRank v2 (四層側寫逐層排序法：品質→引擎→
        # 落差→價格)。護城河不進排序；護城河三題制已於 2026-09-22 放棄，不
        # 再有任何護城河顯示欄位。funnel_v2_rank is now the default sort key
        # (ascending, None sinks). See dd_screener_schema.md v1.4 and
        # notes/site-internal/root/_funnel_v2_design_20260922.md.
        "schema_version": "1.4",
        "run_timestamp": now.isoformat(timespec="seconds"),
        "as_of": now.strftime("%Y-%m-%d"),
        "universe_size": len(enriched),
        "default_preset": "MLB",
        "criteria": CRITERIA,
        "presets": PRESETS,
        "default_filter": DEFAULT_FILTER,
        # v1.3: FunnelRank weights/mapping surfaced for the FE methodology panel
        # and audit (per-row sub-scores are computed from these constants).
        # v1 legacy — kept one version for comparison, no longer the default sort.
        "funnel_config": {
            "weights": FUNNEL_WEIGHTS,
            "quality_map": FUNNEL_QUALITY_MAP,
            "forgivable_fails": sorted(FUNNEL_FORGIVABLE_FAILS),
            "moat_trend_mult": FUNNEL_MOAT_TREND_MULT,
            "revision_fy_weights": FUNNEL_REVISION_FY_WEIGHTS,
            "revision_threshold_pct": FUNNEL_REVISION_THRESHOLD,
            "moat_down_cap": FUNNEL_MOAT_DOWN_CAP,
            # 2026-09-17: 體質五項 veto 併入 FunnelRank 的兩個軟性封頂值。
            "quality_reject_cap": FUNNEL_QUALITY_REJECT_CAP,
            "quality_downgrade_cap": FUNNEL_QUALITY_DOWNGRADE_CAP,
        },
        # v1.4 (2026-09-22): FunnelRank v2 layer config + build-time summary
        # counts, for the FE methodology panel + QA. Per-row fields (funnel_v2_
        # rank/tiers/profile/median/top_tier_count/veto/note) live on each
        # stocks[] entry — see compute_funnel_v2(). 護城河不進排序；護城河
        # 三題制已於 2026-09-22 放棄，不再有任何護城河顯示欄位。
        "funnel_v2_config": funnel_v2_summary["layer_config"],
        "funnel_v2_summary": {k: v for k, v in funnel_v2_summary.items() if k != "layer_config"},
        "summary": summary,
        "roic_decomp_summary": roic_decomp_summary,
        "fundamental_gates_summary": fundamental_gates_summary,
        "funnel_gate_summary": funnel_gate_summary,
        # 2026-10-21: 近期財報修正（第 k 天＝財報後第 k 個交易日收盤之後的第一份每日快照）
        "post_earnings_recent": {
            "as_of": now.strftime("%Y-%m-%d"),
            "window_sessions": eps_daily.POST_EARNINGS_WINDOW_SESSIONS,
            "years": list(_pe_years) if _pe_years else None,
            "daily_snapshot_count": len(_pe_daily),
            "daily_snapshot_first": min(_pe_daily) if _pe_daily else None,
            "daily_snapshot_last": max(_pe_daily) if _pe_daily else None,
            "no_baseline_count": len(post_earn["no_baseline"]),
            "rows": post_earn["recent"],
        },
        "stocks": enriched,
    }
    if UNIVERSE_MODE == "tw":
        # TW pool: Koyfin EPS / money columns are USD, Last Price / targets are
        # TWD. The revision math above ran in USD against the USD snapshot;
        # EPS display fields now move to TWD at one rate (same date as the
        # xlsx), with the Koyfin USD values kept in *_usd_orig.
        _twd = get_fx_rate("TWD", excel_snapshot.snapshot_date, fx_cache) if excel_snapshot else None
        _n_conv = _tw_eps_to_local(doc.get("stocks", []), _twd)
        doc["universe_mode"] = "tw"
        doc["display_fx"] = {
            "currency": "TWD",
            "local_per_usd": round(_twd, 4) if _twd else None,
            "as_of": excel_snapshot.snapshot_date if excel_snapshot else None,
            "applies_to": "eps_fy_curr / eps_fy_next / eps_fy3 converted from Koyfin USD; *_usd_orig keeps USD",
            "rows_converted": _n_conv,
        }
        doc["tw_listing"] = dict(_TW_LISTING_REPORT)
    # v1.8: surface Excel provenance + diff for the FE banner
    if excel_snapshot is not None:
        doc["eps_estimates_source"] = {
            "snapshot_date": excel_snapshot.snapshot_date,
            "source_file": excel_snapshot.source_file,
            "coverage_count": len([t for t in (e["ticker"] for e in universe)
                                    if excel_snapshot.has(t)]),
            "missing_us_adr_tickers": missing_us,
            "fallback_yfinance_tickers": fallback_yf,
        }
    else:
        doc["eps_estimates_source"] = {
            "snapshot_date": None,
            "source_file": None,
            "coverage_count": 0,
            "missing_us_adr_tickers": [],
            "fallback_yfinance_tickers": fallback_yf,
        }

    print(f"\n  ✓ Elapsed: {time.time()-t0:.0f}s")

    out_path = _output_path()
    if dry_run:
        print(f"  (dry-run) skipping write to {out_path}")
    else:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"  ✓ Wrote {out_path} ({out_path.stat().st_size:,} bytes)")

    return doc


def main() -> None:
    global UNIVERSE_MODE
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--top", type=int, default=None, help="Limit to first N tickers (smoke test)")
    p.add_argument("--no-ma", action="store_true", help="Skip MA fetch (faster smoke)")
    p.add_argument("--dry-run", action="store_true", help="Don't write latest.json")
    p.add_argument("--workers", type=int, default=8, help="Concurrent yfinance fetchers (default 8)")
    p.add_argument("--include-non-dd", action="store_true",
                   help="選股系統 v2: also carry QGM quality-pool tickers with no DD "
                        "(dd_status=none). Default OFF — CI/prod behaviour unchanged "
                        "until deliberately flipped on.")
    p.add_argument("--universe", choices=["dd", "smallcap", "tw"], default="dd",
                   help="v5 smallcap pool (2026-09-17): 'smallcap' builds the second "
                        "Koyfin universe (dd_smallcap watchlist screen, $1-20B / "
                        "ROIC>=15 / FCF>=10) from its own xlsx family, with no DD pool "
                        "/ QGM assumptions, writing to docs/dd-screener/smallcap/ "
                        "instead of the main latest.json. Default 'dd' = unchanged "
                        "behaviour (--include-non-dd still applies only to 'dd'). "
                        "'tw' (2026-10-09) builds the TW Koyfin pool (dd_tw watchlist, "
                        "DD_tw_EPS_estimates_ family) into docs/dd-screener/tw/.")
    args = p.parse_args()
    UNIVERSE_MODE = args.universe
    if UNIVERSE_MODE == "tw":
        _apply_tw_cash_criteria()
        _apply_tw_growth_criterion()
    build(top_n=args.top, skip_ma=args.no_ma, dry_run=args.dry_run, workers=args.workers,
          include_non_dd=args.include_non_dd)

    # Discovery pool refresh (v2.4 chain): "ID 標 🔴 核心受益但尚未建 DD" 名單
    # → docs/dd-screener/discovery_pool.json，供 /dd-screener/ 折疊區塊渲染。
    # 純本地掃描（id-meta + DD 檔名），不碰網路；失敗只 warn 不 abort（同
    # yfinance-failure 政策 — screener 主表永遠優先）。DD-report-only enrichment
    # (scans docs/dd/) — skip for the smallcap universe, which has no DD reports
    # and must never touch the main discovery_pool.json artifact.
    if not args.dry_run and args.universe == "dd":
        try:
            from list_breakout_candidates import write_pool
            pool_path = write_pool()
            print(f"  ✓ Discovery pool refreshed: {pool_path}")
        except Exception as exc:  # noqa: BLE001
            print(f"  ⚠ Discovery pool refresh failed (non-fatal): {exc}", file=sys.stderr)


if __name__ == "__main__":
    main()
