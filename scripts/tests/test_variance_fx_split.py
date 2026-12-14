"""Offline tests for build_variance_tracker currency / split / basis handling (2026-12-14)."""
import sys
from datetime import date
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build_variance_tracker as bvt  # noqa: E402


def test_base_currency_coded_then_listing():
    assert bvt._base_currency("2330.TW", "gaap-twd") == ("twd", "eps_basis")
    # free-text basis (old parser returned '') -> listing currency
    assert bvt._base_currency("6805.TW", "IFRS 稀釋 EPS（新台幣）；原為美元") == ("twd", "listing")
    assert bvt._base_currency("ASML", "FY2025A為歐元…FY2026E–FY2028E為美元共識") == ("usd", "listing")
    assert bvt._base_currency("6857.T", "IFRS 稀釋 EPS（日圓）") == ("jpy", "listing")
    assert bvt._base_currency("3081.TWO", "") == ("twd", "listing")


def test_base_basis():
    assert bvt._base_basis("non-gaap-usd") == "non-gaap"
    assert bvt._base_basis("gaap-usd") == "gaap"
    assert bvt._base_basis("GAAP 稀釋 EPS；共識為 Koyfin") == "gaap"
    assert bvt._base_basis("非 GAAP 稀釋 EPS") == "non-gaap"
    assert bvt._base_basis("調整後（non-GAAP）每股盈餘") == "non-gaap"
    assert bvt._base_basis("共識為非 GAAP；基期 FY2026A 為 GAAP 稀釋") == "mixed"
    assert bvt._base_basis("IFRS 稀釋 EPS（台達電沒有 non-GAAP 口徑）") == ""
    assert bvt._base_basis("IFRS 稀釋 EPS（新台幣）") == ""


def test_basis_mismatch():
    assert bvt._basis_mismatch("gaap", "normalized") is True
    assert bvt._basis_mismatch("non-gaap", "gaap") is True
    assert bvt._basis_mismatch("non-gaap", "normalized") is False
    assert bvt._basis_mismatch("mixed", "gaap") is False
    assert bvt._basis_mismatch("gaap", None) is False


def test_split_factor_only_after_dd_date():
    s = pd.Series({pd.Timestamp("2021-07-22", tz="Asia/Taipei"): 1.338,
                   pd.Timestamp("2026-11-20", tz="America/New_York"): 8.0})
    assert bvt._split_factor(s, date(2026, 11, 2), date(2026, 12, 14)) == 8.0
    assert bvt._split_factor(s, date(2026, 11, 25), date(2026, 12, 14)) == 1.0
    assert bvt._split_factor(None, date(2026, 11, 2), date(2026, 12, 14)) == 1.0


def test_ratio_suspect(monkeypatch):
    monkeypatch.setattr(bvt, "_fx_rate", lambda a, b: 31.9 if (a, b) == ("usd", "twd") else None)
    # TWD base vs unconverted USD consensus -> currency
    assert bvt._ratio_suspect(63.5, 1.935, "twd") == (True, False)
    # unadjusted 8:1 split -> scale
    assert bvt._ratio_suspect(226.74, 28.3975, "usd") == (False, True)
    # genuine big drift, not a clean multiple
    assert bvt._ratio_suspect(10.0, 4.3, "usd") == (False, False)


class _FakeTicker:
    def __init__(self, est_ccy, splits=None, method="normalized"):
        idx = ["0y", "+1y"]
        self.earnings_estimate = pd.DataFrame(
            {"avg": [1.935, 3.3531], "currency": [est_ccy] * 2, "methodology": [method] * 2},
            index=idx)
        self.info = {"nextFiscalYearEnd": 1798675200, "financialCurrency": "TWD"}  # 2026-12-31
        self.splits = splits if splits is not None else pd.Series(dtype=float)


def test_build_rows_converts_currency(monkeypatch):
    monkeypatch.setattr(bvt.yf, "Ticker", lambda t: _FakeTicker("USD"))
    monkeypatch.setattr(bvt, "_fx_rate", lambda a, b: 32.0 if (a, b) == ("usd", "twd") else None)
    meta = {"ticker": "6805.TW", "fy_end_month": 12, "date": "2026-10-11",
            "eps_basis": "IFRS 稀釋 EPS（新台幣）", "base_eps_path": {"FY2026E": 63.5}}
    rows, skipped = [], []
    bvt.build_rows(meta, Path("DD_6805.TW_20261011.html"), {}, date(2026, 12, 14), rows, skipped)
    r = rows[0]
    assert r["consensus_currency"] == "usd" and r["currency"] == "twd"
    assert r["consensus_eps"] == round(1.935 * 32.0, 4)
    assert abs(r["drift_pct"]) < 5 and r["flag"] == "🟢"
    assert r["currency_suspect"] is False


def test_build_rows_split_adjusts_base(monkeypatch):
    splits = pd.Series({pd.Timestamp("2026-11-20", tz="America/New_York"): 8.0})
    fake = _FakeTicker("USD", splits)
    fake.earnings_estimate["avg"] = [28.3975, 35.4795]
    fake.info = {"nextFiscalYearEnd": 1814313600, "financialCurrency": "USD"}  # 2027-06-30
    monkeypatch.setattr(bvt.yf, "Ticker", lambda t: fake)
    meta = {"ticker": "SNDK", "fy_end_month": 6, "date": "2026-11-02",
            "eps_basis": "共識為非 GAAP 每股盈餘", "base_eps_path": {"FY2027E": 226.74}}
    rows, skipped = [], []
    bvt.build_rows(meta, Path("DD_SNDK_20261102.html"), {}, date(2026, 12, 14), rows, skipped)
    r = rows[0]
    assert r["split_factor"] == 8.0 and r["base_eps_raw"] == 226.74
    assert abs(r["drift_pct"]) < 1 and not r["scale_suspect"]
    assert r["basis_mismatch"] is False   # non-GAAP vs normalized


def test_yfinance_sourced_base_uses_consensus_currency(monkeypatch):
    fake = _FakeTicker("EUR", method="normalized")
    fake.earnings_estimate["avg"] = [10.41, 12.56]
    monkeypatch.setattr(bvt.yf, "Ticker", lambda t: fake)
    monkeypatch.setattr(bvt, "_fx_rate", lambda a, b: 1.08)
    meta = {"ticker": "SU", "fy_end_month": 12, "date": "2026-10-01",
            "eps_basis": "FY2026E、FY2027E 為 yfinance 共識，未標口徑",
            "base_eps_path": {"FY2026E": 10.37}}
    rows, skipped = [], []
    bvt.build_rows(meta, Path("DD_SU_20261001.html"), {}, date(2026, 12, 14), rows, skipped)
    r = rows[0]
    assert r["currency"] == "eur" and r["currency_source"] == "yfinance_consensus"
    assert r["fx_rate"] is None and abs(r["drift_pct"]) < 1
