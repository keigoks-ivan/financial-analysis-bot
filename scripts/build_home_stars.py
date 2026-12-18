#!/usr/bin/env python3
"""首頁「星空」風格的資料：每檔股票的產業團、市值、最近一個交易日與半年漲跌。

輸入：docs/dd-screener/latest.json 的股票名單、data/home_stars/meta.csv（產業與市值）、yfinance 還原日線。
輸出：docs/home/stars.json（docs/home/star.js 讀）、data/home_stars/meta.csv。

- 名單新增的股票會補抓產業與市值；週六整批更新一次。抓不到就沿用舊值，連舊值都沒有的那檔先不畫。
- 只用已收盤的日子（紐約 16:30 前不算當天）。
- 價格抓到不到九成、或資料日比現有檔舊，就不寫檔（Yahoo 午夜後最新一根常是空值），沿用前一版。
"""
from __future__ import annotations

import csv
import json
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, time as clock, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import yfinance as yf

ROOT = Path(__file__).resolve().parent.parent
LIST = ROOT / "docs" / "dd-screener" / "latest.json"
META = ROOT / "data" / "home_stars" / "meta.csv"
OUT = ROOT / "docs" / "home" / "stars.json"
COLS = ["ticker", "yf_symbol", "name", "sector", "industry", "market_cap", "currency", "fetched_at"]
SYMBOL = {"RMS": "RMS.PA", "LVMH": "MC.PA", "BESI": "BESI.AS", "AENA": "AENA.MC", "ABB": "ABBN.SW",
          "5274.TW": "5274.TWO", "8299.TW": "8299.TWO"}
GROUPS = ["半導體", "軟體", "科技硬體", "網路與媒體", "消費", "醫療", "金融", "工業", "能源與原料"]
SECTOR = {"Communication Services": 3, "Consumer Cyclical": 4, "Consumer Defensive": 4, "Healthcare": 5,
          "Financial Services": 6, "Real Estate": 6, "Industrials": 7, "Energy": 8, "Basic Materials": 8, "Utilities": 8}
HALF_YEAR = 126  # 交易日


def group_of(sector: str, industry: str) -> int | None:
    if "Semiconductor" in industry:
        return 0
    if sector == "Technology":
        return 1 if "Software" in industry or "Information Technology" in industry else 2
    return SECTOR.get(sector)


def fetch_meta(ticker: str) -> dict | None:
    symbol = SYMBOL.get(ticker, ticker)
    for attempt in range(3):
        try:
            info = yf.Ticker(symbol).info
            if info.get("marketCap") and info.get("sector"):
                return {"ticker": ticker, "yf_symbol": symbol, "name": info.get("longName") or info.get("shortName") or ticker,
                        "sector": info["sector"], "industry": info.get("industry") or "", "market_cap": info["marketCap"],
                        "currency": info.get("currency") or "USD",
                        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        except Exception as exc:  # noqa: BLE001 — 單檔失敗沿用舊值
            print(f"meta {symbol}: {exc!r}"[:160])
        time.sleep(2 + 3 * attempt)
    return None


def last_closed_day() -> str:
    """紐約 16:30 以前不算當天，避免拿盤中價當收盤。台股也照這個日期，跟美股對齊。"""
    now = datetime.now(ZoneInfo("America/New_York"))
    return (now.date() if now.time() >= clock(16, 30) else now.date() - timedelta(days=1)).isoformat()


def closes(symbols: list[str]):
    frames, cutoff = {}, last_closed_day()
    for i in range(0, len(symbols), 80):
        part = symbols[i:i + 80]
        df = yf.download(part, period="1y", auto_adjust=True, progress=False, group_by="column", threads=4)
        if df is None or df.empty:
            continue
        for s in part:
            if s in df["Close"]:
                col = df["Close"][s].dropna().loc[:cutoff]
                if len(col) > 1:
                    frames[s] = col
        time.sleep(1)
    return frames


def main() -> int:
    tickers = [s["ticker"] for s in json.loads(LIST.read_text(encoding="utf-8"))["stocks"]]
    meta = {r["ticker"]: r for r in csv.DictReader(META.open(encoding="utf-8"))} if META.exists() else {}
    weekly = datetime.now(timezone.utc).weekday() == 5 or "--meta" in sys.argv
    todo = [t for t in tickers if weekly or t not in meta]
    if todo:
        with ThreadPoolExecutor(3) as pool:
            got = [r for r in pool.map(fetch_meta, todo) if r]
        meta.update({r["ticker"]: r for r in got})
        print(f"meta: {len(got)}/{len(todo)} refreshed")

    rows_meta = [meta[t] for t in tickers if t in meta]
    currencies = sorted({r["currency"] for r in rows_meta} - {"USD"})
    px = closes([r["yf_symbol"] for r in rows_meta] + [c + "=X" for c in currencies])
    rows, days, skipped = [], Counter(), [t for t in tickers if t not in meta]
    for r in rows_meta:
        s, g = px.get(r["yf_symbol"]), group_of(r["sector"], r["industry"])
        fx = 1.0 if r["currency"] == "USD" else (float(px[r["currency"] + "=X"].iloc[-1]) if r["currency"] + "=X" in px else None)
        if s is None or g is None or fx is None:
            skipped.append(r["ticker"])
            continue
        days[s.index[-1].strftime("%Y-%m-%d")] += 1
        half = round(float(s.iloc[-1] / s.iloc[-1 - HALF_YEAR] - 1) * 100, 1) if len(s) > HALF_YEAR else None
        rows.append([r["ticker"], r["name"], g, round(float(r["market_cap"]) / fx / 1e9, 1),
                     round(float(s.iloc[-1] / s.iloc[-2] - 1) * 100, 1), half])
    print(f"stars: {len(rows)}/{len(tickers)}，skipped {skipped[:20]}，days {dict(days)}")
    if len(rows) < 0.9 * len(tickers):
        print("::warning::價格不到九成，沿用前一版 stars.json")
        return 0
    as_of = days.most_common(1)[0][0]
    if OUT.exists() and json.loads(OUT.read_text(encoding="utf-8")).get("as_of", "") > as_of:
        print(f"::warning::資料日 {as_of} 比現有檔舊，不寫")
        return 0
    META.parent.mkdir(parents=True, exist_ok=True)
    with META.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, COLS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows_meta)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"as_of": as_of, "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                               "groups": GROUPS, "rows": rows}, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} as_of {as_of}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
