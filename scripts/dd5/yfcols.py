#!/usr/bin/env python3
"""yfinance 損益表缺列補齊（2026-12-08 起 Yahoo 年度、單季損益表不再回傳 Total Revenue、Diluted EPS、
Diluted Average Shares、Basic EPS、Basic Average Shares）。

install() 把 yfinance 的 Ticker.get_income_stmt 包一層（income_stmt、quarterly_income_stmt、financials 都經過它）：
只在 pretty=True、as_dict=False、年度或單季時動作，而且只補「整列都沒有」的列；Yahoo 有回傳該列時一律原值不動。
補法（逐欄位，先到先用）：
  - Total Revenue：Total Expenses＋Operating Income → Gross Profit＋Cost Of Revenue → Operating Revenue。
    前兩個是 Yahoo 自己的恆等式，12-07 以前的資料包逐格對過都等於原 Total Revenue；Operating Revenue 在 V、PAYX、MRNA、FOXA
    這類公司跟 Total Revenue 不同（毛收入、不含利息收入等），所以排最後，只給銀行、保險這種只剩這列的公司用。
  - Diluted EPS、Diluted Average Shares：SEC companyfacts 本機快取（~/v7-backtest/data/edgar/facts，10-K／10-Q 申報人，
    期末日差 7 天內，同期取最後申報）→ 近似：歸屬普通股淨利÷期末普通股數（Ordinary Shares Number；
    ADR 用 impliedSharesOutstanding 折成上市證券單位，跟 Yahoo 原本口徑一致）。
補過的格子記在 df.attrs["yfcols"]＝{列名: {欄日期: 來源}}；近似值與取不到的寫進 notes(代號)，由資料包放進缺口清單。
"""
from __future__ import annotations

import datetime as _dt
import json
import os
from pathlib import Path

import pandas as pd

REV, EPS, SH = "Total Revenue", "Diluted EPS", "Diluted Average Shares"
NICS = "Net Income Common Stockholders"
OSN = "Ordinary Shares Number"
DATA = Path(os.environ.get("DD5_V7_DATA", str(Path.home() / "v7-backtest" / "data")))
SEC_TAG = "SEC 年報／季報"
SEC_DERIVED = "SEC 稀釋股數＋歸屬普通股淨利推算"
APPROX_TAG = "近似（歸屬普通股淨利÷期末股數）"
REV_SRC = {"te_oi": "Total Expenses＋Operating Income", "gp_cor": "Gross Profit＋Cost Of Revenue", "orev": "Operating Revenue"}

NOTES: dict = {}
_cik = None
_facts: dict = {}
_installed = False


def _note(t, msg):
    lst = NOTES.setdefault(t, [])
    if msg not in lst:
        lst.append(msg)


def notes(t):
    """這個代號補欄位時留下的說明（近似、取不到），給資料包缺口清單用。"""
    return list(NOTES.get(t, []))


def _v(df, k, c):
    try:
        v = df.loc[k, c]
        return None if pd.isna(v) else float(v)
    except Exception:
        return None


def revenue(df, c):
    """回傳 (營收, 來源鍵)；Total Revenue 有值就用它。"""
    v = _v(df, REV, c)
    if v is not None:
        return v, "yahoo"
    te, oi = _v(df, "Total Expenses", c), _v(df, "Operating Income", c)
    if te is not None and oi is not None:
        return te + oi, "te_oi"
    gp, cr = _v(df, "Gross Profit", c), _v(df, "Cost Of Revenue", c)
    if gp is not None and cr is not None:
        return gp + cr, "gp_cor"
    orv = _v(df, "Operating Revenue", c)
    if orv is not None:
        return orv, "orev"
    return None, None


# ---------------------------------------------------------------- SEC 本機快取
def _cik_of(t):
    global _cik
    if _cik is None:
        p = DATA / "edgar" / "company_tickers.json"
        try:
            m = json.loads(p.read_text())
            _cik = {v["ticker"]: int(v["cik_str"]) for v in (m.values() if isinstance(m, dict) else m)}
        except Exception:
            _cik = {}
    return _cik.get(t.replace(".", "-")) or _cik.get(t)


def _sec(t):
    if t not in _facts:
        f = None
        c = _cik_of(t) if "." not in t else None  # 海外代號（MC.PA、ABBN.SW）不查：去後綴會對到別家
        p = DATA / "edgar" / "facts" / ("CIK%010d.json" % c) if c else None
        if p and p.exists():
            try:
                f = json.loads(p.read_text()).get("facts", {}).get("us-gaap", {})
            except Exception:
                f = None
        _facts[t] = f
    return _facts[t]


def _sec_val(f, names, unit, end, lo, hi):
    """10-K／10-Q 裡期間長度在 [lo, hi] 天、期末日跟 end 差 7 天內的數字；期末日最接近者優先，同期取最後申報（含重編、分割調整）。
    回傳 (值, 申報日) 或 (None, None)。"""
    best, key = None, None
    for n in names:
        for u in f.get(n, {}).get("units", {}).get(unit, []):
            if not u.get("start") or (u.get("form") or "")[:4] not in ("10-K", "10-Q"):
                continue
            try:
                e, s = _dt.date.fromisoformat(u["end"]), _dt.date.fromisoformat(u["start"])
            except Exception:
                continue
            gap = abs((e - end).days)
            if gap > 7 or not lo <= (e - s).days <= hi:
                continue
            k = (-gap, u.get("filed") or "")
            if key is None or k > key:
                best, key = u.get("val"), k
        if best is not None:
            return float(best), key[1]
    return None, None


def _split_factor(tk, filed):
    """申報日之後才發生的股票分割倍數（SEC 數字還沒調整、Yahoo 原值有調整）：股數乘它、EPS 除它。"""
    try:
        sp = tk.splits
        f = 1.0
        for d, r in sp.items():
            if r and r > 0 and d.date().isoformat() > filed:
                f *= float(r)
        return f
    except Exception:
        return 1.0


# ---------------------------------------------------------------- 補列
def _osn(bs, c):
    """c 期末（差 7 天內）的普通股數。"""
    if bs is None or OSN not in getattr(bs, "index", []):
        return None
    v = _v(bs, OSN, c)
    if v is not None:
        return v
    for bc in bs.columns:
        try:
            if abs((bc - c).days) <= 7:
                v = _v(bs, OSN, bc)
                if v is not None:
                    return v
        except Exception:
            pass
    return None


def _adr_factor(tk):
    """Yahoo 原本的股數與 EPS 是「每 1 單位上市證券」口徑（TSM 1 ADR＝5 股）：期末普通股數要乘這個比例。
    最近一期普通股數跟 impliedSharesOutstanding 差在 ±25% 內視為 1。"""
    try:
        info = tk.info or {}
        imp = info.get("impliedSharesOutstanding") or info.get("sharesOutstanding")
        qb = tk.quarterly_balance_sheet
        last = next((v for v in (_v(qb, OSN, c) for c in qb.columns) if v), None) if qb is not None and OSN in qb.index else None
        if not last:
            b = tk.balance_sheet
            last = next((v for v in (_v(b, OSN, c) for c in b.columns) if v), None) if b is not None and OSN in b.index else None
        if imp and last:
            r = float(imp) / last
            return 1.0 if 0.8 <= r <= 1.25 else r
    except Exception:
        pass
    return 1.0


def fill(tk, df, freq):
    """回傳補過列的 df（複本）；Yahoo 有的列不動。"""
    t = getattr(tk, "ticker", "?")
    if df is None or getattr(df, "empty", True):
        return df
    need_rev, need_eps, need_sh = REV not in df.index, EPS not in df.index, SH not in df.index
    if not (need_rev or need_eps or need_sh):
        return df
    df = df.copy()
    tag = "年度" if freq == "yearly" else "單季"
    filled = dict(df.attrs.get("yfcols") or {})
    cols = list(df.columns)
    if need_rev:
        vals, src = {}, {}
        for c in cols:
            v, s = revenue(df, c)
            if v is not None:
                vals[c], src[c] = v, s
        df.loc[REV] = pd.Series(vals, dtype=float).reindex(cols)
        filled[REV] = {str(c.date()): REV_SRC[s] for c, s in src.items()}
        if "orev" in src.values():
            _note(t, "{0}營收：Yahoo 沒給 Total Revenue，也沒有總費用＋營業利益可加，{1} 改用 Operating Revenue（銀行、保險多半等於原營收，其他公司可能是未扣折讓的毛收入）".format(
                tag, "、".join(str(c.date()) for c, s in src.items() if s == "orev")))
        miss = [str(c.date()) for c in cols if c not in vals and _v(df, "Net Income", c) is not None]  # 整欄空白（Yahoo 第五年常見）不算缺
        if miss:
            _note(t, "{0}營收取不到（Yahoo 沒給 Total Revenue、也沒有可推算的列）：{1}".format(tag, "、".join(sorted(miss))))
    if need_eps or need_sh:
        lo, hi = (340, 380) if freq == "yearly" else (80, 100)
        f = _sec(t)
        try:
            bs = tk.balance_sheet if freq == "yearly" else tk.quarterly_balance_sheet
        except Exception:
            bs = None
        k = None
        eps_v, sh_v, eps_s, sh_s, approx, miss = {}, {}, {}, {}, [], []
        for c in [c for c in cols if _v(df, REV, c) is not None]:  # 只補有營收的欄（整欄空白的舊年度照舊留空）
            end = c.date()
            e, ef = _sec_val(f, ["EarningsPerShareDiluted", "EarningsPerShareBasicAndDiluted"], "USD/shares", end, lo, hi) if f else (None, None)
            s, sf = _sec_val(f, ["WeightedAverageNumberOfDilutedSharesOutstanding", "WeightedAverageNumberOfShareOutstandingBasicAndDiluted"],
                             "shares", end, lo, hi) if f else (None, None)
            if e is not None:
                e /= _split_factor(tk, ef)
            if s is not None:
                s *= _split_factor(tk, sf)
            o = _osn(bs, c)
            if s is not None and o and not 0.8 <= s / o <= 1.25:  # 跟 Yahoo 期末股數差兩成以上：股別、口徑或分割沒對上，不用
                e = s = None
            if s is None and o:
                if k is None:
                    k = _adr_factor(tk)
                s_ap = o * k
            else:
                s_ap = None
            if s is not None:
                sh_v[c], sh_s[c] = s, SEC_TAG
            elif s_ap:
                sh_v[c], sh_s[c] = s_ap, APPROX_TAG
            if e is not None:
                eps_v[c], eps_s[c] = e, SEC_TAG
            else:
                ni = _v(df, NICS, c)
                ni = _v(df, "Diluted NI Availto Com Stockholders", c) if ni is None else ni
                if ni is not None and sh_v.get(c):
                    eps_v[c] = ni / sh_v[c]
                    eps_s[c] = SEC_DERIVED if sh_s[c] == SEC_TAG else APPROX_TAG
            if APPROX_TAG in (sh_s.get(c), eps_s.get(c)):
                approx.append(str(end))
            if c not in eps_v or c not in sh_v:
                miss.append(str(end))
        if need_sh:
            df.loc[SH] = pd.Series(sh_v, dtype=float).reindex(cols)
            filled[SH] = {str(c.date()): s for c, s in sh_s.items()}
        if need_eps:
            df.loc[EPS] = pd.Series(eps_v, dtype=float).reindex(cols)
            filled[EPS] = {str(c.date()): s for c, s in eps_s.items()}
        if approx:
            _note(t, "{0}稀釋 EPS／稀釋股數：Yahoo 沒給、SEC 本機快取沒有（或不是 10-K／10-Q 申報人），{1} 用歸屬普通股淨利÷期末普通股數近似（期末股數不是期間稀釋平均，跟財報 EPS 可能差幾個百分點；表內標≈）".format(
                tag, "、".join(sorted(approx))))
        if miss:
            _note(t, "{0}稀釋 EPS 或稀釋股數取不到（Yahoo 沒給、也沒有期末股數可近似）：{1}".format(tag, "、".join(sorted(miss))))
    df.attrs["yfcols"] = filled
    return df


def approx_cells(df):
    """{(列名, 欄日期字串)}：近似值的格子（資料包表格標≈用）。"""
    out = set()
    for row, m in (getattr(df, "attrs", {}).get("yfcols") or {}).items():
        for d, s in m.items():
            if s == APPROX_TAG or s == REV_SRC["orev"]:
                out.add((row, d))
    return out


def table_note(df):
    """資料包財報表下方的一句說明：哪些列是補出來的、≈ 代表什麼；沒補過回空字串。"""
    m = getattr(df, "attrs", {}).get("yfcols") or {}
    if not m:
        return ""
    srcs = sorted({s for row in m.values() for s in row.values()})
    out = ["Yahoo 2026-12-08 起不給營收（Total Revenue）、稀釋 EPS、稀釋股數，程式補算：營收用" + "、".join(
        s for s in srcs if s in REV_SRC.values()) + "（Yahoo 自己的加總，等於原營收；Operating Revenue 只用在銀行、保險這種沒有費用總額的公司）。" if m.get(REV) else ""]
    if m.get(EPS) or m.get(SH):
        out.append("稀釋 EPS、稀釋股數優先用 SEC 年報／季報原值（股票分割已調整）；標≈者為近似：歸屬普通股淨利÷期末普通股數，跟財報 EPS 可能差幾個百分點。")
    return "\n" + "".join(x for x in out if x)


def install():
    """包 yfinance Ticker.get_income_stmt；可重複呼叫。"""
    global _installed
    if _installed:
        return
    try:
        from yfinance.base import TickerBase
    except Exception:
        return
    orig = TickerBase.get_income_stmt

    def get_income_stmt(self, as_dict=False, pretty=False, freq="yearly"):
        df = orig(self, as_dict=as_dict, pretty=pretty, freq=freq)
        if as_dict or not pretty or freq not in ("yearly", "quarterly"):
            return df
        try:
            return fill(self, df, freq)
        except Exception as e:  # 補不了就回原表，不讓資料包整段失敗
            _note(getattr(self, "ticker", "?"), "損益表缺列補齊失敗：{0}".format(str(e)[:80]))
            return df

    TickerBase.get_income_stmt = get_income_stmt
    _installed = True
