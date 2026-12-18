"""台股財報日報：找出「某一天第一次公布季度成績」的大公司（零 LLM）。

母體：上市櫃、市值 ≥ 新台幣 1,000 億。每季財報季開始前定一次（1、4、7、10 月第一次執行時），
存 data/tw_earnings/universe_{YYYY}Q{n}.json，季中不換。

第一次公布＝下面兩種事件裡最早的一個（同一家公司、同一季只算一次，記在 state.json）：
  1. 公開資訊觀測站重大訊息：董事會通過（或決議、提報）第 N 季財務報告，或第 N 季自結損益。
  2. 公開資訊觀測站法說會一覽：公司自辦、說明季度成績的法說會。券商邀請的論壇、
     「就已公開之財務數字說明」的場次不算。

哪一季：主旨或法說說明有寫（第三季、3Q26、Q3…）就照寫的；沒寫就用事件日期往前最近一個
已結束、而且結束超過 7 天的季。寫的季跟日期推得的季不同，跳過（例如十月初還在講第二季）。

用法：
  python3 scripts/tw_earnings/detect.py --date 2026-11-12            # 抓當天，更新 state，輸出 events
  python3 scripts/tw_earnings/detect.py --backtest 2026-10-01 2026-11-30 --cache /tmp/mops
輸出 data/tw_earnings/events/{date}.json：當天第一次公布的公司清單（代號、名稱、季、管道、時間、
法說簡報檔名），給寫稿的排程讀。
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
import re
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[2]
DATA = Path(os.environ.get("TW_EARNINGS_DATA") or ROOT / "data" / "tw_earnings")   # 測試時可改到 /tmp
MOPS = "https://mopsov.twse.com.tw"
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"}
CAP_MIN = 1000.0   # 億元
SLEEP = 1.5

CN = {"一": 1, "二": 2, "三": 3, "四": 4}


# ---------------------------------------------------------------- 抓取
def _post(path, data, cache: Path | None, name: str) -> str:
    if cache:
        f = cache / name
        if f.exists() and f.stat().st_size > 2000:
            return f.read_text(encoding="utf-8", errors="ignore")
    last = None
    for i in range(3):
        try:
            r = requests.post(MOPS + path, data=data, headers=UA, timeout=60)
            r.raise_for_status()
            r.encoding = "utf-8"
            txt = r.text
            if cache:
                cache.mkdir(parents=True, exist_ok=True)
                (cache / name).write_text(txt, encoding="utf-8")
            time.sleep(SLEEP)
            return txt
        except requests.RequestException as e:   # noqa: PERF203
            last = e
            time.sleep(10 * (i + 1))
    raise RuntimeError(f"MOPS {path} 失敗：{last}")


def _cells(tr):
    return [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t))).strip()
            for t in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]


def roc(s):
    y, m, d = s.split("/")[:3]
    return dt.date(int(y) + 1911, int(m), int(d[:2]))


def fetch_news(day: dt.date, cache=None):
    """某一天的重大訊息（含當天 17:30 以後），上市＋上櫃。回傳 [(day, time, code, name, subject)]。
    要等那天過完再查才完整，所以每天只處理到昨天。"""
    out = []
    for tk in ("sii", "otc"):
        data = {"step": "0", "firstin": "1", "off": "1", "TYPEK": tk,
                "year": str(day.year - 1911), "month": f"{day.month:02d}", "day": f"{day.day:02d}"}
        s = _post("/mops/web/ajax_t05st02", data, cache, f"{tk}_{day}.html")
        for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", s, re.S):
            c = _cells(tr)
            if len(c) >= 5 and re.match(r"\d{3}/\d\d/\d\d$", c[0]) and re.fullmatch(r"\d{4}", c[2]):
                # 查詢結果會帶前一日 17:30 以後的公告；那些在前一日自己的查詢裡已經有，這裡略過
                if roc(c[0]) == day:
                    out.append((day, c[1], c[2], c[3], c[4]))
    return sorted(set(out))


def fetch_conf(year: int, month: int, cache=None):
    """該月法說會一覽，上市＋上櫃。回傳 [(date, time, code, name, summary, file)]。"""
    out = []
    for tk in ("sii", "otc"):
        data = {"encodeURIComponent": "1", "step": "1", "firstin": "1", "off": "1", "TYPEK": tk,
                "year": str(year - 1911), "month": f"{month:02d}", "co_id": ""}
        s = _post("/mops/web/ajax_t100sb02_1", data, cache, f"conf_{tk}_{year}-{month:02d}.html")
        for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", s, re.S):
            c = _cells(tr)
            if len(c) > 6 and re.fullmatch(r"\d{4}", c[0]) and re.match(r"\d{3}/\d\d/\d\d", c[2]):
                f = re.search(r"(\d{4,6}\d{8}M\d{3}\.(?:pdf|pptx?))", tr, re.I)
                out.append((roc(c[2]), c[3], c[0], c[1], c[5], f.group(1) if f else ""))
    return out


# ---------------------------------------------------------------- 判斷
def quarter_in(text):
    """文字裡寫明的季：(西元年或 None, 季)。"""
    m = re.search(r"(?:民國)?\s*(\d{2,4})\s*年(?:度)?\s*第\s*([一二三四1-4])\s*季", text)
    if m:
        y = int(m.group(1))
        return (y + 1911 if y < 1000 else y), CN.get(m.group(2)) or int(m.group(2))
    m = re.search(r"前([二三])季", text)
    if m:
        return None, CN[m.group(1)]
    if re.search(r"上半年|半年度", text):
        return None, 2
    m = re.search(r"第\s*([一二三四1-4])\s*季", text)
    if m:
        return None, CN.get(m.group(1)) or int(m.group(1))
    m = re.search(r"\b([1-4])\s*Q\s*'?(\d{2,4})?\b|\bQ([1-4])\s*'?(\d{2,4})?\b", text, re.I)
    if m:
        q = int(m.group(1) or m.group(3))
        y = m.group(2) or m.group(4)
        return ((int(y) + 2000 if y and len(y) == 2 else int(y) if y else None), q)
    return None


def quarter_for_date(d: dt.date):
    """事件日往前，最近一個結束超過 7 天的季。"""
    ends = []
    for y in (d.year - 1, d.year):
        for q, (m, dd) in enumerate([(3, 31), (6, 30), (9, 30), (12, 31)], 1):
            ends.append((dt.date(y, m, dd), y, q))
    ends = [e for e in ends if e[0] + dt.timedelta(days=7) < d]
    _, y, q = max(ends)
    return y, q


# 季度（或年度）＋財報／獲利字樣
NEWS_OK = re.compile(r"(第\s*[一二三四1-4]\s*季|前[二三]季|上半年|半年度|年度|全年).*(財務報[告表]|財報|獲利|損益|自結)")
NEWS_NO = re.compile(r"召開|更正|補正|延後|英文|日期變更|重編|轉換|增資|注意交易資訊|受邀|論壇|iXBRL|股利|除息|股東會|預計")
CONF_OK = re.compile(r"第\s*[一二三四1-4]\s*季|[1-4]\s*Q|Q\s*[1-4]|季度|財務報告|營運結果|營運成果|營運績效|財務業務|業績|經營績效|營運概況|營運狀況|財務數字|財務概況|法說會專區")
CONF_NO = re.compile(r"受邀|邀請|應邀|之邀|邀約|舉辦之|論壇|座談|Conference|Summit|Forum|Day\b|已公開|已公告|已發布")


# 金控、銀行每月公告「N 月份自結損益」；季末月（3、6、9、12 月）那一則就是該季第一次揭露
MONTH_SELF = re.compile(r"(\d{1,2}|十二|[一二三四五六七八九十])\s*月份?[^，。]{0,12}?(自結|稅後損益|盈餘)")
MCN = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10, "十二": 12}


def classify_news(row):
    d, t, code, name, subj = row
    if NEWS_NO.search(subj):
        return None
    m = MONTH_SELF.search(subj)
    if m and "季" not in subj:
        if not re.search(r"損益|盈餘|獲利|業績", subj):
            return None          # 只有月營收，不是獲利
        mo = MCN.get(m.group(1)) or int(m.group(1))
        if mo not in (3, 6, 9, 12):
            return None
        return {"date": d, "time": t, "code": code, "name": name, "via": "財報公告",
                "text": f"{subj}（第{mo // 3}季）"}
    if not NEWS_OK.search(subj):
        return None
    return {"date": d, "time": t, "code": code, "name": name, "via": "財報公告", "text": subj}


def classify_conf(row):
    d, t, code, name, summ, f = row
    if not CONF_OK.search(summ) or CONF_NO.search(summ):
        return None
    return {"date": d, "time": t, "code": code, "name": name, "via": "法說會", "text": summ, "file": f}


def assign_quarter(ev):
    y0, q0 = quarter_for_date(ev["date"])
    got = quarter_in(ev["text"])
    if got:
        y, q = got
        if q != q0 or (y and y != y0):
            return None       # 寫的季跟日期推得的季不同（多半是在講上一季），跳過
    return f"{y0}Q{q0}"


def events_for_day(day, universe, news, confs):
    out = []
    for r in news:
        if r[0] == day and r[2] in universe:
            e = classify_news(r)
            if e:
                out.append(e)
    for r in confs:
        if r[0] == day and r[2] in universe:
            e = classify_conf(r)
            if e:
                out.append(e)
    for e in out:
        e["q"] = assign_quarter(e)
    return [e for e in out if e["q"]]


def update(day, universe, news, confs, state):
    """把當天事件併進 state（每家每季只留最早一筆），回傳當天第一次公布的清單。"""
    new = {}
    for e in sorted(events_for_day(day, universe, news, confs), key=lambda e: (e["time"] or "99", e["via"] != "法說會")):
        q, c = e["q"], e["code"]
        seen = state.setdefault(q, {})
        if c in seen and seen[c]["date"] < day.isoformat():
            continue
        if c in new:
            if e["via"] == "法說會" and not new[c].get("file"):
                new[c]["file"] = e.get("file", "")
                new[c]["conf"] = e["text"]
                new[c]["conf_time"] = e["time"]
            continue
        rec = {"code": c, "name": universe[c]["n"], "q": q, "date": day.isoformat(), "time": e["time"],
               "via": e["via"], "text": e["text"], "file": e.get("file", ""), "cap": universe[c]["cap"]}
        if e["via"] == "法說會":
            rec["conf"] = e["text"]
        new[c] = rec
        seen[c] = {"date": day.isoformat(), "via": e["via"]}
    # 同一天公司自辦的法說會（說明文字沒寫「第 N 季」也算，例如「召開中文法人說明會」）把簡報接上
    for r in confs:
        c = r[2]
        if r[0] == day and c in new and not new[c].get("file") and r[5] and not CONF_NO.search(r[4]):
            new[c]["file"], new[c]["conf"] = r[5], r[4]
            new[c]["conf_time"] = r[1]
    return sorted(new.values(), key=lambda r: -r["cap"])


# ---------------------------------------------------------------- 母體
def build_universe():
    sys.path.insert(0, str(ROOT / "scripts"))
    from build_tw_revenue_db import company_meta   # 同一套市值算法
    meta = company_meta()
    return {c: {"n": n, "mk": mk, "ind": ind, "cap": cap} for c, (n, mk, ind, cap) in meta.items()
            if cap and cap >= CAP_MIN}


def universe_for(day: dt.date):
    q = (day.month - 1) // 3 + 1
    f = DATA / f"universe_{day.year}Q{q}.json"
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))["rows"]
    rows = build_universe()
    DATA.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"built": day.isoformat(), "cap_min": CAP_MIN, "n": len(rows), "rows": rows},
                            ensure_ascii=False, indent=0), encoding="utf-8")
    return rows


# ---------------------------------------------------------------- 主程式
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date")
    ap.add_argument("--backtest", nargs=2)
    ap.add_argument("--cache")
    ap.add_argument("--universe", help="測試用：指定母體 json（{代號:{n,cap}}）")
    a = ap.parse_args()
    cache = Path(a.cache) if a.cache else None

    if a.backtest:
        d0, d1 = (dt.date.fromisoformat(x) for x in a.backtest)
        uni = json.loads(Path(a.universe).read_text()) if a.universe else universe_for(d0)
        confs, months = [], sorted({(d.year, d.month) for d in (d0 + dt.timedelta(n) for n in range((d1 - d0).days + 1))})
        for y, m in months:
            confs += fetch_conf(y, m, cache)
        state, d = {}, d0
        while d <= d1:
            if d.weekday() < 5:
                news = fetch_news(d, cache)
                for r in update(d, uni, news, confs, state):
                    print(r["date"], r["q"], r["code"], r["name"], r["via"], (r.get("conf") or r["text"])[:50])
            d += dt.timedelta(days=1)
        print(json.dumps({q: len(v) for q, v in state.items()}, ensure_ascii=False))
        return

    # 每天下午跑：從上次處理到的那天的隔天，一路補到 --date（預設昨天，台北時間），週末也查
    tz = dt.timezone(dt.timedelta(hours=8))
    end = dt.date.fromisoformat(a.date) if a.date else dt.datetime.now(tz).date() - dt.timedelta(days=1)
    sf = DATA / "state.json"
    state = json.loads(sf.read_text(encoding="utf-8")) if sf.exists() else {}
    last = state.get("_last")
    day = dt.date.fromisoformat(last) + dt.timedelta(days=1) if last else end
    day = max(day, end - dt.timedelta(days=13))      # 最多往回補兩週
    (DATA / "events").mkdir(parents=True, exist_ok=True)
    confs_by_month = {}
    while day <= end:
        uni = universe_for(day)
        ym = (day.year, day.month)
        if ym not in confs_by_month:
            confs_by_month[ym] = fetch_conf(day.year, day.month, cache)
        new = update(day, uni, fetch_news(day, cache), confs_by_month[ym], state)
        if new:
            (DATA / "events" / f"{day}.json").write_text(
                json.dumps({"date": day.isoformat(), "n": len(new), "rows": new}, ensure_ascii=False, indent=1),
                encoding="utf-8")
        print(f"tw-earnings {day}：{len(new)} 家第一次公布" + ("：" + "、".join(r["name"] for r in new) if new else ""))
        state["_last"] = day.isoformat()
        day += dt.timedelta(days=1)
    sf.write_text(json.dumps(state, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")

if __name__ == "__main__":
    main()
