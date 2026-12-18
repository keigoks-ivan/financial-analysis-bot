"""2026-12-18 個股基本面層 build_stock_fund.py：年度比對、列欄位、Yahoo 輪流更新。純函式，不碰網路。"""
from __future__ import annotations

import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import build_stock_fund as bf  # noqa: E402

YH = {"fy": 2026, "fe": "10-31", "ya": 11.72, "y0": 19.76, "y1": 30.69, "rev": 1.3, "d": "2026-12-18", "ccy": "USD"}
SRC = ("dd", {"eps_year_ago": 11.72, "eps_fy_curr": 19.9, "eps_fy_next": 30.5, "eps_fy3": 40.3,
              "eps_fy1_fy3_cagr_pct": 42.81, "roic": 29.4, "roic_5y_avg_pct": 18.2, "eps_display_currency": "USD"})


def test_yahoo_symbol():
    assert [bf.yahoo_symbol(t) for t in ("BRK.B", "MOG.A", "7203.T", "LYC.AX", "2330.TW", "AAPL")] == \
        ["BRK-B", "MOG-A", "7203.T", "LYC.AX", "2330.TW", "AAPL"]


def test_fiscal_year_matches_this_or_next_year():
    assert bf.fiscal_year(19.9, YH) == (2026, "10-31", 0)
    assert bf.fiscal_year(30.0, YH) == (2027, "10-31", 1)      # Koyfin 已換年、Yahoo 還沒
    assert bf.fiscal_year(50.0, YH) is None                    # 都對不上：不標
    assert bf.fiscal_year(19.9, {"y0": 19.76}) is None         # Yahoo 沒有年份


def test_row_from_koyfin():
    r = bf.build_row("us", "Broadcom", SRC, YH)
    assert r == {"n": "Broadcom", "fy": 2026, "fe": "10-31", "y": [11.72, 19.9, 30.5, 40.3], "cagr": 42.8,
                 "roic": 29.4, "roic5": 18.2, "src": "dd", "rev": 1.3, "d": "2026-12-18"}


def test_row_shifted_year_drops_year_ago():
    r = bf.build_row("us", "X", SRC, {**YH, "y0": 15.0, "y1": 19.8})
    assert r["fy"] == 2027 and r["y"][0] is None


def test_row_yahoo_only_and_name_only():
    r = bf.build_row("tw", "環球晶", None, {"fy": 2026, "fe": "12-31", "ya": 15.26, "y0": 19.38, "y1": 30.82,
                                          "ccy": "TWD", "d": "2026-12-18"})
    assert r["src"] == "Yahoo" and r["y"] == [15.26, 19.38, 30.82, None] and "c" not in r
    assert bf.build_row("us", "Kodiak", None, {}) == {"n": "Kodiak"}
    assert bf.build_row("us", "", None, None) is None


def test_foreign_currency_marked():
    s = ("dd", {**SRC[1], "eps_display_currency": "JPY"})
    assert bf.build_row("us", "X", s, None)["c"] == "JPY"


def test_refresh_rotates_oldest_first():
    cache = {"A": {"d": "2026-12-10"}, "B": {"d": "2026-12-17"}, "C": {"d": "2026-12-18"}}
    seen = []
    n = bf.refresh_yahoo(cache, ["A", "B", "C", "D"], "2026-12-18", 2, 30, fetch=lambda t: seen.append(t) or {"y0": 1})
    assert n == 2 and sorted(seen) == ["A", "D"]               # 沒抓過的 D 與最舊的 A；今天抓過的 C 不重抓
    assert cache["A"]["d"] == "2026-12-18" and cache["B"]["d"] == "2026-12-17"
