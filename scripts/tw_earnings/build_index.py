#!/usr/bin/env python3
"""台股財報日報列表頁 docs/earnings/tw/index.html。

    python3 scripts/tw_earnings/build_index.py

掃 docs/earnings/tw/earnings_*.html（noindex 的樣板頁不列），每篇一列：日期、家數、第一個重點。
最後套全站選單（scripts/site_nav.py）。寫文章的雲端排程每次發文後跑一次。
"""
from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DIR = ROOT / "docs" / "earnings" / "tw"
OUT = DIR / "index.html"


def strip(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", s))).strip()


def rows():
    out = []
    for f in sorted(DIR.glob("earnings_*.html"), reverse=True):
        t = f.read_text(encoding="utf-8")
        if re.search(r'<meta name="robots" content="noindex', t[:2000]):
            continue
        d = re.search(r"earnings_(\d{4}-\d\d-\d\d)", f.name).group(1)
        meta = re.search(r'class="report-meta">(.*?)</div>', t, re.S)
        n = re.search(r"(\d+)\s*家", strip(meta.group(1))) if meta else None
        lis = re.findall(r'<ul class="lede-list">(.*?)</ul>', t, re.S)
        pts = [strip(x) for x in re.findall(r"<li>(.*?)</li>", lis[0], re.S)][:3] if lis else []
        out.append({"date": d, "n": int(n.group(1)) if n else None, "pts": pts, "href": f.name})
    return out


CSS = """
body{margin:0;font-family:var(--sans);background:var(--paper);color:var(--body)}
.wrap{max-width:960px;margin:0 auto;padding:var(--sp-4) 20px var(--sp-5)}
.crumb{font-size:.8rem;color:var(--muted);margin-bottom:.8rem}.crumb a{color:var(--muted)}
.over{font-family:var(--mono);font-size:.68rem;font-weight:600;letter-spacing:.14em;color:var(--gold-deep);margin-bottom:.5rem}
h1{font-family:var(--serif);font-size:2.1rem;font-weight:700;line-height:1.2;color:var(--ink);margin:0 0 .6rem}
.lead{font-size:1rem;line-height:1.8;color:var(--sec);margin:0;max-width:720px}
.rules{background:var(--card);border:1px solid var(--line);border-radius:var(--r);padding:1rem 1.2rem;margin:var(--sp-3) 0;font-size:.9rem;line-height:1.8}
.rules b{color:var(--ink)}
.rules ul{margin:.3rem 0 0;padding-left:1.2rem}
.list{list-style:none;margin:var(--sp-3) 0 0;padding:0}
.list li{border-top:1px solid var(--line);padding:1rem 0}
.list a.t{font-family:var(--mono);font-weight:600;color:var(--ink);text-decoration:none;font-size:1.05rem}
.list a.t:hover{color:var(--gold-deep)}
.list .n{font-size:.8rem;color:var(--muted);margin-left:.6rem}
.list ul{margin:.4rem 0 0;padding-left:1.2rem;font-size:.9rem;line-height:1.7;color:var(--sec)}
.empty{color:var(--muted);font-size:.95rem;border-top:1px solid var(--line);padding:1.2rem 0}
"""


def page(rs):
    items = []
    for r in rs:
        pts = "".join(f"<li>{html.escape(p)}</li>" for p in r["pts"])
        n = f'<span class="n">{r["n"]} 家</span>' if r["n"] else ""
        items.append(f'<li><a class="t" href="{r["href"]}">{r["date"]}</a>{n}<ul>{pts}</ul></li>')
    body = (f'<ul class="list">{"".join(items)}</ul>' if items else
            '<p class="empty">還沒有文章。第四季財報季從 2027 年 1 月中開始（台積電法說會），'
            '有大公司第一次公布成績的隔天下午就會出現在這裡。</p>')
    return f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>台股財報日報 | InvestMQuest Research</title>
<meta name="description" content="市值 1,000 億元以上的台股公司第一次公布季度成績時的當天整理：EPS、營收、公司展望與隔天股價。">
<link rel="stylesheet" href="/assets/imq-base.css">
<style>{CSS}</style>
</head>
<body>
<div class="wrap">
  <div class="crumb"><a href="/tw/">台股專區</a> › 台股財報日報</div>
  <div class="over">TAIWAN EARNINGS</div>
  <h1>台股財報日報</h1>
  <p class="lead">大公司第一次公布這一季成績時，隔天下午整理成一篇：賺多少、跟去年和上一季比、公司怎麼看下一季、股價怎麼反應。</p>
  <div class="rules">
    <b>收哪些公司、怎麼看</b>
    <ul>
      <li>上市櫃、市值 1,000 億元以上（約 125 家），每季第一天固定名單。</li>
      <li>算「第一次公布」那天：公司自辦法說會或財報公告，哪個早算哪個；金控、銀行的季末月自結損益也算。券商辦的投資論壇不算。</li>
      <li>每家四格：EPS、營收（都跟去年同季、上一季比，不跟市場預期比）；公司展望（沒給就放最新月營收，都沒有就寫「公司未提供」）；公布後第一個交易日的股價，跟加權指數比。</li>
    </ul>
  </div>
  {body}
</div>
</body>
</html>
"""


def main():
    rs = rows()
    OUT.write_text(page(rs), encoding="utf-8")
    sys.path.insert(0, str(ROOT / "scripts"))
    import site_nav
    site_nav.process(OUT.resolve())
    print(json.dumps({"articles": len(rs), "out": str(OUT.relative_to(ROOT))}, ensure_ascii=False))


if __name__ == "__main__":
    main()
