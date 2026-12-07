#!/usr/bin/env python3
"""儀表板代號 ↔ Yahoo 代號（對照表 yahoo_tickers.json）。不在表裡的代號原樣回傳。"""
from __future__ import annotations

import json
from pathlib import Path

_MAP = json.loads((Path(__file__).resolve().parent / "yahoo_tickers.json").read_text(encoding="utf-8"))["yahoo"]
_REV = {v: k for k, v in _MAP.items()}


def yahoo(t):
    """儀表板代號 → 抓資料用的 Yahoo 代號。"""
    return _MAP.get(t, t)


def dash(t):
    """Yahoo 代號 → 儀表板代號（dd-screener、上一份 DD、Koyfin 快照用）。"""
    return _REV.get(t, t)
