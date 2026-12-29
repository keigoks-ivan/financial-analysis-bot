#!/usr/bin/env python3
"""build_stock_dash.py — zero-LLM, mechanical builder for the individual-stock
dashboard sample page (docs/stock-dash/).

Usage:
    python3.12 scripts/build_stock_dash.py NVDA

Writes docs/stock-dash/data/{TICKER}.json. All numbers are computed directly
from yfinance (price history + info)
and FINRA Reg SHO daily short-volume files. Nothing here is estimated,
guessed, or filled with placeholder values — anywhere a source is
unavailable the corresponding JSON node is written with "status":"no_data"
and a "reason" string instead of a fabricated number.

Data sources:
  - Price history / info: yfinance
  - Daily short volume: FINRA Reg SHO
    https://cdn.finra.org/equity/regsho/daily/CNMSshvolYYYYMMDD.txt
  - Broad-market risk gauge: docs/cache/risk_gauge.json is read directly by
    the page at /cache/risk_gauge.json (NOT copied into this JSON) — see
    docs/stock-dash/index.html §9.
"""
import argparse
import json
import os
import re
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import requests
import yfinance as yf

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "docs" / "stock-dash" / "data"
MARKET_DATA_DIR = ROOT / "docs" / "market" / "data"      # read-only source (owned by market-read pipeline)
MARKET_CONTEXT_PATH = OUT_DIR / "_market.json"           # shared summary this script writes, one per day
SCREENER_LATEST_PATH = ROOT / "docs" / "screener" / "latest.json"  # read-only source (RS+VCP screener universe)
UNIVERSE_DIST_PATH = OUT_DIR / "_universe_dist.json"     # shared percentile-cut file this script writes
# 公司全名備援表（ticker → 名稱）。GitHub Actions 拿不到 yfinance Ticker.info，頁首會退成
# 只顯示代號；本機跑 scripts/refresh_stock_dash_names.py 更新這份表，CI 讀它。
NAME_CACHE_PATH = ROOT / "data" / "stock_dash_names.json"

# Disk cache dirs for data that is identical across every ticker built on the same
# calendar day (a batch run building all 339 dd-screener tickers would otherwise
# redownload these once *per ticker*). Both are outside docs/ so they never get
# swept into a git commit or the Pages artifact. FINRA caching is always on: each
# daily short-volume file is content-addressed by its own date, so a cached copy
# is never stale. SPY caching only activates when STOCK_DASH_HIST_CACHE_DIR is set
# (batch builder sets it) — unset by default so a plain single-ticker CLI run
# behaves exactly as before (always fetches fresh).
FINRA_CACHE_DIR = Path(os.environ.get("STOCK_DASH_FINRA_CACHE_DIR")
                        or (Path(tempfile.gettempdir()) / "stock_dash_finra_cache"))
HIST_CACHE_DIR = Path(os.environ["STOCK_DASH_HIST_CACHE_DIR"]) if os.environ.get("STOCK_DASH_HIST_CACHE_DIR") else None
# Small committed fallback for _sue_breaks.json when PEAD_EVENTS_CSV (owner's Mac
# only, see below) isn't reachable and no previously-built copy exists yet either
# (e.g. a CI runner's very first run before any artifact/cache carries one forward).
SUE_BREAKS_REFERENCE_PATH = ROOT / "scripts" / "stock_dash_ref" / "sue_breaks_reference.json"

DISPLAY_DAYS = 252          # ~1 trading year shown on the chart
VOL_PROFILE_LOOKBACK = 120  # trading days for the volume-at-price histogram
SHORT_VOL_LOOKBACK = 60     # trading days of FINRA short-volume files
SHORT_VOL_RECENT = 30       # 近 N 日放空量比率平均（z 值分子）


def r2(x, nd=2):
    if x is None:
        return None
    if isinstance(x, (float, np.floating)) and (np.isnan(x) or np.isinf(x)):
        return None
    return round(float(x), nd)


def series_r(s, nd=2):
    return [r2(v, nd) for v in s]


# ───────────────────────────────────────────── price history + indicators ──
def fetch_history(ticker, period="2y"):
    t = yf.Ticker(ticker)
    df = t.history(period=period, interval="1d", auto_adjust=False)
    if df is None or df.empty:
        raise RuntimeError(f"yfinance returned no price history for {ticker}")
    df = df[["Open", "High", "Low", "Close", "Volume"]].copy()
    df.index = pd.to_datetime(df.index).tz_localize(None).normalize()
    # Yahoo 收盤後一段時間，當天那根日 K 可能還沒收完（Close 是 NaN），先丟掉，
    # 否則報酬、均線、百分位全部變 NaN。
    df = df[df["Close"].notna()]
    return df


def fetch_history_cached(ticker, period="2y"):
    """Same as fetch_history but, when STOCK_DASH_HIST_CACHE_DIR is set (a batch
    run building many tickers in one day — see build_stock_dash_all.py), reuses
    one on-disk snapshot per (ticker, period, day) instead of every ticker's
    build re-downloading identical history over the network (used here only for
    SPY, which every single-ticker build fetches independently even though it's
    the same series for all of them). Unset (the default for a plain
    `python3 scripts/build_stock_dash.py TICKER` run), this is byte-identical to
    calling fetch_history directly — always a fresh fetch."""
    if HIST_CACHE_DIR is None:
        return fetch_history(ticker, period)
    today_str = datetime.now(timezone.utc).strftime("%Y%m%d")
    cache_path = HIST_CACHE_DIR / f"hist_{ticker}_{period}_{today_str}.pkl"
    if cache_path.exists():
        try:
            return pd.read_pickle(cache_path)
        except Exception:  # noqa: BLE001
            pass  # fall through to a fresh fetch
    df = fetch_history(ticker, period)
    try:
        HIST_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        tmp = cache_path.with_suffix(cache_path.suffix + f".tmp{os.getpid()}")
        df.to_pickle(tmp)
        os.replace(tmp, cache_path)
    except OSError:
        pass  # caching is best-effort only; never fail the build over it
    return df


def compute_indicators(df):
    close, high, low, vol = df["Close"], df["High"], df["Low"], df["Volume"]

    df["MA21"] = close.rolling(21).mean()
    df["MA50"] = close.rolling(50).mean()
    df["MA150"] = close.rolling(150).mean()  # Minervini trend template (compute_scores) needs this
    df["MA200"] = close.rolling(200).mean()

    typical = (high + low + close) / 3
    df["VWAP20"] = (typical * vol).rolling(20).sum() / vol.rolling(20).sum()

    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / 14, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / 14, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    df["RSI14"] = 100 - 100 / (1 + rs)
    df["RSI14"] = df["RSI14"].fillna(100)  # avg_loss==0 run -> maximally overbought

    prev_close = close.shift(1)
    tr = pd.concat(
        [high - low, (high - prev_close).abs(), (low - prev_close).abs()], axis=1
    ).max(axis=1)
    df["ATR14"] = tr.ewm(alpha=1 / 14, adjust=False).mean()
    df["ATR_PCT"] = df["ATR14"] / close * 100
    return df


# ══════════════════════════════════════ universe distribution (score dims) ═
# The "相對強度" and "量能" score dims are percentiles within a universe, not
# absolute good/bad judgments. Universe = every ticker in docs/screener/
# latest.json's rankings (~518 large caps, RS+VCP screener's own母體).
# This section builds/refreshes a small shared percentile-cut file so a
# single-ticker build (including tickers outside the universe, e.g. TSM)
# can interpolate its percentile without each build re-downloading ~518
# tickers of history.
def calc_return_pct(closes, days):
    """% return over `days` trading days — same formula as scripts/screener.py
    calc_return(), needed so our IBD raw value matches rs_ibd exactly."""
    if len(closes) < days + 1:
        return None
    return float(closes.iloc[-1] / closes.iloc[-(days + 1)] - 1) * 100


def ibd_rs_raw(closes):
    """IBD-style weighted return, identical formula to scripts/screener.py's
    rs_ibd_raw: 2*r63 + r126 + r189 + r252 (percent returns)."""
    r63 = calc_return_pct(closes, 63)
    r126 = calc_return_pct(closes, 126)
    r189 = calc_return_pct(closes, 189)
    r252 = calc_return_pct(closes, 252)
    if None in (r63, r126, r189, r252):
        return None
    return 2 * r63 + r126 + r189 + r252


def compute_volume_ratio(df, window=50):
    """(ratio, log(ratio)) of up-day volume sum ÷ down-day volume sum over the
    trailing `window` trading days. None if either side has zero volume."""
    close = df["Close"]
    prev_close = close.shift(1)
    up_mask = (close > prev_close).tail(window)
    down_mask = (close < prev_close).tail(window)
    vol_tail = df["Volume"].tail(window)
    up_vol = float(vol_tail[up_mask].sum())
    down_vol = float(vol_tail[down_mask].sum())
    if up_vol <= 0 or down_vol <= 0:
        return None
    ratio = up_vol / down_vol
    return ratio, float(np.log(ratio))


def percentile_from_cuts(value, cuts):
    """Interpolate `value`'s percentile (0-100) against a sorted list of 101
    percentile cut points (cuts[p] = value at the p-th percentile). Values
    outside the observed range clamp to 0 or 100 — this is how an
    out-of-universe ticker (e.g. TSM) still gets ranked against the cuts."""
    if value is None or not cuts or len(cuts) < 2 or np.isnan(value):
        return None
    arr = np.asarray(cuts, dtype=float)
    if value <= arr[0]:
        return 0.0
    if value >= arr[-1]:
        return 100.0
    idx = int(np.searchsorted(arr, value))
    lo, hi = arr[idx - 1], arr[idx]
    frac = (value - lo) / (hi - lo) if hi > lo else 0.0
    return float((idx - 1) + frac)


def load_universe_tickers():
    if not SCREENER_LATEST_PATH.exists():
        return [], None
    try:
        d = json.loads(SCREENER_LATEST_PATH.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return [], None
    tickers = sorted({r["ticker"] for r in d.get("rankings", []) if r.get("ticker")})
    return tickers, d.get("as_of")


def build_universe_distribution():
    tickers, screener_as_of = load_universe_tickers()
    if not tickers:
        return {"status": "no_data", "reason": "docs/screener/latest.json 不存在或無 rankings"}

    raw = yf.download(tickers, period="2y", interval="1d", group_by="ticker",
                       threads=True, auto_adjust=False, progress=False)

    ibd_vals, vol_log_vals = [], []
    n_price_ok = 0
    for tk in tickers:
        try:
            sub = raw[tk] if isinstance(raw.columns, pd.MultiIndex) else raw
            sub = sub.dropna(subset=["Close"])
        except Exception:  # noqa: BLE001
            continue
        if sub.empty or len(sub) < 253:
            continue
        n_price_ok += 1
        ibd = ibd_rs_raw(sub["Close"])
        if ibd is not None:
            ibd_vals.append(ibd)
        vr = compute_volume_ratio(sub, window=50)
        if vr is not None:
            vol_log_vals.append(vr[1])

    pct_points = list(range(101))
    ibd_cuts = [round(float(x), 4) for x in np.percentile(ibd_vals, pct_points)] if len(ibd_vals) >= 20 else []
    vol_cuts = [round(float(x), 4) for x in np.percentile(vol_log_vals, pct_points)] if len(vol_log_vals) >= 20 else []

    return {
        "schema": "stock-dash-universe-v1",
        "as_of": screener_as_of,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds") + "Z",
        "n_tickers_requested": len(tickers),
        "n_price_ok": n_price_ok,
        "n_ibd": len(ibd_vals),
        "n_volume": len(vol_log_vals),
        "ibd_percentile_cuts": ibd_cuts,
        "volume_log_percentile_cuts": vol_cuts,
        "source": (
            "宇宙＝docs/screener/latest.json rankings 全部 ticker；每檔用 yfinance 2 年日線"
            "（yf.download 批次＋多執行緒）算 IBD 原始值（2×r63+r126+r189+r252）與近50日"
            "上漲量/下跌量比值取log，各存101個百分位切點（0-100）供內插。"
        ),
    }


def ensure_universe_distribution(ticker_as_of_str, force=False):
    """Rebuild docs/stock-dash/data/_universe_dist.json only when missing or
    older than the ticker currently being built's own latest trading day (or
    when --refresh-universe forces it)."""
    if not force and UNIVERSE_DIST_PATH.exists():
        try:
            existing = json.loads(UNIVERSE_DIST_PATH.read_text(encoding="utf-8"))
            existing_as_of = existing.get("as_of")
            if existing_as_of and ticker_as_of_str and existing_as_of >= ticker_as_of_str:
                return existing
        except Exception:  # noqa: BLE001
            pass
    ctx = build_universe_distribution()
    if ctx.get("status") != "no_data":
        UNIVERSE_DIST_PATH.parent.mkdir(parents=True, exist_ok=True)
        UNIVERSE_DIST_PATH.write_text(json.dumps(ctx, ensure_ascii=False, indent=1), encoding="utf-8")
    return ctx


# ─────────────────────────────────────────────────────── volume profile ────
def compute_volume_profile(df, current_price, lookback=VOL_PROFILE_LOOKBACK, n_bins=40):
    window = df.tail(lookback)
    typical = (window["High"] + window["Low"] + window["Close"]) / 3
    vol = window["Volume"].values
    price_lo, price_hi = float(window["Low"].min()), float(window["High"].max())
    if price_hi <= price_lo:
        return None
    edges = np.linspace(price_lo, price_hi, n_bins + 1)
    bin_vol = np.zeros(n_bins)
    idx = np.clip(np.digitize(typical.values, edges) - 1, 0, n_bins - 1)
    for i, v in zip(idx, vol):
        bin_vol[i] += v
    total = bin_vol.sum()
    poc_i = int(np.argmax(bin_vol))
    poc_price = (edges[poc_i] + edges[poc_i + 1]) / 2

    # value area: expand outward from POC bin by whichever adjacent bin holds
    # more volume until >=70% of the 120-day volume is enclosed (market-profile
    # convention).
    lo, hi = poc_i, poc_i
    cum = bin_vol[poc_i]
    target = total * 0.70
    while cum < target and (lo > 0 or hi < n_bins - 1):
        left = bin_vol[lo - 1] if lo > 0 else -1
        right = bin_vol[hi + 1] if hi < n_bins - 1 else -1
        if right >= left and hi < n_bins - 1:
            hi += 1
            cum += bin_vol[hi]
        elif lo > 0:
            lo -= 1
            cum += bin_vol[lo]
        else:
            break
    va_low, va_high = float(edges[lo]), float(edges[hi + 1])

    # local-peak nodes (a bin whose volume exceeds both neighbours) used for
    # the support/resistance lines drawn on the main chart (§1).
    peaks = []
    for i in range(n_bins):
        left_ok = i == 0 or bin_vol[i] > bin_vol[i - 1]
        right_ok = i == n_bins - 1 or bin_vol[i] > bin_vol[i + 1]
        if left_ok and right_ok and bin_vol[i] > 0:
            mid = (edges[i] + edges[i + 1]) / 2
            peaks.append((float(mid), float(bin_vol[i])))

    below = [p for p in peaks if p[0] < current_price]
    above = [p for p in peaks if p[0] > current_price]
    support_node = max(below, key=lambda p: p[1]) if below else None
    resistance_node = max(above, key=lambda p: p[1]) if above else None

    bins_out = [
        {"lo": r2(edges[i]), "hi": r2(edges[i + 1]), "volume": int(bin_vol[i])}
        for i in range(n_bins)
    ]
    return {
        "lookback_days": lookback,
        "bins": bins_out,
        "poc_price": r2(poc_price),
        "value_area_low": r2(va_low),
        "value_area_high": r2(va_high),
        "current_price": r2(current_price),
        "support_node": {"price": r2(support_node[0]), "volume": int(support_node[1])}
        if support_node else None,
        "resistance_node": {"price": r2(resistance_node[0]), "volume": int(resistance_node[1])}
        if resistance_node else None,
        "method": (
            f"近{lookback}個交易日，依每日典型價格((高+低+收)/3)分入{n_bins}個等寬價位區間，"
            "區間成交量加總；成交最多的區間為 POC。自 POC 向左右擴張、每次併入量較大的相鄰"
            "區間，直到涵蓋 70% 的區間總成交量，得出主要成交區間（Value Area）。支撐／壓力："
            "在現價下方／上方，找區間成交量高於左右相鄰區間的『節點』，取其中成交量最大者。"
        ),
    }


def resolve_support_resistance(df, current_price, vol_profile):
    reason_bits = []
    support = None
    resistance = None
    if vol_profile and vol_profile["support_node"]:
        support = vol_profile["support_node"]["price"]
    else:
        support = r2(df["Low"].tail(60).min())
        reason_bits.append("支撐：120 日量價分布現價下方無明顯節點，改用近 60 日最低價")
    if vol_profile and vol_profile["resistance_node"]:
        resistance = vol_profile["resistance_node"]["price"]
    else:
        resistance = r2(df["High"].tail(60).max())
        reason_bits.append("壓力：120 日量價分布現價上方無明顯節點，改用近 60 日最高價")
    return support, resistance, reason_bits


# ───────────────────────────────────────────────────── relative strength ───
def compute_relative_strength(df, spy_df):
    merged = pd.DataFrame({"t": df["Close"], "s": spy_df["Close"]}).dropna()
    out = {}
    for label, n in (("3m", 63), ("6m", 126), ("12m", 252)):
        if len(merged) <= n:
            out[label] = None
            continue
        ret_t = merged["t"].iloc[-1] / merged["t"].iloc[-1 - n] - 1
        ret_s = merged["s"].iloc[-1] / merged["s"].iloc[-1 - n] - 1
        out[label] = r2((ret_t - ret_s) * 100)
    return out


# ─────────────────────────────────────────────────────────── FINRA short ───
def _finra_daily_text(session, date_str):
    """Fetch (or serve from FINRA_CACHE_DIR) one day's full Reg SHO file — the
    same file every ticker built that day would otherwise redownload from
    scratch just to grep out its own symbol. Content is immutable per date_str,
    so the on-disk cache never needs invalidation. Write is atomic (tmp file +
    os.replace) so concurrent ticker builds racing on a cold cache can't hand
    each other a half-written file; a failed/partial download simply isn't
    cached and falls through to a normal per-call fetch next time."""
    cache_path = FINRA_CACHE_DIR / f"CNMSshvol{date_str}.txt"
    if cache_path.exists():
        try:
            return cache_path.read_text(encoding="utf-8", errors="replace"), None
        except OSError:
            pass  # fall through to a fresh download
    url = f"https://cdn.finra.org/equity/regsho/daily/CNMSshvol{date_str}.txt"
    r = session.get(url, timeout=10)
    if r.status_code != 200:
        return None, f"http {r.status_code}"
    text = r.text
    try:
        FINRA_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        tmp = cache_path.with_suffix(cache_path.suffix + f".tmp{os.getpid()}")
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, cache_path)
    except OSError:
        pass  # caching is best-effort only; never fail the build over it
    return text, None


def _finra_fetch_one(session, date_str, ticker):
    try:
        text, err = _finra_daily_text(session, date_str)
        if text is None:
            return date_str, None, err
        prefix = f"{date_str}|{ticker}|"
        for line in text.splitlines():
            if line.startswith(prefix):
                f = line.split("|")
                short_vol = float(f[2])
                total_vol = float(f[4])
                return date_str, {"short_volume": short_vol, "total_volume": total_vol}, None
        return date_str, None, "symbol not in file"
    except Exception as e:  # noqa: BLE001
        return date_str, None, str(e)


def fetch_short_volume(df, ticker, lookback=SHORT_VOL_LOOKBACK):
    trading_days = [d.strftime("%Y%m%d") for d in df.index[-lookback:]]
    session = requests.Session()
    results = {}
    failures = []
    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = {ex.submit(_finra_fetch_one, session, d, ticker): d for d in trading_days}
        for fut in as_completed(futs):
            date_str, val, err = fut.result()
            if val is not None:
                results[date_str] = val
            else:
                failures.append((date_str, err))

    if len(results) < 10:
        return {
            "status": "no_data",
            "reason": f"FINRA Reg SHO 每日檔僅成功抓到 {len(results)}/{len(trading_days)} 天，樣本不足",
            "days_ok": len(results),
            "days_requested": len(trading_days),
        }

    dates_sorted = sorted(results.keys())
    ratio = {d: results[d]["short_volume"] / results[d]["total_volume"] * 100 for d in dates_sorted}
    ratio_series = pd.Series(ratio)

    recent30 = ratio_series.tail(SHORT_VOL_RECENT)
    all60 = ratio_series
    z = None
    if all60.std(ddof=1) and not np.isnan(all60.std(ddof=1)) and all60.std(ddof=1) > 0:
        z = (recent30.mean() - all60.mean()) / all60.std(ddof=1)

    return {
        "status": "ok" if len(results) == len(trading_days) else "partial",
        "days_ok": len(results),
        "days_requested": len(trading_days),
        "missing_dates": [d for d, _ in failures][:10],
        "z_score_recent30_vs_60": r2(z, 2),
        "method": (
            "每日放空量比率 = ShortVolume / TotalVolume（FINRA Reg SHO 合併披露檔，含造市商放空，"
            "40–50% 為市場常態，非空方訊號）。z 值 = (近 30 日平均比率 − 近 60 日平均比率) / "
            "近 60 日比率標準差，只用來看『跟自己過去比』有沒有明顯偏離。"
        ),
    }


# ──────────────────────────────────────────────────────────────── scores ───
def pct_rank(series, value):
    s = series.dropna()
    if len(s) == 0 or value is None:
        return None
    return float((s < value).mean() * 100)


def compute_scores(df, universe_dist, short_vol_block, info):
    """Three "direction" dims (trend / relative_strength / volume) plus two
    unchanged risk descriptors (volatility / short_pressure). All five are
    status descriptors, not predictions — a 511-name 2014-2025 backtest found
    ~0 rank IC against forward 1-12m excess return for the prior scoring
    system, so nothing here is framed as a signal or verdict (see
    trend_state's policy_note and the removal of any averaged/combined score)."""
    close = df["Close"]
    price = float(close.iloc[-1])
    ma50, ma150, ma200 = df["MA50"], df["MA150"], df["MA200"]

    # ── trend: Minervini trend template, 7 conditions, pass_count/7*100 ──
    ma200_21_ago = float(ma200.iloc[-22]) if len(ma200) > 21 and pd.notna(ma200.iloc[-22]) else None
    low_52w = float(close.tail(252).min())
    high_52w = float(close.tail(252).max())
    conditions = [
        {"key": "price_above_ma150_and_ma200", "label": "價格 > MA150 且 > MA200",
         "pass": bool(price > float(ma150.iloc[-1]) and price > float(ma200.iloc[-1]))},
        {"key": "ma150_above_ma200", "label": "MA150 > MA200",
         "pass": bool(float(ma150.iloc[-1]) > float(ma200.iloc[-1]))},
        {"key": "ma200_rising_21d", "label": "MA200 高於 21 個交易日前的 MA200",
         "pass": bool(ma200_21_ago is not None and float(ma200.iloc[-1]) > ma200_21_ago)},
        {"key": "ma50_above_ma150_and_ma200", "label": "MA50 > MA150 且 > MA200",
         "pass": bool(float(ma50.iloc[-1]) > float(ma150.iloc[-1]) and float(ma50.iloc[-1]) > float(ma200.iloc[-1]))},
        {"key": "price_above_ma50", "label": "價格 > MA50",
         "pass": bool(price > float(ma50.iloc[-1]))},
        {"key": "above_130pct_52w_low", "label": "價格 ≥ 1.30 × 52 週最低收盤",
         "pass": bool(low_52w > 0 and price >= 1.30 * low_52w)},
        {"key": "above_75pct_52w_high", "label": "價格 ≥ 0.75 × 52 週最高收盤",
         "pass": bool(high_52w > 0 and price >= 0.75 * high_52w)},
    ]
    pass_count = sum(1 for c in conditions if c["pass"])
    trend_score = pass_count / 7 * 100
    trend_template = {
        "conditions": conditions,
        "pass_count": pass_count,
        "of": 7,
        "method": (
            "Minervini 趨勢模板 7 條件，通過數 ÷ 7 × 100。本頁用完整 7 條原版分開列示；"
            "站上 scripts/vcp_core.py 的 VCP 篩選器只查其中對應 5 個判斷"
            "（把①②合併成一條「price>MA150>MA200」，且④只查 MA50>MA150、不查 MA50>MA200，"
            "也沒有單獨列⑤價格>MA50 這條）。"
        ),
    }

    # ── relative strength: IBD raw value, percentile within screener universe ──
    ibd_raw = ibd_rs_raw(close)
    ibd_cuts = (universe_dist or {}).get("ibd_percentile_cuts") or []
    rel_pctile = percentile_from_cuts(ibd_raw, ibd_cuts) if ibd_raw is not None else None
    relative_strength_detail = {
        "raw_ibd": r2(ibd_raw, 2) if ibd_raw is not None else None,
        "percentile": r2(rel_pctile, 1) if rel_pctile is not None else None,
        "universe_n": (universe_dist or {}).get("n_ibd"),
        "universe_as_of": (universe_dist or {}).get("as_of"),
        "method": (
            "IBD 算法：原始值 = 2×63個交易日報酬% + 126個交易日報酬% + 189個交易日報酬% + 252個交易日報酬%，"
            "在宇宙（docs/screener/latest.json 全部約518檔）用 2 年日線算出的分布中取百分位（0–100）。"
            "跟站上 scripts/screener.py 的 rs_ibd 同一套算法，數字差異只來自兩邊資料抓取日期不同。"
        ),
    }

    # ── volume: 近50日上漲量/下跌量比值，取log後在宇宙分布中取百分位 ──
    vr = compute_volume_ratio(df, window=50)
    vol_ratio, vol_log = vr if vr is not None else (None, None)
    vol_cuts = (universe_dist or {}).get("volume_log_percentile_cuts") or []
    vol_pctile = percentile_from_cuts(vol_log, vol_cuts) if vol_log is not None else None
    volume_detail = {
        "ratio": r2(vol_ratio, 3) if vol_ratio is not None else None,
        "log_ratio": r2(vol_log, 3) if vol_log is not None else None,
        "percentile": r2(vol_pctile, 1) if vol_pctile is not None else None,
        "window_days": 50,
        "universe_n": (universe_dist or {}).get("n_volume"),
        "universe_as_of": (universe_dist or {}).get("as_of"),
        "method": "近50個交易日「上漲日成交量總和 ÷ 下跌日成交量總和」，取自然對數後在宇宙分布中取百分位（0–100）。",
    }

    # ── volatility: 100 - percentile(ATR% within trailing 252d) — unchanged ──
    atr_pct_series = df["ATR_PCT"].tail(252)
    atr_pct_now = float(df["ATR_PCT"].iloc[-1])
    atr_pctile = pct_rank(atr_pct_series, atr_pct_now)
    vol_score_inv = float(100 - atr_pctile) if atr_pctile is not None else None

    # ── short pressure — unchanged (越低分代表放空壓力越低) ──
    short_score = None
    short_components = {}
    z = None
    if short_vol_block.get("status") in ("ok", "partial"):
        z = short_vol_block.get("z_score_recent30_vs_60")
    spf = info.get("shortPercentOfFloat")
    z_component = np.clip(50 + (z or 0) * 15, 0, 100) if z is not None else None
    spf_component = np.clip((spf or 0) * 100 * 10, 0, 100) if spf is not None else None
    parts = [p for p in (z_component, spf_component) if p is not None]
    if parts:
        if z_component is not None and spf_component is not None:
            pressure_raw = 0.7 * z_component + 0.3 * spf_component
        else:
            pressure_raw = parts[0]
        short_score = float(np.clip(100 - pressure_raw, 0, 100))
        short_components = {
            "z_score": r2(z, 2), "z_component_0to100": r2(z_component),
            "short_pct_of_float": r2(spf * 100 if spf is not None else None, 2),
            "spf_component_0to100": r2(spf_component),
        }

    dims = {
        "trend": r2(trend_score, 1),
        "relative_strength": r2(rel_pctile, 1) if rel_pctile is not None else None,
        "volume": r2(vol_pctile, 1) if vol_pctile is not None else None,
        "volatility": r2(vol_score_inv, 1),
        "short_pressure": r2(short_score, 1),
    }

    return {
        "dims": dims,
        "trend_template": trend_template,
        "relative_strength_detail": relative_strength_detail,
        "volume_detail": volume_detail,
        "short_pressure_components": short_components,
        "policy_note": "以上分項是技術面狀態描述，不是預測，也不構成買進、賣出或加碼等操作建議。",
    }


# ────────────────────────────────────────────────────────── trend state ───
def compute_trend_state(ticker, scores, status_summary, short_vol_block, event_days):
    """Replaces the old averaged-score traffic light. Three states (強/中/弱)
    derived only from the trend template pass-count and the relative-strength
    percentile — no averaging across dims, no color implying good/bad."""
    tt = scores.get("trend_template") or {}
    trend_pass = tt.get("pass_count")
    rel_detail = scores.get("relative_strength_detail") or {}
    rel_pctile = rel_detail.get("percentile")
    vol_detail = scores.get("volume_detail") or {}
    vol_ratio = vol_detail.get("ratio")

    if trend_pass is not None and rel_pctile is not None and trend_pass >= 6 and rel_pctile >= 70:
        state, state_zh = "strong", "強"
    elif (trend_pass is not None and trend_pass <= 2) or (rel_pctile is not None and rel_pctile <= 30):
        state, state_zh = "weak", "弱"
    else:
        state, state_zh = "neutral", "中"

    def volume_desc(ratio):
        if ratio is None:
            return "量能比值無資料"
        if ratio >= 1.2:
            return f"上漲日量明顯大於下跌日（比值 {ratio:.2f}）"
        if ratio <= 0.83:
            return f"下跌日量明顯大於上漲日（比值 {ratio:.2f}）"
        return f"上漲日與下跌日量差不多（比值 {ratio:.2f}）"

    dist_52w = status_summary.get("dist_52w_high_pct")
    trend_desc = f"趨勢模板通過 {trend_pass}/7" if trend_pass is not None else "趨勢模板無資料"
    rel_desc = f"相對強度第 {rel_pctile:.0f} 百分位" if rel_pctile is not None else "相對強度無資料"
    dist_desc = f"距 52 週高點 {dist_52w:+.1f}%" if dist_52w is not None else "52 週高點距離無資料"
    event_desc = f"距下次財報 {event_days} 天" if event_days is not None else "下次財報日無資料"

    summary_zh = f"{ticker}：{trend_desc}，{rel_desc}，{volume_desc(vol_ratio)}，{dist_desc}，{event_desc}。"

    rsi14 = status_summary.get("rsi14")
    atr_pctile = status_summary.get("atr_pct_percentile_1y")
    z = short_vol_block.get("z_score_recent30_vs_60") if short_vol_block.get("status") in ("ok", "partial") else None
    price_vs_ma50 = status_summary.get("price_vs_ma50_pct")
    price_vs_ma200 = status_summary.get("price_vs_ma200_pct")

    facts = []

    def add(desc, active):
        facts.append({"desc": desc, "active": bool(active)})

    add("價格站上 MA50", price_vs_ma50 is not None and price_vs_ma50 > 0)
    add("價格跌破 MA50", price_vs_ma50 is not None and price_vs_ma50 <= 0)
    add("價格站上 MA200", price_vs_ma200 is not None and price_vs_ma200 > 0)
    add("價格跌破 MA200", price_vs_ma200 is not None and price_vs_ma200 <= 0)
    add("RSI14 > 70（超買區）", rsi14 is not None and rsi14 > 70)
    add("RSI14 < 30（超賣區）", rsi14 is not None and rsi14 < 30)
    add("距 52 週高點 < 5%", dist_52w is not None and dist_52w > -5)
    add("距 52 週高點 > 20%（顯著回落）", dist_52w is not None and dist_52w < -20)
    add("ATR% 處於近一年自身高檔（>80 百分位）", atr_pctile is not None and atr_pctile > 80)
    add("放空量比率 z 值 > 1.5（相對自身放大）", z is not None and z > 1.5)

    return {
        "state": state,
        "state_zh": state_zh,
        "summary_zh": summary_zh,
        "facts": facts,
        "policy_note": "本狀態僅描述目前技術面現況，不是預測，也不構成買進、賣出或加碼等操作建議。",
    }


# ── 下次財報日（趨勢狀態句用）──────────────────────────────────────────────
def compute_event_risk(ticker_obj, as_of_date):
    try:
        cal = ticker_obj.calendar
    except Exception as e:  # noqa: BLE001
        return None, None, f"yfinance calendar 例外：{e}"
    if not cal or not cal.get("Earnings Date"):
        return None, None, "yfinance calendar 未回傳下次財報日期"
    dates = cal["Earnings Date"]
    future = [dd for dd in dates if dd >= as_of_date]
    target = min(future) if future else min(dates)
    days = (target - as_of_date).days
    return target.strftime("%Y-%m-%d"), days, None


# ═══════════════════════════════════════════ market context (from /market/) ═
# 大盤環境格的判定來源：docs/market/data/{state,read,read_status}.json（machine
# state + research read layer owned by the market-read pipeline — read-only,
# never written here). We summarize the handful of fields the dashboard needs
# into a small shared file so 545 tickers don't each re-parse ~470KB of JSON,
# and so the page never fetches those big files client-side.
def _parse_leading_number(s):
    """'64 · 緊張' -> 64.0 ; '46.0 · 升溫' -> 46.0"""
    if not s:
        return None
    m = re.match(r"\s*(-?\d+(?:\.\d+)?)", str(s))
    return float(m.group(1)) if m else None


def _first_clause(text, max_len=24):
    if not text:
        return None
    text = str(text).strip()
    for sep in ("，", "。", "：", "；"):
        idx = text.find(sep)
        if 0 < idx <= max_len:
            return text[:idx]
    return text[:max_len]


def _extract_deviation_reason(why, max_len=160):
    """Pick the sentence in a deviations_from_tables `why` blob that explains
    *why the research judgment differs from the table baseline*.
    Clauses (split on ；) that describe the baseline itself (無條件／表格欄／
    帳上／帳簿／基準逐期) are dropped first, and 可證偽 sentences are skipped.
    Priority among what remains: 我低於/我高於 > 因為 > first remaining.
    Over-long picks are cut at the last ，/、 before max_len with an ellipsis."""
    if not why:
        return None
    baseline_kw = ("無條件", "表格欄", "帳上", "帳簿", "基準逐期")
    sentences = []
    for sent in str(why).split("。"):
        sent = sent.strip()
        if not sent or sent.startswith("可證偽"):
            continue
        kept = [c.strip() for c in sent.split("；")
                if c.strip() and not any(k in c for k in baseline_kw)]
        if kept:
            sentences.append("；".join(kept))
    if not sentences:
        return None
    chosen = next((s for s in sentences if "我低於" in s or "我高於" in s), None)
    if chosen is None:
        chosen = next((s for s in sentences if "因為" in s), None)
    if chosen is None:
        chosen = sentences[0]
    if len(chosen) > max_len:
        head = chosen[:max_len]
        cut = max(head.rfind("，"), head.rfind("、"))
        return (head[:cut] if cut > 0 else head) + "……"
    return chosen + "。"


def build_market_context():
    state_path = MARKET_DATA_DIR / "state.json"
    read_path = MARKET_DATA_DIR / "read.json"
    status_path = MARKET_DATA_DIR / "read_status.json"
    if not state_path.exists():
        return {"status": "no_data", "reason": "docs/market/data/state.json 不存在"}

    try:
        state = json.loads(state_path.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        return {"status": "no_data", "reason": f"state.json 讀取失敗：{e}"}
    try:
        read = json.loads(read_path.read_text(encoding="utf-8")) if read_path.exists() else {}
    except Exception:  # noqa: BLE001
        read = {}
    try:
        read_status = json.loads(status_path.read_text(encoding="utf-8")) if status_path.exists() else {}
    except Exception:  # noqa: BLE001
        read_status = {}

    environment = state.get("environment") or []
    env_out = []
    gauges = {}
    for e in environment:
        env_out.append({
            "key": e.get("key"), "label": e.get("label"), "value": e.get("value"),
            "sub": e.get("sub"), "as_of": e.get("as_of"), "stale": bool(e.get("stale")),
            "tone": e.get("tone"),
        })
        if e.get("key") in ("detective", "monitor"):
            gauges[e["key"]] = {
                "score": _parse_leading_number(e.get("value")),
                "label": e.get("value"),
                "as_of": e.get("as_of"),
                "stale": bool(e.get("stale")),
            }

    council_summary = state.get("council_summary") or {}
    horizons = {h.get("key"): h for h in (read.get("horizons") or [])}
    deviations = read.get("deviations_from_tables") or []

    def find_deviation(*keywords):
        for d in deviations:
            claim = d.get("claim", "")
            if all(k in claim for k in keywords):
                return d
        return None

    def council_prob_row(name_zh, council_key, horizon_key, dev_keywords):
        """1m/3m rows: 機械合議 = council_summary.p, 基準 = council_summary.p_clim."""
        c = council_summary.get(council_key) or {}
        h = horizons.get(horizon_key) if horizon_key else None
        research_p = h.get("p_up") if h else None
        council_p = c.get("p")
        row = {
            "name_zh": name_zh,
            "council_p": r2(council_p * 100, 1) if council_p is not None else None,
            "research_p": r2(research_p * 100, 1) if research_p is not None else None,
            "baseline_p": r2(c.get("p_clim") * 100, 1) if c.get("p_clim") is not None else None,
            "baseline_kind": "council_p_clim",
        }
        if research_p is not None and council_p is not None and abs(research_p - council_p) >= 0.10:
            dev = find_deviation(*dev_keywords) if dev_keywords else None
            if dev and dev.get("why"):
                row["deviation_note"] = _extract_deviation_reason(dev["why"])
        return row

    def research_only_prob_row(name_zh, horizon_key, dev_keywords):
        """6m/12m rows: no council figure exists at these horizons — 基準 comes
        from the research read's own falsification table (table_p in
        deviations_from_tables), a different baseline methodology than
        council_summary's p_clim (see prob_table_note)."""
        h = horizons.get(horizon_key) or {}
        research_p = h.get("p_up")
        dev = find_deviation(*dev_keywords)
        baseline_p = dev.get("table_p") if dev else None
        row = {
            "name_zh": name_zh,
            "council_p": None,
            "research_p": r2(research_p * 100, 1) if research_p is not None else None,
            "baseline_p": r2(baseline_p * 100, 1) if baseline_p is not None else None,
            "baseline_kind": "research_table_p",
        }
        if dev and dev.get("why"):
            row["deviation_note"] = _extract_deviation_reason(dev["why"])
        return row

    prob_table = [
        council_prob_row("一個月 SPY 收高", "spy_up_21d", None, []),
        council_prob_row("三個月 SPY 收高", "spy_up_63d", "3m", ["3 個月", "收高"]),
        research_only_prob_row("六個月 SPY 收高", "6m", ["6 個月", "收高"]),
        research_only_prob_row("十二個月 SPY 收高", "12m", ["12 個月", "收高"]),
        council_prob_row("一個月波動升高", "vol_up_21d", None, []),
    ]
    prob_table_note = (
        "「基準」欄兩種算法：一個月／三個月的基準是機械合議自身的歷史頻率（p_clim）；"
        "六個月／十二個月沒有機械合議數字，基準改用研究判讀證偽表的無條件頻率（table_p，"
        "帳簿基準算法）。兩種基準的計算方式不同，不可直接跨列比較。"
    )

    triggers = []
    for t in (state.get("triggers") or [])[:3]:
        triggers.append({"label": t.get("label"), "level": t.get("level"), "why": t.get("why")})

    read_as_of = read.get("as_of")
    valid_days = read.get("valid_days")
    path_lead = _first_clause(read.get("path_zh"))
    forecasts_by_horizon = {
        k: (r2(h.get("p_up") * 100, 1) if h.get("p_up") is not None else None)
        for k, h in horizons.items()
    }

    return {
        "schema": "stock-dash-market-v1",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds") + "Z",
        "state_as_of": state.get("as_of"),
        "read_as_of": read_as_of,
        "valid_days": valid_days,
        "path_lead_zh": path_lead,
        "forecasts_pct": forecasts_by_horizon,  # {"3m": 47.0, "6m": 50.0, "12m": 55.0}
        "environment": env_out,
        "gauges": gauges,
        "prob_table": prob_table,
        "prob_table_note": prob_table_note,
        "triggers": triggers,
        "read_status": read_status,
        "market_url": "/market/",
        "sources": (
            "docs/market/data/state.json（機械層，零 LLM，日更）＋ "
            "docs/market/data/read.json（研究判讀層，每日 17:15 台北排程）"
        ),
    }


def ensure_market_context():
    """Write docs/stock-dash/data/_market.json on every build.

    Originally this skipped the rewrite when state.json's `as_of` hadn't
    moved, to avoid 545 tickers/day each re-parsing ~470KB of /market/ JSON.
    But state.json (machine layer) and read.json (research-read layer) are
    written by two independent schedules — state.json's as_of can be
    unchanged on a day read.json's judgment already rolled forward, which
    would silently freeze the dashboard on a stale judgment. The output file
    is only ~3KB, so the simplest correct fix is to always regenerate it;
    the marginal cost of re-parsing two JSON files per ticker build is not
    worth the staleness risk of a two-key freshness check.
    """
    state_path = MARKET_DATA_DIR / "state.json"
    if not state_path.exists():
        return
    ctx = build_market_context()
    MARKET_CONTEXT_PATH.parent.mkdir(parents=True, exist_ok=True)
    # Atomic write (tmp + os.replace): this function is called by every single
    # ticker's build and, unlike the other shared files, always rewrites (see
    # docstring above) — a batch run now builds many tickers in parallel
    # (build_stock_dash_all.py), so several processes can call this at the same
    # moment. A plain write_text() from N processes could interleave and hand a
    # concurrent reader/writer a half-written file; os.replace() is atomic on
    # both POSIX and Windows, so every reader always sees a complete JSON body.
    tmp_path = MARKET_CONTEXT_PATH.with_suffix(MARKET_CONTEXT_PATH.suffix + f".tmp{os.getpid()}")
    tmp_path.write_text(json.dumps(ctx, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp_path, MARKET_CONTEXT_PATH)


def compute_market_beta(ticker, df, spy_df, window=252):
    """Trailing-1y beta & correlation of this ticker's daily returns to SPY."""
    r_t = df["Close"].pct_change()
    r_s = spy_df["Close"].pct_change()
    aligned = pd.DataFrame({"t": r_t, "s": r_s}).dropna().tail(window)
    if len(aligned) < 30:
        return None
    var_s = aligned["s"].var()
    if not var_s or var_s <= 0:
        return None
    beta = float(aligned["t"].cov(aligned["s"]) / var_s)
    corr = float(aligned["t"].corr(aligned["s"]))
    direction = "跌" if beta >= 0 else "漲"
    sentence = (
        f"過去一年，大盤每跌 1%，{ticker} 平均{direction}約 {abs(beta):.2f}%"
        f"（相關係數 {corr:.2f}）。"
    )
    return {
        "window_days": len(aligned),
        "beta": r2(beta, 2),
        "correlation": r2(corr, 2),
        "sentence_zh": sentence,
        "method": "近一年（最多252個交易日）逐日報酬對 SPY 做迴歸，斜率＝beta；相關係數為同期報酬的皮爾森相關係數。",
    }


# ═══════════════════════════════════════════════════ 研判核心 (judgment core) ═
# Phase 7 — 7 張卡的資料準備。原則：dd-screener（docs/dd-screener/latest.json）
# 已有的欄位一律直接讀，不重算；FunnelRank 相關公式只做「呈現與拆解」，公式本身
# 抄自 scripts/build_dd_screener.py 供顯示用（唯讀參考，不 import、不改動該檔）。
# yfinance 只補 dd-screener 沒有的東西（財報驚喜、分析師評等異動家數、內部人逐筆
# 交易明細）。
# 2026-09-22 更正：護城河與 ROIC durability 兩塊改回讀 DD 報告的 dd-meta／§護城河
# 內文（見下方「護城河」區塊），其餘卡片仍完全不讀 DD、只用 dd-screener。
DD_SCREENER_LATEST_PATH = ROOT / "docs" / "dd-screener" / "latest.json"      # read-only source
EPS_SNAPSHOT_DIR = ROOT / "docs" / "dd-screener" / "eps-estimates-snapshots"  # read-only source
EPS_DAILY_SNAPSHOT_DIR = ROOT / "data" / "eps-estimates" / "daily" / "dd"  # 2026-10-21 每日快照（eps_daily.daily_dir("dd")）
# 2026-10-27：台股名單（docs/dd-screener/tw/，78 檔）也上儀表板。不在主名單、只在台股名單的
# 股票，整個 process 改讀台股名單與它自己的月／日快照（同一支 build_dd_screener.py 產出，
# 欄位與幣別口徑相同）。每檔 build 是獨立 subprocess，所以在 build() 開頭切一次即可。
DD_SCREENER_TW_LATEST_PATH = ROOT / "docs" / "dd-screener" / "tw" / "latest.json"
EPS_SNAPSHOT_TW_DIR = ROOT / "docs" / "dd-screener" / "tw" / "eps-estimates-snapshots"
EPS_DAILY_SNAPSHOT_TW_DIR = ROOT / "data" / "eps-estimates" / "daily" / "tw"
# 2026-12-29：美股小型股名單（docs/dd-screener/smallcap/）比照台股名單接上，有研究但只在小型股名單的
# 股票（例：ANF）才不會整頁無資料。
DD_SCREENER_SMALLCAP_LATEST_PATH = ROOT / "docs" / "dd-screener" / "smallcap" / "latest.json"
EPS_SNAPSHOT_SMALLCAP_DIR = ROOT / "docs" / "dd-screener" / "smallcap" / "eps-estimates-snapshots"
EPS_DAILY_SNAPSHOT_SMALLCAP_DIR = ROOT / "data" / "eps-estimates" / "daily" / "smallcap"
PEER_FALLBACK_LISTS = (DD_SCREENER_LATEST_PATH, DD_SCREENER_SMALLCAP_LATEST_PATH,
                       ROOT / "docs" / "dd-screener" / "us-wide" / "latest.json")
# 2026-12-29：有研究但只在寬名單的股票（BJ、CPAY、DAL、LSCC、RIVN、LKNCY、8046.TW）。寬名單沒有月快照，只有每日快照。
DD_SCREENER_US_WIDE_LATEST_PATH = ROOT / "docs" / "dd-screener" / "us-wide" / "latest.json"
DD_SCREENER_TW_WIDE_LATEST_PATH = ROOT / "docs" / "dd-screener" / "tw-wide" / "latest.json"
STOCK_FUND_DIR = OUT_DIR.parent / "fund"  # 個股基本面層 us.json／tw.json（build_stock_fund.py）
SUE_BREAKS_PATH = OUT_DIR / "_sue_breaks.json"        # shared file this script writes
PEAD_EVENTS_CSV = Path.home() / "v7-backtest" / "results" / "pead" / "pead_events.csv"  # read-only, outside repo
DD_DIR = ROOT / "docs" / "dd"  # read-only source（不含 docs/dd/brief/，檔名前綴不同天生排除）

# 催化劑追蹤（2026-09-26 新增，§3 附掛）：全部唯讀，scripts/build_catalyst_calendar.py
# 是這四份檔案的 owner，本檔不寫入、不重算。
CATALYST_CALENDAR_PATH = ROOT / "docs" / "catalyst" / "calendar.json"
CATALYST_VARIANCE_PATH = ROOT / "docs" / "catalyst" / "variance.json"
CATALYST_VARIANCE_HISTORY_PATH = ROOT / "docs" / "catalyst" / "variance_history.json"
CATALYST_ARCHIVE_PATH = ROOT / "docs" / "catalyst" / "archive.json"

# FunnelRank 常數 —— 唯讀抄自 scripts/build_dd_screener.py（不 import、不重算），
# 只用來把 latest.json 已存的分數拆解顯示。若上游調整權重／門檻，這裡要跟著更新。
FUNNEL_WEIGHTS = {"quality": 0.40, "moat": 0.30, "revision": 0.30}
FUNNEL_QUALITY_CRITERIA_DISPLAY = [
    {"key": "fcf", "label": "FCF≥10%", "unit": "%", "threshold": 10.0, "invert": False},
    {"key": "roic", "label": "ROIC≥15%", "unit": "%", "threshold": 15.0, "invert": False},
    {"key": "eps2y", "label": "FY+1→FY+3 CAGR≥15%", "unit": "%", "threshold": 15.0, "invert": False},
    {"key": "peg", "label": "PEG≤2.0x", "unit": "x", "threshold": 2.0, "invert": True},
]
FUNNEL_DE_REFERENCE_DISPLAY = {"key": "de", "label": "D/E≤0.7x（僅參考，不計分）", "unit": "x", "threshold": 0.7}
FUNNEL_MOAT_TREND_MULT_DISPLAY = {"↑": 1.10, "→": 1.00, "↓": 0.80}
FUNNEL_REVISION_THRESHOLD = 0.5
FUNNEL_REVISION_FY_WEIGHTS_DISPLAY = {"fy1": 0.2, "fy2": 0.3, "fy3": 0.5}


# ── 催化劑四檔 loader（cached, read-only, 每個 process 各只讀一次）───────────
_catalyst_json_cache = {}


def _load_catalyst_json(path):
    key = str(path)
    if key in _catalyst_json_cache:
        return _catalyst_json_cache[key]
    if not path.exists():
        _catalyst_json_cache[key] = None
        return None
    try:
        _catalyst_json_cache[key] = json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        _catalyst_json_cache[key] = None
    return _catalyst_json_cache[key]


# ── dd-screener loader (cached; ~2.85MB, read once per process) ─────────────
_dd_screener_cache = None


def load_dd_screener():
    global _dd_screener_cache
    if _dd_screener_cache is not None:
        return _dd_screener_cache
    if not DD_SCREENER_LATEST_PATH.exists():
        _dd_screener_cache = {"status": "no_data", "reason": "docs/dd-screener/latest.json 不存在", "stocks": []}
        return _dd_screener_cache
    try:
        d = json.loads(DD_SCREENER_LATEST_PATH.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        _dd_screener_cache = {"status": "no_data", "reason": f"docs/dd-screener/latest.json 讀取失敗：{e}", "stocks": []}
        return _dd_screener_cache
    _dd_screener_cache = {
        "status": "ok", "as_of": d.get("as_of"), "universe_size": d.get("universe_size"),
        "stocks": d.get("stocks", []), "roic_decomp_summary": d.get("roic_decomp_summary"),
        # 2026-12-11：_fy_shift_ctx 要用 EPS 估值抓取日判斷財年有沒有換；少了這欄會退回 as_of，
        # 年報剛公布、估值還沒重抓的公司（AVGO、ADBE、TD、BMO）就被錯開一年比，出現假下修 −40%
        "eps_estimates_source": d.get("eps_estimates_source"),
    }
    return _dd_screener_cache


def find_dd_screener_row(ticker):
    """回傳 (row_or_None, dd_meta)。ticker 不在 339 檔名單就回 None，呼叫端要顯示
    「不在 dd-screener 名單（339 檔）」，不能改用別的資料源頂替。"""
    dd = load_dd_screener()
    if dd.get("status") != "ok":
        return None, dd
    for row in dd["stocks"]:
        if row.get("ticker") == ticker:
            return row, dd
    return None, dd


def _load_list_rows(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8")).get("stocks", [])
    except (OSError, ValueError):
        return []


def _ticker_in_list(path, ticker):
    return any(s.get("ticker") == ticker for s in _load_list_rows(path))


def _wide_rev_90d_pct(ticker):
    """寬名單沒有 3 個月前的 Koyfin 快照：改用個股基本面層的 rev（明年 EPS 預估比 90 天前，Yahoo）。沒有就 None。"""
    if DD_SCREENER_LATEST_PATH not in (DD_SCREENER_US_WIDE_LATEST_PATH, DD_SCREENER_TW_WIDE_LATEST_PATH):
        return None
    name = "tw.json" if DD_SCREENER_LATEST_PATH == DD_SCREENER_TW_WIDE_LATEST_PATH else "us.json"
    try:
        rows = json.loads((STOCK_FUND_DIR / name).read_text(encoding="utf-8")).get("rows") or {}
    except (OSError, ValueError):
        return None
    return (rows.get(ticker) or {}).get("rev")


def select_dd_source(ticker):
    """主名單優先；只在台股、小型股或寬名單的股票，把名單與 EPS 快照路徑切到那一份。
    回傳 "main"／"tw"／"smallcap"／"us_wide"／"tw_wide"。"""
    global DD_SCREENER_LATEST_PATH, EPS_SNAPSHOT_DIR, EPS_DAILY_SNAPSHOT_DIR, _dd_screener_cache
    if _ticker_in_list(DD_SCREENER_LATEST_PATH, ticker):
        return "main"
    for name, latest, snap_dir, daily_dir in (
        ("tw", DD_SCREENER_TW_LATEST_PATH, EPS_SNAPSHOT_TW_DIR, EPS_DAILY_SNAPSHOT_TW_DIR),
        ("smallcap", DD_SCREENER_SMALLCAP_LATEST_PATH, EPS_SNAPSHOT_SMALLCAP_DIR, EPS_DAILY_SNAPSHOT_SMALLCAP_DIR),
        ("us_wide", DD_SCREENER_US_WIDE_LATEST_PATH, DD_SCREENER_US_WIDE_LATEST_PATH.parent / "eps-estimates-snapshots",
         ROOT / "data" / "eps-estimates" / "daily" / "us_wide"),
        ("tw_wide", DD_SCREENER_TW_WIDE_LATEST_PATH, DD_SCREENER_TW_WIDE_LATEST_PATH.parent / "eps-estimates-snapshots",
         ROOT / "data" / "eps-estimates" / "daily" / "tw_wide"),
    ):
        if _ticker_in_list(latest, ticker):
            DD_SCREENER_LATEST_PATH = latest
            EPS_SNAPSHOT_DIR = snap_dir
            EPS_DAILY_SNAPSHOT_DIR = daily_dir
            _dd_screener_cache = None
            _eps_snapshot_cache.clear()
            return name
    return "main"


# ── 財年代號推算（Correction 2：不能再靠 DD dd-meta 的 fy_end_month）───────────
def derive_fy_labels(info, yf_fy_label_note=None):
    """用 yfinance info['nextFiscalYearEnd']（進行中財年的財年結束日）推「今年度／
    明年度／後年度」的財年代號（如 FY27／FY28／FY29）。推不出來就退回泛用名稱。
    yf_fy_label_note 是 dd-screener 該列原始的 yf_fy_label 欄位值，只放進 method
    說明文字供交叉核對，不參與推算（該欄位語意是 xlsx 抓取時的財年位移標記，不是
    人類可讀的財年代號）。"""
    generic = {"curr": "今年度", "next": "明年度", "fy3": "後年度"}
    ts = info.get("nextFiscalYearEnd") if info else None
    if not ts:
        return {**generic, "derived": False,
                "method": "yfinance info 沒有 nextFiscalYearEnd，財年代號推不出來，改用「今年度／明年度／後年度」。"}
    try:
        y = datetime.fromtimestamp(ts, tz=timezone.utc).year
    except Exception:  # noqa: BLE001
        return {**generic, "derived": False,
                "method": "yfinance nextFiscalYearEnd 時間戳解析失敗，改用「今年度／明年度／後年度」。"}
    yy = y % 100
    note = f"（dd-screener 原始欄位 yf_fy_label={yf_fy_label_note}，僅供交叉核對）" if yf_fy_label_note else ""
    return {
        "curr": f"FY{yy:02d}", "next": f"FY{(yy + 1) % 100:02d}", "fy3": f"FY{(yy + 2) % 100:02d}",
        "derived": True,
        "method": f"用 yfinance info['nextFiscalYearEnd']（{y} 年）當進行中的財年，往後推三個財年代號{note}。",
    }


# ── EPS 估值月度快照（docs/dd-screener/eps-estimates-snapshots/）─────────────
_eps_snapshot_cache = {}


def load_eps_snapshot_by_date(snapshot_date, kind=None):
    """kind="daily"（latest.json 的 eps_rev_since_earnings_baseline_kind，2026-10-21）：
    基準是每日快照，放在 data/eps-estimates/daily/dd/YYYY-MM-DD.json；其餘照舊找月快照。"""
    if not snapshot_date:
        return None
    key = (snapshot_date, kind)
    if key in _eps_snapshot_cache:
        return _eps_snapshot_cache[key]
    found = None
    if kind == "daily":
        try:
            found = json.loads((EPS_DAILY_SNAPSHOT_DIR / f"{snapshot_date}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            found = None
        _eps_snapshot_cache[key] = found
        return found
    if EPS_SNAPSHOT_DIR.exists():
        for f in sorted(EPS_SNAPSHOT_DIR.glob("*.json")):
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                continue
            if d.get("snapshot_date") == snapshot_date:
                found = d
                break
    _eps_snapshot_cache[key] = found
    return found


def load_eps_snapshot_before(date_str):
    """護城河追蹤用：找嚴格早於 date_str（如 DD 日期）、snapshot_date 最接近的一份月度
    快照，作為「DD 當時」的 EPS 估值基準。找不到回 None（不外推、不拿更早的湊）。"""
    if not date_str or not EPS_SNAPSHOT_DIR.exists():
        return None
    best = None
    for f in sorted(EPS_SNAPSHOT_DIR.glob("*.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        sd = d.get("snapshot_date")
        if not sd or sd >= date_str:
            continue
        if best is None or sd > best.get("snapshot_date", ""):
            best = d
    return best


# 快照存的是 Koyfin 原始口徑（ADR 股票是普通股口徑、美元按當天匯率），latest.json 的
# 現值已經過 apply_adr_ratio。比較前要跟 build_dd_screener.py 一樣：基準先換成 ADR
# 口徑，再換回財報幣別算修正率（eps_fx_normalize），否則 TSM 會出現 ×5 的假上修、
# 非美元財報的公司會把匯率波動當成修正。
_SNAP_TO_ADR_KEY = {"eps_fy_curr": "fy1", "eps_fy_next": "fy2", "eps_fy3": "fy3"}
_rep_ccy_cache = None
_fx_cache = None


def _snapshot_eps_adr(ticker, trow):
    """快照列的 eps_fy_curr／eps_fy_next／eps_fy3 → ADR 口徑（非 ADR 股票原樣）。"""
    from load_eps_estimates_xlsx import apply_adr_ratio
    raw = {v: trow.get(k) for k, v in _SNAP_TO_ADR_KEY.items()}
    adj = apply_adr_ratio(ticker, raw) or raw
    return {k: adj.get(v) for k, v in _SNAP_TO_ADR_KEY.items()}


def _fx_pair(ticker, current_date, baseline_date):
    """(財報幣別, 現值日匯率, 基準日匯率)；只讀快取＋必要時抓，不寫回 data/ 快取檔。"""
    global _rep_ccy_cache, _fx_cache
    from eps_fx_normalize import (get_fx_rate, get_reporting_currency,
                                  load_fx_daily_cache, load_reporting_currency_cache)
    from dd_screener_quality import _yf_ticker_for
    if _rep_ccy_cache is None:
        _rep_ccy_cache = load_reporting_currency_cache()
    if _fx_cache is None:
        _fx_cache = load_fx_daily_cache()
    # get_reporting_currency's 2nd arg must be the yfinance symbol, not the
    # dd-screener ticker (see its docstring) — was passing `ticker` twice, which
    # silently broke FX normalization for tickers needing a symbol remap (LVMH,
    # ABB, AENA, BESI, RMS, 5274.TW, 8299.TW).
    ccy = get_reporting_currency(ticker, _yf_ticker_for(ticker), _rep_ccy_cache)
    if not ccy or ccy == "USD":
        return ccy, None, None
    return ccy, get_fx_rate(ccy, current_date, _fx_cache), get_fx_rate(ccy, baseline_date, _fx_cache)


def _fx_rate_on(ccy, date_str):
    """單一日期的本地貨幣兌 1 美元匯率，供 build_eps_snapshot_timeseries() 把每份月度
    快照（Koyfin 原始美元口徑）換成 latest.json 現值同一種本地貨幣。跟 _fx_pair 一樣
    只讀共用快取＋必要時抓，不寫回 data/ 快取檔。"""
    global _fx_cache
    if not ccy or ccy == "USD" or not date_str:
        return None
    from eps_fx_normalize import get_fx_rate, load_fx_daily_cache
    if _fx_cache is None:
        _fx_cache = load_fx_daily_cache()
    return get_fx_rate(ccy, date_str, _fx_cache)


def _fy_revision_pct_from_snapshot(current_val_usd, snapshot, ticker, fy_key, current_date=None,
                                   shift=0):
    """current_val_usd 必須是美元口徑（v1.8.5 外幣顯示轉換前的原始值，latest.json 的
    `{fy_key}_usd_orig` 欄；沒有轉換過的 ticker 就直接是 latest.json 現值本身，本來就是
    美元），才能跟快照裡同樣美元口徑的 base 相減／相除。呼叫端傳本地貨幣現值（如 2330.TW
    的 142.85 TWD）進來會被 compute_fx_normalized_revision 誤當美元再乘一次匯率，算出離
    譜的修正率（2026-09-24 bug：2330.TW 顯示 +3577%）。"""
    if snapshot is None or current_val_usd is None:
        return None
    trow = (snapshot.get("tickers") or {}).get(ticker)
    if not trow:
        return None
    # 2026-10-08：財年在基準快照到現在之間滾動過（shift=1，見 eps_fy_shift.py）時，現在的
    # FY1 對的是快照的 FY2、FY2 對 FY3、FY3 沒有基準（None），否則會拿不同財年比出假修正。
    if shift:
        from eps_fy_shift import SHIFTED_BACK_BASELINE_KEY, SHIFTED_BASELINE_KEY
        fy_key = (SHIFTED_BASELINE_KEY if shift > 0 else SHIFTED_BACK_BASELINE_KEY).get(fy_key)
        if fy_key is None:
            return None
    base = _snapshot_eps_adr(ticker, trow).get(fy_key)
    if base in (None, 0):
        return None
    from eps_fx_normalize import compute_fx_normalized_revision
    base_date = str(snapshot.get("snapshot_date") or "")[:10]
    ccy, fx_cur, fx_base = _fx_pair(ticker, current_date, base_date) if current_date else (None, None, None)
    pct, _ = compute_fx_normalized_revision(current_val_usd, base, ccy, fx_cur, fx_base)
    return pct


def _fy_shift_ctx(row, info):
    """fy_shift 的共用輸入：(last FYE, 上次財報日, EPS 估值本身的抓取日)。
    last FYE 優先用 latest.json 的 fiscal_year_end，沒有再退回 yfinance info 的 lastFiscalYearEnd。
    「現在」這一側用 EPS 估值的抓取日（每週一次），不是 latest.json 的 as_of（每天）：
    兩次抓取之間公布年報時，估值還沒滾動，用 as_of 會誤判成已滾動。與 dd-screener 一致。"""
    dd = load_dd_screener()
    dd_as_of = str(dd.get("as_of") or "")[:10] or None
    fye = row.get("fiscal_year_end")
    if not fye and info and info.get("lastFiscalYearEnd"):
        try:
            fye = datetime.fromtimestamp(int(info["lastFiscalYearEnd"]), tz=timezone.utc).date().isoformat()
        except (TypeError, ValueError, OSError):
            fye = None
    cur_date = (dd.get("eps_estimates_source") or {}).get("snapshot_date") or dd_as_of
    return fye, row.get("last_earnings_date"), cur_date


_COL_TO_FK = {1: "eps_fy_curr", 2: "eps_fy_next", 3: "eps_fy3"}


def _cal_year_ctx(row, info):
    """日曆年基準的共用輸入（所有公司同一組年份，見 eps_fy_shift 底部說明）。
    回傳 dict：fye, le, cur_date, display_years, condition_years, cur_fy1_end。
    cur_date＝EPS 估值抓取日（與 _fy_shift_ctx 同一個）。"""
    from eps_fy_shift import (condition_calendar_years, display_calendar_years,
                              snapshot_fy1_end)
    fye, le, cur_date = _fy_shift_ctx(row, info)
    cur_fy1_end = snapshot_fy1_end(fye, cur_date, row.get("past_earnings_dates"),
                                   row.get("eps_source"), le) if cur_date else None
    return {"fye": fye, "le": le, "cur_date": cur_date,
            "display_years": display_calendar_years(cur_date),
            "condition_years": condition_calendar_years(cur_date),
            "cur_fy1_end": cur_fy1_end}


def build_eps_snapshot_timeseries(ticker, info=None):
    """全部月度快照裡，這檔在「今年／明年／後年」（所有公司同一組日曆年）的 EPS 估計，
    依快照日期排序 —— 給第②格「股價 vs EPS 估值」疊圖用。同一天有兩個檔案（如
    2026-05.json / 2026-05-25.json 都是 2026-05-26）時，用檔名排序較後者覆蓋。

    每份快照先用 snapshot_fy1_end 判斷它的 FY1 欄指向哪一個財年，再用 calendar_year_columns
    把日曆年對到 FY1／FY2／FY3 欄；對不到的年份該點為 None（斷線，不畫成 0）。

    快照檔一律是 Koyfin 原始美元口徑；latest.json 的現值對 .TW/.T/.HK/.KS 等外幣掛牌
    已被 build_dd_screener.py v1.8.5 換成本地貨幣（見 eps_display_currency 欄）。
    latest.json 現值是本地貨幣時，每份歷史快照用「快照當天」的匯率換成同一種本地貨幣，
    查不到匯率的點寧可捨棄也不要混單位畫圖（2026-09-24 2330.TW bug）。"""
    if not EPS_SNAPSHOT_DIR.exists():
        return {"status": "no_data", "reason": "docs/dd-screener/eps-estimates-snapshots/ 目錄不存在"}
    row, dd = find_dd_screener_row(ticker)
    if row is None:
        return {"status": "no_data", "reason": f"{ticker} 不在 dd-screener 名單"}
    local_ccy = row.get("eps_display_currency")
    convert_to_local = bool(local_ccy and local_ccy != "USD")
    from eps_fy_shift import calendar_year_columns, snapshot_fy1_end
    ctx = _cal_year_ctx(row, info)
    years = ctx["display_years"]
    if not years or not ctx["fye"]:
        return {"status": "no_data", "reason": "缺會計年度結束日，無法對齊到日曆年"}
    keys = ["eps_y0", "eps_y1", "eps_y2"]
    dedup = {}
    for f in sorted(EPS_SNAPSHOT_DIR.glob("*.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        sd = str(d.get("snapshot_date") or "")[:10]   # 有些快照日期帶說明文字，只取日期
        trow = (d.get("tickers") or {}).get(ticker)
        if not sd or not trow:
            continue
        adj = _snapshot_eps_adr(ticker, trow)
        fy1_end = snapshot_fy1_end(ctx["fye"], sd, row.get("past_earnings_dates"),
                                   trow.get("source"), ctx["le"])
        cols = calendar_year_columns(fy1_end, years)
        fx = None
        if convert_to_local:
            fx = _fx_rate_on(local_ccy, sd)
            if fx is None:
                continue  # 這個快照日的匯率查不到，捨棄而不是混美元原值進本地貨幣的線
        pt = {"snapshot_date": sd}
        for key, y in zip(keys, years):
            k = cols.get(y)
            v = adj.get(_COL_TO_FK[k]) if k else None
            if v is not None and fx is not None:
                v = round(v * fx, 2)
            pt[key] = v
        dedup[sd] = pt
    # 最後一點＝latest.json 目前值（快照目錄只存過去的基準，不含當期；現值本身已經是
    # 本地貨幣，不用再換算）
    if dd.get("as_of"):
        cur_cols = calendar_year_columns(ctx["cur_fy1_end"], years)
        pt = {"snapshot_date": str(dd["as_of"])[:10]}
        for key, y in zip(keys, years):
            k = cur_cols.get(y)
            pt[key] = row.get(_COL_TO_FK[k]) if k else None
        dedup[pt["snapshot_date"]] = pt
    points = sorted(dedup.values(), key=lambda p: p["snapshot_date"])
    if not points:
        return {"status": "no_data", "reason": f"{ticker} 不在任何月度 EPS 估值快照檔案中"}
    return {"status": "ok", "points": points, "years": list(years),
            "year_cols": {str(y): k for y, k in calendar_year_columns(ctx["cur_fy1_end"], years).items()}}


def _price_pct_change_since(df_full, since_date_str, current_price):
    """自 since_date_str 後第一個交易日算到現在的股價漲跌幅（%），回傳
    (漲跌幅, 實際採用的基準交易日)。找不到就回 (None, None)。"""
    if not since_date_str:
        return None, None
    try:
        since_ts = pd.Timestamp(since_date_str)
    except Exception:  # noqa: BLE001
        return None, None
    sub = df_full[df_full.index >= since_ts]
    if sub.empty:
        return None, None
    base_price = float(sub["Close"].iloc[0])
    if base_price == 0:
        return None, None
    return (current_price / base_price - 1) * 100.0, sub.index[0].strftime("%Y-%m-%d")


# ── ①獲利預估與修正 ──────────────────────────────────────────────────────────


def fetch_prev_fy_actual_eps(row, card1):
    """前一財年實際 EPS。2026-09-25 起改讀 docs/dd-screener/latest.json 的
    eps_year_ago（build_dd_screener.py 用 yfinance Ticker.earnings_estimate 的
    0y.yearAgoEps 算好、寫進 latest.json 的既有欄位——跟 eps_fy_curr 同一次
    _fetch_live_fy_eps() 呼叫抓的，本頁不再自己呼叫 yfinance；那支 API 在
    GitHub Actions runner 上會被 Yahoo crumb 驗證擋掉，全部 339 檔回傳空值）。
    同列的 yfinance 0y 預估（eps_year_ago_0y_avg）跟本頁今年度估計差 3% 內才採用（財年、幣別都要對上）。
    刻意不放進 eps_revision（判斷層，沒觸發不
    改版），獨立成 judgment_core.eps_prev_fy，每次 build 都更新。"""
    if row is None:
        return {"status": "no_data", "reason": "不在 dd-screener 名單（339 檔），latest.json 沒有 eps_year_ago"}
    year_ago = row.get("eps_year_ago")
    if year_ago is None:
        return {"status": "no_data", "reason": "latest.json 沒有前一年實際 EPS（eps_year_ago）"}
    curr_label = (card1.get("fy_labels") or {}).get("curr") or ""
    # 財年／幣別核對：eps_year_ago 是 yfinance 0y 列的 yearAgoEps，同列的 0y 預估
    # （eps_year_ago_0y_avg）要跟本頁今年度估計差 3% 內才採用——跟改源前同一條規則，
    # 同時擋住財年錯位與幣別不同（例如 yfinance 報 EUR／TWD、Koyfin 報 USD）。
    cur = card1["table"][0]["current_estimate"] if card1.get("status") == "ok" and card1.get("table") else None
    avg = row.get("eps_year_ago_0y_avg")
    if not cur or not avg or abs(float(avg) / cur - 1) > 0.03:
        return {"status": "no_data",
                "reason": f"yfinance 今年度預估 {avg} 跟本頁 {cur} 對不上，財年或幣別可能錯位，不採用"}
    m = re.match(r"FY(\d+)", curr_label)
    prev_label = f"FY{int(m.group(1)) - 1:02d}" if m else "前一年"
    return {"status": "ok", "fy": prev_label, "actual_eps": round(float(year_ago), 4),
            "method": ("docs/dd-screener/latest.json 的 eps_year_ago（yfinance Ticker.earnings_estimate 的 "
                       "0y.yearAgoEps，跟本頁今年度估計同口徑），build_dd_screener.py 算好、本頁不再自己呼叫 yfinance。")}


def build_cockpit_status(ticker):
    """選股主控台（/cockpit/）的陣容狀態，讀 docs/engine/arena.json（擁有層引擎週更）。
    分組與主控台「陣容」表一致：核心席 core_seats、等待池 sat_seats、核心板凳 core_bench；
    都不在就看 not_in_pool，再不在就是不在主控台名單。時機燈照抄引擎給的 lamp.label。"""
    path = OUT_DIR.parent.parent / "engine" / "arena.json"
    try:
        a = json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        return {"status": "no_data", "reason": f"讀不到 engine/arena.json：{e}"}
    out = {"status": "ok", "as_of": str(a.get("run_timestamp") or "")[:10],
           "regime": (a.get("regime") or {}).get("label"), "group": "不在主控台名單", "position": None, "lamp": None}
    for key, name in (("core_seats", "核心席"), ("sat_seats", "等待池"), ("core_bench", "核心板凳"), ("not_in_pool", "不在席位池")):
        for i, x in enumerate(a.get(key) or [], 1):
            if x.get("ticker") == ticker:
                out.update({"group": name, "position": i if key in ("core_seats", "sat_seats") else None,
                            "lamp": (x.get("lamp") or {}).get("label"), "route_why": x.get("route_why")})
                return out
    return out


def build_analyst_targets(dd_row, dd_as_of, price, week52_low, week52_high):
    """分析師目標價與 52 週區間。2026-09-25 起不再呼叫 yfinance Ticker.info（GitHub
    Actions runner 上會被 Yahoo crumb 驗證擋掉，全數回傳空值）。目標價低／高／平均改讀
    docs/dd-screener/latest.json 的 fund.target_low／target_high／target_avg（Koyfin，
    跟 dd-screener 表格同一份資料，as_of 見 latest.json 的 as_of，不是本頁重算）；
    Koyfin 沒有中位數、分析師人數對應欄位，維持 None，頁面對應格不顯示。52 週高低
    改用本頁已經抓到的股價歷史（跟封面／首屏同一份 price_history 逐日 High／Low 的
    最大最小值），不再依賴 yfinance 的 fiftyTwoWeekHigh/Low。刻意不放進 judgment_core／
    JUDGMENT_SECTIONS：這裡本質上是每天都可能變的行情層資料，所以跟 cockpit／
    eps_prev_fy 一樣放在 full 頂層，永遠用最新一次 build 重算，缺欄位就回 None，
    不沿用舊值。"""
    fund = (dd_row.get("fund") if dd_row else None) or {}
    target_low = fund.get("target_low")
    target_mean = fund.get("target_avg")
    target_high = fund.get("target_high")
    target_median = None   # Koyfin fund 沒有中位數欄位
    num_analysts = None    # Koyfin fund 沒有分析師人數欄位

    if all(v is None for v in (target_low, target_mean, target_high, week52_low, week52_high)):
        return {"status": "no_data", "reason": "latest.json 沒有 Koyfin 目標價，股價歷史也不足以算 52 週區間"}

    upside_to_mean_pct = r2((target_mean / price - 1) * 100, 2) if target_mean and price else None
    pct_in_52w_range = (
        r2((price - week52_low) / (week52_high - week52_low) * 100, 1)
        if week52_low is not None and week52_high is not None and week52_high > week52_low else None
    )

    return {
        "status": "ok",
        "target_low": r2(target_low), "target_median": target_median,
        "target_mean": r2(target_mean), "target_high": r2(target_high),
        "num_analysts": num_analysts,
        "week52_low": r2(week52_low), "week52_high": r2(week52_high),
        "upside_to_mean_pct": upside_to_mean_pct,
        "pct_in_52w_range": pct_in_52w_range,
        "as_of": dd_as_of,  # 目標價的資料日期（Koyfin，latest.json 的 as_of）；52 週區間用本頁當天股價歷史，沒有獨立日期
        "price_ruler": [
            {"label": "52週低", "value": r2(week52_low)},
            {"label": "目標價低", "value": r2(target_low)},
            {"label": "目前股價", "value": r2(price)},
            {"label": "目標價平均", "value": r2(target_mean)},
            {"label": "目標價高", "value": r2(target_high)},
            {"label": "52週高", "value": r2(week52_high)},
        ],
        "method": ("目標價低／平均／高：docs/dd-screener/latest.json 的 fund.target_low／target_avg／"
                   f"target_high（Koyfin，資料日 {dd_as_of or '無資料'}）；52 週高／低：本頁股價歷史"
                   "（近一年交易日 High／Low 的最大最小值）；中位數、分析師人數 Koyfin 無對應欄位，無資料。"
                   "2026-09-25 起不再呼叫 yfinance Ticker.info（GitHub Actions runner IP 被 Yahoo 擋掉）。"),
    }


def build_card_eps_revision(ticker, row, info, analyst_rev=None):  # analyst_rev：舊參數，不再輸出（測試與呼叫端相容）
    fy_labels = derive_fy_labels(info, row.get("yf_fy_label") if row else None)
    if row is None:
        return {"status": "no_data", "reason": "不在 dd-screener 名單（339 檔）", "fy_labels": fy_labels}

    # 2026-12-11：財年代號改跟 EPS 數字同一個來源判斷。yfinance 在年度結束日就換年，
    # Koyfin 要等年報後重抓才換；兩者錯開的那幾天，用 yfinance 的代號會把 FY26 的數字標成 FY27。
    _fy1_end = _cal_year_ctx(row, info).get("cur_fy1_end")
    if _fy1_end:
        _yy = _fy1_end.year % 100
        fy_labels = {"curr": f"FY{_yy:02d}", "next": f"FY{(_yy + 1) % 100:02d}", "fy3": f"FY{(_yy + 2) % 100:02d}",
                     "derived": True,
                     "method": f"用 EPS 估值抓取日當時進行中的財年（{_fy1_end.isoformat()} 結束）往後推三個財年代號，"
                               "財年以結束那年命名。"}

    fund = row.get("fund") or {}
    fy_keys = ["eps_fy_curr", "eps_fy_next", "eps_fy3"]
    fy_names = [fy_labels["curr"], fy_labels["next"], fy_labels["fy3"]]
    revision_pct_keys = ["eps_fy_curr_revision_pct", "eps_fy_next_revision_pct", "eps_fy3_revision_pct"]

    dd_as_of = str(load_dd_screener().get("as_of") or "")[:10] or None
    snap_1m = load_eps_snapshot_by_date(row.get("eps_revision_baseline_date"))
    snap_3m = load_eps_snapshot_by_date(row.get("eps_rev_3m_baseline_date"))
    _since_date = row.get("eps_rev_since_earnings_baseline_date")
    snap_since = (load_eps_snapshot_by_date(_since_date, "daily")
                  if row.get("eps_rev_since_earnings_baseline_kind") == "daily"
                  else load_eps_snapshot_by_date(_since_date))

    # 2026-10-08：財年滾動偵測（與 dd-screener 同一個 eps_fy_shift.fy_shift）。
    from eps_fy_shift import fy_shift
    _fye, _le, _eps_cur_date = _fy_shift_ctx(row, info)

    def _shift_for(snap):
        if not snap:
            return 0
        # 來源感知：yfinance 快照在財年結束日就滾動，Koyfin（xlsx）要等年報
        _bsrc = ((snap.get("tickers") or {}).get(ticker) or {}).get("source")
        return fy_shift(_fye, _le, snap.get("snapshot_date"), _eps_cur_date,
                        row.get("past_earnings_dates"), _bsrc, row.get("eps_source"))[0]

    shift_3m = _shift_for(snap_3m)
    shift_since = _shift_for(snap_since)

    # 2026-10-08：日曆年基準。篩選年 T1（今年 6 月起 = 明年）對到「現在」的第 k 欄，
    # 與基準快照「同一個財年」比（沿用上面的 shift，k 欄在基準快照的位置由 shift 換算）。
    from eps_fy_shift import calendar_year_columns
    _ctx = _cal_year_ctx(row, info)
    cy_revision = {"year": None, "col": None, "reason": "缺會計年度結束日，無法對到日曆年"}
    if _ctx["condition_years"]:
        _t1 = _ctx["condition_years"][0]
        _k = calendar_year_columns(_ctx["cur_fy1_end"], [_t1]).get(_t1) if _ctx["cur_fy1_end"] else None
        cy_revision = {"year": _t1, "col": _k, "reason": None if _k else
                       ("缺會計年度結束日，無法對到日曆年" if not _ctx["cur_fy1_end"]
                        else f"{_t1} 年不在目前三個預估財年內")}
        if _k:
            _fk = fy_keys[_k - 1]
            _usd = row.get(f"{_fk}_usd_orig")
            if _usd is None:
                _usd = row.get(_fk)
            snap_1m_shift = _shift_for(snap_1m)
            cy_revision.update({
                "fy_label": fy_names[_k - 1],
                "current_estimate": r2(row.get(_fk), 2),
                "vs_last_month_pct": r2(_fy_revision_pct_from_snapshot(_usd, snap_1m, ticker, _fk, dd_as_of, shift=snap_1m_shift), 2),
                "vs_3m_ago_pct": r2(_fy_revision_pct_from_snapshot(_usd, snap_3m, ticker, _fk, dd_as_of, shift=shift_3m), 2),
                "vs_since_earnings_pct": r2(_fy_revision_pct_from_snapshot(_usd, snap_since, ticker, _fk, dd_as_of, shift=shift_since), 2),
            })
            if cy_revision["vs_3m_ago_pct"] is None and _k == 2 and _wide_rev_90d_pct(ticker) is not None:
                cy_revision.update({"vs_3m_ago_pct": _wide_rev_90d_pct(ticker), "vs_3m_source": "yahoo"})

    table_rows = []
    for name, fk, revk in zip(fy_names, fy_keys, revision_pct_keys):
        cur_val = row.get(fk)
        # 2026-09-24 fix: 外幣掛牌（.TW 等）的 row.get(fk) 是 v1.8.5 換算過的本地貨幣顯示值
        # （如 2330.TW 142.85 TWD），不能直接餵給 _fy_revision_pct_from_snapshot —— 它跟快照
        # 一樣要美元口徑才能正確 FX 正規化。有轉換過的 ticker 用 latest.json 存的美元原值
        # （`{fk}_usd_orig`）；沒轉換過的 ticker（USD 本身、或轉換失敗）該欄是 None，退回
        # cur_val 本身（本來就是美元）。
        cur_val_usd = row.get(f"{fk}_usd_orig")
        if cur_val_usd is None:
            cur_val_usd = cur_val
        table_rows.append({
            "fy": name,
            "current_estimate": r2(cur_val, 2),
            "vs_last_month_pct": r2(row.get(revk), 2),
            "vs_3m_ago_pct": r2(_fy_revision_pct_from_snapshot(cur_val_usd, snap_3m, ticker, fk, dd_as_of, shift=shift_3m), 2),
            "vs_since_earnings_pct": r2(_fy_revision_pct_from_snapshot(cur_val_usd, snap_since, ticker, fk, dd_as_of, shift=shift_since), 2),
        })

    # eps_path_chart（下方）把「目前共識」（row.get(fk)，外幣掛牌是本地貨幣）跟兩份歷史
    # 快照畫在同一張圖同一軸，快照值也要換成同一種本地貨幣，否則同一支 .TW 股票會出現
    # 「目前 142.85 TWD」對「上月 4.49 美元」同軸失真（2026-09-24 bug，跟 eps_price_overlay
    # 同一類）。local_ccy/convert_to_local 沿用 row 的 eps_display_currency 判斷。
    local_ccy = row.get("eps_display_currency")
    convert_to_local = bool(local_ccy and local_ccy != "USD")

    def _snap_val(snap, fk):
        if not snap:
            return None
        trow = snap.get("tickers", {}).get(ticker)
        if not trow:
            return None
        val = _snapshot_eps_adr(ticker, trow).get(fk)
        if val is None:
            return None
        if convert_to_local:
            fx = _fx_rate_on(local_ccy, str(snap.get("snapshot_date") or "")[:10])
            if fx is None:
                return None  # 這份快照日的匯率查不到，寧可缺資料也不要混單位
            val = val * fx
        return r2(val, 2)

    eps_path_chart = {
        "fy_labels": fy_names,
        "series": [
            {"name": "目前共識", "values": [r2(row.get(fk), 2) for fk in fy_keys]},
            {"name": "上個月快照" + (f"（{row['eps_revision_baseline_date']}）" if row.get("eps_revision_baseline_date") else "（無資料）"),
             "values": [_snap_val(snap_1m, fk) for fk in fy_keys]},
            {"name": "3個月前快照" + (f"（{row['eps_rev_3m_baseline_date']}）" if row.get("eps_rev_3m_baseline_date") else "（無資料）"),
             "values": [_snap_val(snap_3m, fk) for fk in fy_keys]},
        ],
    }

    rev_yoy_bars = [
        {"label": "上上上季", "value": r2(fund.get("rev_yoy_fq3_pct"), 2)},
        {"label": "上上季", "value": r2(fund.get("rev_yoy_fq2_pct"), 2)},
        {"label": "上季", "value": r2(fund.get("rev_yoy_fq1_pct"), 2)},
        {"label": "最新季", "value": r2(fund.get("rev_yoy_fq0_pct"), 2)},
    ]

    return {
        "status": "ok",
        "fy_labels": fy_labels,
        "cy_revision": cy_revision,
        "eps_display_currency": row.get("eps_display_currency"),  # 2026-12-11：結論卡寫單位用
        "table": table_rows,
        "table_baseline_dates": {
            "vs_last_month": row.get("eps_revision_baseline_date"),
            "vs_3m_ago": row.get("eps_rev_3m_baseline_date"),
            "vs_since_earnings": row.get("eps_rev_since_earnings_baseline_date"),
            "since_earnings_anchor": row.get("eps_rev_anchor"),
            "since_earnings_days": row.get("eps_rev_since_earnings_days"),
            "since_earnings_baseline_kind": row.get("eps_rev_since_earnings_baseline_kind"),
        },
        "table_fy_shift": {"vs_3m_ago": shift_3m, "vs_since_earnings": shift_since},
        "table_method": (
            "「較上月」直接用 dd-screener 已經算好的逐財年修正百分比；「近 3 個月」與「自上次財報以來」"
            "改用當時的月度 EPS 估值快照（docs/dd-screener/eps-estimates-snapshots/）比對現在的估值，"
            "逐財年重算 (現在−快照)÷|快照|×100%，算法跟 dd-screener 算「較上月」一樣，只是換比較基準日；"
            "快照缺該財年資料就記為無資料。「自上次財報以來」的基準直接用 dd-screener latest.json 的 "
            "eps_rev_since_earnings_baseline：有每日快照時是財報前最後一天的每日快照，沒有時才用月度快照。"
        ),
        "eps_path_chart": eps_path_chart,
        "rev_yoy_bars": rev_yoy_bars,
        "cagr_3y": {
            "eps_cagr_3y_pct": r2(fund.get("est_eps_cagr_3y_pct"), 2),
            "rev_cagr_3y_pct": r2(fund.get("est_rev_cagr_3y_pct"), 2),
        },
        # 2026-09-26 新增：2 年期 EPS 修正，放在既有 1 年期修正（上面 table 的「近3個月／
        # 自上次財報以來」）旁邊比對。row 的頂層欄位（不是 fund 底下），直接抄
        # dd-screener 已算好的值，不重算；eps_source／eps_basis 是這組數字的來源與口徑
        # 小字說明（"xlsx"＝券商 Excel、"yfinance"＝yfinance 預設）。
        "eps2y": {
            "eps2y_live": row.get("eps2y_live"),
            "eps2y_live_method": row.get("eps2y_live_method"),
            "eps2y_revision_pp": row.get("eps2y_revision_pp"),
            "eps2y_revision_dir": row.get("eps2y_revision_dir"),
            "eps2y_prev_month": row.get("eps2y_prev_month"),
            "eps2y_prev_month_date": row.get("eps2y_prev_month_date"),
            "eps_source": row.get("eps_source"),
            "eps_basis": row.get("eps_basis"),
        },
    }


# ── ②股價趨勢×獲利（含原「趨勢狀態」內容合併）────────────────────────────────
def build_card_price_vs_eps(ticker, row, df_full, current_price, card1, info=None):
    if row is None:
        return {"status": "no_data", "reason": "不在 dd-screener 名單（339 檔），股價 vs 獲利估值比較無法進行"}

    fund = row.get("fund") or {}
    # 2026-10-08：EPS 變動改用日曆年 T1（目前 2027）的修正，不再用各公司自己的「明年度」。
    cy = (card1.get("cy_revision") or {}) if card1.get("status") == "ok" else {}
    cy_year = cy.get("year")
    cy_reason = None if cy.get("col") else (cy.get("reason") or "無法對到日曆年")

    # 股價起點＝EPS 基準快照日（dd-screener 取財報前最後一次快照），兩邊同一個起點，
    # 推出來的本益比變化才不會混到兩段不同期間。
    price_chg_since_earn, since_earn_base_date = _price_pct_change_since(
        df_full, row.get("eps_rev_since_earnings_baseline_date") or row.get("last_earnings_date"), current_price)
    price_chg_1m, base_1m_date = _price_pct_change_since(
        df_full, row.get("eps_revision_baseline_date"), current_price)
    price_chg_3m, base_3m_date = _price_pct_change_since(
        df_full, row.get("eps_rev_3m_baseline_date"), current_price)

    def _implied_pe_chg(price_chg, eps_chg):
        if price_chg is None or eps_chg is None or eps_chg <= -99.9:
            return None
        return ((1 + price_chg / 100.0) / (1 + eps_chg / 100.0) - 1) * 100.0

    eps_chg_since_earn = cy.get("vs_since_earnings_pct")
    eps_chg_1m = cy.get("vs_last_month_pct")
    eps_chg_3m = cy.get("vs_3m_ago_pct")

    periods = [
        {
            "label": "上次財報前後",
            "earnings_date": row.get("last_earnings_date"),
            "base_date": since_earn_base_date or row.get("last_earnings_date"),
            "price_chg_pct": r2(price_chg_since_earn, 2),
            "eps_cy_chg_pct": eps_chg_since_earn,
            "eps_cy_year": cy_year,
            "eps_cy_reason": cy_reason,
            "implied_ntm_pe_chg_pct": r2(_implied_pe_chg(price_chg_since_earn, eps_chg_since_earn), 2),
        },
        {
            "label": "近1個月",
            "base_date": base_1m_date or row.get("eps_revision_baseline_date"),
            "price_chg_pct": r2(price_chg_1m, 2),
            "eps_cy_chg_pct": eps_chg_1m,
            "eps_cy_year": cy_year,
            "eps_cy_reason": cy_reason,
            "implied_ntm_pe_chg_pct": r2(_implied_pe_chg(price_chg_1m, eps_chg_1m), 2),
        },
        {
            "label": "近3個月",
            "base_date": base_3m_date or row.get("eps_rev_3m_baseline_date"),
            "price_chg_pct": r2(price_chg_3m, 2),
            "eps_cy_chg_pct": eps_chg_3m,
            "eps_cy_year": cy_year,
            "eps_cy_reason": cy_reason,
            "implied_ntm_pe_chg_pct": r2(_implied_pe_chg(price_chg_3m, eps_chg_3m), 2),
        },
    ]

    # 2026-12-11：Koyfin 的 NTM 本益比是快照那天的股價算的（fund.last_price_local），
    # 股價大動時會跟現價差很多（TSM 12-01 快照 16.6x、12-10 股價跌 14% 後仍顯示 16.6x）。
    # 改成「快照本益比 × 現價 ÷ 快照價」：預估獲利沿用快照，股價用本頁最新收盤。
    # 兩個價格比值超出 0.5～2 倍（疑似拆股或幣別對不上）或缺快照價時，照舊用快照值。
    pe_snap = fund.get("pe_ntm_x")
    p_snap = fund.get("last_price_local")
    pe_ntm_live, pe_ntm_method = pe_snap, "snapshot"
    if pe_snap is not None and p_snap and current_price and p_snap > 0:
        ratio = current_price / p_snap
        if 0.5 <= ratio <= 2:
            pe_ntm_live, pe_ntm_method = r2(pe_snap * ratio, 1), "live_price"
    avg5 = fund.get("pe_ntm_5y_avg_x")
    if pe_ntm_method == "live_price" and avg5 and avg5 > 0:
        pe_vs_5y_live = r2(pe_ntm_live / avg5, 2)
        pe_vs_5y_flag_live = pe_vs_5y_live > 1.5   # 門檻同 build_dd_screener.py
    else:
        pe_vs_5y_live, pe_vs_5y_flag_live = row.get("pe_vs_5y_x"), row.get("pe_vs_5y_flag")

    eps_ts = build_eps_snapshot_timeseries(ticker, info)
    price_series = None
    if eps_ts.get("status") == "ok" and eps_ts["points"]:
        start = pd.Timestamp(eps_ts["points"][0]["snapshot_date"])
        sub = df_full[df_full.index >= start]
        price_series = [{"date": idx.strftime("%Y-%m-%d"), "close": r2(row2["Close"])} for idx, row2 in sub.iterrows()]

    return {
        "status": "ok",
        "periods": periods,
        "period_method": (
            "股價漲跌用 yfinance 收盤價，自比較基準日後第一個交易日算到現在；獲利估值變動用篩選年度"
            f"（目前為 {cy_year} 日曆年）EPS 估計的變動，算法跟第①格「較上月／近3個月／自上次財報以來」一樣；隱含本益比變動"
            "≈ (1+股價漲跌%)÷(1+EPS估值變動%)−1，股價漲幅大於獲利估值漲幅代表隱含本益比同步擴張，"
            "反之則收斂，這只是算術換算，不是重新估值。"
        ),
        "pe_bullet": {
            "pe_ntm_x": pe_ntm_live,
            "pe_ntm_snapshot_x": fund.get("pe_ntm_x"),
            "pe_ntm_snapshot_price": fund.get("last_price_local"),
            "pe_ntm_price_method": pe_ntm_method,
            "pe_ntm_5y_avg_x": fund.get("pe_ntm_5y_avg_x"),
            "pct_5y": row.get("pct_5y"),
            "live_peg": row.get("live_peg"),
        },
        # 2026-09-26 新增：現值對自己 5 年歷史區間的位置——本益比、股價淨值比各一組，
        # 加上分析師目標價的離散度（target_range_x＝目標高／目標低）。flag 全部抄
        # dd-screener 算好的布林值，不重算門檻；true＝比歷史均值貴、或目標價分歧大，
        # 純粹描述現況，不是買賣建議。
        "vs_own_history": {
            "pe_vs_5y_x": pe_vs_5y_live, "pe_vs_5y_flag": pe_vs_5y_flag_live,
            "pb_vs_5y_x": row.get("pb_vs_5y_x"), "pb_vs_5y_flag": row.get("pb_vs_5y_flag"),
            "target_range_x": row.get("target_range_x"), "target_range_flag": row.get("target_range_flag"),
        },
        "eps_price_overlay": {
            "eps_points": eps_ts.get("points") if eps_ts.get("status") == "ok" else [],
            "eps_status": eps_ts.get("status"), "eps_reason": eps_ts.get("reason"),
            "years": eps_ts.get("years"), "year_cols": eps_ts.get("year_cols"),
            "price_series": price_series or [],
            "method": ("三條線是今年、明年、後年三個日曆年（所有公司同一組年份）；財年落在哪一年，"
                       "看它大部分月份落在哪一年；線中斷代表該快照的三個預估財年不含該年。"
                       "股價：yfinance 日收盤價，從第一份快照的日期開始。"),
        },
        "dist_ath_pct": row.get("ma", {}).get("dist_ath_pct") if isinstance(row.get("ma"), dict) else None,
        "dist_ath_source": "dd-screener latest.json 的 ma.dist_ath_pct（近似歷史新高，非本頁自算）",
    }


# ── ③財報驚喜 ────────────────────────────────────────────────────────────────
def fetch_earnings_dates_df(ticker_obj, limit=20):
    try:
        ed = ticker_obj.get_earnings_dates(limit=limit)
    except Exception as e:  # noqa: BLE001
        return None, f"yfinance get_earnings_dates 例外：{e}"
    if ed is None or ed.empty:
        return None, "yfinance 未回傳 earnings_dates"
    ed = ed.sort_index()
    idx = ed.index
    if idx.tz is not None:
        idx = idx.tz_localize(None)
    ed.index = idx
    return ed, None


def fetch_earnings_surprises(ed, err, n=8):
    if ed is None:
        return {"status": "no_data", "reason": err}
    reported = ed[ed["Reported EPS"].notna()].tail(n)
    if reported.empty:
        return {"status": "no_data", "reason": "近期無已公布財報的 Surprise% 資料"}
    quarters = [{
        "date": dt.strftime("%Y-%m-%d"),
        "eps_estimate": r2(r.get("EPS Estimate"), 3),
        "reported_eps": r2(r.get("Reported EPS"), 3),
        "surprise_pct": r2(r.get("Surprise(%)"), 2),
    } for dt, r in reported.iterrows()]
    return {"status": "ok", "quarters": quarters,
            "method": ("yfinance Ticker.get_earnings_dates()，取有 Reported EPS 的最近 8 季，Surprise% 是 "
                       "yfinance 自帶欄位（實際 EPS 對分析師預估 EPS 的百分比差）。")}


def compute_sue(ed, err):
    """SUE（Standardized Unexpected Earnings）＝(本季EPS−去年同季EPS)÷過去8組同季年增差
    的標準差(ddof=1)。年增差需相隔 340–385 天才計入，湊不滿 8 組記為無資料。方法對齊
    ~/v7-backtest 的 PEAD 回測規格；EPS 用 yfinance Reported EPS（分析師慣例口徑），跟
    回測用的 SEC GAAP 稀釋 EPS 口徑不同——分組對照僅供參考，見下方 sue_breaks 說明。"""
    if ed is None:
        return {"status": "no_data", "reason": err}
    reported = ed[ed["Reported EPS"].notna()]
    dates = list(reported.index.to_pydatetime())
    eps_vals = list(reported["Reported EPS"].values)
    n = len(eps_vals)
    if n < 12:
        return {"status": "no_data",
                "reason": f"yfinance 已公布財報季數不足 12 季（僅 {n} 季），無法湊滿 8 組年增差算標準差"}

    season_diffs = []
    for k in range(8):
        i = n - 1 - k
        j = i - 4
        if j < 0:
            return {"status": "no_data", "reason": f"只湊到 {len(season_diffs)} 組年增差，不足 8 組"}
        days = abs((dates[i] - dates[j]).days)
        if not (340 <= days <= 385):
            return {"status": "no_data",
                    "reason": f"第 {k + 1} 組同季年增差的財報間隔為 {days} 天，不在 340–385 天正常範圍，"
                              "可能財報季別不規則"}
        season_diffs.append(eps_vals[i] - eps_vals[j])

    sigma_8q = float(np.std(season_diffs, ddof=1))
    if sigma_8q == 0:
        return {"status": "no_data", "reason": "過去 8 組年增差標準差為 0，SUE 無法計算"}
    sue = season_diffs[0] / sigma_8q
    return {
        "status": "ok", "sue": r2(sue, 3),
        "latest_period_end": dates[-1].strftime("%Y-%m-%d"),
        "latest_reported_eps": r2(eps_vals[-1], 3),
        "latest_season_diff": r2(season_diffs[0], 4),
        "sigma_8q": r2(sigma_8q, 4),
        "n_quarters_used": n,
        "method": ("SUE＝(本季EPS−去年同季EPS)÷過去8組同季年增差的標準差(ddof=1)；年增差需相隔340–385天才計入。"
                   "EPS 用 yfinance Reported EPS（分析師慣例口徑），跟 PEAD 回測用的 SEC GAAP 稀釋 EPS 口徑不同，"
                   "方法對齊 ~/v7-backtest 的 PEAD 回測規格。"),
    }


def build_sue_breaks():
    if not PEAD_EVENTS_CSV.exists():
        # PEAD_EVENTS_CSV only exists on the owner's Mac (v7-backtest is a sibling
        # repo, not checked out in CI). A committed small reference snapshot
        # (percentile cuts only, no raw event rows) keeps the SUE 分組對照 feature
        # working on a CI runner that has never had access to the real file —
        # ensure_sue_breaks() below prefers a previously-built _sue_breaks.json
        # over this when one is available (e.g. restored from the prior daily
        # run's artifact), so this reference is only a cold-start fallback.
        if SUE_BREAKS_REFERENCE_PATH.exists():
            try:
                ref = json.loads(SUE_BREAKS_REFERENCE_PATH.read_text(encoding="utf-8"))
                if ref.get("status") != "no_data":
                    ref = dict(ref)
                    ref["is_reference_fallback"] = True
                    ref["reference_reason"] = (
                        f"找不到 {PEAD_EVENTS_CSV}（v7-backtest 回測結果檔案，repo 外部，CI 環境沒有此檔），"
                        f"改用 commit 內 {SUE_BREAKS_REFERENCE_PATH.relative_to(ROOT)} 的參考切點快照。"
                    )
                    return ref
            except Exception:  # noqa: BLE001
                pass  # fall through to the normal no_data path below
        return {"status": "no_data", "reason": f"找不到 {PEAD_EVENTS_CSV}（v7-backtest 回測結果檔案，repo 外部）"}
    try:
        df = pd.read_csv(PEAD_EVENTS_CSV, usecols=["ticker", "filed", "sue"])
    except Exception as e:  # noqa: BLE001
        return {"status": "no_data", "reason": f"讀取 pead_events.csv 失敗：{e}"}
    df["filed"] = pd.to_datetime(df["filed"], errors="coerce")
    sub = df[(df["filed"] >= "2019-01-01") & df["sue"].notna()]
    if len(sub) < 100:
        return {"status": "no_data", "reason": f"2019 年後可用 SUE 樣本數過少（{len(sub)} 筆）"}
    vals = sub["sue"].values
    cuts = [round(float(x), 4) for x in np.percentile(vals, [20, 40, 60, 80])]
    return {
        "schema": "stock-dash-sue-breaks-v1",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds") + "Z",
        "source": str(PEAD_EVENTS_CSV), "filter": "filed >= 2019-01-01 且 sue 非缺值",
        "n_events": int(len(sub)),
        "percentile_20": cuts[0], "percentile_40": cuts[1], "percentile_60": cuts[2], "percentile_80": cuts[3],
        "min": r2(float(vals.min()), 2), "max": r2(float(vals.max()), 2),
        "method": ("取 ~/v7-backtest 的 PEAD 回測事件檔（pead_events.csv）已經算好的 sue 欄位（SEC GAAP 稀釋 EPS "
                   "口徑），篩 2019 年後申報的事件，算 20/40/60/80 百分位切點，給本頁個股的 SUE 分組對照——"
                   "分組僅供參考，本頁 SUE 用 yfinance 分析師慣例 EPS 重新計算，口徑跟回測不同。"),
    }


def ensure_sue_breaks(force=False):
    if not force and SUE_BREAKS_PATH.exists():
        try:
            existing = json.loads(SUE_BREAKS_PATH.read_text(encoding="utf-8"))
            if existing.get("status") != "no_data":
                return existing
        except Exception:  # noqa: BLE001
            pass
    breaks = build_sue_breaks()
    if breaks.get("status") != "no_data":
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        SUE_BREAKS_PATH.write_text(json.dumps(breaks, ensure_ascii=False, indent=1), encoding="utf-8")
    return breaks


def sue_group(sue_value, breaks):
    if sue_value is None or breaks.get("status") == "no_data":
        return None, None
    cuts = [breaks["percentile_20"], breaks["percentile_40"], breaks["percentile_60"], breaks["percentile_80"]]
    if sue_value <= cuts[0]:
        return 1, "Q1（最低20%）"
    if sue_value <= cuts[1]:
        return 2, "Q2"
    if sue_value <= cuts[2]:
        return 3, "Q3"
    if sue_value <= cuts[3]:
        return 4, "Q4"
    return 5, "Q5（最高20%）"


def build_card_earnings_surprise(ticker, row, ticker_obj, df_full, spy_full, current_price, as_of):
    ed, err = fetch_earnings_dates_df(ticker_obj)
    surprises = fetch_earnings_surprises(ed, err)
    sue = compute_sue(ed, err)
    breaks = ensure_sue_breaks()
    group_n, group_label = sue_group(sue.get("sue") if sue.get("status") == "ok" else None, breaks)

    last_earnings_date = row.get("last_earnings_date") if row else None
    next_earnings_date = row.get("next_earnings_date") if row else None
    days_to_next = row.get("days_to_next_earnings") if row else None

    trading_days_since = None
    price_vs_spy_since_pct = None
    if last_earnings_date:
        try:
            since_ts = pd.Timestamp(last_earnings_date)
            sub = df_full[df_full.index >= since_ts]
            sub_spy = spy_full[spy_full.index >= since_ts]
            if not sub.empty:
                trading_days_since = len(sub) - 1
            if not sub.empty and not sub_spy.empty and float(sub["Close"].iloc[0]) and float(sub_spy["Close"].iloc[0]):
                stock_chg = current_price / float(sub["Close"].iloc[0]) - 1
                spy_chg = float(spy_full["Close"].iloc[-1]) / float(sub_spy["Close"].iloc[0]) - 1
                price_vs_spy_since_pct = r2((stock_chg - spy_chg) * 100, 2)
        except Exception:  # noqa: BLE001
            pass

    return {
        "status": "ok" if row is not None else "partial",
        "reason": None if row is not None else "不在 dd-screener 名單（339 檔），財報日期改用 yfinance 自算",
        "surprises": surprises,
        "sue": sue,
        "sue_breaks": breaks,
        "sue_group": group_n, "sue_group_label": group_label,
        "last_earnings_date": last_earnings_date,
        "trading_days_since_earnings": trading_days_since,
        "backtest_holding_days": 60,
        "price_vs_spy_since_earnings_pct": price_vs_spy_since_pct,
        "next_earnings_date": next_earnings_date,
        "days_to_next_earnings": days_to_next,
    }


# ── ③b 催化劑追蹤（2026-09-26 新增，掛在§3下方，跟上面的「財報驚喜」是兩件事）─
# 「財報驚喜」是已公布財報的實際 EPS 對分析師預估（yfinance），這裡是：①未來事件
# 日曆（docs/catalyst/calendar.json，含財報、產業事件、法規進度等）②DD 自己當初
# 假設的 EPS 路徑（base_eps）跟目前分析師共識（consensus_eps）的落差追蹤，追的是
# 「市場預期有沒有偏離 DD 原始假設」，不是「這季有沒有超乎預期」③過去事件回填
# （docs/catalyst/archive.json，多數 outcome 尚未回填，如實顯示「尚無回填結果」，
# 不要假裝已經確認）。三份資料全部唯讀，本檔不寫入、不重算，每次 build 都直接
# 重讀重算——不是「判斷」，是機械資料展示，因此不進 JUDGMENT_SECTIONS 版本凍結。
def build_card_catalyst_track(ticker, as_of):
    cal = _load_catalyst_json(CATALYST_CALENDAR_PATH) or {}
    var = _load_catalyst_json(CATALYST_VARIANCE_PATH) or {}
    var_hist = _load_catalyst_json(CATALYST_VARIANCE_HISTORY_PATH) or {}
    arc = _load_catalyst_json(CATALYST_ARCHIVE_PATH) or {}

    upcoming = []
    for e in (cal.get("events") or []):
        if e.get("ticker") != ticker:
            continue
        days_away = None
        try:
            days_away = (datetime.strptime(e["date"], "%Y-%m-%d").date() - as_of).days
        except (ValueError, KeyError, TypeError):
            pass
        if days_away is not None and days_away < 0:
            continue  # 日曆每週重建，兩次重建之間已過的事件不算「接下來」
        upcoming.append({
            "date": e.get("date"), "days_away": days_away, "type": e.get("type"),
            "event": e.get("event"), "impact": e.get("impact"), "watch": e.get("watch"),
        })
    upcoming.sort(key=lambda x: x.get("date") or "9999-99-99")

    past = []
    for e in (arc.get("events") or []):
        if e.get("ticker") != ticker:
            continue
        past.append({
            "date": e.get("date"), "type": e.get("type"), "event": e.get("event"),
            "outcome": e.get("outcome"), "outcome_note": e.get("outcome_note"),
        })
    past.sort(key=lambda x: x.get("date") or "", reverse=True)

    drift_now = []
    for r in (var.get("rows") or []):
        if r.get("ticker") != ticker:
            continue
        drift_now.append({
            "fy_label": r.get("fy_label"), "fy_end": r.get("fy_end"),
            "base_eps": r.get("base_eps"), "consensus_eps": r.get("consensus_eps"),
            "drift_pct": r.get("drift_pct"), "flag": r.get("flag"),
            "basis_mismatch": r.get("basis_mismatch"), "dd_file": r.get("dd_file"),
        })
    drift_now.sort(key=lambda x: x.get("fy_label") or "")

    drift_trend = []
    for snap in (var_hist.get("snapshots") or []):
        rows_by_fy = (snap.get("rows") or {}).get(ticker)
        if not rows_by_fy:
            continue
        drift_trend.append({
            "as_of": snap.get("as_of"),
            "by_fy": {fy: v.get("drift_pct") for fy, v in rows_by_fy.items()},
        })
    drift_trend.sort(key=lambda x: x.get("as_of") or "")

    if not upcoming and not past and not drift_now:
        return {
            "status": "no_data",
            "reason": f"這檔不在催化劑追蹤名單（目前 {cal.get('universe_count') or '—'} 檔）",
            "upcoming": [], "past": [], "drift_now": [], "drift_trend": [],
        }

    return {
        "status": "ok",
        "calendar_generated_at": cal.get("generated_at"),
        "upcoming": upcoming,
        "past": past,
        "drift_now": drift_now,
        "drift_trend": drift_trend,
        "method": (
            "上方事件表：docs/catalyst/calendar.json 逐檔未來事件，天數＝事件日期減今日；"
            "「DD 假設 vs 分析師共識」：DD 報告寫作當時假設的 EPS 路徑（base_eps）對比"
            "目前分析師共識（consensus_eps）的落差百分比，追蹤的是市場預期有沒有偏離 DD 原始"
            "假設，跟上面「財報驚喜」卡比較的是完全不同的兩件事（那張卡比的是已公布實際 EPS "
            "vs 分析師預估）；下方過去事件取自 docs/catalyst/archive.json，outcome 尚未人工"
            "回填的一律顯示「尚無回填結果」，不假設已驗證。"
        ),
    }


# ── ④ROIC 拆解（原「獲利能不能持續」升級，2026-09-21 追加）───────────────────


def build_card_roic_decomposition(row):
    if row is None:
        return {"status": "no_data", "reason": "不在 dd-screener 名單（339 檔）"}
    fund = row.get("fund") or {}
    capital = row.get("capital") or {}

    nopat_margin, ic_turnover = row.get("nopat_margin_pct"), row.get("ic_turnover_x")
    dupont_note = ("拆解式（NOPAT 利潤率 × 投入資本週轉率）用的是財年（FY）數字，roic（LTM）是近 12 個月數字，"
                   "兩者口徑不同、數字會有落差，僅供對照。")
    if row.get("tax_rate_source") == "default21":
        dupont_note += "稅率缺 xlsx 資料，用 21% 預設值代替。"

    return {
        "status": "ok",
        "dupont": {
            "ebit_margin_pct": row.get("ebit_margin_pct"),
            "tax_rate_pct": row.get("tax_rate_pct"),
            "tax_rate_source": row.get("tax_rate_source"),
            "nopat_margin_pct": row.get("nopat_margin_pct"),
            "ic_turnover_x": row.get("ic_turnover_x"),
            "roic_decomposed_pct": r2(nopat_margin * ic_turnover, 2)
            if nopat_margin is not None and ic_turnover is not None else None,
            "roic_ltm_screener_pct": row.get("roic"),
            "note": dupont_note,
        },
        "durability": {
            "roic_ltm_pct": row.get("roic"),
            "roic_3y_avg_pct": row.get("roic_3y_avg_pct"),
            "roic_5y_avg_pct": row.get("roic_5y_avg_pct"),
            "roic_vs_5y_x": row.get("roic_vs_5y_x"),
            "roic_trend_5y": row.get("roic_trend_5y"),
            "qgm_roic_5y_stability_pct": row.get("qgm_roic_5y_stability_pct"),
            "durable_5y": row.get("durable_5y"),
            "durable_source": row.get("durable_source"),
        },
        "incremental": {
            "capital": capital,
            "incremental_roic_pct": row.get("incremental_roic_pct"),
            "incremental_roic_clamped": row.get("incremental_roic_clamped"),
            "incremental_roic_note": row.get("incremental_roic_note"),
            "reinvest_rate_pct": row.get("reinvest_rate_pct"),
            "implied_growth_pct": row.get("implied_growth_pct"),
            "consensus_compare": {
                "est_eps_cagr_3y_pct": fund.get("est_eps_cagr_3y_pct"),
                "est_rev_cagr_3y_pct": fund.get("est_rev_cagr_3y_pct"),
                "eps_fy1_fy3_cagr_pct": row.get("eps_fy1_fy3_cagr_pct"),
                "gap_vs_eps_cagr_pct": r2(row.get("implied_growth_pct") - fund.get("est_eps_cagr_3y_pct"), 2)
                if row.get("implied_growth_pct") is not None and fund.get("est_eps_cagr_3y_pct") is not None
                else None,
            },
        },
        "gross_margin_line": {
            "ltm": fund.get("gm_ltm_pct"), "fy1": fund.get("gm_fy1_pct"),
            "fy2": fund.get("gm_fy2_pct"), "fy3": fund.get("gm_fy3_pct"),
        },
        "quality_veto_level": row.get("quality_veto_level"),
        "decline_signal_light": row.get("decline_signal_light"),
    }


# ── ⑤內部人 ──────────────────────────────────────────────────────────────────


def build_card_insider(row):
    fund = (row.get("fund") if row else None) or {}
    return {
        "status": "ok",
        "dd_screener_net_buy_3m_usd": fund.get("insider_net_buy_3m"),
        "dd_screener_insider_signal": row.get("insider_signal") if row else None,
        "dd_screener_note": (
            "dd-screener 的近 3 個月淨買超金額跟 insider_signal，是把買進、賣出互抵後的淨額和方向，"
            "賣出本身不當作訊號。"
        ) if row is not None else "不在 dd-screener 名單，沒有內部人淨買超資料。",
    }


# ── ⑥dd-screener 研究欄位（Correction 2 改名、改內容）────────────────────────
def build_card_dd_screener_fields(row, as_of, current_price):
    if row is None:
        return {"status": "no_data", "reason": "不在 dd-screener 名單（339 檔）"}
    dd_date = row.get("dd_date")
    days_ago = None
    if dd_date:
        try:
            days_ago = (as_of - datetime.strptime(dd_date, "%Y-%m-%d").date()).days
        except ValueError:
            pass
    price_at_dd = row.get("price_at_dd")
    price_chg_since_dd_pct = r2((current_price / price_at_dd - 1) * 100, 2) if price_at_dd else None

    return {
        "status": "ok",
        "dca_verdict": row.get("dca_verdict"), "dca_role": row.get("dca_role"),
        "dd_date": dd_date, "dd_days_ago": days_ago,
        "price_at_dd": price_at_dd, "price_chg_since_dd_pct": price_chg_since_dd_pct,
        "bull_5y_price": row.get("bull_5y_price"), "bear_5y_price": row.get("bear_5y_price"),
        "p_bull_pct": row.get("p_bull_pct"), "p_bear_pct": row.get("p_bear_pct"),
        "ev5y_pct": row.get("ev5y_pct"),
        "moat_trend": row.get("moat_trend"),
        "dd_path": row.get("dd_path"),
    }


# 2026-09-26 新增：型態與體質機械指標——全部是 dd-screener 已算好的值，這裡只是
# 原樣帶出＋配中文一句話解釋，不重算、不加判斷。純機械資料，不進 JUDGMENT_SECTIONS
# （跟 price_vs_eps／moat_footprint 一樣每次建置都重算，不用等版本觸發）。
def build_card_pattern_quality(row):
    if row is None:
        return {"status": "no_data", "reason": "不在 dd-screener 名單（339 檔）"}

    vcp_scope = row.get("vcp_scope")
    vcp = {
        "scope": vcp_scope,
        "scope_label": {
            "computed": "已計算", "far_from_ath": "現價離歷史高點太遠，不適用",
            "insufficient_bars": "價格資料天數不足，無法計算", None: "尚未計算",
        }.get(vcp_scope, vcp_scope),
        "gate": row.get("vcp_gate"), "score": row.get("vcp_score"),
        "pullback_count": row.get("vcp_pullback_count"),
        "last_pullback_pct": row.get("vcp_last_pullback_pct"),
        "vol_dryup_ratio": row.get("vcp_vol_dryup_ratio"),
        "base_age_days": row.get("vcp_base_age_days"),
        "tight": row.get("vcp_tight"),
    }

    return {
        "status": "ok",
        "pattern": {
            "rsi14": row.get("rsi14"), "rsi_overheated": row.get("rsi_overheated"),
            "return_6m_pct": row.get("return_6m_pct"),
            "short_squeeze_flag": row.get("short_squeeze_flag"),
            "short_interest_pct_float": row.get("short_interest_pct_float"),
            "breakout_watch": row.get("breakout_watch"),
            "asym_flag": row.get("asym_flag"),
            "vcp": vcp,
        },
        "quality": {
            "quality_score": row.get("quality_score"),
            "growth_durability": row.get("growth_durability"),
            "rule_of_40": row.get("rule_of_40"), "rule_of_40_flag": row.get("rule_of_40_flag"),
            "ol_divergence_pp": row.get("ol_divergence_pp"),
            "ol_divergence_label": row.get("ol_divergence_label"),
            "gm_yoy_pp": row.get("gm_yoy_pp"), "gm_trigger": row.get("gm_trigger"),
        },
        "explain": {
            "rsi14": "14 日相對強弱指標，>70 通常視為短線過熱。",
            "return_6m_pct": "近 6 個月報酬率。",
            "short_squeeze_flag": "融券占流通股比偏高的機械旗標，純描述，不是資格閘。",
            "breakout_watch": "回檔觀察旗標：以現價重算的上下檔風險報酬比 ≥ 4，且研究報告的成長跑道為綠燈、護城河沒在變窄時亮起。是觀察提醒，不是買進指令。",
            "asym_flag": "正不對稱三級標記（◆／★★／★），描述現價下風險報酬結構，不是加倉指令。",
            "vcp_score": "VCP（Volatility Contraction Pattern）型態分數：拉回次數收斂、量能萎縮程度綜合分。",
            "vcp_pullback_count": "整理區間內的拉回次數。",
            "vcp_vol_dryup_ratio": "近期量能相對前段的萎縮比率，越低代表籌碼越安定。",
            "vcp_base_age_days": "目前整理區間已經走了幾天。",
            "quality_score": "研究報告給的整體體質分（1-10），非機械重算。",
            "growth_durability": "研究報告給的成長持續力分（1-10），非機械重算。",
            "rule_of_40": "營收成長率＋FCF 利潤率，只對尚未獲利的公司計算；<20 觸發旗標。",
            "ol_divergence_pp": "營收成長與 EBIT 成長的差（operating leverage divergence），正值代表利潤率被壓縮。",
            "gm_yoy_pp": "毛利率年變化（百分點），< -1.5pp 觸發旗標。",
        },
    }


# ── ⑦dd-screener 分數（FunnelRank，presentation-only；不重算）───────────────
def build_card_funnel_rank(row, dd_stocks):
    if row is None:
        return {"status": "no_data", "reason": "不在 dd-screener 名單（339 檔）"}

    all_ranks = sorted(
        [(s.get("ticker"), s.get("funnel_rank")) for s in dd_stocks if s.get("funnel_rank") is not None],
        key=lambda x: x[1], reverse=True,
    )
    total = len(all_ranks)
    rank_pos = next((i + 1 for i, (tk, _) in enumerate(all_ranks) if tk == row.get("ticker")), None)
    percentile = r2((1 - (rank_pos - 1) / total) * 100, 1) if rank_pos and total else None

    quality_gate, moat_adj, revision = row.get("quality_gate"), row.get("moat_score_adj"), row.get("revision_score")
    w = FUNNEL_WEIGHTS
    contributions = {
        "quality": r2(quality_gate * w["quality"], 4) if quality_gate is not None else None,
        "moat": r2(moat_adj * w["moat"], 4) if moat_adj is not None else None,
        "revision": r2(revision * w["revision"], 4) if revision is not None else None,
    }
    weighted_sum = (r2(sum(contributions.values()), 4)
                    if all(v is not None for v in contributions.values()) else None)

    fail_criteria = set(row.get("fail_criteria") or [])
    criteria_display = []
    for c in FUNNEL_QUALITY_CRITERIA_DISPLAY:
        val = row.get(c["key"])
        criteria_display.append({
            **c, "value": val,
            "pass": (c["key"] not in fail_criteria) if val is not None else None,
        })
    de_ref = {**FUNNEL_DE_REFERENCE_DISPLAY, "value": row.get("de")}
    forgivable = fail_criteria == {"peg"}

    def _dir(v):
        if v is None:
            return "無資料"
        if v >= FUNNEL_REVISION_THRESHOLD:
            return "上修"
        if v <= -FUNNEL_REVISION_THRESHOLD:
            return "下修"
        return "持平"

    rev_fy1, rev_fy2, rev_fy3 = (row.get("eps_fy_curr_revision_pct"), row.get("eps_fy_next_revision_pct"),
                                 row.get("eps_fy3_revision_pct"))
    revision_fy = [
        {"fy": "FY1（今年度）", "revision_pct": rev_fy1, "weight": FUNNEL_REVISION_FY_WEIGHTS_DISPLAY["fy1"],
         "direction": _dir(rev_fy1)},
        {"fy": "FY2（明年度）", "revision_pct": rev_fy2, "weight": FUNNEL_REVISION_FY_WEIGHTS_DISPLAY["fy2"],
         "direction": _dir(rev_fy2)},
        {"fy": "FY3（後年度）", "revision_pct": rev_fy3, "weight": FUNNEL_REVISION_FY_WEIGHTS_DISPLAY["fy3"],
         "direction": _dir(rev_fy3)},
    ]
    steepening = (rev_fy1 is not None and rev_fy3 is not None
                  and _dir(rev_fy1) == "上修" and _dir(rev_fy3) == "上修" and rev_fy3 > rev_fy1)

    vetoes = []
    if row.get("veto_all_downgrade"):
        vetoes.append("三個財年獲利預估全數下修，FunnelRank 強制歸零（veto_all_downgrade）")
    if row.get("veto_decline_signal"):
        vetoes.append("衰退訊號命中（機械指標命中5項以上），FunnelRank 強制歸零（veto_decline_signal）")
    if row.get("funnel_cap_moat_down"):
        vetoes.append("護城河趨勢向下且未四項全過，分數封頂 0.50（funnel_cap_moat_down）")
    if row.get("funnel_cap_quality"):
        vetoes.append(f"體質五項出現「{row.get('funnel_cap_quality_level')}」等級，分數封頂（funnel_cap_quality）")
    if row.get("quality_cap_overridden_by_revision"):
        vetoes.append("體質封頂本應生效，但三個財年皆上修，封頂被解除（quality_cap_overridden_by_revision）")

    return {
        "status": "ok",
        "funnel_rank": row.get("funnel_rank"),
        "funnel_rank_x100": r2(row.get("funnel_rank") * 100, 1) if row.get("funnel_rank") is not None else None,
        "rank": rank_pos, "total": total, "percentile": percentile,
        "components": {"quality_gate": quality_gate, "moat_score_adj": moat_adj, "revision_score": revision},
        "weights": w, "contributions": contributions, "weighted_sum_before_caps": weighted_sum,
        "quality_criteria": criteria_display, "de_reference": de_ref,
        "quality_pass_count": row.get("pass_count"),
        "quality_forgivable_peg_only_fail": forgivable,
        "quality_gate_partial": row.get("quality_gate_partial"),
        "revision_fy": revision_fy, "revision_steepening_bonus_applied": steepening,
        "vetoes_and_caps": vetoes,
        "moat_trend_mult": FUNNEL_MOAT_TREND_MULT_DISPLAY.get(row.get("moat_trend")),
        "moat_score_raw": row.get("moat_score"),
        "footnote": (
            "FunnelRank v1（此卡舊版沿用）＝ 0.40×品質關卡 + 0.30×護城河（依趨勢調整）"
            "+ 0.30×獲利修正動能的加權合成分。dd-screener 頁面已於 2026-09-22 改用 v2"
            "（見下方 funnel_v2）當主排序鍵，v1 保留在此當對照，下一版會拿掉。"
        ),
        "funnel_v2": _build_funnel_v2_block(row),
    }


# 2026-09-26 新增：FunnelRank v2（四層側寫逐層排序法）已是 dd-screener 頁面的
# 預設排序鍵（見 build_dd_screener.py compute_funnel_v2()），v1 加權合成分只是
# 對照保留。這裡把 v2 的機械欄位原樣帶出，不重算——四層 tier/百分位、否決旗標、
# 資料不足說明全部照抄 dd-screener 已算好的值。
FUNNEL_V2_LAYER_LABELS = {"quality": "事業品質", "engine": "再投資引擎", "gap": "期望落差", "price": "價格"}
_FUNNEL_V2_LAYER_ORDER = ("quality", "engine", "gap", "price")


def _build_funnel_v2_block(row):
    profile = row.get("funnel_v2_profile")
    tiers = row.get("funnel_v2_tiers")
    layers = []
    for i, key in enumerate(_FUNNEL_V2_LAYER_ORDER):
        layers.append({
            "key": key, "label": FUNNEL_V2_LAYER_LABELS[key],
            "percentile": (profile[i] if profile and i < len(profile) else None),
            "tier": (tiers[i] if tiers and i < len(tiers) else None),
        })
    return {
        "layers": layers,
        "tiers_raw": list(tiers) if tiers else None,
        "median": row.get("funnel_v2_median"),
        "top_tier_count": row.get("funnel_v2_top_tier_count"),
        "veto": row.get("funnel_v2_veto") or [],
        "rank": row.get("funnel_v2_rank"),
        "note": row.get("funnel_v2_note"),
        "footnote": (
            "FunnelRank v2 不是加權合成分，是四層（事業品質／再投資引擎／期望落差／價格，"
            "各自在全母體的百分位換成 0-4 級距、-1＝缺資料）逐層排序：先比四層裡最弱的那一"
            "層，同分再比次弱層，全部打平才比中位數。命中硬否決或四層裡有效層數 < 3 的，"
            "名次記為缺值並沉在最後。這是 investmquest.com/dd-screener/ 現在使用中的排序法"
            "（2026-09-22 拍板取代 v1），公式與門檻詳見 /dd-screener/。"
        ),
    }


# ═══════════════════════════════════════════ 護城河（DD 基準 + 機械追蹤）═══════
# 2026-09-22：使用者要求把 DD 報告的護城河判斷與 ROIC durability 整合進來，當作
# 「基準」；之後沒有新 DD 時，靠 dd-screener 的機械代理指標自己追蹤有沒有偏離這個
# 基準——頁面本身永遠不會自己改護城河等級／趨勢，那兩個字仍然只來自 DD。
# 其餘卡片（獲利預估／估值／財報驚喜／FunnelRank／內部人／dd-screener 欄位）繼續
# 完全不讀 DD，只用 dd-screener——這裡是唯一讀 DD HTML 的地方。
MOAT_EMOJI_MAP = {"🟢": "穩固", "🟡": "需追蹤", "🔴": "轉弱", "⛔": "架構替代"}
MOAT_EMOJI_COMBOS = {
    "🟢🟡": "穩固／需追蹤", "🟡🟢": "需追蹤／穩固",
    "🟢🔴": "穩固／轉弱", "🔴🟢": "轉弱／穩固",
    "🟡🔴": "需追蹤／轉弱", "🔴🟡": "轉弱／需追蹤",
}


def emoji_to_text(s):
    """DD 表格裡的 🟢🟡🔴⛔ 轉中性文字：穩固／需追蹤／轉弱／架構替代；組合符號
    （如「🟢🟡」）先轉，單一符號再轉，原文括號說明照原樣保留在後面。"""
    if not s:
        return s
    out = s
    for combo, txt in MOAT_EMOJI_COMBOS.items():
        out = out.replace(combo, txt)
    for e, t in MOAT_EMOJI_MAP.items():
        out = out.replace(e, t)
    # DD 原文有時已經在符號後面手動寫了同一個詞（如「⛔ 架構替代（尚未發生…)」），
    # 轉換後會變成「架構替代 架構替代（…)」重複——把緊鄰的重複詞收成一個。
    for txt in list(MOAT_EMOJI_MAP.values()) + list(MOAT_EMOJI_COMBOS.values()):
        out = out.replace(f"{txt} {txt}", txt)
    return out


_name_cache = None


def _cached_name(ticker):
    global _name_cache
    if _name_cache is None:
        try:
            _name_cache = json.loads(NAME_CACHE_PATH.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            _name_cache = {}
    return _name_cache.get(ticker)


def find_dd_files(ticker):
    """docs/dd/DD_{ticker}_*.html，依檔名（內含日期）排序。docs/dd/brief/ 底下的快速版
    檔名前綴是 BRIEF_、目錄也不同，這個 glob 天生就掃不到，不用另外排除。"""
    return sorted(DD_DIR.glob(f"DD_{ticker}_*.html"))


def extract_dd_meta(path):
    try:
        html = path.read_text(encoding="utf-8")
    except Exception:  # noqa: BLE001
        return None, None
    m = re.search(r'<script id="dd-meta"[^>]*>(.*?)</script>', html, re.S)
    if not m:
        return None, html
    try:
        return json.loads(m.group(1)), html
    except Exception:  # noqa: BLE001
        return None, html


def _sections_by_id(html):
    return dict(re.findall(r'<section id="([^"]+)">(.*?)</section>', html, re.S))


def _strip_tags(s):
    return re.sub(r'<[^>]+>', '', s or '').strip()


def _heading_text(inner_html):
    m = re.search(r'<h[1-4][^>]*>(.*?)</h[1-4]>', inner_html or '', re.S)
    return _strip_tags(m.group(1)) if m else ""


def _find_section_by_keyword(sections, keywords):
    for sid, inner in sections.items():
        htext = _heading_text(inner)
        if any(kw in htext for kw in keywords):
            return sid, inner
    return None, None


def _find_subblock(inner_html, keywords, tag="h3"):
    """在一個 section 內找子標題（預設 h3）含任一 keyword 的位置，回傳從該標題結束到
    下一個同層標題開始（或段落結尾）之間的 HTML 片段；找不到回 None。"""
    if not inner_html:
        return None
    pattern = re.compile(rf'<{tag}[^>]*>(.*?)</{tag}>', re.S)
    matches = list(pattern.finditer(inner_html))
    for i, m in enumerate(matches):
        if any(kw in _strip_tags(m.group(1)) for kw in keywords):
            start = m.end()
            end = matches[i + 1].start() if i + 1 < len(matches) else len(inner_html)
            return inner_html[start:end]
    return None


def _parse_table(table_html):
    if not table_html:
        return None
    trs = re.findall(r'<tr>(.*?)</tr>', table_html, re.S)
    if not trs:
        return None
    headers = [_strip_tags(h) for h in re.findall(r'<th[^>]*>(.*?)</th>', trs[0], re.S)]
    rows, start_idx = [], (1 if headers else 0)
    for tr in trs[start_idx:]:
        cells = re.findall(r'<td[^>]*>(.*?)</td>', tr, re.S)
        if cells:
            rows.append([_strip_tags(c) for c in cells])
    return {"headers": headers, "rows": rows} if rows else None


def _first_table(html_chunk):
    if not html_chunk:
        return None
    m = re.search(r'<table[^>]*>(.*?)</table>', html_chunk, re.S)
    return _parse_table(m.group(0)) if m else None


def _first_paragraph(html_chunk, keywords=None):
    if not html_chunk:
        return None
    for m in re.finditer(r'<p[^>]*>(.*?)</p>', html_chunk, re.S):
        txt = _strip_tags(m.group(1))
        if not txt:
            continue
        if keywords and not any(kw in txt for kw in keywords):
            continue
        return txt
    return None


def parse_dd_moat_section(html, dd_path):
    """從一份 DD 的護城河章節（依標題關鍵字「護城河」定位，不假設固定 §編號——實測
    NVDA/TSM/AMD 三份最新 DD 的章節編號與標題用字都不同）解析六塊內容。抓不到的欄位
    一律回 None，前端顯示「無資料」＋連回 DD 對應段落，不猜測、不用其他資料頂替。"""
    sections = _sections_by_id(html)
    moat_sid, moat_inner = _find_section_by_keyword(sections, ["護城河"])
    out = {
        "found": moat_sid is not None,
        "section_anchor": f"{dd_path}#{moat_sid}" if moat_sid else None,
        "two_dim_para": None, "moat_to_numbers": None, "pricing_defense_para": None,
        "rival_table": None, "rival_interpretation": None,
        "threat_tiers": None, "roic_durability": None,
    }
    if not moat_sid:
        return out

    out["two_dim_para"] = _first_paragraph(moat_inner, ["二維拆解", "Execution", "moat_trend", "護城河"])

    m2n_block = _find_subblock(moat_inner, ["Moat-to-Numbers", "護城河數字驗收", "機制如何轉化為財務"])
    out["moat_to_numbers"] = _first_table(m2n_block)
    if m2n_block:
        after_table = m2n_block.split("</table>", 1)[-1] if "</table>" in m2n_block else m2n_block
        out["pricing_defense_para"] = _first_paragraph(after_table, ["定價權"])

    rival_block = _find_subblock(moat_inner, ["對手損益對照", "損益對照"])
    out["rival_table"] = _first_table(rival_block)
    out["rival_interpretation"] = _first_paragraph(rival_block, ["市佔", "份額"]) if rival_block else None

    threat_block = _find_subblock(moat_inner, ["威脅三級分類", "威脅分類", "瓦解護城河"])
    threat_table = _first_table(threat_block)
    if threat_table:
        for row in threat_table["rows"]:
            if len(row) > 1:
                row[1] = emoji_to_text(row[1])
    out["threat_tiers"] = threat_table

    # §5.R 報酬持續期檢核有時不在護城河章節本身（如 AMD 放在財務品質監測章），跨全部
    # section 找，記下實際落在哪個 section 供連結。
    roic_sid, roic_block = None, None
    for sid, inner in sections.items():
        block = _find_subblock(inner, ["報酬持續期檢核", "ROIC durability", "報酬持續期"])
        if block:
            roic_sid, roic_block = sid, block
            break
    if roic_block:
        positioning_para = _first_paragraph(roic_block, ["當期 ROIC", "ROIC 定位", "ROIC"])
        checkpoints = _first_table(roic_block)
        if checkpoints:
            for row in checkpoints["rows"]:
                if len(row) > 1:
                    row[1] = emoji_to_text(row[1])
        incremental_para = _first_paragraph(roic_block, ["增量 ROIC", "增量NOPAT", "再投資率", "增量 NOPAT"])
        overall_para = _first_paragraph(roic_block, ["綜合定位"])
        inc = {"incremental_roic_pct": None, "reinvest_rate_pct": None, "endo_growth_ceiling_pct": None,
               "consensus_cagr_pct": None, "consensus_cagr_period": None}
        if incremental_para:
            m = re.search(r'增量\s*ROIC\s*([\d.]+)\s*%', incremental_para)
            if m:
                inc["incremental_roic_pct"] = float(m.group(1))
            # 「再投資率」與「內生成長天花板」後面常接英文縮寫/財年號（如 NOPAT、FY26），
            # 用非貪婪 .{0,N}? 而非 [^0-9%] 排除字元類，避免中途遇到數字就斷掉。
            m = re.search(r'再投資率.{0,20}?＝?\s*([\d.]+)\s*%', incremental_para)
            if m:
                inc["reinvest_rate_pct"] = float(m.group(1))
            # 「內生成長天花板＝A%×B%＝C%」要抓最後一個 C%（結果），不是中間的 A%。
            m = re.search(r'內生成長天花板\s*＝?\s*[\d.]+\s*%\s*[×xX*]\s*[\d.]+\s*%\s*＝\s*([\d.]+)\s*%', incremental_para)
            if not m:
                m = re.search(r'內生成長天花板.{0,25}?([\d.]+)\s*%', incremental_para)
            if m:
                inc["endo_growth_ceiling_pct"] = float(m.group(1))
            # 共識 CAGR：先完整抓括號內容（含期間與數字），再從括號內容尾端拆出百分比數字，
            # 避免「（期間 32.7%）」貪婪比對時把數字尾巴誤切給期間欄位。
            m = re.search(r'共識\s*EPS\s*CAGR[（(]([^）)]*)[）)]', incremental_para)
            if m:
                paren = m.group(1)
                m2 = re.search(r'([\d.]+)\s*%\s*$', paren)
                if m2:
                    inc["consensus_cagr_pct"] = float(m2.group(1))
                    inc["consensus_cagr_period"] = paren[:m2.start()].strip()
        out["roic_durability"] = {
            "section_anchor": f"{dd_path}#{roic_sid}" if roic_sid else None,
            "positioning_para": positioning_para,
            "checkpoints": checkpoints,
            "incremental": inc,
            "overall_para": overall_para,
        }
    return out


MOAT_DIR = ROOT / "docs" / "stock-dash" / "data" / "moat"  # 持久化判斷檔：v1 由 DD 建立，
# 之後本腳本永遠不覆寫，只有「護城河複審」skill（另一支程式）會改它。


def _table_rows_to_dicts(table, keys):
    """table={"headers":[...],"rows":[[...]]}；把每列依 keys 對應成 dict（欄數不夠的補
    None，不強行對齊到錯的欄）。"""
    if not table:
        return []
    out = []
    for row in table["rows"]:
        out.append({k: (row[i] if i < len(row) else None) for i, k in enumerate(keys)})
    return out


def _rival_tickers_from_table(rival_table, ticker):
    """§5.F 表第一欄除了自己以外的公司代號。欄位常見兩種寫法：純代號「AMD」，或
    「AVGO（Broadcom）」代號＋全名——取開頭連續大寫英文字母當代號，抓不到就跳過。"""
    if not rival_table:
        return []
    out = []
    for row in rival_table["rows"]:
        if not row:
            continue
        cand_raw = row[0].strip()
        m = re.match(r'^([A-Z]{1,6})\b', cand_raw)
        cand = m.group(1) if m else None
        if cand and cand != ticker:
            out.append(cand)
    return out


def _gm_with_fallback(fund):
    """(毛利率, 口徑)：近四季優先（"ltm"），沒有就用上一個完整年度（"fy1"＝Koyfin Gross Margin FY-1），都沒有回 (None, None)。"""
    if fund.get("gm_ltm_pct") is not None:
        return fund.get("gm_ltm_pct"), "ltm"
    if fund.get("gm_fy1_pct") is not None:
        return fund.get("gm_fy1_pct"), "fy1"
    return None, None


def build_quality_card(row, roic_card):
    """2026-12-11 持有人拍板：結論卡「生意品質」看四項，前三項＋借錢一項算過不過關，
    另兩個數字只當參考句（不扣分）：
      1 賺錢效率：近四季 ROIC ≥ 15%
      2 能不能持久：5 年平均 ROIC ≥ 15% 且趨勢不是「下滑」（參考：增量 ROIC）
      3 有沒有真的收到錢：營業現金流 ÷ 淨利 ≥ 0.8，營業現金流＝FCF＋|資本支出|（參考：FCF ÷ 淨利）
      4 借了多少錢：淨負債 ÷ 近四季營業利益 ≤ 2 年；淨現金直接過關
    四個毛利率欄全空（銀行、保險）整張不適用。只放原始數字，文字在頁面組。"""
    if not row:
        return {"status": "no_row"}
    fund = row.get("fund") or {}
    jc4 = roic_card if (roic_card or {}).get("status") == "ok" else {}
    du = jc4.get("durability") or {}
    inc = jc4.get("incremental") or {}

    def _f(v):
        return float(v) if isinstance(v, (int, float)) else None

    roic = _f(du.get("roic_ltm_pct"))
    if roic is None:
        roic = _f(row.get("roic"))
    roic5 = _f(du.get("roic_5y_avg_pct"))
    if roic5 is None:
        roic5 = _f(row.get("roic_5y_avg_pct"))
    if roic5 is not None and roic5 <= 0:
        roic5 = None  # 0.0 是缺資料的占位值（銀行），不是真的 0%
    trend = du.get("roic_trend_5y") or row.get("roic_trend_5y")
    incr = _f(inc.get("incremental_roic_pct"))
    if incr is None:
        incr = _f(row.get("incremental_roic_pct"))

    sales, nim = _f(fund.get("sales_ltm")), _f(fund.get("ni_margin_ltm_pct"))
    ni = sales * nim / 100 if sales is not None and nim is not None else None
    fcf, capex = _f(fund.get("fcf_ltm")), _f(fund.get("capex_ltm"))
    ocf_ni = (fcf + abs(capex)) / ni if (fcf is not None and capex is not None and ni and ni > 0) else None
    fcf_ni = _f(row.get("fcf_ni_ratio")) if ni and ni > 0 else None

    nd, ebit = _f(fund.get("net_debt_ltm")), _f(fund.get("ebit_ltm"))
    debt_years = nd / ebit if (nd is not None and ebit and ebit > 0 and nd > 0) else None

    return {
        "status": "ok",
        # 2026-12-24：整個 fund 都空＝沒有資料（不在 Koyfin 表，如 4661.T），不是銀行、保險
        "not_applicable": any(v is not None for v in fund.values()) and all(
            fund.get(k) is None for k in ("gm_ltm_pct", "gm_fy1_pct", "gm_fy2_pct", "gm_fy3_pct")),
        "roic_ltm_pct": r2(roic, 2), "roic_5y_avg_pct": r2(roic5, 2), "roic_trend_5y": trend,
        "incremental_roic_pct": r2(incr, 2),
        "ocf_to_ni": r2(ocf_ni, 3), "fcf_to_ni": r2(fcf_ni, 3), "net_income_ltm": r2(ni, 1),
        "net_debt_ltm": r2(nd, 1), "ebit_ltm": r2(ebit, 1), "net_debt_years_of_ebit": r2(debt_years, 2),
        "thresholds": {"roic_pct": 15, "roic_5y_pct": 15, "ocf_to_ni": 0.8, "net_debt_years": 2},
    }


def build_moat_footprint(ticker, row, dd_stocks):
    """2026-09-22 持有人拍板：護城河章不放模型生成的判斷，只放機械數字＋連到研究報告。
    本函式不讀 moat/{T}.json（判斷檔），只用 dd-screener 欄位與研究報告的對手表：
      - 本公司毛利率（近四季）、最新一季總營收年增
      - 對手：研究報告護城河章的對手損益表；沒有就 dd-screener 同 sector 前 3
      - 對手現在值（毛利率／ROIC／營收年增／NTM 本益比）與對手毛利率中位數
      - 研究報告護城河章節的連結（有研究才有）
    ROIC 耐久度與增量 ROIC 已在 roic_decomposition 卡裡，這裡不重複。"""
    fund = (row.get("fund") if row else None) or {}
    # 2026-12-11：近四季毛利率缺（台股 Koyfin 不給）就退回上一個完整年度（FY-1），用 gm_basis 標明；
    # 四個毛利率欄全空（銀行、保險）記 gm_not_applicable，頁面寫「財報沒有毛利率這一項」。
    _gm_self, _gm_basis = _gm_with_fallback(fund)
    out = {"status": "ok" if row else "no_row", "gm_ltm_pct": r2(_gm_self, 2), "gm_basis": _gm_basis,
           "gm_not_applicable": bool(row) and any(v is not None for v in fund.values()) and all(fund.get(k) is None for k in
                                                  ("gm_ltm_pct", "gm_fy1_pct", "gm_fy2_pct", "gm_fy3_pct")),
           "rev_yoy_fq0_pct": r2(fund.get("rev_yoy_fq0_pct"), 2),
           "rivals": [], "rival_source": None, "peer_median_gm_pct": None, "research": None,
           "peer_revision_breadth": None,
           # 2026-09-26 新增：不管解析成不成功，只要 dd-screener 有登記 dd_path 就先記下來，
           # 讓頁面在「解析失敗／對手表沒抓到」時仍能連到研究報告本體，不會誤報成「這檔還
           # 沒有研究報告」（那句話應該只保留給真的沒有 dd_path 的情況）。
           "dd_path_raw": None, "parse_status": "no_dd_path"}
    rival_tickers = []
    dd_path = (row or {}).get("dd_path")
    if dd_path:
        out["dd_path_raw"] = dd_path
        out["parse_status"] = "failed"
        f = ROOT / "docs" / dd_path.lstrip("/")
        if not f.exists():
            out["parse_status"] = "file_missing"
        if f.exists():
            try:
                parsed = parse_dd_moat_section(f.read_text(encoding="utf-8"), dd_path)
                out["parse_status"] = "ok"
                out["research"] = {"path": dd_path, "moat_anchor": parsed.get("section_anchor"),
                                   "date": (row or {}).get("dd_date")}
                rival_tickers = _rival_tickers_from_table(parsed.get("rival_table"), ticker)
                if rival_tickers:
                    out["rival_source"] = "研究報告的對手損益表"
            except Exception:  # noqa: BLE001
                pass
    if not rival_tickers:  # 2026-12-09：研究報告解析不到時，用護城河年報檔的固定同業名單（docs/stock-dash/moat_years，進 git）
        try:
            my = json.loads((MOAT_YEARS_DIR / f"{ticker}.json").read_text(encoding="utf-8"))
            rival_tickers = [x["t"] for x in my.get("peers") or [] if x.get("t") and x["t"] != ticker][:5]
        except Exception:  # noqa: BLE001
            rival_tickers = []
        if rival_tickers:
            out["rival_source"] = "固定同業名單（前兩家是直接對手）"
    if not rival_tickers and row and row.get("sector"):
        rival_tickers = [x["ticker"] for x in (dd_stocks or [])
                         if x.get("sector") == row.get("sector") and x.get("ticker") != ticker][:3]
        if rival_tickers:
            out["rival_source"] = "同產業分類前三檔"
    by_t = {x.get("ticker"): x for x in (dd_stocks or [])}
    # 2026-12-29：對手不在本股那份名單時，依序查主名單、小型股、美股寬名單（寬名單只有 ROIC，沒有 fund）
    for path in PEER_FALLBACK_LISTS:
        if all(rt in by_t for rt in rival_tickers[:5]):
            break
        for x in _load_list_rows(path):
            by_t.setdefault(x.get("ticker"), x)
    gms = []

    def _rev_dir(v):
        if v is None:
            return None
        if v >= FUNNEL_REVISION_THRESHOLD:
            return "上修"
        if v <= -FUNNEL_REVISION_THRESHOLD:
            return "下修"
        return "持平"

    for rt in rival_tickers[:5]:
        rr = by_t.get(rt)
        rf = (rr.get("fund") if rr else None) or {}
        _gm_r, _gm_r_basis = _gm_with_fallback(rf)
        gm = r2(_gm_r, 1)
        if gm is not None:
            gms.append(gm)
        rev_pct = rr.get("eps_fy_next_revision_pct") if rr else None  # 頂層欄位，不在 fund 底下
        out["rivals"].append({"ticker": rt, "gm_ltm_pct": gm, "gm_basis": _gm_r_basis, "roic": r2(rr.get("roic"), 1) if rr else None,
                              "rev_yoy_fq0_pct": r2(rf.get("rev_yoy_fq0_pct"), 1), "pe_ntm_x": r2(rf.get("pe_ntm_x"), 1),
                              "eps_fy_next_revision_pct": r2(rev_pct, 2) if rev_pct is not None else None,
                              "revision_dir": _rev_dir(rev_pct), "in_universe": rr is not None})
    if gms:
        gms.sort()
        n = len(gms)
        out["peer_median_gm_pct"] = r2(gms[n // 2] if n % 2 else (gms[n // 2 - 1] + gms[n // 2]) / 2, 2)

    # 2026-09-26 新增：同儕修正廣度——本股明年度 EPS 修正方向對照對手，逐檔比較
    # 「跟大家同向」還是「跟大家不同向」。不在名單的對手保留「無資料」不刪除
    # （task 明講：missing rivals 要列出，不能悄悄拿掉）。
    if rival_tickers:
        self_rev_pct = (row or {}).get("eps_fy_next_revision_pct")  # 頂層欄位，不在 fund 底下
        self_dir = _rev_dir(self_rev_pct)
        up = sum(1 for r in out["rivals"] if r["revision_dir"] == "上修")
        down = sum(1 for r in out["rivals"] if r["revision_dir"] == "下修")
        flat = sum(1 for r in out["rivals"] if r["revision_dir"] == "持平")
        no_data = sum(1 for r in out["rivals"] if r["revision_dir"] is None)
        with_or_against = None
        if self_dir in ("上修", "下修"):
            majority_dir = "上修" if up > down else ("下修" if down > up else None)
            if majority_dir is not None:
                with_or_against = "與同儕同向" if self_dir == majority_dir else "與同儕反向"
        out["peer_revision_breadth"] = {
            "self_eps_fy_next_revision_pct": r2(self_rev_pct, 2) if self_rev_pct is not None else None,
            "self_direction": self_dir,
            "peer_up": up, "peer_down": down, "peer_flat": flat, "peer_no_data": no_data,
            "with_or_against_peers": with_or_against,
        }
    return out


MOAT_YEARS_DIR = ROOT / "docs" / "stock-dash" / "moat_years"  # build_moat_years.py 輸出（進 git）：年報十年數字與固定同業名單


# ═══════════════════════════════════════ 版本機制（每天新數字＋標出變了什麼）═══
# 2026-12-09（持有人拍板）：頁面上的卡永遠是當天算出的數字，不再用舊版內容蓋回去。
# 版本機制只管「標出變了什麼」：每次 build 都拿當天的 snapshot 跟「上一個版本」的
# snapshot（state 檔存的基準，不是昨天）比；下面 T1-T8 任一條件觸發才開新版本、更新
# 基準 snapshot、寫改版紀錄、標出這版更新了哪些區塊，沒觸發就維持原版本號與徽章。
# 比的是上一個版本而不是昨天，所以「EPS 預估 ±2%」「FunnelRank ±0.05」這類累積門檻
# 的意思不變。
# 取代 2026-09-22 的凍結規則（那時判斷層沒觸發就整段沿用舊版存的內容，數字不會隨每天
# 重跑更新）。舊 state 檔可能帶 judgment、moat_*、cluster_buy_condition_met 等舊鍵，
# 新程式讀到直接忽略，下次存檔時丟掉。
STATE_DIR_DEFAULT = OUT_DIR / "state"  # docs/stock-dash/data/state/{T}.json，可用 --state-dir 覆寫（測試用）

JUDGMENT_SECTIONS = ["trend_state", "eps_revision", "earnings_surprise", "roic_decomposition",
                     "funnel_rank", "dd_screener_fields"]

# T1-T8 觸發門檻（中文註解＝門檻的意義）。T6、T7 已拿掉（護城河三題、內部人群聚買進不再出現在頁面）。
VERSION_TRIGGER_CONFIG = {
    "eps_forecast_change_pct": 2.0,   # T2：今年度或明年度 EPS 預估較上一版變動 ≥ 此百分比
    "funnel_rank_delta": 0.05,        # T4：FunnelRank 分數變動 ≥ 此絕對值
}

# 每條觸發影響哪些「判斷層」小節（改版紀錄的「變更小節」依此標「本版更新」的區塊）。
TRIGGER_SECTIONS = {
    "init": JUDGMENT_SECTIONS, "manual": JUDGMENT_SECTIONS,
    "T1": ["earnings_surprise"], "T2": ["eps_revision"], "T3": ["dd_screener_fields"],
    "T4": ["funnel_rank"], "T5": ["trend_state"], "T8": ["roic_decomposition"],
}


def compute_version_snapshot(out):
    """判斷層版本比對用的精簡快照——只留 T1-T8 判斷觸發要看的欄位，不是整份判斷層。"""
    full = out["full"]
    jc = full["judgment_core"]
    c1, c3 = jc.get("eps_revision") or {}, jc.get("earnings_surprise") or {}
    c6, c7 = jc.get("dd_screener_fields") or {}, jc.get("funnel_rank") or {}
    roic = jc.get("roic_decomposition") or {}

    def _fy_row(idx):
        return c1["table"][idx] if c1.get("status") == "ok" and len(c1.get("table", [])) > idx else {}

    fy_curr, fy_next = _fy_row(0), _fy_row(1)
    return {
        "last_earnings_date": c3.get("last_earnings_date"),
        "eps_fy_curr": fy_curr.get("current_estimate"), "eps_fy_next": fy_next.get("current_estimate"),
        "eps_fy_curr_revision_pct": fy_curr.get("vs_last_month_pct"), "eps_fy_next_revision_pct": fy_next.get("vs_last_month_pct"),
        "dca_verdict": c6.get("dca_verdict") if c6.get("status") == "ok" else None,
        "dca_role": c6.get("dca_role") if c6.get("status") == "ok" else None,
        "funnel_rank": c7.get("funnel_rank") if c7.get("status") == "ok" else None,
        "funnel_vetoes": sorted(c7.get("vetoes_and_caps") or []) if c7.get("status") == "ok" else None,
        "funnel_v2_tiers": list((c7.get("funnel_v2") or {}).get("tiers_raw") or []) or None if c7.get("status") == "ok" else None,
        "funnel_v2_veto": sorted((c7.get("funnel_v2") or {}).get("veto") or []) if c7.get("status") == "ok" else None,
        "trend_state_code": (out.get("trend_state") or {}).get("state"),
        "quality_veto_level": roic.get("quality_veto_level") if roic.get("status") == "ok" else None,
        "decline_signal_light": roic.get("decline_signal_light") if roic.get("status") == "ok" else None,
    }


def check_version_triggers(new_snap, old_snap):
    """回傳這次相對上一版觸發了哪些條件，每條附中文描述＋前後值。"""
    fired = []
    cfg = VERSION_TRIGGER_CONFIG

    if new_snap.get("last_earnings_date") and old_snap.get("last_earnings_date") and \
            new_snap["last_earnings_date"] != old_snap["last_earnings_date"]:
        fired.append({"id": "T1", "desc_zh": "出現新一次財報",
                      "before": old_snap["last_earnings_date"], "after": new_snap["last_earnings_date"]})

    for label, key, rkey in [("今年度", "eps_fy_curr", "eps_fy_curr_revision_pct"), ("明年度", "eps_fy_next", "eps_fy_next_revision_pct")]:
        nv, ov = new_snap.get(key), old_snap.get(key)
        if nv is not None and ov not in (None, 0):
            pct = (nv / ov - 1) * 100
            if abs(pct) >= cfg["eps_forecast_change_pct"]:
                fired.append({"id": "T2", "desc_zh": f"{label} EPS 預估變動 {pct:+.1f}%（門檻 ±{cfg['eps_forecast_change_pct']}%）",
                              "before": ov, "after": nv})
        nr, org = new_snap.get(rkey), old_snap.get(rkey)
        if nr is not None and org is not None and nr != 0 and org != 0 and (nr > 0) != (org > 0):
            fired.append({"id": "T2", "desc_zh": f"{label} EPS 一個月修正方向反轉",
                          "before": f"{org:+.2f}%", "after": f"{nr:+.2f}%"})

    for key, label in [("dca_verdict", "dd-screener 裁決"), ("dca_role", "dd-screener 角色")]:
        nv, ov = new_snap.get(key), old_snap.get(key)
        if nv != ov and (nv is not None or ov is not None):
            fired.append({"id": "T3", "desc_zh": f"{label}改變", "before": ov, "after": nv})

    nf, of = new_snap.get("funnel_rank"), old_snap.get("funnel_rank")
    if nf is not None and of is not None and abs(nf - of) >= cfg["funnel_rank_delta"]:
        fired.append({"id": "T4", "desc_zh": f"FunnelRank 變動 {nf-of:+.3f}（門檻 {cfg['funnel_rank_delta']}）", "before": of, "after": nf})
    if new_snap.get("funnel_vetoes") != old_snap.get("funnel_vetoes"):
        fired.append({"id": "T4", "desc_zh": "FunnelRank 否決／封頂旗標改變",
                      "before": "、".join(old_snap.get("funnel_vetoes") or []) or "無",
                      "after": "、".join(new_snap.get("funnel_vetoes") or []) or "無"})

    # v2 四層級距或硬否決改變才算（名次每天隨母體浮動，不當觸發）。舊快照沒有這兩個
    # 欄位時跳過，避免上線當天全部 339 檔一起誤觸發。
    for key, label in [("funnel_v2_tiers", "FunnelRank v2 四層級距"), ("funnel_v2_veto", "FunnelRank v2 硬否決")]:
        if key in old_snap and new_snap.get(key) != old_snap.get(key):
            fired.append({"id": "T4", "desc_zh": f"{label}改變", "before": old_snap.get(key), "after": new_snap.get(key)})

    if new_snap.get("trend_state_code") != old_snap.get("trend_state_code"):
        fired.append({"id": "T5", "desc_zh": "趨勢狀態切換",
                      "before": old_snap.get("trend_state_code"), "after": new_snap.get("trend_state_code")})

    for key, label in [("quality_veto_level", "體質五項 veto 等級"), ("decline_signal_light", "衰退訊號燈號")]:
        if new_snap.get(key) != old_snap.get(key):
            fired.append({"id": "T8", "desc_zh": f"{label}改變", "before": old_snap.get(key), "after": new_snap.get(key)})

    return fired


def _state_path(ticker, state_dir):
    return state_dir / f"{ticker}.json"


def load_version_state(ticker, state_dir):
    p = _state_path(ticker, state_dir)
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None


def save_version_state(state, state_dir):
    state_dir.mkdir(parents=True, exist_ok=True)
    _state_path(state["ticker"], state_dir).write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")


def apply_versioning(ticker, out, state_dir=None, force=False, dry_run=False):
    """版本機制主流程：out 裡的卡片一律是當天算出的數字，這裡不改它們，只加版本
    中繼資料。拿今天的 snapshot 跟 state 檔存的「上一個版本」snapshot 比，有觸發才
    開新版本（版本號 +1、基準 snapshot 換成今天、改版紀錄加一筆），沒觸發就維持原
    版本與基準。就地修改並回傳 out。"""
    state_dir = state_dir or STATE_DIR_DEFAULT
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    new_snapshot = compute_version_snapshot(out)
    old_state = load_version_state(ticker, state_dir)

    if old_state is None:
        triggers = [{"id": "init", "desc_zh": "首次建立", "before": None, "after": None}]
        version, snapshot = 1, new_snapshot
        section_versions = {s: {"last_changed_version": 1, "last_changed_date": today} for s in JUDGMENT_SECTIONS}
        changelog = [{"version": 1, "date": today, "triggers": triggers, "changed_sections": JUDGMENT_SECTIONS}]
    else:
        triggers = [{"id": "manual", "desc_zh": "手動強制改版", "before": None, "after": None}] if force \
            else check_version_triggers(new_snapshot, old_state.get("snapshot") or {})
        # 舊 state 可能帶已拿掉的區塊鍵（moat、insider），不往下帶
        section_versions = {k: v for k, v in (old_state.get("section_versions") or {}).items() if k in JUDGMENT_SECTIONS}
        changelog = list(old_state.get("changelog") or [])
        if triggers:
            version = old_state.get("version", 0) + 1
            snapshot = new_snapshot
            changed_sections = sorted(set(s for t in triggers for s in TRIGGER_SECTIONS.get(t["id"], [])))
            for s in changed_sections:
                section_versions[s] = {"last_changed_version": version, "last_changed_date": today}
            changelog.append({"version": version, "date": today, "triggers": triggers, "changed_sections": changed_sections})
        else:
            version = old_state.get("version", 1)
            snapshot = old_state.get("snapshot") or new_snapshot

    version_date = next((e["date"] for e in changelog if e["version"] == version),
                         old_state.get("version_date") if old_state else today)
    latest_changes = next((e["triggers"] for e in reversed(changelog) if e["version"] == version), [])

    state = {"ticker": ticker, "version": version, "version_date": version_date,
             "snapshot": snapshot, "changelog": changelog, "section_versions": section_versions}
    if not dry_run:
        save_version_state(state, state_dir)

    out["judgment_version"] = version
    out["judgment_version_date"] = version_date
    out["latest_changes"] = latest_changes
    out["changelog"] = changelog
    return out, triggers if (old_state is not None) else [{"id": "init", "desc_zh": "首次建立"}]


# ──────────────────────────────────────────────────────────────── build ────
def build(ticker, refresh_universe=False, state_dir=None, force_version=False, dry_run=False):
    # dd-screener/Koyfin ticker → yfinance symbol (e.g. "LVMH" → "MC.PA", "5274.TW" →
    # "5274.TWO"). Reuses the map already shared by build_dd_screener.py /
    # build_fundamentals_cache.py / snapshot_eps_estimates.py etc. (see
    # dd_screener_quality.TICKER_YF_OVERRIDE / EU_SUFFIX_MAP) rather than duplicating
    # it. `ticker` itself stays the dd-screener identity everywhere else in this
    # file — file name, dd-screener/EPS-snapshot/cockpit lookups, FINRA short volume —
    # only the actual yfinance calls below use the resolved symbol.
    select_dd_source(ticker)
    from dd_screener_quality import _yf_ticker_for
    yf_ticker = _yf_ticker_for(ticker)
    t = yf.Ticker(yf_ticker)
    df_full = compute_indicators(fetch_history(yf_ticker, "2y"))
    spy_full = compute_indicators(fetch_history_cached("SPY", "2y"))

    as_of = df_full.index[-1].date()
    last = df_full.iloc[-1]
    prev = df_full.iloc[-2]
    price = float(last["Close"])

    try:
        info = t.info or {}
    except Exception:  # noqa: BLE001
        info = {}

    change = price - float(prev["Close"])
    change_pct = change / float(prev["Close"]) * 100

    display = df_full.tail(DISPLAY_DAYS)
    price_history = []
    for idx, row in display.iterrows():
        price_history.append({
            "date": idx.strftime("%Y-%m-%d"),
            "open": r2(row["Open"]), "high": r2(row["High"]),
            "low": r2(row["Low"]), "close": r2(row["Close"]),
            "volume": int(row["Volume"]),
            "ma21": r2(row["MA21"]), "ma50": r2(row["MA50"]), "ma200": r2(row["MA200"]),
            "vwap20": r2(row["VWAP20"]),
        })

    vol_profile = compute_volume_profile(df_full, price)
    support, resistance, sr_notes = resolve_support_resistance(df_full, price, vol_profile)

    rel_strength = compute_relative_strength(df_full, spy_full)

    dist_52w_high = float(df_full["Close"].tail(252).max())
    dist_52w_high_pct = (price / dist_52w_high - 1) * 100
    atr_pct_now = float(df_full["ATR_PCT"].iloc[-1])
    atr_pctile_1y = pct_rank(df_full["ATR_PCT"].tail(252), atr_pct_now)

    status_summary = {
        "price_vs_ma50_pct": r2((price / float(last["MA50"]) - 1) * 100),
        "price_vs_ma200_pct": r2((price / float(last["MA200"]) - 1) * 100),
        "ma50_slope_10d_pct": r2((float(last["MA50"]) / float(df_full["MA50"].iloc[-11]) - 1) * 100)
        if len(df_full) > 11 else None,
        "rsi14": r2(float(last["RSI14"]), 1),
        "price_vs_ma21_pct": r2((price / float(last["MA21"]) - 1) * 100),
        "atr_pct": r2(atr_pct_now, 2),
        "atr_pct_percentile_1y": r2(atr_pctile_1y, 1),
        "dist_52w_high_pct": r2(dist_52w_high_pct),
        "rel_strength_vs_spy": rel_strength,
        "support": support,
        "resistance": resistance,
        "support_resistance_fallback_notes": sr_notes,
    }

    # dd-screener/Koyfin row 提前查（原本在下面「研判核心」才查），因為
    # short_interest_info／analyst_targets 現在也要用它，不再各自叫 yfinance。
    dd_row, dd_meta = find_dd_screener_row(ticker)
    dd_as_of = dd_meta.get("as_of") if dd_meta.get("status") == "ok" else None

    short_vol_block = fetch_short_volume(df_full, ticker)
    # 2026-09-25：放空佔流通股比例改讀 docs/dd-screener/latest.json 的
    # fund.short_interest_pct_float（Koyfin）。yfinance Ticker.info 的
    # shortRatio／sharesShort／sharesShortPriorMonth／dateShortInterest 在
    # GitHub Actions runner 上會被 Yahoo crumb 驗證擋掉，Koyfin 沒有對應欄位，
    # 維持 no_data，不硬湊。
    _short_fund = (dd_row.get("fund") if dd_row else None) or {}
    _short_pct = _short_fund.get("short_interest_pct_float")
    short_interest_info = {
        "shortPercentOfFloat_pct": r2(_short_pct, 2) if _short_pct is not None else None,
        "dateShortInterest": dd_as_of if _short_pct is not None else None,
    }
    if short_interest_info["shortPercentOfFloat_pct"] is None:
        short_interest_info = {"status": "no_data", "reason": "latest.json 沒有 short_interest_pct_float（Koyfin）"}

    universe_dist = ensure_universe_distribution(as_of.strftime("%Y-%m-%d"), force=refresh_universe)
    scores = compute_scores(df_full, universe_dist, short_vol_block, info)

    spy_price = float(spy_full["Close"].iloc[-1])
    spy_ma200 = float(spy_full["MA200"].iloc[-1])
    ensure_market_context()  # writes/refreshes docs/stock-dash/data/_market.json (shared across tickers)
    market_beta = compute_market_beta(ticker, df_full, spy_full)
    market_env = {
        "spy_price": r2(spy_price),
        "spy_ma200": r2(spy_ma200),
        "spy_vs_ma200_pct": r2((spy_price / spy_ma200 - 1) * 100),
        "spy_as_of": spy_full.index[-1].strftime("%Y-%m-%d"),
        "market_context_file": "data/_market.json",
        "market_beta": market_beta,
    }

    event_date, event_days, event_reason = compute_event_risk(t, as_of)

    trend_state = compute_trend_state(ticker, scores, status_summary, short_vol_block, event_days)

    # ── 研判核心 (judgment core, Phase 7) ──
    # dd_row／dd_meta 已在上面（short_interest_info 之前）查過，這裡沿用。
    dd_stocks = dd_meta.get("stocks", []) if dd_meta.get("status") == "ok" else []
    jc_card1 = build_card_eps_revision(ticker, dd_row, info)
    jc_card2 = build_card_price_vs_eps(ticker, dd_row, df_full, price, jc_card1, info)
    jc_card3 = build_card_earnings_surprise(ticker, dd_row, t, df_full, spy_full, price, as_of)
    jc_card4 = build_card_roic_decomposition(dd_row)
    jc_card5 = build_card_insider(dd_row)
    jc_card6 = build_card_dd_screener_fields(dd_row, as_of, price)
    jc_card7 = build_card_funnel_rank(dd_row, dd_stocks)
    eps_prev_fy = fetch_prev_fy_actual_eps(dd_row, jc_card1)
    cockpit = build_cockpit_status(ticker)
    # 52 週高低：跟封面／首屏同一份 price_history 視窗（display，近 DISPLAY_DAYS 個交易日）
    # 逐日 High／Low 取最大最小，不再用 yfinance info 的 fiftyTwoWeekHigh/Low。
    week52_low = float(display["Low"].min())
    week52_high = float(display["High"].max())
    analyst_targets = build_analyst_targets(dd_row, dd_as_of, price, week52_low, week52_high)
    moat_footprint = build_moat_footprint(ticker, dd_row, dd_stocks)
    quality_card = build_quality_card(dd_row, jc_card4)
    catalyst_track = build_card_catalyst_track(ticker, as_of)
    pattern_quality = build_card_pattern_quality(dd_row)
    judgment_core = {
        "in_dd_screener": dd_row is not None,
        "eps_revision": jc_card1,
        "price_vs_eps": jc_card2,
        "earnings_surprise": jc_card3,
        "roic_decomposition": jc_card4,
        "insider": jc_card5,
        "dd_screener_fields": jc_card6,
        "funnel_rank": jc_card7,
        "eps_prev_fy": eps_prev_fy,  # 不在 JUDGMENT_SECTIONS，每次 build 都更新
    }

    full = {
        "event": {"next_earnings_date": event_date, "days_to_earnings": event_days, "reason": event_reason},
        "judgment_core": judgment_core,
        "moat_footprint": moat_footprint,  # 護城河章實際顯示的內容（機械數字）
        "quality_card": quality_card,  # 結論卡「生意品質」四項檢查的原始數字，每次 build 都更新
        "cockpit": cockpit,  # 主控台陣容狀態，每次 build 都更新
        "analyst_targets": analyst_targets,  # 分析師目標價／52週區間，每次 build 都更新
        "catalyst_track": catalyst_track,  # 催化劑日曆＋DD 假設 EPS 對照共識的漂移，每次 build 都更新
        "pattern_quality": pattern_quality,  # 型態與體質機械指標（RSI／VCP／不對稱標記／品質旗標），每次 build 都更新
    }

    out = {
        "schema": "stock-dash-v1",
        "ticker": ticker,
        "as_of": as_of.strftime("%Y-%m-%d"),
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds") + "Z",
        "data_sources": {
            "price": "yfinance Ticker.history(period='2y', interval='1d', auto_adjust=False)",
            "info": "yfinance Ticker.info",
            "short_volume": "FINRA Reg SHO daily short volume (cdn.finra.org)",
            "market_env": "docs/market/data/state.json + read.json (summarized into data/_market.json, fetched client-side) + yfinance SPY history",
            "scores": "docs/screener/latest.json universe + yfinance 2y history (summarized into data/_universe_dist.json, shared across tickers)",
            "judgment_core": "docs/dd-screener/latest.json (339 檔既有欄位，presentation-only，不重算，含 eps_year_ago／target_high/low/avg／short_interest_pct_float／insider_net_buy_3m／insider_signal 等 Koyfin 欄位) + docs/dd-screener/eps-estimates-snapshots/ + yfinance (earnings surprises / insider transactions) + ~/v7-backtest/results/pead/pead_events.csv (summarized into data/_sue_breaks.json)",
            "analyst_targets": "docs/dd-screener/latest.json fund.target_low／target_avg／target_high（Koyfin）+ 本頁股價歷史（52 週高低）",
            "short_interest_info": "docs/dd-screener/latest.json fund.short_interest_pct_float（Koyfin，放空佔流通股比例）",
            "catalyst_track": "docs/catalyst/calendar.json + variance.json + variance_history.json + archive.json（scripts/build_catalyst_calendar.py 產出，唯讀不重算）",
            "pattern_quality": "docs/dd-screener/latest.json（rsi14／vcp_*／asym_flag／quality_score／growth_durability／rule_of_40／cash_runway_months／ol_divergence_pp／gm_yoy_pp 等既有欄位，presentation-only）",
        },
        "quote": {
            "name": info.get("longName") or info.get("shortName") or _cached_name(ticker) or ticker,
            "close": r2(price),
            "change": r2(change),
            "change_pct": r2(change_pct),
            "open": r2(float(last["Open"])),
            "high": r2(float(last["High"])),
            "low": r2(float(last["Low"])),
            "volume": int(last["Volume"]),
            "as_of_date": as_of.strftime("%Y-%m-%d"),
        },
        "display_days": DISPLAY_DAYS,
        "price_history": price_history,
        "status_summary": status_summary,
        "scores": scores,
        "volume_profile": vol_profile,
        "short_volume": short_vol_block,
        "short_interest_info": short_interest_info,
        "market_env": market_env,
        "trend_state": trend_state,
        "full": full,
    }

    state_dir = state_dir or STATE_DIR_DEFAULT
    out, fired_this_build = apply_versioning(ticker, out, state_dir=state_dir, force=force_version, dry_run=dry_run)
    out["_version_dry_run_fired"] = fired_this_build if dry_run else None  # 只有 --dry-run 時才有意義，正式輸出忽略
    return out


def main():
    ap = argparse.ArgumentParser(description="Build stock-dash JSON for one ticker (zero-LLM, mechanical).")
    ap.add_argument("ticker", help="e.g. NVDA")
    ap.add_argument("--refresh-universe", action="store_true",
                     help="force-rebuild docs/stock-dash/data/_universe_dist.json even if it looks fresh")
    ap.add_argument("--force-version", action="store_true",
                     help="判斷層強制改版（原因記「手動」），不管有沒有觸發 T1-T8")
    ap.add_argument("--dry-run", action="store_true",
                     help="只印這次會觸發哪些判斷層版本條件，不寫 state 檔也不寫 {T}.json")
    ap.add_argument("--state-dir", default=None,
                     help="判斷層版本 state 檔目錄（測試用；預設 docs/stock-dash/data/state/）")
    args = ap.parse_args()
    ticker = args.ticker.upper().strip()
    state_dir = Path(args.state_dir) if args.state_dir else None

    t0 = time.time()
    data = build(ticker, refresh_universe=args.refresh_universe, state_dir=state_dir,
                 force_version=args.force_version, dry_run=args.dry_run)

    if args.dry_run:
        fired = data.get("_version_dry_run_fired") or []
        if fired:
            print(f"[dry-run] {ticker}：會觸發 {len(fired)} 條判斷層版本條件：")
            for t in fired:
                extra = f"　{t.get('before')} → {t.get('after')}" if t.get("before") is not None or t.get("after") is not None else ""
                print(f"  {t['id']}：{t['desc_zh']}{extra}")
        else:
            print(f"[dry-run] {ticker}：沒有觸發任何判斷層版本條件，維持原版本號（不寫 state 檔）")
        return

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUT_DIR / f"{ticker}.json"
    data.pop("_version_dry_run_fired", None)
    out_path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"wrote {out_path} ({out_path.stat().st_size} bytes) in {time.time()-t0:.1f}s — "
          f"判斷版本 v{data.get('judgment_version')}（{data.get('judgment_version_date')}）")


if __name__ == "__main__":
    main()
