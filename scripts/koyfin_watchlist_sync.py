#!/usr/bin/env python3
"""Add price-momentum (P10) holdings and dd-screener manual-list names to the
Koyfin dd_screener watchlist when they are missing.

Why (2026-12-04, owner decision): dd-screener takes P10 holdings
(universe_source "momentum-p10") and the manual list ("manual") into its
universe, but ROIC / FCF / EPS estimates only exist for names on one of the
Koyfin watchlists. Without them the seat engine's quality gate cannot pass.
When P10 rotates, new names would otherwise have no Koyfin data until someone
adds them by hand.

Runs before the daily scrape (koyfin_refresh_all.py --scrape calls it), so the
same morning's scrape already carries the new names. Only adds, never removes:
names that leave P10 stay on the watchlist (harmless, and the watchlist also
holds every full-DD name).

Steps: read targets from docs/research/price-momentum/track.json
(lines.*.holdings[].ticker) and knowledge/dd_screener_manual.json -> open the
dd_screener watchlist in the same Playwright profile as koyfin_scrape.py ->
read the live ticker column -> for each missing name, "Add Ticker", type it,
accept only if the first search hit is that exact ticker on NYSE/NASDAQ ->
re-read the live list and check nothing was lost.

Exit codes: 0 ok (or nothing to do), 3 logged out / no profile,
4 some names could not be added or the after-check failed.
Usage: python3 scripts/koyfin_watchlist_sync.py [--dry-run] [--headless]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from koyfin_families import FAMILIES  # noqa: E402
from koyfin_scrape import DEFAULT_PROFILE_DIR, VIEWPORT, _is_logged_out  # noqa: E402

TRACK_PATH = ROOT / "docs" / "research" / "price-momentum" / "track.json"
MANUAL_PATH = ROOT / "knowledge" / "dd_screener_manual.json"
WATCHLIST_URL = FAMILIES["screener"]["url"]
# Names already on the largecap / smallcap screen watchlists get scraped there,
# so they are not added to dd_screener (keeps their data path unchanged). If one
# later drops out of its screen, the next run adds it to dd_screener.
CHECK_FAMILIES = ("screener", "largecap", "smallcap")
MAX_ADD_PER_RUN = 15
US_TICKER = re.compile(r"^[A-Z][A-Z.\-]{0,6}$")

# Scroll the virtualised table and collect the Ticker column (same method as
# the 2026-12-04 manual add, which matched the before/after diff exactly).
READ_TICKERS_JS = """async()=>{
 const sleep=ms=>new Promise(r=>setTimeout(r,ms));
 const sc=document.querySelector('[class*="table__scrollContainer___"]');
 if(!sc) return null;
 const T=new Set();
 sc.scrollTop=0; sc.scrollLeft=0; await sleep(500);
 let stuck=0;
 for(let i=0;i<600;i++){
  const heads=[...document.querySelectorAll('[class*="table__headerCell___"]')].map(h=>h.innerText.replace(/\\s+/g,' ').trim());
  const ti=heads.indexOf('Ticker');
  if(ti<0) return null;
  document.querySelectorAll('[class*="table__row___"]').forEach(r=>{
   const cs=r.querySelectorAll('[class*="table__dataCell___"]');
   if(cs[ti]){const t=cs[ti].innerText.replace(/[•\\s]/g,'');if(t)T.add(t);}
  });
  const before=sc.scrollTop; sc.scrollTop+=340; await sleep(150);
  if(sc.scrollTop===before){stuck++; if(stuck>2)break;}else stuck=0;
 }
 return [...T];
}"""

# Text of the first search hit in the Add Ticker dropdown, e.g.
# "OKTA NASDAQGS Okta, Inc. ...".
FIRST_HIT_JS = """()=>{let c=[...document.querySelectorAll('div')].filter(x=>x.innerText&&x.innerText.includes('Import Securities')&&x.innerText.includes('CUSTOM'));
 c.sort((a,b)=>a.innerText.length-b.innerText.length); if(!c.length) return '';
 const t=c[0].innerText.replace(/\\s+/g,' '); const i=t.indexOf('CUSTOM'); return t.slice(i+7,i+90)}"""


def load_targets() -> list[str]:
    names: list[str] = []
    track = json.loads(TRACK_PATH.read_text(encoding="utf-8"))
    for line in (track.get("lines") or {}).values():
        for h in line.get("holdings") or []:
            names.append(str(h.get("ticker") or "").strip().upper())
    if MANUAL_PATH.exists():
        manual = json.loads(MANUAL_PATH.read_text(encoding="utf-8"))
        for row in manual.get("tickers") or []:
            names.append(str(row.get("ticker") or "").strip().upper())
    out = []
    for t in names:
        if t and US_TICKER.match(t) and t not in out:
            out.append(t)
        elif t and not US_TICKER.match(t):
            print(f"[sync] skip non-US-format ticker {t!r}")
    return out


def read_live(page) -> list[str] | None:
    # The header row can render a few seconds after the first data rows.
    for _ in range(5):
        got = page.evaluate(READ_TICKERS_JS)
        if got:
            return sorted(got)
        time.sleep(3)
    return None


def open_watchlist(page, url: str = WATCHLIST_URL) -> bool:
    page.goto(url, wait_until="domcontentloaded", timeout=60000)
    for _ in range(30):
        time.sleep(1)
        if _is_logged_out(page):
            return False
        if page.locator('[class*="table__row___"]').count() > 0:
            time.sleep(3)
            return True
    return not _is_logged_out(page)


def add_tickers(page, todo: list[str]) -> list[str]:
    added: list[str] = []
    page.get_by_role("button", name="Add Ticker").click()
    time.sleep(2)
    for t in todo:
        page.keyboard.type(t, delay=80)
        time.sleep(3)
        hit = page.evaluate(FIRST_HIT_JS) or ""
        ok = hit.startswith(t + " ") and any(x in hit for x in ("NYSE", "NASDAQ"))
        print(f"[sync] {t}: first hit {hit[:60]!r} -> {'add' if ok else 'SKIP'}", flush=True)
        if ok:
            page.keyboard.press("Enter")
            time.sleep(3)
            added.append(t)
        else:
            for _ in range(len(t) + 2):
                page.keyboard.press("Backspace")
            time.sleep(1)
    page.keyboard.press("Escape")
    time.sleep(2)
    return added


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="Only report missing names, add nothing.")
    ap.add_argument("--headless", action="store_true")
    ap.add_argument("--profile-dir", type=Path, default=DEFAULT_PROFILE_DIR)
    ap.add_argument("--extra", nargs="*", default=[], help="Extra tickers to check/add (manual use, testing).")
    args = ap.parse_args()

    targets = load_targets() + [t.upper() for t in args.extra]
    print(f"[sync] targets ({len(targets)}): {' '.join(targets)}")
    if not args.profile_dir.exists():
        print(f"[sync] no Koyfin profile at {args.profile_dir}")
        return 3

    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            user_data_dir=str(args.profile_dir), headless=args.headless, viewport=VIEWPORT)
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            covered: set[str] = set()
            before: list[str] = []
            for fam in CHECK_FAMILIES:
                if not open_watchlist(page, FAMILIES[fam]["url"]):
                    print("[sync] Koyfin logged out")
                    return 3
                live = read_live(page)
                if not live:
                    print(f"[sync] could not read the {fam} watchlist table")
                    return 4
                print(f"[sync] {FAMILIES[fam]['watchlist_tab']}: {len(live)} names")
                covered |= set(live)
                if fam == "screener":
                    before = live
            missing = [t for t in targets if t not in covered]
            print(f"[sync] missing from all three watchlists: {' '.join(missing) or '(none)'}")
            if missing and not args.dry_run and not open_watchlist(page):
                print("[sync] Koyfin logged out")
                return 3
            if not missing or args.dry_run:
                return 0
            todo = missing[:MAX_ADD_PER_RUN]
            added = add_tickers(page, todo)

            if not open_watchlist(page):
                print("[sync] Koyfin logged out during after-check")
                return 4
            after = read_live(page) or []
            lost = sorted(set(before) - set(after))
            still_missing = [t for t in todo if t not in after]
            print(f"[sync] after: {len(after)} (before {len(before)}); added {' '.join(added) or '(none)'}")
            if lost:
                print(f"[sync] ERROR: names disappeared from the watchlist: {' '.join(lost)}")
            if still_missing:
                print(f"[sync] WARN: not on the watchlist after adding: {' '.join(still_missing)}")
            return 4 if (lost or still_missing or len(missing) > len(todo)) else 0
        finally:
            ctx.close()


if __name__ == "__main__":
    sys.exit(main())
