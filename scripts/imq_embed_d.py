"""選股主控台 iframe 片段的 D 深藍典藏樣式（2026-12-08）。

嵌入頁沒有全站站頭，拿不到站頭樣式的 `:root --imq-*`，所以每個片段自己帶一份（值照
~/Projects/imq-redesign/SPEC.md 的色票表）。只換長相：文字、數字、連結、欄位、排序不動。

用法：
- 產生器在寫檔前呼叫 `apply(html)`：頭部加字體、`<style>` 開頭放變數、結尾放元件樣式。
  已套過的 html 再呼叫會先拿掉舊的再套，結果不變（可重複執行）。
- 舊 token（--paper／--card／--ink／--line／--accent…）在尾段改指向 D 的值，片段裡原本引用
  舊 token 的規則一次跟著換；燈號與狀態底色（綠／琥珀／紅的淡底）保留原值與含義。
"""
import re

VARS = (
    "--imq-paper:#f5f1e8;--imq-surface:#fffdf8;--imq-ink:#0c1a30;--imq-ink2:#4c5a72;--imq-ink3:#8590a3;"
    "--imq-line:#e3dccd;--imq-rule:#0a1d3b;--imq-navy:#0a1d3b;--imq-navy2:#132f5c;--imq-brass:#b8924a;"
    "--imq-brass2:#d9bd84;--imq-brass-ink:#9a7430;--imq-up:#1c7a4a;--imq-down:#b83a2e;--imq-red:#b83a2e;"
    "--imq-track:#e8e1d2;--imq-grid:#ebe5d8;--imq-zebra:#faf6ec;"
    "--imq-sh:0 1px 2px rgba(10,29,59,.05),0 10px 30px rgba(10,29,59,.07);"
    "--imq-s1:#1f4e96;--imq-s2:#a97a25;--imq-s3:#1f8a70;--imq-s4:#b83a2e;--imq-s5:#7a5bb5;--imq-s6:#d4628f;"
    "--imq-f-display:'Noto Serif TC',Georgia,serif;"
    "--imq-f-brand:'Playfair Display','Noto Serif TC',Georgia,serif;"
    "--imq-f-body:'Inter','Noto Sans TC',-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;"
    "--imq-f-num:'IBM Plex Mono',ui-monospace,SFMono-Regular,Menlo,monospace;"
)

FONT_LINK = (
    '<link rel="preconnect" href="https://fonts.googleapis.com">'
    '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
    '<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800'
    '&family=IBM+Plex+Mono:wght@400;500;600&family=Noto+Serif+TC:wght@600;700'
    '&family=Noto+Sans+TC:wght@400;500;700&family=Playfair+Display:wght@600;700&display=swap" rel="stylesheet">'
)

# 尾段：舊 token 改指 D 值，再加元件樣式。放在片段自己的 <style> 最後面，才壓得過它。
TAIL = """
/* ── D 深藍典藏：舊 token 改指 D 值 ── */
:root{
  --paper:var(--imq-paper);--card:var(--imq-surface);--ink:var(--imq-ink);--body:var(--imq-ink);--sec:var(--imq-ink2);
  --muted:var(--imq-ink3);--line:var(--imq-line);--line-soft:color-mix(in srgb,var(--imq-line) 45%,var(--imq-surface));--accent:var(--imq-navy);--accent-ink:var(--imq-navy2);
  --pos:var(--imq-up);--neg:var(--imq-down);--gold:var(--imq-brass);--gold-deep:var(--imq-brass-ink);
  --sh-1:var(--imq-sh);--sh-2:var(--imq-sh);--r:6px;
  --serif:var(--imq-f-display);--sans:var(--imq-f-body);--mono:var(--imq-f-num);
  --bg:var(--imq-paper);--bg-soft:var(--imq-zebra);--border:var(--imq-line);--border-soft:color-mix(in srgb,var(--imq-line) 45%,var(--imq-surface));
  --text:var(--imq-ink);--text-sec:var(--imq-ink2);--accent-hover:var(--imq-navy2);
  --green:var(--imq-up);--amber:#a16207;
  --shadow-sm:var(--imq-sh);--shadow-md:var(--imq-sh);
}
html,body{background:var(--imq-paper)}
body{color:var(--imq-ink);font-family:var(--imq-f-body)}
a{color:var(--imq-navy)}
/* 頁首說明（片段自己的 hero）：跟外殼同底、不要另一層色塊 */
.hero{background:transparent;border-bottom:1px solid var(--imq-line)}
.hero h1,.hero-h1,h1{font-family:var(--imq-f-display);color:var(--imq-ink)}
.hero-stat,.stat,.chip.stat-chip{background:var(--imq-surface);border:1px solid var(--imq-line);border-radius:6px;box-shadow:var(--imq-sh)}
.hero-stat strong,.stat strong{font-family:var(--imq-f-num);color:var(--imq-navy)}
/* 卡片：surface 底、1px 線、6px 圓角、D 陰影 */
.block,.track-card,.shape-card,.layer,details.card-block,details.fold,.cand-wrap,.overview-wrap,.tbl-card,.cockpit-link{
  background:var(--imq-surface);border-color:var(--imq-line);border-radius:6px;box-shadow:var(--imq-sh)}
.block{border-top:3px solid var(--imq-navy)}
.shape-card{border-left:3px solid var(--imq-brass)}
.s-breakout,.s-cyclical,.s-momentum,.s-theme{border-left-color:var(--imq-brass)}
/* 區塊標題：襯線＋左側 3px 金線 */
.block h2,.block-h,.seat-section,.section-head h2,.sec-title{
  font-family:var(--imq-f-display);color:var(--imq-ink);border-left:3px solid var(--imq-brass);padding-left:10px}
.block-h .step{background:var(--imq-navy);border-radius:3px;font-family:var(--imq-f-num)}
.shape-card h3,.layer h3,.track-card h3{font-family:var(--imq-f-display);color:var(--imq-ink)}
.group-title .dot{background:var(--imq-brass)}
.hero .eyebrow,.eyebrow{color:var(--imq-brass-ink);font-family:var(--imq-f-num)}
.hero .eyebrow::before{background:var(--imq-brass)}
.layer .lno{color:var(--imq-brass-ink)}
/* 卡片裡的卡片不再疊框與陰影 */
.block .track-card,.block .stat,.block .layer,.block .shape-card,.block details.card-block,.block details.fold{box-shadow:none}
.rc-card{border:0;border-left:3px solid var(--imq-brass);border-radius:0 6px 6px 0;background:var(--imq-zebra)}
/* 表格：深藍表頭白字、偶數列斑馬 */
table th,.bw-lamp-rules th,.rc-card th{background:var(--imq-navy)!important;color:#fff!important;border-bottom:0;letter-spacing:.06em;font-family:var(--imq-f-num)}
table th a{color:#fff!important}
table td{border-bottom:1px solid color-mix(in srgb,var(--imq-line) 70%,var(--imq-surface));font-family:var(--imq-f-num);font-variant-numeric:tabular-nums}
table td.left,table th.left{font-family:var(--imq-f-body)}
table tbody tr:nth-child(even):not([class]) td{background:var(--imq-zebra)}
table tbody tr:hover td,table tr:hover td{background:#f1ebdc}
table.cand th{position:sticky;top:0}
table.cand .tkr,table.cand td{font-family:var(--imq-f-num)}
table.cand .remark{font-family:var(--imq-f-body)}
td a,.overview-tbl a.tk-link{color:var(--imq-navy);font-weight:700}
.pos,td.big,.seg-in{color:var(--imq-up)}.neg{color:var(--imq-down)}
/* 小標籤：3px 圓角 */
.tag,.prov,.plabel,.qg,.cov,.verdict,.de-warn,.eps-flag,.gtag,.chip,.ddbadge,.earnbadge,.lampbadge,.layer .status,code{border-radius:3px}
.chip{background:var(--imq-surface);border:1px solid var(--imq-line)}
/* 註記框：左邊 3px 金線 */
.note,.veto-ctrl,.howto,.privacy,.transparency,.hero .gov,.queue-note,.track-desc.warn-inline{
  border-left:3px solid var(--imq-brass);border-radius:0 6px 6px 0;background:var(--imq-surface)}
.warn,.stat.warn,.queue-note,.track-desc.warn-inline{background:#fbf3df}
.stat.warn{border-radius:6px}
details.bench-wrap{border-color:var(--imq-brass);border-radius:6px}
details.card-block>summary:hover,details.bench-wrap>summary{background:transparent}
details.card-block>summary:hover{background:var(--imq-zebra)}
details.bench-wrap>summary,.ref-title{font-family:var(--imq-f-display)}
footer{background:transparent;border-top:1px solid var(--imq-line)}
"""

_MARK_A = "/* imq-embed-d:begin */"
_MARK_B = "/* imq-embed-d:end */"


def apply(html: str, extra_tail: str = "") -> str:
    """把 D 樣式套進一份完整 html（含 <head>）。可重複執行。"""
    # 先拿掉舊的
    html = re.sub(r"<!--imq-embed-d-fonts-->.*?<!--/imq-embed-d-fonts-->", "", html, flags=re.S)
    html = re.sub(re.escape(_MARK_A) + r".*?" + re.escape(_MARK_B), "", html, flags=re.S)
    if "fonts.googleapis.com/css2" not in html:
        fonts = "<!--imq-embed-d-fonts-->" + FONT_LINK + "<!--/imq-embed-d-fonts-->"
        html = _add_fonts(html, fonts)
    head_vars = f"{_MARK_A}:root{{{VARS}}}{_MARK_B}"
    # 變數放第一個 <style> 的開頭
    html = re.sub(r"(<style[^>]*>)", lambda m: m.group(1) + head_vars, html, count=1)
    tail = f"{_MARK_A}{TAIL}{extra_tail}{_MARK_B}"
    # 元件樣式放最後一個 <style> 的結尾
    idx = html.rfind("</style>")
    if idx < 0:
        raise ValueError("no <style> in html")
    return html[:idx] + tail + html[idx:]


def _add_fonts(html: str, fonts: str) -> str:
    i = html.find("<style")
    return html[:i] + fonts + html[i:]
