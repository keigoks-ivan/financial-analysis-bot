"""Canonical /backtest/ sub-navigation (pill bar) — single source of truth.

Every backtest page header renders the same rows via make_toggle(active):
one row per zone of the /backtest/ index (2026-10 reorganisation), in the same order:
    ① 實盤證據 | ② 槓桿與保險 | ③ 趨勢規則 | ④ 台指期與短線 | ⑤ 選股與因子
    ⑥ 分散資產 | ⑦ 總經與房市 | 方法與術語
Which page sits in which row, its short label and its status come from _page_meta.py
(PAGES). Pages that were folded into another page's chapter are not in the bar;
the pages that still exist but belong to a chapter (_page_meta.MEMBERS) highlight
their main page's pill (aliases).

Design (2026-12-08 D 深藍典藏): the bar is one card (ivory surface, thin row rules, serif zone labels);
pills are plain 3px-radius links, the current page is filled navy; status tags are 3px-radius outlined
labels (已否決/已退役 red, 候選 brass, 實盤 green). The fragment also carries the <link> to
/assets/imq-bt-d.css (page-level D look), so every page that has the bar gets the D header band too.

Design (2026-07-11 redesign, superseded in colour by the 2026-12-08 note above):
  * Colour discipline — every pill is neutral (grey fill, dark-grey text); the
    ONE current page is highlighted with the site brand deep-blue gradient
    (imq-nav #081832→#173564).
  * No emoji in labels.
  * Status (實盤/候選/已否決/已退役) is a small suffix TAG inside the pill; 筆記 has no tag.
    已否決/已退役 pills sort to the end of their row and recede.
  * Compact layout — fixed-width left label column, pills flow to the right,
    one row per zone.  No JS; wraps (never horizontally overflows) on mobile.

Each link entry is (url, label, key, status) where status is one of the keys of
_page_meta.STATUS.

Used by:
  * docs/backtest/_build_*.py, scripts/build_*.py and the v7-backtest page generators
    (they sys.path this directory and import make_toggle);
  * _inject_subnav.py — surgically refreshes the bar in every existing page.

When adding a page: add one entry to _page_meta.PAGES, then run _inject_subnav.py.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import _page_meta as PM  # noqa: E402

# status → (css-class, is-dead)  — dead sorts last within a row; 筆記 shows no tag
_STATUS = {
    "live": ("live", False),
    "cand": ("watch", False),
    "note": (None, False),
    "rej": ("dead", True),
    "ret": ("dead", True),
}

ROW_LABELS = {1: "① 實盤證據", 2: "② 槓桿與保險", 3: "③ 趨勢規則", 4: "④ 台指期與短線",
              5: "⑤ 選股與因子", 6: "⑥ 分散資產", 7: "⑦ 總經與房市", 8: "方法與術語"}

# 向後相容：舊的 pill 群名稱改為依區組成
ZONE_LINKS = {
    z: [(u, PM.PAGES[u]["short"], PM.PAGES[u]["key"], PM.PAGES[u]["status"]) for u in PM.ZONE_ORDER[z]]
    for z in PM.ZONES
}
ALIASES = PM.aliases()

# One <style> block per page (make_toggle is embedded once). Scoped under
# .bt-subnav so it can never collide with page CSS.
_STYLE = (
    '<style id="bt-subnav-style">'
    '.bt-subnav{margin-top:22px;background:var(--imq-surface,#fffdf8);border:1px solid var(--imq-line,#e3dccd);'
    'border-radius:6px;box-shadow:var(--imq-sh,0 1px 2px rgba(10,29,59,.05),0 10px 30px rgba(10,29,59,.07));'
    'overflow:hidden;font-size:13px;line-height:1.4;color:var(--imq-ink,#0c1a30);text-align:left}'
    '.bt-subnav-row{display:flex;align-items:flex-start;gap:14px;padding:8px 16px;'
    'border-top:1px solid var(--imq-line,#e3dccd)}'
    '.bt-subnav-row:first-child{border-top:0}'
    '.bt-subnav-lbl{flex:0 0 8.4em;font-family:var(--imq-f-display,\'Noto Serif TC\',Georgia,serif);font-size:12.5px;'
    'font-weight:700;color:var(--imq-navy,#0a1d3b);letter-spacing:.02em;padding-top:4px}'
    '.bt-subnav-pills{display:flex;flex-wrap:wrap;gap:2px 4px;min-width:0}'
    '.bt-subnav-pills a{display:inline-flex;align-items:center;gap:5px;padding:3px 8px;border:1px solid transparent;'
    'border-radius:3px;color:var(--imq-ink2,#4c5a72);text-decoration:none;font-weight:500;white-space:nowrap;'
    'transition:border-color .12s,color .12s}'
    '.bt-subnav-pills a:hover{border-color:var(--imq-brass2,#d9bd84);color:var(--imq-navy,#0a1d3b);text-decoration:none}'
    '.bt-subnav-pills a.bt-dead{color:var(--imq-ink3,#8590a3)}'
    '.bt-subnav-pills a.bt-on{background:var(--imq-navy,#0a1d3b);border-color:var(--imq-navy,#0a1d3b);color:#fff;'
    'font-weight:600}'
    '.bt-subnav-pills a.bt-on:hover{color:#fff}'
    '.bt-tag{font-size:10.5px;font-weight:600;padding:0 4px;border-radius:3px;border:1px solid;line-height:1.5;'
    'letter-spacing:.02em}'
    '.bt-tag-dead{color:var(--imq-down,#b83a2e);border-color:rgba(184,58,46,.35)}'
    '.bt-tag-watch{color:var(--imq-brass-ink,#9a7430);border-color:var(--imq-brass2,#d9bd84)}'
    '.bt-tag-live{color:var(--imq-up,#1c7a4a);border-color:rgba(28,122,74,.35)}'
    '.bt-on .bt-tag-dead,.bt-on .bt-tag-watch,.bt-on .bt-tag-live{color:var(--imq-brass2,#d9bd84);'
    'border-color:rgba(217,189,132,.5)}'
    '@media(max-width:640px){'
    '.bt-subnav-row{flex-direction:column;gap:4px;padding:9px 12px}'
    '.bt-subnav-lbl{flex-basis:auto;padding-top:0}}'
    '</style>'
    # 2026-12-08 D 深藍典藏：回測頁共用樣式（頁首色帶、卡片、表格）。放在片段裡，_inject_subnav.py
    # 一次帶到所有回測頁，外部 repo 的產生器 import make_toggle 也會自動帶上。
    '<link rel="stylesheet" href="/assets/imq-bt-d.css" id="bt-d-style">'
)


def _pill(url: str, label: str, key: str, status: str | None, active: str) -> str:
    cls = ["bt-on"] if key == active else []
    tag = ""
    if status:
        kind, is_dead = _STATUS[status]
        if is_dead and key != active:
            cls.append("bt-dead")
        if kind:
            tag = f'<span class="bt-tag bt-tag-{kind}">{PM.STATUS[status]}</span>'
    cls_attr = f' class="{" ".join(cls)}"' if cls else ""
    return f'<a href="{url}"{cls_attr}>{label}{tag}</a>'


def _sorted(links: list) -> list:
    """已否決／已退役 pills sort to the end; otherwise stable order."""
    def rank(entry):
        status = entry[3]
        return 1 if (status and _STATUS[status][1]) else 0
    return sorted(links, key=rank)


def _row(title: str, links: list, active: str) -> str:
    pills = "".join(_pill(u, lb, k, s, active) for u, lb, k, s in _sorted(links))
    return (f'<div class="bt-subnav-row"><div class="bt-subnav-lbl">{title}</div>'
            f'<div class="bt-subnav-pills">{pills}</div></div>')


def make_toggle(active: str) -> str:
    """Render the pill bar. `active` = key of the current page (member keys are aliased)."""
    active = ALIASES.get(active, active)
    return (_STYLE + '<nav class="bt-subnav" aria-label="回測子導航">'
            + "".join(_row(ROW_LABELS[z], ZONE_LINKS[z], active) for z in sorted(ZONE_LINKS))
            + '</nav>')
