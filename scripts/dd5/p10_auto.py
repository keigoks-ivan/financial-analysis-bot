#!/usr/bin/env python3
"""P10 動能現任持股自動補精簡版 DD（2026-12-04 持有人拍板，rule_ledger 同日條）。

每天由本機 launchd 跑一次：
  1. git fetch，從 origin/main 讀 docs/research/price-momentum/track.json（兩條線的 holdings）
     與 docs/stock-dash/research/index.json（已有精簡版 DD 的股票）。
  2. 現任持股裡沒有精簡版 DD 的，逐檔跑 scripts/dd5/dd.py（依序，不並行，避免推送互撞）。
  3. 有發布成功的就觸發 stock-dash-daily，讓儀表板當天更新。
  4. 有跑任何一檔就寄信（成功／失敗、文字檢查警告、要人讀一次）；沒有新股票就安靜結束。

同一檔失敗兩次後不再自動重跑（狀態檔 ~/dd5-pilot/p10_auto_state.json），避免每天重複花錢。
一天最多跑 MAX_PER_DAY 檔。

用法：python3 scripts/dd5/p10_auto.py [--dry-run]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
STATE = Path.home() / "dd5-pilot" / "p10_auto_state.json"
LOCK = Path.home() / "dd5-pilot" / "p10_auto.lock"
MAX_PER_DAY = 10
MAX_FAILS = 2
SITE = "https://research.investmquest.com"


def sh(args, **kw):
    return subprocess.run(args, cwd=str(REPO), capture_output=True, text=True, **kw)


def origin_json(path):
    r = sh(["git", "show", f"origin/main:{path}"])
    if r.returncode != 0:
        raise RuntimeError(f"讀不到 origin/main:{path}：{r.stderr.strip()}")
    return json.loads(r.stdout)


def p10_holdings():
    lines = origin_json("docs/research/price-momentum/track.json").get("lines", {})
    out = {}
    for name, ln in lines.items():
        for h in ln.get("holdings") or []:
            t = str(h.get("ticker", "")).strip()
            if t:
                out.setdefault(t, []).append(name)
    return out


def load_state():
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {"fails": {}}


def save_state(st):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")


def run_dd(t):
    """跑一檔，回傳 (exit code, 回報段文字)。"""
    r = subprocess.run([sys.executable, str(HERE / "dd.py"), t], cwd=str(REPO),
                       capture_output=True, text=True, timeout=3600)
    out = r.stdout + "\n" + r.stderr
    i = out.find("===== 回報")
    report = out[i:].strip() if i >= 0 else "\n".join(out.strip().splitlines()[-25:])
    return r.returncode, report


def send_mail(subject, body):
    r = subprocess.run(["gh", "workflow", "run", "premarket_mail.yml", "-R", "keigoks-ivan/morning-briefing",
                        "-f", f"subject={subject}", "-f", f"body={body[:60000]}"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        print("寄信失敗：", r.stderr.strip())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="只列出會跑哪些，不跑 DD、不寄信")
    args = ap.parse_args()

    if LOCK.exists():
        print(f"上一次還在跑（{LOCK} 存在），跳過")
        return 0
    if not Path("/Volumes/X10 Data/worktrees").exists():
        print("讀不到外接碟 /Volumes/X10 Data/worktrees，dd.py 的價格庫與暫時 worktree 會失敗，跳過")
        return 0

    r = sh(["git", "fetch", "-q", "origin"])
    if r.returncode != 0:
        print("git fetch 失敗：", r.stderr.strip())
        return 1
    holdings = p10_holdings()
    have = set(origin_json("docs/stock-dash/research/index.json"))
    st = load_state()
    missing = sorted(t for t in holdings if t not in have)
    skipped = [t for t in missing if st["fails"].get(t, 0) >= MAX_FAILS]
    todo = [t for t in missing if t not in skipped][:MAX_PER_DAY]
    print(f"{dt.datetime.now():%F %T} P10 現任 {len(holdings)} 檔；沒有 DD {missing}；"
          f"失敗過多跳過 {skipped}；這次跑 {todo}")
    if args.dry_run or not todo:
        return 0

    LOCK.write_text(str(os.getpid()))
    results = []
    try:
        for t in todo:
            print(f"=== {t} ===", flush=True)
            try:
                rc, report = run_dd(t)
            except subprocess.TimeoutExpired:
                rc, report = -1, "超過 60 分鐘被中止"
            if rc == 0:
                st["fails"].pop(t, None)
            else:
                st["fails"][t] = st["fails"].get(t, 0) + 1
            save_state(st)
            results.append((t, rc, report))
            print(report, flush=True)
    finally:
        LOCK.unlink(missing_ok=True)

    ok = [t for t, rc, _ in results if rc == 0]
    if ok:
        sh(["gh", "workflow", "run", "stock-dash-daily.yml"])

    lines = [f"P10 動能現任持股有 {len(results)} 檔沒有精簡版 DD，這次自動跑了。",
             f"成功 {len(ok)} 檔：{'、'.join(ok) or '無'}；失敗：{'、'.join(t for t, rc, _ in results if rc != 0) or '無'}。",
             "精簡版 DD 要人讀一次：過時時事、億與 billion 換算、自己加總的表，文字檢查抓不到。",
             "儀表板已觸發重建，大約半小時後更新。", ""]
    for t, rc, report in results:
        lines += [f"----- {t}（{'、'.join(holdings[t])}）exit={rc} -----",
                  f"儀表板：{SITE}/stock-dash/?t={t}", report, ""]
    if skipped:
        lines.append(f"已連續失敗 {MAX_FAILS} 次、不再自動重跑：{'、'.join(skipped)}（刪 {STATE} 裡的紀錄即可重試）")
    send_mail(f"P10 新持股自動 DD：成功 {len(ok)}／{len(results)}", "\n".join(lines))
    return 0 if len(ok) == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
