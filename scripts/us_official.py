#!/usr/bin/env python3
"""美國官方數據：直接向原始發布機關抓，不經 FRED（2026-12-21）。

FRED 的法律條款不准存檔、不准放進資料庫，12-19 起也擋程式抓取，所以改抓原始機關。
為了讓舊程式好接，仍用 FRED 的代碼當鍵；數值、單位、日期寫法（月資料寫 1 號、季資料寫季初）跟 FRED 相同。

    from us_official import series
    series("DGS10")                      # [("2016-12-19", 2.54), ...]，全部歷史
    series("UNRATE", "2020-01-01")

沒有的（官方網站擋程式或屬版權資料，不要繞）：ICSA（勞工部）、DCOILWTICO（能源署）、BAML*（ICE 版權）。
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import urllib.request
import zipfile
from datetime import date, datetime, timezone
from xml.etree.ElementTree import iterparse

UA = {"User-Agent": "investmquest-research/1.0 (+https://research.investmquest.com)"}
_DDP = "https://www.federalreserve.gov/datadownload/Output.aspx?rel={0}&filetype=zip"
# FRED 代碼 -> (聯準會發布表, 序列名)。前七條 2026-12-21 逐筆比對過（各 130～150 筆全部相同）。
FRB = {
    "WALCL": ("H41", "RESPPMA_N.WW"), "WRESBAL": ("H41", "RESH4R_XAW_N.WW"), "WTREGEN": ("H41", "RESPPLLDT_XAW_N.WW"),
    "DTWEXBGS": ("H10", "JRXWTFB_N.B"), "INDPRO": ("G17", "IP.B50001.S"),
    "DGS2": ("H15", "RIFLGFCY02_N.B"), "DGS10": ("H15", "RIFLGFCY10_N.B"),
    "DGS5": ("H15", "RIFLGFCY05_N.B"), "DGS30": ("H15", "RIFLGFCY30_N.B"), "DGS3MO": ("H15", "RIFLGFCM03_N.B"),
    "DFII5": ("H15", "RIFLGFCY05_XII_N.B"), "DFII10": ("H15", "RIFLGFCY10_XII_N.B"),
    "GS10": ("H15", "RIFLGFCY10_N.M"), "TB3MS": ("H15", "RIFSGFSM03_N.M"), "IORB": ("PRATES", "RESBM_N.D"),
    "DEXKOUS": ("H10", "RXI_N.B.KO"), "DEXTAUS": ("H10", "RXI_N.B.TA"),
}
BLS = {"CPIAUCSL": "CUSR0000SA0", "CPILFESL": "CUSR0000SA0L1E", "PAYEMS": "CES0000000001", "UNRATE": "LNS14000000", "PPIACO": "WPU00000000"}
BEA = {"PCEPI": ("M", "DPCERG", 1), "PCEPILFE": ("M", "DPCCRG", 1), "GDPC1": ("Q", "A191RX", 1000)}
DIFF = {"T10Y2Y": ("DGS10", "DGS2"), "T10Y3M": ("DGS10", "DGS3MO"), "T10YIE": ("DGS10", "DFII10"), "T5YIE": ("DGS5", "DFII5")}
OTHER = {"RSAFS", "RRPONTSYD", "OFRFSI_CREDIT", "SOFR", "THREEFYTP10", "T5YIFR", "SAHMREALTIME", "VIXCLS"}
AVAILABLE = set(FRB) | set(BLS) | set(BEA) | set(DIFF) | OTHER

_raw: dict = {}      # url -> bytes（同一次執行共用；一份檔案裝很多條）
_parsed: dict = {}
receipts: dict = {}  # url -> {"raw_hash", "url", "retrieved_at", "redacted"}


def _get(url: str, payload=None) -> bytes:
    key = url + (json.dumps(payload) if payload else "")
    if key not in _raw:
        data = json.dumps(payload).encode() if payload else None
        head = dict(UA, **({"Content-Type": "application/json"} if payload else {}))
        with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=head), timeout=90) as r:
            body = r.read()
        _raw[key] = body
        receipts[key] = {"raw_hash": hashlib.sha256(body).hexdigest(), "url": url,
                         "retrieved_at": datetime.now(timezone.utc).isoformat(), "redacted": False}
    return _raw[key]


def _frb(rel: str) -> dict:
    """一張發布表整包解一次，只留 FRB 表列到的序列。"""
    if rel in _parsed:
        return _parsed[rel]
    want = {name for r, name in FRB.values() if r == rel}
    out, name, obs = {}, None, {}
    with zipfile.ZipFile(io.BytesIO(_get(_DDP.format(rel)))) as z, z.open(rel + "_data.xml") as fh:
        for ev, e in iterparse(fh, events=("start", "end")):
            tag = e.tag.rsplit("}", 1)[-1]
            if tag == "Series" and ev == "start":
                name, obs = e.get("SERIES_NAME"), {}
            elif tag == "Obs" and ev == "end":
                if name in want and e.get("OBS_STATUS") != "ND":
                    try:
                        obs[e.get("TIME_PERIOD")] = float(e.get("OBS_VALUE"))
                    except (TypeError, ValueError):
                        pass
                e.clear()
            elif tag == "Series" and ev == "end":
                if name in want and len(obs) > len(out.get(name, {})):
                    out[name] = obs
                e.clear()
    _parsed[rel] = out
    return out


def _bls(sid: str) -> dict:
    y, out = date.today().year, {}
    # 免金鑰版一次最多 10 年；抓最近 20 年
    for a in (y - 19, y - 9):
        d = json.loads(_get("https://api.bls.gov/publicAPI/v1/timeseries/data/",
                            {"seriesid": sorted(BLS.values()), "startyear": str(a), "endyear": str(a + 9)}))
        if d.get("status") != "REQUEST_SUCCEEDED":
            raise RuntimeError("BLS：" + "；".join(d.get("message") or ["沒有成功"])[:200])
        for s in d["Results"]["series"]:
            if s["seriesID"] == BLS[sid]:
                for r in s["data"]:
                    if r["period"][0] == "M" and r["period"] != "M13" and r["value"] not in ("-", ""):
                        out["%s-%s-01" % (r["year"], r["period"][1:])] = float(r["value"])
    return out


def _bea(freq: str, code: str, div: float) -> dict:
    url = "https://apps.bea.gov/national/Release/TXT/NipaData%s.txt" % freq
    out = {}
    for line in _get(url).decode("latin-1").splitlines():
        if line.startswith(code + ","):
            _, per, val = next(csv.reader([line]))
            m = int(per[5:]) if freq == "M" else int(per[5:]) * 3 - 2
            out["%s-%02d-01" % (per[:4], m)] = float(val.replace(",", "")) / div
    return out


def _retail() -> dict:
    """普查局零售銷售月報：類別 1＝零售加餐飲、資料 1＝銷售額（百萬美元）、季節調整後。"""
    with zipfile.ZipFile(io.BytesIO(_get("https://www.census.gov/econ_getzippedfile/?programCode=MARTS"))) as z:
        rows = list(csv.reader(io.StringIO(z.read("MARTS-mf.csv").decode("latin-1"))))
    head = next(i for i, r in enumerate(rows) if r[:2] == ["per_idx", "cat_idx"])
    per0 = next(i for i, r in enumerate(rows) if r == ["per_idx", "per_name"])
    mon = {m: i for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), 1)}
    per = {}
    for r in rows[per0 + 1:]:
        if len(r) != 2:
            break
        per[r[0]] = "%s-%02d-01" % (r[1][4:], mon[r[1][:3]])
    ix = {c: i for i, c in enumerate(rows[head])}
    out = {}
    for r in rows[head + 1:]:
        if len(r) == len(ix) and (r[ix["cat_idx"]], r[ix["dt_idx"]], r[ix["et_idx"]], r[ix["is_adj"]]) == ("1", "1", "0", "1"):
            try:
                out[per[r[ix["per_idx"]]]] = float(r[ix["val"]])
            except ValueError:
                pass
    return out


def _rrp() -> dict:
    """紐約聯準會隔夜逆回購接受金額，十億美元（同一天多筆相加）。"""
    out = {}
    d = json.loads(_get("https://markets.newyorkfed.org/api/rp/reverserepo/propositions/search.json?startDate=2013-09-23"))
    for o in d["repo"]["operations"]:
        if o.get("totalAmtAccepted") is not None:
            out[o["operationDate"]] = out.get(o["operationDate"], 0) + o["totalAmtAccepted"]
    return {k: round(v / 1e9, 3) for k, v in out.items()}


def _fsi_credit() -> dict:
    """財政部金融研究辦公室（OFR）金融壓力指數的「信用」分項：0＝歷史平均，越高越緊。不是利差，不能接在 ICE 利差後面。"""
    rows = csv.DictReader(io.StringIO(_get("https://www.financialresearch.gov/financial-stress-index/data/fsi.csv").decode("utf-8-sig")))
    return {r["Date"]: float(r["Credit"]) for r in rows if r.get("Credit")}


def _sofr() -> dict:
    d = json.loads(_get("https://markets.newyorkfed.org/api/rates/secured/sofr/search.json?startDate=2018-04-02&endDate=%s" % date.today()))
    return {r["effectiveDate"]: float(r["percentRate"]) for r in d["refRates"] if r.get("percentRate") is not None}


def _term_premium() -> dict:
    """聯準會 Kim-Wright 模型的 10 年期限溢價（研究員產品，約落後一週）。"""
    lines = _get("https://www.federalreserve.gov/data/yield-curve-tables/feds200533.csv").decode("utf-8-sig").splitlines()
    i = next(k for k, x in enumerate(lines) if x.startswith("Date,"))
    out = {}
    for r in csv.DictReader(lines[i:]):
        try:
            out[r["Date"]] = round(float(r["THREEFYTP1000.B"]), 4)
        except ValueError:
            pass
    return out


def _fwd_infl() -> dict:
    """五年後的五年期通膨預期，照 FRED 公布的公式算。"""
    a, b, c, d = (dict(series(x)) for x in ("DGS10", "DFII10", "DGS5", "DFII5"))
    return {k: round(((1 + (a[k] - b[k]) / 100) ** 10 / (1 + (c[k] - d[k]) / 100) ** 5) ** 0.2 * 100 - 100, 2)
            for k in a.keys() & b.keys() & c.keys() & d.keys()}


def _sahm() -> dict:
    """薩姆指標：失業率三個月平均，減去前十二個月裡三個月平均的最低值。用目前修訂後的失業率算，跟即時版可能差 0.1 以內。"""
    u = series("UNRATE")
    avg = [(u[i][0], sum(v for _, v in u[i - 2:i + 1]) / 3) for i in range(2, len(u))]
    return {avg[i][0]: round(avg[i][1] - min(v for _, v in avg[i - 12:i]), 2) for i in range(12, len(avg))}


def _vix() -> dict:
    rows = csv.DictReader(io.StringIO(_get("https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv").decode("utf-8-sig")))
    return {datetime.strptime(r["DATE"], "%m/%d/%Y").strftime("%Y-%m-%d"): float(r["CLOSE"]) for r in rows}


def points(sid: str, warn=print):
    """給各頁產生程式用：[(日期, 值)]，沒有官方來源或抓不到就回 None（不再去敲 FRED）。"""
    if sid not in AVAILABLE:
        warn("%s：沒有可直接抓的官方來源，跳過" % sid)
        return None
    try:
        return series(sid) or None
    except Exception as e:  # noqa: BLE001
        warn("%s：官方來源抓取失敗 %s" % (sid, str(e)[:150]))
        return None


def series(sid: str, start: str = "", end: str = "9999") -> list:
    """[(YYYY-MM-DD, float)]，由舊到新。沒有這條就 KeyError；抓不到就丟例外，不補值。"""
    if sid not in _parsed:
        if sid in FRB:
            obs = _frb(FRB[sid][0]).get(FRB[sid][1], {})
            if FRB[sid][1].endswith((".M", ".S")):
                obs = {k[:7] + "-01": v for k, v in obs.items()}
        elif sid in BLS:
            obs = _bls(sid)
        elif sid in BEA:
            obs = _bea(*BEA[sid])
        elif sid in DIFF:
            a, b = (dict(series(x)) for x in DIFF[sid])
            obs = {k: round(a[k] - b[k], 2) for k in a.keys() & b.keys()}
        elif sid in OTHER:
            obs = {"RSAFS": _retail, "RRPONTSYD": _rrp, "OFRFSI_CREDIT": _fsi_credit, "SOFR": _sofr, "THREEFYTP10": _term_premium,
                   "T5YIFR": _fwd_infl, "SAHMREALTIME": _sahm, "VIXCLS": _vix}[sid]()
        else:
            raise KeyError("沒有官方來源：" + sid)
        if not obs:
            raise RuntimeError("官方來源沒有回傳 " + sid)
        _parsed[sid] = obs
    return [(k, v) for k, v in sorted(_parsed[sid].items()) if start <= k <= end]


def fetch_series(spec: dict, client, start: str, end: str) -> list:
    """給 market_sources.py 用的介面。"""
    before = set(receipts)
    rows = series(spec["series"], start, end)
    known = {r["raw_hash"] for r in client.receipts}
    client.receipts.extend(dict(receipts[k]) for k in receipts if k not in before and receipts[k]["raw_hash"] not in known)
    return [{"date": d, "value": v, "published_at": None, "vintage": None, "raw_hashes": []} for d, v in rows]


if __name__ == "__main__":
    import sys
    for s in sys.argv[1:] or sorted(AVAILABLE):
        try:
            x = series(s)
            print("%-14s %6d 筆 %s～%s 最新 %s" % (s, len(x), x[0][0], x[-1][0], x[-1][1]))
        except Exception as e:  # noqa: BLE001
            print("%-14s 失敗 %s: %s" % (s, type(e).__name__, str(e)[:120]))
