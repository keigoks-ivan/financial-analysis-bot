#!/usr/bin/env python3
"""dd_numbers_extra.py — v16.1 Stage 0a 數字包強化（0 LLM token，盡力而為，永不 abort）。

補五個結構化欄位到 evidence.json 的 numbers 區塊，解決 v16 dry-run critic 首輪常見的
「判斷層引用比最新一季更舊的數字」「口徑不一致」「共識修正沒查」「客戶集中度沒查原文」
「52 週新高時仍用 RSI」五類 🔴：

  numbers.valuation_history      — trailing P/E／P/S／EV/S 五年高低點與現值分位（誠實口徑：
                                    yfinance 免費層無歷史 fwd 共識，能算的一律標「trailing 口徑」；
                                    另用本地 data/eps-estimates/ 快照archive 算一段短窗真 fwd PE）
  numbers.financial_history      — 近 3-4 個會計年度真序列（營收／營收年增%／毛利率%／營益率%／
                                    淨利／稀釋EPS／FCF／FCF利潤率%，舊到新），幣別＝財報申報幣別
                                    （2026-09-29 H2-6 新增；供 §7 e9b 財務歷史表用，不是估值倍數）
  numbers.momentum_26w           — 13w／26w 報酬、相對大盤超額、RSI14、rsi14_usable（52週新高
                                    3% 以內為 false）、距 52 週高低點 %
  numbers.consensus_revision     — 用 data/eps-estimates/ 最新與前一份（及約 90 天前）快照
                                    算 FY1/FY2/FY3 EPS 修正 %；stale=true 若最新快照距 DATE >21 天
  numbers.peer_financials        — 對手 + 自身 TTM 毛利率／營業利益率／FCF margin／R&D 強度
  numbers.edgar_concentrations   — 最新 10-Q（無則 10-K）Concentrations／customer concentration
                                    原文段落摘錄（≤3KB）
  numbers.latest_quarter_kpis    — 佔位符（腳本不算，留給採集 agent 填 items[]）
  numbers.capital_structure      — 淨負債／稀釋股數／EV／共識營收 FY1・FY2（百萬，財報申報幣別；
                                    2026-10-12 CRWV 案：虧損公司情境樹改走 EV/S，終端價需要這幾個輸入）

規則：每個欄位都帶 as_of／source／method；算不出來一律 null＋note 說明原因，**不得捏造**；
網路或 yfinance 失敗只影響該欄位，其餘欄位照常輸出。

用法：
  python3 scripts/dd_numbers_extra.py SNOW 20260904 \
      --peers DDOG,MDB,CFLT --evidence .dd_build/SNOW_20260904.evidence.json \
      --out .dd_build/evidence_parts/SNOW_numbers_extra.json
  python3 scripts/dd_numbers_extra.py DELL 20260904 --evidence .dd_build/DELL_20260904.evidence.json

輸出：頂層 {"numbers": {...}} 片段，可直接 `dd_evidence.py merge` 進 evidence.json。
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import time
import warnings
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

warnings.filterwarnings("ignore")

from load_eps_estimates_xlsx import (  # noqa: E402
    DEFAULT_DATA_DIR, FILENAME_RE, apply_adr_ratio, load_excel,
)

# 2026-10-11 台股 DD：管線原本只讀 DD_universe_ 家族，Koyfin 另外三個池（smallcap／largecap 2026-09-17/18、
# 台股池 2026-10-09）的成分股共識 EPS 全空 → 8 檔台股判斷者留空 fpe_fy2／peg_fy2。改依 koyfin_families
# 的家族順序，取「最新快照含這檔」的第一個家族；universe 池成分股結果不變。台股池 EPS 是 Koyfin 美元
# 切換匯出的值（價格欄是新台幣），比照 build_dd_screener._tw_eps_to_local 以快照日匯率換回新台幣。
from koyfin_families import FAMILIES, FAMILY_ORDER  # noqa: E402

_snap_cache = {}
_fx_cache = None


def _is_tw(ticker):
    return str(ticker or "").upper().endswith((".TW", ".TWO"))


def _load_snap(path):
    if path not in _snap_cache:
        _snap_cache[path] = load_excel(path)
    return _snap_cache[path]


def _family_files(prefix):
    pat = re.compile(re.escape(prefix) + r"(\d{8})\.xlsx$")
    return sorted(((q, m.group(1)) for q in DEFAULT_DATA_DIR.glob(prefix + "*.xlsx")
                   for m in [pat.search(q.name)] if m), key=lambda x: x[1])


def _eps_snapshot_files(ticker):
    """(path, yyyymmdd) 由舊到新：最新快照含這檔的第一個 Koyfin 家族；都不含就回 universe 家族（照舊報「不在最新快照」）。"""
    for key in FAMILY_ORDER:
        if FAMILIES[key].get("briefing_only"):   # 2026-10-21 早報寬名單不參與 DD 共識查找
            continue
        files = _family_files(FAMILIES[key]["xlsx_family"])
        if files and _load_snap(files[-1][0]).get(ticker) is not None:
            return files
    return _family_files(FAMILIES["screener"]["xlsx_family"])


def _eps_record(ticker, snap):
    """快照裡這檔的記錄：美股走 ADR 換算；台股美元 EPS ×快照日 TWD/USD，查不到匯率回 None（不混幣別）。"""
    global _fx_cache
    rec = snap.get(ticker)
    if not _is_tw(ticker) or rec is None:
        return apply_adr_ratio(ticker, rec)
    from eps_fx_normalize import get_fx_rate, load_fx_daily_cache
    if _fx_cache is None:
        _fx_cache = load_fx_daily_cache()
    rate = get_fx_rate("TWD", snap.snapshot_date, _fx_cache)
    if not rate:
        return None
    out = dict(rec)
    for k in ("fy1", "fy2", "fy3"):
        if out.get(k) is not None:
            out[k] = round(out[k] * rate, 2)
    out["eps_basis"] = "twd (koyfin usd ×{0:.4f} @ {1})".format(rate, snap.snapshot_date)
    return out

CACHE_DIR = ROOT / ".dd_build" / "_cache"
SEC_HEADERS = {"User-Agent": "financial-analysis-bot keigoks@gmail.com"}


def _lazy_imports():
    """yfinance/pandas/numpy 延遲載入，讓 --help 與純本地邏輯（consensus_revision）
    不必依賴網路套件是否可用。"""
    import numpy as np
    import pandas as pd
    import yfinance as yf
    return np, pd, yf


# ---------------------------------------------------------------------------
# numbers.valuation_history
# ---------------------------------------------------------------------------

def _pct_rank(current, hist_values):
    hist_values = [v for v in hist_values if v is not None]
    if not hist_values or current is None:
        return None
    lo, hi = min(hist_values), max(hist_values)
    if hi == lo:
        return 50.0
    pct = (current - lo) / (hi - lo) * 100
    return round(max(0.0, min(100.0, pct)), 1)


def compute_valuation_history(ticker, date_dt):
    out = {
        "method": (
            "trailing 口徑：以年度財報 fiscal-year-end 對應最近週線收盤價，逐年估算 trailing "
            "P/E／P/S／EV/S（yfinance 免費層年度財報僅回溯 4-5 年，非連續日頻 5 年序列——"
            "樣本點數見各子欄 n_points）。fwd_recent_window 另用本站 data/eps-estimates/ 月度快照 "
            "archive（現存約 2026-05 起）算一段短窗真 fwd PE，非 5 年歷史，勿與 trailing 混用。"
        ),
        "trailing": {},
        "fwd_recent_window": None,
        "note": None,
    }
    try:
        np, pd, yf = _lazy_imports()
        t = yf.Ticker(_yf_symbol(ticker))
        info = {}
        try:
            info = t.info or {}
        except Exception as e:
            out["note"] = f"info 讀取失敗：{e}"

        w = yf.download(_yf_symbol(ticker), period="6y", interval="1wk", auto_adjust=True, progress=False)
        if w is None or w.empty:
            out["note"] = ((out["note"] + "；") if out["note"] else "") + "週線價格序列為空"
            return out
        close = w["Close"][_yf_symbol(ticker)] if hasattr(w["Close"], "columns") or _yf_symbol(ticker) in getattr(w["Close"], "columns", []) else w["Close"]
        try:
            close = w["Close"][_yf_symbol(ticker)]
        except Exception:
            close = w["Close"]
        close = close.dropna()

        ais = None
        abs_ = None
        try:
            ais = t.income_stmt
        except Exception:
            pass
        try:
            abs_ = t.balance_sheet
        except Exception:
            pass

        points = []
        fallback_cols = []
        if ais is not None and not ais.empty and "Total Revenue" in ais.index:
            for col in ais.columns:
                try:
                    rev = ais.loc["Total Revenue", col] if "Total Revenue" in ais.index else None
                    eps = ais.loc["Diluted EPS", col] if "Diluted EPS" in ais.index else None
                    shares = ais.loc["Diluted Average Shares", col] if "Diluted Average Shares" in ais.index else None
                    debt = None
                    cash = None
                    if abs_ is not None and not abs_.empty and col in abs_.columns:
                        debt = abs_.loc["Total Debt", col] if "Total Debt" in abs_.index else None
                        cash = abs_.loc["Cash And Cash Equivalents", col] if "Cash And Cash Equivalents" in abs_.index else None
                    # 歐股（MC.PA、SU.PA、AENA.MC…）Yahoo 年報沒有稀釋 EPS 與稀釋平均股數：改用年底流通股數、歸屬普通股淨利÷股數
                    if (shares is None or pd.isna(shares)) and abs_ is not None and col in abs_.columns and "Ordinary Shares Number" in abs_.index:
                        shares = abs_.loc["Ordinary Shares Number", col]
                        if not pd.isna(shares):
                            fallback_cols.append(col.strftime("%Y-%m-%d"))
                    if (eps is None or pd.isna(eps)) and shares is not None and not pd.isna(shares) and float(shares) > 0 \
                            and "Net Income Common Stockholders" in ais.index and not pd.isna(ais.loc["Net Income Common Stockholders", col]):
                        eps = float(ais.loc["Net Income Common Stockholders", col]) / float(shares)
                    if rev is None or (hasattr(rev, "__float__") and pd.isna(rev)) or float(rev) == 0:
                        continue
                    pos = close.index.get_indexer([col], method="nearest")[0]
                    price = float(close.iloc[pos])
                    price_date = close.index[pos]
                    mktcap = None
                    if shares is not None and not pd.isna(shares):
                        mktcap = price * float(shares)
                    pe = None
                    if eps is not None and not pd.isna(eps) and float(eps) > 0:
                        pe = price / float(eps)
                    ps = (mktcap / float(rev)) if mktcap else None
                    ev = None
                    if mktcap is not None:
                        d = float(debt) if debt is not None and not pd.isna(debt) else 0.0
                        c = float(cash) if cash is not None and not pd.isna(cash) else 0.0
                        ev = mktcap + d - c
                    evs = (ev / float(rev)) if ev is not None else None
                    points.append({
                        "fiscal_period_end": col.strftime("%Y-%m-%d"),
                        "price_used": round(price, 2),
                        "price_date": price_date.strftime("%Y-%m-%d"),
                        "pe": round(pe, 2) if pe else None,
                        "ps": round(ps, 2) if ps else None,
                        "ev_s": round(evs, 2) if evs else None,
                    })
                except Exception:
                    continue
        fb_used = sorted(set(fallback_cols) & {p["fiscal_period_end"] for p in points})
        if fb_used:
            out["note"] = ((out["note"] + "；") if out["note"] else "") + (
                "Yahoo 年報沒有稀釋 EPS／稀釋平均股數的年度（{0}）改用年底流通股數，EPS＝歸屬普通股淨利÷該股數".format("、".join(fb_used)))

        # current point
        current_price = float(close.iloc[-1])
        current_pe = info.get("trailingPE")
        if current_pe is None and info.get("trailingEps") not in (None, 0):
            try:
                if info["trailingEps"] > 0:
                    current_pe = current_price / info["trailingEps"]
            except Exception:
                current_pe = None
        current_ps = info.get("priceToSalesTrailing12Months")
        current_evs = None
        mkt_cap = info.get("marketCap")
        total_debt = info.get("totalDebt")
        total_cash = info.get("totalCash")
        if mkt_cap and current_ps:
            ttm_rev = mkt_cap / current_ps
            if total_debt is not None and total_cash is not None:
                ev = mkt_cap + total_debt - total_cash
                current_evs = ev / ttm_rev if ttm_rev else None

        for metric, cur in (("pe", current_pe), ("ps", current_ps), ("ev_s", current_evs)):
            hist_vals = [p[metric] for p in points if p.get(metric) is not None]
            entry = {"n_points": len(hist_vals), "current": round(cur, 2) if cur else None}
            if hist_vals:
                hi_p = max((p for p in points if p.get(metric) is not None), key=lambda p: p[metric])
                lo_p = min((p for p in points if p.get(metric) is not None), key=lambda p: p[metric])
                entry["high"] = {"value": hi_p[metric], "date": hi_p["fiscal_period_end"]}
                entry["low"] = {"value": lo_p[metric], "date": lo_p["fiscal_period_end"]}
                entry["current_percentile_within_annual_points"] = _pct_rank(cur, hist_vals)
            else:
                entry["high"] = None
                entry["low"] = None
                entry["current_percentile_within_annual_points"] = None
                entry["note"] = f"annual 財報樣本不足以算 {metric} 歷史高低點（GAAP 損則 pe 常年缺）"
            out["trailing"][metric] = entry

        # fwd_recent_window：用本站月度快照 archive 算一段短窗真 fwd PE
        try:
            files = _eps_snapshot_files(ticker)
            fwd_points = []
            fwd_eps_basis = None
            for p, d in files:
                snap = _load_snap(p)
                rec = _eps_record(ticker, snap)
                if not rec or rec.get("fy1") in (None, 0):
                    continue
                if rec.get("eps_basis"):
                    fwd_eps_basis = rec["eps_basis"]
                snap_dt = datetime.strptime(d, "%Y%m%d")
                pos = close.index.get_indexer([pd.Timestamp(snap_dt)], method="nearest")[0]
                price = float(close.iloc[pos])
                fwd_pe = price / rec["fy1"] if rec["fy1"] > 0 else None
                if fwd_pe is not None:
                    fwd_points.append({"snapshot_date": snap.snapshot_date, "price_used": round(price, 2),
                                        "fy1_eps": rec["fy1"], "fwd_pe": round(fwd_pe, 2)})
            if fwd_points:
                vals = [f["fwd_pe"] for f in fwd_points]
                out["fwd_recent_window"] = {
                    "points": fwd_points,
                    "current": vals[-1],
                    "high": max(vals),
                    "low": min(vals),
                    "current_percentile_within_window": _pct_rank(vals[-1], vals),
                    "window_note": (
                        f"僅涵蓋本站 data/eps-estimates/ 現存 {len(vals)} 份快照"
                        f"（{fwd_points[0]['snapshot_date']} ~ {fwd_points[-1]['snapshot_date']}），"
                        "非 5 年歷史，不得引用為『5年分位』"
                    ),
                }
                if fwd_eps_basis:
                    out["fwd_recent_window"]["eps_basis"] = fwd_eps_basis
            else:
                out["fwd_recent_window"] = {"note": f"{ticker} 不在任一 data/eps-estimates/ 快照，或 FY1 EPS 缺失"}
        except Exception as e:
            out["fwd_recent_window"] = {"note": f"短窗 fwd PE 計算失敗：{e}"}

    except Exception as e:
        out["note"] = ((out["note"] + "；") if out.get("note") else "") + f"整體計算失敗：{e}"
    return out


# ---------------------------------------------------------------------------
# numbers.financial_history（2026-09-29 H2-6 重做：真年度財務序列，供 §7 e9b
# 財務歷史表用；與 valuation_history 的估值倍數／_ttm_financials 的 TTM 利潤率
# 是不同的東西，不互相取代——前者是「過去幾年財報長什麼樣」，本區塊是「過去
# 幾年財報長什麼樣」的正確位置，valuation_history 只該回答估值倍數貴不貴）。
# ---------------------------------------------------------------------------

_FIN_HISTORY_MAX_YEARS = 4


def compute_financial_history(ticker, date_dt, max_years=_FIN_HISTORY_MAX_YEARS):
    """近 max_years 個會計年度的財務歷史（年度 income_stmt／cashflow，非 TTM、
    非估值倍數）：營收、營收年增%、毛利率%、營益率%、淨利、稀釋每股盈餘、
    自由現金流（營業現金流 − capex）、FCF 利潤率%，舊到新排列。

    幣別＝該公司財報申報幣別（yfinance info.financialCurrency）；ADR（如 TSM
    以 TWD 申報）逐檔記錄在 currency 欄，render 端會標註，不與美元股價/估值
    倍數混用。任何一年任何一欄算不出來就是 None，不補算、不用其他年度插值；
    整體抓取失敗時 years=[] 並在 note 說明原因。"""
    out = {
        "ticker": ticker,
        "currency": None,
        "years": [],
        "method": (
            f"年度財報（yfinance annual income_stmt／cashflow，非 TTM），最近 "
            f"{max_years} 個會計年度、舊到新排列；FCF＝Operating Cash Flow + "
            "Capital Expenditure（yfinance 的 Capital Expenditure 本身已為負值，"
            "相加即等於「營業現金流−資本支出」）。"
        ),
        "source": "yfinance income_stmt／cashflow（annual）",
        "note": None,
    }
    try:
        np, pd, yf = _lazy_imports()
        t = yf.Ticker(_yf_symbol(ticker))
        try:
            info = t.info or {}
        except Exception:
            info = {}
        out["currency"] = info.get("financialCurrency")

        ais = None
        cf = None
        try:
            ais = t.income_stmt
        except Exception:
            pass
        try:
            cf = t.cashflow
        except Exception:
            pass

        if ais is None or ais.empty or "Total Revenue" not in ais.index:
            out["note"] = "income_stmt 無 Total Revenue，無法建立年度序列"
            return out

        def _row(df, name, col):
            if df is None or df.empty or name not in df.index or col not in df.columns:
                return None
            v = df.loc[name, col]
            if v is None or (hasattr(v, "__float__") and pd.isna(v)):
                return None
            return float(v)

        # ais.columns 由 yfinance 回傳時已是新到舊排序；只挑「Total Revenue 有值」
        # 的年度，避免最後一欄常見的全 NaN 佔位年度混進序列。
        cols_desc = [c for c in ais.columns if _row(ais, "Total Revenue", c) is not None]
        cols_chrono = list(reversed(cols_desc[:max_years]))  # 舊到新

        years = []
        prev_rev = None
        for col in cols_chrono:
            rev = _row(ais, "Total Revenue", col)
            gp = _row(ais, "Gross Profit", col)
            opinc = _row(ais, "Operating Income", col)
            ni = _row(ais, "Net Income", col)
            eps = _row(ais, "Diluted EPS", col)
            ocf = _row(cf, "Operating Cash Flow", col)
            capex = _row(cf, "Capital Expenditure", col)
            fcf = (ocf + capex) if (ocf is not None and capex is not None) else None

            yoy = None
            if rev is not None and prev_rev not in (None, 0):
                yoy = round((rev / prev_rev - 1) * 100, 2)

            years.append({
                "fiscal_year_end": col.strftime("%Y-%m-%d"),
                "revenue": rev,
                "revenue_yoy_pct": yoy,
                "gross_margin_pct": round(gp / rev * 100, 2) if (rev and gp is not None) else None,
                "operating_margin_pct": round(opinc / rev * 100, 2) if (rev and opinc is not None) else None,
                "net_income": ni,
                "diluted_eps": eps,
                "free_cash_flow": fcf,
                "fcf_margin_pct": round(fcf / rev * 100, 2) if (rev and fcf is not None) else None,
            })
            if rev is not None:
                prev_rev = rev

        out["years"] = years
        if not years:
            out["note"] = "Total Revenue 各年度皆缺失，無法建立序列"
        elif len(years) < 3:
            out["note"] = f"僅 {len(years)} 個會計年度可得（yfinance 免費層通常回溯 4-5 年）"
    except Exception as e:
        out["note"] = f"擷取失敗：{e}"
    return out


# ---------------------------------------------------------------------------
# numbers.price_at_dd / price_as_of / earnings_recency（v16.2 新增，扁平三欄）
# ---------------------------------------------------------------------------
# WHY（PANW 教訓，見設計稿 §15）：validate_evidence.py 的 NUMBERS_REQUIRED 三欄
# （price_at_dd／price_as_of／earnings_recency）過去全靠採集 agent 自由發揮回傳格式，
# PANW dry-run 實際回傳是巢狀鍵（塞在 top_banner 之類的物件裡），orchestrator 得手動
# 機械對映。這裡直接算好扁平三欄，採集 agent 只補值、不得改鍵名（見 data-collection.md）。


def compute_price_and_earnings_recency(ticker, date_dt):
    """回傳 (price_at_dd, price_as_of, earnings_recency) 三個扁平值。
    查不到一律 None，並在對應欄位帶 note 說明原因，不得捏造。"""
    price_at_dd = None
    price_as_of = None
    earnings_recency = {
        "last_earnings_date": None, "trading_days_since": None,
        "flag_within_3d": None, "note": None,
    }
    try:
        np, pd, yf = _lazy_imports()
        t = yf.Ticker(_yf_symbol(ticker))
        info = {}
        try:
            info = t.info or {}
        except Exception as e:
            price_at_dd = None
            price_as_of = None

        rth_close = info.get("regularMarketPrice")
        rth_time = info.get("regularMarketTime")  # yfinance 有時給 epoch int，有時缺
        if rth_close is None:
            # 退回：抓最近一筆日線收盤
            daily = yf.download(_yf_symbol(ticker), period="10d", interval="1d", auto_adjust=False, progress=False)
            if daily is not None and not daily.empty:
                try:
                    close_series = daily["Close"][_yf_symbol(ticker)]
                except Exception:
                    close_series = daily["Close"]
                close_series = close_series.dropna()
                if not close_series.empty:
                    rth_close = float(close_series.iloc[-1])
                    price_as_of = close_series.index[-1].strftime("%Y-%m-%d") + "（RTH 收盤，日線 fallback）"
        if rth_close is not None:
            price_at_dd = round(float(rth_close), 2)
            if price_as_of is None:
                if isinstance(rth_time, (int, float)):
                    try:
                        price_as_of = datetime.utcfromtimestamp(rth_time).strftime("%Y-%m-%d") + "（RTH 收盤，UTC）"
                    except Exception:
                        price_as_of = date_dt.strftime("%Y-%m-%d") + "（RTH 收盤，regularMarketPrice，時間戳缺失以報告日代）"
                else:
                    price_as_of = date_dt.strftime("%Y-%m-%d") + "（RTH 收盤，regularMarketPrice）"
        else:
            earnings_recency["note"] = "價格查詢失敗，price_at_dd/price_as_of 留 null"

        try:
            edates = t.earnings_dates
            if edates is not None and not edates.empty:
                now = pd.Timestamp.now(tz=edates.index.tz)
                past = edates[edates.index <= now]
                if not past.empty:
                    last = past.index.max()
                    earnings_recency["last_earnings_date"] = last.strftime("%Y-%m-%d")
                    trading_days = int(np.busday_count(last.date(), date_dt.date()))
                    earnings_recency["trading_days_since"] = trading_days
                    earnings_recency["flag_within_3d"] = trading_days <= 3
                    if trading_days <= 3:
                        earnings_recency["note"] = (
                            f"距最近財報僅 {trading_days} 個交易日（≤3）——估值層須用財報後價格"
                            "（postMarketPrice/preMarketPrice），共識 EPS 標「財報前快照」"
                        )
                else:
                    earnings_recency["note"] = "earnings_dates 內查無已發生的財報日"
            else:
                earnings_recency["note"] = "t.earnings_dates 為空，改嘗試 t.calendar"
                cal = t.calendar
                if isinstance(cal, dict) and cal.get("Earnings Date"):
                    ed = cal["Earnings Date"]
                    earnings_recency["note"] += f"；calendar 顯示下次財報日 {ed}（非最近一次已發生財報，僅供參考）"
        except Exception as e:
            earnings_recency["note"] = ((earnings_recency["note"] + "；") if earnings_recency["note"] else "") + \
                f"earnings_dates 查詢失敗：{e}"
    except Exception as e:
        earnings_recency["note"] = ((earnings_recency["note"] + "；") if earnings_recency.get("note") else "") + \
            f"整體計算失敗：{e}"

    return price_at_dd, price_as_of, earnings_recency


# ---------------------------------------------------------------------------
# numbers.capital_structure（2026-10-12 CRWV 案：虧損公司情境樹改走 EV/S，
# 終端價＝(終端營收×終端 EV/S − 終端淨負債) ÷ 終端股數，起點需要目前淨負債、股數與共識營收。
# compute_valuation_history 內部本來就用同一組 yfinance 欄位算 EV/S，只是沒輸出。）
# 單位：百萬，幣別＝財報申報幣別（info.financialCurrency）；與報價幣別不同（ADR）時標 fx_mismatch。
# ---------------------------------------------------------------------------

def compute_capital_structure(ticker, date_dt):
    out = {
        "as_of": date_dt.strftime("%Y-%m-%d"),
        "currency": None,            # 財報申報幣別（以下金額的幣別）
        "price_currency": None,
        "fx_mismatch": False,
        "net_debt_m": None, "total_debt_m": None, "cash_m": None,
        "shares_diluted_m": None, "shares_basis": None,
        "market_cap_m": None, "ev_m": None,
        "revenue_consensus": {"fy1": None, "fy2": None, "fy3": None},
        "source": "yfinance Ticker.info（totalDebt／totalCash／marketCap／impliedSharesOutstanding）、"
                  "quarterly_income_stmt（Diluted Average Shares）、revenue_estimate（0y／+1y avg）",
        "note": None,
    }
    notes = []
    try:
        np, pd, yf = _lazy_imports()
        t = yf.Ticker(_yf_symbol(ticker))
        info = {}
        for attempt in range(3):  # yfinance 偶發限流（Too Many Requests）：退避重試，三次都失敗才記 note
            try:
                info = t.info or {}
                break
            except Exception as e:
                if attempt == 2:
                    notes.append(f"info 讀取失敗：{e}")
                else:
                    time.sleep(5 * (attempt + 1))
        out["currency"] = info.get("financialCurrency") or info.get("currency")
        out["price_currency"] = info.get("currency")
        out["fx_mismatch"] = bool(out["currency"] and out["price_currency"]
                                  and out["currency"] != out["price_currency"])
        if out["fx_mismatch"]:
            notes.append(
                f"財報幣別 {out['currency']} ≠ 報價幣別 {out['price_currency']}（ADR 或跨幣別）："
                f"淨負債／營收是 {out['currency']}，股價是 {out['price_currency']}，"
                f"每股價換算必須先對齊幣別與 ADR 比例，本欄不換算")

        def _m(v):
            return None if v is None or pd.isna(v) else round(float(v) / 1e6, 2)

        debt, cash = _m(info.get("totalDebt")), _m(info.get("totalCash"))
        if debt is None or cash is None:  # 後備：最新一季資產負債表
            try:
                qb = t.quarterly_balance_sheet
                if qb is not None and not qb.empty:
                    col = qb.columns[0]
                    if debt is None and "Total Debt" in qb.index:
                        debt = _m(qb.loc["Total Debt", col])
                    if cash is None and "Cash Cash Equivalents And Short Term Investments" in qb.index:
                        cash = _m(qb.loc["Cash Cash Equivalents And Short Term Investments", col])
            except Exception as e:
                notes.append(f"資產負債表後備失敗：{e}")
        out["total_debt_m"], out["cash_m"] = debt, cash
        if debt is not None and cash is not None:
            out["net_debt_m"] = round(debt - cash, 2)
        else:
            notes.append("缺 totalDebt 或 totalCash，淨負債算不出")

        shares = _m(info.get("impliedSharesOutstanding")) or _m(info.get("sharesOutstanding"))
        if shares:
            out["shares_basis"] = ("yfinance impliedSharesOutstanding（各類股合計）"
                                   if info.get("impliedSharesOutstanding") else "yfinance sharesOutstanding")
        else:
            try:
                qi = t.quarterly_income_stmt
                if qi is not None and not qi.empty and "Diluted Average Shares" in qi.index:
                    shares = _m(qi.loc["Diluted Average Shares", qi.columns[0]])
                    out["shares_basis"] = "最新一季 Diluted Average Shares（季均）"
            except Exception as e:
                notes.append(f"稀釋股數後備失敗：{e}")
        out["shares_diluted_m"] = shares
        if shares:
            notes.append("股數＝目前流通股數（各類股合計）或最新季稀釋均股，未含未行使選擇權／可轉債的完整稀釋，"
                         "終端股數的稀釋由判斷者在 shares_y5 自行反映")
        out["market_cap_m"] = _m(info.get("marketCap"))
        # 跨幣別（ADR）時市值是報價幣別、淨負債是財報幣別，相加無意義 → EV 留 null
        if (out["market_cap_m"] is not None and out["net_debt_m"] is not None
                and not out["fx_mismatch"]):
            out["ev_m"] = round(out["market_cap_m"] + out["net_debt_m"], 2)

        try:
            est = t.revenue_estimate
            if est is not None and not est.empty:
                for key, idx in (("fy1", "0y"), ("fy2", "+1y")):
                    if idx in est.index:
                        avg = est.loc[idx].get("avg")
                        n = est.loc[idx].get("numberOfAnalysts")
                        if avg is not None and not pd.isna(avg):
                            out["revenue_consensus"][key] = {
                                "avg_m": _m(avg), "analysts": int(n) if n is not None and not pd.isna(n) else None,
                                "yf_period": idx,
                            }
            else:
                notes.append("revenue_estimate 為空")
        except Exception as e:
            notes.append(f"revenue_estimate 讀取失敗：{e}")
        notes.append("共識營收 FY3：yfinance 只有 0y／+1y 兩個年度，無第三年，留 null")
    except Exception as e:
        notes.append(f"capital_structure 擷取失敗：{e}")
    out["note"] = "；".join(notes) if notes else None
    return out


# ---------------------------------------------------------------------------
# numbers.dividend_yield_ttm（2026-09-29 MRK：情境樹 yield_pct.dividend 若判斷者
# 查無資料會留 null，dd_scenario.py 把 null 當 0 算——配息股的含息報酬因此被低估。
# 比照 price_at_dd／decision_inputs.ma 的「程式擁有的欄」慣例：這裡機械算出
# trailing 12 個月殖利率，後面在 dd_project.py::scenario_input_from_v19 覆寫
# judge 填的 yield_pct.dividend。）
# ---------------------------------------------------------------------------

def compute_dividend_yield_ttm(ticker, date_dt, price_at_dd):
    """trailing 12 個月股息殖利率：近 365 天內除息的股息加總 ÷ price_at_dd × 100。
    非配息股／近一年無發放紀錄 → 0.0（有 note 說明，非捏造，是真實的『沒有』）；
    缺 price_at_dd 或查詢失敗 → null＋note，不得捏造。"""
    out = {
        "value_pct": None,
        "as_of": date_dt.strftime("%Y-%m-%d"),
        "source": "yfinance Ticker.dividends（近365天除息日加總 ÷ price_at_dd）",
        "method": "trailing 12個月股息（依除息日加總，非發放日）÷ 判斷日股價 × 100",
        "note": None,
    }
    if price_at_dd is None or price_at_dd <= 0:
        out["note"] = "缺 price_at_dd，無法算殖利率"
        return out
    try:
        np, pd, yf = _lazy_imports()
        t = yf.Ticker(_yf_symbol(ticker))
        divs = t.dividends
        if divs is None or divs.empty:
            # 整段股息歷史都空：分不出「從不配息」還是「代號沒對上／yfinance 缺資料」，
            # 記 null 不覆寫判斷者的值（寫 0 會把配息股的含息報酬蓋成 0）。
            out["note"] = "yfinance 查無任何股息歷史（非配息股，或代號／資料缺漏），不覆寫判斷者的值"
            return out
        cutoff_date = date_dt.date()
        start_date = cutoff_date - timedelta(days=365)
        window_total = 0.0
        n_payments = 0
        for ts, amt in divs.items():
            d = ts.date() if hasattr(ts, "date") else ts
            if start_date < d <= cutoff_date:
                window_total += float(amt)
                n_payments += 1
        if n_payments == 0:
            out["value_pct"] = 0.0
            out["note"] = "近365天無股息除息紀錄（可能為新掛牌配息股或已停止配息）"
            return out
        out["value_pct"] = round(window_total / price_at_dd * 100, 3)
        out["n_payments"] = n_payments
    except Exception as e:
        out["note"] = f"股息資料擷取失敗：{e}"
        out["value_pct"] = None
    return out


# ---------------------------------------------------------------------------
# numbers.momentum_26w
# ---------------------------------------------------------------------------

def _compute_rsi(close, period=14):
    delta = close.diff()
    up = delta.clip(lower=0)
    down = -delta.clip(upper=0)
    roll_up = up.ewm(alpha=1 / period, adjust=False).mean()
    roll_down = down.ewm(alpha=1 / period, adjust=False).mean()
    rs = roll_up / roll_down
    rsi = 100 - (100 / (1 + rs))
    return float(rsi.iloc[-1])


def compute_momentum_26w(ticker, idx_benchmark=None):
    out = {
        "return_13w_pct": None, "return_26w_pct": None,
        "excess_return_13w_pct": None, "excess_return_26w_pct": None,
        "benchmark": None, "rsi14": None, "rsi14_usable": None,
        "distance_from_52w_high_pct": None, "distance_from_52w_low_pct": None,
        "note": None,
    }
    try:
        np, pd, yf = _lazy_imports()
        daily = yf.download(_yf_symbol(ticker), period="14mo", interval="1d", auto_adjust=True, progress=False)
        if daily is None or daily.empty:
            out["note"] = "日線價格序列為空"
            return out
        try:
            close = daily["Close"][_yf_symbol(ticker)]
        except Exception:
            close = daily["Close"]
        close = close.dropna()
        current = float(close.iloc[-1])
        current_date = close.index[-1]

        def ret_weeks(series, weeks):
            target = series.index[-1] - pd.Timedelta(weeks=weeks)
            pos = series.index.get_indexer([target], method="nearest")[0]
            base = float(series.iloc[pos])
            cur = float(series.iloc[-1])
            return (cur / base - 1) * 100 if base else None

        r13 = ret_weeks(close, 13)
        r26 = ret_weeks(close, 26)
        out["return_13w_pct"] = round(r13, 2) if r13 is not None else None
        out["return_26w_pct"] = round(r26, 2) if r26 is not None else None

        bench = idx_benchmark or ("^TWII" if ticker.upper().endswith((".TW", ".TWO")) else "^GSPC")
        out["benchmark"] = bench
        try:
            bdaily = yf.download(bench, period="14mo", interval="1d", auto_adjust=True, progress=False)
            try:
                bclose = bdaily["Close"][bench]
            except Exception:
                bclose = bdaily["Close"]
            bclose = bclose.dropna()
            br13 = ret_weeks(bclose, 13)
            br26 = ret_weeks(bclose, 26)
            if r13 is not None and br13 is not None:
                out["excess_return_13w_pct"] = round(r13 - br13, 2)
            if r26 is not None and br26 is not None:
                out["excess_return_26w_pct"] = round(r26 - br26, 2)
        except Exception as e:
            out["note"] = f"benchmark {bench} 抓取失敗：{e}"

        try:
            out["rsi14"] = round(_compute_rsi(close, 14), 2)
        except Exception as e:
            out["rsi14"] = None
            out["note"] = ((out["note"] + "；") if out["note"] else "") + f"RSI14 計算失敗：{e}"

        w52_window = close[close.index >= (current_date - pd.Timedelta(weeks=52))]
        if not w52_window.empty:
            hi = float(w52_window.max())
            lo = float(w52_window.min())
            dist_hi = (current / hi - 1) * 100 if hi else None
            dist_lo = (current / lo - 1) * 100 if lo else None
            out["distance_from_52w_high_pct"] = round(dist_hi, 2) if dist_hi is not None else None
            out["distance_from_52w_low_pct"] = round(dist_lo, 2) if dist_lo is not None else None
            if dist_hi is not None:
                within_3pct_of_high = abs(dist_hi) <= 3
                out["rsi14_usable"] = not within_3pct_of_high
                if within_3pct_of_high:
                    out["note"] = ((out["note"] + "；") if out["note"] else "") + \
                        f"現價距52週高點 {dist_hi:.2f}%（3%以內）— 與52週新高互斥，RSI14 在此情境不具判讀意義，不得引用 RSI 超買/超賣結論"
        else:
            out["note"] = ((out["note"] + "；") if out["note"] else "") + "52週價格窗為空，無法算距高低點%"
    except Exception as e:
        out["note"] = ((out["note"] + "；") if out.get("note") else "") + f"整體計算失敗：{e}"
    return out


# ---------------------------------------------------------------------------
# numbers.consensus_revision
# ---------------------------------------------------------------------------

def _yf_consensus(ticker, date_dt):
    """Koyfin 快照沒有這檔（或缺 FY1／FY2）時的後備：yfinance earnings_estimate 的 0y／+1y 平均。
    幣別是 yfinance 報價幣別（台股為新台幣）。抓不到回 None。"""
    try:
        np, pd, yf = _lazy_imports()
        est = yf.Ticker(_yf_symbol(ticker)).earnings_estimate
        if est is None or est.empty or "0y" not in est.index or "+1y" not in est.index:
            return None

        def _f(period, col):
            v = est.loc[period].get(col)
            return None if v is None or pd.isna(v) else float(v)

        fy1, fy2 = _f("0y", "avg"), _f("+1y", "avg")
        if fy1 is None or fy2 is None:
            return None
        n1, n2 = _f("0y", "numberOfAnalysts"), _f("+1y", "numberOfAnalysts")
        return {
            "file": "yfinance earnings_estimate", "date": date_dt.strftime("%Y-%m-%d"),
            "fy1": round(fy1, 2), "fy2": round(fy2, 2), "fy3": None,
            "analysts_fy1": int(n1) if n1 is not None else None,
            "analysts_fy2": int(n2) if n2 is not None else None,
            "eps_basis": "yfinance（報價幣別）",
        }
    except Exception:
        return None


def compute_consensus_revision(ticker, date_dt):
    result = {
        "latest_snapshot": None, "previous_snapshot": None, "snapshot_90d_prior": None,
        "fy1": None, "fy2": None, "fy3": None,
        "fy1_revision_90d_pct": None, "fy2_revision_90d_pct": None, "fy3_revision_90d_pct": None,
        "stale": None, "note": None,
    }
    try:
        valid = _eps_snapshot_files(ticker)
        if not valid:
            result["note"] = "data/eps-estimates/ 無任何快照檔"
            return result
        latest_path, latest_d = valid[-1]
        latest_dt = datetime.strptime(latest_d, "%Y%m%d")
        stale = (date_dt - latest_dt).days > 21
        result["stale"] = stale

        latest_snap = _load_snap(latest_path)
        latest_rec = _eps_record(ticker, latest_snap)
        if latest_rec is None or latest_rec.get("fy1") is None or latest_rec.get("fy2") is None:
            miss = (f"{ticker} 不在最新快照 {latest_path.name}" if latest_rec is None
                    else f"{ticker} 在 {latest_path.name} 無 FY1／FY2 共識")
            yf_snap = _yf_consensus(ticker, date_dt)
            if yf_snap is None:
                result["note"] = miss
                return result
            result["latest_snapshot"] = yf_snap
            result["eps_basis"] = yf_snap["eps_basis"]
            result["stale"] = False
            result["note"] = miss + "；改用 yfinance earnings_estimate（0y／+1y）當 FY1／FY2，單一時點無修正%"
            return result
        result["latest_snapshot"] = {
            "file": latest_path.name, "date": latest_snap.snapshot_date,
            "fy1": latest_rec.get("fy1"), "fy2": latest_rec.get("fy2"), "fy3": latest_rec.get("fy3"),
        }
        if latest_rec.get("eps_basis"):
            result["eps_basis"] = latest_rec["eps_basis"]
        if stale:
            result["note"] = f"最新快照 {latest_snap.snapshot_date} 距報告日 {date_dt.date()} 已超過21天，FY 估值仍是財報前/舊季快照"

        if len(valid) >= 2:
            prev_path, prev_d = valid[-2]
            prev_snap = _load_snap(prev_path)
            prev_rec = _eps_record(ticker, prev_snap)
            if prev_rec is not None:
                result["previous_snapshot"] = {
                    "file": prev_path.name, "date": prev_snap.snapshot_date,
                    "fy1": prev_rec.get("fy1"), "fy2": prev_rec.get("fy2"), "fy3": prev_rec.get("fy3"),
                }
                for fy in ("fy1", "fy2", "fy3"):
                    lv, pv = latest_rec.get(fy), prev_rec.get(fy)
                    if lv is not None and pv not in (None, 0):
                        result[fy] = {
                            "revision_pct": round((lv - pv) / abs(pv) * 100, 2),
                            "from": pv, "to": lv,
                            "from_date": prev_snap.snapshot_date, "to_date": latest_snap.snapshot_date,
                        }
            else:
                result["previous_snapshot"] = {"file": prev_path.name, "note": f"{ticker} 不在此快照"}
        else:
            result["previous_snapshot"] = None
            result["note"] = ((result["note"] + "；") if result["note"] else "") + "僅有一份快照，無法算修正%"

        target = latest_dt - timedelta(days=90)
        candidates = [(p, d) for p, d in valid if d != latest_d]
        if candidates:
            best_path, best_d = min(candidates, key=lambda x: abs((datetime.strptime(x[1], "%Y%m%d") - target).days))
            best_dt = datetime.strptime(best_d, "%Y%m%d")
            if abs((best_dt - target).days) <= 35:
                snap90 = _load_snap(best_path)
                rec90 = _eps_record(ticker, snap90)
                if rec90 is not None:
                    result["snapshot_90d_prior"] = {
                        "file": best_path.name, "date": snap90.snapshot_date,
                        "fy1": rec90.get("fy1"), "fy2": rec90.get("fy2"), "fy3": rec90.get("fy3"),
                    }
                    for fy in ("fy1", "fy2", "fy3"):
                        lv, pv = latest_rec.get(fy), rec90.get(fy)
                        key = f"{fy}_revision_90d_pct"
                        if lv is not None and pv not in (None, 0):
                            result[key] = round((lv - pv) / abs(pv) * 100, 2)
            else:
                result["note"] = ((result["note"] + "；") if result["note"] else "") + \
                    f"最接近90天前的快照為 {best_dt.date()}，與目標相差 >35 天，未採用（archive 尚淺）"
    except Exception as e:
        result["note"] = ((result["note"] + "；") if result.get("note") else "") + f"整體計算失敗：{e}"
    return result


# ---------------------------------------------------------------------------
# numbers.peer_financials
# ---------------------------------------------------------------------------

def _yf_symbol(ticker):
    """送進 yfinance 的代號：上海 .SH（ID／Koyfin 慣用寫法）→ .SS（yfinance 的後綴，.SH 查無資料）。
    只在呼叫點換，peer_financials 的鍵與報告顯示仍用原代號。
    2026-10-24：歐股（BESI→BESI.AS、LVMH→MC.PA）照 dd_screener_quality 的對照表換，
    v20 第一次跑 BESI 時價格／估值／共識全抓空（yfinance 沒有裸代號 BESI）。"""
    t = str(ticker or "")
    if t.upper().endswith(".SH"):
        return t[:-3] + ".SS"
    from dd_screener_quality import _yf_ticker_for
    return _yf_ticker_for(t)


def _ttm_financials(ticker):
    out = {
        "gross_margin_pct": None, "operating_margin_pct": None,
        "fcf_margin_pct": None, "rd_intensity_pct": None,
        "fiscal_period_as_of": None,
        "source": "yfinance quarterly_income_stmt／quarterly_cashflow（TTM sum，最近可得季數）",
        "note": None,
    }
    try:
        np, pd, yf = _lazy_imports()
        t = yf.Ticker(_yf_symbol(ticker))
        qis = t.quarterly_income_stmt
        qcf = None
        try:
            qcf = t.quarterly_cashflow
        except Exception:
            pass
        if qis is None or qis.empty:
            out["note"] = "quarterly_income_stmt 無資料"
            return out
        n = min(4, qis.shape[1])
        cols = list(qis.columns[:n])

        def rowsum(df, name, use_cols):
            if df is None or df.empty or name not in df.index:
                return None
            vals = df.loc[name, use_cols].dropna()
            if vals.empty:
                return None
            return float(vals.sum())

        rev = rowsum(qis, "Total Revenue", cols)
        gp = rowsum(qis, "Gross Profit", cols)
        opinc = rowsum(qis, "Operating Income", cols)
        rd = rowsum(qis, "Research And Development", cols)

        fcf = None
        if qcf is not None and not qcf.empty:
            ccols = [c for c in cols if c in qcf.columns]
            if not ccols:
                ccols = list(qcf.columns[:n])
            fcf = rowsum(qcf, "Free Cash Flow", ccols)

        if rev:
            if gp is not None:
                out["gross_margin_pct"] = round(gp / rev * 100, 2)
            if opinc is not None:
                out["operating_margin_pct"] = round(opinc / rev * 100, 2)
            if fcf is not None:
                out["fcf_margin_pct"] = round(fcf / rev * 100, 2)
            if rd is not None:
                out["rd_intensity_pct"] = round(rd / rev * 100, 2)
            else:
                out["note"] = "Research And Development 該公司未單獨揭露（常見於硬體/非軟體業者）"
        else:
            out["note"] = "Total Revenue 缺失，無法算利潤率"

        out["fiscal_period_as_of"] = f"TTM ending {cols[0].strftime('%Y-%m-%d')}（{n}季加總）"
        if n < 4:
            out["note"] = ((out["note"] + "；") if out["note"] else "") + f"僅 {n} 季可得，非完整 TTM"
    except Exception as e:
        out["note"] = f"擷取失敗：{e}"
    return out


def compute_peer_financials(ticker, peers):
    result = {}
    result[ticker] = _ttm_financials(ticker)
    for p in peers:
        result[p] = _ttm_financials(p)
    return result


def _resolve_peers(args):
    if args.peers:
        return [p.strip() for p in args.peers.split(",") if p.strip()]
    if args.evidence:
        try:
            evidence = json.loads(Path(args.evidence).read_text(encoding="utf-8"))
            pv = (evidence.get("numbers") or {}).get("peer_valuation") or {}
            skip_keys = {"query", "gap_note", "note"}
            peers = [k for k in pv.keys() if k not in skip_keys]
            if peers:
                return peers
        except Exception:
            pass
    return []


# ---------------------------------------------------------------------------
# numbers.edgar_concentrations
# ---------------------------------------------------------------------------

def _load_company_tickers():
    import requests
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache = CACHE_DIR / "company_tickers.json"
    if cache.exists() and (time.time() - cache.stat().st_mtime) < 7 * 86400:
        try:
            return json.loads(cache.read_text(encoding="utf-8"))
        except Exception:
            pass
    r = requests.get("https://www.sec.gov/files/company_tickers.json", headers=SEC_HEADERS, timeout=20)
    r.raise_for_status()
    data = r.json()
    try:
        cache.write_text(json.dumps(data), encoding="utf-8")
    except Exception:
        pass
    return data


def _resolve_cik(ticker):
    base = ticker.split(".")[0].upper()
    data = _load_company_tickers()
    for v in data.values():
        if v.get("ticker", "").upper() == base:
            return str(v["cik_str"]).zfill(10)
    return None


_CONCENTRATION_PATTERN = re.compile(
    r"(accounted for (approximately )?\d[\d.]*%[^.]{0,220}(revenue|receivable)[^.]{0,150}\.)",
    re.I,
)

_SENTENCE_BOUNDARY_RE = re.compile(r"[.!?]\s")


def _snap_excerpt(clean, anchor_pos, max_len=2700, max_back=400):
    """從 anchor_pos 附近取摘錄，起訖snap到句界（句號/問號/驚嘆號＋空白），而非從句中硬切。
    往前最多回溯 max_back 字元找最近的句界；找不到就退回該回溯上限（段落起點近似值）。
    往後在 max_len 預算內找最後一個句界收尾；找不到才硬切在預算邊界。"""
    back_limit = max(0, anchor_pos - max_back)
    lookback_region = clean[back_limit:anchor_pos]
    boundaries = [b.end() for b in _SENTENCE_BOUNDARY_RE.finditer(lookback_region)]
    start = back_limit + boundaries[-1] if boundaries else back_limit

    end_cap = min(len(clean), start + max_len)
    forward_region = clean[start:end_cap]
    fwd_boundaries = [b.end() for b in _SENTENCE_BOUNDARY_RE.finditer(forward_region)]
    end = start + fwd_boundaries[-1] if fwd_boundaries else end_cap
    return clean[start:end].strip()


def compute_edgar_concentrations(ticker):
    out = {"filing_type": None, "filing_date": None, "url": None, "excerpt": None, "note": None}
    try:
        import requests
        cik = _resolve_cik(ticker)
        if not cik:
            out["note"] = f"{ticker} 於 SEC company_tickers.json 查無對應 CIK（可能為外國私募發行人/ADR，改申報 20-F/6-K）"
            return out
        r = requests.get(f"https://data.sec.gov/submissions/CIK{cik}.json", headers=SEC_HEADERS, timeout=20)
        r.raise_for_status()
        sub = r.json()
        recent = sub["filings"]["recent"]
        forms = recent["form"]
        idxs_10q = [i for i, f in enumerate(forms) if f == "10-Q"]
        idxs_10k = [i for i, f in enumerate(forms) if f == "10-K"]
        if idxs_10q:
            i, ftype = idxs_10q[0], "10-Q"
        elif idxs_10k:
            i, ftype = idxs_10k[0], "10-K"
        else:
            out["note"] = f"{ticker} 無 10-Q/10-K（可能為外國私募發行人，改申報 20-F/6-K），本項留 null"
            return out
        accn_raw = recent["accessionNumber"][i]
        accn = accn_raw.replace("-", "")
        doc = recent["primaryDocument"][i]
        fdate = recent["filingDate"][i]
        cik_int = int(cik)
        url = f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{accn}/{doc}"
        out["filing_type"] = ftype
        out["filing_date"] = fdate
        out["url"] = url

        rr = requests.get(url, headers=SEC_HEADERS, timeout=30)
        rr.raise_for_status()
        text = rr.text
        clean = re.sub(r"<script.*?</script>", " ", text, flags=re.S | re.I)
        clean = re.sub(r"<style.*?</style>", " ", clean, flags=re.S | re.I)
        clean = re.sub(r"<[^>]+>", " ", clean)
        clean = html.unescape(clean)
        clean = re.sub(r"\s+", " ", clean)

        m = _CONCENTRATION_PATTERN.search(clean)
        excerpt = None
        if m:
            excerpt = _snap_excerpt(clean, m.start())
        else:
            m2 = re.search(r"concentrat", clean, re.I)
            if m2:
                excerpt = _snap_excerpt(clean, m2.start())
                out["note"] = (
                    "未命中『accounted for X% of revenue/receivable』specific 句型，"
                    "改取全文第一個含 concentrat 字串的段落——本檔可能未逐條揭露單一客戶營收集中度，"
                    "writer 需自行判讀此段是否足以回答客戶集中度問題（也可能代表該公司客戶分散無須揭露）"
                )
        if excerpt:
            out["excerpt"] = excerpt.strip()[:3000]
        else:
            out["note"] = "filing 全文內找不到 concentration／customer concentration 相關段落"
    except Exception as e:
        out["note"] = f"EDGAR 擷取失敗：{e}"
    return out


# ---------------------------------------------------------------------------
# numbers.latest_quarter_kpis（佔位符，不算，留給採集 agent 填）
# ---------------------------------------------------------------------------

def build_kpi_placeholder(ticker, evidence):
    quarter_label = None
    if evidence:
        header = (evidence.get("numbers") or {}).get("header") or {}
        if isinstance(header, dict):
            for k, v in header.items():
                if "quarter" in k.lower() and isinstance(v, str):
                    quarter_label = v
                    break
    if not quarter_label:
        try:
            np, pd, yf = _lazy_imports()
            t = yf.Ticker(_yf_symbol(ticker))
            edates = t.earnings_dates
            if edates is not None and not edates.empty:
                now = pd.Timestamp.now(tz=edates.index.tz)
                past = edates[edates.index <= now]
                if not past.empty:
                    last = past.index.max()
                    quarter_label = f"quarter ended around {last.date()}（標籤未定，需人工確認正式季別）"
        except Exception:
            pass
    return {"_required": True, "quarter": quarter_label, "items": []}


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ticker")
    ap.add_argument("date", help="YYYYMMDD")
    ap.add_argument("--peers", help="逗號分隔 ticker 清單；未給則嘗試從 --evidence 的 numbers.peer_valuation 取")
    ap.add_argument("--evidence", help="既有 evidence.json 路徑（供 peers 回退取值＋latest_quarter_kpis 季別）")
    ap.add_argument("--out", default=str(ROOT / ".dd_build" / "evidence_parts" / "numbers_extra.json"))
    ap.add_argument("--only", choices=["capital_structure"],
                    help="只重算這一個欄位並併進既有 --out（其餘欄位原樣保留）；2026-10-12 補跑舊 run 用，"
                         "之後接 `dd_evidence.py finalize --run-dir` 與 `run.py --resume --redo facts,judged`")
    args = ap.parse_args(argv)

    try:
        date_dt = datetime.strptime(args.date, "%Y%m%d")
    except ValueError:
        raise SystemExit(f"date 格式須為 YYYYMMDD，收到：{args.date!r}")

    if args.only:
        out_path = Path(args.out)
        payload = {"numbers": {}}
        if out_path.exists():
            payload = json.loads(out_path.read_text(encoding="utf-8"))
            payload.setdefault("numbers", {})
        print(f"[dd_numbers_extra] {args.ticker} {args.date} --only {args.only}", file=sys.stderr)
        payload["numbers"]["capital_structure"] = compute_capital_structure(args.ticker, date_dt)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"寫入 {out_path}", file=sys.stderr)
        return 0

    evidence = None
    if args.evidence:
        try:
            evidence = json.loads(Path(args.evidence).read_text(encoding="utf-8"))
        except Exception as e:
            print(f"[warn] 讀取 --evidence 失敗（不影響其餘欄位）：{e}", file=sys.stderr)

    peers = _resolve_peers(args)

    numbers = {}
    print(f"[dd_numbers_extra] {args.ticker} {args.date} peers={peers or '(none)'}", file=sys.stderr)

    print("  -> price_at_dd / price_as_of / earnings_recency (flat) ...", file=sys.stderr)
    price_at_dd, price_as_of, earnings_recency = compute_price_and_earnings_recency(args.ticker, date_dt)
    numbers["price_at_dd"] = price_at_dd
    numbers["price_as_of"] = price_as_of
    numbers["earnings_recency"] = earnings_recency

    print("  -> dividend_yield_ttm ...", file=sys.stderr)
    numbers["dividend_yield_ttm"] = compute_dividend_yield_ttm(args.ticker, date_dt, price_at_dd)

    print("  -> capital_structure ...", file=sys.stderr)
    numbers["capital_structure"] = compute_capital_structure(args.ticker, date_dt)

    print("  -> valuation_history ...", file=sys.stderr)
    numbers["valuation_history"] = compute_valuation_history(args.ticker, date_dt)

    print("  -> financial_history ...", file=sys.stderr)
    numbers["financial_history"] = compute_financial_history(args.ticker, date_dt)

    print("  -> momentum_26w ...", file=sys.stderr)
    idx_benchmark = None
    if evidence:
        idx_benchmark = (evidence.get("numbers") or {}).get("idx_benchmark")
    numbers["momentum_26w"] = compute_momentum_26w(args.ticker, idx_benchmark)

    print("  -> consensus_revision ...", file=sys.stderr)
    numbers["consensus_revision"] = compute_consensus_revision(args.ticker, date_dt)

    print("  -> peer_financials ...", file=sys.stderr)
    if not peers:
        numbers["peer_financials"] = {
            args.ticker: _ttm_financials(args.ticker),
            "_note": "未給 --peers 且 --evidence 無 numbers.peer_valuation 可回退，只算自身一列",
        }
    else:
        numbers["peer_financials"] = compute_peer_financials(args.ticker, peers)

    print("  -> edgar_concentrations ...", file=sys.stderr)
    numbers["edgar_concentrations"] = compute_edgar_concentrations(args.ticker)

    print("  -> latest_quarter_kpis (placeholder) ...", file=sys.stderr)
    numbers["latest_quarter_kpis"] = build_kpi_placeholder(args.ticker, evidence)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"numbers": numbers}
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"寫入 {out_path}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
