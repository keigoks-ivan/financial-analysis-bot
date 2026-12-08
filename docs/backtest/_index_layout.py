"""LIVE renderer for /backtest/index.html — 依問題分七區的回測目錄（2026-10 重整）。

資料來源：_page_meta.py（每頁的白話標題、所屬區、狀態、一行說明）。
首頁結構：
  * 頁首：標題、七區跳轉、狀態標籤圖例。
  * ①～⑦ 七區，每區列出該區的頁；已否決、已退役的頁收在每區底部的摺疊區。
  * ① 只放一個入口（/long-track/ 系統主控台，實盤證據都在那邊）。
  * 「方法與術語」放在最後，不算七區。
  * 頁尾：頁數與日期由程式計算（看實際檔案，不手寫）。

子專區（房價與所得、各國股市結構、外部策略檢驗）各佔一個入口。

Run: python3 _build_index.py   （本模組由它匯入，不直接執行）
"""
from __future__ import annotations

import html as H
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import _page_meta as PM  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from site_nav import full_nav_block  # noqa: E402

NAV_BLOCK = full_nav_block("system", "bt")
ROOT = Path(__file__).parent
OUT = ROOT / "index.html"

LONG_TRACK_URL = "/long-track/"
ZONE_ID = {1: "z1", 2: "z2", 3: "z3", 4: "z4", 5: "z5", 6: "z6", 7: "z7", 8: "methods"}
CIRCLED = {1: "①", 2: "②", 3: "③", 4: "④", 5: "⑤", 6: "⑥", 7: "⑦"}
DEAD = ("rej", "ret")

# 子專區入口附帶的市場連結（各國股市結構：美／台／日／馬）
EXTRA_LINKS = {
    "/backtest/country_scan/us.html": [
        ("美國", "/backtest/country_scan/us.html"), ("台灣", "/backtest/country_scan/taiwan.html"),
        ("日本", "/backtest/country_scan/japan.html"), ("馬來西亞", "/backtest/country_scan/malaysia.html"),
    ],
}


def _desc(p: dict) -> str:
    d = p.get("desc", "")
    return d


def _entry(url: str, p: dict) -> str:
    st = p["status"]
    extra = EXTRA_LINKS.get(url)
    title = H.escape(p["title"], quote=False)
    if extra:
        links = " · ".join(f'<a href="{u}">{H.escape(n)}</a>' for n, u in extra)
        head = f'<span class="ov-title">{title}</span>'
        tail = f'<div class="ov-extra">各市場：{links}</div>'
    else:
        head = f'<a class="ov-title" href="{url}">{title}</a>'
        tail = ""
    return (f'<li class="ov-entry"><span class="ov-st ov-st-{st}">{PM.STATUS[st]}</span>'
            f'<div class="ov-main">{head}<div class="ov-desc">{H.escape(_desc(p), quote=False)}</div>{tail}</div></li>')


def _zone_html(z: int) -> str:
    title, intro = PM.ZONES[z]
    label = f'{CIRCLED[z]} {title}' if z in CIRCLED else title
    urls = PM.ZONE_ORDER[z]
    if z == 1:
        n = len(urls)
        body = (f'<ul class="ov-list"><li class="ov-entry"><span class="ov-st ov-st-live">{PM.STATUS["live"]}</span>'
                f'<div class="ov-main"><a class="ov-title" href="{LONG_TRACK_URL}">系統主控台：實單系統的每日狀態與 {n} 頁歷史檢驗</a>'
                f'<div class="ov-desc">實單配置、每日訊號與追蹤紀錄，以及 W52 規則時期留下的檢驗（前瞻證偽、重抽樣、保險價格、合併帳戶、慢熊頻率、候選方案與已否決方案）。證據頁的網址不變，列表在主控台的「實盤證據」一節。</div></div></li></ul>')
        count = 1
    else:
        live = [u for u in urls if PM.PAGES[u]["status"] not in DEAD]
        dead = [u for u in urls if PM.PAGES[u]["status"] in DEAD]
        body = '<ul class="ov-list">' + "".join(_entry(u, PM.PAGES[u]) for u in live) + "</ul>"
        if dead:
            nr = sum(PM.PAGES[u]["status"] == "rej" for u in dead)
            nt = sum(PM.PAGES[u]["status"] == "ret" for u in dead)
            cap = "、".join(x for x in (f"已否決 {nr} 頁" if nr else "", f"已退役 {nt} 頁" if nt else "") if x)
            body += (f'<details class="ov-dead"><summary>{cap}</summary><ul class="ov-list">'
                     + "".join(_entry(u, PM.PAGES[u]) for u in dead) + "</ul></details>")
        count = len(urls)
    return (f'<section class="ov-zone" id="{ZONE_ID[z]}"><h2 class="ov-zone-hd">{label}'
            f'<span class="ov-zone-n">{count} 項</span></h2>'
            f'<p class="ov-zone-intro">{H.escape(intro, quote=False)}</p>{body}</section>')


def zones_html() -> str:
    return "".join(_zone_html(z) for z in sorted(PM.ZONES))


def zone_counts() -> dict:
    """首頁每區顯示的項目數（①只算一個入口）。"""
    return {z: (1 if z == 1 else len(PM.ZONE_ORDER[z])) for z in PM.ZONES}


def jump_html() -> str:
    out = []
    for z in sorted(PM.ZONES):
        t = PM.ZONES[z][0]
        lab = f"{CIRCLED[z]} {t}" if z in CIRCLED else t
        out.append(f'<a href="#{ZONE_ID[z]}">{lab}</a>')
    return "".join(out)


def legend_html() -> str:
    return "".join(
        f'<li><span class="ov-st ov-st-{k}">{PM.STATUS[k]}</span>{H.escape(PM.STATUS_DEF[k], quote=False)}</li>'
        for k in ("live", "cand", "note", "rej", "ret"))


# ── 頁數與日期：看實際檔案，不手寫 ─────────────────────────────────────────
def _is_stub(text: str) -> bool:
    return 'http-equiv="refresh"' in text[:1500] and len(text) < 4000


def page_stats() -> dict:
    """docs/backtest 底下實際內容頁數（跳轉頁不算），並拆出三個子專區。"""
    total = 0
    sub = {"housing_gdp": 0, "vendor": 0, "country_scan": 0}
    for p in ROOT.rglob("*.html"):
        rel = p.relative_to(ROOT)
        if any(part.startswith(("_", "__")) for part in rel.parts) or "data" in rel.parts:
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if _is_stub(text):
            continue
        total += 1
        if rel.parts[0] in sub:
            sub[rel.parts[0]] += 1
    return {"total": total, **sub}


def _sections_for_check():
    """_build_index._completeness_check 讀的結構：[(label, [item…])]，item[0] 是網址。"""
    rows = [(PM.ZONES[z][0], [(u,) for u in PM.ZONE_ORDER[z]]) for z in PM.ZONES]
    rows.append(("已併入他頁（原網址跳轉）", [(u,) for u in PM.FOLDED]))
    rows.append(("主頁章節的完整版", [(u,) for u in PM.MEMBERS]))
    return [dict(rows=rows)]


SECTIONS = _sections_for_check()


def render() -> str:
    st = page_stats()
    html = TEMPLATE
    foot = (f"共 {st['total']} 頁（含房價與所得 {st['housing_gdp']} 頁、各國股市結構 {st['country_scan']} 頁、"
            f"外部策略檢驗 {st['vendor']} 頁）")
    for k, v in {
        "%NAV%": NAV_BLOCK,
        "%JUMP%": jump_html(),
        "%LEGEND%": legend_html(),
        "%ZONES%": zones_html(),
        "%PAGE_FOOT%": foot,
        "%NOW%": datetime.now().strftime("%Y-%m-%d"),
    }.items():
        html = html.replace(k, v)
    return html


TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
  <meta name="robots" content="noindex,nofollow">
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>量化回測：依問題找頁面 | InvestMQuest Research</title>
<link rel="stylesheet" href="/assets/imq-base.css">
<link rel="stylesheet" href="/assets/imq-bt-d.css">
<style>
/* 2026-12-08 D 深藍典藏：頁首深藍色帶、象牙底、卡片、3px 圓角小標籤。共用部分在 /assets/imq-bt-d.css，
   這裡只放目錄頁自己的元件。顏色字體用站頭的 --imq-* 變數，後備值是 D 色票。 */
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:var(--imq-f-body,'Inter','Noto Sans TC',-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif);background:var(--imq-paper,#f5f1e8);color:var(--imq-ink,#0c1a30);line-height:1.6;font-size:15px}
a{color:var(--imq-ink,#0c1a30);text-decoration:none}a:hover{text-decoration:underline}
.container{max-width:1100px;margin:0 auto;padding:0 1.5rem}
.crumb{font-size:12.5px}
.ov-jump{display:flex;flex-wrap:wrap;gap:8px;margin-top:20px}
.ov-jump a{padding:4px 11px;border:1px solid rgba(255,255,255,.3);border-radius:3px;font-size:13px;font-weight:500;color:rgba(255,255,255,.88);letter-spacing:.02em}
.ov-jump a:hover{border-color:var(--imq-brass2,#d9bd84);color:var(--imq-brass2,#d9bd84);text-decoration:none}
.ov-legend{list-style:none;display:flex;flex-wrap:wrap;gap:6px 20px;margin-top:16px;font-size:12.5px;color:rgba(255,255,255,.62)}
.ov-legend li{display:flex;align-items:center;gap:8px;min-width:0}
.ov-viable{display:block;margin-top:32px;padding:16px 22px;background:var(--imq-surface,#fffdf8);border:1px solid var(--imq-line,#e3dccd);border-left:3px solid var(--imq-brass,#b8924a);border-radius:0 6px 6px 0;box-shadow:var(--imq-sh,0 1px 2px rgba(10,29,59,.05),0 10px 30px rgba(10,29,59,.07));transition:border-color .15s,transform .15s}
.ov-viable:hover{text-decoration:none;border-color:var(--imq-brass,#b8924a);transform:translateY(-2px)}
.ov-viable b{font-family:var(--imq-f-display,'Noto Serif TC',Georgia,serif);font-size:19px;font-weight:700;color:var(--imq-navy,#0a1d3b)}
.ov-viable span{display:block;font-size:14px;color:var(--imq-ink2,#4c5a72);margin-top:4px}
.ov-zone{margin-top:52px}
.ov-zone-hd{font-family:var(--imq-f-display,'Noto Serif TC',Georgia,serif);font-size:24px;font-weight:700;line-height:1.35;color:var(--imq-navy,#0a1d3b);padding-left:14px;border-left:3px solid var(--imq-brass,#b8924a);display:flex;align-items:baseline;gap:12px;flex-wrap:wrap}
.ov-zone-n{font-family:var(--imq-f-num,'IBM Plex Mono',ui-monospace,monospace);font-size:12px;font-weight:500;color:var(--imq-ink3,#8590a3);letter-spacing:.04em}
.ov-zone-intro{font-size:14px;color:var(--imq-ink2,#4c5a72);margin:8px 0 16px;max-width:70ch;padding-left:17px}
.ov-list{list-style:none;border:1px solid var(--imq-line,#e3dccd);border-radius:6px;background:var(--imq-surface,#fffdf8);box-shadow:var(--imq-sh,0 1px 2px rgba(10,29,59,.05),0 10px 30px rgba(10,29,59,.07));overflow:hidden}
.ov-entry{display:flex;gap:14px;align-items:flex-start;padding:12px 18px;border-top:1px solid var(--imq-line,#e3dccd)}
.ov-entry:first-child{border-top:0}
.ov-main{min-width:0;flex:1}
.ov-title{font-weight:600;font-size:15px;color:var(--imq-navy,#0a1d3b);overflow-wrap:anywhere}
a.ov-title:hover{text-decoration:underline;text-decoration-color:var(--imq-brass2,#d9bd84);text-underline-offset:3px}
.ov-desc{font-size:13px;color:var(--imq-ink2,#4c5a72);margin-top:3px;line-height:1.65;overflow-wrap:anywhere}
.ov-extra{font-size:13px;margin-top:4px;color:var(--imq-ink2,#4c5a72)}.ov-extra a{font-weight:600;color:var(--imq-brass-ink,#9a7430)}
.ov-st{flex:0 0 auto;display:inline-block;font-size:11.5px;font-weight:600;padding:1px 7px;border-radius:3px;line-height:1.55;border:1px solid var(--imq-line,#e3dccd);background:transparent;margin-top:2px;white-space:nowrap;letter-spacing:.04em}
.ov-legend .ov-st{margin-top:0}
.ov-st-live{color:var(--imq-up,#1c7a4a);border-color:rgba(28,122,74,.4)}
.ov-st-cand{color:var(--imq-brass-ink,#9a7430);border-color:var(--imq-brass2,#d9bd84)}
.ov-st-note{color:var(--imq-ink2,#4c5a72);border-color:var(--imq-line,#e3dccd)}
.ov-st-rej{color:var(--imq-down,#b83a2e);border-color:rgba(184,58,46,.4)}
.ov-st-ret{color:var(--imq-ink3,#8590a3);border-color:var(--imq-line,#e3dccd)}
/* 深藍色帶上的圖例：白 30% 框，實盤用淺金框 */
.ov-legend .ov-st{border-color:rgba(255,255,255,.3);color:rgba(255,255,255,.88)}
.ov-legend .ov-st-live{border-color:var(--imq-brass2,#d9bd84);color:var(--imq-brass2,#d9bd84)}
.ov-legend .ov-st-rej{border-color:rgba(232,163,155,.55);color:#f0b9b1}
.ov-legend .ov-st-ret{color:rgba(255,255,255,.6)}
.ov-dead{margin-top:10px}
.ov-dead>summary{cursor:pointer;font-size:13.5px;font-weight:600;color:var(--imq-ink2,#4c5a72);padding:8px 2px}
.ov-dead>summary:hover{color:var(--imq-navy,#0a1d3b)}
.ov-dead .ov-list{margin-top:4px}
.ov-dead .ov-title{color:var(--imq-ink2,#4c5a72);font-weight:500}
footer{background:transparent;border-top:1px solid var(--imq-brass2,#d9bd84);color:var(--imq-ink3,#8590a3);text-align:center;padding:1.4rem 0;font-size:12.5px;margin-top:64px}
footer a{color:var(--imq-ink2,#4c5a72)}
@media(max-width:640px){
  .container{padding:0 1rem}
  .ov-entry{flex-direction:column;gap:6px;padding:12px 14px}
  .ov-zone-hd{font-size:21px}
}
</style>
</head>
<body>
%NAV%
<div class="page-hdr"><div class="container">
  <div class="crumb"><a href="/">首頁</a> / 量化回測</div>
  <h1><span class="btd-nb">量化回測：</span><span class="btd-nb">依你想回答的問題找頁面</span></h1>
  <div class="sub">分成七個問題，每頁標有狀態。已否決和已退役的頁收在各區底部，點開才會展開。</div>
  <div class="ov-jump">%JUMP%</div>
  <ul class="ov-legend">%LEGEND%</ul>
</div></div>

<div class="container">

<a class="ov-viable" href="/backtest/viable/"><b>可行策略專區</b><span>扣成本後賺錢、比什麼都不做好、實際下得了單的策略放在一起看。</span></a>

%ZONES%

</div>
<footer><div class="container">
  &copy; 2026 InvestMQuest Research · 量化回測 · %PAGE_FOOT% ·
  <a href="/backtest/glossary/">術語對照表</a> · 生成 %NOW%
</div></footer>
</body></html>
"""


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(render(), encoding="utf-8")
    print(f"Written {OUT} ({OUT.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
