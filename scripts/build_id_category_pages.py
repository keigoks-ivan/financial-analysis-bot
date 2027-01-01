#!/usr/bin/env python3
"""Build per-category drilldown pages from docs/id/index.html.

Usage:
  python3 scripts/build_id_category_pages.py

Reads docs/id/index.html (single-page source of truth) and writes
docs/id/cat-{mega}.html for each of the 15 mega-categories.

Each cat-{mega}.html contains:
  - Full <head> with adapted <title>
  - Site nav header
  - Breadcrumb nav + category h1 + hint
  - Sticky cat-jump bar (hrefs changed to cat-{mega}.html, active class on current)
  - The full .category block (forced open)
  - Filter bar + Filter JS (copied verbatim)
  - Auto-generated footer with ISO timestamp

All category HTML stays in index.html (hidden injection zone) so the
industry-analyst skill can still insert new cards via subgroup-anchor markers.
After insertion, re-run this script to sync cat-*.html files.

每個分類頁分兩區：現行在上，歷史參考（最新版已滿 6 個月）在下、預設摺疊。分法在 id_currency.py，
本程式開頭先用它更新首頁與報告頁首橫幅，再產生分類頁。--today YYYY-MM-DD 供測試用。
"""

from __future__ import annotations

import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "docs" / "id" / "index.html"
OUT_DIR = ROOT / "docs" / "id"

# Canonical site header (single source: scripts/site_nav.py)
sys.path.insert(0, str(Path(__file__).resolve().parent))
from site_nav import full_nav_block  # noqa: E402
import id_currency  # noqa: E402

NAV_BLOCK = full_nav_block("research", "id")

# 只用來比對「內容是否真的變了」——把 footer 的 ISO timestamp 正規化掉，
# 避免每次重跑都因為時間戳不同而讓 15 張 cat 頁全部 churn。
_TIMESTAMP_RE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")


def _normalize_for_diff(html: str) -> str:
    return _TIMESTAMP_RE.sub("TIMESTAMP", html)

# ── Taxonomy: source of truth for mega ordering and metadata ──────────────────
# Derived from docs/id/taxonomy.md
TAXONOMY = [
    {
        "mega": "semi",
        "data_cat": "semi",
        "chinese": "半導體 / AI 基建",
        "icon": "🔷",
        "hint": "AI Accelerator / 封裝 / 記憶體 / 製程 / 互連",
    },
    {
        "mega": "bio",
        "data_cat": "bio",
        "chinese": "生技 / 醫療",
        "icon": "🧬",
        "hint": "GLP-1 / 基因治療 / 醫材 / 數位健康",
    },
    {
        "mega": "cloud",
        "data_cat": "cloud",
        "chinese": "雲端 / SaaS / 軟體",
        "icon": "☁️",
        "hint": "資安 / Agentic AI / Token / 媒體 SaaS",
    },
    {
        "mega": "energy",
        "data_cat": "energy",
        "chinese": "能源 / 電動車 / 新能源",
        "icon": "⚡",
        "hint": "核能 / EV / 太陽風能 / 油氣",
    },
    {
        "mega": "consumer",
        "data_cat": "consumer",
        "chinese": "消費 / 零售 / 精品",
        "icon": "🛍️",
        "hint": "服飾 / 餐飲 / 奢侈品 / E-commerce",
    },
    {
        "mega": "finance",
        "data_cat": "finance",
        "chinese": "金融 / 保險 / FinTech",
        "icon": "🏦",
        "hint": "支付 / 銀行 / Stablecoin / 財富",
    },
    {
        "mega": "industrial",
        "data_cat": "industrial",
        "chinese": "工業 / 航太 / 自動化",
        "icon": "🔧",
        "hint": "國防 / 機器人 / 重機 / 自駕",
    },
    {
        "mega": "staples",
        "data_cat": "staples",
        "chinese": "必選消費 / 飲料 / 個護",
        "icon": "🛒",
        "hint": "飲料 / 包裝食品 / 個護",
    },
    {
        "mega": "reits",
        "data_cat": "reits",
        "chinese": "REITs / 數位基建房東",
        "icon": "🏢",
        "hint": "數位基建 / 倉儲 / 老人公寓",
    },
    {
        "mega": "space",
        "data_cat": "space",
        "chinese": "太空經濟 / 衛星 / 低軌道",
        "icon": "🛰️",
        "hint": "衛星 / Launch / 太空材料",
    },
    {
        "mega": "housing",
        "data_cat": "housing",
        "chinese": "住房 / 房貸 / Builders",
        "icon": "🏠",
        "hint": "美國 builders / 海外房產 / 房貸",
    },
    {
        "mega": "transport",
        "data_cat": "transport",
        "chinese": "運輸 / 物流 / 航運 / 旅遊",
        "icon": "✈️",
        "hint": "航空 / 海運 / 鐵路 / 旅遊 / 賭博",
    },
    {
        "mega": "materials",
        "data_cat": "materials",
        "chinese": "材料 / 礦業 / 特殊化學",
        "icon": "⛏️",
        "hint": "銅 / 鋰 / 鋼鐵 / 化工 / 稀土",
    },
    {
        "mega": "agri",
        "data_cat": "agri",
        "chinese": "農業 / 食品 / 大宗商品",
        "icon": "🌾",
        "hint": "牛肉 / 穀物 / 漁業 / 肥料",
    },
    {
        "mega": "macro",
        "data_cat": "macro",
        "chinese": "跨域 / 地緣 / 其他",
        "icon": "🌐",
        "hint": "地緣政治 / 跨域影響",
    },
]

# Build lookup by mega slug
TAXONOMY_BY_MEGA = {t["mega"]: t for t in TAXONOMY}


# ── Parsing helpers ────────────────────────────────────────────────────────────

def extract_head(html: str) -> str:
    """Extract everything between <head> and </head> (exclusive)."""
    m = re.search(r"<head>(.*?)</head>", html, re.DOTALL | re.IGNORECASE)
    if not m:
        raise ValueError("No <head> block found in source HTML")
    return m.group(1)


def extract_cat_jump_links(html: str) -> list[dict]:
    """Extract individual <a> elements from the cat-jump bar.

    Returns list of dicts with keys: href_original, text (full inner HTML).
    """
    # Find the cat-jump div
    m = re.search(r'<div class="cat-jump">(.*?)</div>', html, re.DOTALL)
    if not m:
        raise ValueError("No .cat-jump block found")
    inner = m.group(1)
    # Extract each <a ...>...</a>
    links = []
    for am in re.finditer(r'<a\s([^>]*)>(.*?)</a>', inner, re.DOTALL):
        attrs = am.group(1)
        text = am.group(2)
        href_m = re.search(r'href="([^"]*)"', attrs)
        href = href_m.group(1) if href_m else ""
        links.append({"href_original": href, "text": text.strip()})
    return links


def extract_filter_bar(html: str) -> str:
    """Extract the toolbar-inner content (search + type filter buttons)."""
    m = re.search(r'<div class="toolbar-inner">(.*?)</div>\s*<div class="cat-jump">', html, re.DOTALL)
    if not m:
        return ""
    return m.group(1).strip()


def extract_filter_js(html: str) -> str:
    """Extract the filter JS block (from var filterState through applyFilters() call)."""
    # Grab from // Filters & search through the closing applyFilters(); call
    m = re.search(
        r'(// Filters &amp; search\s*\nvar filterState.*?\napplyFilters\(\);)',
        html,
        re.DOTALL,
    )
    if not m:
        # Try unescaped version
        m = re.search(
            r'(// Filters & search\s*\nvar filterState.*?\napplyFilters\(\);)',
            html,
            re.DOTALL,
        )
    if not m:
        raise ValueError("No filter JS block found")
    return m.group(1)


def extract_category_block(html: str, mega: str) -> tuple[str, int]:
    """Extract the full <div class="category..." id="cat-{mega}"> block for a given mega.

    For 'staples' we need special handling since it uses data-cat="consumer" legacy.
    Returns (block_html, article_count).
    """
    # staples has data-cat="consumer" and id="cat-consumer" (second occurrence)
    # We identify it by the 必選消費 title pattern
    if mega == "staples":
        # Find the second div with data-cat="consumer" (staples is legacy)
        # It has 必選消費 as h2 text
        pattern = r'(<div class="category[^"]*"[^>]*data-cat="consumer"[^>]*>)'
        matches = list(re.finditer(pattern, html))
        # Find the one with 必選消費 in nearby content
        block_start = None
        for m in matches:
            # Check if 必選消費 appears within ~200 chars after opening tag
            after = html[m.start():m.start() + 300]
            if "必選消費" in after:
                block_start = m.start()
                break
        if block_start is None:
            # Try alternate: look for cat-icon 🛒
            m2 = re.search(r'<div class="category[^>]*>(?=\s*<div class="cat-head">.*?🛒)', html, re.DOTALL)
            if m2:
                block_start = m2.start()
            else:
                print(f"  WARNING: staples category block not found; generating empty page", file=sys.stderr)
                return "", 0
    else:
        # Standard: find by id="cat-{mega}"
        pattern = rf'<div class="category[^"]*"\s+id="cat-{re.escape(mega)}"[^>]*>'
        m = re.search(pattern, html)
        if not m:
            # Try without class constraints
            m = re.search(rf'<div[^>]*\bid="cat-{re.escape(mega)}"[^>]*>', html)
        if not m:
            print(f"  WARNING: category block for mega={mega!r} not found", file=sys.stderr)
            return "", 0
        block_start = m.start()

    # Now we need to find the matching closing </div> using div nesting
    # Walk from block_start to find balanced closing
    block = _extract_balanced_div(html, block_start)
    if block is None:
        print(f"  WARNING: could not extract balanced div for mega={mega!r}", file=sys.stderr)
        return "", 0

    # Count article cards
    article_count = len(re.findall(r'<article class="topic-card', block))

    return block, article_count


def _extract_balanced_div(html: str, start: int) -> str | None:
    """Extract a balanced <div>...</div> block starting at position start."""
    # Find the first <div at start
    if not html[start:].startswith("<div"):
        return None
    depth = 0
    pos = start
    length = len(html)
    while pos < length:
        # Find next <div or </div
        open_m = re.search(r"<div\b", html[pos:])
        close_m = re.search(r"</div>", html[pos:])
        if open_m is None and close_m is None:
            break
        open_pos = pos + open_m.start() if open_m else length
        close_pos = pos + close_m.start() if close_m else length
        if open_pos <= close_pos:
            depth += 1
            pos = open_pos + 1
        else:
            depth -= 1
            end_pos = close_pos + len("</div>")
            if depth == 0:
                return html[start:end_pos]
            pos = close_pos + 1
    return None


def build_cat_jump_bar(links: list[dict], active_mega: str) -> str:
    """Build cat-jump bar with href="#cat-X" → cat-X.html and active class on current."""
    items = []
    # Add "↩ 全部" link first
    items.append('<a href="/id/">↩ 全部</a>')
    for link in links:
        href = link["href_original"]
        text = link["text"]
        # Convert #cat-X to cat-X.html
        anchor_m = re.match(r"#cat-(.+)", href)
        if anchor_m:
            cat_slug = anchor_m.group(1)
            new_href = f"cat-{cat_slug}.html"
            # Determine if this link corresponds to active_mega
            is_active = (cat_slug == active_mega)
            # Special case: staples uses href="#cat-consumer" for the staples link
            # We need to distinguish consumer from staples by text content
            if cat_slug == "consumer" and "必選消費" in text:
                new_href = "cat-staples.html"
                is_active = (active_mega == "staples")
            elif cat_slug == "consumer" and "必選消費" not in text:
                new_href = "cat-consumer.html"
                is_active = (active_mega == "consumer")
            active_attr = ' class="active"' if is_active else ""
            items.append(f'<a href="{new_href}"{active_attr}>{text}</a>')
        else:
            items.append(f'<a href="{href}">{text}</a>')
    return "\n".join(f"      {item}" for item in items)


def force_open_category(block: str, mega: str) -> str:
    """Ensure the category div has class 'category open' and fix data-cat for staples."""
    if mega == "staples":
        # Fix the id and data-cat to be staples-specific
        block = re.sub(
            r'(<div class="category[^"]*"\s+)(id="cat-consumer")(\s+data-cat="consumer")',
            r'\1id="cat-staples"\3',
            block,
            count=1,
        )
        # Also fix data-cat to staples
        block = re.sub(
            r'id="cat-staples"(\s+data-cat="consumer")',
            r'id="cat-staples"\1'.replace('\1', ' data-cat="staples"'),
            block,
            count=1,
        )
        # Simpler approach: just replace the first occurrence of the opening tag
        block = re.sub(
            r'<div class="category[^"]*" id="cat-staples" data-cat="consumer">',
            '<div class="category open" id="cat-staples" data-cat="staples">',
            block,
            count=1,
        )
    # Ensure class includes "open"
    if 'class="category open"' not in block[:80] and 'class="category"' in block[:80]:
        block = block.replace('class="category"', 'class="category open"', 1)
    elif 'class="category open"' not in block[:80]:
        # Replace whatever class is there
        block = re.sub(r'class="category[^"]*"', 'class="category open"', block, count=1)
    # Remove cursor:pointer from cat-head (it's a navigation page, not collapsible)
    # We do this via inline style override; the JS won't fire since we remove the listener
    return block


def split_cards(block: str, mega: str, themes: dict, place: dict) -> tuple[str, int, int]:
    """把分類區塊的卡片分成現行與歷史參考。回傳 (新區塊, 現行數, 歷史參考數)。"""
    groups: dict[bool, list] = {False: [], True: []}
    seen = set()
    for card in id_currency.CARD_RE.findall(block):
        theme = id_currency.card_theme(card)
        info = themes.get(theme)
        # 轉址空殼、重複卡片、歸在別的分類的卡片都不列
        if not info or theme in seen or place[theme][0] != mega:
            continue
        seen.add(theme)
        # 主題有新版但卡片還沒改時，標題先連到最新版
        card = id_currency.TITLE_RE.sub(lambda m: m.group(1) + info["latest"] + "".join(m.groups()[2:]), card, count=1)
        card = re.sub(r'\s*<span class="chip">[^<]*鮮度[^<]*</span>', "", card)
        groups[info["historical"]].append((info["date"], card))
    for theme, info in themes.items():  # 還沒插卡片的主題也要看得到
        if theme not in seen and place[theme][0] == mega:
            groups[info["historical"]].append((info["date"], (
                f'<article class="topic-card" data-type="standalone" data-search="{theme.lower()}">\n  <div class="tc-head">\n'
                f'    <a class="tc-title" href="/id/{info["latest"]}">{place[theme][1]} <span class="arrow">→</span></a>'
                f'<span class="id-date">最後更新 {info["date"]}</span>\n  </div>\n</article>')))
    cur, old = ([c for _, c in sorted(groups[k], key=lambda r: r[0], reverse=True)] for k in (False, True))
    parts = ['<div class="topic-grid">\n' + "\n".join(cur) + "\n</div>"] if cur else ['<p class="id-none">這個分類目前沒有現行報告。</p>']
    if old:
        parts.append(f'<details class="id-hist" id="id-hist"><summary>{id_currency.LABEL}（{len(old)} 個主題，最新版已滿 {id_currency.MONTHS} 個月）</summary>\n'
                     '<div class="topic-grid">\n' + "\n".join(old) + "\n</div>\n</details>")
    grid = block.find('<div class="topic-grid">')
    if grid < 0:  # 空分類沒有卡片區
        if not (cur or old):
            return block, 0, 0
        return block.replace('<div class="cat-body">', '<div class="cat-body">\n' + "\n".join(parts), 1), len(cur), len(old)
    old_grid = _extract_balanced_div(block, grid)
    return block[:grid] + "\n".join(parts) + block[grid + len(old_grid):], len(cur), len(old)


def generate_cat_page(
    mega: str,
    head_content: str,
    nav_block: str,
    cat_jump_links: list[dict],
    filter_bar_inner: str,
    filter_js: str,
    category_block: str,
    article_count: int,
    count_text: str,
    timestamp: str,
) -> str:
    """Generate the full HTML for a cat-{mega}.html page."""
    meta = TAXONOMY_BY_MEGA.get(mega)
    if not meta:
        raise ValueError(f"Unknown mega: {mega!r}")

    chinese = meta["chinese"]
    icon = meta["icon"]
    hint = meta["hint"]

    # Adapt <title>
    adapted_head = re.sub(
        r"<title>.*?</title>",
        f"<title>{chinese} — 產業深度 ID 索引</title>",
        head_content,
        flags=re.DOTALL,
    )
    # Add cat-page-specific CSS for breadcrumb nav + active link style + footer
    cat_css = """
/* Cat page extras */
.cat-breadcrumb{padding:12px 0 8px;font-size:.8rem;color:#6B7280}
.cat-breadcrumb a{color:#6B7280;text-decoration:none}
.cat-breadcrumb a:hover{color:#4C1D95;text-decoration:underline}
.cat-breadcrumb strong{color:#4C1D95}
.cat-page-h1{color:#4C1D95;font-size:1.6rem;font-weight:800;letter-spacing:-.03em;margin:0 0 4px}
.cat-page-hint{color:#6B7280;font-size:.88rem;margin:0 0 12px}
.cat-jump a.active{background:#7C3AED;color:#fff;border-color:#7C3AED}
.cat-page-footer{margin-top:2rem;padding-top:1rem;border-top:1px solid #E5E7EB;color:#9CA3AF;font-size:.72rem;text-align:center}
.id-hist{margin:16px 0}
.id-none{color:var(--sec);font-size:13px;margin:4px 0 0}
/* Force cat-head non-clickable on standalone pages */
.cat-head{cursor:default !important}
.cat-head:hover{background:linear-gradient(90deg,#F5F3FF,#fff) !important}
"""
    adapted_head = adapted_head.replace("</style>", cat_css + "\n</style>", 1)

    # Build cat-jump bar with active class on current mega
    cat_jump_bar = build_cat_jump_bar(cat_jump_links, mega)

    # Force open the category block
    open_block = force_open_category(category_block, mega)

    # Generate empty-state if no articles
    empty_note = ""
    if article_count == 0:
        empty_note = f"""
  <div style="text-align:center;padding:40px 20px;color:#94A3B8;font-size:14px;">
    <div style="font-size:32px;margin-bottom:8px">📭</div>
    <p>此大類尚無 ID 報告</p>
    <p style="font-size:12px;margin-top:4px">對 Claude Code 說「研究 {chinese} 產業」即可新增</p>
  </div>"""

    # Filter JS needs visible-count and filter-status elements to exist
    # Adapt it so missing elements don't throw errors (they exist in our template)
    safe_filter_js = filter_js

    page = f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta name="robots" content="noindex,nofollow">{adapted_head}
</head>
<body>
{nav_block}

<div class="container">
  <nav class="cat-breadcrumb">
    <a href="/">首頁</a> &rsaquo;
    <a href="/research/">研究</a> &rsaquo;
    <a href="/id/">所有產業報告</a>
    &rsaquo; <strong>{icon} {chinese}</strong>
  </nav>

  <h1 class="cat-page-h1">{icon} {chinese}（{count_text}）</h1>
  <p class="cat-page-hint">{hint}</p>

  <div class="toolbar">
    <div class="toolbar-inner">
      {filter_bar_inner}
    </div>
    <div class="cat-jump">
{cat_jump_bar}
    </div>
  </div>
  <div class="filter-status" id="filter-status">顯示全部 <b id="visible-count">—</b> 份報告</div>

{open_block}
{empty_note}

</div>

<div class="cat-page-footer">
  本頁由 scripts/build_id_category_pages.py 從 docs/id/index.html 自動生成 · 最後生成：{timestamp}
</div>

<script>
// Topic card expand (event delegation)
document.addEventListener('click', function(e){{
  var btn = e.target.closest('.tc-expand');
  if(!btn) return;
  e.preventDefault();
  btn.closest('.topic-card').classList.toggle('expanded');
}});

// Open ID report links in new tab
document.querySelectorAll('a[href*="/id/ID_"]').forEach(function(a){{
  a.target = '_blank';
  a.rel = 'noopener';
}});

{safe_filter_js}

// 有搜尋或篩選時展開歷史參考，清除後收起
(function(){{
  var h = document.getElementById('id-hist');
  if(!h) return;
  function sync(){{ h.open = !!(filterState.type.size || filterState.q); }}
  document.getElementById('q').addEventListener('input', sync);
  document.querySelectorAll('.f-chip,#clear-filters').forEach(function(b){{b.addEventListener('click', sync);}});
}})();
</script>

</body>
</html>"""
    return page


# ── Main ───────────────────────────────────────────────────────────────────────

def main():
    if not SRC.exists():
        print(f"ERROR: source not found: {SRC}", file=sys.stderr)
        sys.exit(1)

    today = datetime.strptime(sys.argv[2], "%Y-%m-%d").date() if sys.argv[1:2] == ["--today"] else None
    _, info = id_currency.sync_index(today)
    changed = id_currency.sync_banners(today)
    print(f"現行 {info['current']}、歷史參考 {info['historical']}；報告頁首橫幅變動 {len(changed)} 檔", file=sys.stderr)
    if info["missing"]:
        print(f"  ⚠ 首頁沒有卡片的主題：{info['missing']}", file=sys.stderr)

    html = SRC.read_text(encoding="utf-8")
    themes = id_currency.scan(today)
    place, _ = id_currency.placement(html, themes)
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    print(f"Parsing {SRC} ({len(html):,} bytes)...", file=sys.stderr)

    # Extract shared components (nav comes from scripts/site_nav.py, not the source page)
    nav_block = NAV_BLOCK
    try:
        head_content = extract_head(html)
        cat_jump_links = extract_cat_jump_links(html)
        filter_bar_inner = extract_filter_bar(html)
        filter_js = extract_filter_js(html)
    except ValueError as e:
        print(f"PARSE ERROR: {e}", file=sys.stderr)
        sys.exit(2)

    print(f"  cat-jump links found: {len(cat_jump_links)}", file=sys.stderr)

    generated = []
    counts = {}

    for meta in TAXONOMY:
        mega = meta["mega"]
        try:
            block, article_count = extract_category_block(html, mega)
        except Exception as e:
            print(f"  ERROR extracting {mega}: {e}", file=sys.stderr)
            block = ""
            article_count = 0

        if not block:
            # Generate a minimal placeholder block
            block = f"""<div class="category open" id="cat-{mega}" data-cat="{mega}">
  <div class="cat-head">
    <div class="left">
      <span class="cat-icon">{meta['icon']}</span>
      <h2>{meta['chinese']}</h2>
      <span class="count">0 份</span>
    </div>
    <span class="hint">{meta['hint']}</span>
    <span class="cat-chev">▾</span>
  </div>
  <div class="cat-body">
    <div class="topic-grid">
    </div>
  </div>
</div>"""

        block, n_cur, n_old = split_cards(block, mega, themes, place)
        article_count = n_cur + n_old

        page_html = generate_cat_page(
            mega=mega,
            head_content=head_content,
            nav_block=nav_block,
            cat_jump_links=cat_jump_links,
            filter_bar_inner=filter_bar_inner,
            filter_js=filter_js,
            category_block=block,
            article_count=article_count,
            count_text=id_currency.count_text(n_cur, n_old),
            timestamp=timestamp,
        )

        out_path = OUT_DIR / f"cat-{mega}.html"
        if out_path.exists():
            existing = out_path.read_text(encoding="utf-8")
            if _normalize_for_diff(existing) == _normalize_for_diff(page_html):
                generated.append(f"cat-{mega}.html")
                counts[mega] = article_count
                print(f"  {mega:12s} → {article_count:3d} articles → {out_path.name} (unchanged, skipped)", file=sys.stderr)
                continue
        out_path.write_text(page_html, encoding="utf-8")
        generated.append(f"cat-{mega}.html")
        counts[mega] = article_count
        print(f"  {mega:12s} → {article_count:3d} articles → {out_path.name}", file=sys.stderr)

    print(f"\nGenerated {len(generated)} cat-*.html files:", file=sys.stderr)
    for name in generated:
        print(f"  {name}", file=sys.stderr)
    print(f"\nArticle counts by mega:", file=sys.stderr)
    for mega, n in counts.items():
        print(f"  {mega:12s}: {n}", file=sys.stderr)

    print(f"\nDone. Timestamp: {timestamp}", file=sys.stderr)


if __name__ == "__main__":
    main()
