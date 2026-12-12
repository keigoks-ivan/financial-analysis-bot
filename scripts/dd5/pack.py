#!/usr/bin/env python3
"""dd5 第 1 步：備料（零 LLM）。

用法：python3 scripts/dd5/pack.py TICKER [--date YYYYMMDD]
輸出：~/dd5-pilot/runs/{T}_{date}/pack.md、pack.json（tags 對照、價格序列、gaps）

每段 pack.md 以 `## [p:標籤] 標題` 開頭；正文用 [p:標籤] 引用。
重用零 LLM 零件：scripts/dd_numbers_extra.py（共識、淨債、估值歷史）、
scripts/dd_sections.py（dd-meta）、scripts/dd2/primary_us.py（EDGAR 年報切節）。
"""
from __future__ import annotations

import argparse
import datetime as dt
import glob
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent
REPO = SCRIPTS.parent
for p in (str(SCRIPTS), str(SCRIPTS / "dd2"), str(Path.home() / "v7-backtest")):
    if p not in sys.path:
        sys.path.insert(0, p)

import pandas as pd  # noqa: E402
import yahoo_map as ym  # noqa: E402
import yfcols  # noqa: E402  2026-12-08 起 Yahoo 損益表缺 Total Revenue／Diluted EPS／稀釋股數：補列，見 yfcols.py
yfcols.install()

PILOT = Path.home() / "dd5-pilot"
_drive = sorted(glob.glob(str(Path.home() / "Library/CloudStorage/GoogleDrive-*/我的雲端硬碟/007美股")))
DRIVE = Path(_drive[0]) if _drive else Path("/nonexistent")

CAPS = {"pr": 24000, "call": 54000, "biz": 11000, "risk": 13000, "mda": 16000}


def clip(text, n, label):
    if len(text) <= n:
        return text
    cut = text[:n]
    i = cut.rfind("\n")
    if i > n // 2:
        cut = cut[:i]
    return cut + "\n\n[截斷：原文 {0:,} 字元，只放前 {1:,} 字元（{2}）]".format(len(text), len(cut), label)


class Pack:
    def __init__(self, ticker, date):
        self.t, self.date = ticker, date
        self.sections = []
        self.tags = {}
        self.gaps = []
        self.extra = {}

    def add(self, tag, title, body, source="", url="", asof=""):
        self.sections.append((tag, title, body.strip()))
        self.tags[tag] = {"title": title, "source": source, "url": url, "asof": asof}

    def gap(self, msg):
        self.gaps.append(msg)

    def md(self):
        out = ["# 資料包：{0}（備料日 {1}）".format(self.t, self.date), ""]
        out.append("標籤規則：每段標題的 [p:標籤] 就是引用用的標籤。金額單位見各段。")
        out.append("")
        for tag, title, body in self.sections:
            out.append("## [p:{0}] {1}".format(tag, title))
            out.append("")
            out.append(body)
            out.append("")
        out.append("## [p:gaps] 缺口清單")
        out.append("")
        out.append("\n".join("- " + g for g in self.gaps) if self.gaps else "- （無）")
        out.append("")
        return "\n".join(out)


def fmt_m(x):
    if x is None or (isinstance(x, float) and pd.isna(x)):
        return "—"
    return "{0:,.0f}".format(x / 1e6)


def md_table(header, rows):
    s = "| " + " | ".join(header) + " |\n|" + "---|" * len(header) + "\n"
    for r in rows:
        s += "| " + " | ".join(str(c) for c in r) + " |\n"
    return s


# ---------------------------------------------------------------- 財報
LINES = [
    ("營收", "Total Revenue"), ("毛利", "Gross Profit"), ("營業利益", "OI"),
    ("淨利", "Net Income"), ("稀釋EPS（報表幣別）", "Diluted EPS"), ("稀釋股數（百萬）", "Diluted Average Shares"),
    ("研發費", "Research And Development"), ("利息費用", "Interest Expense"),
]


def _get(df, name, col):
    try:
        v = df.loc[name, col]
        return None if pd.isna(v) else float(v)
    except Exception:
        return None


def currency_info(yt):
    try:
        i = yt.info or {}
    except Exception:
        i = {}
    return i.get("financialCurrency") or "美元", i.get("currency") or "美元", i


def currency_section(pk, yt):
    """報表幣別、股價幣別、ADR 比例、匯率；兩者不同時才寫成獨立區段。"""
    import multiples as mp
    fin, quote, info = currency_info(yt)
    if fin == quote:
        return
    lines = ["報表幣別：{0}（損益、現金流、資產負債表的金額都是 {0}）；股價幣別：{1}（股價、市值、共識 EPS 若為 {1} 另行標明）。".format(fin, quote)]
    try:
        d = dt.datetime.strptime(pk.date, "%Y%m%d")
        spot, sd = mp.fx_rate(fin, quote, d, "end")
        inc = yt.income_stmt
        c0 = inc.columns[0]
        avg, _ = mp.fx_rate(fin, quote, c0, "avg")
        lines.append("匯率：1 {0}＝{1:.5f} {2}（{3} 現匯；每 1 {2} 約 {4:.2f} {0}）；最近會計年度（{5}）平均 1 {0}＝{6:.5f} {2}。".format(
            fin, spot, quote, sd, 1 / spot, c0.date(), avg))
        lines.append("歷史倍數換算：EPS、營收、現金流用該年度平均匯率，淨負債用年底匯率，股價用當日報價幣別收盤。匯率日線來源：yfinance「{0}=X」經 price_store。".format(fin if quote == "USD" else fin + "、" + quote))
    except Exception as e:
        pk.gap("匯率取不到（{0}），報表金額未換算：{1}".format(fin + "→" + quote, str(e)[:60]))
    sh = info.get("sharesOutstanding")
    try:
        if any(r in (yfcols.EPS, yfcols.SH) for r, _ in yfcols.approx_cells(yt.income_stmt)):
            raise ValueError("稀釋股數是近似值，不拿來驗證 ADR 口徑")
        ni = float(yt.income_stmt.loc["Net Income", yt.income_stmt.columns[0]])
        dil = float(yt.income_stmt.loc["Diluted Average Shares", yt.income_stmt.columns[0]])
        eps = float(yt.income_stmt.loc["Diluted EPS", yt.income_stmt.columns[0]])
        lines.append("股數口徑：yfinance 的稀釋股數 {0:,.0f} 百萬、EPS {1:.2f} {2} 與「淨利÷股數＝{3:.2f}」互相對得上，表示 yfinance 已經把股數與 EPS 折成「每 1 單位上市證券」（ADR 或存託憑證）的口徑；不必再乘除 ADR 比例（ADR 實際兌普通股比例：以公司公告為準，未由程式取得）。".format(
            dil / 1e6, eps, fin, ni / dil))
    except Exception:
        pass
    if sh:
        lines.append("目前流通股數（yfinance sharesOutstanding，同上單位口徑）{0:,.0f} 百萬。".format(sh / 1e6))
    pk.add("fx", "幣別、匯率與股數口徑", "\n".join(lines), "yfinance＋price_store", asof=pk.date)


def fin_tables(pk, yt):
    fin_cur = currency_info(yt)[0]
    inc, cf, bs = yt.income_stmt, yt.cashflow, yt.balance_sheet
    qinc, qcf, qbs = yt.quarterly_income_stmt, yt.quarterly_cashflow, yt.quarterly_balance_sheet

    import moat_long as ml_
    oi_note = ("營業利益＝財報原始值（yfinance「Total Operating Income As Reported」，含一次性項目、不另調整）；"
               "標＊者原始值缺，改用" + ml_.OI_ADJ_TAG + "（yfinance「Operating Income」，Yahoo 剔除特殊項目後的數字），跟其他年度口徑不同。")

    def block(inc_, cf_, bs_, ncols):
        cols = [c for c in list(inc_.columns)[:ncols] if _get(inc_, "Total Revenue", c) is not None][::-1]
        approx = yfcols.approx_cells(inc_)  # 補列時的近似格（Yahoo 沒給、SEC 也沒有），標≈
        hdr = ["項目（百萬{0}，除EPS）".format(fin_cur)] + [c.strftime("%Y-%m-%d") for c in cols]
        rows = []
        for lab, key in LINES:
            r = [lab]
            for c in cols:
                if key == "OI":  # 2026-12-07：營業利益優先財報原始值
                    v, adj = ml_.yf_oi(inc_, c)
                    r.append("—" if v is None else fmt_m(v) + ("＊" if adj else ""))
                    continue
                v = _get(inc_, key, c)
                ap = "≈" if (key, str(c.date())) in approx else ""
                if v is None:
                    r.append("—")
                elif "EPS" in lab:
                    r.append(ap + "{0:.2f}".format(v))
                elif "股數" in lab:
                    r.append(ap + "{0:,.0f}".format(v / 1e6))
                else:
                    r.append(ap + fmt_m(v))
            rows.append(r)
        for lab, key in [("營運現金流", "Operating Cash Flow"), ("資本支出", "Capital Expenditure"),
                         ("自由現金流", "Free Cash Flow"), ("股票薪酬", "Stock Based Compensation"),
                         ("回購", "Repurchase Of Capital Stock"), ("股息支付", "Cash Dividends Paid"),
                         ("併購支出", "Purchase Of Business")]:
            rows.append([lab] + [fmt_m(_get(cf_, key, c)) if c in cf_.columns else "—" for c in cols])
        for lab, key in [("現金及約當", "Cash And Cash Equivalents"), ("總債務", "Total Debt"),
                         ("商譽", "Goodwill"), ("存貨", "Inventory"), ("股東權益", "Stockholders Equity")]:
            rows.append([lab] + [fmt_m(_get(bs_, key, c)) if c in bs_.columns else "—" for c in cols])
        return hdr, rows

    hdr, rows = block(inc, cf, bs, 4)
    g = ml_.asrep_gap(pk.t, inc, 4)
    if g:
        pk.gap(g)
    pk.add("fin_annual", "年度損益、現金流、資產負債（近 4 個會計年度，yfinance）", md_table(hdr, rows) + "\n" + oi_note + yfcols.table_note(inc),
           "yfinance", asof=str(inc.columns[0].date()))
    if qinc is not None and len(qinc.columns):
        hdr, rows = block(qinc, qcf, qbs, 8)
        n = min(8, len(qinc.columns))
        pk.add("fin_quarter", "單季損益、現金流、資產負債（近 {0} 季，yfinance）".format(n), md_table(hdr, rows) + "\n" + oi_note + yfcols.table_note(qinc),
               "yfinance", asof=str(qinc.columns[0].date()))
        if n < 8:
            pk.gap("單季報表 yfinance 只回 {0} 季，不足 8 季".format(n))
    else:
        pk.gap("單季報表取不到")
    cols = list(inc.columns)[:4][::-1]
    rows = []
    for c in cols:
        ni, rev = _get(inc, "Net Income", c), _get(inc, "Total Revenue", c)
        (ebit, ebit_adj), intr = ml_.yf_oi(inc, c), _get(inc, "Interest Expense", c)
        cfo = _get(cf, "Operating Cash Flow", c) if c in cf.columns else None
        sbc = _get(cf, "Stock Based Compensation", c) if c in cf.columns else None
        rep = _get(cf, "Repurchase Of Capital Stock", c) if c in cf.columns else None
        sh = _get(inc, "Diluted Average Shares", c)
        debt = _get(bs, "Total Debt", c) if c in bs.columns else None
        cash = _get(bs, "Cash And Cash Equivalents", c) if c in bs.columns else None
        gw = _get(bs, "Goodwill", c) if c in bs.columns else None
        ta = _get(bs, "Total Assets", c) if c in bs.columns else None
        acq = _get(cf, "Purchase Of Business", c) if c in cf.columns else None
        rows.append([c.strftime("%Y"),
                     "{0:.0f}%".format(cfo / ni * 100) if cfo and ni else "—",
                     "{0:.1f}%".format(sbc / rev * 100) if sbc and rev else "—",
                     fmt_m(rep), "{0:,.0f}".format(sh / 1e6) if sh else "—",
                     fmt_m(debt - cash) if debt is not None and cash is not None else "—",
                     "{0:.1f}x".format(ebit / abs(intr)) + ("＊" if ebit_adj else "") if ebit and intr else "—",
                     "{0:.0f}%".format(gw / ta * 100) if gw and ta else "—", fmt_m(acq)])
    pk.add("routine_fin", "例行檢查：獲利品質、股票薪酬、回購、淨負債、利息保障、商譽、併購（年度）",
           md_table(["年度", "營運現金流÷淨利", "股票薪酬÷營收", "回購（百萬，報表幣別）", "稀釋股數（百萬）", "淨負債（百萬，報表幣別）",
                     "利息保障倍數（營業利益÷利息費用）", "商譽÷總資產", "併購支出（百萬，報表幣別）"], rows)
           + "\n（回購與併購支出為負數代表現金流出；程式依 yfinance 欄位自算。利息保障倍數的營業利益同上表口徑：財報原始值，標＊者為" + ml_.OI_ADJ_TAG + "。）", "yfinance 自算",
           asof=str(inc.columns[0].date()))


def _first(df, names, col):
    for n in names:
        v = _get(df, n, col) if df is not None and col in df.columns else None
        if v is not None:
            return v
    return None


def roe_section(pk, yt):
    """金融業（銀行、券商、保險、健康保險）的 [p:roic] 段：股東權益報酬率逐年（2026-12-07 持有人拍板）。
    口徑跟 [p:moat_long]、同業表同一套：淨利÷期初期末平均股東權益（moat_long.roe_rows）。"""
    import moat_long as ml_
    rows_, src = ml_.roe_rows(pk.t)
    fin_cur = "USD" if src.startswith("SEC") else "TWD" if src.startswith("FinMind") else currency_info(yt)[0]
    years = [{"fy": r.get("end") or "{0}-12-31".format(fy), "ni": r.get("ni"), "eq": r.get("eq"),
              "roe": None if r.get("roe") is None else r["roe"] / 100, "roe_basis": r.get("roe_basis")} for fy, r in sorted((rows_ or {}).items())]
    if not any(y["roe"] is not None for y in years):
        pk.gap("金融業股東權益報酬率算不出來（年報缺淨利或股東權益）")
        return
    rows = [[y["fy"], fmt_m(y["ni"]), fmt_m(y["eq"]), "—" if y["roe"] is None else ml_.roic_pct(y["roe"] * 100)] for y in years]
    body = ["### 逐年（程式用{0}自算，金額單位：百萬{1}）".format(src, fin_cur), "",
            md_table(["年度（年底）", "淨利", "年底股東權益", "股東權益報酬率"], rows),
            "算法：" + ml_.ROE_NOTE + "。金融業（銀行、券商、保險、健康保險）的負債是營運的原料（存款、客戶資金、保險準備金），"
            "投入資本報酬率沒有可比的意義，全篇報酬率一律用這一套：逐年數字跟護城河十年數字 [p:moat_long]、同業表 [p:peers] 同一年的格子相同。"
            "投入資本報酬率專用的判斷門檻（最低超過 60% 改看營益率、報酬率波動判循環股）不套用；稅後營業利益率、投入資本周轉、增量報酬率這類拆解也不適用。"
            + ("{0} 沒有期初股東權益，用年底餘額。".format("、".join(y["fy"] for y in years if y["roe_basis"] == "end")) if any(y["roe_basis"] == "end" for y in years) else "")
            + (ml_.fy_note(rows_) + "，跟 [p:moat_long] 同一套標法。" if ml_.fy_note(rows_) else "")]
    if ml_.has_cap("\n".join(body)):
        body.append("- " + ml_.ROIC_CAP_NOTE.replace("投入資本報酬率", "股東權益報酬率").replace("投入資本過小", "股東權益過小") + "。")
    pk.extra["roic"] = {"currency": fin_cur, "metric": "roe", "years": years, "incremental": None}
    pk.add("roic", "股東權益報酬率（金融業，逐年）", "\n".join(body), src + "自算（與 [p:moat_long] 同口徑）", asof=pk.date)


def roic_section(pk, yt):
    """投入資本報酬率逐年＋拆解＋增量（零 LLM，標籤 [p:roic]）。
    口徑與資料跟護城河十年數字 [p:moat_long]、同業表 [p:peers] 同一套（moat_long.recent，2026-12-07 統一）：
    稅後營業利益＝營業利益×79%（稅率固定 21%），投入資本＝年底（股東權益＋有息負債（不含租賃）－現金）；
    美股用 SEC 年報、台股 FinMind、其他 yfinance，本機沒有的較新年度用 yfinance 同口徑補。銀行、保險、券商不算。"""
    import peers as pr_
    import moat_long as ml_
    try:
        info = yt.info or {}
    except Exception:
        info = {}
    try:
        inc_y = yt.income_stmt
    except Exception:
        inc_y = None
    if pr_.is_financial(info, inc_y):
        return roe_section(pk, yt)
    src_rows, src = ml_.recent(pk.t)
    src_rows = src_rows or {}
    fin_cur = "USD" if src.startswith("SEC") else "TWD" if src.startswith("FinMind") else currency_info(yt)[0]
    years = []
    for fy, r in sorted(src_rows.items()):
        rev, ebit, ic = r.get("rev"), r.get("oi"), r.get("ic")
        y = {"fy": r.get("end") or "{0}-12-31".format(fy), "rev": rev, "ebit": ebit, "tax_rate": ml_.TAX, "nopat": None, "ic": ic,
             "nopat_margin": None, "turnover": None, "roic": None}
        if ebit is not None:
            y["nopat"] = ebit * (1 - ml_.TAX)
        if y["nopat"] is not None and rev:
            y["nopat_margin"] = y["nopat"] / rev
        if ic and ic > 0:
            if rev:
                y["turnover"] = rev / ic
            if y["nopat"] is not None:
                y["roic"] = y["nopat"] / ic
        years.append(y)
    proxy = [str(fy) for fy, r in sorted(src_rows.items()) if r.get("oi_proxy")]
    inet = [str(fy) for fy, r in sorted(src_rows.items()) if r.get("int_src") == "net"]
    paid = [str(fy) for fy, r in sorted(src_rows.items()) if r.get("int_src") == "paid"]
    ok = [y for y in years if y["roic"] is not None]
    if not ok:
        pk.gap("投入資本報酬率算不出來（年報缺營業利益、權益，或投入資本為負）")
        return

    def p(v):
        return "—" if v is None else "{0:.1f}%".format(v * 100)

    def pr(v):  # 投入資本報酬率類：超過 ±100% 寫「>100%」「<−100%」
        return "—" if v is None else ml_.roic_pct(v * 100)
    rows = [[y["fy"], fmt_m(y["rev"]), fmt_m(y["ebit"]), p(y["tax_rate"]), fmt_m(y["nopat"]), fmt_m(y["ic"]),
             p(y["nopat_margin"]), "—" if y["turnover"] is None else "{0:.2f}".format(y["turnover"]), pr(y["roic"])] for y in years]
    body = ["### 逐年（程式用{0}自算，金額單位：百萬{1}）".format(src, fin_cur), "",
            md_table(["年度（年底）", "營收", "營業利益", "稅率", "稅後營業利益", "投入資本", "稅後營業利益率", "投入資本周轉（次）", "投入資本報酬率"], rows),
            "算法：稅後營業利益＝營業利益×79%（稅率一律用 21%，不用各年實際稅率，跨國同業才比得了）；投入資本＝年底（股東權益＋有息負債－現金），不含租賃負債；"
            "投入資本報酬率＝稅後營業利益÷投入資本＝稅後營業利益率×投入資本周轉，投入資本周轉＝營收÷投入資本。"
            "這是全篇唯一一套投入資本報酬率：逐年數字與護城河十年數字 [p:moat_long]、同業表 [p:peers] 同一年的格子相同，不要另找別的口徑。"
            "營業利益若含一次性費用（例如收購研發、減損、訴訟和解），當年的報酬率會被壓低，引用時要講。"
            + ("{0} 年報沒標營業利益，用稅前淨利加回利息費用近似。".format("、".join(proxy)) if proxy else "")
            + ("{0} 年報沒標利息費用總額，加回的是淨利息費用（已扣利息收入）。".format("、".join(inet)) if inet else "")
            + ("{0} 年報也沒標利息費用，加回的是現金流量表的支付利息。".format("、".join(paid)) if paid else "")
            + ("投入資本的有息負債：" + ml_.debt_note(src_rows, pk.t) + "。" if ml_.debt_note(src_rows, pk.t) else "")
            + (ml_.fy_note(src_rows) + "，跟 [p:moat_long] 同一套標法。" if ml_.fy_note(src_rows) else "")]
    inc_ = None
    a, b = ok[0], ok[-1]
    if a is not b and a["ic"] and b["ic"]:
        n = len([y for y in years if a["fy"] < y["fy"] <= b["fy"]])
        d_ic, d_np = b["ic"] - a["ic"], b["nopat"] - a["nopat"]
        cum = sum(y["nopat"] for y in years if a["fy"] < y["fy"] <= b["fy"] and y["nopat"] is not None)
        inc_ = {"from": a["fy"], "to": b["fy"], "years": n, "d_ic": d_ic, "d_nopat": d_np, "cum_nopat": cum,
                "incremental_roic": d_np / d_ic if d_ic > 0.1 * a["ic"] and a["nopat"] > 0 and b["nopat"] > 0 else None,
                "reinvest_rate": d_ic / cum if cum > 0 else None}
        body += ["", "### 增量（{0} → {1}，{2} 個年度）".format(a["fy"], b["fy"], n), ""]
        body.append("- 投入資本增加 {0} 百萬，稅後營業利益增加 {1} 百萬，期間稅後營業利益累計 {2} 百萬。".format(fmt_m(d_ic), fmt_m(d_np), fmt_m(cum)))
        if inc_["incremental_roic"] is not None:
            body.append("- 增量投入資本報酬率＝稅後營業利益增加÷投入資本增加＝{0}。".format(pr(inc_["incremental_roic"])))
        elif a["nopat"] <= 0 or b["nopat"] <= 0:
            body.append("- 期初或期末稅後營業利益是負的，增量投入資本報酬率不算（虧損縮小不是投資報酬）。")
        else:
            body.append("- 投入資本沒有增加，或增加不到期初的一成（分母太小），增量投入資本報酬率不算。")
        if inc_["reinvest_rate"] is not None:
            body.append("- 再投資率＝投入資本增加÷期間稅後營業利益累計＝{0}。".format(p(inc_["reinvest_rate"])))
        if inc_["incremental_roic"] is not None and inc_["reinvest_rate"] is not None and inc_["reinvest_rate"] > 0:
            body.append("- 兩者相乘＝{0}，是「把賺來的錢照這個報酬率再投進去」時稅後營業利益每年能長多少的粗略上限；投入資本靠舉債或增資增加時會高估。".format(
                pr(inc_["incremental_roic"] * inc_["reinvest_rate"])))
    if ml_.has_cap("\n".join(body)):
        body.append("- " + ml_.ROIC_CAP_NOTE + "。")
    pk.extra["roic"] = {"currency": fin_cur, "years": years, "incremental": inc_}
    pk.add("roic", "投入資本報酬率（逐年、拆解、增量）", "\n".join(body), src + "自算（與 [p:moat_long] 同口徑）", asof=pk.date)


_ENTITY_RE = re.compile(r"(?:\bL\.?\s?P\.?(?=\W|$)|\bL\.?L\.?C\b|\bTRUST\b|\bHOLDINGS?\b|\bPARTNERS\b|\bFUND\b|\bFOUNDATION\b|"
                        r"\bCAPITAL\b|\bMANAGEMENT\b|\bINC\b|\bCORP\b|\bLTD\b)", re.I)


def joint_filing_dups(d, dcol):
    """同日、同一句交易描述（含價格）的多筆申報裡，有兩筆股數相同、且其中一筆是持股實體（合夥、公司、信託）或持股超過一成的大股東，
    或兩筆申報人名字幾乎一樣（同一人重複列或拼法不同），就回傳該組，視為可能的聯合申報重複。
    Form 4 常見同一批股票由本人（間接持有）、持股實體（直接持有）、上層控股各報一次，yfinance 每份申報一列，直接加總會重複。
    yfinance 沒有申報編號，直接／間接欄也不準（STZ 2026-11-16 持股實體在 SEC 報直接持有，yfinance 全列間接），無法逐筆配對，
    所以只給區間：上限＝各筆直接加總，下限＝每組只算股數最大的一筆（實際成交至少有這麼多）。
    不同主管同日同價賣同樣股數（例如 GILD 兩位主管每月各賣 3,000 股）不算：名字不像、也不是實體或大股東。"""
    import difflib
    out = []
    if len(d) < 2 or "Text" not in d.columns or "Shares" not in d.columns:
        return out
    key = d[dcol].dt.strftime("%Y-%m-%d") + "|" + d["Text"].fillna("")
    for _, g in d.groupby(key):
        if len(g) < 2:
            continue
        rows = [(float(r["Shares"]), str(r.get("Insider", "") or "").upper(), str(r.get("Position", "") or ""))
                for _, r in g.iterrows() if not pd.isna(r["Shares"])]
        hit = False
        for i in range(len(rows)):
            for j in range(i + 1, len(rows)):
                (s1, n1, p1), (s2, n2, p2) = rows[i], rows[j]
                if s1 != s2:
                    continue
                big = any(_ENTITY_RE.search(n) or "more than 10%" in p for n, p in ((n1, p1), (n2, p2)))
                if big or difflib.SequenceMatcher(None, n1, n2).ratio() >= 0.85:
                    hit = True
        if hit:
            out.append(g)
    return out


def holders_insiders(pk, yt):
    body = ""
    try:
        it = yt.insider_transactions
        if it is not None and len(it):
            it = it.copy()
            dcol = [c for c in it.columns if "Date" in c][0]
            it[dcol] = pd.to_datetime(it[dcol])
            cut = it[dcol].max() - pd.Timedelta(days=365)
            it = it[it[dcol] >= cut]
            txt = it["Text"].fillna("") if "Text" in it.columns else pd.Series([""] * len(it), index=it.index)
            sale = it[txt.str.contains("Sale", case=False)]
            buy = it[txt.str.contains("Purchase", case=False)]

            def tot(d, col):
                return float(d[col].fillna(0).sum()) if col in d.columns and len(d) else 0.0
            body += "近 12 個月（至 {0}）內部人申報：賣出 {1} 筆、合計 {2:,.0f} 股、約 {3:,.1f} 百萬美元；買進 {4} 筆、合計 {5:,.0f} 股、約 {6:,.1f} 百萬美元。\n".format(
                it[dcol].max().date(), len(sale), tot(sale, "Shares"), tot(sale, "Value") / 1e6,
                len(buy), tot(buy, "Shares"), tot(buy, "Value") / 1e6)
            body += "（其餘為贈與、選擇權行使等 {0} 筆。）\n".format(len(it) - len(sale) - len(buy))
            for lab, d in (("賣出", sale), ("買進", buy)):
                grps = joint_filing_dups(d, dcol)
                if not grps:
                    continue
                top = [g.loc[g["Shares"].fillna(0).idxmax()] for g in grps]
                x_sh = sum(tot(g, "Shares") for g in grps) - sum(0.0 if pd.isna(r["Shares"]) else float(r["Shares"]) for r in top)
                x_v = sum(tot(g, "Value") for g in grps) - sum(0.0 if "Value" not in r or pd.isna(r["Value"]) else float(r["Value"]) for r in top)
                desc = "；".join("{0} {1} 筆「{2}」共 {3:,.0f} 股".format(
                    g[dcol].iloc[0].date(), len(g), str(g["Text"].iloc[0]).strip(), tot(g, "Shares")) for g in grps)
                body += ("注意：上面{0}的加總可能含聯合申報重複。{1}。同一天同價、有股數相同的申報，且申報人是持股實體（合夥、公司、信託）、持股超過一成的大股東，或名字幾乎一樣，"
                         "常見是同一批股票由本人、持股實體、上層控股各自申報一次（Form 4 聯合申報或間接持有）。"
                         "資料來源沒有申報編號，直接／間接持有欄也不準，無法逐筆去重；"
                         "每組只算最大一筆時，{0}約 {2:,.0f} 股、{3:,.1f} 百萬美元，實際落在這個數字到上面加總之間。"
                         "引用時寫區間或先查 SEC Form 4，不要只寫加總。\n").format(
                    lab, desc, tot(d, "Shares") - x_sh, (tot(d, "Value") - x_v) / 1e6)
            body += "\n"
            cols = [c for c in ["Insider", "Position", dcol, "Text", "Shares", "Value"] if c in it.columns]
            body += md_table(cols, it.sort_values(dcol, ascending=False).head(12)[cols].astype(str).values.tolist())
        else:
            pk.gap("內部人交易 yfinance 無資料")
    except Exception as e:
        pk.gap("內部人交易取得失敗：{0}".format(str(e)[:80]))
    try:
        mh = yt.major_holders
        if mh is not None and len(mh):
            body += "\n大股東與持股結構：\n" + md_table(["項目", "比例"], [[str(i), "{0:.2%}".format(float(v)) if abs(float(v)) < 5 else str(v)] for i, v in mh["Value"].items()])
        ih = yt.institutional_holders
        if ih is not None and len(ih):
            ih = ih.head(8)
            body += "\n前 8 大機構股東：\n" + md_table(["機構", "占比", "股數"], [[r["Holder"], "{0:.2%}".format(r["pctHeld"]), "{0:,.0f}".format(r["Shares"])] for _, r in ih.iterrows()])
    except Exception as e:
        pk.gap("股東結構取得失敗：{0}".format(str(e)[:80]))
    if body:
        pk.add("routine_holders", "例行檢查：內部人交易與大股東", body, "yfinance", asof=str(dt.date.today()))


# ---------------------------------------------------------------- 價格
def price_section(pk):
    from src.price_store import get_ohlcv
    df = get_ohlcv(pk.t, start="1990-01-01")
    if df.empty:
        pk.gap("價格序列取不到")
        return
    last_d = df.index[-1]
    lc = float(df.iloc[-1]["close"])
    close = df["close"]
    hi_close_d, hi_close = close.idxmax(), float(close.max())
    hi_intra_d, hi_intra = df["high"].idxmax(), float(df["high"].max())
    y = df[df.index > last_d - pd.Timedelta(days=365)]
    wk = close.resample("W-FRI").last().dropna()
    mo = close.resample("ME").last().dropna()

    def ma(s, n):
        return float(s.tail(n).mean()) if len(s) >= n else None

    def rel(v):
        return "—" if v is None else "{0:,.2f}（現價相對 {1:+.1f}%）".format(v, (lc / v - 1) * 100)

    def ret(n):
        return "{0:+.1f}%".format((lc / float(wk.iloc[-n - 1]) - 1) * 100) if len(wk) > n else "—"
    body = (
        "資料為未還原股息的收盤與盤中價（已調拆股），來源 price_store，序列自 {first} 起。\n\n"
        "- 現價（{ld} 收盤）：{lc:,.2f}\n"
        "- 歷史最高收盤（未還原股息）：{hc:,.2f}，日期 {hcd}；現價距該高點 {dh:+.1f}%\n"
        "- 歷史最高盤中價（未還原股息）：{hi:,.2f}，日期 {hid}\n"
        "- 52 週最高盤中／最低盤中：{y_hi:,.2f}（{y_hid}）／{y_lo:,.2f}（{y_lod}）；距 52 週高 {d52:+.1f}%\n"
        "- 週線均線（週五收盤）：10 週 {w10}；30 週 {w30}；40 週 {w40}；52 週 {w52}\n"
        "- 月線均線（月底收盤）：10 個月 {m10}；20 個月 {m20}；40 個月 {m40}\n"
        "- 近 13 週報酬 {r13}；近 26 週報酬 {r26}；近 52 週報酬 {r52}（不含股息）\n"
    ).format(first=df.index[0].date(), ld=last_d.date(), lc=lc, hc=hi_close, hcd=hi_close_d.date(), dh=(lc / hi_close - 1) * 100,
             hi=hi_intra, hid=hi_intra_d.date(), y_hi=y["high"].max(), y_hid=y["high"].idxmax().date(),
             y_lo=y["low"].min(), y_lod=y["low"].idxmin().date(), d52=(lc / y["high"].max() - 1) * 100,
             w10=rel(ma(wk, 10)), w30=rel(ma(wk, 30)), w40=rel(ma(wk, 40)), w52=rel(ma(wk, 52)),
             m10=rel(ma(mo, 10)), m20=rel(ma(mo, 20)), m40=rel(ma(mo, 40)),
             r13=ret(13), r26=ret(26), r52=ret(52))
    dv = df["dividends"]
    ttm_div = float(dv[dv.index > last_d - pd.Timedelta(days=365)].sum())
    body += "- 近 12 個月每股股息合計：{0:.2f}（殖利率 {1:.2f}%）\n".format(ttm_div, ttm_div / lc * 100)
    pk.add("price", "股價位置", body, "price_store（yfinance 未還原股息）", asof=str(last_d.date()))
    m = mo.tail(120)
    mm = [(str(i.date()), round(float(v), 2)) for i, v in m.items()]
    ma10 = [(str(i.date()), round(float(mo.loc[:i].tail(10).mean()), 2)) for i in m.index if len(mo.loc[:i]) >= 10]
    ma20 = [(str(i.date()), round(float(mo.loc[:i].tail(20).mean()), 2)) for i in m.index if len(mo.loc[:i]) >= 20]
    pk.extra["price_chart"] = {"monthly_close": mm, "ma10": ma10, "ma20": ma20, "ath_close": hi_close,
                               "ath_date": str(hi_close_d.date()), "last": lc, "last_date": str(last_d.date())}
    pk.extra["last_price"] = lc
    pk.extra["ttm_div"] = ttm_div


# ---------------------------------------------------------------- 共識
def consensus_section(pk, yt):
    import dd_numbers_extra as nx
    d = dt.datetime.strptime(pk.date, "%Y%m%d")
    lines = []
    src = "yfinance"
    try:
        cr = nx.compute_consensus_revision(ym.dash(pk.t), d)  # Koyfin 快照用儀表板代號
        ls = cr.get("latest_snapshot") or {}
        if ls.get("fy1") is not None:
            lines.append("Koyfin 快照 {0}：FY1 EPS {1}、FY2 EPS {2}、FY3 EPS {3}（美元；快照檔 {4}）".format(
                ls.get("date"), ls.get("fy1"), ls.get("fy2"), ls.get("fy3"), ls.get("file")))
            p90 = cr.get("snapshot_90d_prior") or {}
            if p90.get("fy1") is not None:
                lines.append("約 90 天前快照 {0}：FY1 {1}、FY2 {2}、FY3 {3}".format(p90.get("date"), p90.get("fy1"), p90.get("fy2"), p90.get("fy3")))
            lines.append("快照是否過期：{0}；EPS 口徑說明：{1}".format(cr.get("stale"), cr.get("eps_basis") or cr.get("note") or "快照未標口徑"))
            src = "Koyfin 快照"
            pk.extra["consensus"] = {"fy1": ls.get("fy1"), "fy2": ls.get("fy2"), "fy3": ls.get("fy3"), "date": ls.get("date")}
        else:
            pk.gap("Koyfin 快照沒有此檔，共識 EPS 只有 yfinance")
    except Exception as e:
        pk.gap("共識修正計算失敗：{0}".format(str(e)[:80]))
    try:
        ee = yt.earnings_estimate
        re_ = yt.revenue_estimate
        lines.append("\nyfinance 共識（對照用）：")
        lines.append(md_table(["期間", "EPS 平均（股價幣別）", "EPS 分析師數", "營收平均（百萬，報表幣別）", "營收分析師數", "營收年增（共識）"],
                              [[i, "{0:.2f}".format(ee.loc[i, "avg"]), int(ee.loc[i, "numberOfAnalysts"]),
                                fmt_m(re_.loc[i, "avg"]), int(re_.loc[i, "numberOfAnalysts"]),
                                "{0:+.1%}".format(re_.loc[i, "growth"]) if pd.notna(re_.loc[i, "growth"]) else "—"]
                               for i in ee.index if i in re_.index and i in ("0y", "+1y")]))
        lines.append("（0y＝本會計年度、+1y＝下一會計年度；yfinance 沒有 FY3 營收共識。）")
    except Exception as e:
        pk.gap("yfinance 共識取得失敗：{0}".format(str(e)[:80]))
    pk.add("consensus", "共識 EPS 與營收（FY1～FY3）", "\n".join(lines), src, asof=pk.date)
    try:
        cs = nx.compute_capital_structure(pk.t, d)
        fin_c, quote_c = cs.get("currency"), cs.get("price_currency")
        if cs.get("fx_mismatch"):
            import multiples as mp
            rt, rd = mp.fx_rate(fin_c, quote_c, d, "end")
            conv = {k: (cs[k] * rt if cs.get(k) is not None else None) for k in ("total_debt_m", "cash_m", "net_debt_m")}
            ev = cs["market_cap_m"] + conv["net_debt_m"] if cs.get("market_cap_m") is not None and conv["net_debt_m"] is not None else None
            body = ("報表幣別 {0}、股價幣別 {1}，下列金額已全部換成 {1}（現匯 1 {0}＝{2:.5f} {1}，{3}）。"
                    "市值 {4:,.0f} 百萬 {1}、總債務 {5:,.0f} 百萬 {1}、現金 {6:,.0f} 百萬 {1}、淨負債 {7:,.0f} 百萬 {1}、企業價值 {8} 百萬 {1}；"
                    "稀釋股數約 {9:,.1f} 百萬（{10}，與股價同一單位口徑）。報表幣別原值：總債務 {11:,.0f}、現金 {12:,.0f}、淨負債 {13:,.0f} 百萬 {0}。").format(
                fin_c, quote_c, rt, rd, cs["market_cap_m"], conv["total_debt_m"], conv["cash_m"], conv["net_debt_m"],
                "{0:,.0f}".format(ev) if ev is not None else "—", cs["shares_diluted_m"] or 0, cs.get("shares_basis"),
                cs["total_debt_m"], cs["cash_m"], cs["net_debt_m"])
        else:
            nz = lambda k: cs.get(k)
            f0 = lambda x: "{0:,.0f}".format(x) if x is not None else "—"
            body = "市值 {0} 百萬、總債務 {1} 百萬、現金 {2} 百萬、淨負債 {3} 百萬、企業價值 {4} 百萬；稀釋股數約 {5:,.1f} 百萬（{6}）。".format(
                f0(cs.get("market_cap_m")), f0(cs.get("total_debt_m")), f0(cs.get("cash_m")), f0(cs.get("net_debt_m")), f0(cs.get("ev_m")),
                cs.get("shares_diluted_m") or 0, cs.get("shares_basis"))
        pk.add("capital", "市值、淨負債、企業價值", body, "yfinance", asof=cs.get("as_of", ""))
    except Exception as e:
        pk.gap("市值與淨負債計算失敗：{0}".format(str(e)[:80]))
    try:
        import yfinance as yf
        import multiples as mp
        fc, qc = mp.currencies(yf.Ticker(pk.t))
        if fc and qc and fc != qc:  # 跨幣別（ADR）：nx 版沒換算，改用 multiples.py 的換算版
            mu = mp.build(pk.t)
            parts, miss = [], []
            for k, lab in [("pe", "trailing 本益比"), ("ps", "trailing 市銷率"), ("evs", "EV／營收")]:
                st_, now_ = mu["stats"].get(k), (mu.get("now") or {}).get(k)
                if st_:
                    parts.append("{0}：現值 {1}、年度取樣高 {2:.2f}、低 {3:.2f}、中位 {4:.2f}（{5} 個年度點；已換成 {6}）".format(
                        lab, "{0:.2f}".format(now_) if now_ is not None else "—（過去十二個月算不出）", st_["max"], st_["min"], st_["med"], st_["n"], qc))
                else:
                    miss.append(lab)
            fbn = sorted({n for y in mu.get("years", []) for n in y.get("notes", []) if n.startswith("Yahoo 沒有稀釋")})
            if parts:
                pk.add("val_hist", "估值歷史（年度點，trailing 口徑，已換成股價幣別）", "\n".join("- " + x for x in parts + fbn), "yfinance＋匯率自算", asof=pk.date)
            if miss:
                pk.gap("估值歷史缺{0}：Yahoo 年度財報算不出年度點（營收、股數、EPS 或匯率缺）".format("、".join(miss)))
            nw = mu.get("now") or {}
            if parts and nw.get("pe") is None:
                pk.gap("估值歷史現值（過去十二個月）不完整：{0}".format(nw.get("error") or "、".join(nw.get("notes") or []) or "Yahoo 單季財報缺"))
            return
        vh = nx.compute_valuation_history(pk.t, d)
        tr = vh.get("trailing", {})
        parts, miss = [], []
        for k, lab in [("pe", "trailing 本益比"), ("ps", "trailing 市銷率"), ("ev_s", "EV/營收")]:
            v = tr.get(k)
            if v and not v.get("high"):  # 歐股等 Yahoo 年報缺欄位時沒有年度點：寫明缺什麼，不當成計算失敗
                miss.append(lab)
            elif v:
                parts.append("{0}：現值 {1}、年度取樣高 {2}（{3}）、低 {4}（{5}）、現值在 {6} 個年度點中的分位 {7}%".format(
                    lab, v["current"], v["high"]["value"], v["high"]["date"], v["low"]["value"], v["low"]["date"], v["n_points"], v["current_percentile_within_annual_points"]))
        if parts:
            pk.add("val_hist", "估值歷史（只有 4 到 5 個年度點，trailing 口徑）", "\n".join("- " + x for x in parts + ([vh["note"]] if vh.get("note") else [])),
                   "yfinance 自算", asof=pk.date)
        if miss:
            pk.gap("估值歷史缺{0}：Yahoo 年度財報算不出年度點（營收、股數或 EPS 缺；{1}）".format("、".join(miss), vh.get("note") or "無其他說明"))
    except Exception as e:
        pk.gap("估值歷史計算失敗：{0}".format(str(e)[:80]))


# ---------------------------------------------------------------- 上一份 DD
def prior_close(t, d):
    """上一份報告日（d，YYYY-MM-DD）當天或之前最近一個交易日的收盤（price_store 未還原股息）；取不到回傳 None。"""
    if not d:
        return None
    try:
        from src.price_store import get_ohlcv
        df = get_ohlcv(ym.yahoo(t), start=str(pd.Timestamp(str(d)[:10]) - pd.Timedelta(days=20))[:10])
        s = df["close"].dropna()
        s = s[s.index <= pd.Timestamp(str(d)[:10])]
    except Exception:
        return None
    if s.empty:
        return None
    return {"date": str(s.index[-1].date()), "close": round(float(s.iloc[-1]), 2)}


def prior_dd5(pk):
    """上一份精簡版：站上有 docs/stock-dash/research/{T}_{日期}.html、日期早於這次，而且 ~/dd5-pilot/runs/{T}_{日期}/machine.json 在。
    回傳 (日期 YYYYMMDD, machine dict, 檔名)；沒有回傳 None。2026-12-12 加：之前只找 docs/dd 舊流程，精簡版重寫時都寫成「沒有上一份 DD」。"""
    t = ym.dash(pk.t)
    for f in sorted(glob.glob(str(REPO / "docs/stock-dash/research/{0}_*.html".format(t))), reverse=True):
        m = re.search(r"_(\d{8})\.html$", f)
        if not m or m.group(1) >= pk.date:
            continue
        mp = PILOT / "runs" / "{0}_{1}".format(t, m.group(1)) / "machine.json"
        try:
            return m.group(1), json.loads(mp.read_text(encoding="utf-8")), Path(f).name
        except Exception:
            continue
    return None


def prior_section_dd5(pk, d, mj, fname):
    date = "{0}-{1}-{2}".format(d[:4], d[4:6], d[6:])
    lines = ["- 日期：" + date]
    for k, name in (("one_liner", "一句話結論"), ("business_direction", "生意方向"), ("price_implies", "現價預設了什麼")):
        if mj.get(k) not in (None, ""):
            lines.append("- {0}：{1}".format(name, mj[k]))
    if str(mj.get("avoid")).lower() == "true":
        lines.append("- 迴避：" + str(mj.get("avoid_reason", "")))
    cr = mj.get("capital_return") or {}
    if cr.get("trend"):
        lines.append("- 資本報酬趨勢：{0}（{1}）".format(cr["trend"], str(cr.get("evidence", ""))[:200]))
    mo = mj.get("moat") or {}
    if mo.get("width"):
        lines.append("- 護城河初判：{0}，強度{1}，趨勢{2}".format(mo.get("width"), mo.get("strength", ""), mo.get("trend", "")))
    for c in (mj.get("earnings_cases") or [])[:3]:
        lines.append("- 獲利{0}檔：每股 {1}（年度結束 {2}）{3}".format(c.get("label", ""), c.get("eps", ""), c.get("fiscal_year_end", ""),
                                                          "：" + str(c.get("scenario") or c.get("what") or "")[:160] if (c.get("scenario") or c.get("what")) else ""))
    for tr in (mj.get("tracking") or [])[:6]:
        lines.append("- 追蹤：{0}｜偏樂觀 {1}｜警訊 {2}".format(tr.get("metric", ""), tr.get("bull_if", ""), tr.get("warn_if", "")))
    for x in (mj.get("change_my_mind") or [])[:5]:
        lines.append("- 會翻面的事：" + str(x))
    pc = prior_close(pk.t, date)
    if pc:
        lines.append("- 上一份報告日收盤價：{0:,.2f}（{1} 收盤，price_store 未還原股息；跟上一份比的股價起點用這個）".format(pc["close"], pc["date"]))
        pk.extra["prior_close"] = pc
    else:
        pk.gap("上一份報告日收盤價取不到（price_store 沒有 {0} 當天或之前的收盤）".format(date))
    pk.add("prior", "上一份 DD 的結論（站上精簡版 {0}）".format(fname), "\n".join(lines), "dd5 machine.json", asof=date)
    pk.extra["prior_file"] = fname
    pk.extra["prior_meta"] = {"kind": "dd5", "date": date, "business_direction": mj.get("business_direction"),
                              "one_liner": mj.get("one_liner")}


def prior_section(pk):
    import dd_sections
    p5 = prior_dd5(pk)
    if p5:
        prior_section_dd5(pk, *p5)
        return
    files = sorted(glob.glob(str(REPO / "docs/dd/DD_{0}_*.html".format(ym.dash(pk.t)))))
    files = [f for f in files if re.search(r"_(\d{8})\.html$", f)]
    if not files:
        pk.gap("沒有上一份 DD")
        return
    f = files[-1]
    m = dd_sections.dd_meta_json(Path(f).read_text(encoding="utf-8")) or {}
    lab = {"date": "日期", "price_at_dd": "當時股價", "dca_verdict": "裁決", "dca_role": "角色", "oneliner": "一句話結論",
           "rearm_trigger": "重新加碼觸發條件", "bull_5y_price": "樂觀情境五年價", "bear_5y_price": "悲觀情境五年價",
           "p_bull_pct": "樂觀機率%", "p_bear_pct": "悲觀機率%", "irr_base_pct": "基準年化報酬%", "ev5y_pct": "五年期望報酬%",
           "upside_mid_pct": "中期上檔%", "fpe_fy2": "FY2 前瞻本益比", "base_eps_path": "基準 EPS 路徑", "eps_basis": "EPS 口徑",
           "cycle_position": "循環位置", "cycle_verdict": "循環判斷", "kill_metrics": "否證指標", "catalysts": "催化劑",
           "archetype": "類型", "trap_label": "陷阱標籤"}
    lines = []
    for k, name in lab.items():
        v = m.get(k)
        if v in (None, ""):
            continue
        if k in ("kill_metrics", "catalysts"):
            v = "；".join(" / ".join(str(x) for x in (i.values() if isinstance(i, dict) else [i]) if x is not None)[:220] for i in v[:6])
        elif isinstance(v, (dict, list)):
            v = json.dumps(v, ensure_ascii=False)
        lines.append("- {0}：{1}".format(name, v))
    pc = prior_close(pk.t, m.get("date"))  # 跟上一份比的起點價：上一份報告日（或之前最近一個交易日）收盤，不用上一份記載的價格
    if pc:
        lines.append("- 上一份報告日收盤價：{0:,.2f}（{1} 收盤，price_store 未還原股息；跟上一份比的股價起點用這個，不用上面的「當時股價」）".format(pc["close"], pc["date"]))
        pk.extra["prior_close"] = pc
    elif m.get("date"):
        pk.gap("上一份報告日收盤價取不到（price_store 沒有 {0} 當天或之前的收盤）".format(m.get("date")))
    pk.add("prior", "上一份 DD 的結論（現行站上版 {0}，舊流程產出）".format(Path(f).name), "\n".join(lines),
           "docs/dd dd-meta", asof=str(m.get("date", "")))
    pk.extra["prior_file"] = f
    pk.extra["prior_meta"] = {k: m.get(k) for k in lab}



def prior_kpis_section(pk):
    """上一份 dd5 稿的營運數字（machine.json 的 kpis）放進資料包，讓八季小表逐季累積，舊的不回補。
    來源順序：~/dd5-pilot/runs/{T}_{日期}/machine.json（日期 ≤ 備料日、有 kpis 的最新一份）→ 站上索引 docs/stock-dash/research/index.json 的 kpis。"""
    t = ym.dash(pk.t)
    kp, src, asof = None, "", ""
    for rd in sorted(glob.glob(str(PILOT / "runs" / "{0}_*".format(t))), reverse=True):
        m = re.search(r"_(\d{8})$", rd)
        if not m or m.group(1) > pk.date:
            continue
        try:
            mj = json.loads((Path(rd) / "machine.json").read_text(encoding="utf-8"))
        except Exception:
            continue
        if mj.get("kpis"):
            kp, src, asof = mj["kpis"], "dd5 run " + Path(rd).name, m.group(1)
            break
    if not kp:
        try:
            ent = json.loads((REPO / "docs/stock-dash/research/index.json").read_text(encoding="utf-8")).get(t) or {}
            if ent.get("kpis"):
                kp, src, asof = ent["kpis"], "stock-dash research index", str(ent.get("date", "")).replace("-", "")
        except Exception:
            pass
    if not kp:
        return
    pk.extra["prior_kpis"] = kp
    pk.add("prior_kpis", "上一份報告的營運數字（machine.json kpis，{0}）：本次在這個基礎上加新一季，舊季度原樣保留、不回補".format(src),
           json.dumps(kp, ensure_ascii=False, indent=1), src, asof=asof)


def consensus_refresh(pk, yt):
    """Koyfin 快照日早於最新財報日（pr_date）時，用 yfinance 財報後的新值覆蓋同一個財年的共識 EPS。
    年度對齊：yfinance 的 0y／+1y 對到快照的哪一年先判斷——
      - 年報剛發（最新年度財報的年度結束日在 pr_date 前 75 天內）：財年往後滾一年，0y＝快照 FY2、+1y＝快照 FY3；
      - 其他（季報）：0y＝快照 FY1、+1y＝快照 FY2。
    再用數字接近程度驗證（新值要離對到的那一年比較近），對不上就不覆蓋、只記缺口。台股或 yfinance 沒有值時維持原樣。"""
    ends = []
    cons = pk.extra.get("consensus")
    pr = pk.extra.get("pr_date")
    if not cons or not pr or not cons.get("date") or str(cons["date"])[:10] >= str(pr)[:10]:
        return
    try:
        ee = yt.earnings_estimate
        y0, y1 = float(ee.loc["0y", "avg"]), float(ee.loc["+1y", "avg"])
        if pd.isna(y0) or pd.isna(y1):
            return
    except Exception:
        return
    shift = 0
    try:  # 最近一個已結束的會計年度結束日：取 info 的 lastFiscalYearEnd 與年度損益表最新欄的較晚者（年報還沒申報時損益表落後一年）
        ends = []
        lfy = (yt.info or {}).get("lastFiscalYearEnd")
        if lfy:
            ends.append(dt.datetime.utcfromtimestamp(lfy).date())
        ends.append(pd.Timestamp(yt.income_stmt.columns[0]).date())
    except Exception:
        pass
    try:
        prd = dt.date.fromisoformat(str(pr)[:10])
        ye = max(e for e in ends if e <= prd)
        if (prd - ye).days <= 75:
            shift = 1
    except Exception:
        pass
    f = [cons.get("fy1"), cons.get("fy2"), cons.get("fy3")]
    if f[shift] in (None, 0) or f[shift + 1] in (None, 0):
        pk.gap("共識沒有覆蓋：快照的 FY{0}／FY{1} 缺值，無法對齊 yfinance 年度".format(shift + 1, shift + 2))
        return
    d_ok = abs(y0 / f[shift] - 1) <= abs(y0 / f[1 - shift] - 1) if f[1 - shift] not in (None, 0) and abs(f[0] / f[1] - 1) > 0.05 else True
    if not d_ok:
        pk.gap("共識沒有覆蓋：yfinance 0y={0} 離快照 FY{1} 較近，與依財報日判斷的對齊（FY{2}）不一致".format(y0, 2 - shift, shift + 1))
        return
    old = {"fy1": f[0], "fy2": f[1], "fy3": f[2]}
    keys = ["fy1", "fy2", "fy3"]
    new_vals = {keys[shift]: round(y0, 2), keys[shift + 1]: round(y1, 2)}
    cons.update(new_vals)
    cons["refreshed"] = {"source": "yfinance earnings_estimate", "date": pk.date, "snapshot_date": cons["date"], "pr_date": pr,
                         "old": {k: old[k] for k in new_vals}, "new": new_vals}
    note = "；".join("{0} {1}→{2}".format(k.upper(), old[k], v) for k, v in new_vals.items())
    cons["override_note"] = "FY 數字已用 yfinance 財報後共識覆蓋（{0}）".format(note)
    txt = ("\n\n**財報後覆蓋**：Koyfin 快照日 {0} 早於最新財報日 {1}，下列財年的共識 EPS 改用 yfinance 財報後的新值（{2} 取得）：{3}。"
           "年度對齊：yfinance 0y＝快照 FY{4}、+1y＝快照 FY{5}。{6}正文與估值一律用覆蓋後的數字（見上面 yfinance 表）；Koyfin 原值只供對照。").format(
        cons["date"], pr, pk.date, note, shift + 1, shift + 2,
        "FY1 沒有新值，維持快照（該年度已結束、實際值待年報）。" if shift else "")
    for i, (tg, ttl, body) in enumerate(pk.sections):
        if tg == "consensus":
            pk.sections[i] = (tg, ttl, body + txt)
    pk.extra["consensus"] = cons


# ---------------------------------------------------------------- 管理層指引紀錄
GUIDE_RE = re.compile(r"(outlook|guidance|guide\b|expects?\b|expected to|forecast|anticipat|we project|target range)", re.I)
HEAD_RE = re.compile(r"^\W*(?:(?:business|financial|fiscal[^\n]{0,20}|q[1-4][^\n]{0,20}|full[- ]year|first|second|third|fourth)\s+)*(?:outlook|guidance)\b[^\n]{0,80}$", re.I)


def fetch_pr_text(ctx, cik, r, accept=None):
    from primary_common import html_to_text
    accn = r["accessionNumber"].replace("-", "")
    base = "https://www.sec.gov/Archives/edgar/data/{0}/{1}/".format(int(cik), accn)
    idx = ctx.http_sec.get(base + "index.json", timeout=30).json()
    items = [(i["name"], int(i.get("size") or 0)) for i in idx["directory"]["item"]]
    htm = [(n, z) for n, z in items if n.lower().endswith((".htm", ".html")) and not re.match(r"R\d+\.htm", n, re.I)
           and "index" not in n.lower() and n != r["primaryDocument"]]
    first = [n for n, z in htm if re.search(r"press|release|earn", n, re.I)]
    second = [n for n, z in htm if re.search(r"99|pr", n, re.I) and n not in first]
    rest = [n for n, z in sorted(htm, key=lambda x: -x[1]) if n not in first and n not in second]
    cands = (first + second + rest) or [r["primaryDocument"]]
    last = None
    for n in cands[:5]:
        txt = html_to_text(ctx.http_sec.get(base + n, timeout=60).text)
        last = (txt, base + n)
        if accept is None or accept(txt):
            return last
    return last if accept is None else (None, None)


EARN_FALLBACK_DAYS = 120  # 最新 Item 2.02 比這舊，改找 Item 8.01／7.01（附 9.01）的財報稿：URBN 2017 起財報 8-K 報在 8.01
STALE_PR_DAYS = 200  # 財報新聞稿比報告日早超過這麼多天，視為取錯（舊稿）


def is_earnings_release(t):
    """8.01／7.01 附件是不是季度或年度財報稿：開頭提到季度或年度與 results／reports，內文有淨利或每股盈餘。
    URBN 一月的假期銷售稿只有營收，不會過。"""
    head = t[:4000]
    return (len(t) > 5000
            and bool(re.search(r"\b(first|second|third|fourth) quarter|\bQ[1-4]\b|full[- ]year|fiscal (year|20\d\d)", head, re.I))
            and bool(re.search(r"results|reports?\b|announce", head, re.I))
            and bool(re.search(r"net (income|earnings|loss)|per diluted share|earnings per (diluted )?share", t, re.I)))


def earnings_rows(rows, dmax):
    """財報 8-K 候選，新到舊，回傳 [(row, 要不要看內容)]。
    Item 2.02 的照舊直接用；最新一份 2.02 比報告日早超過 EARN_FALLBACK_DAYS（或沒有）時，
    另把之後的 8.01／7.01（附 9.01）8-K 列進來，抓下來用 is_earnings_release 判斷。"""
    strict = [r for r in rows if r["form"] in ("8-K", "6-K") and "2.02" in (r["items"] or "") and r["filingDate"] <= dmax]
    strict.sort(key=lambda r: r["filingDate"], reverse=True)
    newest = strict[0]["filingDate"] if strict else "0000-00-00"
    lim = (dt.date.fromisoformat(dmax) - dt.timedelta(days=EARN_FALLBACK_DAYS)).isoformat()
    alt = []
    if newest < lim:
        for r in rows:
            its = {x.strip() for x in (r["items"] or "").split(",")}
            if r["form"] == "8-K" and newest < r["filingDate"] <= dmax and its & {"8.01", "7.01"} and "9.01" in its:
                alt.append(r)
    out = [(r, False) for r in strict] + [(r, True) for r in alt]
    out.sort(key=lambda x: x[0]["filingDate"], reverse=True)
    return out


def outlook_excerpt(txt, limit=1500):
    """只擷取原文，不判讀。優先找「Outlook／Guidance」標題後的段落；找不到就挑含 expects 且有金額或百分比的連續行。"""
    lines = [l.strip() for l in txt.split("\n") if l.strip()]
    start = None
    for i, l in enumerate(lines):
        if len(l) < 100 and HEAD_RE.match(l):
            start = i
            break
    if start is None:
        for i, l in enumerate(lines):
            if re.search(r"\boutlook\b.{0,40}\b(is|for)\b|\bexpects?\b.{0,80}\b(revenue|sales|EPS|earnings)|guidance (is|for)", l, re.I) and re.search(r"\d", l):
                start = i
                break
    if start is None:
        best, bi = 0, None
        for i, l in enumerate(lines):
            if GUIDE_RE.search(l) and re.search(r"[$%]|\d", l) and not re.search(r"forward-looking|safe harbor|private securities", l, re.I):
                sc = 3 * len(re.findall(r"outlook|guidance", l, re.I)) + len(GUIDE_RE.findall(l)) + (2 if re.search(r"(revenue|sales|EPS|earnings per share|margin)", l, re.I) else 0)
                if re.search(r"\breported\b|\bannounced\b", l, re.I) and not re.search(r"outlook|guidance", l, re.I):
                    sc -= 3
                if sc > best:
                    best, bi = sc, i
        start = bi
    if start is None:
        return None
    if not HEAD_RE.match(lines[start]):
        start = max(0, start - 1)
    out, n = [], 0
    for l in lines[start:start + 40]:
        if re.search(r"forward-looking statements|safe harbor", l, re.I) and n > 200:
            break
        out.append(l)
        n += len(l)
        if n >= limit:
            break
    t = "\n".join(out)
    return t[:limit] + ("…" if len(t) > limit else "")


def guidance_history(pk, ctx, cik, rows, yt, quarters=8):
    d = pk.date
    dmax = dt.datetime.strptime(d, "%Y%m%d").date().isoformat()
    # 8-K 看 Item 2.02（2.02 太舊時加 8.01／7.01，見 earnings_rows）；外國發行人時期的 6-K 沒有項目編號，抓下來用內容判斷是不是財報稿
    chk = {r["accessionNumber"] for r, c in earnings_rows(rows, dmax) if c}
    prs = [r for r in rows if r["filingDate"] <= dmax and ((r["form"] == "8-K" and "2.02" in (r["items"] or "")) or r["form"] == "6-K"
                                                         or r["accessionNumber"] in chk)]
    prs.sort(key=lambda r: r["filingDate"], reverse=True)
    prs = prs[:quarters + 6 + (quarters if chk else 0)]
    try:
        qi, ai = yt.quarterly_income_stmt, yt.income_stmt
    except Exception:
        qi = ai = None

    def act(df, col):
        def g(k):
            try:
                v = df.loc[k, col]
                return None if pd.isna(v) else float(v)
            except Exception:
                return None
        rev, gp, eps = g("Total Revenue"), g("Gross Profit"), g("Diluted EPS")
        return "營收 {0}、毛利率 {1}、稀釋 EPS {2}".format(
            "{0:,.0f} 百萬".format(rev / 1e6) if rev else "—", "{0:.1f}%".format(gp / rev * 100) if gp and rev else "—",
            "{0:.2f}".format(eps) if eps is not None else "—")
    got, body = 0, []
    n_done = 0
    prev, stale = dmax, None  # 逐份往前，跟上一份（第一份跟報告日）差超過 STALE_PR_DAYS 就停：之後都是過舊的稿
    for r in prs:
        if n_done >= quarters:
            break
        if (dt.date.fromisoformat(prev) - dt.date.fromisoformat(r["filingDate"])).days > STALE_PR_DAYS:
            stale = r["filingDate"]
            break
        fd = pd.Timestamp(r["filingDate"])
        try:
            if r["accessionNumber"] in chk:
                txt, url = fetch_pr_text(ctx, cik, r, accept=is_earnings_release)
                if txt is None:
                    continue
            elif r["form"] == "6-K":
                txt, url = fetch_pr_text(ctx, cik, r, accept=lambda t: len(t) > 5000 and bool(re.search(r"(first|second|third|fourth) quarter|full[- ]year|fiscal year", t[:3000], re.I))
                                         and bool(re.search(r"results|reports", t[:3000], re.I)) and "INDEX TO CONDENSED" not in t[:600])
                if txt is None:
                    continue
            else:
                txt, url = fetch_pr_text(ctx, cik, r)
            n_done += 1
            prev = r["filingDate"]
            ex = outlook_excerpt(txt)
        except Exception as e:
            body.append("### {0} 財報新聞稿\n\n（抓取失敗：{1}）\n".format(r["filingDate"], str(e)[:60]))
            continue
        nq = nyr = "—（yfinance 沒有）"
        if qi is not None and len(qi.columns):
            later = [c for c in qi.columns if c > fd]
            if later:
                nq = "{0} 季（季末 {1}）：".format("下一", min(later).date()) + act(qi, min(later))
        if ai is not None and len(ai.columns):
            later = [c for c in ai.columns if c > fd - pd.Timedelta(days=45)]
            if later:
                nyr = "會計年度（年底 {0}）：".format(min(later).date()) + act(ai, min(later))
        if ex:
            got += 1
        body.append("### {0} 財報新聞稿的展望段落原文（{1}）\n\n{2}\n\n- 之後實際，下一季：{3}\n- 之後實際，該年度：{4}\n".format(
            r["filingDate"], url, ex or "（找不到展望或指引段落）", nq, nyr))
    eh = ""
    try:
        h = yt.earnings_history
        if h is not None and len(h):
            eh = "\n### 共識對實際（yfinance earnings_history，每股盈餘）\n\n" + md_table(
                ["季度", "共識 EPS", "實際 EPS", "差距%"],
                [[str(i.date()) if hasattr(i, "date") else str(i), "{0:.2f}".format(r["epsEstimate"]) if pd.notna(r.get("epsEstimate")) else "—",
                  "{0:.2f}".format(r["epsActual"]) if pd.notna(r.get("epsActual")) else "—",
                  "{0:+.1f}".format(r["surprisePercent"] * 100) if pd.notna(r.get("surprisePercent")) and abs(r["surprisePercent"]) < 5 else (str(r.get("surprisePercent")))]
                 for i, r in h.iterrows()])
    except Exception as e:
        pk.gap("earnings_history 取得失敗：{0}".format(str(e)[:60]))
    prs = prs[:max(n_done, 1)] if n_done else prs[:0]
    head = ("過去 {0} 季財報新聞稿（EDGAR 8-K／6-K 附件）裡的展望段落原文，每季截到約 1,500 字元；下面的「實際」來自 yfinance，"
            "季報只回約 6 季，較舊的季度沒有，可以直接讀下一季新聞稿的實際數。程式只擷取原文與實際數，沒有判讀指引數字。\n").format(n_done)
    pk.add("guidance_history", "管理層指引紀錄（近 {0} 季展望原文與之後的實際）".format(n_done), head + "\n" + "\n".join(body) + eh,
           "SEC EDGAR 8-K 附件 99.1＋yfinance", asof=pk.date)
    pk.extra["guidance_quarters_with_text"] = got
    pk.extra["guidance_quarters_total"] = n_done
    if stale:
        pk.gap("指引紀錄：{0} 的新聞稿距下一份（或報告日）超過 {1} 天，視為過舊，該份及更早的都沒放".format(stale, STALE_PR_DAYS))
    if n_done < quarters:
        pk.gap("指引紀錄：只找到 {0} 份財報新聞稿（要求 {1} 份）".format(n_done, quarters))
    if got < n_done:
        pk.gap("指引紀錄：{0} 份新聞稿中只有 {1} 份找得到展望段落".format(n_done, got))


# ---------------------------------------------------------------- EDGAR
NEWS_PER, NEWS_TOTAL = 6000, 30000


def news_section(pk, ctx, cik, rows, d, pr_rows):
    """財報後公司公告：最新一次財報 8-K（Item 2.02）申報日前 7 天到今天的所有 8-K／6-K，含本文 Item 敘述與附件 99.x。新到舊。"""
    from primary_common import html_to_text
    if pr_rows:
        anchor = pr_rows[0]["filingDate"]
        start = (dt.datetime.strptime(anchor, "%Y-%m-%d").date() - dt.timedelta(days=7)).isoformat()
        pr_acc = pr_rows[0]["accessionNumber"]
    else:  # 外國發行人 6-K 沒有 Item 編號，找不到「最新一次財報申報日」：改取備料日前 45 天內
        anchor = None
        start = (d - dt.timedelta(days=45)).isoformat()
        pr_acc = None
    cand = [r for r in rows if r["form"] in ("8-K", "6-K") and start <= r["filingDate"] <= d.isoformat()]
    cand.sort(key=lambda r: (r["filingDate"], r["accessionNumber"]), reverse=True)
    blocks, errs = [], 0
    for r in cand:
        items = (r["items"] or "").strip()
        its = [x.strip() for x in items.split(",") if x.strip()]
        if r["accessionNumber"] == pr_acc and (set(its) <= {"2.02", "9.01"} or "2.02" not in its):
            continue  # 財報新聞稿本身已放在 [p:pr]（起點是 8.01／7.01 財報稿時整份跳過）
        accn = r["accessionNumber"].replace("-", "")
        base = "https://www.sec.gov/Archives/edgar/data/{0}/{1}/".format(int(cik), accn)
        try:
            idx = ctx.http_sec.get(base + "index.json", timeout=30).json()
            files = [i["name"] for i in idx["directory"]["item"]]
            main = r["primaryDocument"]
            mt = html_to_text(ctx.http_sec.get(base + main, timeout=60).text) if main else ""
            m = re.search(r"(?im)^\s*item\s+\d\.\d\d", mt)
            if m:
                mt = mt[m.start():]
            if r["form"] == "8-K":
                mt = re.split(r"(?im)^\s*signatures?\s*$", mt)[0].strip()
            others = [n for n in files if n.lower().endswith((".htm", ".html")) and n != main and not re.match(r"R\d+\.htm", n, re.I) and "index" not in n.lower()]
            ex = [n for n in others if re.search(r"99|ex|press|release", n, re.I)] or others if r["form"] == "8-K" else others
            et = ""
            for n in ex[:3]:
                t = html_to_text(ctx.http_sec.get(base + n, timeout=60).text).strip()
                t = re.sub(r"\A(?:(?:EX-[\d.]+|\d{1,2}|[\w.\-]+\.html?|Document)\s*\n)+", "", t).strip()
                if len(t) > 200:
                    et += ("\n\n" if et else "") + t
            if r["form"] == "6-K":  # 6-K 本文只是封面，內容在附件；沒有附件才用封面之後的文字
                ls_ = mt.split("\n")
                di = [i for i, l in enumerate(ls_) if re.match(r"(?i)\s*date\s*:", l)]
                k = max([i for i, l in enumerate(ls_) if "101(b)(7)" in l] or [-1])
                if di:  # 封面→簽名頁（Date: 之後兩行是簽署人與職稱）→ 公告內容
                    mt = "\n".join(ls_[di[0] + 3:]).strip()
                elif k >= 0:
                    mt = "\n".join(ls_[k + 1:]).strip()
            body = mt
            if et:
                body = (body + "\n\n【附件新聞稿】\n" + et) if body else et
            elif not body:
                body = mt
            body = body.strip()
            if not body:
                continue
            first = next((l.strip() for l in (mt if r["form"] == "6-K" else (et or mt)).split("\n") if len(l.strip()) > 12 and not re.match(r"(?i)item\s+\d|.*\.htm$|exhibit", l.strip())), "")
            title = re.sub(r"\s+", " ", first)[:60]
            head = "### {0}｜{1}｜{2}".format(r["filingDate"], ("Item " + "、".join(its)) if its else r["form"] + "（無 Item，外國發行人）", title)
            blocks.append((r["filingDate"], head, clip(body, NEWS_PER, "公告 " + r["filingDate"]), len(body)))
        except Exception as e:
            errs += 1
            pk.gap("財報後公告抓取失敗 {0} {1}：{2}".format(r["form"], r["filingDate"], str(e)[:60]))
    if not blocks:
        if cand and errs == len(cand):
            pk.gap("財報後公司公告全部抓取失敗")
        return
    out, used, dropped = [], 0, 0
    for _, head, body, _n in blocks:
        if used + len(body) + len(head) > NEWS_TOTAL and out:
            dropped += 1
            continue
        out.append(head + "\n\n" + body)
        used += len(body) + len(head)
    note = ("（涵蓋 {0} 至 {1} 的 8-K／6-K，最新一次財報申報日 {2} 前 7 天起；新到舊。財報新聞稿本身見 [p:pr]。）".format(start, d.isoformat(), anchor) if anchor else
            "（涵蓋 {0} 至 {1} 的 6-K：外國發行人沒有 Item 2.02 可定位最新財報，改取備料日前 45 天；新到舊。）".format(start, d.isoformat()))
    if dropped:
        note += "\n（超過總長上限，較舊的 {0} 則未放入。）".format(dropped)
    pk.add("news", "財報後公司公告（8-K／6-K，最新一次財報申報日前 7 天起）", note + "\n\n" + "\n\n".join(out), "SEC EDGAR 8-K／6-K",
           "https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={0}&type=&dateb=&owner=include&count=40".format(int(cik)), d.isoformat())
    pk.extra["news_count"] = len(out)


def edgar(pk):
    import primary_docs as pdocs
    import primary_us as us
    from primary_common import html_to_text
    if ym.dash(pk.t) != pk.t:  # 對照表裡的海外代號：查 CIK 會去掉後綴，MC.PA 對到 Moelis、SU.PA 對到 Suncor
        pk.gap("海外上市（{0}），不抓 EDGAR 年報與新聞稿".format(pk.t))
        return
    d = dt.datetime.strptime(pk.date, "%Y%m%d").date()
    ctx = pdocs._make_ctx(pk.t, "us", pk.t, "", d, PILOT / "runs" / "_tmp")
    cik, sub = us.fetch_submissions(ctx)
    rows = list(us._recent_rows(sub))
    ers = earnings_rows(rows, d.isoformat())
    stale_lim = (d - dt.timedelta(days=STALE_PR_DAYS)).isoformat()
    pr_done, used, stale, n_strict, n_chk = False, None, None, 0, 0
    for r, chk in ers:
        if n_strict >= 2 or n_chk >= 6:
            break
        if r["filingDate"] < stale_lim:  # 比報告日早超過 STALE_PR_DAYS：舊稿，不放
            stale = r["filingDate"]
            break
        accn = r["accessionNumber"].replace("-", "")
        base = "https://www.sec.gov/Archives/edgar/data/{0}/{1}/".format(int(cik), accn)
        if chk:  # Item 8.01／7.01 的 8-K：附件要像財報稿才收
            n_chk += 1
            try:
                txt, url = fetch_pr_text(ctx, cik, r, accept=is_earnings_release)
            except Exception as e:
                pk.gap("新聞稿抓取失敗 {0}：{1}".format(r["filingDate"], str(e)[:80]))
                continue
            if txt is None:
                continue
            pk.add("pr", "最新一季財報新聞稿（{0} Item {1}，{2}，附件 {3}）".format(r["form"], r["items"].replace(",", "、"), r["filingDate"], url.rsplit("/", 1)[-1]),
                   clip(txt, CAPS["pr"], "新聞稿"), "SEC EDGAR " + r["form"], url, r["filingDate"])
            pk.extra["pr_date"] = r["filingDate"]
            pr_done, used = True, r
            break
        n_strict += 1
        try:
            idx = ctx.http_sec.get(base + "index.json", timeout=30).json()
            items = [(i["name"], int(i.get("size") or 0)) for i in idx["directory"]["item"]]
            htm = [(n, z) for n, z in items if n.lower().endswith((".htm", ".html")) and not re.match(r"R\d+\.htm", n, re.I)
                   and "index" not in n.lower() and n != r["primaryDocument"]]
            pref = [n for n, z in htm if re.search(r"99|earn|release|press|pr", n, re.I)]
            cands = pref or [n for n, z in sorted(htm, key=lambda x: -x[1])] or [r["primaryDocument"]]
            txt = html_to_text(ctx.http_sec.get(base + cands[0], timeout=60).text)
            if len(txt) < 3000:
                continue
            pk.add("pr", "最新一季財報新聞稿（{0} Item 2.02，{1}，附件 {2}）".format(r["form"], r["filingDate"], cands[0]),
                   clip(txt, CAPS["pr"], "新聞稿"), "SEC EDGAR " + r["form"], base + cands[0], r["filingDate"])
            pk.extra["pr_date"] = r["filingDate"]
            pr_done, used = True, r
            break
        except Exception as e:
            pk.gap("新聞稿抓取失敗 {0}：{1}".format(r["filingDate"], str(e)[:80]))
    if not pr_done:
        pk.gap("最新財報新聞稿取不到（只找到 {0} 的舊稿）".format(stale) if stale else "最新財報新聞稿（8-K Item 2.02 附件 99.1）取不到")
    # 財報後公告的起點：最新一份 2.02（照舊）；沒有不過舊的 2.02 才用這次收的 8.01／7.01 財報稿；都沒有就改取報告日前 45 天
    pr_rows = [r for r, chk in ers if not chk and r["filingDate"] >= stale_lim][:1] or ([used] if used else [])
    try:
        news_section(pk, ctx, cik, rows, d, pr_rows)
    except Exception as e:
        pk.gap("財報後公司公告區段失敗：{0}".format(str(e)[:80]))
    try:
        import yfinance as _yf
        guidance_history(pk, ctx, cik, rows, _yf.Ticker(pk.t), 8)
    except Exception as e:
        pk.gap("指引紀錄建置失敗：{0}".format(str(e)[:100]))
    row = us.pick_annual_filing(sub, d.isoformat())
    if not row:
        pk.gap("EDGAR 沒有 10-K／20-F")
        return
    form = row["form"]
    url = us.filing_url(cik, row)
    ann_text, notes_done = None, False
    try:
        text = html_to_text(ctx.http_sec.get(url, timeout=90).text)
        ann_text = text
        lines, spans = us.split_sections(text, form)
        pk.extra["annual_url"] = url
        for role, tag, ttl in [("business", "biz", "業務"), ("risk", "risk", "風險因素"), ("mda", "mda", "MD&A")]:
            iid = us.ROLE[form][role]
            if iid not in spans:
                pk.gap("年報 {0} 章節沒切出來".format(ttl))
                continue
            a, b = spans[iid]
            body = "\n".join(l for l in lines[a:b] if len(l) > 3)
            pk.add(tag, "最新年報（{0}，申報 {1}）：{2}".format(form, row["filingDate"], ttl),
                   clip(body, CAPS[tag], ttl), "SEC EDGAR " + form, url, row["filingDate"])
    except Exception as e:
        pk.gap("年報抓取或切節失敗：{0}".format(str(e)[:100]))
    qs = [r for r in rows if r["form"] == "10-Q" and r["filingDate"] <= d.isoformat()]
    qs.sort(key=lambda r: r["filingDate"], reverse=True)
    if qs:
        try:
            q = qs[0]
            qurl = us.filing_url(cik, q)
            qt = html_to_text(ctx.http_sec.get(qurl, timeout=90).text)
            ms = [x.start() for x in re.finditer(r"(?im)^\s*item\s*2\.?\s*management[’']?s\s+discussion", qt)]
            if ms:
                start = ms[-1] if len(ms) > 1 else ms[0]
                pk.add("q_mda", "最新 10-Q（申報 {0}）MD&A 開頭（含分部與業績驅動）".format(q["filingDate"]),
                       clip(qt[start:start + 18000], 14000, "10-Q MD&A"), "SEC EDGAR 10-Q", qurl, q["filingDate"])
            else:
                pk.gap("10-Q MD&A 切不出來")
            if q["filingDate"] >= row["filingDate"]:  # 最新一份季報比年報新：附註取季報
                notes_section(pk, qt, "10-Q", qurl, q["filingDate"])
                notes_done = True
        except Exception as e:
            pk.gap("10-Q 抓取失敗：{0}".format(str(e)[:80]))
    if not notes_done and ann_text:  # 沒有季報（或年報較新）：附註取年報
        try:
            notes_section(pk, ann_text, form, url, row["filingDate"])
        except Exception as e:
            pk.gap("年報附註抓取失敗：{0}".format(str(e)[:80]))


# ---------------------------------------------------------------- 財報附註（承諾、債務、剩餘履約義務）
NOTES_CAP = 22000
_NOTE_HEAD = r"^(?:note\s+)?\d{1,2}\s*[\.\:\)–—-]\s*"
_NEXT_NOTE = re.compile(_NOTE_HEAD + r"[A-Z][^\n]{3,85}$", re.I | re.M)
NOTE_TOPICS = [  # (標籤, 附註標題 regex, 字元上限)
    ("承諾與或有事項（含採購承諾、擔保、給客戶的可轉換票據）", r"(?:commitments?|contingenc)[^\n]{0,60}", 9000),
    ("債務與借款（金額、利率、到期表）", r"(?:borrowings?|(?:long[- ]term )?debt|notes payable|credit (?:facilit|agreement)|financing arrangements)[^\n]{0,60}", 7000),
]
_RPO = re.compile(r"remaining performance obligations?|unsatisfied performance obligations?|contracted backlog", re.I)
_FIN = re.compile(r"convertible (?:promissory )?notes|warrants? to purchase|customer financing|vendor financing", re.I)


def _cut_lines(text, start, cap):
    seg = text[start:start + cap + 400]
    if len(seg) > cap:
        seg = seg[:cap]
        i = seg.rfind("\n")
        if i > cap // 2:
            seg = seg[:i]
        seg += "\n[截斷：附註較長，只放前 {0:,} 字元]".format(len(seg))
    return seg


def notes_extract(text):
    """從 10-Q／10-K 全文抓財報附註的幾個段落原文（零 LLM）：剩餘履約義務、承諾與或有事項、債務、給客戶的融資或可轉換票據。
    回傳 [(標題, 原文)]，總長不超過 NOTES_CAP。附註標題格式不同家會變，抓不到的主題直接略過。"""
    text = re.sub(r"(?m)^(?:\d{1,3}|Table of Contents)\s*$\n?", "", text)  # 拿掉換頁帶進來的頁碼與「Table of Contents」
    out, used = [], 0
    # 1) 剩餘履約義務：含金額的那一段（本行起算）
    for m in _RPO.finditer(text):
        ls = text.rfind("\n", 0, m.start()) + 1
        seg = text[ls:ls + 1800]
        if re.search(r"\$\s?[\d,.]+\s*(?:billion|million)?", seg[:700]) and not seg.lstrip().lower().startswith("remaining performance obligations do not"):
            head = text[max(0, ls - 60):ls].rstrip().rsplit("\n", 1)[-1]
            if _RPO.search(head) and len(head) < 60:
                seg = head + "\n" + seg
            nx_ = _NEXT_NOTE.search(seg, 80)  # 不要帶到下一個附註
            if nx_:
                seg = seg[:nx_.start()]
            out.append(("剩餘履約義務（已簽約未認列營收）", _cut_lines(seg, 0, 1800)))
            break
    # 2) 附註標題抓整個附註（到下一個編號標題）
    taken = []
    for label, pat, cap in NOTE_TOPICS:
        best = None
        for m in re.finditer(_NOTE_HEAD + pat + "$", text, re.I | re.M):
            if len(m.group(0)) > 100:
                continue
            nxt = _NEXT_NOTE.search(text, m.end())
            end = nxt.start() if nxt else min(len(text), m.end() + cap)
            if end - m.start() < 300 or any(a < m.end() and m.start() < b for a, b in taken):
                continue
            if best is None or end - m.start() > best[1] - best[0]:
                best = (m.start(), end)
        if best:
            taken.append(best)
            body = text[best[0]:best[1]]
            if len(body) > cap:  # 附註太長：留前面（項目與金額）與後面（到期表、結語），中間省略
                h, t_ = body[:int(cap * 0.65)], body[-int(cap * 0.35):]
                h = h[:h.rfind("\n")] if "\n" in h else h
                t_ = t_[t_.find("\n") + 1:] if "\n" in t_ else t_
                body = h + "\n[中間省略 {0:,} 字元]\n".format(len(body) - len(h) - len(t_)) + t_
            out.append((label, body))
    # 3) 承諾那一節沒帶到客戶融資或可轉換票據時，另抓有關鍵字的段落
    if not any(_FIN.search(b) for l, b in out):
        for m in _FIN.finditer(text):
            ls = text.rfind("\n", 0, m.start()) + 1
            out.append(("給客戶的融資或可轉換票據", _cut_lines(text, ls, 1500)))
            break
    res = []
    for label, body in out:
        if used + len(body) > NOTES_CAP:
            body = _cut_lines(body, 0, max(NOTES_CAP - used, 0))
            if len(body) < 200:
                break
        res.append((label, body))
        used += len(body)
    return res


def notes_section(pk, text, form, url, filed):
    parts = notes_extract(text)
    if not parts:
        pk.gap("{0} 附註抓不到剩餘履約義務、承諾或債務段落".format(form))
        return
    body = "\n\n".join("### {0}\n\n{1}".format(l, b) for l, b in parts)
    pk.add("notes", "最新 {0}（申報 {1}）財報附註原文：{2}".format(form, filed, "、".join(l.split("（")[0] for l, _ in parts)), body,
           "SEC EDGAR " + form, url, filed)


# ---------------------------------------------------------------- 逐字稿
_MO = re.compile(r"margin|profit|operating (income|result)|EBIT|recurring operating|outlook|guidance|second half|full[- ]year|expect|target", re.I)


def mgmt_margin_outlook(txt):
    """逐字稿只留檔頭與管理層（Executives）談利潤率、獲利、展望的段落。
    講者行兩種格式：「**名字** (Executives):」（Koyfin md）與「名字 (Executives)」（PDF 轉檔，內文硬換行，先接回段落）。"""
    head, *blocks = re.split(r"(?m)^(?=(?:\*\*)?[^\n()*]{1,80}(?:\*\*)? \([A-Za-z ]+\):?[ \t]*$)", txt)
    out = [head.strip()[:600]]
    for b in blocks:
        first, _, body = b.partition("\n")
        if "(Executives)" not in first:
            continue
        paras, cur = [], []
        for ln in body.split("\n"):
            if ln.strip():
                cur.append(ln.strip())
            if cur and (not ln.strip() or re.search(r"[.?!:\"”)]$", ln.strip())):
                paras.append(" ".join(cur))
                cur = []
        paras += [" ".join(cur)] if cur else []
        keep = [x for x in paras if _MO.search(x)]
        if keep:
            out.append(first.strip() + "\n" + "\n".join(keep))
    return "\n\n".join(out)


def transcript(pk):
    c = pk.t if (DRIVE / pk.t).is_dir() else ym.dash(pk.t)  # 有 Yahoo 代號資料夾的優先（SU 資料夾是 Suncor，施耐德在 SU.PA）
    d = DRIVE / c
    fs = glob.glob(str(d / "{0}_Q*_Earnings_Call_*.md".format(c)))
    # 半年報的歐股（LVMH、RMS、SU.PA）沒有季別：全年「LVMH_2025_Earnings_Call_20260127.md」、半年「LVMH_2026_20260727.md」；
    # 檔頭標「| Earnings Calls |」才算法說，依檔名日期跟季別格式一起排
    for f in glob.glob(str(d / "{0}_20[0-9][0-9]_*.md".format(c))):
        if re.fullmatch(re.escape(c) + r"_\d{4}(_Earnings_Call)?_\d{8}\.md", Path(f).name):
            with open(f, encoding="utf-8") as fh:
                if "| Earnings Calls |" in fh.read(600):
                    fs.append(f)
    # 第一、三季營收電話會（2026-12-07 持有人拍板）：半年報歐股（LVMH、RMS、SU.PA）10 月只有營收更新、沒有單季報表，也算最新一場；
    # 檔名要有季別「_Q3_2026_Sales_Trading_Stat」、檔頭標「| Sales/Trading Statement Calls |」（COST 每月預錄的銷售電話沒有季別，不算）
    # 只讀比現有最新一場還新的候選檔頭（雲端硬碟檔案沒下載到本機時，逐一讀檔頭很慢）
    sales, top = set(), max([re.search(r"(\d{8})\.md$", f).group(1) for f in fs if re.search(r"(\d{8})\.md$", f).group(1) <= pk.date] or [""])
    cand = [f for f in glob.glob(str(d / "{0}_*_Q[1-4]_20[0-9][0-9]_Sales_Trading_Stat*_[0-9]*.md".format(c)))
            if re.search(r"_(\d{8})\.md$", f) and top < re.search(r"_(\d{8})\.md$", f).group(1) <= pk.date]
    for f in sorted(cand, key=lambda f: re.search(r"(\d{8})\.md$", f).group(1), reverse=True):
        with open(f, encoding="utf-8") as fh:
            if "| Sales/Trading Statement Calls |" in fh.read(600):
                fs.append(f)
                sales.add(f)
                break
    fs = sorted(fs, key=lambda f: re.search(r"(\d{8})\.md$", f).group(1))
    fs = [f for f in fs if re.search(r"(\d{8})\.md$", f).group(1) <= pk.date]
    # 財報與投資人日合開的公司（例如 CLS 2026-10-27）只有投資人日逐字稿；比最新一季法說還新才採用
    iv = [f for f in glob.glob(str(d / "{0}_Analyst_Investor_Day_*.md".format(c)))
          if re.search(r"(\d{8})\.md$", f) and re.search(r"(\d{8})\.md$", f).group(1) <= pk.date]
    if iv:
        lv = max(iv, key=lambda f: re.search(r"(\d{8})\.md$", f).group(1))
        if not fs or re.search(r"(\d{8})\.md$", lv).group(1) > re.search(r"(\d{8})\.md$", fs[-1]).group(1):
            fs.append(lv)
    if not fs:
        pk.gap("磁碟上沒有法說逐字稿")
        return
    f = fs[-1]
    txt = Path(f).read_text(encoding="utf-8")
    cd = re.search(r"(\d{8})\.md$", f).group(1)
    rev = "；營收更新電話會，只有營收與營運說明、沒有完整損益" if f in sales else ""
    pk.add("call", "最新法說逐字稿全文（{0}{1}）".format(Path(f).name, rev), clip(txt, CAPS["call"], "逐字稿"),
           "Koyfin 逐字稿（磁碟）", asof=cd)
    if rev:
        pk.gap("最新一場（{0}）是營收更新電話會，只有營收、沒有完整損益；利潤率與獲利以最近一次半年報或全年法說和財報為準".format(cd))
        # 同時放最近一場有完整損益的法說（例如 7 月半年報）；兩場合計不超過 CAPS["call"]，超過就縮較舊那場，營收會不截
        full = [g for g in fs[:-1] if g not in sales]
        if full:
            g = full[-1]
            old, room = Path(g).read_text(encoding="utf-8"), CAPS["call"] - min(len(txt), CAPS["call"]) - 120  # 120：截斷註的長度
            note = ""
            if len(old) > room:
                old, note = mgmt_margin_outlook(old), "；只留管理層談利潤率、展望的段落"
            gd = re.search(r"(\d{8})\.md$", g).group(1)
            pk.add("call_prev", "最近一場有完整損益的法說逐字稿（{0}{1}）".format(Path(g).name, note), clip(old, max(room, 0), "較舊法說"),
                   "Koyfin 逐字稿（磁碟）", asof=gd)
    pr = pk.extra.get("pr_date", "")
    if pr and pr.replace("-", "") > cd:
        pk.gap("最新逐字稿（{0}）比最新財報新聞稿（{1}）舊".format(cd, pr))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ticker")
    ap.add_argument("--date", default=dt.date.today().strftime("%Y%m%d"))
    a = ap.parse_args()
    import yfinance as yf
    t = a.ticker.upper()  # 儀表板代號：run 目錄用它；抓資料用 Yahoo 代號（yahoo_tickers.json）
    pk = Pack(ym.yahoo(t), a.date)
    run = PILOT / "runs" / "{0}_{1}".format(t, a.date)
    run.mkdir(parents=True, exist_ok=True)
    yt = yf.Ticker(pk.t)
    steps = [("price", lambda: price_section(pk)), ("fin", lambda: fin_tables(pk, yt)), ("fx", lambda: currency_section(pk, yt)),
             ("holders", lambda: holders_insiders(pk, yt)), ("consensus", lambda: consensus_section(pk, yt)), ("roic", lambda: roic_section(pk, yt)),
             ("prior", lambda: prior_section(pk)), ("prior_kpis", lambda: prior_kpis_section(pk)), ("edgar", lambda: edgar(pk)), ("consensus_refresh", lambda: consensus_refresh(pk, yt)), ("call", lambda: transcript(pk))]
    for name, fn in steps:
        try:
            fn()
        except Exception as e:
            import traceback
            traceback.print_exc()
            pk.gap("步驟 {0} 失敗：{1}".format(name, str(e)[:120]))
    order = ["prior", "prior_kpis", "news", "price", "fx", "consensus", "capital", "val_hist", "fin_annual", "roic", "fin_quarter", "routine_fin", "routine_holders",
             "pr", "guidance_history", "call", "call_prev", "q_mda", "notes", "biz", "risk", "mda"]
    pk.sections.sort(key=lambda s: order.index(s[0]) if s[0] in order else 99)
    for g in yfcols.notes(pk.t):  # 損益表缺列補齊的近似與取不到（2026-12-08）
        pk.gap(g)
    md = pk.md()
    limit, shrunk = 170 * 1000, []
    for tag, f in [("mda", 0.7), ("risk", 0.7), ("biz", 0.7), ("q_mda", 0.7), ("mda", 0.7), ("risk", 0.7)]:
        if len(md.encode()) <= limit:
            break
        for i, (tg, ttl, body) in enumerate(pk.sections):
            if tg == tag:
                raw = re.sub(r"\n\n\[截斷：.*\]$", "", body, flags=re.S)
                pk.sections[i] = (tg, ttl, clip(raw, int(len(raw) * f), ttl))
                shrunk.append(tag)
        md = pk.md()
    if shrunk:
        pk.gap("pack 超過 170KB，年報／10-Q 分節再截短：" + "、".join(shrunk))
        md = pk.md()
    (run / "pack.md").write_text(md, encoding="utf-8")
    (run / "pack.json").write_text(json.dumps({"ticker": pk.t, "date": a.date, "tags": pk.tags, "gaps": pk.gaps, **pk.extra},
                                              ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    try:  # 零 LLM 加掛模組資料（錢花到哪裡、現金轉換天數、利潤率走勢、共識修正），排版時插入
        import extras
        extras.build(pk.t, run)
    except Exception as e:
        print("extras 失敗（不影響資料包）：" + str(e)[:120])
    print("{0}: pack.md {1:,} bytes".format(t, len(md.encode())))
    for tag, ttl, body in pk.sections:
        print("  {0:16s} {1:>7,} 字元".format(tag, len(body)))
    print("  缺口：", pk.gaps or "無")


if __name__ == "__main__":
    main()
