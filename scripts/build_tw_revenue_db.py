"""台股月營收資料庫 /tw-revenue/ 的資料檔。

讀全市場月營收（revmom 的 revenue.parquet：month、code、revenue，單位千元；雲端 revmom-daily
每天更新，放在 GitHub Release revmom-data），加上證交所／櫃買中心 openapi 的產業別、股數與
收盤價（算市值），輸出：

  docs/tw-revenue/data/db.json    每家公司一列＋每個產業一列（年增趨勢、狀態、轉折）
  docs/tw-revenue/data/hist.json  每家公司近 36 個月營收（點開公司才載入）

定義（頁面說明照這裡寫）：
  單月年增＝這個月營收 ÷ 去年同月 − 1
  3 個月年增＝最近 3 個月營收合計 ÷ 去年同樣 3 個月合計 − 1
  12 個月年增＝最近 12 個月合計 ÷ 前 12 個月合計 − 1
  狀態：3 個月年增 > 0 且高於 12 個月年增＝加速成長；> 0 但不高於＝成長放緩；
        ≤ 0 且高於 12 個月年增＝衰退收斂；≤ 0 且不高於＝衰退加深
  轉折：3 個月年增這個月 > 0、上個月 ≤ 0＝翻正；反過來＝翻負
  3 個月營收創新高（h3）：最近 3 個月合計 ≥ 公司過去所有 3 個月合計，至少要有 36 個月歷史，不夠就是 null。
        每日功課頁 /homework/ 的「營收創新高」讀這個欄位；定義同 /backtest/ath_patterns/ 測過的那一個
  低基期：去年同期 3 個月合計 < 那一年（前 13～24 個月）平均一季的一半
  產業：同產業公司營收加總後照同樣公式算（只用近 27 個月都有資料、且已公布最新月份的公司）

用法：python3 scripts/build_tw_revenue_db.py --revenue PATH/revenue.parquet
"""
from __future__ import annotations

import argparse
import json
import math
import re
from datetime import date
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "tw-revenue" / "data"
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"}

# 證交所／櫃買中心產業別代碼
IND = {
    "01": "水泥", "02": "食品", "03": "塑膠", "04": "紡織纖維", "05": "電機機械", "06": "電器電纜",
    "08": "玻璃陶瓷", "09": "造紙", "10": "鋼鐵", "11": "橡膠", "12": "汽車", "14": "建材營造",
    "15": "航運", "16": "觀光餐旅", "17": "金融保險", "18": "貿易百貨", "19": "綜合", "20": "其他",
    "21": "化學", "22": "生技醫療", "23": "油電燃氣", "24": "半導體", "25": "電腦及週邊設備",
    "26": "光電", "27": "通信網路", "28": "電子零組件", "29": "電子通路", "30": "資訊服務",
    "31": "其他電子", "32": "文化創意", "33": "農業科技", "34": "電子商務", "35": "綠能環保",
    "36": "數位雲端", "37": "運動休閒", "38": "居家生活",
}
FIN = "金融保險"


def get(url):
    r = requests.get(url, headers=UA, timeout=60)
    r.raise_for_status()
    return r.json()


def num(s):
    try:
        return float(str(s).replace(",", "").strip())
    except ValueError:
        return None


def par_value(s):
    m = re.search(r"([\d.]+)", s or "")
    v = float(m.group(1)) if m else 10.0
    return v or 10.0


def company_meta():
    """代號 → (簡稱, 市場, 產業, 市值億元)。只收今天有收盤價的四碼普通股。"""
    out = {}
    specs = [
        ("上市", "https://openapi.twse.com.tw/v1/opendata/t187ap03_L",
         "https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL",
         "公司代號", "公司簡稱", "產業別", "實收資本額", "普通股每股面額", "特別股", "Code", "ClosingPrice"),
        ("上櫃", "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap03_O",
         "https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes",
         "SecuritiesCompanyCode", "CompanyAbbreviation", "SecuritiesIndustryCode", "Paidin.Capital.NTDollars",
         "ParValueOfCommonStock", "PreferredStock.shares", "SecuritiesCompanyCode", "Close"),
    ]
    for mkt, ub, ud, kc, kn, ki, kcap, kpar, kpref, dc, dcl in specs:
        px = {}
        for r in get(ud):
            v = num(r.get(dcl))
            if v:
                px[r.get(dc)] = v
        for r in get(ub):
            c = str(r.get(kc, "")).strip()
            if not re.fullmatch(r"\d{4}", c) or c not in px:
                continue
            cap = num(r.get(kcap))
            pref = num(r.get(kpref)) or 0
            sh = cap / par_value(r.get(kpar)) - pref if cap else None
            out[c] = (str(r.get(kn, "")).strip(), mkt, IND.get(str(r.get(ki, "")).strip().zfill(2), "其他"),
                      round(sh * px[c] / 1e8) if sh and sh > 0 else None)
    return out


def r1(x):
    return None if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))) else round(x * 100, 1)


def ratio(a, b):
    if a is None or b is None or b <= 0 or a < 0:
        return None
    return a / b - 1


def status(y3, y12):
    if y3 is None or y12 is None:
        return None
    if y3 > 0:
        return "加速成長" if y3 > y12 else "成長放緩"
    return "衰退收斂" if y3 > y12 else "衰退加深"


def trend(s):
    """s：連續月份的營收序列（缺值為 NaN），最後一個值是最新月份。"""
    v = s.values
    i = len(v) - 1

    def tot(a, b):  # 索引 a..b-1 合計，任何一個缺就回 None
        if a < 0 or b > len(v):
            return None
        seg = v[a:b]
        return None if pd.isna(seg).any() else float(seg.sum())

    def yoy_m(k):
        return ratio(tot(k, k + 1), tot(k - 12, k - 11))

    def yoy3(k):
        return ratio(tot(k - 2, k + 1), tot(k - 14, k - 11))

    y3, y3p = yoy3(i), yoy3(i - 1)
    y12 = ratio(tot(i - 11, i + 1), tot(i - 23, i - 11))
    # 低基期：去年同期 3 個月合計不到那一年平均一季的一半
    base3, yr = tot(i - 14, i - 11), tot(i - 23, i - 11)
    lb = bool(base3 is not None and yr and base3 < 0.5 * yr / 4)
    # 連續月數：單月年增同號的月數，成長為正、衰退為負
    streak, y0 = 0, yoy_m(i)
    if y0 is not None:
        up, k = y0 > 0, i
        while k >= 12:
            y = yoy_m(k)
            if y is None or (y > 0) != up:
                break
            streak += 1
            k -= 1
        streak = streak if up else -streak
    cur = v[i]
    same = [v[k] for k in range(i - 12, -1, -12) if not pd.isna(v[k])]
    prior = [x for x in v[:i] if not pd.isna(x)]
    s3 = [x for x in (tot(k - 2, k + 1) for k in range(2, i)) if x is not None]
    now3 = tot(i - 2, i + 1)
    h3 = bool(now3 >= max(s3)) if len(v) >= 36 and now3 is not None and s3 else None
    turn = None
    if y3 is not None and y3p is not None:
        turn = "翻正" if y3 > 0 >= y3p else "翻負" if y3 <= 0 < y3p else None
    return {
        "m1": r1(yoy_m(i)), "m3": r1(y3), "m3p": r1(y3p), "m12": r1(y12),
        "mom": r1(ratio(tot(i, i + 1), tot(i - 1, i))),
        "st": status(y3, y12), "turn": turn, "streak": streak, "lb": lb,
        "strip": [r1(yoy_m(k)) for k in range(i - 11, i + 1)],
        "hiS": bool(len(same) >= 2 and not pd.isna(cur) and cur > max(same)),
        "hiA": bool(len(prior) >= 24 and not pd.isna(cur) and cur > max(prior)),
        "h3": h3,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--revenue", required=True)
    a = ap.parse_args()

    rev = pd.read_parquet(a.revenue)
    rev["code"] = rev["code"].astype(str)
    # 營收沒變、而且 7 天內建過，就不重寫（市值每天會小變，不值得每天多一個 commit）
    sig = f"{len(rev)}:{rev['month'].max()}:{round(float(rev['revenue'].sum()))}"
    old = OUT / "db.json"
    if old.exists():
        try:
            o = json.loads(old.read_text(encoding="utf-8"))
            if o.get("sig") == sig and (date.today() - date.fromisoformat(o.get("built", "2000-01-01"))).days < 7:
                print(f"tw-revenue：營收沒有變動（{sig}），{o.get('built')} 建過，略過")
                return
        except (ValueError, KeyError):
            pass
    rev["month"] = pd.PeriodIndex(rev["month"], freq="M")
    last = rev["month"].max()
    meta = company_meta()
    rev = rev[rev["code"].isin(meta)]
    # 看歷史新高要用全史，年增趨勢只要近 48 個月
    allw = rev.pivot_table(index="code", columns="month", values="revenue", aggfunc="last")
    allw = allw.reindex(columns=pd.period_range(allw.columns.min(), last, freq="M"))

    rows, hist = [], {}
    for code, s in allw.iterrows():
        lm = s.last_valid_index()
        if lm is None or lm < last - 1:     # 兩個月以上沒公布就不收（下市、暫停）
            continue
        s2 = s.loc[:lm]
        s2 = s2.loc[s2.first_valid_index():]
        t = trend(s2)
        name, mkt, ind, mcap = meta[code]
        cur = s2.iloc[-1]
        rows.append({"c": code, "n": name, "mk": mkt, "ind": ind, "cap": mcap, "m": str(lm),
                     "rev": None if pd.isna(cur) else round(float(cur) / 1e5, 2), **t})
        h = s2.iloc[-36:]
        hist[code] = {"m0": str(h.index[0]), "v": [None if pd.isna(x) else round(float(x) / 1e5, 2) for x in h.values]}

    df = pd.DataFrame(rows)
    inds = []
    win = pd.period_range(last - 26, last, freq="M")
    for ind, g in df.groupby("ind"):
        codes = list(g.loc[g["m"] == str(last), "c"])
        sub = allw.loc[codes, win].dropna()
        if len(sub) < 3:
            continue
        t = trend(sub.sum())
        grow = g[g["m3"].notna()]
        inds.append({"ind": ind, "n": int(len(g)), "used": int(len(sub)), "fin": ind == FIN,
                     "cap": round(float(g["cap"].fillna(0).sum())),
                     "up": round(float((grow["m3"] > 0).mean() * 100)) if len(grow) else None,
                     "med": round(float(grow["m3"].median()), 1) if len(grow) else None,
                     **{k: t[k] for k in ("m1", "m3", "m3p", "m12", "st", "turn", "strip")}})

    OUT.mkdir(parents=True, exist_ok=True)
    db = {"as_of": str(last), "sig": sig, "built": date.today().isoformat(), "months": [str(m) for m in pd.period_range(last - 11, last, freq="M")],
          "n": len(rows), "rows": rows, "inds": inds}
    (OUT / "db.json").write_text(json.dumps(db, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (OUT / "hist.json").write_text(json.dumps(hist, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"tw-revenue：{len(rows)} 家、{len(inds)} 個產業，資料到 {last}")


if __name__ == "__main__":
    main()
