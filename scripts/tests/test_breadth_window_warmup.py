"""兩年價格約 499 列，250 日視窗的頭幾天還湊不滿 252 筆收盤；那幾天不可寫進歷史，
否則會把原本正確的舊值蓋成 0（2025-09～2025-12 的歷史就是這樣被洗掉的）。"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import build_rs_turn  # noqa: E402


def test_breadth_window_skips_warmup():
    idx = pd.bdate_range(end='2026-12-11', periods=499)
    rng = np.random.default_rng(0)
    closes = pd.DataFrame(100 + rng.normal(0, 0.5, (499, 5)).cumsum(axis=0), index=idx,
                          columns=list('ABCDE'))
    vols = pd.DataFrame(5_000_000.0, index=idx, columns=closes.columns)
    m = build_rs_turn.compute_metrics(closes, vols, closes['A'])
    series = build_rs_turn.compute_breadth(m, closes)['series']['n_eligible']
    assert series[0][0] == idx[251].strftime('%Y-%m-%d')
    assert all(v == 5 for _, v in series)
