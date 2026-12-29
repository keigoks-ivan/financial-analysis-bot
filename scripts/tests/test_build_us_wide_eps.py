"""2026-12-18 美股寬名單 build_us_wide_eps.py：欄位、CAGR、year-ago 沿用。純函式，不碰網路。"""
from __future__ import annotations

import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import build_dd_screener as bds  # noqa: E402
import build_us_wide_eps as bu  # noqa: E402

REC = {"fy1": 3.38, "fy2": 4.56, "fy3": 5.82, "roic_pct": 18.5, "roic_5y_avg_pct": 16.2}
META = {"ticker": "ABT", "name": "Abbott Laboratories", "sector": "Health Care", "tier": "sp500"}


def test_build_row_fields_usd_unchanged():
    ya = {"eps_year_ago": 2.9, "eps_year_ago_fye": "2025-12-31", "eps_year_ago_source": "yfinance"}
    row = bu.build_row("ABT", REC, META, ya, "2025-12-31", bds._koyfin_eps_growth)
    assert row["name"] == "Abbott Laboratories" and row["sector"] == "Health Care"
    assert (row["eps_fy_curr"], row["eps_fy_next"], row["eps_fy3"]) == (3.38, 4.56, 5.82)
    assert row["roic"] == 18.5 and row["roic_5y_avg_pct"] == 16.2
    assert row["eps_fy1_fy3_cagr_pct"] == 31.22
    assert row["eps_display_currency"] == "USD"
    assert row["eps_year_ago"] == 2.9 and row["fiscal_year_end"] == "2025-12-31"


def test_build_row_without_meta_keeps_ticker():
    row = bu.build_row("KOD", {"fy1": None, "fy2": None, "fy3": None}, None, {}, None, bds._koyfin_eps_growth)
    assert row["name"] == "KOD" and row["eps_fy1_fy3_cagr_pct"] is None


def test_load_names_missing_file(tmp_path):
    assert bu.load_names(tmp_path / "nope.json") == {}


def test_dotless_class_shares_mapped_back():
    assert bu.to_site_ticker("BRKB", {}) == "BRK.B"
    assert bu.to_site_ticker("XYZB", {"XYZ.B": {}}) == "XYZ.B"
    assert bu.to_site_ticker("ABT", {"ABT": {}}) == "ABT"
    assert bu.to_site_ticker("ABNB", {}) == "ABNB"


def test_brk_b_eps_converted_from_a_share():
    row = bu.build_row("BRK.B", {"fy1": 34690.16, "fy2": 33147.59, "fy3": None}, None, {}, None,
                       bds._koyfin_eps_growth)
    assert (row["eps_fy_curr"], row["eps_fy_next"], row["eps_fy3"]) == (23.13, 22.1, None)


def test_build_row_fund_for_stock_dash():
    rec = {**REC, "gm_ltm_pct": 55.0, "pe_ntm_x": 18.4, "pe_ntm_5y_avg_x": 20.0, "target_avg": 119.35}
    row = bu.build_row("ABT", rec, META, {}, None, bds._koyfin_eps_growth,
                       bds.compute_roic_decomposition, bds.compute_fundamental_gates)
    assert row["fund"]["gm_ltm_pct"] == 55.0 and row["fund"]["pe_ntm_x"] == 18.4
    assert row["pe_vs_5y_x"] is not None and "funnel_rank" not in row
