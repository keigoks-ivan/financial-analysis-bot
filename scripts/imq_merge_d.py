"""回測頁「合併章節」的 D 深藍典藏樣式（2026-12-08）。

合併章節（`<section class="mchap" id=…>`＋`<style id="merge-style">`）是 2026-10 起把幾個獨立頁手動併成
一頁時留下的：樣式帶整組舊站色票（`#章節 {--brand:#1a56db;…}` 與寫死的 hex）。原合併程式沒有留下，
所以這支就是樣式的來源：`apply(html)` 把一份已合併的頁面換成 D，可重複執行（已是 D 的值不在對照表內，不會再動）。
只換長相：文字、數字、連結、表格內容、圖表資料都不動。

做的事：
1. `<style id="merge-style">`：開頭六條 `.mchap*`、`.mlead`、`.mtoc` 規則換成 D 的版本；章節內所有舊色票
   依屬性分三種（文字／底色／框線）對照到 `--imq-*`（帶 D 後備值）；章節內表頭改深藍底白字。
2. 章節內的行內 style 與 SVG 色票：同一張對照表。
3. 圖表 script（不含 `<!-- perf-chart -->` 區塊，那段已是 D）：序列色換成 SPEC 的 s1～s6；同一張圖兩條線換完
   同色時，後面那條改用下一個沒用過的序列色；格線、軸字換成 D 的格線與次要文字色。
"""
import re

D = dict(
    paper="#f5f1e8", surface="#fffdf8", ink="#0c1a30", ink2="#4c5a72", ink3="#8590a3", line="#e3dccd",
    navy="#0a1d3b", brass="#b8924a", brass2="#d9bd84", brassink="#9a7430", up="#1c7a4a", down="#b83a2e",
    zebra="#faf6ec", grid="#ebe5d8",
)


def V(name, key):
    return f"var(--imq-{name},{D[key]})"


# ── 對照表（hex 全部小寫、六位） ─────────────────────────────────────────
INK, INK2, INK3 = V("ink", "ink"), V("ink2", "ink2"), V("ink3", "ink3")
S1, S2, S3, S4, S5, S6 = (f"var(--imq-s{i},{c})" for i, c in
                          enumerate(["#1f4e96", "#a97a25", "#1f8a70", "#b83a2e", "#7a5bb5", "#d4628f"], 1))
BRASSINK = V("brass-ink", "brassink")

FG = {  # 文字／線條／填色（飽和色）
    "#111827": INK, "#1a1a2e": INK, "#172033": INK, "#12213a": INK, "#10243e": INK, "#1f2c44": INK,
    "#374151": INK2, "#475569": INK2, "#6b7280": INK2, "#667085": INK2, "#7a756d": INK2,
    "#8b93a1": INK3, "#9ca3af": INK3,
    "#1a56db": S1, "#2563eb": S1, "#1d4ed8": S1, "#1565c0": S1, "#0369a1": S1, "#0c4a6e": "#1b3f78",
    "#1e40af": "#1b3f78", "#1e3a8a": "#1b3f78", "#0284c7": S1, "#0891b2": S1, "#0f766e": S1,
    "#059669": V("up", "up"), "#16a34a": V("up", "up"), "#16836b": V("up", "up"), "#08775f": V("up", "up"),
    "#065f46": "#145c37",
    "#dc2626": V("down", "down"), "#d32f2f": V("down", "down"), "#b42318": V("down", "down"),
    "#991b1b": "#8e2d23",
    "#d97706": BRASSINK, "#b45309": BRASSINK, "#b7791f": BRASSINK, "#ea580c": BRASSINK,
    "#92400e": "#7a5a1a", "#6f4b13": "#7a5a1a", "#7a5314": "#7a5a1a",
    "#7c3aed": S5, "#5b21b6": "#54408a", "#9333ea": S5,
    "#d1d5db": INK3, "#757575": INK3, "#8b8f97": INK3,
}
BG = {  # 淡底
    "#ffffff": V("surface", "surface"), "#fffdf7": V("surface", "surface"),
    "#f9fafb": V("zebra", "zebra"), "#f8f9fa": V("zebra", "zebra"), "#f8fafc": V("zebra", "zebra"),
    "#f4f5f6": V("zebra", "zebra"), "#fafafa": V("zebra", "zebra"), "#f7f1e5": V("zebra", "zebra"),
    "#fbf7ed": V("zebra", "zebra"), "#f3f4f6": "#f1ebdc", "#f3ead6": "#f1ebdc",
    "#eff6ff": "#eef2f8", "#f5f8ff": "#eef2f8", "#f0f4ff": "#eef2f8",
    "#f0f9ff": "#eef2f8", "#f0fdfa": "#eef2f8", "#ecfeff": "#eef2f8",
    "#fffbeb": "#faf3e0", "#fff8e6": "#faf3e0", "#fef9ec": "#faf3e0", "#fff5d7": "#faf3e0",
    "#fef3c7": "#faf3e0", "#fefce8": "#faf3e0", "#fff7ed": "#faf3e0",
    "#ecfdf5": "#e8f2ec", "#f0fdf4": "#e8f2ec", "#f0fdf8": "#e8f2ec", "#eef8e7": "#e8f2ec",
    "#fef2f2": "#f8ebe8", "#fff5f5": "#f8ebe8",
    "#ede9fe": "#eee9f7", "#f5f3ff": "#eee9f7", "#fafbfc": V("zebra", "zebra"), "#e5e7eb": "#e8e1d2",
    "#8b8f97": "#8590a3", "#9333ea": S5,
}
BD = {  # 框線
    "#e5e7eb": V("line", "line"), "#d1d5db": V("line", "line"), "#e2e5e9": V("line", "line"),
    "#ded6c6": V("line", "line"), "#e7e0d4": V("line", "line"), "#ece6da": V("line", "line"),
    "#dce4ed": V("line", "line"), "#d8c9aa": V("line", "line"),
    "#a7f3d0": "#b5d6c3", "#99f6e4": "#b5d6c3", "#fecaca": "#e5bdb6",
    "#fde68a": "#e6cf98", "#e7c88a": "#e6cf98", "#f4d58d": "#e6cf98", "#d5b56d": "#e6cf98",
    "#bae6fd": "#c3d1e6", "#c7d7fe": "#c3d1e6", "#93c5fd": "#c3d1e6", "#bfdbfe": "#c3d1e6",
    "#c4b5fd": "#cfc3e8", "#bbf7d0": "#b5d6c3", "#ddd": V("line", "line"),
}


def _norm(h):
    h = h.lower()
    return "#" + "".join(c * 2 for c in h[1:]) if len(h) == 4 else h


def _ctx(prop):
    p = prop.strip().lower()
    if p.startswith("--"):
        if "border" in p or "line" in p:
            return "bd"
        if p in ("--bg", "--card", "--paper") or p.endswith("-bg") or p.endswith("-light") or p == "--candidate":
            return "bg"
        return "fg"
    if p.startswith("background"):
        return "bg"
    if p.startswith("border") or p.startswith("outline") or p.startswith("box-shadow"):
        return "bd"
    return "fg"


def _map_hex(h, ctx):
    n = _norm(h)
    if ctx == "bg":
        return BG.get(n) or FG.get(n) or h
    if ctx == "bd":
        return BD.get(n) or FG.get(n) or h
    return FG.get(n) or h


_HEX = re.compile(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b")


def _decl_map(body):
    """對一段 `prop:value;prop:value` 做逐宣告的色票對照（var(...) 內的後備值不動）。"""
    res = []
    for part in body.split(";"):
        if ":" in part:
            prop, val = part.split(":", 1)
            ctx = _ctx(prop)
            segs = re.split(r"(var\([^)]*\))", val)
            val = "".join(x if x.startswith("var(") else _HEX.sub(lambda m, c=ctx: _map_hex(m.group(0), c), x)
                          for x in segs)
            part = prop + ":" + val
        res.append(part)
    return ";".join(res)


def _map_css(css):
    return re.sub(r"\{([^{}]*)\}", lambda m: "{" + _decl_map(m.group(1)) + "}", css)


# ── 開頭六條 .mchap 規則（16 頁一致）換成 D ────────────────────────────────
HEAD_NEW = {
    r"\.mchap\{[^}]*\}":
        ".mchap{margin-top:2.4rem;padding-top:1.2rem;border-top:3px solid var(--imq-navy,#0a1d3b)}",
    r"\.mchap-hd h2\{[^}]*\}":
        ".mchap-hd h2{font-family:var(--imq-f-display,'Noto Serif TC',Georgia,serif);font-size:1.4rem;font-weight:700;"
        "letter-spacing:0;line-height:1.4;color:var(--imq-ink,#0c1a30);margin:0;"
        "border-left:3px solid var(--imq-brass,#b8924a);padding-left:14px}",
    r"\.mchap-sub\{[^}]*\}":
        ".mchap-sub{color:var(--imq-ink2,#4c5a72);font-size:.82rem;margin-bottom:.9rem;line-height:1.6}",
    r"\.mlead\{[^}]*\}":
        ".mlead{margin:1.2rem 0 .6rem;padding:.9rem 1.1rem;background:var(--imq-surface,#fffdf8);"
        "border:1px solid var(--imq-line,#e3dccd);border-left:3px solid var(--imq-brass,#b8924a);"
        "border-radius:0 6px 6px 0;box-shadow:var(--imq-sh,0 1px 2px rgba(10,29,59,.05),0 10px 30px rgba(10,29,59,.07));"
        "font-size:.92rem;line-height:1.8}",
    r"\.mtoc\{[^}]*\}":
        ".mtoc{margin:.8rem 0 .4rem;padding:.7rem 1.1rem;background:var(--imq-surface,#fffdf8);"
        "border:1px solid var(--imq-line,#e3dccd);border-radius:6px;"
        "box-shadow:var(--imq-sh,0 1px 2px rgba(10,29,59,.05),0 10px 30px rgba(10,29,59,.07));font-size:.88rem}",
    r"\.mtoc-hd\{[^}]*\}":
        ".mtoc-hd{font-size:.72rem;font-weight:700;color:var(--imq-ink2,#4c5a72);letter-spacing:.06em;margin-bottom:.3rem}",
}


def _table_tail(ids):
    """章節內表格：深藍表頭白字、斑馬列（表頭規則放最後，壓過章節自己的 th 規則）。"""
    out = []
    for i in ids:
        out.append(
            f"#{i} th{{background:var(--imq-navy,#0a1d3b);color:#fff;border-bottom-color:var(--imq-navy,#0a1d3b);"
            f"letter-spacing:.06em}}"
            f"#{i} th a{{color:inherit}}"
            f"#{i} tbody tr:nth-child(even):not([class]) td{{background:var(--imq-zebra,#faf6ec)}}"
            f"#{i} tbody tr:hover td{{background:#f1ebdc}}"
            # 結論框、註記框、重點卡、區塊標題：跟 imq-bt-d.css 的 .takeaway／.note／.hero／.section-title 同一套
            f"#{i} .takeaway,#{i} .card .takeaway{{background:var(--imq-surface,#fffdf8);border:1px solid var(--imq-line,#e3dccd);"
            f"border-left:3px solid var(--imq-brass,#b8924a);border-radius:0 6px 6px 0;color:var(--imq-ink,#0c1a30);"
            f"box-shadow:var(--imq-sh,0 1px 2px rgba(10,29,59,.05),0 10px 30px rgba(10,29,59,.07))}}"
            f"#{i} .takeaway b{{color:var(--imq-navy,#0a1d3b)}}"
            f"#{i} .hero{{border-top:3px solid var(--imq-navy,#0a1d3b);border-color:var(--imq-line,#e3dccd);"
            f"border-top-color:var(--imq-navy,#0a1d3b);border-radius:6px;"
            f"box-shadow:var(--imq-sh,0 1px 2px rgba(10,29,59,.05),0 10px 30px rgba(10,29,59,.07))}}"
            f"#{i} .hero-top{{background:var(--imq-surface,#fffdf8);border-bottom-color:var(--imq-line,#e3dccd)}}"
            f"#{i} .hero-top h2{{font-family:var(--imq-f-display,'Noto Serif TC',Georgia,serif);color:var(--imq-navy,#0a1d3b)}}"
            f"#{i} .hero-stats .hs-value{{font-family:var(--imq-f-num,'IBM Plex Mono',ui-monospace,monospace);color:var(--imq-navy,#0a1d3b)}}"
            f"#{i} .section h2{{font-family:var(--imq-f-display,'Noto Serif TC',Georgia,serif);color:var(--imq-navy,#0a1d3b);"
            f"border-bottom:0;border-left:3px solid var(--imq-brass,#b8924a);padding:1px 0 1px 14px}}"
            f"#{i} .section-title{{font-family:var(--imq-f-display,'Noto Serif TC',Georgia,serif);color:var(--imq-navy,#0a1d3b);"
            f"border-bottom:0;border-left:3px solid var(--imq-brass,#b8924a);padding:1px 0 1px 14px}}"
        )
    return "".join(out)


def _style(css, root_vars=""):
    for pat, new in HEAD_NEW.items():
        css = re.sub(pat, lambda m, new=new: new, css, count=1)
    # 去掉 D 尾段（重複執行時）
    css = re.sub(r"/\*imq-merge-d\*/.*$", "", css, flags=re.S)
    ids = []
    for m in re.finditer(r"(?:^|\})\s*#([\w-]+)\s*\{", css):
        if m.group(1) not in ids:
            ids.append(m.group(1))
    css = _map_css(css)
    return css + "/*imq-merge-d*/" + root_vars + _table_tail(ids)


# ── 行內 style／SVG 屬性 ─────────────────────────────────────────────
def _inline(html):
    html = re.sub(r'style="([^"]*)"', lambda m: 'style="' + _decl_map(m.group(1)) + '"', html)
    html = re.sub(r'\b(fill|stroke)="(#[0-9a-fA-F]{3,6})"',
                  lambda m: f'{m.group(1)}="{_norm(m.group(2)) if _norm(m.group(2)) not in FG else _flat(FG[_norm(m.group(2))])}"',
                  html)
    return html


def _flat(v):
    m = re.match(r"var\([^,]*,([^)]*)\)", v)
    return m.group(1) if m else v


# ── 圖表 script ─────────────────────────────────────────────────────────
LOG = []   # 同圖撞色而改派序列色的紀錄（除錯用）
SER = ["#1f4e96", "#a97a25", "#1f8a70", "#b83a2e", "#7a5bb5", "#d4628f"]
SCRIPT_SERIES = {  # 舊序列色 → 新序列色（hex）
    "#1a56db": "#1f4e96", "#1565c0": "#1f4e96", "#2563eb": "#1f4e96", "#1d4ed8": "#1f4e96", "#3b82f6": "#1f4e96",
    "#60a5fa": "#8aa3cc", "#93c5fd": "#b9c8e0",
    "#d97706": "#a97a25", "#b45309": "#a97a25", "#fdba74": "#d4b27a", "#fed7aa": "#e6d2ad",
    "#16a34a": "#1f8a70", "#059669": "#1f8a70", "#0f766e": "#1f8a70", "#16836b": "#1f8a70",
    "#dc2626": "#b83a2e", "#d32f2f": "#b83a2e",
    "#7c3aed": "#7a5bb5", "#a855f7": "#7a5bb5", "#db2777": "#d4628f",
    "#0891b2": "#7a5bb5", "#65a30d": "#1f8a70", "#ea580c": "#a97a25",
}
SCRIPT_NEUTRAL = {
    "#e5e7eb": D["grid"], "#d1d5db": "#c3c8d2", "#111827": D["ink"], "#374151": D["ink2"], "#6b7280": D["ink3"],
    "#9ca3af": D["ink3"], "#757575": D["ink3"], "#666": D["ink3"], "#cbd5e1": "#c3c8d2",
}
# pead 一張圖用同色系深淺表示 Q1～Q5：各自對到 s1 的深淺，不做撞色改派（頁面專屬，apply(shades=SHADES_PEAD)）
SHADES_PEAD = {"#93c5fd": "#b9c8e0", "#60a5fa": "#8aa3cc", "#3b82f6": "#5f82b8", "#2563eb": "#3a66a8", "#1a56db": "#1f4e96"}
# 頁面專屬：八國加合併池九個類別，超過 s1～s6 六色；多出來的兩個用次要文字色與輔助文字色（深灰藍、灰），不改圖的結構
EXTRA = {"#0891b2": "#4c5a72", "#65a30d": "#8590a3"}

RGB = {  # rgba 三元組對照
    (26, 86, 219): (31, 78, 150), (21, 101, 192): (31, 78, 150), (37, 99, 235): (31, 78, 150),
    (217, 119, 6): (169, 122, 37), (180, 83, 9): (169, 122, 37),
    (22, 163, 74): (31, 138, 112), (5, 150, 105): (31, 138, 112),
    (124, 58, 237): (122, 91, 181), (220, 38, 38): (184, 58, 46),
    (117, 117, 117): (133, 144, 163), (107, 114, 128): (133, 144, 163), (120, 120, 120): (133, 144, 163),
}


def _script(js, keep=None, extra=None, shades=None):
    shades = shades or {}
    keep = {k.lower(): set(v) for k, v in (keep or {}).items()}   # {畫布 id: {要保留原色的 hex}}
    extra = extra or {}
    parts = re.split(r"(?=new Chart\()", js)
    out = []
    for seg in parts:
        used = []
        mapping = {}

        keep_here = set()
        for cid, hs in keep.items():
            if f"getElementById('{cid}')" in seg:
                keep_here |= hs

        def rep(m):
            h = _norm(m.group(0))
            if h in keep_here:
                return m.group(0)
            if h in extra:
                return extra[h]
            if h in SCRIPT_NEUTRAL:
                return SCRIPT_NEUTRAL[h]
            if h in SCRIPT_SERIES:
                if h in shades:
                    return shades[h]
                if h not in mapping:
                    new = SCRIPT_SERIES[h]
                    if new in SER and new != SER[3] and new in used:   # 同圖撞色：改用下一個沒用過的序列色（不用紅）
                        for c in SER:
                            if c not in used and c != SER[3]:
                                new = c
                                break
                    mapping[h] = new
                    used.append(new)
                    if new != SCRIPT_SERIES[h]:
                        LOG.append((h, SCRIPT_SERIES[h], new))
                return mapping[h]
            return m.group(0)
        seg = _HEX.sub(rep, seg)
        seg = re.sub(r"rgba\((\d+),\s*(\d+),\s*(\d+),\s*([\d.]+)\)",
                     lambda m: (f"rgba({','.join(map(str, RGB[tuple(map(int, m.group(1, 2, 3)))]))},{m.group(4)})"
                                if tuple(map(int, m.group(1, 2, 3))) in RGB else m.group(0)), seg)
        seg = re.sub(r"rgba\(0,\s*0,\s*0,\s*0?\.0[456]\)", D["grid"], seg)
        out.append(seg)
    return "".join(out)


def _page_root_vars(html):
    """頁面主樣式 `:root{--green:…}` 的舊色票變數：章節沒有自己的變數區塊時吃的是這組，
    換成 D 後以 `.mchap{…}` 重新宣告（保留各頁自己的語意，例如 --green 在某頁本來就是琥珀）。"""
    i = html.find('id="merge-style"')
    head = html[:i] if i > 0 else html
    out = []
    for m in re.finditer(r":root\{([^}]*)\}", head):
        body = m.group(1)
        if "--imq-" in body:
            continue
        decls = [d for d in body.split(";") if re.match(r"\s*--(?:green|red|amber|blue|purple|teal|gold)(?:-[\w-]+)?\s*:\s*#[0-9a-fA-F]{3,6}\s*$", d)]
        if decls:
            out.append(_decl_map(";".join(decls)))
    return (".mchap{" + ";".join(out) + "}") if out else ""


def apply(html, keep=None, extra=None, shades=None):
    # 1. merge-style
    rv = _page_root_vars(html)
    html = re.sub(r'(<style[^>]*id="merge-style"[^>]*>)(.*?)(</style>)',
                  lambda m: m.group(1) + _style(m.group(2), rv) + m.group(3), html, count=1, flags=re.S)
    # 2. 章節內行內樣式（不含 script）
    a = html.find('<section class="mchap"')
    if a >= 0:
        b = html.rfind("</section>") + len("</section>")
        seg = html[a:b]
        pieces = re.split(r"(<script[\s\S]*?</script>|<style[\s\S]*?</style>)", seg)
        seg = "".join(p if p.startswith(("<script", "<style")) else _inline(p) for p in pieces)
        html = html[:a] + seg + html[b:]
    # 3. 圖表 script（跳過 perf-chart 區塊與外部 src）
    pa, pb = html.find("<!-- perf-chart:start -->"), html.find("<!-- perf-chart:end -->")

    def js_rep(m):
        if m.start() >= pa >= 0 and (pb < 0 or m.start() < pb):
            return m.group(0)
        return m.group(1) + _script(m.group(2), keep, extra, shades) + m.group(3)
    html = re.sub(r"(<script>)([\s\S]*?)(</script>)", js_rep, html)
    return html
