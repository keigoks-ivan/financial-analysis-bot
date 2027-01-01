#!/usr/bin/env python3
"""產業報告分「現行」與「歷史參考」：只看檔名與日期，不改 id-meta、不搬檔。

規則：以主題（檔名 ID_{主題}_{YYYYMMDD}.html）為單位，看最新版的發布日。滿 6 個月＝歷史參考，其餘＝現行。
同一主題有新版，下次執行就自動回到現行。轉址空殼不算。

被 refresh_id_staleness.py（每週一排程）與 build_id_category_pages.py（新報告發布時）呼叫：
  sync_index()    更新 docs/id/index.html：卡片的最後更新日期、現行與歷史參考清單、各分類份數
  sync_banners()  報告頁首放橫幅（沿用 archive_banner）：歷史參考主題標「歷史參考」，現行主題的舊版標「已有新版」並連到新版；
                  現行主題的最新版不放
內容沒變就不寫檔。
"""
from __future__ import annotations

import calendar
import html as htmllib
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import archive_banner as ab  # noqa: E402

ID_DIR = Path(__file__).resolve().parent.parent / "docs" / "id"
INDEX = ID_DIR / "index.html"
MONTHS = 6
FN_RE = re.compile(r"^ID_(.+?)_(\d{8})(_full)?\.html$")
CARD_RE = re.compile(r'<article class="topic-card.*?</article>', re.S)
TITLE_RE = re.compile(r'(<a class="tc-title" href="/id/)(ID_[^"]+)(">)(.*?)(</a>)', re.S)
DATE_RE = re.compile(r"<!-- ID_DATE -->.*?<!-- /ID_DATE -->", re.S)
OLD_PILL_RE = re.compile(r"<!-- STALE_PILL:(ID_\S+) -->.*?<!-- /STALE_PILL:\1 -->", re.S)
LABEL = "歷史參考"
LABEL_OLD = "已有新版"


def taipei_today() -> date:
    return datetime.now(timezone(timedelta(hours=8))).date()


def add_months(d: date, n: int) -> date:
    y, m = divmod(d.year * 12 + d.month - 1 + n, 12)
    return date(y, m + 1, min(d.day, calendar.monthrange(y, m + 1)[1]))


def scan(today: date | None = None) -> dict:
    """主題 → {latest, date, historical, files:[(檔名, 日期)]}"""
    today = today or taipei_today()
    out: dict = {}
    for p in sorted(ID_DIR.glob("ID_*.html")):
        m = FN_RE.match(p.name)
        if not m or 'http-equiv="refresh"' in p.read_text(encoding="utf-8")[:4000].lower():
            continue
        d = datetime.strptime(m.group(2), "%Y%m%d").date()
        t = out.setdefault(m.group(1), {"files": [], "latest": None, "date": None})
        t["files"].append((p.name, d))
        if not m.group(3) and (t["date"] is None or d > t["date"]):
            t["latest"], t["date"] = p.name, d
    out = {k: v for k, v in out.items() if v["latest"]}
    for v in out.values():
        v["historical"] = add_months(v["date"], MONTHS) <= today
    return out


def theme_of(fn: str) -> str | None:
    m = FN_RE.match(fn)
    return m.group(1) if m else None


def card_theme(card: str) -> str | None:
    m = TITLE_RE.search(card)
    return theme_of(m.group(2)) if m else None


def categories(html: str) -> list[dict]:
    """隱藏的卡片區裡每個分類的範圍。必選消費沿用 cat-consumer 這個 id，靠標題分辨。"""
    zone = html.index('id="industry-analyst-injection-zone"')
    marks = list(re.finditer(r'<div class="category[^"]*"\s+id="cat-([a-z]+)"[^>]*>', html[zone:]))
    out = []
    for i, m in enumerate(marks):
        a = zone + m.start()
        b = zone + marks[i + 1].start() if i + 1 < len(marks) else html.index("<!-- /panel-reports -->")
        name = re.search(r"<h2>(.*?)</h2>", html[a:b]).group(1)
        mega = "staples" if m.group(1) == "consumer" and "必選消費" in name else m.group(1)
        out.append({"mega": mega, "name": name, "start": a, "end": b})
    return out


def _meta_mega(fn: str) -> str | None:
    m = re.search(r'id="id-meta"[^>]*>.*?"mega"\s*:\s*"([a-z]+)"', (ID_DIR / fn).read_text(encoding="utf-8"), re.S)
    return m.group(1) if m else None


def placement(html: str, themes: dict) -> tuple[dict, list[str]]:
    """主題 → (分類, 標題)。卡片重複放在兩個分類時只算一次，以報告自己的分類為準。"""
    seen: dict = {}
    for c in categories(html):
        for card in CARD_RE.findall(html[c["start"]:c["end"]]):
            m = TITLE_RE.search(card)
            t = theme_of(m.group(2)) if m else None
            if t in themes:
                title = re.sub(r"<span.*?</span>", "", m.group(4), flags=re.S)
                seen.setdefault(t, []).append((c["mega"], re.sub(r"<[^>]+>", "", title).strip()))
    out = {}
    for t, where in seen.items():
        if len({w[0] for w in where}) > 1:
            mega = _meta_mega(themes[t]["latest"])
            where = [w for w in where if w[0] == mega] or where
        out[t] = where[0]
    missing = [t for t in themes if t not in out]
    for t in missing:  # 沒有卡片的主題也要列出來，標題先用主題代號
        out[t] = (_meta_mega(themes[t]["latest"]) or "macro", t)
    return out, missing


def count_text(cur: int, old: int) -> str:
    return "・".join(x for x in (f"現行 {cur}" if cur else "", f"{LABEL} {old}" if old else "") if x) or "0 份"


def _sub1(pattern: str, repl: str, text: str, what: str) -> str:
    new, n = re.subn(pattern, lambda _: repl, text, count=1, flags=re.S)
    if n != 1:
        raise ValueError(f"index.html 找不到{what}")
    return new


def render_index(html: str, themes: dict) -> tuple[str, dict]:
    html = OLD_PILL_RE.sub("", html)
    html = re.sub(r"\.stale-pill\{[^}]*\}", "", html)
    html = DATE_RE.sub("", html)

    def dated(m):
        t = themes.get(theme_of(m.group(2)) or "")
        if not t:
            return m.group(0)
        return m.group(0) + f'<!-- ID_DATE --><span class="id-date">最後更新 {t["date"]}</span><!-- /ID_DATE -->'
    html = TITLE_RE.sub(dated, html)

    place, missing = placement(html, themes)
    cats = categories(html)
    groups = {c["mega"]: {"name": c["name"], "cur": [], "old": []} for c in cats}
    for t, (mega, title) in place.items():
        groups[mega]["old" if themes[t]["historical"] else "cur"].append((themes[t]["date"], title, themes[t]["latest"]))
    for g in groups.values():
        for k in ("cur", "old"):
            g[k].sort(key=lambda r: (-r[0].toordinal(), r[1]))

    def block(key):
        rows = []
        for mega, g in groups.items():
            if not g[key]:
                continue
            items = "\n".join(
                f'<li data-fn="{fn}"><a href="/id/{fn}">{htmllib.escape(htmllib.unescape(title))}</a><span class="id-date">{d}</span></li>'
                for d, title, fn in g[key])
            rows.append(f'<div class="id-group"><h3><a href="cat-{mega}.html">{g["name"]}</a> <span class="n">{len(g[key])}</span></h3>\n<ul>\n{items}\n</ul></div>')
        return "\n".join(rows)
    n_cur, n_old = (sum(len(g[k]) for g in groups.values()) for k in ("cur", "old"))
    lst = (f'<!-- ID_LIST:start -->\n<section class="id-list">\n<h2>現行 <span class="n">{n_cur} 個主題</span></h2>\n{block("cur")}\n</section>\n'
           f'<details class="id-list id-hist" id="id-hist"><summary>{LABEL}（{n_old} 個主題，最新版已滿 {MONTHS} 個月）</summary>\n{block("old")}\n</details>\n<!-- ID_LIST:end -->')
    html = _sub1(r"<!-- ID_LIST:start -->.*?<!-- ID_LIST:end -->", lst, html, "清單標記 ID_LIST")
    html = _sub1(r"<!-- ID_TOTAL:start -->.*?<!-- ID_TOTAL:end -->",
                 f'<!-- ID_TOTAL:start --><span class="item"><b>{n_cur}</b> 現行</span>\n      <span class="item"><b>{n_old}</b> {LABEL}</span><!-- ID_TOTAL:end -->', html, "總數標記 ID_TOTAL")
    for mega, g in groups.items():
        c = count_text(len(g["cur"]), len(g["old"]))
        name = re.escape(f"cat-{mega}.html")
        for what, pat in (("分類連結", rf'(<a href="{name}">[^<]*<span class="n">)[^<]*(</span>)'),
                          ("分類格", rf'(<a class="cat-summary-card" href="{name}".*?<span class="cs-count[^"]*">)[^<]*(</span>)')):
            html, n = re.subn(pat, lambda m: m.group(1) + c + m.group(2), html, count=1, flags=re.S)
            if n != 1:
                raise ValueError(f"index.html 找不到{what} {mega}")
    for c in reversed(categories(html)):  # 卡片區的份數
        g = groups[c["mega"]]
        seg = re.sub(r'(<span class="count">)[^<]*(</span>)', lambda m: m.group(1) + count_text(len(g["cur"]), len(g["old"])) + m.group(2),
                     html[c["start"]:c["end"]], count=1)
        html = html[:c["start"]] + seg + html[c["end"]:]
    return html, {"current": n_cur, "historical": n_old, "missing": missing}


def sync_index(today: date | None = None, dry_run: bool = False) -> tuple[bool, dict]:
    orig = INDEX.read_text(encoding="utf-8")
    new, info = render_index(orig, scan(today))
    if new != orig and not dry_run:
        INDEX.write_text(new, encoding="utf-8")
    return new != orig, info


def newer_banner(d: date, latest: str, latest_date: date) -> str:
    """現行主題的舊版：指向最新版。"""
    return ab.text_banner(LABEL_OLD, f"本報告最後更新於 {d}，同主題的新版在 {latest_date} 發布。", f"/id/{latest}", "看新版 →")


def banner_for(d: date, newer: str | None = None) -> str:
    if newer:
        return ab.text_banner(LABEL, f"本報告最後更新於 {d}，僅供歷史參考。這個主題已有新版。", f"/id/{newer}", "看新版 →")
    return ab.text_banner(LABEL, f"本報告最後更新於 {d}，僅供歷史參考。", "/id/", "看現行的產業報告 →")


def sync_banners(today: date | None = None, dry_run: bool = False) -> list[str]:
    """回傳有變動的檔名。"""
    changed = []
    for t in scan(today).values():
        for fn, d in t["files"]:
            p = ID_DIR / fn
            text = p.read_text(encoding="utf-8")
            if t["historical"]:
                new = ab.put_banner(text, banner_for(d, t["latest"] if d < t["date"] else None))
            elif d < t["date"]:
                new = ab.put_banner(text, newer_banner(d, t["latest"], t["date"]))
            else:
                new = ab.remove_banner(text)
            if new != text:
                changed.append(fn)
                if not dry_run:
                    p.write_text(new, encoding="utf-8")
    return changed
