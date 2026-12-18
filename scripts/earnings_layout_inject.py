#!/usr/bin/env python3
"""把全站設計系統（docs/assets/imq-base.css）與財報日報共用版面（docs/earnings/assets/report.css、report.js）
接到 earnings_YYYY-MM-DD.html。
重跑不會重複加。用法：python3 scripts/earnings_layout_inject.py [檔案…]（不給檔案＝全部日報）。"""
import re
import sys
from pathlib import Path

DIR = Path(__file__).resolve().parent.parent / "docs" / "earnings"
BASE = '<link rel="stylesheet" href="/assets/imq-base.css">'
CSS = '<link rel="stylesheet" href="/earnings/assets/report.css">'
JS = '<script src="/earnings/assets/report.js" defer></script>'
NAME = re.compile(r"earnings_\d{4}-\d{2}-\d{2}\.html$")


def inject(text: str) -> str:
    """缺哪個補哪個；版面檔放在頁內 <style> 之後，讓全站 tokens 蓋過文章舊配色。"""
    if "</head>" not in text or "</body>" not in text:
        raise ValueError("缺 </head> 或 </body>")
    if "/assets/imq-base.css" not in text and "/earnings/assets/report.css" in text:
        text = text.replace(CSS, BASE + "\n" + CSS, 1)
    head = [t for t, key in ((BASE, "/assets/imq-base.css"), (CSS, "/earnings/assets/report.css")) if key not in text]
    if head:
        text = text.replace("</head>", "\n".join(head) + "\n</head>", 1)
    if "/earnings/assets/report.js" not in text:
        i = text.rfind("</body>")
        text = text[:i] + JS + "\n" + text[i:]
    return text


def main(argv):
    files = [Path(a) for a in argv] or sorted(p for p in DIR.iterdir() if NAME.search(p.name))
    changed = 0
    for p in files:
        old = p.read_text(encoding="utf-8")
        new = inject(old)
        if new != old:
            p.write_text(new, encoding="utf-8")
            changed += 1
    print(f"earnings layout: {changed}/{len(files)} 檔已接上共用版面")


if __name__ == "__main__":
    main(sys.argv[1:])
