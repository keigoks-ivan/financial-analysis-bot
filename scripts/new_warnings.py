#!/usr/bin/env python3
"""new_warnings.py — 今天的新警訊：偵探訊號裡「今天才發生的壞消息」，寫成白話清單。

2026-12-18 持有人拍板：首頁與每日通知信不再放警戒度分數（它數的是壞消息變多變少，
卻長得像「現在多危險」，跟跨資產壓力打架），改列今天的新警訊。「現在多危險」只看跨資產壓力。

輸入是 docs/detective/data/latest.json，沒有新門檻、沒有新參數：
  ・壞消息＝build_detective._signal_side(sig) == "stress"（漲太多的不算）。
  ・單日事件（一天跌很多、波動指標一天升很多）：今天有發生就列，昨天也發生過照列。
  ・狀態類（利差在一年高點這種會持續好幾天的）：第一天，或今天由黃燈轉紅燈才列；
    「連續第 N 天」不是新消息，不列。
  ・多項條件同時成立的組合警訊：今天才成立的才列。
同一類合成一行，行數就是警訊數。純函式、只用標準庫。
"""
from __future__ import annotations

import re

import build_detective as bd

US = {"sp500": "標普 500", "ndx": "那斯達克 100", "djia": "道瓊", "rut": "美國小型股", "sox": "美國半導體股"}
WORLD = {"twii": "台灣", "n225": "日本", "kospi": "韓國", "hsi": "香港", "dax": "德國", "stoxx": "歐洲",
         "ftse": "英國", "vt": "全球股市", "eem": "新興市場"}
SECTOR = {"xlk": "科技", "xlf": "金融", "xle": "能源", "xlv": "醫療", "xli": "工業", "xly": "非必需消費",
          "xlp": "民生用品", "xlu": "水電瓦斯", "xlb": "原物料", "xlre": "房地產", "xlc": "通訊", "xbi": "生技",
          "mtum": "近期強勢股", "fngs": "大型科技股", "arkk": "高風險成長股"}
DROP_GROUPS = (("us", US, "美股大盤大跌"), ("world", WORLD, "其他股市大跌"), ("sector", SECTOR, "美股有些產業大跌"))
MAX_NAMES = 5
BAD_DATA_DROP = 40   # 一籃股票一天跌掉四成以上是資料錯（股票分割沒還原，2026-11-05 MTUM −76%），不列

SINGLE_DAY = {"move"}


def _num(pattern, fact):
    m = re.search(pattern, fact or "")
    return m.group(1) if m else None


def _pct(s):
    """'26.53' → '26.5%'；'0.49' → '0.49%'。"""
    v = float(s)
    return f"{v:.1f}%" if v >= 1 else f"{v:.2f}%"


def _is_single_day(sig):
    key = sig.get("key", "")
    return key.startswith("sector:") or bd._monitor_kind(sig.get("fact"))[0] in SINGLE_DAY


def is_new(sig, as_of):
    """今天才發生：見檔頭說明。cooling＝條件今天已經不成立，一律不算。"""
    if sig.get("state") == "cooling":
        return False
    if sig.get("first_seen") == as_of or _is_single_day(sig):
        return True
    return any(e.get("date") == as_of and e.get("type") == "sev_jump"
               for e in sig.get("escalations") or [])


def _series(sig):
    parts = sig.get("key", "").split(":")
    return parts[2].lower() if len(parts) > 2 else ""


def _drop_line(title, names, rows):
    """rows: {series: 跌幅 float 或 None}，跌最多的排前面。"""
    order = sorted(rows, key=lambda s: -(rows[s] or 0))
    txt = [names[s] + ((" " if names[s][-1].isdigit() else "") + f"跌 {_pct(rows[s])}" if rows[s] else "")
           for s in order[:MAX_NAMES]]
    more = f"，還有 {len(order) - MAX_NAMES} 個" if len(order) > MAX_NAMES else ""
    return {"title": title, "text": "、".join(txt) + more + "。"}


_LOW_NAMES = {**US, **WORLD, **{k: v + ("類股" if k.startswith("x") else "") for k, v in SECTOR.items()}}


def _vol_text(series, kind, fact):
    up = _num(r"單[日期]漲幅\s*▲?\s*([\d.]+)%", fact)
    now = _num(r"現值\s*(-?[\d.]+)", fact)
    rise = f"一天升高 {_pct(up)}" if up else f"升到 {now}，接近一年來最高" if now else "升高"
    if kind == "vix_inv":
        return "大家搶著買短期的股市保險，代表怕眼前就出事。"
    if kind == "fg":
        score = _num(r"：(\d+)", fact)
        return f"市場情緒掉到「極端恐懼」（{score} 分，滿分 100，越低越怕）。"
    if series == "move":
        return f"債券市場晃得很厲害：債市波動指數（MOVE）{rise}。"
    if series == "vvix":
        return f"恐慌指數自己也晃得很厲害（VVIX {rise}）。"
    if series == "vix9d":
        return f"短期恐慌指數（只看未來 9 天的 VIX）{rise}。"
    return f"恐慌指數（VIX，越高代表大家越怕）{rise}。"


def _credit_text(series, kind, fact):
    now = _num(r"現值\s*(-?[\d.]+)%", fact)
    who = {"hy_oas": "體質較差的公司", "ccc_oas": "體質最差的公司", "ig_oas": "體質好的大公司"}.get(series)
    if who:
        tail = f"，利息比美國公債多 {float(now):.1f} 個百分點，接近一年來最高" if now else ""
        return f"{who}借錢變貴{tail}。"
    if kind == "credit_div":
        return "股票在漲，但買公司債的人不放心。"
    down = _num(r"跌幅\s*▼?\s*([\d.]+)%", fact)
    if series == "hyg_lqd":
        return "高風險公司債跌得比優質公司債兇，大家在躲風險。"
    what = {"hyg": "高風險公司債", "bkln": "高風險公司的貸款"}.get(series, "公司債")
    return f"{what}一天跌 {_pct(down)}，平常不會一天跌這麼多。" if down else f"{what}的價格跌到一年來最低附近。"


_FUND_TEXT = {
    "nfci": "在美國借錢、籌錢變難，程度是一年來最緊附近（芝加哥聯準銀行的指數）。",
    "stlfsi": "美國金融市場的壓力升到一年來最高附近（聖路易聯準銀行的指數）。",
    "sofr_iorb": "銀行之間借一晚的錢變貴，代表手上的現金變少。",
}


# 規則說明括號裡的話，有幾句單獨拿出來還是看不懂，換成更白的說法；沒列到的照用
_PLAINER = {
    "近期的恐慌比遠期高": "大家很怕眼前就出事",
    "暴跌保險的價格偏貴": "防暴跌的保險變貴",
    "恐慌指數本身晃得很兇": "害怕的程度忽高忽低",
    "最差等級公司債的借錢成本急升": "體質最差的公司借錢突然變貴",
    "大多數股票沒跟上指數": "只有少數大公司在漲",
}


def _gloss(desc):
    m = re.search(r"（([^（）]*)）$", desc or "")
    g = m.group(1) if m else (desc or "")
    return _PLAINER.get(g, g)


def build(detective, limit=None):
    """回傳 {as_of, count, headline, items:[{title,text}], note, href}；資料缺就回 None。"""
    d = detective or {}
    as_of = d.get("as_of")
    if not as_of or not isinstance(d.get("signals"), list):
        return None
    sigs = [s for s in d["signals"] if bd._signal_side(s) == "stress" and is_new(s, as_of)]

    drops = {g: {} for g, _, _ in DROP_GROUPS}
    lows, vol, credit, fund, other = [], [], [], [], []
    for s in sigs:
        key, fact, ser = s.get("key", ""), s.get("fact", ""), _series(s)
        if key.startswith("sector:cluster"):
            continue                       # 成員類股各自有一條，這條是它們的總結，不重複算
        if key.startswith("macro_clock"):
            other.append({"title": "景氣轉差", "text": "景氣變慢，物價卻還在漲（這種狀況叫滯脹）。"})
            continue
        kind = bd._monitor_kind(fact)[0]
        group = next((g for g, names, _ in DROP_GROUPS if ser in names), None)
        if group and (kind == "move" or key.startswith("sector:diverge")):
            p = _num(r"跌幅\s*▼?\s*([\d.]+)%", fact)
            if p and float(p) >= BAD_DATA_DROP:
                continue
            drops[group][ser] = float(p) if p else drops[group].get(ser)
        elif group:
            if _LOW_NAMES[ser] not in lows:
                lows.append(_LOW_NAMES[ser])
        elif kind == "curve_flip":
            other.append({"title": "長短期利率換邊", "text": "10 年和 2 年美國公債的利率，高低剛剛對調。過去常在景氣轉彎前後出現。"})
        elif kind == "fg" or kind == "vix_inv" or ser in bd._SIDE_VOL_GAUGES:
            vol.append((ser, _vol_text(ser, kind, fact)))
        elif ser in bd._SIDE_FIN_GAUGES:
            fund.append(_FUND_TEXT[ser])
        else:
            credit.append(_credit_text(ser, kind, fact))

    items = [_drop_line(title, names, drops[g]) for g, names, title in DROP_GROUPS if drops[g]]
    if lows:
        items.append({"title": "跌到一年來最低附近", "text": "、".join(lows) + "。"})
    if vol:
        # VIX 在就不另外講它的兩個近親（VIX9D、VVIX），講的是同一件事
        if any(k == "vix" for k, _ in vol):
            vol = [x for x in vol if x[0] not in ("vix9d", "vvix")]
        items.append({"title": "市場變得很緊張", "text": "".join(dict.fromkeys(t for _, t in vol))})
    if credit:
        items.append({"title": "公司借錢出現壓力", "text": "".join(dict.fromkeys(credit))})
    if fund:
        items.append({"title": "市場上的錢變緊", "text": "".join(dict.fromkeys(fund))})
    items += other
    for c in d.get("composites") or []:
        if c.get("fired") and c.get("fired_since") == as_of and c.get("id") in bd.STRESS_COMPOSITES:
            met = [_gloss(m.get("desc")) for m in c.get("members") or [] if m.get("met")]
            items.append({"title": "幾件壞事同時出現", "text": "、".join(met) + "。"})

    md = f"{int(as_of[5:7])}/{int(as_of[8:10])}"
    n = len(items)
    return {
        "as_of": as_of,
        "count": n,
        "headline": f"{md} 收盤，新冒出 {n} 個警訊" if n else f"{md} 收盤，沒有新警訊",
        "items": items,
        "note": "只列當天才發生的壞消息。想知道現在有多危險，看「跨資產壓力」。",
        "href": "/intel/change.html",
    }
