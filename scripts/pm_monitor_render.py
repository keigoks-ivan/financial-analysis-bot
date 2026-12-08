#!/usr/bin/env python3
"""
pm_monitor_render.py — docs/pm/MONITOR_YYYYMMDD.md -> docs/pm/index.html

position-thesis-monitor sub-agent 每週吐一份新的 docs/pm/MONITOR_YYYYMMDD.md
(純 markdown)。這支腳本掃 docs/pm/ 底下全部 MONITOR_*.md，取檔名日期最新的一份，
把它轉成 HTML 內嵌進 docs/pm/index.html（沿用既有頁首 imq-nav / 樣式 / 版型），並
重建「歷史週掃報告」清單（全部 MONITOR_*.md，新到舊）。

不依賴任何外部套件（repo 慣例：只用 python3 標準庫）；md -> html 轉換是這支腳本
自己手寫的簡易 parser（見 _MdToHtml 一段），只涵蓋 MONITOR_*.md 實際會用到的語法：
標題 #..####、水平線 ---、表格、有序/無序清單（含一層巢狀 list 或巢狀表格）、
blockquote、粗體 **、行內 code `、連結 [text](url)。

用法：
  python3 scripts/pm_monitor_render.py

Idempotent：同一批 MONITOR_*.md 重跑會產生相同的 docs/pm/index.html（只有
「頁面更新」時間戳會變），可放進雲端週排程重複執行。

風格對齊 scripts/pm_render.py（已於 2026-07-19 歸檔至 _archived/scripts/，但
仍是本 repo「PM 渲染腳本」的既有寫法參照：純函式、REPO 常數、main() 收尾印訊息）。
"""
import html
import re
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from site_nav import active_for, full_nav_block  # noqa: E402  站頭正本

REPO = Path(__file__).resolve().parent.parent
PM_DIR = REPO / "docs" / "pm"
INDEX_PATH = PM_DIR / "index.html"

MONITOR_RE = re.compile(r"^MONITOR_(\d{8})\.md$")


# ── discover reports ────────────────────────────────────────────────────────
def find_reports():
    """Return list of (date_str 'YYYY-MM-DD', yyyymmdd, Path), newest first."""
    reports = []
    for p in PM_DIR.glob("MONITOR_*.md"):
        m = MONITOR_RE.match(p.name)
        if not m:
            continue
        yyyymmdd = m.group(1)
        date_str = f"{yyyymmdd[0:4]}-{yyyymmdd[4:6]}-{yyyymmdd[6:8]}"
        reports.append((date_str, yyyymmdd, p))
    reports.sort(key=lambda t: t[1], reverse=True)
    return reports


# ── inline markdown (bold / code / links) ───────────────────────────────────
_BOLD_RE = re.compile(r"\*\*([^*]+)\*\*")
_CODE_RE = re.compile(r"`([^`]+)`")
_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")


def inline_md(text: str) -> str:
    text = html.escape(text, quote=False)

    code_spans = []

    def _stash_code(m):
        code_spans.append(m.group(1))
        return f"\x00CODE{len(code_spans) - 1}\x00"

    text = _CODE_RE.sub(_stash_code, text)
    text = _LINK_RE.sub(lambda m: f'<a href="{m.group(2)}">{m.group(1)}</a>', text)
    text = _BOLD_RE.sub(r"<strong>\1</strong>", text)

    def _restore_code(m):
        return f"<code>{code_spans[int(m.group(1))]}</code>"

    text = re.sub(r"\x00CODE(\d+)\x00", _restore_code, text)
    return text


# ── block-level markdown -> html ────────────────────────────────────────────
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
_HR_RE = re.compile(r"^-{3,}$")
_OL_RE = re.compile(r"^(\d+)\.\s+(.*)$")
_UL_RE = re.compile(r"^[-*+]\s+(.*)$")
_TABLE_SEP_RE = re.compile(r"^\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?$")
_HEADING_TAG = {1: "h2", 2: "h3", 3: "h4", 4: "h5", 5: "h6", 6: "h6"}


def _is_table_sep(line: str) -> bool:
    return bool(_TABLE_SEP_RE.match(line.strip()))


def _split_row(line: str):
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    s = s.replace("\\|", "\x00PIPE\x00")
    cells = [c.strip().replace("\x00PIPE\x00", "|") for c in s.split("|")]
    return [inline_md(c) for c in cells]


def _parse_table(lines, i):
    n = len(lines)
    header = _split_row(lines[i])
    i += 2  # header + separator row
    rows = []
    while i < n and lines[i].strip().startswith("|"):
        rows.append(_split_row(lines[i]))
        i += 1
    thead = "<tr>" + "".join(f"<th>{c}</th>" for c in header) + "</tr>"
    tbody = "".join(
        "<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows
    )
    out = f'<div class="tbl"><table><thead>{thead}</thead><tbody>{tbody}</tbody></table></div>'
    return out, i


def _parse_list(lines, i, indent=0):
    n = len(lines)
    ordered = None
    items = []
    while i < n:
        raw = lines[i]
        if not raw.strip():
            break
        cur_indent = len(raw) - len(raw.lstrip(" "))
        stripped = raw.strip()
        if cur_indent < indent:
            break
        if cur_indent > indent:
            if not items:
                break
            if stripped.startswith("|") and i + 1 < n and _is_table_sep(lines[i + 1]):
                nested_html, i = _parse_table(lines, i)
            elif _OL_RE.match(stripped) or _UL_RE.match(stripped):
                nested_html, i = _parse_list(lines, i, indent=cur_indent)
            else:
                break
            items[-1] = items[-1][: -len("</li>")] + nested_html + "</li>"
            continue
        m_ol = _OL_RE.match(stripped)
        m_ul = _UL_RE.match(stripped)
        if m_ol and ordered is not False:
            ordered = True
            items.append(f"<li>{inline_md(m_ol.group(2))}</li>")
            i += 1
        elif m_ul and ordered is not True:
            ordered = False
            items.append(f"<li>{inline_md(m_ul.group(1))}</li>")
            i += 1
        else:
            break
    tag = "ol" if ordered else "ul"
    return f"<{tag}>{''.join(items)}</{tag}>", i


def md_to_html(md_text: str) -> str:
    lines = md_text.replace("\r\n", "\n").split("\n")
    n = len(lines)
    i = 0
    out = []
    while i < n:
        line = lines[i]
        stripped = line.strip()
        if not stripped:
            i += 1
            continue
        m = _HEADING_RE.match(line)
        if m:
            level = len(m.group(1))
            tag = _HEADING_TAG.get(level, "h6")
            out.append(f"<{tag}>{inline_md(m.group(2).strip())}</{tag}>")
            i += 1
            continue
        if _HR_RE.match(stripped):
            out.append("<hr>")
            i += 1
            continue
        if stripped.startswith(">"):
            quote_lines = []
            while i < n and lines[i].strip().startswith(">"):
                quote_lines.append(inline_md(lines[i].strip()[1:].strip()))
                i += 1
            out.append("<blockquote>" + "<br>".join(quote_lines) + "</blockquote>")
            continue
        if stripped.startswith("|") and i + 1 < n and _is_table_sep(lines[i + 1]):
            table_html, i = _parse_table(lines, i)
            out.append(table_html)
            continue
        if _OL_RE.match(stripped) or _UL_RE.match(stripped):
            list_html, i = _parse_list(lines, i, indent=0)
            out.append(list_html)
            continue
        out.append(f"<p>{inline_md(stripped)}</p>")
        i += 1
    return "\n".join(out)


# ── CJK + half-width punctuation normalization (post-render safety pass) ────
_CJK_CLASS = r"[㐀-䶿一-鿿豈-﫿]"
_PUNCT_MAP = {",": "，", ".": "。", ":": "：", ";": "；", "!": "！", "?": "？"}
_CJK_PUNCT_RE = re.compile(_CJK_CLASS + r"([,.:;!?])")
_SKIP_TAGS = {"script", "style", "code", "pre", "textarea"}
_TAG_SPLIT_RE = re.compile(r"(<[^>]+>)")
_TAG_NAME_RE = re.compile(r"^</?\s*([a-zA-Z][a-zA-Z0-9]*)")


def _cjk_punct_sub(m: re.Match) -> str:
    return m.group(0)[0] + _PUNCT_MAP[m.group(1)]


def normalize_punct(full_html: str) -> str:
    """Full-width-ify CJK-adjacent half-width , . : ; ! ? in text nodes only.

    Tag-aware: never touches tag markup/attributes, and never touches text
    inside <script>/<style>/<code>/<pre>/<textarea> (those are code/markup,
    not Chinese prose).
    """
    tokens = _TAG_SPLIT_RE.split(full_html)
    skip_depth = 0
    out = []
    for tok in tokens:
        if tok.startswith("<") and tok.endswith(">"):
            m = _TAG_NAME_RE.match(tok)
            name = m.group(1).lower() if m else ""
            is_close = tok.startswith("</")
            self_closing = tok.rstrip(">").endswith("/") or name in ("br", "hr", "img", "meta", "link")
            if name in _SKIP_TAGS and not self_closing:
                if is_close:
                    skip_depth = max(0, skip_depth - 1)
                else:
                    skip_depth += 1
            out.append(tok)
        else:
            if skip_depth > 0:
                out.append(tok)
            else:
                out.append(_CJK_PUNCT_RE.sub(_cjk_punct_sub, tok))
    return "".join(out)


# ── history list + head/foot template ───────────────────────────────────────
def render_history_list(reports, latest_yyyymmdd):
    items = []
    for date_str, yyyymmdd, _p in reports:
        label = f"{date_str}（最新）" if yyyymmdd == latest_yyyymmdd else date_str
        cur_cls = ' class="cur"' if yyyymmdd == latest_yyyymmdd else ""
        items.append(
            f'<li{cur_cls}><a href="/pm/MONITOR_{yyyymmdd}.md">{label}</a></li>'
        )
    return "\n".join(items)


HEAD_NAV = """<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<title>持倉週掃｜InvestMQuest Research</title>
<meta name="description" content="每週掃全持倉與近期研究 DD 的否證指標、催化劑時程、thesis 老化與產業 ID kill 門檻——手動/cron 觸發的分流報告索引。">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Noto+Sans+TC:wght@400;500;600;700&family=Noto+Serif+TC:wght@600;700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/assets/imq-base.css">
<style>
:root{--brand:#0d2244;--bg:#f7f3ea;--card:#fff;--text:#0c1521;--muted:#8a94a3;--border:#e5dfd0;
  --green:#15803d;--red:#b91c1c;--amber:#a16207;--blue:#1d4ed8;--r:12px}
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:'Inter','Noto Sans TC',-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;
  background:var(--bg);color:var(--text);line-height:1.7;font-size:14px}
a{color:var(--brand);text-decoration:none}a:hover{text-decoration:underline}
.container{max-width:960px;margin:0 auto;padding:0 1.5rem}
.page-hdr{padding:1.6rem 0 1.2rem;background:var(--card);border-bottom:1px solid var(--border)}
.page-hdr h1{font-family:'Noto Serif TC',serif;font-size:1.55rem;font-weight:700}
.page-hdr .sub{color:var(--muted);font-size:.86rem;margin-top:.3rem;max-width:720px}
.crumb{font-size:.8rem;color:var(--muted);margin-bottom:.35rem}.crumb a{color:var(--muted)}
.badge{display:inline-block;font-size:.72rem;font-weight:700;padding:.16rem .6rem;border-radius:99px;background:#e8eef5;color:var(--blue);margin-top:.5rem}
.hist{background:var(--card);border:1px solid var(--border);border-radius:var(--r);padding:1rem 1.2rem;margin:1.1rem 0}
.hist h3{font-size:.9rem;margin-bottom:.5rem}
.hist ul{list-style:none;display:flex;flex-wrap:wrap;gap:.4rem}
.hist li a{font-size:.82rem;font-weight:600;padding:.3rem .7rem;border:1px solid var(--border);border-radius:6px;display:inline-block}
.hist li.cur a{background:var(--text);color:#fff;border-color:var(--text)}
.report{background:var(--card);border:1px solid var(--border);border-radius:var(--r);padding:1.3rem 1.5rem;margin:1.1rem 0}
.report h2{font-family:'Noto Serif TC',serif;font-size:1.25rem;color:var(--brand);margin:1.1rem 0 .5rem;padding-bottom:.25rem;border-bottom:1px solid var(--border)}
.report h3{font-size:1.02rem;margin:.9rem 0 .4rem;color:var(--brand)}
.report h4{font-size:.92rem;margin:.7rem 0 .3rem}
.report h5{font-size:.85rem;margin:.6rem 0 .25rem;color:#41505f}
.report p{margin:.45rem 0;font-size:.88rem}
.report ul,.report ol{margin:.4rem 0 .6rem 1.4rem}
.report li{margin:.2rem 0;font-size:.87rem}
.report hr{border:0;border-top:1px solid var(--border);margin:1rem 0}
.report code{background:#f2efe6;padding:.05rem .3rem;border-radius:4px;font-size:.85em;font-family:ui-monospace,Menlo,monospace}
.report blockquote{border-left:3px solid var(--amber);background:#fbf3df;padding:.5rem .8rem;margin:.5rem 0;border-radius:6px;font-size:.86rem}
.report .tbl{overflow-x:auto;margin:.6rem 0}
.report table{width:100%;border-collapse:collapse;font-size:.8rem}
.report th,.report td{border:1px solid var(--border);padding:.4rem .55rem;text-align:left;vertical-align:top}
.report th{background:#faf7f0;font-weight:700;white-space:nowrap}
footer{background:var(--card);border-top:1px solid var(--border);color:var(--muted);text-align:center;padding:1.1rem 0;font-size:.76rem;margin-top:1.4rem}
</style>
</head>
<body>
<!--IMQ_NAV-->
"""

FOOTER = """<footer>
  &copy; 2026 InvestMQuest Research · 持倉週掃 · 本頁為研究監控輸出，不構成投資建議
</footer>
</body>
</html>
"""


def render_index(reports):
    if not reports:
        raise SystemExit("no docs/pm/MONITOR_*.md found — nothing to render")

    latest_date, latest_yyyymmdd, latest_path = reports[0]
    latest_md = latest_path.read_text(encoding="utf-8")
    report_body_html = md_to_html(latest_md)

    now_tpe = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M 台北時間")
    hist_list_html = render_history_list(reports, latest_yyyymmdd)
    hist_count = len(reports)

    page = HEAD_NAV
    page += f'''<div class="page-hdr">
  <div class="container">
    <div class="crumb"><a href="/">首頁</a> / <a href="/track-record/">系統</a> / 持倉週掃</div>
    <h1>持倉週掃</h1>
    <div class="sub">本報告逐一檢查每個持倉與近期研究 DD 的否證指標、催化劑時程、DD／ID 老化，並獨立掃每張產業 ID 的 kill 門檻，標出「沉默衰退」（催化劑錯過、指標破線、thesis 過半衰期、ID kill 門檻跨越）供人工重審。<b>手動 / cron 觸發，非即時。</b></div>
    <div class="badge">最新報告：{latest_date}　·　頁面更新 {now_tpe}</div>
  </div>
</div>
<div class="container">
<div class="hist"><h3>歷史週掃報告（共 {hist_count} 份）</h3><ul>{hist_list_html}
</ul><div style="font-size:.76rem;color:var(--muted);margin-top:.5rem">點日期開啟該週原始 Markdown 報告。</div></div>
<div class="report">{report_body_html}</div>
</div>
'''
    page += FOOTER
    # 站頭不寫死：取 site_nav 的現行正本（2026-12-08 美術改版 D 起），在標點正規化之後才放進去，免得動到站頭文字
    return normalize_punct(page).replace("<!--IMQ_NAV-->", full_nav_block(*active_for("pm/index.html")), 1)


def main():
    reports = find_reports()
    out_html = render_index(reports)
    INDEX_PATH.write_text(out_html, encoding="utf-8")
    latest_date = reports[0][0]
    print(f"wrote {INDEX_PATH}")
    print(f"latest report: {latest_date}")
    print(f"history count: {len(reports)}")


if __name__ == "__main__":
    main()
