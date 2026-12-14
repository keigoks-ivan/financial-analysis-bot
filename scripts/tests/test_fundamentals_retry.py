"""Offline tests for build_fundamentals_cache retry / coverage gate (2026-12-14)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build_fundamentals_cache as bfc  # noqa: E402


def _row(ok):
    q = {"fcf": 10.0 if ok else None, "roic": 12.0 if ok else None,
         "eps2y": None, "peg": None, "de": None}
    return {"quality": q, "quality_source": "yfinance", "_fetch_ok": ok}


def test_retry_recovers_in_batches_with_backoff(monkeypatch):
    calls = {}

    def fake_fetch(t, qi, qf):
        calls[t] = calls.get(t, 0) + 1
        # T0..T4 recover on the 2nd attempt, T5 never does
        return _row(t != "T5" and calls[t] >= 2)

    monkeypatch.setattr(bfc, "fetch_ticker", fake_fetch)
    sleeps = []
    tickers = [f"T{i}" for i in range(6)]
    completed = {t: _row(False) for t in tickers}
    for r in completed.values():
        r.pop("_fetch_ok")
    still = bfc.retry_failed(tickers, completed, {}, {}, rounds=4, batch_size=4,
                             workers=1, base_sleep=10, batch_pause=1,
                             sleep=sleeps.append)
    assert still == ["T5"]
    assert all(not bfc._row_failed(completed[t]) for t in tickers[:5])
    # round waits grow exponentially (jitter < 5s); batch pauses are 1s
    round_waits = [s for s in sleeps if s >= 10]
    assert len(round_waits) >= 2 and round_waits[1] >= 20 > round_waits[0]


def test_retry_stops_without_progress(monkeypatch):
    monkeypatch.setattr(bfc, "fetch_ticker", lambda t, a, b: _row(False))
    completed = {"A": {"quality": {}}}
    still = bfc.retry_failed(["A"], completed, {}, {}, rounds=5, base_sleep=0,
                             batch_pause=0, sleep=lambda s: None)
    assert still == ["A"]


def test_failed_retry_never_overwrites_good_row(monkeypatch):
    monkeypatch.setattr(bfc, "fetch_ticker", lambda t, a, b: _row(False))
    good = _row(True)
    good.pop("_fetch_ok")
    completed = {"A": good}
    bfc.retry_failed(["A"], completed, {}, {}, rounds=1, base_sleep=0,
                     sleep=lambda s: None)
    assert completed["A"] is good


def test_coverage_exit():
    ok = {"region": "us", "universe_size": 100, "health": {"success_count": 90}}
    bfc._coverage_exit(ok)  # exactly 90% passes
    low = {"region": "us", "universe_size": 607, "health": {"success_count": 308},
           "failed_tickers": ["HSY", "ZTS"]}
    with pytest.raises(SystemExit) as e:
        bfc._coverage_exit(low)
    assert e.value.code == bfc.EXIT_LOW_COVERAGE


def test_finalize_counts_consistently():
    completed = {"A": {"quality": {"fcf": 1.0}, "quality_source": "yfinance"},
                 "B": {"quality": {"fcf": None}, "quality_source": "yfinance"}}
    out = bfc._finalize("us", 3, completed, 1.0)  # C never recorded
    assert out["failed_tickers"] == ["B"]
    assert out["health"]["failed_count"] == 2
    assert out["health"]["success_count"] == 1
    assert out["source_breakdown"] == {"yfinance": 1, "failed": 2}
