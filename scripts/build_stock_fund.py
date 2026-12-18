#!/usr/bin/env python3
"""個股基本面層：docs/stock-dash/fund/us.json、tw.json（2026-12-18）。

全母體每檔一列的小檔，給個股儀表板（沒有完整頁面的股票顯示精簡版）與每日功課頁讀。
計畫：notes/site-internal/root/_homework_fundamentals_plan_20261218.md 第 2 步。

母體：早報創高母體（美股 ~/morning-briefing/data/us_universe_gics.json 918 檔、
台股 tw_universe.json 市值前 500）＋ dd-screener 各名單本身的股票。母體檔只在本機有，
讀不到就只用 dd-screener 的股票。

每列 {n, fy, fe, y:[4], cagr, roic, roic5, rev, src, d, c}：
  y      去年實際、今年、明年、後年的 EPS（Koyfin 名單；去年實際是各名單裡的 yfinance 值）。
         Koyfin 沒有這檔時用 Yahoo 共識（去年實際、今年、明年，後年空白），src＝"Yahoo"。
  fy/fe  y[1]（今年）是哪個會計年度、幾月幾日結束（年度以結束的那一年命名）。年份取 Yahoo
         原始資料的 0y endDate；Koyfin 的今年預估跟 Yahoo 的今年或明年差 15% 以內才算同一年
         （資料商換年的時間不同），都對不上就不標。Koyfin 的今年對到 Yahoo 的明年時，去年實際
         其實是兩年前的，改成空白。
  cagr   今年到後年 EPS 年化（名單裡的 eps_fy1_fy3_cagr_pct）。
  roic   ROIC 近一年；roic5 ROIC 五年平均（Koyfin）。
  rev    明年 EPS 預估比 90 天前改了多少 %（Yahoo eps_trend，各檔口徑相同）；d＝這個值的抓取日。
  src    數字來自哪份名單：dd、smallcap、us-wide、tw、tw-wide、Yahoo。
  c      EPS 幣別，只在不是該檔預設（美股 USD、台股 TWD）時才寫。

Yahoo 部分每次只更新最舊的一批（預設 400 檔、7 分鐘內），其餘沿用上次的值，存在
data/stock_fund/yahoo_{us,tw}.json（進 git，排程每次從乾淨的 origin/main 開工作區）。

python3.12 執行。koyfin_refresh_all.py 下游最後一步，失敗只警告。
Usage: python3.12 scripts/build_stock_fund.py [--batch 400] [--budget 420] [--no-yahoo]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DDS = ROOT / "docs" / "dd-screener"
OUT_DIR = ROOT / "docs" / "stock-dash" / "fund"
CACHE_DIR = ROOT / "data" / "stock_fund"
MB_DATA = Path.home() / "morning-briefing" / "data"

# 依優先順序：同一檔出現在多份名單時用前面的
SOURCES = {
    "us": [("dd", DDS / "latest.json"), ("smallcap", DDS / "smallcap" / "latest.json"),
           ("us-wide", DDS / "us-wide" / "latest.json")],
    "tw": [("tw", DDS / "tw" / "latest.json"), ("dd", DDS / "latest.json"),
           ("tw-wide", DDS / "tw-wide" / "latest.json")],
}
HOME_CCY = {"us": "USD", "tw": "TWD"}
MATCH_TOL = 0.15


def is_tw(t: str) -> bool:
    return t.endswith((".TW", ".TWO"))


def _r(v, n=2):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if f != f else round(f, n)


def _load(p: Path) -> dict:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


HOMEWORK_URL = "https://research.investmquest.com/briefing/data/homework_{}.json"


def homework_tickers(market: str) -> dict:
    """功課頁線上那份的全部股票（px）與上榜股名稱。早報在雲端跑，母體可能比本機的母體檔新
    （12-18 差 11 檔，例如 GKOS），所以一起算進來。抓不到回空。"""
    try:
        import requests
        d = requests.get(HOMEWORK_URL.format(market), timeout=20).json()
    except Exception:  # noqa: BLE001
        return {}
    names = {r.get("y"): r.get("n") or "" for r in d.get("rows") or []}
    out = {}
    for y in d.get("px") or {}:
        t = y if market == "tw" else (y[:-2] + "." + y[-1] if y[-2:-1] == "-" and y[-1] in "ABC" else y)
        out[t] = names.get(y, "")
    return out


def universe(market: str) -> dict:
    """{代號: 名稱}：早報創高母體（本機母體檔）＋功課頁線上名單。都讀不到回空。"""
    if market == "us":
        rows = _load(MB_DATA / "us_universe_gics.json").get("tickers") or []
        out = {r["ticker"]: r.get("name") or "" for r in rows if r.get("ticker")}
    else:
        rows = _load(MB_DATA / "tw_universe.json").get("rows") or []
        out = {f"{r['code']}.{'TWO' if r.get('market') == '上櫃' else 'TW'}": r.get("name") or ""
               for r in rows if r.get("code")}
    for t, n in homework_tickers(market).items():
        if not out.get(t):
            out[t] = n
    return out


def koyfin_rows(market: str) -> tuple[dict, list]:
    """{代號: (src, 列)}，以及各來源的 as_of。"""
    out, asof = {}, []
    for src, path in SOURCES[market]:
        doc = _load(path)
        if doc.get("as_of"):
            asof.append(doc["as_of"])
        for s in doc.get("stocks") or []:
            t = str(s.get("ticker") or "")
            if not t or is_tw(t) != (market == "tw") or t in out:
                continue
            out[t] = (src, s)
    return out, asof


# ------------------------------------------------------------------ Yahoo
def yahoo_symbol(t: str) -> str:
    """美股 A／B／C 股 BRK.B -> BRK-B；其他後綴（.TW、.AX、東京 .T）照原樣。"""
    base, dot, suf = t.rpartition(".")
    return f"{base}-{suf}" if dot and suf in ("A", "B", "C") else t


def yahoo_fetch(sym: str) -> dict:
    """Yahoo 共識：會計年度（0y endDate）、去年實際、今年、明年，明年預估 90 天調整。沒有預估回 {}。"""
    import yfinance as yf
    k = yf.Ticker(yahoo_symbol(sym))
    e = k.earnings_estimate
    if e is None or e.empty or "avg" not in e or "0y" not in e.index:
        return {}
    y0, y1 = e.loc["0y"], e.loc["+1y"] if "+1y" in e.index else {}
    out = {"ya": _r(y0.get("yearAgoEps")), "y0": _r(y0.get("avg")), "y1": _r(y1.get("avg") if len(y1) else None),
           "ccy": str(e["currency"].iloc[0]) if "currency" in e else ""}
    try:
        end = next(t["endDate"] for t in k._analysis._earnings_trend if t.get("period") == "0y")
        out["fy"], out["fe"] = int(end[:4]), end[5:10]
    except Exception:  # noqa: BLE001
        pass
    try:
        tr = k.eps_trend.loc["+1y"]
        if tr["90daysAgo"] > 0:
            out["rev"] = _r((tr["current"] / tr["90daysAgo"] - 1) * 100, 1)
    except Exception:  # noqa: BLE001
        pass
    return out


def refresh_yahoo(cache: dict, tickers: list, today: str, batch: int, budget: float, fetch=yahoo_fetch) -> int:
    """更新最舊（或沒抓過）的 batch 檔，最多 budget 秒。回傳更新幾檔。"""
    todo = sorted(tickers, key=lambda t: ((cache.get(t) or {}).get("d") or "", t))
    todo = [t for t in todo if (cache.get(t) or {}).get("d") != today][:batch]
    done, t0 = 0, time.time()
    ex = ThreadPoolExecutor(max_workers=4)
    futs = {ex.submit(fetch, t): t for t in todo}
    try:
        for f in as_completed(futs, timeout=budget):
            t = futs[f]
            try:
                cache[t] = {**f.result(), "d": today}
                done += 1
            except Exception:  # noqa: BLE001
                pass
    except TimeoutError:
        print(f"[fund] Yahoo stopped at {budget:.0f}s, {done}/{len(todo)} done")
    ex.shutdown(wait=False, cancel_futures=True)
    print(f"[fund] Yahoo refreshed {done}/{len(todo)} ({time.time() - t0:.0f}s)")
    return done


# ------------------------------------------------------------------ rows
def fiscal_year(a, yh: dict):
    """Koyfin 今年預估 a 對 Yahoo 的今年／明年。回傳 (fy, fe, shift)；shift＝1 表示對到 Yahoo 明年。"""
    if not yh or "fy" not in yh:
        return None
    close = lambda u, v: u is not None and v not in (None, 0) and abs(u / v - 1) <= MATCH_TOL  # noqa: E731
    if close(a, yh.get("y0")):
        return yh["fy"], yh["fe"], 0
    if close(a, yh.get("y1")):
        return yh["fy"] + 1, yh["fe"], 1
    return None


def build_row(market: str, name: str, src_row, yh: dict | None) -> dict | None:
    yh = yh or {}
    row: dict = {"n": name}
    if src_row:
        src, s = src_row
        y = [_r(s.get(k)) for k in ("eps_year_ago", "eps_fy_curr", "eps_fy_next", "eps_fy3")]
        row["n"] = name or s.get("name") or ""
        fy = fiscal_year(y[1], yh)
        if fy:
            row["fy"], row["fe"] = fy[0], fy[1]
            if fy[2]:
                y[0] = None
        row.update({"y": y, "cagr": _r(s.get("eps_fy1_fy3_cagr_pct"), 1), "roic": _r(s.get("roic"), 1),
                    "roic5": _r(s.get("roic_5y_avg_pct"), 1), "src": src})
        ccy = s.get("eps_display_currency") or s.get("eps_revision_currency") or HOME_CCY[market]
    elif yh.get("y0") is not None:
        row.update({"y": [yh.get("ya"), yh.get("y0"), yh.get("y1"), None], "src": "Yahoo"})
        if "fy" in yh:
            row["fy"], row["fe"] = yh["fy"], yh["fe"]
        ccy = yh.get("ccy") or HOME_CCY[market]
    else:
        return {"n": name} if name else None   # 沒有預估：只留名稱，頁面顯示「沒有預估」
    if yh.get("rev") is not None:
        row["rev"], row["d"] = yh["rev"], yh["d"]
    if ccy and ccy != HOME_CCY[market]:
        row["c"] = ccy
    return {k: v for k, v in row.items() if v is not None}


def build_market(market: str, today: str, batch: int, budget: float, use_yahoo: bool, fetch=yahoo_fetch) -> dict:
    names = universe(market)
    kf, asof = koyfin_rows(market)
    tickers = sorted(set(names) | set(kf))
    cache_path = CACHE_DIR / f"yahoo_{market}.json"
    cache = _load(cache_path)
    if use_yahoo:
        refresh_yahoo(cache, tickers, today, batch, budget, fetch)
        cache = {t: v for t, v in cache.items() if t in set(tickers)}
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(cache, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n",
                              encoding="utf-8")
    rows = {}
    for t in tickers:
        r = build_row(market, names.get(t, ""), kf.get(t), cache.get(t))
        if r:
            rows[t] = r
    return {"schema": "stock-fund-v1", "market": market, "as_of": max(asof) if asof else None,
            "built": today, "universe_n": len(tickers), "rows": rows}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--batch", type=int, default=400, help="每個市場最多更新幾檔 Yahoo（預設 400）")
    ap.add_argument("--budget", type=float, default=420, help="每個市場 Yahoo 最多幾秒（預設 420）")
    ap.add_argument("--no-yahoo", action="store_true", help="不抓 Yahoo，只用快取")
    ap.add_argument("--market", choices=["us", "tw"], default=None)
    args = ap.parse_args()
    today = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for m in ([args.market] if args.market else ["us", "tw"]):
        doc = build_market(m, today, args.batch, args.budget, not args.no_yahoo)
        R = doc["rows"].values()
        cnt = lambda f: sum(1 for r in R if f(r))  # noqa: E731
        (OUT_DIR / f"{m}.json").write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")) + "\n",
                                           encoding="utf-8")
        print(f"[fund] {m}: {len(doc['rows'])}/{doc['universe_n']} rows, year label {cnt(lambda r: 'fy' in r)}, "
              f"roic {cnt(lambda r: 'roic' in r)}, rev {cnt(lambda r: 'rev' in r)}, "
              f"Yahoo-only {cnt(lambda r: r.get('src') == 'Yahoo')} -> {OUT_DIR / (m + '.json')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
