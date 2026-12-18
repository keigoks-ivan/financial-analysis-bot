#!/usr/bin/env python3
"""台股財報日報第二步：替 detect.py 找到的公司做資料包，給寫文章的人（雲端 Claude 排程）讀。

    python3 scripts/tw_earnings/evidence.py --date 2026-11-12 [--cache /tmp/mops]

讀 data/tw_earnings/events/{日期}.json，寫 data/tw_earnings/evidence/{日期}.json。每家公司：
  fin      單季營收、單季 EPS，與去年同季、上一季比（觀測站綜合損益表總表的累計數相減；
           正式財報還沒上傳時，改用董事會財報公告內文的累計數）
  news     公司事件當天到今天的重大訊息原文（含財報公告內文的累計數字）
  slides   自辦法說會簡報的文字（PDF／PPTX，最多 24,000 字）
  monthly  最新一個月營收與年增（證交所／櫃買中心 openapi）
  px       股價反應：13:30 前公布看當天，之後公布看下一個交易日；股票漲跌減加權指數漲跌
數字一律由程式算，寫文章的人只引用、不自己算。
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import io
import json
import re
import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
import detect  # noqa: E402

DATA = detect.DATA
SLIDE_MAX = 24000


# ---------------------------------------------------------------- 綜合損益表總表（累計數）
def _num(s):
    s = s.replace(",", "").strip()
    try:
        return float(s)
    except ValueError:
        return None


def income_table(year: int, season: int, cache):
    """觀測站 t163sb04：{代號: {"rev": 千元, "eps": 元}}，累計到該季。上市＋上櫃。"""
    out = {}
    for tk in ("sii", "otc"):
        data = {"encodeURIComponent": "1", "step": "1", "firstin": "1", "off": "1", "isQuery": "Y",
                "TYPEK": tk, "year": str(year - 1911), "season": f"{season:02d}"}
        s = detect._post("/mops/web/ajax_t163sb04", data, cache, f"t163_{tk}_{year}Q{season}.html")
        for tb in re.findall(r"<table[^>]*>(.*?)</table>", s, re.S):
            heads = [re.sub(r"<[^>]+>|\s", "", h) for h in re.findall(r"<th[^>]*>(.*?)</th>", tb, re.S)]
            if "公司代號" not in heads:
                continue
            ix = {h: i for i, h in enumerate(heads)}
            eps_i = next((i for h, i in ix.items() if h.startswith("基本每股盈餘")), None)
            rev_keys = ["營業收入", "收益", "淨收益", "收入"]
            rev_i = next((ix[k] for k in rev_keys if k in ix), None)
            sum_i = [ix[k] for k in ("利息淨收益", "利息以外淨損益") if k in ix]
            for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", tb, re.S):
                c = detect._cells(tr)
                if len(c) != len(heads) or not re.fullmatch(r"\d{4}", c[0]):
                    continue
                rev = _num(c[rev_i]) if rev_i is not None else (
                    sum(v for v in (_num(c[i]) for i in sum_i) if v is not None) if len(sum_i) == 2 else None)
                out[c[0]] = {"rev": rev, "eps": _num(c[eps_i]) if eps_i is not None else None}
    return out


def news_ytd(body: str):
    """董事會財報公告內文的累計營收（千元）與累計 EPS。抓不到回 None。"""
    rev = re.search(r"累計至本期止營業收入[^:：]*[:：]\s*(-?[\d,]+)", body)
    eps = re.search(r"累計至本期止基本每股盈餘[^:：]*[:：]\s*\(?(-?[\d.]+)", body)
    if not (rev and eps):
        return None
    return {"rev": _num(rev.group(1)), "eps": _num(eps.group(1))}


def news_ytd_monthly(body: str):
    """金控、銀行季末月自結損益公告：表格第一列（公司本身）最後一個數字＝累計 EPS。抓不到回 None。"""
    m = re.search(r"累[計積]", body)
    if not m or not re.search(r"EPS|每股", body, re.I):
        return None
    after = body[m.start():]
    for line in after.splitlines()[1:]:
        line = re.sub(r"[(（][^)）]*[)）]", "", line)
        nums = re.findall(r"-?[\d,]+\.\d+|-?[\d,]+", line)
        if re.match(r"\s*[\u4e00-\u9fff]", line) and len(nums) >= 4:
            eps = _num(nums[-1])
            if eps is not None and "." in nums[-1] and abs(eps) < 100:
                return {"rev": None, "eps": eps}
            return None
    return None


class Fin:
    def __init__(self, cache):
        self.cache, self.t = cache, {}

    def cum(self, y, q):
        if q < 1:
            return {}
        if (y, q) not in self.t:
            try:
                self.t[(y, q)] = income_table(y, q, self.cache)
            except RuntimeError:
                self.t[(y, q)] = {}
        return self.t[(y, q)]

    def quarter(self, code, y, q, override=None):
        """單季 rev、eps；override＝本季累計（公告內文）。"""
        now = override or self.cum(y, q).get(code)
        if not now:
            return None
        if q == 1:
            return dict(now)
        prev = self.cum(y, q - 1).get(code)
        if not prev:
            return None
        return {k: (now[k] - prev[k]) if now.get(k) is not None and prev.get(k) is not None else None
                for k in ("rev", "eps")}

    def pack(self, code, qs, body_texts):
        y, q = int(qs[:4]), int(qs[-1])
        src = "財報"
        if code not in self.cum(y, q):
            ov = next((v for v in (news_ytd(b) for b in body_texts) if v), None)
            if not ov:
                ov = next((v for v in (news_ytd_monthly(b) for b in body_texts) if v), None)
            src = "公告內文" if ov else None
        else:
            ov = None
        cur = self.quarter(code, y, q, ov) if src else None
        ly = self.quarter(code, y - 1, q)
        pq = self.quarter(code, *((y, q - 1) if q > 1 else (y - 1, 4)))

        def pct(a, b):
            if a is None or b is None or b <= 0:
                return None
            return round((a / b - 1) * 100, 1)

        out = {"source": src, "q": qs, "cur": cur, "last_year": ly, "prev_q": pq,
               "note": None if src else "正式財報與公告內文都抓不到本季累計數字；照公告原文寫累計數，不自己相減"}
        if cur:
            out["rev_yoy"] = pct(cur.get("rev"), (ly or {}).get("rev"))
            out["rev_qoq"] = pct(cur.get("rev"), (pq or {}).get("rev"))
            out["eps_yoy"] = pct(cur.get("eps"), (ly or {}).get("eps"))
            out["eps_qoq"] = pct(cur.get("eps"), (pq or {}).get("eps"))
        for k in ("cur", "last_year", "prev_q"):
            if out[k] and out[k].get("eps") is not None:
                out[k]["eps"] = round(out[k]["eps"], 2)
        return out


# ---------------------------------------------------------------- 公告原文
def news_bodies(day: dt.date, cache):
    """{代號: [(日期, 時間, 主旨, 內文)]}，某一天上市＋上櫃全部重大訊息。"""
    out = {}
    for tk in ("sii", "otc"):
        data = {"step": "0", "firstin": "1", "off": "1", "TYPEK": tk,
                "year": str(day.year - 1911), "month": f"{day.month:02d}", "day": f"{day.day:02d}"}
        s = detect._post("/mops/web/ajax_t05st02", data, cache, f"{tk}_{day}.html")
        for form in re.findall(r"<form[^>]*>(.*?)</form>", s, re.S):
            h = {}
            for k, v in re.findall(r"name='h\d+?(\d)' value='(.*?)'", form, re.S):
                h[int(k)] = html.unescape(v)
            if len(h) < 9 or not re.fullmatch(r"\d{4}", h.get(1, "")):
                continue
            d = h[2]
            if d != day.strftime("%Y%m%d"):
                continue
            row = (day.isoformat(), h[3], h[4], h[8].strip())
            if row not in out.setdefault(h[1], []):
                out[h[1]].append(row)
    return out


# ---------------------------------------------------------------- 簡報
def slide_text(fname: str, cache):
    if not fname:
        return ""
    f = (cache / fname) if cache else None
    if f and f.exists():
        raw = f.read_bytes()
    else:
        r = requests.post(detect.MOPS + "/server-java/FileDownLoad",
                          data={"step": "9", "filePath": "/home/html/nas/STR/", "fileName": fname,
                                "functionName": "t100sb02_1"},
                          headers={**detect.UA, "Referer": detect.MOPS + "/mops/web/t100sb02_1"}, timeout=120)
        r.raise_for_status()
        raw = r.content
        if f:
            f.write_bytes(raw)
    try:
        if raw[:4] == b"%PDF":
            from pypdf import PdfReader
            txt = "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(raw)).pages)
        else:
            from pptx import Presentation
            txt = "\n".join(sh.text_frame.text for sl in Presentation(io.BytesIO(raw)).slides
                            for sh in sl.shapes if sh.has_text_frame)
    except Exception as e:  # noqa: BLE001
        return f"（簡報讀不出文字：{type(e).__name__}）"
    txt = re.sub(r"[ \t]+", " ", re.sub(r"\n\s*\n+", "\n", txt)).strip()
    return txt[:SLIDE_MAX]


# ---------------------------------------------------------------- 月營收
def monthly_revenue():
    out = {}
    for url in ("https://openapi.twse.com.tw/v1/opendata/t187ap05_L",
                "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap05_O"):
        try:
            rows = requests.get(url, headers=detect.UA, timeout=60).json()
        except Exception:  # noqa: BLE001
            continue
        for r in rows:
            code = r.get("公司代號") or r.get("CompanyCode")
            ym = r.get("資料年月") or r.get("DataYearMonth") or ""
            cur = r.get("營業收入-當月營收") or r.get("Revenue_CurrentMonth")
            yoy = r.get("營業收入-去年同月增減(%)") or r.get("Revenue_YearOnYear_Percentage") or \
                r.get("Revenue_PreviousYearSameMonth_Percentage")
            if code and ym:
                ym = str(ym)
                y = int(ym[:-2]) + (1911 if int(ym[:-2]) < 1000 else 0)
                out[code] = {"month": f"{y}-{ym[-2:]}", "rev": _num(str(cur)) if cur else None,
                             "yoy": round(_num(str(yoy)), 1) if yoy not in (None, "") and _num(str(yoy)) is not None else None}
    return out


def monthly_ok(m, day: dt.date, today: dt.date):
    """只留事件日前後已經公布的月份。openapi 只給最新一個月：每天照常跑時（資料日離事件日 4 天內）
    上個月可以用；補做舊日期時，上個月要等到 10 日（法定期限）後才算一定公布了，更新的月份一律不給。"""
    if not m:
        return None
    y, mo = (int(x) for x in m["month"].split("-"))
    prev_y, prev_m = (day.year, day.month - 1) if day.month > 1 else (day.year - 1, 12)
    if (y, mo) < (prev_y, prev_m) or ((y, mo) == (prev_y, prev_m) and (day.day > 10 or (today - day).days <= 4)):
        return m
    return None


# ---------------------------------------------------------------- 股價反應
def price_reaction(events, today: dt.date):
    import yfinance as yf
    tick = {e["code"]: e["code"] + (".TWO" if e.get("mk") == "上櫃" else ".TW") for e in events}
    start = (min(dt.date.fromisoformat(e["date"]) for e in events) - dt.timedelta(days=12)).isoformat()
    end = (today + dt.timedelta(days=1)).isoformat()
    df = yf.download(list(tick.values()) + ["^TWII"], start=start, end=end, auto_adjust=False,
                     progress=False, threads=False)["Close"]
    idx = df["^TWII"].dropna()
    days = [d.date() for d in idx.index]
    out = {}
    for e in events:
        d = dt.date.fromisoformat(e["date"])
        intraday = d in days and (e.get("time") or "99") < "13:30"
        later = [x for x in days if (x >= d if intraday else x > d)]
        if not later:
            out[e["code"]] = {"day": None, "note": "還沒有反應日收盤"}
            continue
        rd = later[0]
        i = days.index(rd)
        s = df[tick[e["code"]]].dropna()
        try:
            p1 = float(s.loc[str(rd)]) if hasattr(s.loc[str(rd)], "__float__") else float(s.loc[str(rd)].iloc[0])
            prev = s[s.index.date < rd]
            p0 = float(prev.iloc[-1])
        except Exception:  # noqa: BLE001
            out[e["code"]] = {"day": rd.isoformat(), "note": "缺股價"}
            continue
        r = (p1 / p0 - 1) * 100
        m = (float(idx.iloc[i]) / float(idx.iloc[i - 1]) - 1) * 100
        out[e["code"]] = {"day": rd.isoformat(), "close": round(p1, 2), "chg": round(r, 2),
                          "taiex": round(m, 2), "excess": round(r - m, 2)}
    return out


# ---------------------------------------------------------------- 主程式
def build(day: dt.date, today: dt.date, cache):
    ev = json.loads((DATA / "events" / f"{day}.json").read_text(encoding="utf-8"))["rows"]
    uni = detect.universe_for(day)
    uf = DATA / f"universe_{day.year}Q{(day.month - 1) // 3 + 1}.json"
    cap_asof = json.loads(uf.read_text(encoding="utf-8")).get("built") if uf.exists() else None
    for e in ev:
        e["cap_asof"] = cap_asof
        ann = [{"via": e["via"], "time": e.get("time")}]
        if e.get("conf") and e["via"] != "法說會":
            ann.append({"via": "法說會", "time": e.get("conf_time")})
        e["announce"] = ann
        e["mk"] = uni.get(e["code"], {}).get("mk", "上市")
        e["ind"] = uni.get(e["code"], {}).get("ind", "")
        e["cap"] = uni.get(e["code"], {}).get("cap")
    # 公告原文：事件日到今天
    bodies = {}
    d = day
    while d <= today:
        for c, rows in news_bodies(d, cache).items():
            bodies.setdefault(c, []).extend(rows)
        d += dt.timedelta(days=1)
    fin = Fin(cache)
    mrev = monthly_revenue()
    px = price_reaction(ev, today)
    out = []
    for e in ev:
        mine = bodies.get(e["code"], [])
        texts = [b[3] for b in mine]
        out.append({**e,
                    "fin": fin.pack(e["code"], e["q"], texts),
                    "news": [{"date": a, "time": b, "subject": c, "body": t[:3000]} for a, b, c, t in mine],
                    "slides": slide_text(e.get("file", ""), cache),
                    "monthly": monthly_ok(mrev.get(e["code"]), day, today),
                    "px": px.get(e["code"])})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", help="事件日（events/{日期}.json）")
    ap.add_argument("--pending", action="store_true", help="最近 14 天有 events、還沒有 evidence 的日期全做")
    ap.add_argument("--today", help="資料抓到哪天（預設今天，台北）")
    ap.add_argument("--cache")
    a = ap.parse_args()
    tz = dt.timezone(dt.timedelta(hours=8))
    today = dt.date.fromisoformat(a.today) if a.today else dt.datetime.now(tz).date()
    cache = Path(a.cache) if a.cache else None
    if a.pending:
        days = sorted(dt.date.fromisoformat(f.stem) for f in (DATA / "events").glob("*.json")
                      if not (DATA / "evidence" / f.name).exists()
                      and dt.date.fromisoformat(f.stem) >= today - dt.timedelta(days=14))
        if not days:
            print("tw-earnings evidence：沒有待做的日期")
        for d in days:
            write(d, today, cache)
        return
    if not a.date:
        ap.error("要給 --date 或 --pending")
    write(dt.date.fromisoformat(a.date), today, cache)


def write(day, today, cache):
    rows = build(day, today, cache)
    (DATA / "evidence").mkdir(parents=True, exist_ok=True)
    f = DATA / "evidence" / f"{day}.json"
    f.write_text(json.dumps({"date": day.isoformat(), "built": today.isoformat(), "n": len(rows), "rows": rows},
                            ensure_ascii=False, indent=1), encoding="utf-8")
    for r in rows:
        fz, p = r["fin"], r["px"] or {}
        print(r["code"], r["name"], r["via"], fz.get("source"), "EPS", (fz.get("cur") or {}).get("eps"),
              "yoy", fz.get("eps_yoy"), "rev yoy", fz.get("rev_yoy"), "px", p.get("day"), p.get("excess"),
              "slides", len(r["slides"]))


if __name__ == "__main__":
    main()
