#!/usr/bin/env python3
"""護城河用的十年以上年度財報數字（程式算、零 LLM）。

資料（讀本機共用資料庫）：
  - 台股：~/v7-backtest/data/tw_finmind_statements_full（FinMind 單季損益表加總成年，資產負債表取 12 月底）
  - 美股：~/v7-backtest/data/edgar/facts（SEC companyfacts 快取，取年報約一年期間的數字、依會計年度結帳日；沒標營業利益的用稅前淨利＋利息費用近似，
    moat_long.md 標明年度）。快取沒有的 CIK 用 v7-backtest 的抓取程式下載一次寫回快取（2026-12-08 起，DD5_NO_EDGAR_FETCH=1 關掉）；
    改組換 CIK 的公司（PRED_CIK）連舊 CIK 的年報一起讀
  - 其他市場或本機沒有的代號：退回 yfinance 年報（約四年，報酬率也算），標明來源
算出（2012～2025）：
  - R1 投入資本報酬率＝營業利益×79%÷(權益＋有息負債－現金)，年底值；十年（2016～2025）平均與最低
    （全 dd5 只用這一套：資料包 [p:roic]、同業表 [p:peers] 都由 recent() 取同一份數字，2026-12-07 持有人拍板統一）
  - R2 營益率減直接對手（同業名單前兩家），逐年
  - R3 下行年：本檔或同業中位數營收年減 ≥5% 的年度，附本檔毛利率、營益率前後與相對掉幅
  - R5 營收成長減直接對手，逐年
  - 金融業（peers.is_financial）不比營益率：同業裡的金融業不進非金融業的 R2；下行年與逐年改附股東權益報酬率（2026-12-07）
    金融業本檔（2026-12-07 第二版，持有人拍板）：R2 改成股東權益報酬率減直接對手；下行年股東權益報酬率 ≥5%（正數且不低於 5%）才算守住，標 roe_held
    金融業未經下行時（2026-12-07 第三版，持有人拍板）：改看 2023 年（升息、區域銀行危機）股東權益報酬率，同樣 ≥5% 才算守住，標 R3_alt_2023
  - cyclical_hint：十年報酬率最高減最低超過 25 個百分點、或有一年為負另一年超過 15%、或本檔自己營收年減 ≥5% 有三次以上
年份標法（2026-12-07）：內部用 fy_of（期間重疊最多的日曆年）對齊對手與 2016～2025 視窗；輸出一律標公司自己的財年
（結束月所在年度，MRVL 2026 年 1 月結束的＝2026），跟 [p:roic]、同業表、圖表一致；非 12 月結帳的公司加註「財年」。
輸出 run 目錄的 moat_long.json（給判定模型）與 moat_long.md（引用標記 [p:moat_long]，也進 lint 參考文字）。
規格：判準見 cards/moat_card.md（2026-11-27 持有人選「競爭結構版＋十年財報」，試驗紀錄 ~/dd5-pilot/moat_trial/）。
"""
from __future__ import annotations

import json
import os
import re
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import yfcols  # noqa: E402  2026-12-08 起 Yahoo 損益表缺 Total Revenue／Diluted EPS／稀釋股數：補列，見 yfcols.py
import datetime as _dt  # noqa: E402
YMAX = _dt.date.today().year  # 年報收錄上限：今年（已申報的財年就收，2026-12-09 起；原本寫死 2025）
yfcols.install()
DATA = Path(os.environ.get("DD5_V7_DATA", str(Path.home() / "v7-backtest" / "data")))
TAX = 0.21
_cik = None
_tw = None


def _cik_of(t):
    global _cik
    if _cik is None:
        p = DATA / "edgar" / "company_tickers.json"
        if not p.exists():
            _cik = {}
        else:
            m = json.loads(p.read_text())
            _cik = {v["ticker"]: int(v["cik_str"]) for v in (m.values() if isinstance(m, dict) else m)}
    return _cik.get(t.replace("-", ".")) or _cik.get(t)


# 改組換 CIK 的公司（2026-12-08）：SEC 代號表已指向新控股公司，但新 CIK 還沒有年報，舊年報留在原 CIK。
# 兩份事實合併讀（同一期取最後申報的），名單在這裡增減
PRED_CIK = {"XOM": (34088,)}  # ExxonMobil Holdings Corp（2115436）改組，2025 年以前年報在 Exxon Mobil Corp（34088）

# 營收只取 Revenues 的公司（2026-12-08）：預設同一年取各營收科目的最大值（BLK、NTAP、FTV、TRGP 的 Revenues 只是部分營收，
# 取最大才對）；但萬事達卡 2018～2021 年另標的 RevenueFromContractWithCustomer 是扣掉給發卡行回饋金之前的毛收入，
# 取最大會變成 2018 年 +74.7%、2022 年 −25.5%。名單在這裡增減
REV_TOTAL_ONLY = ("MA",)


def _facts(c):
    """CIK 的 SEC companyfacts：先讀共用資料庫快取，沒有就用 v7-backtest 的抓取程式下載並寫回快取（2026-12-08 起；
    原本缺檔直接退回 yfinance 四年）。設 DD5_NO_EDGAR_FETCH=1 不上網。抓不到回傳 None。"""
    p = DATA / "edgar" / "facts" / ("CIK%010d.json" % c)
    if p.exists() and p.stat().st_size > 0:
        try:
            return json.loads(p.read_text())
        except Exception:
            return None
    if p.exists() or os.environ.get("DD5_NO_EDGAR_FETCH"):
        return None  # 空檔＝SEC 回 404（沒有 XBRL 事實），不重抓
    try:
        sys.path.insert(0, str(DATA.parent / "src"))
        from return_driver_backtest import edgar_fetch as ef_
        return ef_.fetch_companyfacts(c)
    except Exception:
        return None


# 年報停標營業利益、近似口徑不適用的年份：(代號, 年) → 年報分部營業利益合計（2026-12-10）
# 資產負債表把商業本票與一年內到期部分都列在長期負債裡（10-K 債務附註寫明），LongTermDebt 已是全部有息負債，不再另加（MCD 2025 年多算 15.23 億，2026-12-10）
DEBT_LTD_ALL = {"MCD"}
REV_EXCL_TAX = {"PM"}
CP_CLIENT_FUNDS = {"ADP"}
# 利息費用只來自融資租賃、年報確認沒有借款的年度（VRTX 2017～2020），負債當 0，不標「有息負債缺」（2026-12-10）
NO_BORROW = {"VRTX"}
# 合併子公司有大額少數股權、稅後營業利益照 100% 算的公司，股東權益含少數股權（MPC 的 MPLX、VLO 的 DGD，2026-12-10）
EQ_INCL_NCI = {"MPC", "VLO"}
OI_FIX = {("DE", 2025): 6020e6}  # 2025 10-K 分部：大型農機 2,671＋小型農機 1,207＋營建林業 1,028＋金融服務 1,114（百萬）

def us_annual(t):
    c = _cik_of(t)
    if not c:
        return None
    f = {}
    for k in (c,) + PRED_CIK.get(t.split(".")[0].upper(), ()):
        for n, v in ((_facts(k) or {}).get("facts", {}).get("us-gaap", {}) or {}).items():
            f.setdefault(n, {"units": {}})
            for un, us in v.get("units", {}).items():
                f[n]["units"].setdefault(un, []).extend(us)
    if not f:
        return None
    import datetime as _dt

    def _d(s):
        return _dt.date.fromisoformat(s)

    def fy_of(end):  # 會計年度：年底在 6 月以後算當年，1～5 月結帳的算前一年（跟 yf_annual 一致）
        e = _d(end)
        return e.year if e.month >= 6 else e.year - 1

    def dur(names):
        """年報裡約一年期間的數字，依會計年度結帳日；同一期取最後申報的（含重編）。不靠 CY frame，非 12 月年度的公司才抓得到。"""
        out, ends = {}, {}
        for n in names:
            best = {}
            for u in f.get(n, {}).get("units", {}).get("USD", []):
                if not u.get("start") or (u.get("form") or "")[:4] not in ("10-K", "20-F", "40-F"):
                    continue
                if not 340 <= (_d(u["end"]) - _d(u["start"])).days <= 380:
                    continue
                k = u["end"]
                if k not in best or u.get("filed", "") > best[k].get("filed", ""):
                    best[k] = u
            for k, u in best.items():
                y = fy_of(k)
                if y not in out:  # 名單前面的科目優先
                    out[y], ends[y] = u["val"], k
        return out, ends

    def inst(name):
        out = {}
        for u in f.get(name, {}).get("units", {}).get("USD", []):
            if u.get("start") or (u.get("form") or "")[:4] not in ("10-K", "20-F", "40-F"):
                continue
            k = u["end"]
            if k not in out or u.get("filed", "") > out[k][1]:
                out[k] = (u["val"], u.get("filed", ""))
        return {k: v[0] for k, v in out.items()}

    def at(d, end):  # 結帳日的時點值（容許差 7 天）
        if not end:
            return None
        if end in d:
            return d[end]
        e = _d(end)
        for k, v in d.items():
            if abs((_d(k) - e).days) <= 7:
                return v
        return None

    # RevenuesNetOfInterestExpense（2026-12-08 加）：銀行、券商的淨營收（GS 只標這個；SOFI 原本只抓到手續費收入那一小塊）
    revs = [dur([n])[0] for n in ("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet",
                                  "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueGoodsNet",
                                  "RevenuesNetOfInterestExpense")]
    rev = {}
    for r in (revs[:1] if t.split(".")[0].upper() in REV_TOTAL_ONLY and revs[0] else revs):
        for y, v in r.items():
            rev[y] = max(rev.get(y, float("-inf")), v)
    # 營收報表口徑不含消費稅、但同時標了含稅科目的公司（PM 2016～2022 年含稅約是淨營收的 2.5 倍），取最大值會抓到含稅數：
    # 一律用不含稅的科目，只有含稅科目的年份扣掉消費稅（2026-12-10）
    if t.split(".")[0].upper() in REV_EXCL_TAX:
        ex, tax = revs[1], dur(["ExciseAndSalesTaxes"])[0]
        rev = {y: (ex[y] if y in ex else (v - tax[y] if y in tax else v)) for y, v in rev.items()}
    _, ends = dur(["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet",
                   "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueGoodsNet", "RevenuesNetOfInterestExpense"])
    gp = dur(["GrossProfit"])[0]
    cogs = dur(["CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold"])[0]
    oi = dur(["OperatingIncomeLoss"])[0]
    # 有些公司年報不標營業利益（禮來從沒標、KLA 2015 起、TJX 2020 起），改用稅前淨利加回利息費用近似，標 oi_proxy
    pre = dur(["IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
               "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments"])[0]
    intx, int_src = interest_fill(t, dur(INT_GROSS)[0], dur(INT_NET)[0], dur(INT_PAID)[0])
    # 只分別標國內、國外稅前淨利、沒標合計的年度（PSX 2021 年起）：兩者相加補上，只補缺的年份（2026-12-10）
    _dom, _frn = (dur([n])[0] for n in ("IncomeLossFromContinuingOperationsBeforeIncomeTaxesDomestic",
                                         "IncomeLossFromContinuingOperationsBeforeIncomeTaxesForeign"))
    for _y in _dom:
        if _y not in pre and _y in _frn:
            pre[_y] = _dom[_y] + _frn[_y]
    ni = dur(["NetIncomeLoss", "ProfitLoss"])[0]  # 金融業股東權益報酬率用（2026-12-07）
    # 合夥企業（EPD）只標合夥人資本，排在後面當備援（2026-12-10）
    eqs = [inst(n) for n in ("StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
                             "PartnersCapital", "PartnersCapitalIncludingPortionAttributableToNoncontrollingInterest")]
    dnames = ("LongTermDebt", "LongTermDebtNoncurrent", "DebtCurrent", "LongTermDebtCurrent", "ShortTermBorrowings", "CommercialPaper")
    debts = {n: inst(n) for n in dnames}
    ltd_m12 = inst("LongTermDebtMaturitiesRepaymentsOfPrincipalInNextTwelveMonths")
    alts = {n: inst(n) for n in ALT_TOT + ALT_NC + ALT_CUR + ALT_CONV_NC + ALT_CONV_CUR}
    cash = inst("CashAndCashEquivalentsAtCarryingValue")
    cash2 = inst("CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents")  # 沒標上一個科目的公司（例如 GEV）用含受限現金的合計
    rows = {}
    for y in sorted(rev):
        if y < 2010 or y > YMAX or not rev[y]:
            continue
        end = ends.get(y)
        g = gp.get(y) if y in gp else (rev[y] - cogs[y] if y in cogs else None)
        o, proxy = oi.get(y), False
        # 自家融資公司的近似會把放款利息也加回（DE 2025 年 94.3 億對分部合計 60.2 億），停標的年份用年報分部營業利益合計（2026-12-10）
        if o is None and (t, y) in OI_FIX:
            o = OI_FIX[(t, y)]
        if o is None and y in pre:
            o, proxy = pre[y] + (intx.get(y) or 0), True
        d = {n: at(debts[n], end) for n in dnames}
        d = {k: v for k, v in d.items() if v is not None}
        if t.upper() in CP_CLIENT_FUNDS:
            d.pop("CommercialPaper", None)  # 薪資代發商的商業本票是替客戶資金週轉（ADP 10-K：發本票以免賣掉客戶資金投資），不是本業的資本（2026-12-10）
        # 一年內到期的長期負債用自訂科目、沒標 LongTermDebtCurrent／DebtCurrent／LongTermDebt 時（CAT 2025 年 71.2 億），
        # 用到期表的「未來十二個月到期本金」補（2026-12-10）
        m12 = at(ltd_m12, end)
        if m12 and not any(k in d for k in ("LongTermDebtCurrent", "DebtCurrent", "LongTermDebt")) and "LongTermDebtNoncurrent" in d:
            d["LongTermDebtCurrent"] = m12
        # LongTermDebt 已含一年內到期部分（＝非流動＋流動），但沒另標 LongTermDebtCurrent 時，DebtCurrent 會整筆再加一次
        # （DELL 2026 年 315 億算成 395 億）：用兩者差額補本期部分（2026-12-10）
        if "LongTermDebtCurrent" not in d and "LongTermDebt" in d and "LongTermDebtNoncurrent" in d and d["LongTermDebt"] > d["LongTermDebtNoncurrent"]:
            d["LongTermDebtCurrent"] = d["LongTermDebt"] - d["LongTermDebtNoncurrent"]
        # LongTermDebt 只標非流動部分（等於 LongTermDebtNoncurrent）時，一年內到期的部分會漏掉（QCOM 2026 年少 19.9 億）：取兩者較大（2026-12-10）
        dsum = max(d.get("LongTermDebt") or 0, d.get("LongTermDebtNoncurrent", 0) + d.get("LongTermDebtCurrent", 0)) + _short_debt(d)
        # 權益標成 0 的年度（VTRS 2019：Mylan 是會計取得方，母公司權益標 0、含少數股權的權益才有數）跳到下一個科目（2026-12-10）
        e = next((v for v in (at(x, end) for x in (eqs[::-1] if t.split(".")[0].upper() in EQ_INCL_NCI else eqs)) if v), None)
        cs = at(cash, end)
        dsum, dsrc = _sec_debt(d, {n: at(alts[n], end) for n in alts}, dsum)
        if t.upper() in DEBT_LTD_ALL and d.get("LongTermDebt"):
            dsum, dsrc = d["LongTermDebt"], "std"
        rows[y] = {"rev": rev[y], "gm": g / rev[y] * 100 if g is not None else None, "om": o / rev[y] * 100 if o is not None else None,
                   "oi_proxy": proxy, "oi": o, "end": end, "_cash": cs if cs is not None else (at(cash2, end) or 0),
                   "debt": dsum, "debt_src": dsrc, **_roe(ni.get(y), e)}
    # 中途停標營業利益（最近一年是近似）時，前面標了的年份也改用近似，一張表只有一種口徑（TJX 2017～2019 標分部利潤合計，
    # 比近似高 1.3～1.4 個百分點；跟 long_history 同規則，2026-12-10）。OI_FIX 補的年份不算停標
    if rows:
        last = max(rows)
        if rows[last]["oi_proxy"]:
            for y, r in rows.items():
                if not r["oi_proxy"] and y in pre and (t, y) not in OI_FIX:
                    r["oi"] = pre[y] + (intx.get(y) or 0)
                    r["om"] = r["oi"] / r["rev"] * 100
                    r["oi_proxy"] = True
    for y, r in rows.items():
        if r["oi_proxy"] and y in int_src:
            r["int_src"] = int_src[y]  # net：加回淨利息費用；paid：加回現金流量表的支付利息
    # 一個負債科目都沒標的年度（GM 只標公司自訂科目、SEC companyfacts 不收）：不再當 0（2026-12-07 修）
    # yfinance 同年「Total Debt－Capital Lease Obligations」有值就用它（0 也算，真的沒借錢）；yfinance 沒有那一年時，
    # 年報利息費用超過營收 0.1%（有借錢的跡象）標「有息負債缺」、投入資本與報酬率不算，沒有利息費用的照舊當 0（META、MNST 早年沒借錢）
    # 只標部分科目、負債明顯少算的年度（DE 只標短期 138 億、實際約 640 億）：yfinance 同年比年報算出的多 25% 以上、
    # 而且差額超過營收 0.5%，改用 yfinance（2026-12-07）
    for y, r in rows.items():
        if r["debt_src"] is not None:
            if t.upper() in CP_CLIENT_FUNDS:
                continue  # yfinance 的總負債含替客戶資金週轉的商業本票，不覆蓋（2026-12-10）
            v = yf_debt_at(t, r["end"])
            if v is not None and v > r["debt"] * 1.25 and v - r["debt"] > 0.005 * r["rev"]:
                r["debt"], r["debt_src"] = v, "yf_more"
            continue
        v = yf_debt_at(t, r["end"])
        if v is not None:
            r["debt"], r["debt_src"] = v, ("yf" if v > 0 else "std")
        elif (intx.get(y) or 0) > 0.001 * r["rev"] and t.upper() not in NO_BORROW:
            r["debt"], r["debt_src"] = None, "missing"
        else:
            r["debt_src"] = "std"
    # us-gaap 年報停在 2021 年以前（改報 IFRS 的外國發行人：VALE 只到 2012、HIMX 只到 2017）：十年視窗幾乎沒數字，
    # 不用 SEC，退回 yfinance（2026-12-08）
    if rows and max(rows) < 2022:
        return None
    for r in rows.values():
        e, cs, dbt, o = r["eq"], r.pop("_cash"), r["debt"], r["oi"]
        ic = e + dbt - cs if (e is not None and dbt is not None) else None
        r.update({"roic": (o * (1 - TAX) / ic * 100) if (o is not None and ic and ic > 0) else None,
                  "ic_neg": bool(ic is not None and ic <= 0), "ic": ic})
    return _roe_fill(rows) or None


# 有息負債科目（2026-12-07 修）：六個標準科目之外，很多公司只標合計類科目（ATI、EHC、CSX 用「長期負債及融資租賃」，
# ORCL 用 LongTermNotesPayable，DXCM、SNOW 只標可轉債，LYV 用長短期合計）。取標準科目加總與合計科目較大者；
# 名稱有 CapitalLease 的科目含融資租賃（金額通常小），用到時在輸出註明
ALT_TOT = ("DebtLongtermAndShorttermCombinedAmount", "DebtAndCapitalLeaseObligations",
           "LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities")
ALT_NC = ("LongTermDebtAndCapitalLeaseObligations", "LongTermNotesPayable", "UnsecuredLongTermDebt")  # ADI 2018 年長期債只標 UnsecuredLongTermDebt（2026-12-10）
ALT_CUR = ("LongTermDebtAndCapitalLeaseObligationsCurrent", "NotesPayableCurrent")
ALT_CONV_NC = ("ConvertibleDebtNoncurrent", "ConvertibleLongTermNotesPayable", "OtherLongTermDebtNoncurrent")
ALT_CONV_CUR = ("ConvertibleDebtCurrent", "ConvertibleNotesPayableCurrent")


def _short_debt(d):
    """一年內到期的有息負債裡、長期負債本期部分以外的那塊（短期借款、商業本票）。
    有標 DebtCurrent（流動有息負債合計）時用它減長期負債本期部分；很多公司把整行「短期借款」同時標 DebtCurrent
    與 ShortTermBorrowings（JNJ 2025 年 85 億、HPE 每年約 46 億），三項相加會算兩次（2026-12-10 修）。
    DebtCurrent 只等於長期負債本期部分、另標的短期借款不是同一行時，才加短期借款。商業本票只在沒標 DebtCurrent 時算：
    NXPI 把本票額度上限 20 億標成 CommercialPaper，年底其實沒有流通在外（2026-12-10 修）。"""
    ltc, stb, cp = d.get("LongTermDebtCurrent", 0), d.get("ShortTermBorrowings", 0), d.get("CommercialPaper", 0)
    if "DebtCurrent" in d:
        dc = d["DebtCurrent"]
        x = max(dc - ltc, 0)
        if x <= 0.01 * max(dc, 1) and stb > 0 and abs(stb - dc) > 0.01 * max(dc, 1):
            x = stb
        return x
    # ShortTermBorrowings 標的是流動有息負債合計（＝長期負債本期部分＋商業本票），再加兩者會重複（ADI 2026 年多算 16.8 億）：只加商業本票（2026-12-10）
    if stb > 0 and abs(stb - (ltc + cp)) <= 0.01 * stb:
        return cp
    # 商業本票不超過短期借款時，是短期借款的細項（KO「Loans and notes payable」、LIN、MSFT 都含本票），不再另加（2026-12-10）
    if stb > 0 and 0 < cp <= stb * 1.01:
        return stb
    return stb + cp


def _sec_debt(d, a, std):
    """d：六個標準科目（只留有值的），a：合計類科目在同一結帳日的值，std：標準科目加總。
    回傳 (有息負債, 來源)：來源 "std"＝標準科目、"alt"＝合計科目、"lease"＝合計科目含融資租賃、None＝一個負債科目都沒標。"""
    a = {k: v for k, v in a.items() if v is not None}
    lease = lambda n: "CapitalLease" in n  # noqa: E731
    cands = [(a[n], lease(n)) for n in ALT_TOT if n in a]
    cur = max([(d.get("LongTermDebtCurrent", 0) + _short_debt(d), False),
               (sum(a.get(n, 0) for n in ALT_CONV_CUR), False)] + [(a[n], lease(n)) for n in ALT_CUR if n in a], key=lambda x: x[0])
    ncs = [(a[n], lease(n)) for n in ALT_NC if n in a]
    if any(n in a for n in ALT_CONV_NC):
        ncs.append((sum(a.get(n, 0) for n in ALT_CONV_NC), False))
    if ncs:
        nc = max(ncs + [(d.get("LongTermDebtNoncurrent", 0), False)], key=lambda x: x[0])
        cands.append((nc[0] + cur[0], nc[1] or cur[1]))
    elif any(n in a for n in ALT_CUR + ALT_CONV_CUR):
        cands.append((d.get("LongTermDebtNoncurrent", 0) + cur[0], cur[1]))
    best = max(cands, key=lambda x: x[0]) if cands else None
    if best and best[0] > std:
        return best[0], "lease" if best[1] else "alt"
    if d or cands:
        return std, "std"
    return 0.0, None


_yfd = {}


def yf_debt(t):
    """yfinance 年度資產負債表的有息負債（Total Debt－Capital Lease Obligations），{結帳日: 值}。
    Yahoo 沒借錢的年度 Total Debt 留空（MNST 2022、2023、2025）：同一欄有股東權益或總資產時當 0；整欄都空的不放。"""
    if t not in _yfd:
        out = {}
        try:
            import yfinance as yf
            b = yf.Ticker(t).balance_sheet
            for c in getattr(b, "columns", []):
                td = _bval(b, "Total Debt", c)
                if td is None:
                    if _bval(b, "Stockholders Equity", c) is None and _bval(b, "Total Assets", c) is None:
                        continue
                    td = 0.0
                try:
                    cl = float(b.loc["Capital Lease Obligations", c])
                except Exception:
                    cl = 0.0
                out[str(c.date())] = max(td - (cl if cl == cl else 0.0), 0.0)
        except Exception:
            pass
        _yfd[t] = out
    return _yfd[t]


def _bval(b, name, c):
    try:
        v = float(b.loc[name, c])
        return None if v != v else v
    except Exception:
        return None


def yf_debt_at(t, end):
    """yfinance 同一結帳日（容許差 10 天）的有息負債；沒有那一年回傳 None。"""
    import datetime as _dt
    if not end:
        return None
    e = _dt.date.fromisoformat(str(end)[:10])
    for k, v in yf_debt(t).items():
        if abs((_dt.date.fromisoformat(k) - e).days) <= 10:
            return v
    return None


# 有專屬金融子公司的公司（2026-12-07 持有人拍板）：投入資本用合併負債（含金融子公司融資），輸出加註；
# 投入資本報酬率門檻一律不套（small_base、cyclical_hint 的報酬率條件、[p:moat_gap] 改用營業利益率、判準卡報酬率檢查記「不適用」）。
# 名單在這裡增減（代號去掉交易所後綴比對）
CAPTIVE = ("GM", "F", "DE", "CAT", "HOG", "PCAR")

# 稅前淨利加回利息的利息科目（2026-12-10）：先用利息費用（InterestAndDebtExpense：PSX 2016～2017）；沒有就用淨利息費用
# （ETN、NEM 只標淨額，負值才算）；再沒有用現金流量表的支付利息（JCI 2023、2024 年只標自訂的淨財務費用）。
# 金融子公司的利息是本業成本，不用支付利息補：CAPTIVE 與 INT_NO_PAID（GE 2016～2020 的支付利息含 GE Capital，每年 30～50 億）
INT_GROSS = ["InterestExpense", "InterestExpenseNonoperating", "InterestExpenseDebt", "InterestAndDebtExpense"]
INT_NET = ["InterestIncomeExpenseNonoperatingNet", "InterestIncomeExpenseNet"]
INT_PAID = ["InterestPaidNet", "InterestPaid"]
INT_NO_PAID = {"GE"}


def interest_fill(t, gross, net, paid):
    """{年: 利息} 與 {年: 'net'／'paid'}（補的年份）。"""
    out, src = dict(gross), {}
    for y, v in net.items():
        if y not in out and v < 0:
            out[y], src[y] = -v, "net"
    if not is_captive(t) and t.split(".")[0].upper() not in INT_NO_PAID:
        for y, v in paid.items():
            if y not in out and v:
                out[y], src[y] = v, "paid"
    return out, src
CAPTIVE_NOTE = "合併負債含金融子公司融資，報酬率偏低"
CAPTIVE_NA = "不適用（含金融子公司融資）"


def is_captive(t):
    return bool(t) and t.split(".")[0].upper() in CAPTIVE


def debt_note(rows, t=None):
    """投入資本裡有息負債的來源註（給 moat_long.md 與 [p:roic]）：合計科目含融資租賃、改用 yfinance、有息負債缺、金融子公司。年份標財年。"""
    def ys(k):
        return "、".join(str(fy_end(r["end"])[0] if r.get("end") else y) for y, r in sorted((rows or {}).items()) if r.get("debt_src") == k)
    out = []
    if ys("lease"):
        out.append("{0} 年有息負債用年報合計科目，含融資租賃（金額通常小）".format(ys("lease")))
    if ys("yf"):
        out.append("{0} 年年報沒有可用的負債科目，有息負債改用 yfinance 總債務減租賃".format(ys("yf")))
    if ys("yf_more"):
        out.append("{0} 年年報只標了部分負債科目，yfinance 總債務減租賃多 25% 以上，改用 yfinance".format(ys("yf_more")))
    if ys("yf_tw"):
        out.append("{0} 年 FinMind 借款科目比 yfinance 總債務減租賃少一成以上（FinMind 沒有一年內到期長期借款），有息負債改用 yfinance".format(ys("yf_tw")))
    if ys("missing"):
        out.append("{0} 年有息負債缺（年報沒標負債科目、yfinance 也沒有那一年），投入資本報酬率不算".format(ys("missing")))
    if is_captive(t):
        out.append(CAPTIVE_NOTE)
    return "；".join(out)


def tw_annual(t):
    global _tw
    import pandas as pd
    code = t.split(".")[0]
    if _tw is None:
        base = DATA / "tw_finmind_statements_full"
        if not (base / "is_long.parquet").exists():
            _tw = (None, None)
        else:
            _tw = (pd.read_parquet(base / "is_long.parquet", filters=[("type", "in", ["Revenue", "GrossProfit", "OperatingIncome"])]),
                   pd.read_parquet(base / "bs_long.parquet", filters=[("type", "in", ["Equity", "CashAndCashEquivalents", "ShorttermBorrowings",
                                                                                      "LongtermBorrowings", "BondsPayable"])]))
    is_, bs = _tw
    if is_ is None:
        return None
    x = is_[is_.code == code]
    if x.empty:
        return None
    x = x.assign(y=pd.to_datetime(x.date).dt.year).groupby(["y", "type"]).agg(v=("value", "sum"), n=("value", "size")).reset_index()
    b = bs[(bs.code == code) & (pd.to_datetime(bs.date).dt.month == 12)]
    b = b.assign(y=pd.to_datetime(b.date).dt.year).pivot_table(index="y", columns="type", values="value") if not b.empty else None
    rows = {}
    for y in sorted(x.y.unique()):
        s = x[x.y == y].set_index("type")
        if "Revenue" not in s.index or s.loc["Revenue", "n"] < 4 or y < 2010 or y > YMAX:
            continue
        rv = float(s.loc["Revenue", "v"])
        if not rv:
            continue
        gp = float(s.loc["GrossProfit", "v"]) if "GrossProfit" in s.index else None
        oi = float(s.loc["OperatingIncome", "v"]) if "OperatingIncome" in s.index else None
        ic, dsrc = None, None
        if b is not None and y in b.index:
            r = b.loc[y].fillna(0)
            dbt, dsrc = float(r.get("ShorttermBorrowings", 0) + r.get("LongtermBorrowings", 0) + r.get("BondsPayable", 0)), "std"
            # FinMind 沒有「一年內到期長期借款」科目（2026-12-07 修）：yfinance 同年總債務減租賃比 FinMind 加總多一成以上就改用（國巨 2025 少算約 776 億）
            yv = yf_debt_at(t, "{0}-12-31".format(int(y)))
            if yv is not None and yv > dbt * 1.1 and yv > 0:
                dbt, dsrc = yv, "yf_tw"
            ic = float(r.get("Equity", 0) + dbt - r.get("CashAndCashEquivalents", 0))
        rows[int(y)] = {"rev": rv, "gm": gp / rv * 100 if gp is not None else None, "om": oi / rv * 100 if oi is not None else None,
                        "roic": oi * (1 - TAX) / ic * 100 if (oi is not None and ic and ic > 0) else None, "ic_neg": bool(ic is not None and ic <= 0),
                        "oi": oi, "ic": ic, "debt_src": dsrc, "end": "{0}-12-31".format(int(y))}
    return rows or None


# 營業利益口徑（2026-12-07 持有人拍板）：自算的報酬率、營益率、同業差距一律用財報原始值（GAAP／IFRS as reported），
# yfinance 的「Operating Income」是 Yahoo 剔除特殊項目後的數字，只在原始值缺的時候退回，並標「Yahoo 調整口徑」。一次性項目不另做調整。
OI_ASREP, OI_YAHOO = "Total Operating Income As Reported", "Operating Income"
OI_ADJ_TAG = "Yahoo 調整口徑"


def yf_oi(df, col):
    """yfinance 損益表某一欄的營業利益：優先 As Reported，缺才用 Yahoo 調整口徑。回傳 (值或 None, 是否退回調整口徑)。"""
    for k, adj in ((OI_ASREP, False), (OI_YAHOO, True)):
        try:
            v = float(df.loc[k, col])
        except Exception:
            continue
        if v == v:
            return v, adj
    return None, False


ASREP_JUMP = 0.03  # As Reported 比 Yahoo 數字高出營收 3% 以上：多半含處分利益或權益法收益（例：ENR.DE FY2024、TME 2025）


def asrep_jumps(df, ncols=4):
    """近 ncols 個年度裡 As Reported 比 Yahoo Operating Income 高出營收 3% 以上的欄位，回傳 [(年度欄日期字串, 差額)]。數字不改，只給缺口提醒用。"""
    out = []
    for c in list(getattr(df, "columns", []))[:ncols]:
        try:
            a, o, r = (float(df.loc[k, c]) for k in (OI_ASREP, OI_YAHOO, "Total Revenue"))
        except Exception:
            continue
        if a == a and o == o and r == r and r > 0 and (a - o) > ASREP_JUMP * r:
            out.append((str(c.date()), a - o))
    return out


def asrep_gap(t, df, ncols=4):
    j = asrep_jumps(df, ncols)
    if not j:
        return None
    return "{0} 營業利益財報原始值比 Yahoo 剔除特殊項目的數字高出營收 3% 以上（{1}）：原始值含處分或權益法利益，引用前查年報".format(
        t, "、".join("{0} 年度高 {1:,.0f} 百萬".format(d, v / 1e6) for d, v in j))


def _adj_note(rows):
    ys = sorted(y for y, r in (rows or {}).items() if r.get("oi_adj"))
    return "；{0} 年營業利益為{1}（財報原始值缺）".format("、".join(str(y) for y in ys), OI_ADJ_TAG) if ys else ""


# 金融業（銀行、券商、保險、健康保險）不用投入資本報酬率，改用股東權益報酬率（2026-12-07 持有人拍板）
# 2026-12-07 第二版：分母改期初、期末平均（年底餘額會壓低併購年，例如 COF 2025 年併 Discover 後年底權益翻倍）
ROE_NOTE = "股東權益報酬率＝淨利÷期初與期末股東權益平均（歸屬母公司、含特別股）；第一年沒有期初、或期初不是正數時改用年底餘額"


def _roe(ni, eq):
    return {"ni": ni, "eq": eq, "roe": ni / eq * 100 if (ni is not None and eq and eq > 0) else None}


def _roe_fill(rows):
    """股東權益報酬率改用期初（前一年度年底）與期末平均；期初缺或不是正數時用年底，roe_basis 標 "end"（平均標 "avg"）。"""
    for y, r in (rows or {}).items():
        ni, e, e0 = r.get("ni"), r.get("eq"), (rows.get(y - 1) or {}).get("eq")
        if ni is None or not e or e <= 0:
            r["roe"], r["roe_basis"] = None, None
        elif e0 and e0 > 0:
            r["roe"], r["roe_basis"] = ni / ((e0 + e) / 2) * 100, "avg"
        else:
            r["roe"], r["roe_basis"] = ni / e * 100, "end"
    return rows


def roe_end_years(rows):
    """用年底餘額（沒有期初）的年度，給註用。"""
    return [y for y, r in sorted((rows or {}).items()) if r.get("roe") is not None and r.get("roe_basis") == "end"]


def is_fin(t):
    import peers as pr_
    return pr_.fin_of(t)


def roe_rows(t, n=4):
    """金融業用：跟 recent() 同一份資料；本機 SEC／FinMind 列沒有淨利時（例如台股金控）改用 yfinance。回傳 ({年度: 列}, 來源)。"""
    rows, src = recent(t, n)
    if not any((r or {}).get("roe") is not None for r in (rows or {}).values()):
        y_ = yf_annual(t) or {}
        if any(r.get("roe") is not None for r in y_.values()):
            rows, src = {y: y_[y] for y in sorted(y_)[-n:]}, "yfinance 年報（約四年）"
    return rows, src


def yf_annual(t):
    try:
        import yfinance as yf
        tk = yf.Ticker(t)
        i = tk.income_stmt
    except Exception:
        return None
    try:
        b = tk.balance_sheet
    except Exception:
        b = None

    def bv(name, c):
        try:
            v = float(b.loc[name, c])
            return None if v != v else v
        except Exception:
            return None
    rows = {}
    for c in getattr(i, "columns", []):
        try:
            rv = float(i.loc["Total Revenue", c])
            oi, oi_adj = yf_oi(i, c)
            oi = float("nan") if oi is None else oi
            gp = float(i.loc["Gross Profit", c]) if "Gross Profit" in i.index else float("nan")
        except Exception:
            continue
        if rv != rv or rv == 0:
            continue
        y = c.year if c.month >= 6 else c.year - 1
        # 投入資本跟 SEC 版同口徑：權益＋有息負債（不含租賃）－現金
        e = bv("Stockholders Equity", c) if b is not None else None
        ic, dsrc = None, None
        if e is not None:
            ltd, cd = bv("Long Term Debt", c), bv("Current Debt", c)
            if ltd is None and cd is None:  # 兩欄都缺（2026-12-07 修）：改用 Total Debt 減租賃（VACN.SW 原本少算）；
                # Total Debt 也空白時，這一欄有股東權益，是 Yahoo 對沒借錢年度的寫法（MNST），當 0
                td = bv("Total Debt", c)
                dbt, dsrc = (max(td - (bv("Capital Lease Obligations", c) or 0), 0.0), "std") if td is not None else (0.0, "std")
            else:
                dbt, dsrc = (ltd or 0) + (cd or 0), "std"
            if dbt is not None:
                ic = e + dbt - (bv("Cash And Cash Equivalents", c) or 0)
        try:
            ni = float(i.loc["Net Income", c])
        except Exception:
            ni = None
        rows[y] = {"rev": rv, "gm": gp / rv * 100 if gp == gp else None, "om": oi / rv * 100 if oi == oi else None,
                   "roic": (oi * (1 - TAX) / ic * 100) if (oi == oi and ic and ic > 0) else None, "ic_neg": bool(ic is not None and ic <= 0),
                   "oi": oi if oi == oi else None, "oi_adj": oi_adj, "ic": ic, "debt_src": dsrc, "end": str(c.date()), **_roe(ni if ni == ni else None, e)}
    return _roe_fill(rows) or None


_cache = {}

# 顯示用：投入資本報酬率超過 100% 寫「>100%」、低於 −100% 寫「<−100%」（2026-12-07 持有人拍板）。只改給模型看的文字與圖表，計算與門檻用原值。
ROIC_CAP = 100.0
ROIC_CAP_NOTE = "投入資本報酬率超過 100% 或低於 −100% 一律寫「>100%」或「<−100%」：投入資本過小，數字不具比較意義"
CAP_MARKS = (">100%", "<−100%")


def has_cap(text):
    return any(m in text for m in CAP_MARKS)


def roic_clip(v):
    """畫圖用：夾在 ±ROIC_CAP。"""
    return max(min(v, ROIC_CAP), -ROIC_CAP)


def roic_pct(v, fmt="{0:.1f}%", none="—"):
    """v 是百分比數值（例如 45.8）。"""
    if v is None:
        return none
    return ">100%" if v > ROIC_CAP else "<−100%" if v < -ROIC_CAP else fmt.format(v)


def capped(r):
    """給模型看的 R：R1 裡超過 ±100% 的年度值、平均、最低換成「>100%」「<−100%」字串，並加 cap_note；原 dict 不動。"""
    if not r:
        return r
    import copy
    r = copy.deepcopy(r)
    r1 = r.get("R1_roic") or {}
    hit = False

    def c(v):
        nonlocal hit
        if isinstance(v, (int, float)) and abs(v) > ROIC_CAP:
            hit = True
            return roic_pct(v)
        return v
    r1["by_year"] = [[y, c(v)] for y, v in r1.get("by_year", [])]
    for k in ("avg_2016_2025", "min_2016_2025"):
        r1[k] = c(r1.get(k))
    sp = r1.get("since_profit") or {}
    for k in ("avg", "min"):
        if k in sp:
            sp[k] = c(sp[k])
    if hit:
        r1["cap_note"] = ROIC_CAP_NOTE
    return r


def annual(t):
    if t in _cache:
        return _cache[t]
    if re.search(r"\.(TW|TWO)$", t):
        a, src = tw_annual(t), "FinMind 年報"
    else:
        a, src = us_annual(t), "SEC 年報"
    if not a:
        a = yf_annual(t)
        src = "yfinance 年報（約四年）" + _adj_note(a)
    _cache[t] = (a, src)
    return a, src


def recent(t, n=4):
    """[p:roic] 與同業表共用：跟十年數字同一份資料、同一套口徑的最近 n 個會計年度。
    本機 SEC／FinMind 還沒有的較新年度（快取沒更新、或 2026 會計年度）用 yfinance 照同口徑補在後面。回傳 ({年度: 列}, 來源)。"""
    k = ("recent", t)
    if k not in _cache:
        a, src = annual(t)
        a = dict(a or {})
        if a and not src.startswith("yfinance"):
            last = max(a)
            new = {y: r for y, r in (yf_annual(t) or {}).items() if y > last}
            if new:
                a.update(new)
                _roe_fill(a)  # 補上的年度用本機最後一年當期初
                src += "＋yfinance（{0}）".format("、".join(str(y) for y in sorted(new))) + _adj_note(new)
        _cache[k] = (a, src)
    a, src = _cache[k]  # 快取存全部年度，回傳時才取最近 n 年（原本先呼叫的 n 會被沿用）
    return {y: a[y] for y in sorted(a)[-n:]}, src


def fy_end(end):
    """財年結束月（年, 月）：結帳日往前推 7 天再取，52／53 週制落在 1 月頭幾天的（例如 2022-01-01）算前一年 12 月、12 月頭幾天的算 11 月。"""
    import datetime as _dt
    d = _dt.date.fromisoformat(str(end)[:10]) - _dt.timedelta(days=7)
    return d.year, d.month


def fy_note(rows):
    """非 12 月結帳的公司：回傳「財年」註（rows 的 end 是結帳日）；12 月結帳回傳空字串。"""
    ends = [str(r.get("end")) for r in (rows or {}).values() if r.get("end")]
    ms = sorted({fy_end(e)[1] for e in ends})
    if not ends or ms == [12]:
        return ""
    e = max(ends)
    return "會計年度在 {0} 月結束，年份一律標財年（結束月所在年度，例如 {1} 結束的＝{2} 財年）".format(
        "、".join(str(m) for m in ms), e, fy_end(e)[0])


def _relabel(res, F):
    """compute 的輸出改標財年：內部鍵 y（fy_of 對齊用）→ F(y)＝結帳日所在年度。"""
    r1 = res["R1_roic"]
    res["years"] = [F(y) for y in res["years"]]
    r1["by_year"] = [[F(y), v] for y, v in r1["by_year"]]
    for k in ("ic_negative_years", "roe_end_years", "oi_proxy_years"):
        if k in r1:
            r1[k] = [F(y) for y in r1[k]]
    sp = r1.get("since_profit") or {}
    if "last_loss_year" in sp:
        sp["last_loss_year"] = F(sp["last_loss_year"])
    if "loss_run" in sp:
        sp["loss_run"] = [F(y) for y in sp["loss_run"]]
    if "years" in sp:
        sp["years"] = [F(y) for y in sp["years"]]
    for k in ("R2_om_minus_rival", "R5_growth_minus_rival", "me"):
        res[k] = {str(F(int(y))): v for y, v in res[k].items()}
    if isinstance(res["R3_downturn"], list):
        for d in res["R3_downturn"]:
            d["year"] = F(d["year"])
    return res


def _growth(rows, y):
    if not rows or y not in rows or y - 1 not in rows or not rows[y - 1]["rev"]:
        return None
    return (rows[y]["rev"] / rows[y - 1]["rev"] - 1) * 100


def _r(v):
    return None if v is None else round(v, 1)


def compute(t, peers):
    me, src = annual(t)
    if not me:
        return None
    fin = is_fin(t)
    if fin:
        me, src = roe_rows(t, n=99)
    key = "roe" if fin else "roic"
    rivals = [p for p in peers if p != t][:2]
    riv = {r: annual(r) for r in rivals}
    grp = {p: annual(p)[0] for p in peers if p != t}
    yrs = [y for y in sorted(me) if y >= 2012]
    lab = {y: fy_end(me[y]["end"])[0] if me[y].get("end") else y for y in yrs}  # 財年＝結束月所在年度
    if len(set(lab.values())) < len(lab):  # 改過結帳月、兩個年度撞同一年：退回對齊用的年份
        lab = {y: y for y in yrs}
    sh = max(set(lab[y] - y for y in yrs), key=list(lab[y] - y for y in yrs).count) if yrs else 0

    def F(y):
        return lab.get(y, y + sh)
    fyn = fy_note({y: me[y] for y in yrs})
    if fyn and sh:
        fyn += "。十年視窗是財年 {0}～{1}（欄位名 avg_2016_2025 照舊）；判準卡寫的日曆年份（2016～2025、2021～2022 成本大漲年）對應本檔財年要加 {2}".format(F(2016), F(2025), sh)
    if fyn:
        fyn += "。跟對手逐年比（R2、R5、下行年）用期間重疊最多的年度對齊"
    down = []
    for y in yrs:
        g = _growth(me, y)
        pg = sorted(x for x in (_growth(v, y) for v in grp.values() if v) if x is not None)
        pm = pg[len(pg) // 2] if pg else None
        if (g is not None and g <= -5) or (pm is not None and pm <= -5):
            if fin:  # 金融業不比營益率（SEC 路徑對銀行是稅前淨利加回利息費用的近似，沒有意義），改附股東權益報酬率前後
                e0, e1 = (me.get(y - 1) or {}).get("roe"), me[y].get("roe")
                down.append({"year": y, "rev_growth": _r(g), "peer_median_growth": _r(pm), "self_fell": bool(g is not None and g <= -5),
                             "roe_prev": _r(e0), "roe": _r(e1), "roe_change_pt": _r(e1 - e0) if e0 is not None and e1 is not None else None,
                             "roe_held": (e1 >= 5) if e1 is not None else None})  # 下行年股東權益報酬率 ≥5% 才算守住
                continue
            gm0, gm1 = (me.get(y - 1) or {}).get("gm"), me[y]["gm"]
            om0, om1 = (me.get(y - 1) or {}).get("om"), me[y]["om"]
            down.append({"year": y, "rev_growth": _r(g), "peer_median_growth": _r(pm), "self_fell": bool(g is not None and g <= -5),
                         "gm_prev": _r(gm0), "gm": _r(gm1), "gm_rel_drop_pct": _r((gm0 - gm1) / gm0 * 100) if gm0 and gm1 is not None else None,
                         "om_prev": _r(om0), "om": _r(om1),
                         "om_rel_drop_pct": _r((om0 - om1) / abs(om0) * 100) if om0 and om1 is not None else None})
    ro = [(y, me[y].get(key)) for y in yrs if me[y].get(key) is not None]
    last10 = [v for y, v in ro if y >= 2016]
    hint = False
    cap = is_captive(t) and not fin
    if last10 and not fin and not cap:  # 報酬率波動條件是投入資本報酬率專用，金融業、有金融子公司的不套用
        hint = (max(last10) - min(last10) > 25) or (min(last10) < 0 and max(last10) > 15)
    hint = hint or sum(1 for d in down if d["self_fell"]) >= 3
    r1 = {"by_year": [[y, _r(v)] for y, v in ro], "avg_2016_2025": _r(sum(last10) / len(last10)) if last10 else None,
          "min_2016_2025": _r(min(last10)) if last10 else None, "n_years": len(last10),
          "ic_negative_years": [y for y in yrs if me[y].get("ic_neg")] if not fin else [], "small_base": bool(last10 and min(last10) > 60) and not fin and not cap,
          "metric": key, **({"roe_end_years": roe_end_years({y: me[y] for y in yrs})} if fin else {}),
          "note": "營業利益×79%÷(權益＋有息負債－現金)，年底值；併購商譽大的公司會被壓低，改看營益率" if not fin else
          "金融業（銀行、券商、保險、健康保險）：" + ROE_NOTE + "。投入資本報酬率專用的門檻（small_base：最低超過 60% 改看營益率；cyclical_hint 的報酬率波動條件）不套用"}
    if cap:
        r1["captive"], r1["returns_check"] = True, CAPTIVE_NA
        r1["note"] += "。" + CAPTIVE_NOTE + "；投入資本報酬率專用的門檻（small_base、cyclical_hint 的報酬率波動條件）不套用，判準卡的報酬率檢查記「" + CAPTIVE_NA + "」"
    pxy = [y for y in yrs if me[y].get("oi_proxy")] if not fin else []
    if pxy:  # 年報沒標營業利益的年度用稅前淨利＋利息費用近似（2026-12-08 起在 moat_long.md 標明口徑）
        r1["oi_proxy_years"] = pxy
    dn = "" if fin else debt_note({y: me[y] for y in yrs}, t)
    if dn:
        r1["debt_note"] = dn  # 有息負債來源註（合計科目含融資租賃、改用 yfinance、有息負債缺、金融子公司），已標財年
    # 虧損後轉盈的公司：最後一個營業虧損年之後的年度另算（判準卡「轉盈年份」條用，11-30 持有人選）
    # 2026-12-07 持有人拍板：中途小賺也算（HOOD 2020 小賺、2021～2023 虧、2024 起賺）——最近一段虧損連續兩年以上、
    # 而且這段之前（2016 起）的獲利年數不多於這段虧損年數，就從之後第一個獲利年起算。
    # 循環股中途虧損照舊不另算：只虧一年（MU 2023），或虧兩年但之前賺了好幾年（UAL 2016～2019 賺、2020～2021 虧）
    pl = "ni" if fin else "om"  # 金融業用淨利判虧損（不比營益率）
    loss = [y for y in yrs if 2016 <= y <= 2025 and me[y].get(pl) is not None and me[y][pl] < 0]
    last = max(y for y in yrs if y <= 2025) if any(y <= 2025 for y in yrs) else None
    early = bool(loss) and not any(2016 <= y < max(loss) and me[y].get(pl) is not None and me[y][pl] >= 0 for y in yrs)
    S = max(loss) if loss else None
    while S is not None and S - 1 in me and me[S - 1].get(pl) is not None and me[S - 1][pl] < 0:
        S -= 1  # 最近一段連續虧損的第一年
    mid = bool(loss) and max(loss) - S >= 1 and \
        sum(1 for y in yrs if 2016 <= y < S and me[y].get(pl) is not None and me[y][pl] >= 0) <= max(loss) - S + 1
    if (early or mid) and last is not None and (me[last].get(pl) or 0) > 0:
        L = max(loss)
        post = [(y, v) for y, v in ro if L < y <= 2025]
        pv = [v for _, v in post]
        r1["since_profit"] = {"last_loss_year": L, "loss_run": [S, L], "years": [y for y, _ in post], "n_years": len(pv),
                              "avg": _r(sum(pv) / len(pv)) if pv else None, "min": _r(min(pv)) if pv else None}
    elif loss and not (last is not None and (me[last].get(pl) or 0) > 0):  # 看最近一年：還在虧才標仍為負；虧損不連續、最近一年已賺的不另算
        r1["since_profit"] = {"last_loss_year": max(loss), "still_losing": True}
    alt23 = None
    if fin and not down and yrs:  # 金融業未經下行：改看 2023 年（升息、區域銀行危機）股東權益報酬率，同樣 ≥5% 才算守住（2026-12-07 持有人拍板）
        e = (me.get(2023) or {}).get("roe")
        alt23 = {"year": F(2023), "basis": "未經下行，改看 2023 年升息與銀行危機年", "roe": _r(e),
                 "roe_held": (e >= 5) if e is not None else None}  # 2023 沒資料：roe_held 為 None，照缺資料處理
    riv_om = {} if fin else {r: v for r, v in riv.items() if not is_fin(r)}  # 金融業不比營益率：本檔是金融業不算，對手是金融業也不放
    R2 = {str(y): {r: _r(me[y]["om"] - v[0][y]["om"]) for r, v in riv_om.items()
                   if v[0] and y in v[0] and v[0][y]["om"] is not None and me[y]["om"] is not None} for y in yrs}
    if fin:  # 金融業的有效規模看股東權益報酬率不長期落後對手：R2 改成股東權益報酬率減直接對手（對手用同一套算法）
        riv_roe = {r: roe_rows(r, n=99)[0] or {} for r in rivals}
        R2 = {str(y): {r: _r(me[y]["roe"] - v[y]["roe"]) for r, v in riv_roe.items()
                       if y in v and v[y].get("roe") is not None and me[y].get("roe") is not None} for y in yrs}
    R5 = {str(y): {r: _r(_growth(me, y) - _growth(v[0], y)) for r, v in riv.items()
                   if _growth(v[0], y) is not None and _growth(me, y) is not None} for y in yrs}
    r1["window"] = ("財年 " if fyn else "") + "{0}～{1}".format(F(2016), F(2025))
    return _relabel({"ticker": t, "source": src, "fin": fin, "fy_note": fyn, "rivals": rivals, "rival_sources": {r: v[1] for r, v in riv.items()},
            "peer_group_for_downturn": sorted(k for k, v in grp.items() if v), "cyclical_hint": bool(hint),
            "years": [yrs[0], yrs[-1]] if yrs else [],
            "R1_roic": r1,
            "R2_om_minus_rival": {k: v for k, v in R2.items() if v},
            **({"R2_metric": "roe", "R2_note": "金融業不比營益率：本檔是金融業，R2 改成股東權益報酬率減直接對手（百分點）"} if fin else
               {"R2_note": "金融業不比營益率：對手 " + "、".join(r for r in riv if r not in riv_om) + " 是金融業，不放進 R2"} if len(riv_om) < len(riv) else {}),
            "R3_downturn": down or "未經下行（{0}～{1} 本檔與同業中位數營收都沒有年減 5% 以上）".format(F(yrs[0]), F(yrs[-1])) if yrs else "沒有年度資料",
            **({"R3_alt_2023": alt23} if alt23 else {}),
            "R5_growth_minus_rival": {k: v for k, v in R5.items() if v},
            "me": {str(y): ({"rev_growth": _r(_growth(me, y)), "roe": _r(me[y].get("roe"))} if fin else
                            {"rev_growth": _r(_growth(me, y)), "gm": _r(me[y]["gm"]), "om": _r(me[y]["om"])}) for y in yrs}}, F)


def _span(ys):
    """[2012, 2013, 2014, 2016] → 「2012～2014、2016」。"""
    out, ys = [], sorted(ys)
    for y in ys:
        if out and y == out[-1][1] + 1:
            out[-1][1] = y
        else:
            out.append([y, y])
    return "、".join(str(a) if a == b else "{0}～{1}".format(a, b) for a, b in out)


def to_md(r):
    L = ["## [p:moat_long] 護城河十年財報數字（程式用{0}算，{3}{1}～{2}）".format(r["source"], *(r["years"] or ["", ""]), "財年 " if r.get("fy_note") else ""), ""]
    if r.get("fy_note"):
        L.append("- " + r["fy_note"])
    r1 = r["R1_roic"]
    q = lambda v: roic_pct(v, "{0}%", "None%")  # noqa: E731
    nm = "股東權益報酬率" if r1.get("metric") == "roe" else "投入資本報酬率"
    if r1.get("metric") == "roe":
        L.append("- 金融業不算投入資本報酬率，報酬率一律是" + ROE_NOTE + "；投入資本報酬率專用的門檻不套用")
        if r1.get("roe_end_years"):
            L.append("- " + "、".join(str(y) for y in r1["roe_end_years"]) + " 年沒有期初股東權益，用年底餘額")
    L.append("- {3} {4} 平均 {0}，最低 {1}（{2} 年有值）".format(q(r1["avg_2016_2025"]), q(r1["min_2016_2025"]), r1["n_years"], nm, r1.get("window", "2016～2025")))
    sp = r1.get("since_profit")
    pn = "淨利" if r1.get("metric") == "roe" else "營業"  # 金融業用淨利判虧損
    if sp and not sp.get("still_losing"):
        lr = sp.get("loss_run") or [sp["last_loss_year"]] * 2
        run_ = "{0}～{1} 連續{2}虧損".format(lr[0], lr[1], pn) if lr[0] != lr[1] else "最後" + pn + "虧損年 {0}".format(lr[1])
        L.append(("- 轉盈後（" + run_ + "之後）" + nm + "：{0} 年有值，平均 {1}，最低 {2}").format(sp["n_years"], q(sp["avg"]), q(sp["min"])))
    elif sp:
        L.append(("- 最近一年" + ("淨利" if pn == "淨利" else "營業利益") + "仍為負（最後" + pn + "虧損年 {0}）").format(sp["last_loss_year"]))
    L.append("- 逐年" + nm + "：" + "、".join("{0} 年 {1}".format(y, q(v)) for y, v in r1["by_year"]))
    w0 = re.search(r"\d{4}", r1.get("window") or "")
    if w0 and r["years"] and r["years"][0] > int(w0.group()) and not r["source"].startswith("yfinance"):
        L.append("- 資料缺口：年報數字從 {0} 年起才有（上市或開始申報年報較晚），十年視窗裡 {1} 年沒有資料".format(
            r["years"][0], _span(list(range(int(w0.group()), r["years"][0])))))
    if r1.get("oi_proxy_years"):
        L.append("- 營業利益口徑：" + _span(r1["oi_proxy_years"])
                 + " 年年報沒標營業利益，改用稅前淨利加回利息費用近似（含業外收支、權益法收益），這些年度的營益率與投入資本報酬率都用這個近似值")
    if r1.get("debt_note"):
        L.append("- 投入資本的有息負債：" + r1["debt_note"])
    if r1.get("captive"):
        L.append("- 本檔有專屬金融子公司，投入資本報酬率門檻不套用：報酬率檢查記「" + CAPTIVE_NA + "」，不記紅燈")
    if capped(r)["R1_roic"].get("cap_note"):
        L.append("- " + ROIC_CAP_NOTE)
    L.append("- 直接對手：" + "、".join(r["rivals"]) + "；下行年比較的同業：" + "、".join(r["peer_group_for_downturn"]))
    if isinstance(r["R3_downturn"], list):
        for d in r["R3_downturn"]:
            if "roe_prev" in d:
                L.append("- 下行年 {year}：本檔營收 {rev_growth}%、同業中位數 {peer_median_growth}%；股東權益報酬率 {roe_prev}% → {roe}%"
                         "（變動 {roe_change_pt} 個百分點；金融業不比營益率）".format(**d)
                         + {True: "；不低於 5%，守住", False: "；低於 5%，沒守住"}.get(d.get("roe_held"), ""))
                continue
            L.append("- 下行年 {year}：本檔營收 {rev_growth}%、同業中位數 {peer_median_growth}%；毛利率 {gm_prev}% → {gm}%（相對掉 {gm_rel_drop_pct}%），"
                     "營益率 {om_prev}% → {om}%".format(**d))
    else:
        L.append("- " + r["R3_downturn"])
        a = r.get("R3_alt_2023")
        if a:
            L.append("- " + a["basis"] + "：{0} 年股東權益報酬率 ".format(a["year"])
                     + ({True: "{0}%；不低於 5%，守住", False: "{0}%；低於 5%，沒守住"}.get(a["roe_held"], "沒有資料").format(a["roe"])))
    if r.get("fin"):
        L.append("- 逐年本檔：" + "；".join("{0} 年營收成長 {1}%、股東權益報酬率 {2}".format(y, v["rev_growth"], q(v["roe"])) for y, v in r["me"].items()))
    else:
        L.append("- 逐年本檔：" + "；".join("{0} 年營收成長 {1}%、毛利率 {2}%、營益率 {3}%".format(y, v["rev_growth"], v["gm"], v["om"]) for y, v in r["me"].items()))
    if r.get("R2_note"):
        L.append("- " + r["R2_note"])
    for y, v in r["R2_om_minus_rival"].items():
        L.append("- {0} 年{1}減對手：".format(y, "股東權益報酬率" if r.get("R2_metric") == "roe" else "營益率") + "、".join("{0} {1} 個百分點".format(k, x) for k, x in v.items()))
    return "\n".join(L) + "\n"


def build(run_dir, t, peers):
    run_dir = Path(run_dir)
    r = compute(t, list(peers))
    if not r:
        return None
    (run_dir / "moat_long.json").write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    (run_dir / "moat_long.md").write_text(to_md(r), encoding="utf-8")
    return r


def peers_of(run_dir, t):
    pj = Path(run_dir) / "peers.json"
    if not pj.exists():
        return []
    return [k for k in json.loads(pj.read_text(encoding="utf-8")).get("data", {}) if k != t]


if __name__ == "__main__":
    # 用法：python3 moat_long.py RUN_DIR TICKER → 寫 moat_long.json／.md 並印出摘要
    rd, tk = sys.argv[1], sys.argv[2]
    res = build(rd, tk, peers_of(rd, tk))
    print(to_md(res) if res else "（本檔沒有年度財報資料）")
