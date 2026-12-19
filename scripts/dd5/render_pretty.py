#!/usr/bin/env python3
"""dd5 新版面：render.py 的產物套上新外觀（固定側邊目錄、頂部列、結論卡、內嵌 SVG 圖）。

用法：python3 scripts/dd5/render_pretty.py <run目錄> [--out html] [--back /stock-dash/?t=XXX]
做法：先呼叫 render.render（寫 calc.json、number_check.json、取得回傳值），期間暫時換掉
render.py 的 table_html／price_svg／cases3_table 與 collect_refs 掛鉤，讓表格與圖用新版樣式；
再把產出的正文（<article class="doc">）拆出標題、章節、來源，套進新外殼覆蓋 out。
佔位與正文由 render.py 處理，render.py 新增的佔位會自動流進新版頁面，這裡不維護清單。
"""
from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import render as R  # noqa: E402

esc = R.esc
_CTX = {}  # render() 期間的上下文（run 目錄、同業資料），給掛鉤函式用


# ------------------------------------------------------------ 表格：數字欄靠右
NUM_CH = r"[\d,.\s%+\-−–～~／/x×倍億美元：:]"


def _plain(c):
    return re.sub(r"<[^>]+>", "", c).strip()


def is_num(c):
    t = _plain(c)
    return bool(re.fullmatch(NUM_CH + "*\\d" + NUM_CH + "*", t)) or t in ("—", "")


def table_html(header, rows, cls=""):
    ncol = len(header)
    numcol = []
    for j in range(ncol):
        vals = [r[j] for r in rows if j < len(r) and _plain(r[j]) not in ("", "—")]
        numcol.append(bool(vals) and all(is_num(v) for v in vals) and j > 0)
    s = '<div class="tw"><table class="{0}{2}"><thead><tr>{1}</tr></thead><tbody>'.format(
        cls, "".join('<th{1}>{0}</th>'.format(h, ' class="num"' if numcol[j] else "") for j, h in enumerate(header)), " w4" if ncol >= 4 else "")
    for r in rows:
        s += "<tr>" + "".join('<td{1}>{0}</td>'.format(c, ' class="num"' if j < ncol and numcol[j] else "") for j, c in enumerate(r)) + "</tr>"
    return s + "</tbody></table></div>"



def f1(v, d=1):
    return "{0:.{1}f}".format(v, d)


# ------------------------------------------------------------ 股價位置圖
def price_chart(pc):
    if not pc:
        return "<p class='note'>（沒有價格序列，圖略。）</p>"
    mc = pc["monthly_close"]
    W, H, L, Rr, T, B = 720, 300, 62, 16, 16, 32
    vals = [v for _, v in mc] + [pc["ath_close"]]
    lo, hi = min(vals) * 0.95, max(vals) * 1.05
    n = len(mc)
    idx = {d: i for i, (d, _) in enumerate(mc)}

    def x(i):
        return L + (W - L - Rr) * i / max(n - 1, 1)

    def y(v):
        return T + (H - T - B) * (1 - (v - lo) / (hi - lo))

    def path(series):
        pts = [(x(idx[d]), y(v)) for d, v in series if d in idx]
        return "M" + " L".join("{0:.1f},{1:.1f}".format(a, b) for a, b in pts)
    s = ['<svg viewBox="0 0 {0} {1}" class="chart pc" role="img" aria-label="月底收盤價、10 個月與 20 個月均線，以及歷史最高收盤水平線" data-l="{2}" data-r="{3}" data-w="{0}">'.format(W, H, L, Rr)]
    for k in range(5):
        v = lo + (hi - lo) * k / 4
        s.append('<line x1="{0}" x2="{1}" y1="{2:.1f}" y2="{2:.1f}" class="grid"/><text x="{3}" y="{4:.1f}" class="ax" text-anchor="end">{5:,.0f}</text>'.format(L, W - Rr, y(v), L - 8, y(v) + 4, v))
    for i in range(0, n, 24):
        s.append('<text x="{0:.1f}" y="{1}" class="ax" text-anchor="middle">{2}</text>'.format(x(i), H - 10, mc[i][0][:4]))
    s.append('<line x1="{0}" x2="{1}" y1="{2:.1f}" y2="{2:.1f}" class="ath"/>'.format(L, W - Rr, y(pc["ath_close"])))
    s.append('<text x="{0}" y="{1:.1f}" class="lab mut" text-anchor="start">歷史最高收盤 {2:,.0f}（{3}）</text>'.format(L + 6, y(pc["ath_close"]) - 7, pc["ath_close"], pc["ath_date"][:7]))
    s.append('<path d="{0}" class="ma20"/>'.format(path(pc["ma20"])))
    s.append('<path d="{0}" class="ma10"/>'.format(path(pc["ma10"])))
    s.append('<path d="{0}" class="px"/>'.format(path(mc)))
    s.append('<circle cx="{0:.1f}" cy="{1:.1f}" r="4" class="dot"/>'.format(x(n - 1), y(pc["last"])))
    s.append('<text x="{0:.1f}" y="{1:.1f}" class="lab" text-anchor="end">現價 {2:,.1f}</text>'.format(x(n - 1) - 9, y(pc["last"]) + 18, pc["last"]))
    s.append('<line class="xh" x1="0" x2="0" y1="{0}" y2="{1}" style="display:none"/><circle class="xd" r="4" style="display:none"/>'.format(T, H - B))
    s.append("</svg>")
    ma10 = dict(map(tuple, pc["ma10"]))
    ma20 = dict(map(tuple, pc["ma20"]))
    data = [[d, v, ma10.get(d), ma20.get(d)] for d, v in mc]
    ys = [round(y(v), 1) for _, v in mc]
    leg = ('<p class="legend"><span class="k px"></span>月底收盤　<span class="k ma10"></span>10 個月均線　<span class="k ma20"></span>20 個月均線　'
           '<span class="k ath"></span>歷史最高收盤（未還原股息）</p>')
    return ('<figure class="fig"><figcaption>股價位置（月線）</figcaption><div class="cbox">' + "".join(s) +
            '<div class="tip" hidden></div></div>' + leg +
            '<script type="application/json" class="pcdata">' + json.dumps({"d": data, "y": ys, "x": [round(x(i), 1) for i in range(n)]}, ensure_ascii=False) + "</script></figure>")



# ------------------------------------------------------------ 同業橫條圖
PEER_METRICS = [("毛利率", "gm", "pct"), ("營益率", "om", "pct"), ("投入資本報酬率", "roic", "pct"), ("營收成長", "growth", "pct"), ("預估本益比", "pe_fwd", "x")]


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v else None


def bar_panel(title, items, kind, cap=None):
    """items: [(name, value, is_target)]；沒有任何數值回傳空字串；負值往零線左邊畫。
    cap：超過 ±cap 就畫到 ±cap、標「>100%」「<−100%」（投入資本報酬率用，2026-12-07）。"""
    items = [i for i in items if _num(i[1]) is not None]
    raw = {i[0]: i[1] for i in items}
    if cap is not None:
        items = [(n, max(min(v, cap), -cap), t) for n, v, t in items]
    if not items:
        return ""
    items.sort(key=lambda i: -i[1])
    W, rowh, padt, lw, rw = 360, 28, 26, 52, 58
    H = padt + rowh * len(items) + 6
    vmin, vmax = min(0, min(i[1] for i in items)), max(0, max(i[1] for i in items))
    span = (vmax - vmin) or 1
    x0 = lw
    tw = W - lw - rw

    def X(v):
        return x0 + tw * (v - vmin) / span
    zero = X(0)
    s = ['<svg viewBox="0 0 {0} {1}" class="chart bp" role="img" aria-label="{2}">'.format(W, H, esc(title)), '<text x="0" y="14" class="ptitle">{0}</text>'.format(esc(title))]
    for k, (nm, v, tgt) in enumerate(items):
        yy = padt + rowh * k
        a, b = sorted((zero, X(v)))
        lab = (">100%" if cap is not None and raw[nm] > cap else "<−100%" if cap is not None and raw[nm] < -cap
               else "{0:.1f}%".format(v * 100) if kind == "pct" else "{0:.1f} 倍".format(v))
        s.append('<text x="{0}" y="{1}" class="rn" text-anchor="end">{2}</text>'.format(lw - 8, yy + 17, esc(nm)))
        s.append('<path d="{0}" class="{1}"><title>{2} {3}</title></path>'.format(R.rbar_path(a, yy + 4, max(b - a, 1.5), 16, "r" if v >= 0 else "l"), "b-t" if tgt else "b-o", esc(nm), esc(lab)))
        if v >= 0:
            s.append('<text x="{0:.1f}" y="{1}" class="rv{3}">{2}</text>'.format(b + 6, yy + 17, esc(lab), " t" if tgt else ""))
        else:
            s.append('<text x="{0:.1f}" y="{1}" class="rv{3}">{2}</text>'.format(zero + 6, yy + 17, esc(lab), " t" if tgt else ""))
    s.append('<line x1="{0:.1f}" x2="{0:.1f}" y1="{1}" y2="{2}" class="zero"/>'.format(zero, padt, H - 4))
    s.append("</svg>")
    return '<div class="panel">' + "".join(s) + "</div>"


def peers_chart(peers, ticker):
    data = peers.get("data") or {}
    if not data:
        return ""
    panels, fys, capn = [], {}, False
    metrics = PEER_METRICS
    if (data.get(ticker) or {}).get("fin"):  # 金融業本檔：投入資本報酬率面板換成股東權益報酬率，整張圖同口徑（2026-12-07）
        metrics = [("股東權益報酬率", "roe", "pct") if k == "roic" else (a, k, b) for a, k, b in PEER_METRICS if k != "om"]  # 金融業不比營益率
    for title, key, kind in metrics:
        items = []
        for t, d in data.items():
            d = d or {}
            if key == "pe_fwd":
                v = (d.get("val") or {}).get("pe_fwd")
            else:
                yrs = d.get("years") or []
                v = yrs[0].get(key) if yrs else None
                if yrs and yrs[0].get("fy"):
                    fys[t] = str(yrs[0]["fy"])[:4]
            items.append((t, _num(v), t == ticker))
        cap = 1.0 if key == "roic" else None
        if cap and any(v is not None and abs(v) > cap for _, v, _ in items):
            capn = True
        panels.append(bar_panel(title, items, kind, cap))
    panels = [p for p in panels if p]
    if not panels:
        return ""
    fy = "、".join("{0} {1}".format(t, y) for t, y in fys.items())
    return ('<figure class="fig"><figcaption>同業對照</figcaption><div class="pgrid">' + "".join(panels) + "</div>"
            '<p class="note">各圖是各家最近一個會計年度（{0}）的數字，沒有數字的指標不畫；預估本益比是現價對 yfinance 預估每股盈餘。藍色是 {1}，灰色是同業。{2}</p></figure>').format(esc(fy), esc(ticker), esc("投入資本報酬率超過 100% 或低於 −100% 寫「>100%」或「<−100%」：投入資本過小，數字不具比較意義。") if capn else "")


# ------------------------------------------------------------ 獲利三檔圖
def cases_chart(cs, price):
    rows = R.cases3_rows(cs, price)
    rows = [r for r in rows if r["m"] is not None]
    if not rows:
        return ""
    W, rowh, padt, lw, rw = 640, 46, 8, 44, 90
    H = padt + rowh * len(rows) + 4
    mx = max(r["m"] for r in rows)
    tw = W - lw - rw
    s = ['<svg viewBox="0 0 {0} {1}" class="chart cp" role="img" aria-label="獲利三檔對應的本益比">'.format(W, H)]
    for k, r in enumerate(rows):
        yy = padt + rowh * k
        w = tw * r["m"] / mx
        sub = "每股盈餘 {0:,.2f}".format(float(r["eps"]))
        s.append('<text x="{0}" y="{1}" class="rn big" text-anchor="end">{2}</text>'.format(lw - 10, yy + 26, esc(r["label"])))
        s.append('<path d="{0}" class="b-t"><title>{1}｜{2:.1f} 倍</title></path>'.format(R.rbar_path(lw, yy + 8, max(w, 0), 26, "r"), esc(r["label"]), r["m"]))
        s.append('<text x="{0:.1f}" y="{1}" class="rv t big">{2:.1f} 倍</text>'.format(lw + w + 8, yy + 27, r["m"]))
        s.append('<text x="{0}" y="{1}" class="bin">{2}</text>'.format(lw + 10, yy + 26, sub))
    s.append('<line x1="{0}" x2="{0}" y1="{1}" y2="{2}" class="zero"/>'.format(lw, padt, H - 4))
    s.append("</svg>")
    dl = "".join("<li><b>{0}</b><span>{1}{2}</span></li>".format(
        esc(r["label"]), esc(r["what"]),
        "<span class='dim'>　調整後每股盈餘 {0:,.2f}，{1:.1f} 倍</span>".format(float(r["adj"]), r["m_adj"]) if r["adj"] is not None and r["m_adj"] else "") for r in rows)
    return ('<figure class="fig"><figcaption>現價是各檔獲利的幾倍</figcaption>' + "".join(s) + '<ul class="cases">' + dl + "</ul></figure>")


# ------------------------------------------------------------ 頁首結論卡
DIR_ARROW = {"變好": "▲", "變強": "▲", "變壞": "▼", "變差": "▼", "變弱": "▼"}


def hero(machine, pack, calc, ex=None):
    """頁首結論卡（2026-12-12 持有人選的版本）：公司好不好／價錢好不好／接下來盯什麼。
    有護城河資料包的股票不放護城河格，只在底列放資料包連結；舊稿還有 moat 欄位的照舊放在「公司好不好」。"""
    price = pack["last_price"]
    pdate = (pack.get("price_chart") or {}).get("last_date", "")
    cons = pack.get("consensus") or {}
    pe27 = price / float(cons["fy2"]) if cons.get("fy2") else None
    mult = calc.get("multiples") or {}
    ttm = (mult.get("now") or {}).get("pe")
    mo = machine.get("moat") or {}

    def cell(label, val, sub="", cls="cell"):
        arrow = DIR_ARROW.get(val, "")
        return ('<div class="{4}"><div class="cl">{0}</div><div class="cv">{1}{2}</div>{3}</div>').format(
            esc(label), '<span class="ar">{0}</span>'.format(arrow) if arrow else "", esc(val), '<div class="cs">{0}</div>'.format(esc(sub)) if sub else "", cls)

    def text_cell(label, body_html, cls="cell"):
        return '<div class="{2}"><div class="cl">{0}</div>{1}</div>'.format(esc(label), body_html, cls)

    # ── 下一個會計年度的標籤（共識 FY2）
    lab27 = "下個會計年度"
    try:
        import datetime as _dt
        import yfinance as _yf
        info = _yf.Ticker(pack["ticker"]).info or {}
        nfy, lfy = info.get("nextFiscalYearEnd"), info.get("lastFiscalYearEnd")
        if nfy:
            e = _dt.datetime.utcfromtimestamp(nfy).date()
            if e.day <= 7:  # 52／53 週制視為上個月底
                e = e.replace(day=1) - _dt.timedelta(days=1)
            # 共識抓在「上個年度已結束、年報還沒發」之間時，FY1 仍是剛結束那年，FY2 就是進行中這年，不再加一
            # （AVGO 2026-12：年度 11-01 結束、共識 12-02、財報 12-09，FY2＝2027-10 結束的年度）
            add = 1
            try:
                ld = _dt.datetime.utcfromtimestamp(lfy).date() if lfy else None
                cd = _dt.date.fromisoformat(str(cons.get("date", ""))[:10])
                pr = _dt.date.fromisoformat(str(pack.get("pr_date", ""))[:10])
                if ld and ld < cd < pr:
                    add = 0
            except (TypeError, ValueError):
                pass
            lab27 = "{0} 年".format(e.year + add) if e.month == 12 else "{0}-{1:02d} 結束的年度".format(e.year + add, e.month)
    except Exception:
        pass

    # ── 公司好不好
    left = [cell("生意方向", machine.get("business_direction", "—"))]
    cr = machine.get("capital_return") or {}
    if cr:
        ys = [y for y in ((pack.get("roic") or {}).get("years") or []) if y.get("roic") is not None][-4:]
        seq = " → ".join("{0:.1f}%".format(y["roic"] * 100) for y in ys)
        seq_lab = "（{0}～{1} 財年，程式算）".format(ys[0]["fy"][:4], ys[-1]["fy"][:4]) if ys else ""
        left.append(cell("資本報酬趨勢", cr.get("trend", "—"), (seq + seq_lab) if seq else cr.get("evidence", "")))
    if mo.get("width"):
        left.append(cell("護城河寬度", mo.get("width"), mo.get("width_basis", "")))
    if mo:
        left.append(cell("護城河趨勢", mo.get("trend", "—"), mo.get("source", "")))

    # ── 價錢好不好
    right = []
    if machine.get("price_implies"):
        right.append('<div class="ph">現價預設了什麼</div><p class="pi">{0}</p>'.format(esc(machine["price_implies"])))
    cs_rows = []
    for r in machine.get("earnings_cases") or []:
        try:
            e = float(r.get("eps"))
        except (TypeError, ValueError):
            continue
        m = "{0:.1f} 倍".format(price / e) if e > 0 else "仍虧損"
        cs_rows.append('<div class="case"><div class="cl">{0}</div><div class="cv">{1}</div><div class="cs">每股盈餘 {2:,.2f}</div></div>'.format(esc(r.get("label", "")), m, e))
    if cs_rows:
        fy = str(((machine.get("earnings_cases") or [{}])[0]).get("fiscal_year_end") or "")[:7]
        right.append('<div class="ph">現價是三種情境獲利的幾倍{0}</div><div class="cases3">{1}</div>'.format(
            "（{0} 結束的年度）".format(esc(fy)) if fy else "", "".join(cs_rows)))
    st = (mult.get("stats") or {}).get("pe") or {}
    if ttm and ttm > 0 and st.get("n", 0) >= 4 and st.get("max", 0) > st.get("min", 0):
        lo, md, hi_ = st["min"], st["med"], st["max"]
        span = hi_ - lo
        pos = lambda v: max(0.0, min(100.0, (v - lo) / span * 100))
        right.append(
            '<div class="ph">本益比在歷史上的位置（過去十二個月口徑，{0} 個年度年底）</div>'
            '<div class="peband"><div class="track"></div><span class="tick" style="left:{1:.1f}%"></span>'
            '<span class="now" style="left:{2:.1f}%"></span></div>'
            '<div class="pelab"><span>最低 {3:.1f}</span><span>中位數 {4:.1f}</span><span>最高 {5:.1f}</span></div>'
            '<div class="cs">現在 {6:.1f} 倍（深色點）</div>'.format(st["n"], pos(md), pos(ttm), lo, md, hi_, ttm))

    # ── 接下來盯什麼
    watch = ""
    tr = [t for t in (machine.get("tracking") or []) if t.get("metric")]
    hi = None
    if ex:
        try:
            import extras as _xt
            hi = _xt.header_item(ex)
        except Exception:
            hi = None
    if tr:
        t0 = tr[0]
        rows = "".join('<div><b>{0}</b>{1}</div>'.format(k, esc(v)) for k, v in (("好：", t0.get("bull_if")), ("壞：", t0.get("warn_if"))) if v)
        when = "下次檢查 {0}".format(esc(t0.get("next_check", ""))) if t0.get("next_check") else ""
        if hi:
            when += "{0}下次財報 {1}{2}".format("｜" if when else "", esc(hi.get("value", "")), "（{0}）".format(esc(hi["note"])) if hi.get("note") else "")
        watch = text_cell("最該盯的一件事", '<div class="cv sm">{0}</div><div class="wr">{1}</div><div class="cs">{2}</div>'.format(esc(t0["metric"]), rows, when), "cell wide")
    cmm = [x for x in (machine.get("change_my_mind") or []) if x][:3]
    cmm_html = text_cell("出現這些就要改看法", '<ul class="cmm">{0}</ul>'.format("".join("<li>{0}</li>".format(esc(x)) for x in cmm)), "cell wide") if cmm else ""

    # ── 跟上一份比（只取股價與本益比兩列）
    prior = ""
    vp = [v for v in (machine.get("vs_prior") or []) if v.get("what")][:2]
    if vp:
        prior = '<div class="prior"><span class="cl">跟上一份比</span>{0}</div>'.format(
            "".join('<span><b>{0}</b> {1} → {2}</span>'.format(esc(v["what"]), esc(v.get("before", "")), esc(v.get("now", ""))) for v in vp))

    # ── 底列
    foot = ['現價 <b>{0:,.2f}</b>（{1} 收盤）'.format(price, esc(pdate))]
    if pe27:
        foot.append('預估本益比 <b>{0}</b>（{1}）'.format("{0:.1f} 倍".format(pe27) if pe27 > 0 else "仍虧損", esc(lab27)))
    for sub, pre in (("moat", ""), ("stock-dash/moat", "../")):  # 有新版護城河專頁（/moat/）就只連新版，跟個股儀表板一致；沒有才連舊資料包
        try:
            mp = json.loads((Path(__file__).resolve().parents[2] / "docs" / sub / "index.json").read_text(encoding="utf-8")).get(str(pack.get("ticker", "")).upper())
        except Exception:
            mp = None
        if mp and mp.get("path"):
            foot.append('護城河另有專頁：<a href="{0}{1}">打開 →</a>'.format(pre, esc(mp["path"])))
            break

    banner = ""
    if machine.get("avoid"):
        banner = '<div class="avoid">結論是避開：{0}</div>'.format(esc(machine.get("avoid_reason", "")))
    return ('<section class="hero">{0}<p class="one">{1}</p>'
            '<div class="halves"><div class="half"><div class="hh">公司好不好</div>{2}</div>'
            '<div class="half"><div class="hh">價錢好不好</div><div class="cell">{3}</div></div></div>'
            '<div class="cells1">{4}{5}</div>{6}<div class="foot">{7}</div></section>').format(
        banner, esc(machine.get("one_liner", "")), "".join(left), "".join(right), watch, cmm_html, prior, "　·　".join(foot))


# ------------------------------------------------------------ 組頁
CSS = r"""
:root{color-scheme:light;
--dd-paper:var(--imq-paper,#f5f1e8);--dd-surface:var(--imq-surface,#fffdf8);--dd-ink:var(--imq-ink,#0c1a30);--dd-ink2:var(--imq-ink2,#4c5a72);--dd-ink3:var(--imq-ink3,#8590a3);
--dd-line:var(--imq-line,#e3dccd);--dd-navy:var(--imq-navy,#0a1d3b);--dd-navy2:var(--imq-navy2,#132f5c);--dd-hi:var(--imq-navy,#0a1d3b);--dd-brass:var(--imq-brass,#b8924a);--dd-brass2:var(--imq-brass2,#d9bd84);--dd-brass-ink:var(--imq-brass-ink,#9a7430);
--dd-zebra:var(--imq-zebra,#faf6ec);--dd-grid:var(--imq-grid,#ebe5d8);--dd-sh:var(--imq-sh,0 1px 2px rgba(10,29,59,.05),0 10px 30px rgba(10,29,59,.07));
--dd-f-display:var(--imq-f-display,'Noto Serif TC',serif);--dd-f-body:var(--imq-f-body,'Inter','Noto Sans TC',-apple-system,BlinkMacSystemFont,"PingFang TC","Microsoft JhengHei",sans-serif);--dd-f-num:var(--imq-f-num,'IBM Plex Mono',ui-monospace,monospace);
--bg:var(--dd-surface);--bg2:var(--dd-zebra);--fg:var(--dd-ink);--mut:var(--dd-ink2);--line:var(--dd-line);--acc:var(--imq-s1,#1f4e96);--s1:var(--imq-s1,#1f4e96);--s2:var(--imq-s2,#a97a25);--s3:var(--imq-s3,#1f8a70);--other:#b4b7bc;--ok:var(--imq-up,#1c7a4a);--bad:var(--imq-down,#b83a2e);--banner:#fff3bf;--bannerfg:#5c4700}
@media (prefers-color-scheme:dark){:root:not([data-theme=light]){color-scheme:dark;--dd-paper:#14171a;--dd-surface:#1c2025;--dd-ink:#ecedef;--dd-ink2:#9ca3ac;--dd-ink3:#7f8790;--dd-line:#2d333a;--dd-hi:#dbe5f3;--dd-brass-ink:#d9bd84;--dd-zebra:#20252b;--dd-grid:#2d333a;--dd-sh:none;--acc:#6aa9ee;--s1:#5b8fd6;--s2:#d0a050;--s3:#3fb896;--other:#5d6670;--ok:#52c27a;--bad:#ff7b72;--banner:#4a3d0b;--bannerfg:#ffe9a0}}
:root[data-theme=dark]{color-scheme:dark;--dd-paper:#14171a;--dd-surface:#1c2025;--dd-ink:#ecedef;--dd-ink2:#9ca3ac;--dd-ink3:#7f8790;--dd-line:#2d333a;--dd-hi:#dbe5f3;--dd-brass-ink:#d9bd84;--dd-zebra:#20252b;--dd-grid:#2d333a;--dd-sh:none;--acc:#6aa9ee;--s1:#5b8fd6;--s2:#d0a050;--s3:#3fb896;--other:#5d6670;--ok:#52c27a;--bad:#ff7b72;--banner:#4a3d0b;--bannerfg:#ffe9a0}
*{box-sizing:border-box}html{scroll-behavior:smooth}
body{margin:0;background:var(--dd-paper);color:var(--fg);font-size:17px;line-height:1.9;font-family:var(--dd-f-body);-webkit-text-size-adjust:100%;-webkit-font-smoothing:antialiased}
.bar{position:sticky;top:var(--nh,0px);z-index:30;background:color-mix(in srgb,var(--dd-paper) 94%,transparent);backdrop-filter:blur(8px);border-bottom:1px solid var(--line)}
.bar .in{max-width:1080px;margin:0 auto;padding:8px 16px;display:flex;align-items:center;gap:12px}
.bar .back{font-size:.85rem;font-weight:600;color:var(--dd-brass-ink);text-decoration:none;white-space:nowrap}.bar .back:hover{text-decoration:underline}
.bar .tk{font-family:var(--dd-f-num);font-weight:600;letter-spacing:.04em;color:var(--dd-hi)}.bar .sp{flex:1}
.bar button,.mtoc summary{font:inherit;font-size:.82rem;color:var(--fg);background:var(--bg);border:1px solid var(--line);border-radius:3px;padding:3px 12px;cursor:pointer;line-height:1.6}
.bar button:hover,.mtoc summary:hover{border-color:var(--dd-brass)}
.mtoc{position:relative;display:none}.mtoc summary{list-style:none}.mtoc summary::-webkit-details-marker{display:none}
.mtoc .panel{position:absolute;left:0;top:calc(100% + 8px);width:min(300px,calc(100vw - 32px));background:var(--bg);border:1px solid var(--line);border-radius:6px;padding:8px;box-shadow:0 1px 2px rgba(10,29,59,.06),0 12px 32px rgba(10,29,59,.16)}
.mtoc a{display:block;padding:7px 10px;border-radius:4px;color:var(--fg);text-decoration:none;font-size:.95rem}
.mtoc a.on{background:var(--dd-zebra);color:var(--dd-hi);font-weight:600;box-shadow:inset 3px 0 0 var(--dd-brass)}
.phead{background:radial-gradient(90% 160% at 85% 0%,#1d4480 0%,var(--dd-navy2) 34%,var(--dd-navy) 78%);color:#fff;border-bottom:1px solid var(--dd-brass2)}
.phead .phead-in{padding-top:36px;padding-bottom:32px}
.phead-in>div{grid-column:2;min-width:0;max-width:760px}
.phead h1{font-family:var(--dd-f-display);font-size:36px;font-weight:700;line-height:1.38;margin:0 0 12px;color:#fff;letter-spacing:.01em;text-wrap:balance}
.phead .meta{color:rgba(255,255,255,.78);font-size:.88rem;line-height:1.7;margin:0}
.wrap{max-width:1080px;margin:0 auto;padding:0 16px;display:grid;grid-template-columns:200px minmax(0,1fr);gap:48px}
.toc{position:sticky;top:calc(var(--nh,0px) + 64px);align-self:start;padding:32px 0;font-size:.88rem;max-height:calc(100vh - var(--nh,0px) - 80px);overflow:auto}
.toc .th{color:var(--dd-ink3);font-size:.75rem;letter-spacing:.14em;margin-bottom:8px}
.toc a{display:block;padding:5px 0 5px 12px;color:var(--mut);text-decoration:none;border-left:2px solid var(--line);line-height:1.5}
.toc a:hover{color:var(--fg)}.toc a.on{color:var(--dd-hi);border-left-color:var(--dd-brass);font-weight:600}
main{min-width:0;max-width:760px;padding:28px 0 96px}
h1{font-family:var(--dd-f-display);font-size:1.85rem;line-height:1.38;margin:.1em 0 .35em;font-weight:700}
.meta{color:var(--mut);font-size:.85rem;margin:0 0 20px}
h2{font-family:var(--dd-f-display);font-size:1.4rem;line-height:1.4;margin:2.4em 0 .7em;font-weight:700;color:var(--dd-hi);scroll-margin-top:calc(var(--nh,0px) + 72px);border-left:3px solid var(--dd-brass);padding:0 0 0 14px}
h3{font-family:var(--dd-f-display);font-size:1.1rem;color:var(--dd-hi);margin:1.6em 0 .3em}
p{margin:.85em 0}
a{color:var(--acc);text-underline-offset:3px}
ul,ol{padding-left:1.3em;margin:.8em 0}li{margin:.5em 0;padding-left:.2em}li::marker{color:var(--dd-brass)}
p.mh{margin:1.7em 0 .2em;font-family:var(--dd-f-display);font-weight:700;font-size:1.05rem;color:var(--dd-hi)}
.lead>b:first-child,li>b:first-child{font-weight:700;color:var(--dd-hi)}
b{font-weight:680}
sup{font-size:.68em;line-height:0;vertical-align:super;margin-left:1px}
sup a{color:var(--mut);text-decoration:none;font-weight:500;padding:0 1px;opacity:.85;font-family:var(--dd-f-num)}sup a:hover{color:var(--dd-brass-ink);opacity:1}
sup.bad{color:var(--bad)}
code{background:var(--dd-zebra);padding:1px 5px;border-radius:3px;font-size:.86em;font-family:var(--dd-f-num)}
blockquote{margin:1.2em 0;padding:.4em 1.1em;border-left:3px solid var(--dd-brass);background:var(--bg);border-radius:0 6px 6px 0;box-shadow:var(--dd-sh)}
.tw{overflow-x:auto;margin:1.2em 0;background:var(--bg);border:1px solid var(--line);border-radius:6px;box-shadow:var(--dd-sh)}
table{border-collapse:collapse;width:100%;font-size:.84rem;line-height:1.6;font-variant-numeric:tabular-nums}
th,td{padding:9px 12px;text-align:left;vertical-align:top;border-bottom:1px solid var(--line)}
tr:last-child td{border-bottom:0}
th{background:var(--dd-navy);font-weight:600;color:rgba(255,255,255,.88);font-size:.78rem;letter-spacing:.06em;white-space:nowrap;border-bottom:0}
td.num,th.num{text-align:right;white-space:nowrap}td.num{font-family:var(--dd-f-num);font-size:.95em}
tbody tr:nth-child(even) td{background:var(--dd-zebra)}
tbody tr:hover td{background:color-mix(in srgb,var(--dd-brass2) 16%,var(--bg))}
.note{color:var(--mut);font-size:.86rem;line-height:1.7}.warn,.bad{color:var(--bad)}.ok{color:var(--ok)}
.hero{background:var(--bg);border:1px solid var(--line);border-top:3px solid var(--dd-navy);border-radius:6px;box-shadow:var(--dd-sh);padding:24px 24px 20px;margin:0 0 8px}
.hero .one{font-family:var(--dd-f-display);font-size:1.22rem;line-height:1.7;font-weight:700;color:var(--dd-hi);margin:0 0 18px}
.cells{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}.cell.wide{grid-column:1/-1}
.halves{display:grid;grid-template-columns:1fr 1.35fr;gap:14px}.half{display:flex;flex-direction:column;gap:10px}.half>.cell{flex:1}
.hh{font-size:.8rem;font-weight:700;color:var(--dd-hi);letter-spacing:.1em;border-bottom:1px solid var(--line);padding-bottom:4px}
.ph{font-size:.75rem;color:var(--dd-ink3);letter-spacing:.06em;margin-top:12px}.ph:first-child{margin-top:0}.pi{margin:4px 0 0;font-size:.9rem;line-height:1.7}
.cells1{display:grid;gap:10px;margin-top:10px}.cv.sm{font-size:1.05rem}.wr{font-size:.88rem;line-height:1.7;margin-top:4px}.wr b{color:var(--dd-ink3);font-weight:600;margin-right:4px}
.peband{position:relative;height:18px;margin:8px 4px 2px}.peband .track{position:absolute;left:0;right:0;top:8px;height:3px;background:var(--line);border-radius:2px}
.peband .tick{position:absolute;top:3px;width:2px;height:13px;background:var(--dd-ink3)}.peband .now{position:absolute;top:3px;width:13px;height:13px;margin-left:-6px;border-radius:50%;background:var(--dd-navy)}
.pelab{display:flex;justify-content:space-between;font-size:.75rem;color:var(--mut)}
.prior{display:flex;flex-wrap:wrap;gap:6px 18px;align-items:baseline;margin-top:12px;font-size:.85rem;color:var(--mut)}.prior b{color:var(--fg);font-weight:600}
.foot{margin-top:14px;padding-top:12px;border-top:1px solid var(--line);font-size:.85rem;color:var(--mut)}.foot b{font-family:var(--dd-f-num);color:var(--fg)}.foot a{color:var(--dd-brass-ink);font-weight:600}
.avoid{background:#fdecea;color:#8a1c12;border:1px solid #f1b5ad;border-radius:4px;padding:8px 12px;margin-bottom:12px;font-weight:600}
.cell{background:var(--dd-paper);border:1px solid var(--line);border-radius:6px;padding:12px 14px}
.cl{font-size:.75rem;color:var(--dd-ink3);letter-spacing:.08em}
.cv{font-family:var(--dd-f-display);font-size:1.45rem;font-weight:700;line-height:1.4;margin-top:2px;color:var(--dd-hi)}.cv .ar{font-size:.8rem;color:var(--ok);margin-right:6px;vertical-align:.15em}
.cs{font-size:.84rem;line-height:1.65;color:var(--mut);margin-top:4px}.cs.long{margin-top:6px;color:var(--fg)}
.cases3{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-top:6px}.case .cv{font-size:1.25rem}.cs a{color:var(--dd-brass-ink);font-weight:600}
.cmm{margin:6px 0 0;padding-left:1.2em;font-size:.9rem;line-height:1.7}.cmm li{margin:2px 0}
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-top:16px;padding-top:16px;border-top:1px solid var(--line)}
.sl{font-size:.74rem;color:var(--dd-ink3);letter-spacing:.04em}.sv{font-family:var(--dd-f-num);font-size:1.12rem;font-weight:500;color:var(--dd-hi);font-variant-numeric:tabular-nums;line-height:1.5}
.fig{margin:1.6em 0;padding:20px 22px 12px;background:var(--bg);border:1px solid var(--line);border-radius:6px;box-shadow:var(--dd-sh)}
.fig figcaption{font-family:var(--dd-f-display);font-weight:700;font-size:1.05rem;color:var(--dd-hi);margin-bottom:10px}
svg.chart.roic{background:var(--bg);border:1px solid var(--line);border-radius:6px;box-shadow:var(--dd-sh);padding:16px 14px 4px;margin:1.2em 0}
.cbox{position:relative}.chart{width:100%;height:auto;display:block;overflow:visible}
.chart .grid{stroke:var(--dd-grid);stroke-width:1}.chart .ax{fill:var(--dd-ink3);font-size:11px}
.chart .px{fill:none;stroke:var(--s1);stroke-width:2;stroke-linejoin:round;stroke-linecap:round}.chart .ma10{fill:none;stroke:var(--s2);stroke-width:2;stroke-linejoin:round}.chart .ma20{fill:none;stroke:var(--s3);stroke-width:2;stroke-linejoin:round}
.chart .ath{stroke:var(--dd-ink3);stroke-dasharray:5 4;stroke-width:1.2}.chart .lab{fill:var(--fg);font-size:12px;font-weight:600}.chart .lab.mut{fill:var(--mut);font-weight:500}
.chart .dot{fill:var(--s1);stroke:var(--bg);stroke-width:2}.chart .xh{stroke:var(--dd-ink3);stroke-width:1}.chart .xd{fill:var(--s1);stroke:var(--bg);stroke-width:2}
.legend{font-size:.8rem;color:var(--mut);margin:.5em 0 .2em}.k{display:inline-block;width:18px;height:0;border-top:2px solid;vertical-align:middle;margin:0 6px 0 0}
.k.px{border-color:var(--s1)}.k.ma10{border-color:var(--s2)}.k.ma20{border-color:var(--s3)}.k.ath{border-top-style:dashed;border-color:var(--dd-ink3)}
.tip{position:absolute;pointer-events:none;background:var(--dd-navy);color:#fffdf8;border:1px solid rgba(217,189,132,.45);box-shadow:0 6px 20px rgba(10,29,59,.22);border-radius:6px;padding:6px 10px;font-size:.78rem;line-height:1.6;white-space:nowrap;z-index:5;font-variant-numeric:tabular-nums}
.pgrid{display:grid;grid-template-columns:1fr 1fr;gap:14px 24px}
.bp .ptitle{fill:var(--fg);font-size:12px;font-weight:650}.bp .rn,.cp .rn{fill:var(--mut);font-size:12px}.cp .rn.big{font-size:15px;fill:var(--fg);font-weight:650}
.bp .rv,.cp .rv{fill:var(--mut);font-size:12px;font-variant-numeric:tabular-nums}.bp .rv.t,.cp .rv.t{fill:var(--fg);font-weight:700}.cp .rv.big{font-size:16px}
.b-t{fill:var(--s1)}.b-o{fill:var(--other)}.chart .zero{stroke:var(--dd-ink3);stroke-width:1}
.cp .bin{fill:#fff;font-size:13px;font-weight:600}
ul.cases{list-style:none;padding:0;margin:10px 0 4px;font-size:.88rem;line-height:1.7}ul.cases li{display:grid;grid-template-columns:2.2em 1fr;margin:.35em 0}ul.cases b{color:var(--dd-hi)}.dim{color:var(--mut)}
details.raw{margin:1em 0;border:1px solid var(--line);border-radius:6px;padding:0 16px;background:var(--bg)}
details.raw>summary{cursor:pointer;padding:10px 0;font-size:.86rem;color:var(--dd-brass-ink);font-weight:600}
details.raw[open]>summary{border-bottom:1px solid var(--line);margin-bottom:6px}
details.raw .tw{box-shadow:none}
.srcs{font-size:.8rem;color:var(--mut);padding-left:0;list-style:none;line-height:1.65}.srcs li{margin:.5em 0;display:grid;grid-template-columns:2em 1fr;padding:0}.sn{color:var(--dd-brass-ink);font-weight:600;font-family:var(--dd-f-num)}.q{margin:.2em 0 0;grid-column:2}
.srcs a{color:var(--mut)}
@media (max-width:1000px){.wrap{display:block}.toc{display:none}.mtoc{display:block}main{padding-top:20px}.phead-in{display:block}}
@media (max-width:640px){
body{font-size:16px;line-height:1.85}h1{font-size:1.5rem}h2{font-size:1.25rem}
.phead .phead-in{padding-top:24px;padding-bottom:22px}.phead h1{font-size:28px}
.cells{grid-template-columns:1fr 1fr}.cell.wide{grid-column:1/-1}.halves{grid-template-columns:1fr}.cases3{grid-template-columns:1fr 1fr 1fr}
.stats{grid-template-columns:1fr 1fr}.sv{font-size:1rem}.fig,svg.chart.roic{padding-left:10px;padding-right:10px}.hero{padding:16px}.hero .one{font-size:1.08rem}
.pgrid{grid-template-columns:1fr}.fig{padding:14px 12px 6px}
.chart.pc .ax{font-size:19px}.chart.pc .lab{font-size:20px}.cp .bin{font-size:14px}
th,td{padding:8px 9px}table.w4 td:not(.num){min-width:11em}table.w4 td:first-child:not(.num){min-width:6em}
}
"""

FONTS = "https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&amp;family=Inter:wght@400;500;600;700&amp;family=Noto+Sans+TC:wght@400;500;700&amp;family=Noto+Serif+TC:wght@600;700&amp;display=swap"

JS = r"""
(function(){
var root=document.documentElement;
function navh(){var n=document.querySelector('.imq-nav-root'),h=0;if(n&&getComputedStyle(n).position==='sticky')h=n.offsetHeight;root.style.setProperty('--nh',h+'px');return h}
navh();addEventListener('resize',navh);addEventListener('load',navh);
if(window.ResizeObserver){var _n=document.querySelector('.imq-nav-root');if(_n)new ResizeObserver(navh).observe(_n)}
function setTheme(t){root.setAttribute('data-theme',t);try{localStorage.setItem('dd5theme',t)}catch(e){}}
try{var s=localStorage.getItem('dd5theme');if(s)root.setAttribute('data-theme',s)}catch(e){}
document.getElementById('tt').addEventListener('click',function(){
 var cur=root.getAttribute('data-theme');
 if(!cur)cur=matchMedia('(prefers-color-scheme:dark)').matches?'dark':'light';
 setTheme(cur==='dark'?'light':'dark');});
var hs=[].slice.call(document.querySelectorAll('main h2[id]'));
var links=[].slice.call(document.querySelectorAll('.toc a,.mtoc a'));
function spy(){var cur=hs[0];for(var i=0;i<hs.length;i++){if(hs[i].getBoundingClientRect().top<navh()+120)cur=hs[i];}
 links.forEach(function(a){a.classList.toggle('on',cur&&a.getAttribute('href')==='#'+cur.id)});}
addEventListener('scroll',spy,{passive:true});spy();
document.querySelectorAll('.mtoc a').forEach(function(a){a.addEventListener('click',function(){document.querySelector('.mtoc').open=false})});
document.querySelectorAll('figure.fig').forEach(function(f){
 var sc=f.querySelector('script.pcdata');if(!sc)return;
 var D=JSON.parse(sc.textContent),svg=f.querySelector('svg.pc'),tip=f.querySelector('.tip'),
  xh=svg.querySelector('.xh'),xd=svg.querySelector('.xd'),VW=+svg.dataset.w;
 function mv(e){var r=svg.getBoundingClientRect(),vx=(e.clientX-r.left)/r.width*VW,b=0,bd=1e9;
  for(var i=0;i<D.x.length;i++){var d=Math.abs(D.x[i]-vx);if(d<bd){bd=d;b=i}}
  var p=D.d[b],px=D.x[b],py=D.y[b];xh.setAttribute('x1',px);xh.setAttribute('x2',px);xh.style.display='';
  xd.setAttribute('cx',px);xd.setAttribute('cy',py);xd.style.display='';
  var fmt=function(v){return v==null?'—':v.toLocaleString('en-US',{maximumFractionDigits:1})};
  tip.innerHTML=p[0].slice(0,7)+'<br>收盤 '+fmt(p[1])+'<br>10 月線 '+fmt(p[2])+'　20 月線 '+fmt(p[3]);tip.hidden=false;
  var sx=px/VW*r.width,w=tip.offsetWidth;tip.style.left=Math.max(0,Math.min(r.width-w,sx+12))+'px';tip.style.top='4px';}
 function lv(){xh.style.display='none';xd.style.display='none';tip.hidden=true}
 svg.addEventListener('pointermove',mv);svg.addEventListener('pointerleave',lv);});
})();
"""



# ------------------------------------------------------------ 掛鉤：換掉 render.py 的表格與圖
def _details(summary, inner):
    return '<details class="raw"><summary>{0}</summary>{1}</details>'.format(summary, inner)


def _cases3(cs, price, price_date=None, *a, **k):
    raw = _orig["cases3_table"](cs, price, price_date, *a, **k)
    if cs.get("error"):
        return raw
    return cases_chart(cs, price) + _details("看原始表格：獲利三檔與現價倍數", raw)


def _price_svg(pc_):
    return price_chart(pc_)


def _collect_refs(text, *a, **k):
    """同業圖：放在「同業」小節之後（下一個粗體小標前），找不到就放在獲利三檔圖前。"""
    run = _CTX.get("run")
    peers = _CTX.get("peers") or {}
    if peers.get("data"):
        pm = (run / "peers.md").read_text(encoding="utf-8") if (run / "peers.md").exists() else ""
        blk = peers_chart(peers, _CTX.get("ticker", ""))
        if blk:
            blk += _details("看原始表格：同業財務與倍數", R.md_to_html(pm)) if pm else ""
            lines = text.split("\n")
            ins = None
            for i, ln in enumerate(lines):
                if re.match(r"^\*\*同業", ln):
                    j = i + 1
                    while j < len(lines) and (not lines[j].strip() or re.match(r"^\s*([-*]|\d+[.、])\s", lines[j])):
                        j += 1
                    ins = j  # 同業段落（含後面的條列）結束處
                    break
            if ins is None:
                for j, ln in enumerate(lines):
                    if "現價是各檔獲利" in ln or "<!--RAW" in ln and "現價是各檔獲利" in ln:
                        ins = j
                        break
            if ins is not None:
                lines.insert(ins, "<!--RAW" + blk.replace("\n", " ") + "-->")
                text = "\n".join(lines)
    return _orig["collect_refs"](text, *a, **k)


_orig = {}
_PATCH = {"table_html": table_html, "price_svg": _price_svg, "cases3_table": _cases3, "collect_refs": _collect_refs}


def _patch():
    for k, f in _PATCH.items():
        _orig[k] = getattr(R, k)
        setattr(R, k, f)


def _unpatch():
    for k in _PATCH:
        setattr(R, k, _orig[k])


# ------------------------------------------------------------ 組頁
def render(run, out=None, back_link=None):
    run = Path(run)
    pack = json.loads((run / "pack.json").read_text(encoding="utf-8"))
    machine = json.loads((run / "machine.json").read_text(encoding="utf-8"))
    _CTX.clear()
    _CTX.update(run=run, ticker=pack["ticker"],
                peers=json.loads((run / "peers.json").read_text(encoding="utf-8")) if (run / "peers.json").exists() else {})
    out = Path(out) if out else Path.home() / "dd5-pilot" / "preview" / "{0}_pretty".format(pack["ticker"]) / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    _patch()
    try:
        res = R.render(run, out=out)  # 不傳 back_link：回連結放在頂部列
    finally:
        _unpatch()
    old = out.read_text(encoding="utf-8")
    m = re.search(r'<article class="doc">(.*)</article>', old, re.S)
    inner = m.group(1) if m else old
    inner = re.sub(r'<p class="note"><a href="[^"]*">← 回個股儀表板</a></p>', "", inner)
    mt = re.match(r"\s*<h1>(.*?)</h1>(.*)", inner, re.S)
    title, rest = (mt.group(1), mt.group(2)) if mt else (esc(pack["ticker"]), inner)
    # 去掉舊版頁首（meta、方向標籤、一句話、現價預設、護城河），這些改放結論卡
    for pat in (r'\s*<p class="meta">.*?</p>', r'\s*<p><span class="tag">.*?</span></p>'):
        rest = re.sub("^" + pat, "", rest, count=1, flags=re.S)
    while True:
        r2 = re.sub(r'^\s*<p class="note">(?:<b>.*?</b>|現價預設了什麼：.*?|護城河：.*?)</p>', "", rest, count=1, flags=re.S)
        if r2 == rest:
            break
        rest = r2
    parts = rest.rsplit("<h2>來源</h2>", 1)
    body = parts[0]
    srcs = parts[1] if len(parts) == 2 else ""
    ex = json.loads((run / "extras.json").read_text(encoding="utf-8")) if (run / "extras.json").exists() else None
    if ex:  # 零 LLM 加掛模組（錢花到哪裡、現金轉換天數、利潤率走勢、共識修正），插在固定章節尾
        import extras as _xt
        body = _xt.insert(body, ex)
    body = re.sub(r"<p>\s*-{3,}\s*</p>", "", body)  # 正文裡殘留的分隔線標記
    body = re.sub(r"<p>(<b>[^<]{1,24}</b>)</p>", r'<p class="mh">\1</p>', body)
    body = re.sub(r"<p>(?=<b>)", '<p class="lead">', body)
    toc = []

    def h2(mm):
        k = len(toc) + 1
        toc.append((k, re.sub(r"<[^>]+>", "", mm.group(1))))
        return '<h2 id="s{0}">{1}</h2>'.format(k, mm.group(1))
    body = re.sub(r"<h2>(.*?)</h2>", h2, body)
    if srcs:
        k = len(toc) + 1
        toc.append((k, "來源"))
        body += '<h2 id="s{0}">來源</h2>{1}'.format(k, srcs)
    toc_links = "".join('<a href="#s{0}">{1}</a>'.format(i, esc(t)) for i, t in toc)
    calc = json.loads((run / "calc.json").read_text(encoding="utf-8"))
    price = pack["last_price"]
    last_date = (pack.get("price_chart") or {}).get("last_date", "")
    d = pack["date"]
    dd = "{0}-{1}-{2}".format(d[:4], d[4:6], d[6:8]) if len(d) == 8 else d
    back = '<a class="back" href="{0}">← 個股儀表板</a>'.format(esc(back_link)) if back_link else ""
    doc = ('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">'
           '<title>{tk} 個股研究</title><link rel="stylesheet" href="{fonts}"><style>{css}</style></head><body>'
           '<div class="bar"><div class="in"><details class="mtoc"><summary>目錄</summary><div class="panel">{toc}</div></details>'
           '{back}<span class="tk">{tk}</span><span class="sp"></span><button id="tt" type="button" aria-label="切換淺色或深色">淺／深</button></div></div>'
           '<header class="phead"><div class="wrap phead-in"><div><h1>{title}</h1><p class="meta">{tk}｜資料日 {dd}｜現價 {px:,.2f}（{ld} 收盤）｜精簡版</p></div></div></header>'
           '<div class="wrap"><nav class="toc" aria-label="目錄"><div class="th">目錄</div>{toc}</nav>'
           '<main>{hero}{body}</main></div>'
           '<script>{js}</script></body></html>').format(
        tk=esc(pack["ticker"]), css=CSS, fonts=FONTS, toc=toc_links, back=back, title=title, dd=dd, px=price, ld=esc(last_date),
        hero=hero(machine, pack, calc, ex), body=body, js=JS)
    out.write_text(doc, encoding="utf-8")
    res["html"] = str(out)
    res["bytes"] = len(doc.encode())
    return res


if __name__ == "__main__":
    a = sys.argv[1:]
    o = bk = None
    for flag in ("--out", "--back"):
        if flag in a:
            i = a.index(flag)
            v = a[i + 1]
            del a[i:i + 2]
            if flag == "--out":
                o = v
            else:
                bk = v
    print(json.dumps(render(a[0], o, bk), ensure_ascii=False, indent=1))
