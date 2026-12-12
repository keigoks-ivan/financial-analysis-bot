#!/usr/bin/env python3
"""已發布的 DD 拿掉「護城河與競爭」整章與機器欄位 moat（不呼叫任何模型）。

用法：python3 scripts/dd5/strip_moat.py TICKER
步驟：research/index.json 找目前發布的那份 → 找 run 資料夾（~/dd5-pilot/runs/TICKER_YYYYMMDD）→
備份 article.md、machine.json 到 run/_bak_strip_moat/ → 刪 article.md 的「## 護城河與競爭」一節（到下一個「## 」前）→
machine.json 拿掉 moat、moat_conflict_note → 列出剩下正文與機器欄位裡含「護城河」「寬」「窄」的句子（只列出、不改）。
之後用 `python3 scripts/dd5/dd.py TICKER --date YYYYMMDD --reuse [--dry-run]` 重渲染。
"""
from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
PILOT = Path.home() / "dd5-pilot"
INDEX = REPO / "docs" / "stock-dash" / "research" / "index.json"
CHAPTER = "## 護城河與競爭"
KEYS = ("護城河", "寬", "窄")


def sentences(text):
    for ln in text.splitlines():
        if not ln.strip():
            continue
        for s in re.split(r"(?<=[。；！？])", ln):
            if s.strip():
                yield s.strip()


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    t = sys.argv[1].upper()
    idx = json.loads(INDEX.read_text(encoding="utf-8"))
    ent = idx.get(t)
    if not ent:
        raise SystemExit("research/index.json 沒有 {0}".format(t))
    m = re.search(r"_(\d{8})\.html$", ent.get("path", ""))
    if not m:
        raise SystemExit("認不出發布檔日期：{0}".format(ent.get("path")))
    run = PILOT / "runs" / "{0}_{1}".format(t, m.group(1))
    art_p, mach_p = run / "article.md", run / "machine.json"
    if not (art_p.exists() and mach_p.exists()):
        raise SystemExit("run 資料夾缺 article.md 或 machine.json：{0}".format(run))
    bak = run / "_bak_strip_moat"
    bak.mkdir(exist_ok=True)
    for p in (art_p, mach_p):
        if not (bak / p.name).exists():  # 已備份過就不覆蓋，保留最原始那份
            shutil.copy2(p, bak / p.name)

    art = art_p.read_text(encoding="utf-8")
    lines = art.split("\n")
    s = next((i for i, ln in enumerate(lines) if ln.strip() == CHAPTER), None)
    if s is None:
        print("article.md 沒有「{0}」（可能已拿掉過）".format(CHAPTER))
    else:
        e = next((i for i in range(s + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
        removed = e - s
        lines = lines[:s] + lines[e:]
        art_p.write_text("\n".join(lines), encoding="utf-8")
        print("已刪「{0}」一節，{1} 行".format(CHAPTER, removed))

    mach = json.loads(mach_p.read_text(encoding="utf-8"))
    for k in ("moat", "moat_conflict_note"):
        if k in mach:
            mach.pop(k)
            print("machine.json 拿掉", k)
    mach_p.write_text(json.dumps(mach, ensure_ascii=False, indent=1), encoding="utf-8")

    print("\n== 剩下正文含「護城河」「寬」「窄」的句子（只列出，不改）==")
    n = 0
    for sent in sentences(art_p.read_text(encoding="utf-8")):
        if any(k in sent for k in KEYS):
            n += 1
            print("[正文] " + sent)
    print("\n== 機器欄位含這些字樣的值 ==")
    def walk(o, path):
        if isinstance(o, dict):
            for k, v in o.items():
                yield from walk(v, path + "." + str(k))
        elif isinstance(o, list):
            for i, v in enumerate(o):
                yield from walk(v, "{0}[{1}]".format(path, i))
        elif isinstance(o, str):
            yield path, o
    for path, val in walk(mach, "machine"):
        for sent in sentences(val):
            if any(k in sent for k in KEYS):
                n += 1
                print("[{0}] {1}".format(path, sent))
    print("\n共 {0} 句。備份在 {1}".format(n, bak))


if __name__ == "__main__":
    main()
