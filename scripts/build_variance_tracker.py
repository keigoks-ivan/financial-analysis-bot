#!/usr/bin/env python3
"""承保差異追蹤器 — variance vs underwriting（Phase 3）.

把每份 v13/v14 DD 在 dd-meta 寫下的「承保 Base EPS 路徑」（base_eps_path）拿去對照
**當下的分析師共識 EPS**（yfinance earnings_estimate），量化「市場對未來 EPS 的預估
已經比我們當初承保時漂移了多少」。漂移向下＝共識在下修、我們的 thesis 開始被市場質疑；
漂移向上＝正向修正、無需示警。

核心設計：**以財年截止「日期」對齊，永不以標籤字串對齊**。不同公司 FY 標籤含義不同
（NVDA fy_end_month=1，FY27 → 截止 2027-01；MSFT fy_end_month=6，FY2026 → 截止
2026-06；行事曆年公司 FY26 → 2026-12）。yfinance 的 0y（本財年）／+1y（次財年）共識
以其財年截止日對齊到 base_eps_path 中截止日相符（±45 天）的那一筆；對不上的 FY 條目
（例如超出 +1y 視野的 FY+2）→ 記入 skipped，附原因，絕不外推。

輸出：docs/catalyst/variance.json
  {
    "generated_at": <Asia/Taipei ISO>,
    "coverage": {"with_base_path": N, "rows": M, "skipped": K},
    "rows": [ {ticker, fy_label, fy_end, base_eps, consensus_eps,
               actual_eps_ttd, drift_pct, flag, eps_basis, currency,
               financial_currency, currency_suspect, basis_mismatch,
               dd_file}, ... ],
    "skipped": [ {ticker, fy_label?, reason}, ... ]
  }

旗標（flag）閾值：
  🟢   |drift| ≤ 5           共識貼合承保 Base
  🟢↑  drift > +5            共識上修（正向，不示警）
  🟡   -15 ≤ drift < -5      共識下修，留意
  🔴   drift < -15           共識大幅下修，thesis 漂移
  ⚪   幣別待確認             financialCurrency ≠ eps_basis 幣別且 |drift| > 10%
                             → 疑似幣別錯配（如 ONON：yfinance 共識為 CHF、承保為
                             USD），排除於 🔴/🟡 語義，交人工確認。ADR（如 TSM
                             financialCurrency=TWD 但共識為 ADR-USD）drift 小，
                             不受此規則影響、維持正常旗標。

誠實失敗：yfinance estimate 缺失／空 → 該檔記 skipped，不外推、不捏造。

2026-12-14 口徑修正（幣別換算＋拆股調整＋口徑偵測）：
  · 承保幣別：eps_basis 編碼尾碼（gaap-twd）優先；新版 dd-meta 的 eps_basis 是中文
    自由文字（「IFRS 稀釋 EPS（新台幣）…」），舊碼 _parse_basis 解不出 → currency 空白
    → 幣別偵測永遠不觸發。改以掛牌地推定（.TW/.TWO/四碼→TWD、.T→JPY、.KL→MYR…），
    依 2026-12 對全部有 base_eps_path 的 DD 盤點，與承保路徑實際幣別全數一致（AENA／
    ASML／TSM 等文字提到歐元／台幣的只是 FY2025A 基期，E 年度仍為美元）。
  · 共識幣別：yfinance earnings_estimate 自帶 `currency` 欄（例 6805.TW 共識為 USD，
    financialCurrency 卻是 TWD）。不同於承保幣別時以 yfinance `{共識}{承保}=X` 收盤匯率
    換算；consensus_eps 寫換算後值，原值留 consensus_eps_raw／consensus_currency／fx_rate。
    取不到匯率 → 不換算、currency_suspect=True（⚪）。
    例外：eps_basis 寫明 E 年度取自 yfinance 共識（且無編碼幣別）→ 承保幣別＝共識幣別，
    不換算（例 SU 巴黎掛牌、共識 EUR）。
  · 拆股：DD 日期之後（含）到今天的 yfinance splits 累乘成 split_factor，base_eps 除以
    它（例 SNDK 2026-11-20 8 拆 1，DD 2026-11-02 承保 226.74 → 28.34）；原值留
    base_eps_raw。
  · 口徑：yfinance earnings_estimate `methodology`（gaap／normalized）對照承保口徑
    （編碼前綴或文字：GAAP vs 非 GAAP／non-GAAP／調整後），兩邊都明確且不同 →
    basis_mismatch。文字同時提兩者（mixed）或只寫 IFRS → 不判定，不標。
  · 殘差偵測：換算、調整後 |drift| 仍 > 60%，且「承保÷共識」比值 ≈ 承保幣別對美元匯率
    （±10%）→ currency_suspect；≈ 2–50 的整數或其倒數（±3%）→ scale_suspect（疑似未
    處理的拆併股／單位）。兩者皆標 ⚪、不進 🔴/🟡 語義。

Usage:
  python3 scripts/build_variance_tracker.py
  python3 scripts/build_variance_tracker.py --dry-run
"""
from __future__ import annotations

import argparse
import calendar
import json
import logging
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

try:
    import yfinance as yf
except ImportError:
    import subprocess
    subprocess.check_call([sys.executable, "-m", "pip", "install",
                           "yfinance>=0.2.40", "-q"])
    import yfinance as yf

logging.getLogger("yfinance").setLevel(logging.CRITICAL)
logging.getLogger("urllib3").setLevel(logging.CRITICAL)

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
from dd_meta_reader import iter_dd_metas, latest_per_ticker  # noqa: E402

try:
    from dd_screener_quality import EU_SUFFIX_MAP
except ImportError:
    EU_SUFFIX_MAP: dict[str, str] = {}

DD_DIR = ROOT / "docs" / "dd"
OUT_DIR = ROOT / "docs" / "catalyst"
VARIANCE_JSON = OUT_DIR / "variance.json"
QUARTERLY_JSON = ROOT / "docs" / "screener" / "quarterly.json"

TAIPEI = timezone(timedelta(hours=8))
ALIGN_TOLERANCE_DAYS = 45          # FY 截止日對齊容差


# ── small utils ───────────────────────────────────────────────────────────────
def _now_taipei_iso() -> str:
    return datetime.now(TAIPEI).isoformat(timespec="seconds")


def _month_end(year: int, month: int) -> date:
    return date(year, month, calendar.monthrange(year, month)[1])


def _plus_one_year(d: date) -> date:
    """同月同「月底」往後推一年（避開閏日問題）。"""
    return _month_end(d.year + 1, d.month)


def _yf_ticker_for(dd_ticker: str) -> str:
    return f"{dd_ticker}{EU_SUFFIX_MAP[dd_ticker]}" if dd_ticker in EU_SUFFIX_MAP else dd_ticker


def _fy_label_year(label: str) -> Optional[int]:
    """FY26 → 2026、FY2026 → 2026。回傳財年「截止所在」的行事曆年。"""
    digits = "".join(ch for ch in str(label) if ch.isdigit())
    if not digits:
        return None
    try:
        n = int(digits)
    except ValueError:
        return None
    if n < 100:            # 兩位數 → 2000+
        return 2000 + n
    return n


def _parse_basis(eps_basis: str) -> tuple[str, str]:
    """'non-gaap-usd' → ('non-gaap', 'usd')；'gaap-usd' → ('gaap', 'usd')。"""
    eb = (eps_basis or "").strip().lower()
    if not eb:
        return "", ""
    parts = eb.rsplit("-", 1)
    if len(parts) == 2 and len(parts[1]) == 3:   # 尾碼像 usd/twd/jpy
        return parts[0], parts[1]
    return eb, ""


def _flag_for(drift: float) -> str:
    if drift > 5:
        return "🟢↑"
    if abs(drift) <= 5:
        return "🟢"
    if -15 <= drift < -5:
        return "🟡"
    return "🔴"           # drift < -15


# ── 幣別／拆股／口徑（2026-12-14）────────────────────────────────────────────
LISTING_CURRENCY_BY_SUFFIX = (
    (".TWO", "twd"), (".TW", "twd"), (".T", "jpy"), (".KL", "myr"), (".HK", "hkd"),
    (".KS", "krw"), (".KQ", "krw"), (".SS", "cny"), (".SZ", "cny"), (".L", "gbp"),
    (".PA", "eur"), (".AS", "eur"), (".MC", "eur"), (".DE", "eur"), (".MI", "eur"),
    (".SW", "chf"), (".CO", "dkk"), (".ST", "sek"),
)
RESIDUAL_DRIFT_PCT = 60.0     # 換算／拆股調整後仍超過此值才做比值殘差偵測
FX_MATCH_TOL = 0.10
SPLIT_MATCH_TOL = 0.03

_FX_CACHE: dict[tuple[str, str], Optional[float]] = {}


def _listing_currency(dd_ticker: str) -> str:
    t = dd_ticker.upper()
    for suf, ccy in LISTING_CURRENCY_BY_SUFFIX:
        if t.endswith(suf):
            return ccy
    if t.isdigit() and len(t) == 4:
        return "twd"
    return "usd"


def _base_currency(dd_ticker: str, eps_basis: str) -> tuple[str, str]:
    """(幣別, 來源)：eps_basis 編碼尾碼優先，否則掛牌地。"""
    _t, coded = _parse_basis(eps_basis)
    if coded:
        return coded, "eps_basis"
    return _listing_currency(dd_ticker), "listing"


# eps_basis 寫明 E 年度直接取自 yfinance 共識 → 承保值與共識同源同幣別（例 SU：
# 巴黎掛牌、yfinance 共識為 EUR；掛牌地推定會誤判成 USD 而多換一次匯率）
_YF_CONSENSUS_RE = re.compile(
    r"yfinance\s*(分析師)?\s*共識|共識取(自)?\s*yfinance|yfinance\s*平均")

_NONGAAP_RE = re.compile(r"non[\s-]?gaap|非\s*gaap|調整後|adjusted|normalized", re.I)
_NONGAAP_NEG_RE = re.compile(r"(沒有|不報|無|未報)\s*(non[\s-]?gaap|非\s*gaap)", re.I)
_GAAP_RE = re.compile(r"(?<![a-z\-])gaap", re.I)


def _base_basis(eps_basis: str) -> str:
    """'gaap' | 'non-gaap' | 'mixed' | ''（不判定）。"""
    eb = (eps_basis or "").strip()
    low = eb.lower()
    if low.startswith("non-gaap"):
        return "non-gaap"
    if low.startswith("gaap"):
        return "gaap"
    txt = _NONGAAP_NEG_RE.sub(" ", eb)
    has_non = bool(_NONGAAP_RE.search(txt))
    # 去掉非 GAAP 字樣後若仍見 GAAP → 有 GAAP 口徑描述
    has_gaap = bool(_GAAP_RE.search(_NONGAAP_RE.sub(" ", txt)))
    if has_non and has_gaap:
        return "mixed"
    if has_non:
        return "non-gaap"
    if has_gaap:
        return "gaap"
    return ""


def _basis_mismatch(base_basis: str, cons_method: Optional[str]) -> bool:
    if base_basis not in ("gaap", "non-gaap") or not cons_method:
        return False
    cons = "gaap" if cons_method == "gaap" else "non-gaap"   # normalized ≈ non-GAAP
    return base_basis != cons


def _fx_rate(src: str, dst: str) -> Optional[float]:
    """1 單位 src = ? dst（yfinance `{SRC}{DST}=X` 最近收盤）。"""
    src, dst = src.lower(), dst.lower()
    if src == dst:
        return 1.0
    key = (src, dst)
    if key in _FX_CACHE:
        return _FX_CACHE[key]
    rate = None
    try:
        h = yf.Ticker(f"{src.upper()}{dst.upper()}=X").history(period="10d")
        if h is not None and not h.empty:
            v = float(h["Close"].dropna().iloc[-1])
            rate = v if v > 0 else None
    except Exception:
        rate = None
    _FX_CACHE[key] = rate
    return rate


def _split_factor(splits, after: Optional[date], today: date) -> float:
    """after（不含）至 today（含）之間的拆股累乘倍數；無 → 1.0。"""
    if splits is None or after is None or len(splits) == 0:
        return 1.0
    f = 1.0
    for ts, ratio in splits.items():
        try:
            d = ts.date()
            r = float(ratio)
        except Exception:
            continue
        if after < d <= today and r > 0:
            f *= r
    return f


def _ratio_suspect(base: float, cons: float, base_ccy: str) -> tuple[bool, bool]:
    """殘差偵測 → (currency_suspect, scale_suspect)。"""
    if not base or not cons or base <= 0 or cons <= 0:
        return False, False
    r = base / cons
    cur = False
    if base_ccy != "usd":
        fx = _fx_rate("usd", base_ccy)
        if fx and (abs(r / fx - 1) <= FX_MATCH_TOL or abs(r * fx - 1) <= FX_MATCH_TOL):
            cur = True
    scale = False
    for x in (r, 1 / r):
        n = round(x)
        if 2 <= n <= 50 and abs(x / n - 1) <= SPLIT_MATCH_TOL:
            scale = True
    return cur, scale and not cur


# ── yfinance consensus ────────────────────────────────────────────────────────
def _fetch_consensus(dd_ticker: str) -> Optional[dict]:
    """回傳 {'0y': avg|None, '+1y': avg|None, 'next_fy_end': date|None,
    'financial_currency': str|None}；estimate 完全取不到 → None（誠實失敗，
    交由 caller 記 skipped）。"""
    yft = _yf_ticker_for(dd_ticker)
    try:
        tk = yf.Ticker(yft)
        ee = tk.earnings_estimate
    except Exception:
        return None
    if ee is None or getattr(ee, "empty", True):
        return None

    out: dict = {"0y": None, "+1y": None, "next_fy_end": None,
                 "financial_currency": None, "est_currency": {}, "methodology": {},
                 "splits": None}
    for row_label in ("0y", "+1y"):
        try:
            if row_label in ee.index:
                rowv = ee.loc[row_label]
                val = rowv.get("avg")
                if val is not None and float(val) > 0:
                    out[row_label] = round(float(val), 4)
                c = rowv.get("currency") if "currency" in ee.columns else None
                if isinstance(c, str) and c.strip():
                    out["est_currency"][row_label] = c.strip().lower()
                m = rowv.get("methodology") if "methodology" in ee.columns else None
                if isinstance(m, str) and m.strip():
                    out["methodology"][row_label] = m.strip().lower()
        except Exception:
            pass
    try:
        out["splits"] = tk.splits
    except Exception:
        out["splits"] = None
    if out["0y"] is None and out["+1y"] is None:
        return None

    # 本財年（0y）截止日 = yfinance nextFiscalYearEnd（權威）
    # 財報幣別 financialCurrency（幣別錯配偵測用）— 同一次 info 呼叫一併快取
    try:
        info = tk.info
        nf = info.get("nextFiscalYearEnd")
        if nf:
            out["next_fy_end"] = datetime.utcfromtimestamp(int(nf)).date()
        fc = info.get("financialCurrency")
        if fc:
            out["financial_currency"] = str(fc).strip().lower()
    except Exception:
        pass
    return out


def _fallback_current_fy_end(fy_end_month: int, today: date) -> date:
    """yfinance 未給 nextFiscalYearEnd 時，用 fy_end_month 推「本財年截止日」。
    容許截止日已過但年報尚未發布（最多約 100 天前）。"""
    for y in range(today.year - 1, today.year + 3):
        e = _month_end(y, fy_end_month)
        if e + timedelta(days=100) >= today:
            return e
    return _month_end(today.year, fy_end_month)


# ── actual EPS TTD from quarterly.json（display-only, nullable） ───────────────
def _load_quarterly() -> dict:
    if not QUARTERLY_JSON.exists():
        return {}
    try:
        return json.loads(QUARTERLY_JSON.read_text(encoding="utf-8")).get("tickers", {}) or {}
    except (json.JSONDecodeError, OSError):
        return {}


_Q_END_MONTH = {1: 3, 2: 6, 3: 9, 4: 12}


def _quarter_end_date(period: str) -> Optional[date]:
    """'2026Q1' → 2026-03-31（以標籤所在行事曆季末近似；display-only）。"""
    try:
        y, q = period.split("Q")
        return _month_end(int(y), _Q_END_MONTH[int(q)])
    except Exception:
        return None


def _actual_eps_ttd(qrec: Optional[dict], fy_end: date) -> Optional[float]:
    """加總落在財年窗（截止 fy_end 的近 12 個月，尾端寬放 45 天）內、已揭露的季度 EPS。
    近似對齊（標籤為行事曆季），行事曆年財年最準；display-only、可為 null。"""
    if not qrec:
        return None
    end_pad = fy_end + timedelta(days=ALIGN_TOLERANCE_DAYS)
    total, hits = 0.0, 0
    for q in qrec.get("quarters") or []:
        eps = q.get("eps_diluted")
        if eps is None:
            continue
        qe = _quarter_end_date(q.get("period", ""))
        if qe is None:
            continue
        if end_pad - timedelta(days=365) < qe <= end_pad:
            total += float(eps)
            hits += 1
    if hits == 0:
        return None
    return round(total, 4)


# ── per-ticker variance rows ──────────────────────────────────────────────────
def build_rows(meta: dict, path: Path, quarterly: dict, today: date,
               rows: list, skipped: list) -> None:
    ticker = meta["ticker"]
    base_path = meta.get("base_eps_path") or {}
    fy_end_month = meta.get("fy_end_month")
    eps_basis = meta.get("eps_basis") or ""
    currency, currency_source = _base_currency(ticker, eps_basis)
    base_basis = _base_basis(eps_basis)
    try:
        dd_date = datetime.strptime(str(meta.get("date", ""))[:10], "%Y-%m-%d").date()
    except ValueError:
        dd_date = None

    if not isinstance(fy_end_month, int) or not (1 <= fy_end_month <= 12):
        skipped.append({"ticker": ticker,
                        "reason": f"fy_end_month 缺失或不合法：{fy_end_month!r}"})
        return

    cons = _fetch_consensus(ticker)
    if cons is None:
        skipped.append({"ticker": ticker,
                        "reason": "yfinance earnings_estimate 缺失／空 — 略過（不外推）"})
        return

    e0 = cons.get("next_fy_end") or _fallback_current_fy_end(fy_end_month, today)
    e1 = _plus_one_year(e0)
    # (共識端截止日, avg, 標籤) — 只放取得到 avg 的
    periods = []
    if cons.get("0y") is not None:
        periods.append((e0, cons["0y"], "0y"))
    if cons.get("+1y") is not None:
        periods.append((e1, cons["+1y"], "+1y"))

    qrec = quarterly.get(ticker)

    for fy_label, base_eps in base_path.items():
        y = _fy_label_year(fy_label)
        if y is None or base_eps in (None, 0):
            skipped.append({"ticker": ticker, "fy_label": fy_label,
                            "reason": f"FY 標籤或 base EPS 不可用：{fy_label!r}={base_eps!r}"})
            continue
        fy_end = _month_end(y, fy_end_month)
        # 以截止日對齊到 0y / +1y 共識
        match = None
        for pend, avg, plabel in periods:
            if abs((pend - fy_end).days) <= ALIGN_TOLERANCE_DAYS:
                match = (avg, plabel)
                break
        if match is None:
            skipped.append({"ticker": ticker, "fy_label": fy_label,
                            "reason": "無可對齊之共識期（超出 yfinance 0y/+1y 視野）"})
            continue

        consensus_raw, plabel = match
        base_raw = float(base_eps)

        # ── 拆股：DD 日之後發生的拆股，把承保 EPS 換成現行股數口徑 ──
        split_factor = _split_factor(cons.get("splits"), dd_date, today)
        base_f = base_raw / split_factor

        # ── 幣別：共識幣別取 earnings_estimate 自帶 currency 欄 ──
        fin_cur = cons.get("financial_currency")
        cons_ccy = (cons.get("est_currency") or {}).get(plabel)
        if currency_source == "listing" and cons_ccy and _YF_CONSENSUS_RE.search(eps_basis):
            currency, currency_source = cons_ccy, "yfinance_consensus"
        fx = None
        currency_suspect = False
        consensus_f = float(consensus_raw)
        if cons_ccy and currency and cons_ccy != currency:
            fx = _fx_rate(cons_ccy, currency)
            if fx:
                consensus_f = consensus_f * fx
            else:
                currency_suspect = True      # 幣別不同但取不到匯率 → 不比
        drift = round((consensus_f - base_f) / base_f * 100, 1)

        if not cons_ccy:
            # 舊規則（estimate 沒給幣別時的保底）：financialCurrency 不同且 |drift| > 10%
            currency_suspect = currency_suspect or bool(
                fin_cur and currency and fin_cur != currency and abs(drift) > 10)

        # ── 殘差：調整後仍大幅偏離且比值像匯率／拆股倍數 → 口徑錯，不當真訊號 ──
        scale_suspect = False
        if abs(drift) > RESIDUAL_DRIFT_PCT and not currency_suspect:
            cur_s, scale_suspect = _ratio_suspect(base_f, consensus_f, currency)
            currency_suspect = currency_suspect or cur_s

        cons_method = (cons.get("methodology") or {}).get(plabel)
        basis_mismatch = _basis_mismatch(base_basis, cons_method)
        if not cons_method and eps_basis.strip().lower().startswith("gaap"):
            basis_mismatch = True            # 舊規則保底

        flag = "⚪" if (currency_suspect or scale_suspect) else _flag_for(drift)

        rows.append({
            "ticker": ticker,
            "fy_label": fy_label,
            "fy_end": fy_end.strftime("%Y-%m"),
            "base_eps": round(base_f, 4),
            "consensus_eps": round(consensus_f, 4),
            "actual_eps_ttd": _actual_eps_ttd(qrec, fy_end),
            "drift_pct": drift,
            "flag": flag,
            "eps_basis": eps_basis,
            "currency": currency,
            "currency_source": currency_source,
            "financial_currency": fin_cur,
            "consensus_currency": cons_ccy,
            "consensus_eps_raw": round(float(consensus_raw), 4),
            "fx_rate": round(fx, 6) if fx else None,
            "base_eps_raw": round(base_raw, 4),
            "split_factor": round(split_factor, 6),
            "base_basis": base_basis,
            "consensus_methodology": cons_method,
            "currency_suspect": currency_suspect,
            "scale_suspect": scale_suspect,
            "basis_mismatch": basis_mismatch,
            "dd_file": f"/dd/{path.name}",
        })


# ── main ──────────────────────────────────────────────────────────────────────
def build(dry_run: bool = False) -> int:
    print(f"=== Variance-tracker build · {_now_taipei_iso()} ===\n")
    today = date.today()

    metas = [m for _, m in iter_dd_metas(DD_DIR)]
    v = [m for m in metas if str(m.get("schema", "")).startswith(("v13", "v14", "v15"))]
    # latest_per_ticker 只回 meta；需要 path，故自行對 (path, meta) 去重
    latest_meta = latest_per_ticker(v)
    latest_tickers = {m["ticker"]: m["date"] for m in latest_meta}
    latest_pairs: dict[str, tuple[Path, dict]] = {}
    for path, meta in iter_dd_metas(DD_DIR):
        if not str(meta.get("schema", "")).startswith(("v13", "v14", "v15")):
            continue
        t, d = meta.get("ticker"), meta.get("date")
        if t and latest_tickers.get(t) == d:
            latest_pairs[t] = (path, meta)

    with_base = [(p, m) for p, m in latest_pairs.values() if m.get("base_eps_path")]
    with_base.sort(key=lambda pm: pm[1]["ticker"])
    print(f"  v13/v14 latest-per-ticker = {len(latest_pairs)}；"
          f"其中有 base_eps_path = {len(with_base)}\n")

    quarterly = _load_quarterly()
    rows: list = []
    skipped: list = []

    for i, (path, meta) in enumerate(with_base, 1):
        print(f"  [{i:>2}/{len(with_base)}] {meta['ticker']:<6} …", flush=True)
        build_rows(meta, path, quarterly, today, rows, skipped)

    # worst drift first（最負的 drift 排最前；🟢↑ 正向排最後）
    rows.sort(key=lambda r: r["drift_pct"])

    doc = {
        "generated_at": _now_taipei_iso(),
        "coverage": {
            "with_base_path": len(with_base),
            "rows": len(rows),
            "skipped": len(skipped),
        },
        "rows": rows,
        "skipped": skipped,
    }

    # ── console summary ──
    print(f"\n  rows={len(rows)}  skipped={len(skipped)}  "
          f"with_base_path={len(with_base)}")
    from collections import Counter
    fc = Counter(r["flag"] for r in rows)
    print(f"  flag 分布: {dict(fc)}")
    print("\n  drift 表（worst first）:")
    print(f"    {'TICKER':<7}{'FY':<9}{'FYend':<9}{'base':>8}{'cons':>9}"
          f"{'drift%':>9}  flag  basis")
    for r in rows:
        mm = " (gaap)" if r["basis_mismatch"] else ""
        cs = f" [幣別? yf={r['financial_currency']}]" if r.get("currency_suspect") else ""
        cs += " [拆股／單位?]" if r.get("scale_suspect") else ""
        cs += f" [FX {r['consensus_currency']}→{r['currency']} {r['fx_rate']}]" if r.get("fx_rate") else ""
        cs += f" [split ÷{r['split_factor']:g}]" if r.get("split_factor", 1) != 1 else ""
        print(f"    {r['ticker']:<7}{r['fy_label']:<9}{r['fy_end']:<9}"
              f"{r['base_eps']:>8}{r['consensus_eps']:>9}{r['drift_pct']:>9}"
              f"  {r['flag']:<4}{r['eps_basis']}{mm}{cs}")
    if skipped:
        print("\n  skipped:")
        for s in skipped:
            fl = f" {s['fy_label']}" if s.get("fy_label") else ""
            print(f"    {s['ticker']}{fl}: {s['reason']}")

    # ── sanity gate: |drift| > 60% 需人工檢視（⚪ 幣別待確認列已另行標示，不重複）──
    suspicious = [r for r in rows
                  if abs(r["drift_pct"]) > 60 and not r.get("currency_suspect")
                  and not r.get("scale_suspect")]
    if suspicious:
        print("\n  ⚠ SANITY: |drift| > 60% 的列（疑似口徑／對齊／拆股問題）：")
        for r in suspicious:
            print(f"    {r['ticker']} {r['fy_label']}: base={r['base_eps']} "
                  f"cons={r['consensus_eps']} drift={r['drift_pct']}% "
                  f"basis={r['eps_basis']}")

    if dry_run:
        print(f"\n  (dry-run) 不寫檔（would write {VARIANCE_JSON}）。")
        return 0

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    VARIANCE_JSON.write_text(json.dumps(doc, ensure_ascii=False, indent=2),
                             encoding="utf-8")
    print(f"\n  ✓ Wrote {VARIANCE_JSON} ({VARIANCE_JSON.stat().st_size:,} B)")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dry-run", action="store_true", help="不寫檔，只印摘要")
    args = p.parse_args()
    return build(dry_run=args.dry_run)


if __name__ == "__main__":
    sys.exit(main())
