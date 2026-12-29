#!/usr/bin/env python3
"""美股寬名單 -> docs/dd-screener/us-wide/latest.json（2026-12-18）。

來源：data/eps-estimates/DD_us_wide_EPS_estimates_*.xlsx（Koyfin watchlist dd_us_wide：
早報創高母體 918 檔〔S&P 500＋400＋Nasdaq-100〕扣掉已在 dd_screener／dd_smallcap／
dd_largecap 的名字；koyfin_families.py 的 family `us_wide`）。

用途：個股基本面層（notes/site-internal/root/_homework_fundamentals_plan_20261218.md 第 2 步）
與早報功課頁查 EPS／ROIC。**不進席位／stages／FunnelRank／dd-screener 頁，不排名。**
欄位名與 docs/dd-screener/latest.json 相同。

口徑：
  - EPS：Koyfin 美元，原樣。
  - eps_fy1_fy3_cagr_pct：build_dd_screener._koyfin_eps_growth(rec, "fy1_fy3")。
  - roic／roic_5y_avg_pct：xlsx ROIC (LTM)／ROIC (5YAVG)。
  - eps_year_ago：yfinance earnings_estimate 0y.yearAgoEps；同財年沿用上一份 us-wide，
    再退到主名單 latest.json、smallcap/latest.json，只對缺的抓（沿用 build_tw_wide_eps 的做法）。

python3.12 執行。失敗時 exit 非 0（koyfin_refresh_all.py 把這一步當不擋推送的步驟）。
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from build_tw_wide_eps import (ROIC_DECOMP_KEYS, YA_FETCH_GAP, _load_json, gate_fields,  # noqa: E402
                               pick_year_ago, seed_fye_cache)  # noqa: E402

ROOT = SCRIPTS_DIR.parent
DATA_DIR = ROOT / "data" / "eps-estimates"
OUT_PATH = ROOT / "docs" / "dd-screener" / "us-wide" / "latest.json"
MAIN_PATHS = (ROOT / "docs" / "dd-screener" / "latest.json",
              ROOT / "docs" / "dd-screener" / "smallcap" / "latest.json")
# 名稱與產業只在本機有（早報 repo 的母體檔）；讀不到就留代號。
GICS_PATH = Path.home() / "morning-briefing" / "data" / "us_universe_gics.json"
FAMILY_PREFIX = "DD_us_wide_EPS_estimates_"
SCHEMA_VERSION = "1.0"
NOTE = ("美股寬名單：早報創高母體（S&P 500＋400＋Nasdaq-100）中不在 dd-screener 三份 Koyfin 名單的股票；"
        "只供個股基本面層與早報查數字，不進席位／stages／FunnelRank，不排名。EPS 為 Koyfin 美元，"
        "eps_year_ago 為 yfinance 實際值。")


def load_names(path: Path = GICS_PATH) -> dict:
    try:
        rows = json.loads(path.read_text(encoding="utf-8")).get("tickers") or []
    except (OSError, ValueError):
        return {}
    return {r["ticker"]: r for r in rows if r.get("ticker")}


# 2026-12-18 加名單時確認過的三檔（母體檔讀不到時也換得回來）。
KOYFIN_DOTLESS = {"BRKB": "BRK.B", "BFB": "BF.B", "MOGA": "MOG.A"}
# Koyfin 的 EPS 預估是 A 股一股的數字；B 股＝A 股 ÷ 1,500（去年實際 EPS 來自 yfinance，是 B 股）。
EPS_PER_SHARE_DIVISOR = {"BRK.B": 1500}


def to_site_ticker(koyfin_ticker: str, names: dict) -> str:
    """Koyfin 把 B 股的點拿掉（BRKB、BFB、MOGA）。母體檔有點的版本（BRK.B）就換回來。"""
    t = koyfin_ticker
    if t in KOYFIN_DOTLESS:
        return KOYFIN_DOTLESS[t]
    if t in names or len(t) < 2:
        return t
    dotted = t[:-1] + "." + t[-1]
    return dotted if dotted in names else t


def build_row(ticker: str, rec: dict, meta: dict | None, ya: dict, fiscal_year_end, growth_fn,
              decomp_fn=None, gates_fn=None) -> dict:
    meta = meta or {}
    div = EPS_PER_SHARE_DIVISOR.get(ticker)
    if div:
        rec = dict(rec)
        for k in ("fy1", "fy2", "fy3"):
            if rec.get(k) is not None:
                rec[k] = round(rec[k] / div, 2)
    row = {
        "ticker": ticker,
        "name": meta.get("name") or ticker,
        "sector": meta.get("sector"),
        "index_tier": meta.get("tier"),
        "roic": rec.get("roic_pct"),
        "roic_5y_avg_pct": rec.get("roic_5y_avg_pct"),
        "eps_fy_curr": rec.get("fy1"),
        "eps_fy_next": rec.get("fy2"),
        "eps_fy3": rec.get("fy3"),
        "eps_fy1_fy3_cagr_pct": growth_fn(rec, "fy1_fy3"),
        "eps_year_ago": ya.get("eps_year_ago"),
        "eps_year_ago_fye": ya.get("eps_year_ago_fye"),
        "eps_year_ago_source": ya.get("eps_year_ago_source"),
        "fiscal_year_end": fiscal_year_end,
        "eps_display_currency": "USD",
    }
    if decomp_fn is not None:
        d = decomp_fn(rec, rec.get("roic_pct"))
        for k in ROIC_DECOMP_KEYS:
            row[k] = d.get(k)
    if gates_fn is not None:
        row.update(gate_fields(rec, row.get("roic_quadrant_code"), rec.get("fy1"), gates_fn))
    return row


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--xlsx", type=Path, default=None, help="指定 xlsx（預設：最新一份）")
    ap.add_argument("--out", type=Path, default=OUT_PATH)
    ap.add_argument("--no-network-year-ago", action="store_true",
                    help="只用快取沿用 eps_year_ago，不打 yfinance（測試用）")
    args = ap.parse_args()

    import build_dd_screener as bds
    import load_eps_estimates_xlsx as leex
    from eps_fy_shift import _taipei_today, get_last_fye, load_fye_cache

    xlsx = args.xlsx or leex.find_latest_excel(DATA_DIR, FAMILY_PREFIX)
    if not xlsx:
        print(f"ERROR: no {FAMILY_PREFIX}*.xlsx under {DATA_DIR}", file=sys.stderr)
        return 2
    snap = leex.load_excel(xlsx)
    tickers = sorted(snap.tickers)
    print(f"[us-wide] {xlsx.name}: {len(tickers)} rows, snapshot {snap.snapshot_date}")

    names = load_names()
    prev = _load_json(args.out)
    mains = [_load_json(p) for p in MAIN_PATHS]
    prev_rows = [("carried", bds.load_prev_year_ago(args.out))]
    prev_rows += [("carried_main", bds.load_prev_year_ago(p)) for p in MAIN_PATHS]
    fye_cache = seed_fye_cache(load_fye_cache(), prev, *mains)
    today = _taipei_today()
    last_net = [0.0]

    def paced(fn, *a):
        wait = YA_FETCH_GAP - (time.time() - last_net[0])
        if wait > 0:
            time.sleep(wait)
        try:
            return fn(*a)
        finally:
            last_net[0] = time.time()

    def fetch(ticker):
        return {} if args.no_network_year_ago else bds._fetch_year_ago_light(ticker)

    t0 = time.time()
    stocks = []
    for k in tickers:
        t = to_site_ticker(k, names)
        yf_t = t.replace(".", "-")   # BRK.B -> BRK-B（yfinance 寫法）
        hit = fye_cache.get(t) or fye_cache.get(yf_t) or {}
        stale = not hit.get("last_fye") or bds._fye_to_date(hit.get("checked")) is None
        if not stale:
            stale = (today - bds._fye_to_date(hit["checked"])).days >= 180
        last_fye = (hit.get("last_fye") if not stale or args.no_network_year_ago
                    else paced(get_last_fye, yf_t, yf_t, fye_cache))
        cur_fye = bds.year_ago_fye(last_fye, today) if last_fye else None
        ya = pick_year_ago(t, t, cur_fye, prev_rows, lambda _t: paced(fetch, yf_t), bds.decide_year_ago_carry)
        stocks.append(build_row(t, snap.tickers[k], names.get(t), ya, last_fye, bds._koyfin_eps_growth,
                                bds.compute_roic_decomposition, bds.compute_fundamental_gates))

    src = [s["eps_year_ago_source"] for s in stocks]
    now = datetime.now(timezone(timedelta(hours=8)))
    doc = {
        "schema_version": SCHEMA_VERSION,
        "run_timestamp": now.isoformat(timespec="seconds"),
        "as_of": snap.snapshot_date,
        "universe_mode": "us_wide",
        "universe_size": len(stocks),
        "note": NOTE,
        "eps_estimates_source": {"snapshot_date": snap.snapshot_date, "source_file": xlsx.name},
        "eps_year_ago_summary": {k or "none": src.count(k) for k in dict.fromkeys(src)},
        "stocks": stocks,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"[us-wide] wrote {args.out} universe={len(stocks)} year_ago={doc['eps_year_ago_summary']} "
          f"({time.time() - t0:.0f}s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
