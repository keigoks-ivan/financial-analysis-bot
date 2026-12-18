#!/usr/bin/env python3
"""Koyfin monthly refresh orchestrator — one command in place of driving
Chrome by hand through .claude/skills/refresh-eps-screener-web/SKILL.md for
all three watchlists (dd_screener / dd_smallcap / dd_largecap).

Run with python3.12 (this repo's convention for build/test tooling). It never
imports scripts/koyfin_xlsx_from_raw.py directly (that module does
`from openpyxl import Workbook` at import time, and openpyxl is only
installed for python3 in this environment — see facts in the task brief) —
it always shells out to `python3` for that step, exactly mirroring how the
manual skill invokes it (SKILL.md Step 6: "python3 scripts/koyfin_xlsx_from_raw.py").

Pipeline per family (screener / smallcap / largecap, see scripts/koyfin_families.py):
  1. (optional) --scrape: subprocess `python3 scripts/koyfin_scrape.py --all`
  2. locate the raw txt for --date (data/eps-estimates/raw/koyfin_<family>_raw_<date>.txt)
  3. verify its djb2 fingerprint (recompute in this process; cross-check a
     .fingerprint.json sidecar if koyfin_scrape.py wrote one)
  4. Step 5 gate (SKILL.md "分割 / 異常 gate", the one judgment step in the
     skill): flag tickers whose FY1 EPS moved >=35% or flipped sign vs. the
     previous xlsx of the same family. This script only does the MECHANICAL
     screen (candidate list) — the skill's decision tree (stock split vs. bad
     Koyfin data vs. real analyst revision) requires WebSearch + judgment and
     is NOT automated.
     2026-10-21 (daily run, owner decision): flagged tickers are handled one by one
     (rules in scripts/eps_daily.py): both |FY1| < 0.10 -> skipped; reported earnings in
     the last 3 trading days -> accepted ("財報後大幅修正"); otherwise the EPS-estimate
     columns (eps_daily.HELD_COLUMNS) keep the previous xlsx's values ("held") until the
     same new FY1 (within 1%) shows on 2 consecutive scrapes; more than max(10, 5% of
     rows) held in a family -> exit 6, nothing built. Each run writes
     data/eps-estimates/gate/gate_report_<date>.json + held_state.json (committed), and
     a daily EPS snapshot under data/eps-estimates/daily/{dd,smallcap,tw,tw_wide,us_wide}/.
     The Koyfin scrape itself is never retried; login expired (exit 3) just stops.
  5. build the xlsx via `python3 scripts/koyfin_xlsx_from_raw.py`
Then, once every requested family is done: the six downstream commands in
the order the task brief gives them (note build_arena uses `python3`, not
python3.12 — copied verbatim, not a typo):
  python3.12 scripts/build_dd_screener.py --include-non-dd
  python3.12 scripts/build_dd_screener.py --universe smallcap
  python3.12 scripts/build_tenbagger.py
  python3 scripts/engine/build_arena.py
  python3.12 scripts/build_dd_screener.py --universe tw      (2026-10-09 TW pool)
  python3.12 scripts/build_dd_screener_tw_page.py            (2026-10-09 TW pool page)
  python3.12 scripts/build_tw_wide_eps.py                    (2026-10-21 早報用台股寬名單，失敗只警告)
  python3.12 scripts/build_us_wide_eps.py                    (2026-12-18 美股寬名單，失敗只警告)
  python3.12 scripts/build_stock_fund.py                     (2026-12-18 個股基本面層 docs/stock-dash/fund/，失敗只警告)
The two TW commands run last because the chain stops at the first failure,
and a TW problem must not keep tenbagger / arena from running.
Then a final summary (universe sizes, largecap rows, arena core/waiting/buyable line).

--commit stages the built xlsx + the docs/ outputs the downstream commands
just wrote (never data/eps-estimates/raw/*.txt) with a message listing
universe counts per family; never pushes unless --push is also given.
Default: no commit (report and stop, matching every other skill's git-flow
convention in this repo).

Exit codes: 0 ok; 2 usage error; 3 missing raw file for a requested family;
6 Step-5 anomaly gate tripped (hard stop, see above); nonzero from a failed
subprocess is passed through.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from koyfin_families import FAMILIES, FAMILY_ORDER, NON_BLOCKING_FAMILIES, raw_txt_name, fingerprint_sidecar_name  # noqa: E402
import load_eps_estimates_xlsx as leex  # noqa: E402  (stdlib-only reader, python3.12-safe)
import eps_daily  # noqa: E402  (2026-10-21 逐檔閘門／每日快照)
import market_sessions as ms  # noqa: E402

RAW_DIR = ROOT / "data" / "eps-estimates"
DATA_DIR = ROOT / "data" / "eps-estimates"
DOCS_DIR = ROOT / "docs"

FY1_GATE_PCT = 35.0  # skill Step 5: "|FY1 移動| ≥ 35% 或翻號"


# ---------------------------------------------------------------------------
# Fingerprint (Step 4 recompute — same djb2 algorithm as the skill / koyfin_scraper.js)
# ---------------------------------------------------------------------------

def compute_fingerprint(raw_path: Path) -> dict:
    s = raw_path.read_text(encoding="utf-8").rstrip("\n")
    h = 5381
    for ch in s:
        h = ((h << 5) + h + ord(ch)) & 0xFFFFFFFF
    rows = len(s.split("\n")) if s else 0
    return {"rows": rows, "bytes": len(s), "djb2": h}


def find_raw_file(data_dir: Path, family_key: str, date_str: str) -> Path:
    p = data_dir / "raw" / raw_txt_name(family_key, date_str)
    if not p.exists():
        raise FileNotFoundError(
            f"missing raw file for family={family_key!r} date={date_str!r}: {p} "
            f"(run with --scrape, or place the raw txt at this path manually — "
            f"see .claude/skills/refresh-eps-screener-web/SKILL.md Step 1-4 for the manual fallback)"
        )
    return p


def verify_fingerprint(raw_path: Path, family_key: str, date_str: str, data_dir: Path) -> dict:
    fp = compute_fingerprint(raw_path)
    sidecar = data_dir / "raw" / fingerprint_sidecar_name(family_key, date_str)
    if sidecar.exists():
        recorded = json.loads(sidecar.read_text(encoding="utf-8"))
        mismatches = {
            k: (recorded.get(k), fp[k]) for k in ("rows", "bytes", "djb2") if recorded.get(k) != fp[k]
        }
        if mismatches:
            raise ValueError(
                f"fingerprint mismatch for {raw_path.name} vs. its sidecar {sidecar.name}: {mismatches} "
                f"— raw file may have been edited since it was scraped. Do not proceed; re-scrape."
            )
        fp["verified_against"] = "sidecar"
    else:
        fp["verified_against"] = "none (no .fingerprint.json — pre-automation/manual raw file; nothing to cross-check)"
    return fp


# ---------------------------------------------------------------------------
# Step 5 gate — mechanical part only (see module docstring)
# ---------------------------------------------------------------------------

def _blank(v: str) -> bool:
    return v.strip() in ("", "-", "—", "N/A")


def parse_fy1_from_raw(raw_path: Path) -> dict:
    """FY1 EPS is raw-txt field index 1 (f[0]=ticker, f[1]="EPS Norm - Est Avg
    (FY1E)") — see scripts/koyfin_xlsx_from_raw.py build_row(). Reimplemented
    here (not imported) because koyfin_xlsx_from_raw.py pulls in openpyxl at
    import time, which python3.12 doesn't have in this environment."""
    out: dict[str, float | None] = {}
    for line in raw_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        f = line.split("|")
        if len(f) < 2:
            continue
        ticker = f[0]
        val = f[1].strip()
        if _blank(val):
            out[ticker] = None
            continue
        try:
            out[ticker] = float(val.replace(",", ""))
        except ValueError:
            out[ticker] = None
    return out


def find_previous_snapshot(data_dir: Path, xlsx_family: str, exclude_date: str) -> Path | None:
    """Latest existing xlsx of this family dated strictly BEFORE `exclude_date`
    (the date we're about to build) — find_latest_excel() alone would just
    return today's own file once it exists (e.g. largecap's only snapshot is
    2026-09-18 itself), which would make the gate compare a file against
    itself. 2026-10-21: "strictly before" instead of "any other date", so a
    daily re-run (or a --date back-fill) never compares against a LATER file.
    Returns None when there is no earlier snapshot (e.g. a family's
    first-ever run — the skill explicitly says Step 5 does not apply then)."""
    pat = re.compile(re.escape(xlsx_family) + r"(\d{8})\.xlsx$")
    candidates = []
    if not data_dir.exists():
        return None
    for p in data_dir.glob(f"{xlsx_family}*.xlsx"):
        m = pat.search(p.name)
        if m and m.group(1) < exclude_date:
            candidates.append((m.group(1), p))
    if not candidates:
        return None
    candidates.sort(key=lambda t: t[0], reverse=True)
    return candidates[0][1]


def run_anomaly_gate(new_fy1: dict, prev_snapshot) -> dict:
    """Mechanical screen only: |FY1 change%| >= 35% or sign flip vs. the
    previous snapshot of the same family. `prev_snapshot` is an
    load_eps_estimates_xlsx.ExcelSnapshot (or None when there is no prior
    snapshot — see find_previous_snapshot()). The judgment step (split vs.
    bad data vs. real revision — SKILL.md Step 5's decision tree) is NOT
    automated; a non-empty "flagged" list means the caller must stop and a
    human must walk that decision tree before anything downstream runs."""
    if prev_snapshot is None:
        return {"flagged": [], "tiny_eps_skipped": [], "checked": 0, "skipped_no_prev": True}
    flagged = []
    tiny = []
    checked = 0
    for ticker, new_v in new_fy1.items():
        if new_v is None:
            continue
        prev_rec = prev_snapshot.get(ticker)
        if not prev_rec:
            continue
        prev_v = prev_rec.get("fy1")
        if prev_v is None:
            continue
        checked += 1
        sign_flip = (prev_v > 0 and new_v < 0) or (prev_v < 0 and new_v > 0)
        pct_move = None if prev_v == 0 else abs(new_v - prev_v) / abs(prev_v) * 100
        if sign_flip or (pct_move is not None and pct_move >= FY1_GATE_PCT):
            row = {
                "ticker": ticker,
                "prev_fy1": prev_v,
                "new_fy1": new_v,
                "pct_move": pct_move,
                "sign_flip": sign_flip,
            }
            # 2026-10-21 rule a: both |FY1| < 0.10 USD -> a cent of noise (MP 0.02->0.01,
            # SPCX -0.09->-0.01), not an anomaly.
            (tiny if eps_daily.is_tiny_eps(prev_v, new_v) else flagged).append(row)
    flagged.sort(key=lambda r: r["ticker"])
    tiny.sort(key=lambda r: r["ticker"])
    return {"flagged": flagged, "tiny_eps_skipped": tiny, "checked": checked, "skipped_no_prev": False}


# ---------------------------------------------------------------------------
# Subprocess helpers
# ---------------------------------------------------------------------------

def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    print(f"$ {' '.join(cmd)}")
    return subprocess.run(cmd, cwd=str(ROOT), text=True, capture_output=True, **kw)


def build_xlsx(family_key: str, raw_path: Path, out_path: Path, snapshot_date: str) -> tuple[int, int]:
    """Returns (returncode, rows_built)."""
    fam = FAMILIES[family_key]
    cmd = [
        "python3", str(SCRIPTS_DIR / "koyfin_xlsx_from_raw.py"),
        "--raw", str(raw_path),
        "--out", str(out_path),
        "--snapshot-date", snapshot_date,
    ]
    if fam["universe_note"]:
        cmd += ["--universe-note", fam["universe_note"]]
    proc = run(cmd)
    print(proc.stdout)
    if proc.returncode != 0:
        print(proc.stderr, file=sys.stderr)
        return proc.returncode, 0
    m = re.search(r"rows (\d+) cols", proc.stdout)
    return 0, (int(m.group(1)) if m else 0)


DOWNSTREAM_CMDS = [
    ["{PY312}", "scripts/build_dd_screener.py", "--include-non-dd"],
    ["{PY312}", "scripts/build_dd_screener.py", "--universe", "smallcap"],
    ["{PY312}", "scripts/build_tenbagger.py"],
    ["{PY312}", "scripts/engine/build_arena.py"],  # 間接讀規則正本（tomllib，需 3.11+）
    # 2026-10-09 TW pool: isolated output (docs/dd-screener/tw/), read by no
    # US consumer. Last in the chain so a TW failure cannot stop the US steps
    # above (run_downstream stops at the first failure).
    ["{PY312}", "scripts/build_dd_screener.py", "--universe", "tw"],
    ["{PY312}", "scripts/build_dd_screener_tw_page.py"],
    # 2026-10-21 早報用台股寬名單 (docs/dd-screener/tw-wide/latest.json)。最後一步，
    # 且失敗只警告（NON_BLOCKING_DOWNSTREAM），不擋 commit／push。
    ["{PY312}", "scripts/build_tw_wide_eps.py"],
    # 2026-12-18 美股寬名單 (docs/dd-screener/us-wide/latest.json)，同樣失敗只警告。
    ["{PY312}", "scripts/build_us_wide_eps.py"],
    # 2026-12-18 個股基本面層 docs/stock-dash/fund/{us,tw}.json（個股儀表板精簡版＋功課頁讀），
    # 讀上面各份 latest.json，Yahoo 每次輪流更新一批。同樣失敗只警告。
    ["{PY312}", "scripts/build_stock_fund.py"],
]
# 2026-12-13: 台股篩選頁只是從主頁衍生的 HTML；12-05～12-12 主頁改字讓它 exit 1，整包 EPS 因此沒 commit。
# 失敗改成只警告、舊頁保留，跟 daily-taipei-morning.yml 的處理一致。
NON_BLOCKING_DOWNSTREAM = ("build_tw_wide_eps.py", "build_us_wide_eps.py", "build_stock_fund.py",
                           "build_dd_screener_tw_page.py")


def run_downstream() -> tuple[bool, str]:
    """Runs the six downstream commands in order. Stops at the first
    failure. Returns (all_ok, arena_summary_line)."""
    arena_line = ""
    for tpl in DOWNSTREAM_CMDS:
        cmd = [sys.executable if c == "{PY312}" else c for c in tpl]
        cmd = [str(ROOT / c) if c.startswith("scripts/") else c for c in cmd]
        proc = run(cmd)
        print(proc.stdout)
        if proc.stderr:
            print(proc.stderr, file=sys.stderr)
        if proc.returncode != 0:
            if cmd[-1].endswith(NON_BLOCKING_DOWNSTREAM):
                print(f"WARN: non-blocking downstream command failed (exit {proc.returncode}): {cmd}", file=sys.stderr)
                continue
            print(f"downstream command failed (exit {proc.returncode}): {cmd}", file=sys.stderr)
            return False, arena_line
        if "build_arena.py" in cmd[-1]:
            for line in proc.stdout.splitlines():
                if line.startswith("arena:"):
                    arena_line = line
    return True, arena_line


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def raw_scraped_at_utc(raw_path: Path) -> datetime:
    """When the raw file was written (UTC). The scrape writes it right before this script runs,
    so the mtime is the scrape time; a --no-scrape re-run reads the same value (idempotent)."""
    return datetime.fromtimestamp(raw_path.stat().st_mtime, tz=timezone.utc)


def make_report_lookup(family_key: str, as_of_utc: datetime):
    """Earnings-date lookup for flagged tickers only (monkeypatched in tests)."""
    return eps_daily.make_report_dates_lookup(family_key, as_of_utc.date())


def _print_gate_lists(family_key: str, res: dict, tiny: list) -> None:
    def _row(r):
        move = f"{r['pct_move']:.1f}%" if r.get("pct_move") is not None else "n/a"
        return f"{r['ticker']}: prev_fy1={r['prev_fy1']} new_fy1={r['new_fy1']} move={move} sign_flip={r['sign_flip']}"
    for title, key in (("財報後大幅修正（收下）", "accepted_after_earnings"),
                       ("暫扣（EPS 預估欄沿用前一份）", "held"),
                       ("連續兩天相同，放行", "released_after_2_days")):
        rows = res[key]
        print(f"[{family_key}] {title}: {len(rows)}")
        for r in rows:
            extra = f" report_date={r['report_date']}" if r.get("report_date") else ""
            print(f"    {_row(r)}{extra}")
    print(f"[{family_key}] 微小 EPS 略過: {len(tiny)}")
    for r in tiny:
        print(f"    {_row(r)}")


def process_family(family_key: str, date_str: str, dry_run: bool, scratch_dir: Path | None) -> tuple[int, dict]:
    fam = FAMILIES[family_key]
    snapshot_date = f"{date_str[0:4]}-{date_str[4:6]}-{date_str[6:8]}"

    raw_path = find_raw_file(DATA_DIR, family_key, date_str)
    fp = verify_fingerprint(raw_path, family_key, date_str, DATA_DIR)
    print(f"[{family_key}] fingerprint OK: rows={fp['rows']} bytes={fp['bytes']} djb2={fp['djb2']} "
          f"(verified_against={fp['verified_against']})")

    new_fy1 = parse_fy1_from_raw(raw_path)
    prev_path = find_previous_snapshot(DATA_DIR, fam["xlsx_family"], date_str)
    prev_snapshot = leex.load_excel(prev_path) if prev_path else None
    gate = run_anomaly_gate(new_fy1, prev_snapshot)
    as_of_utc = raw_scraped_at_utc(raw_path)

    report = {"family": family_key, "date": snapshot_date, "scraped_at_utc": as_of_utc.isoformat(),
              "previous_xlsx": prev_path.name if prev_path else None, "rows": fp["rows"],
              "checked": gate["checked"], "status": "ok",
              "held_columns": [name for _, _, name in eps_daily.HELD_COLUMNS],
              "accepted_after_earnings": [], "held": [], "released_after_2_days": [],
              "tiny_eps_skipped": gate.get("tiny_eps_skipped", [])}
    res = {"accepted_after_earnings": [], "held": [], "released_after_2_days": [], "state_after": {}}

    if gate["skipped_no_prev"]:
        report["status"] = "no_previous_xlsx"
        print(f"[{family_key}] Step 5 gate: no previous {fam['xlsx_family']}*.xlsx snapshot to compare "
              f"against — gate not applicable (first run for this family), per skill.")
    else:
        print(f"[{family_key}] Step 5 gate: checked {gate['checked']} tickers vs. {prev_path.name}, "
              f"{len(gate['flagged'])} flagged (|FY1 move| >= {FY1_GATE_PCT}% or sign flip; "
              f"{len(gate['tiny_eps_skipped'])} tiny-EPS skipped).")

    # held state as it stood before this run (a same-day re-run starts from the same point -> idempotent)
    state_before, state_writable = eps_daily.load_held_state(family_key, snapshot_date)

    if gate["flagged"]:
        market = eps_daily.family_market(family_key)
        ref = ms.latest_closed_session(market, as_of_utc)
        lookup = make_report_lookup(family_key, as_of_utc)
        res = eps_daily.resolve_flagged(
            gate["flagged"], family_key=family_key, today=snapshot_date, state_before=state_before,
            report_dates_for=lookup, ref_session=ref)
        for k in ("accepted_after_earnings", "held", "released_after_2_days"):
            report[k] = res[k]
        _print_gate_lists(family_key, res, gate["tiny_eps_skipped"])

        limit = eps_daily.held_limit(fp["rows"])
        if len(res["held"]) > limit:
            report["status"] = "blocked_too_many_held"
            print(f"\n[{family_key}] STOP — {len(res['held'])} tickers held, over the limit "
                  f"max({eps_daily.HELD_MAX_ABS}, {eps_daily.HELD_MAX_FRAC:.0%} of {fp['rows']} rows) = {limit:.0f}. "
                  f"This looks like a broken scrape, not individual anomalies; nothing is built.\n")
            if not dry_run:
                eps_daily.write_gate_report(eps_daily.GATE_DIR, date_str, family_key, report)
            return 6, {"family": family_key, "gate": gate}
    elif gate["tiny_eps_skipped"]:
        _print_gate_lists(family_key, res, gate["tiny_eps_skipped"])

    build_raw = raw_path
    if res["held"]:
        held_set = {r["ticker"] for r in res["held"]}
        lines = raw_path.read_text(encoding="utf-8").splitlines()
        held_lines = eps_daily.apply_held_to_raw_lines(lines, held_set, prev_snapshot)
        build_raw = raw_path.with_name(raw_path.stem + ".held.txt")
        build_raw.write_text("\n".join(held_lines) + "\n", encoding="utf-8")
        print(f"[{family_key}] held {len(held_set)} ticker(s): EPS-estimate columns "
              f"({', '.join(report['held_columns'])}) copied from {prev_path.name} -> {build_raw.name}")

    out_dir = scratch_dir if dry_run and scratch_dir else DATA_DIR
    out_path = out_dir / f"{fam['xlsx_family']}{date_str}.xlsx"
    rc, rows = build_xlsx(family_key, build_raw, out_path, snapshot_date)
    if rc != 0:
        return rc, {"family": family_key}

    if not dry_run:
        eps_daily.write_gate_report(eps_daily.GATE_DIR, date_str, family_key, report)
        if state_writable:
            eps_daily.save_held_state(family_key, snapshot_date, state_before, res["state_after"])

    return 0, {"family": family_key, "rows": rows, "xlsx": out_path, "fingerprint": fp, "gate": gate,
               "gate_report": report, "scraped_at_utc": as_of_utc, "date_str": date_str}


def write_daily_snapshots(built: list[dict], date_str: str) -> list[Path]:
    """每日 EPS 快照：每個群組（dd = screener+largecap、smallcap、tw）一個檔，同一天重跑覆蓋。"""
    written = []
    snapshot_date = f"{date_str[0:4]}-{date_str[4:6]}-{date_str[6:8]}"
    by_family = {b["family"]: b for b in built if "xlsx" in b}
    for group, cfg in eps_daily.SNAPSHOT_GROUPS.items():
        members = [by_family[f] for f in cfg["families"] if f in by_family]
        if not members:
            continue
        try:
            excels = [leex.load_excel(b["xlsx"]) for b in members]
            scraped = max(b["scraped_at_utc"] for b in members).isoformat()
            doc = eps_daily.build_daily_snapshot(
                group, excels, scraped_at_utc=scraped, source_files=[b["xlsx"].name for b in members])
            doc["snapshot_date"] = snapshot_date
            path = eps_daily.daily_dir(group) / f"{snapshot_date}.json"
            eps_daily.write_daily_snapshot(path, doc)
        except Exception as exc:  # noqa: BLE001
            if group in NON_BLOCKING_FAMILIES:
                print(f"[daily-snapshot] WARN: {group} failed ({type(exc).__name__}: {exc}); ignored.", file=sys.stderr)
                continue
            raise
        print(f"[daily-snapshot] {group}: {doc['universe_size']} tickers -> {path.relative_to(ROOT)}")
        written.append(path)
    return written


def git_commit(built: list[dict], push: bool, extra_paths: list[Path] | None = None) -> int:
    xlsx_paths = [str(b["xlsx"].relative_to(ROOT)) for b in built if "xlsx" in b]
    doc_paths = [
        "docs/dd-screener/latest.json", "docs/dd-screener/index.html",
        "docs/dd-screener/smallcap/latest.json",
        "docs/dd-screener/tw/latest.json",
        "docs/dd-screener/tw/index.html",
        "docs/dd-screener/tw-wide/latest.json",
        "docs/dd-screener/us-wide/latest.json",
        "docs/stock-dash/fund/us.json", "docs/stock-dash/fund/tw.json",
        "data/stock_fund/yahoo_us.json", "data/stock_fund/yahoo_tw.json",
        "docs/engine/arena.json", "docs/engine/board.txt", "docs/engine/_arena_body.html",
    ]
    # 2026-10-21: daily EPS snapshots + gate report + held state ride in the same commit.
    doc_paths += [str(p.relative_to(ROOT)) for p in (extra_paths or [])]
    doc_paths += [str(p.relative_to(ROOT)) for p in (
        eps_daily.HELD_STATE_PATH, eps_daily.GATE_DIR / "gate_report_latest.json",
        *[eps_daily.GATE_DIR / f"gate_report_{b['date_str']}.json" for b in built if "date_str" in b])]
    doc_paths = [p for p in dict.fromkeys(doc_paths) if (ROOT / p).exists()]
    add_paths = xlsx_paths + doc_paths
    if not add_paths:
        print("[commit] nothing to add (dry-run or no families built) — skipping.")
        return 0

    counts = ", ".join(f"{b['family']}={b.get('rows', '?')}" for b in built if "rows" in b)
    msg = f"koyfin refresh {datetime.now().strftime('%Y-%m-%d')}: {counts}"

    proc = run(["git", "add"] + add_paths)
    if proc.returncode != 0:
        print(proc.stderr, file=sys.stderr)
        return proc.returncode
    proc = run(["git", "commit", "-m", msg])
    print(proc.stdout)
    if proc.returncode != 0:
        print(proc.stderr, file=sys.stderr)
        return proc.returncode
    if push:
        return git_push_with_retry(add_paths=add_paths)
    return 0


def in_dedicated_worktree() -> bool:
    """True only inside the unattended automation worktree that koyfin_refresh_worktree.sh resets
    to origin/main every run (KOYFIN_WORKTREE, default ~/.koyfin-refresh-worktree). Never true in
    the shared working copy."""
    target = Path(os.environ.get("KOYFIN_WORKTREE", str(Path.home() / ".koyfin-refresh-worktree")))
    try:
        return ROOT.resolve() == target.resolve()
    except OSError:
        return False


def replay_onto_origin(add_paths: list[str]) -> int:
    """2026-10-21 (daily runs): in the dedicated worktree only. The downstream builds leave
    tracked caches modified (data/*_cache.json, data/weekly_cache/...), so a plain rebase refuses,
    and origin/main moves almost every day (daily CI commits latest.json / arena.json). Instead:
    drop the leftover cache edits (the worktree is reset and cleaned on the next run anyway), move
    to origin/main, put back exactly this run's committed files from our commit, commit again.
    Our files win: they were all rebuilt from the new xlsx in this run."""
    ours = run(["git", "rev-parse", "HEAD"]).stdout.strip()
    msg = run(["git", "log", "-1", "--format=%B", ours]).stdout.strip()
    for cmd in (["git", "checkout", "--", "."], ["git", "fetch", "origin", "main"],
                ["git", "reset", "--hard", "origin/main"],
                ["git", "checkout", ours, "--"] + add_paths):
        proc = run(cmd)
        if proc.returncode != 0:
            print(proc.stderr, file=sys.stderr)
            print(f"[push] replay failed at `{' '.join(cmd[:3])}`; our commit is {ours}", file=sys.stderr)
            return proc.returncode
    proc = run(["git", "commit", "-m", msg])
    print(proc.stdout)
    if proc.returncode != 0:
        print(proc.stderr, file=sys.stderr)
        return proc.returncode
    return 0


def git_push_with_retry(max_attempts: int = 3, add_paths: list[str] | None = None) -> int:
    """Push HEAD onto origin's main (`HEAD:main`, not `main` — this also
    works from a detached-HEAD worktree whose local branch isn't literally
    named main, as well as the ordinary case of running on branch main).

    No autostash, ever: this repo's shared working copy (~/financial-analysis-bot)
    routinely has other Claude sessions' uncommitted work sitting in it, and
    `--autostash` can silently fold that into our rebase or lose it under a
    conflict — see notes/site-internal/root/_koyfin_refresh_automation_20260918.md.
    The dedicated automation worktree is clean going in, but the downstream
    builds leave tracked caches modified; there (only there) a rejected push
    is handled by replay_onto_origin() instead of a rebase (2026-10-21). A plain
    `git rebase` refusing on a dirty tree (manual/shared-copy runs) is the
    correct behavior here, not a bug to route around.

    Only rebases when the push is actually rejected (origin/main moved since
    we branched); retries a few times, and on any rebase conflict aborts the
    rebase and stops — never force-pushes."""
    for attempt in range(1, max_attempts + 1):
        proc = run(["git", "push", "origin", "HEAD:main"])
        print(proc.stdout)
        if proc.returncode == 0:
            return 0
        print(proc.stderr, file=sys.stderr)
        if add_paths and in_dedicated_worktree():
            print(f"[push] rejected (attempt {attempt}/{max_attempts}) — dedicated worktree: replaying this "
                  f"run's files onto origin/main (never force-push)...")
            rc = replay_onto_origin(add_paths)
            if rc != 0:
                return rc
            continue
        print(f"[push] rejected (attempt {attempt}/{max_attempts}) — fetching + rebasing onto "
              f"origin/main (no autostash; never force-push)...")
        proc = run(["git", "fetch", "origin", "main"])
        print(proc.stdout)
        if proc.returncode != 0:
            print(proc.stderr, file=sys.stderr)
            return proc.returncode
        proc = run(["git", "rebase", "origin/main"])
        print(proc.stdout)
        if proc.returncode != 0:
            print(proc.stderr, file=sys.stderr)
            abort = run(["git", "rebase", "--abort"])
            print(abort.stdout)
            print(f"[push] rebase onto origin/main conflicted — aborted, working tree left as it was "
                  f"before this rebase attempt. This run's commit is still local, unpushed; a human "
                  f"needs to resolve the conflict by hand before it can go up.", file=sys.stderr)
            return 1
    print(f"[push] gave up after {max_attempts} attempts — origin/main kept moving faster than we "
          f"could rebase onto it. Not force-pushing; rerun later.", file=sys.stderr)
    return 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    scrape_group = ap.add_mutually_exclusive_group(required=True)
    scrape_group.add_argument("--scrape", action="store_true",
                               help="Run koyfin_scrape.py --all via python3 first.")
    scrape_group.add_argument("--no-scrape", action="store_true",
                               help="Use raw files already in data/eps-estimates/raw/ for --date.")
    ap.add_argument("--date", default=None,
                     help="YYYYMMDD. Required with --no-scrape; defaults to today with --scrape.")
    ap.add_argument("--only", choices=FAMILY_ORDER, default=None,
                     help="Restrict to a single family (testing).")
    ap.add_argument("--dry-run", action="store_true",
                     help="Build xlsx to --scratch-dir instead of data/eps-estimates/, skip downstream builds and commit.")
    ap.add_argument("--scratch-dir", type=Path, default=None,
                     help="Output dir for --dry-run xlsx (default: a tempfile.mkdtemp()).")
    ap.add_argument("--commit", action="store_true", help="Commit built xlsx + docs outputs. Default: no commit.")
    ap.add_argument("--push", action="store_true", help="Also push (requires --commit).")
    args = ap.parse_args()

    if args.no_scrape and not args.date:
        ap.error("--no-scrape requires --date YYYYMMDD")
    if args.push and not args.commit:
        ap.error("--push requires --commit")

    date_str = args.date or datetime.now().strftime("%Y%m%d")

    if args.scrape:
        # 2026-12-04: first add P10 holdings / manual-list names missing from every Koyfin
        # watchlist to dd_screener, so this scrape already carries them. Best effort: a
        # failure here only warns and never blocks the scrape.
        sync = subprocess.run(["python3", str(SCRIPTS_DIR / "koyfin_watchlist_sync.py")], cwd=str(ROOT))
        if sync.returncode != 0:
            print(f"WARN: koyfin_watchlist_sync.py exit {sync.returncode}; scraping anyway", file=sys.stderr)
        cmd = ["python3", str(SCRIPTS_DIR / "koyfin_scrape.py"), "--all"]
        proc = subprocess.run(cmd, cwd=str(ROOT))
        if proc.returncode != 0:
            print(f"koyfin_scrape.py --all failed (exit {proc.returncode})", file=sys.stderr)
            if proc.returncode == 3:
                print("Koyfin login expired (or no profile): stopping, no retry. Run "
                      "`python3 scripts/koyfin_scrape.py --login` by hand.", file=sys.stderr)
            # 2026-10-21: the scrape is never retried automatically (daily run, one attempt).
            return proc.returncode

    families = [args.only] if args.only else FAMILY_ORDER

    scratch_dir = args.scratch_dir
    if args.dry_run and scratch_dir is None:
        import tempfile
        scratch_dir = Path(tempfile.mkdtemp(prefix="koyfin_refresh_dryrun_"))
    if scratch_dir:
        scratch_dir.mkdir(parents=True, exist_ok=True)

    built = []
    for family_key in families:
        if family_key in NON_BLOCKING_FAMILIES:
            # 2026-10-21 早報用寬名單：任何失敗（缺 raw 檔、指紋、閘門 exit 6、建 xlsx）只警告，跳過
            try:
                rc, info = process_family(family_key, date_str, args.dry_run, scratch_dir)
            except Exception as exc:  # noqa: BLE001
                rc, info = 1, {"family": family_key}
                print(f"[{family_key}] WARN: {type(exc).__name__}: {exc}", file=sys.stderr)
            if rc != 0:
                print(f"[{family_key}] WARN: non-blocking family failed (exit {rc}); skipped, "
                      f"other families and push continue.", file=sys.stderr)
                continue
            built.append(info)
            continue
        rc, info = process_family(family_key, date_str, args.dry_run, scratch_dir)
        if rc != 0:
            return rc
        built.append(info)

    if args.dry_run:
        print(f"\n[dry-run] built {len(built)} xlsx under {scratch_dir}, skipping downstream builds and commit.")
        for b in built:
            print(f"  {b['family']}: rows={b.get('rows')} -> {b.get('xlsx')}")
        return 0

    daily_paths = write_daily_snapshots(built, date_str)

    ok, arena_line = run_downstream()
    if not ok:
        return 1

    print("\n=== summary ===")
    for b in built:
        print(f"  {b['family']}: {b.get('rows')} rows scraped -> {b.get('xlsx')}")
    latest = DOCS_DIR / "dd-screener" / "latest.json"
    if latest.exists():
        d = json.loads(latest.read_text(encoding="utf-8"))
        print(f"  dd-screener universe_size: {d.get('universe_size')}")
    smallcap_latest = DOCS_DIR / "dd-screener" / "smallcap" / "latest.json"
    if smallcap_latest.exists():
        d = json.loads(smallcap_latest.read_text(encoding="utf-8"))
        print(f"  dd-screener smallcap universe_size: {d.get('universe_size')}")
    tw_latest = DOCS_DIR / "dd-screener" / "tw" / "latest.json"
    if tw_latest.exists():
        d = json.loads(tw_latest.read_text(encoding="utf-8"))
        print(f"  dd-screener tw universe_size: {d.get('universe_size')}")
    if arena_line:
        print(f"  {arena_line}")

    if args.commit:
        return git_commit(built, args.push, daily_paths)

    print("\n(no --commit given — nothing staged, matching every other skill's default-stop-for-review git flow)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
