#!/usr/bin/env python3
"""個股儀表板第 4 章「護城河」的逐年年報數字（程式算、零 LLM）。

年報一年才出一次，不用每天抓：本機算一次、寫進 docs/stock-dash/moat_years/{T}.json（進 git），
網頁直接讀。之後有新年報再補算（--stale 只重算本機快取有更新年度的代號）。

資料：scripts/dd5/moat_long.py 的 annual()／compute()（台股 FinMind、美股 SEC 年報快取，都在 ~/v7-backtest/data），
同業用 ~/dd5-pilot/peers_fixed/{T}.json 的固定名單（前兩家當直接對手）。

每檔輸出：
  years[]：財年、營收、營收成長、毛利率、營益率、稅後營益率、投入資本周轉率、報酬率、稅後營業利益、投入資本、
           再投入率（當年投入資本增加 ÷ 稅後營業利益）、三年增量報酬率（三年間稅後營業利益增加 ÷ 投入資本增加，
           資本沒增加或增加不到期末資本 3% 不算）
  R2／R5：營益率、營收成長減直接對手，逐年
  downturn：下行年（本檔或同業中位數營收年減 ≥5%）的數字
  peers_last：同業最近一年的稅後營益率、周轉率、報酬率（拆解四象限用）
  avg5：最近五年平均（報酬率、再投入率、增量報酬率、稅後營業利益成長）
稅後營業利益＝營業利益 ×（1−21%），跟 moat_long、moat-judge 同一套。金融業只給股東權益報酬率，不拆解。

用法：
  python3 scripts/build_moat_years.py                 # 儀表板全部代號
  python3 scripts/build_moat_years.py --tickers TGT,1590.TW
  python3 scripts/build_moat_years.py --stale         # 只算還沒有檔、或快取有更新財年的
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "dd5"))
sys.path.insert(0, str(ROOT / "scripts"))
os.environ.setdefault("DD5_NO_EDGAR_FETCH", "1")
import moat_long as ml  # noqa: E402

OUT = ROOT / "docs" / "stock-dash" / "moat_years"
PEERS_FIXED = Path.home() / "dd5-pilot" / "peers_fixed"
NAMES = ROOT / "data" / "stock_dash_names.json"
TAX = ml.TAX
_names = None
_extra = {}


def name_of(t):
    global _names
    if _names is None:
        try:
            _names = json.loads(NAMES.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            _names = {}
        try:
            import pandas as pd
            df = pd.read_parquet(Path.home() / "v7-backtest" / "data" / "revmom" / "names.parquet")
            for c, n in zip(df["code"].astype(str), df["name"].astype(str)):
                _names.setdefault(c + ".TW", n)
                _names.setdefault(c + ".TWO", n)
        except Exception:  # noqa: BLE001
            pass
        try:
            _names.update(json.loads((OUT / "_names.json").read_text(encoding="utf-8")))
        except Exception:  # noqa: BLE001
            pass
    if not _names.get(t):  # 名稱表沒有（多半是外國同業）：yfinance 查一次，存進 moat_years/_names.json
        n = ""
        try:
            import yfinance as yf
            info = yf.Ticker(t).info
            n = info.get("shortName") or info.get("longName") or ""
        except Exception:  # noqa: BLE001
            pass
        _names[t] = n or t
        _extra[t] = _names[t]
    return _names.get(t) or t


def r1(v, n=1):
    return None if v is None else round(float(v), n)


def peers_of(t):
    f = PEERS_FIXED / f"{t}.json"
    if not f.exists():  # 沒有固定名單：退回最近一次護城河判定資料夾的 peers.json（第一個是本檔，後面是同業）
        runs = sorted((Path.home() / "dd5-pilot" / "moat_skill").glob(f"{t}_*/peers.json"), key=lambda x: x.stat().st_mtime)
        if not runs:
            return []
        try:
            return [p for p in json.loads(runs[-1].read_text(encoding="utf-8")).get("data") or {} if p != t]
        except Exception:  # noqa: BLE001
            return []
    try:
        return [p for p in json.loads(f.read_text(encoding="utf-8")).get("peers") or [] if p != t]
    except Exception:  # noqa: BLE001
        return []


def labels(a):
    """跟 moat_long.compute 一樣：財年標結束月所在年度；撞年就退回對齊年。"""
    ys = sorted(a)
    lab = {y: ml.fy_end(a[y]["end"])[0] if a[y].get("end") else y for y in ys}
    if len(set(lab.values())) < len(lab):
        lab = {y: y for y in ys}
    return lab


def yearly(a):
    lab = labels(a)
    rows = []
    for y in sorted(a):
        r = a[y]
        oi, ic, rev = r.get("oi"), r.get("ic"), r.get("rev")
        nopat = oi * (1 - TAX) if oi is not None else None
        ok_ic = ic is not None and ic > 0 and not r.get("ic_neg")
        rows.append(dict(fy=lab[y], rev=rev, nopat=nopat, ic=ic if ok_ic else None,
                         gm=r1(r.get("gm")), om=r1(r.get("om")),
                         nm=r1(nopat / rev * 100) if nopat is not None and rev else None,
                         turn=r1(rev / ic, 2) if ok_ic and rev else None,
                         roic=r1(r.get("roic")) if ok_ic else None, roe=r1(r.get("roe"))))
    for i, x in enumerate(rows):
        p = rows[i - 1] if i else None
        x["rev_g"] = r1((x["rev"] / p["rev"] - 1) * 100) if p and p["rev"] and x["rev"] else None
        x["nopat_g"] = (r1((x["nopat"] / p["nopat"] - 1) * 100) if p and p["nopat"] and p["nopat"] > 0 and x["nopat"] is not None else None)
        x["reinv"] = (r1((x["ic"] - p["ic"]) / x["nopat"] * 100) if p and p["ic"] and x["ic"] and x["nopat"] and x["nopat"] > 0 else None)
        q = rows[i - 3] if i >= 3 else None
        inc = None
        if q and q["ic"] and x["ic"] and q["nopat"] is not None and x["nopat"] is not None:
            dic = x["ic"] - q["ic"]
            if dic > 0 and dic >= 0.03 * x["ic"]:
                inc = r1((x["nopat"] - q["nopat"]) / dic * 100)
        x["inc3"] = inc
    return rows


def last_peer(p):
    a, _ = ml.annual(p)
    if not a:
        return None
    rows = yearly(a)
    x = rows[-1]
    return dict(t=p, name=name_of(p), fy=x["fy"], nm=x["nm"], turn=x["turn"], roic=x["roic"], om=x["om"])


def avg(xs):
    xs = [x for x in xs if x is not None]
    return r1(sum(xs) / len(xs)) if xs else None


# 美股 ADR 的年報只有 yfinance 四年，改用本國上市的財報（十年）；同業名單仍用 ADR 代號那份
FIN_ALIAS = {"TSM": "2330.TW"}


def build(t):
    ft = FIN_ALIAS.get(t, t)
    a, src = ml.annual(ft)
    if not a:
        return None
    if ft != t:
        src = f"{src}（{ft}）"
    peers = peers_of(t)
    fin = ml.is_fin(ft)
    rows = yearly(a)
    rows = [x for x in rows if x["fy"] >= 2012]
    res = ml.compute(ft, peers) or {}
    last5 = rows[-5:]
    vals10 = [x["roic"] for x in rows[-10:] if x["roic"] is not None]
    out = dict(
        ticker=t, name=name_of(t), source=src, fin=bool(fin), built=time.strftime("%Y-%m-%d"),
        latest_fy=rows[-1]["fy"] if rows else None, fy_note=res.get("fy_note") or "",
        cyclical_hint=res.get("cyclical_hint"),
        rivals=[dict(t=r, name=name_of(r)) for r in (res.get("rivals") or [])],
        years=[{k: (r1(v / 1e6, 0) if k in ("rev", "nopat", "ic") and v is not None else v) for k, v in x.items()} for x in rows],
        unit_note="營收、稅後營業利益、投入資本單位：百萬（原幣）",
        R2=res.get("R2_om_minus_rival") or {}, R5=res.get("R5_growth_minus_rival") or {},
        downturn=res.get("R3_downturn"),
        roic10=dict(median=r1(statistics.median(vals10)) if vals10 else None, n=len(vals10),
                    above10=sum(1 for v in vals10 if v > 10), min=min(vals10) if vals10 else None),
        avg5=dict(roic=avg(x["roic"] for x in last5), reinv=avg(x["reinv"] for x in last5),
                  inc3=avg(x["inc3"] for x in last5), nopat_g=avg(x["nopat_g"] for x in last5),
                  rev_g=avg(x["rev_g"] for x in last5)),
        peers_last=[p for p in (last_peer(p) for p in peers) if p] if not fin else [],
        peers=[dict(t=p, name=name_of(p)) for p in peers],  # 固定同業名單全部（儀表板對手表的備援也用這份）
    )
    return out


def stale(t):
    f = OUT / f"{t}.json"
    if not f.exists():
        return True
    try:
        old = json.loads(f.read_text(encoding="utf-8")).get("latest_fy")
        a, _ = ml.annual(FIN_ALIAS.get(t, t))
        return bool(a) and max(labels(a).values()) != old
    except Exception:  # noqa: BLE001
        return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tickers")
    ap.add_argument("--stale", action="store_true")
    args = ap.parse_args()
    if args.tickers:
        ts = [x.strip() for x in args.tickers.split(",") if x.strip()]
    else:
        from build_stock_dash_all import load_tickers
        ts = sorted(load_tickers()[0])
    OUT.mkdir(parents=True, exist_ok=True)
    ok, miss = 0, []
    for i, t in enumerate(ts, 1):
        if args.stale and not stale(t):
            continue
        try:
            d = build(t)
        except Exception as ex:  # noqa: BLE001
            d = None
            print(f"[{i}/{len(ts)}] {t} 失敗：{ex}", file=sys.stderr)
        if not d:
            miss.append(t)
            continue
        (OUT / f"{t}.json").write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        ok += 1
    if _extra:
        f = OUT / "_names.json"
        old = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
        old.update(_extra)
        f.write_text(json.dumps(old, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")
    print(f"寫出 {ok} 檔；沒有年報資料 {len(miss)} 檔：{','.join(miss[:40])}")


if __name__ == "__main__":
    main()
