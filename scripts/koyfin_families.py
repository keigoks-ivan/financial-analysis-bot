"""Shared Koyfin watchlist family config for koyfin_scrape.py / koyfin_refresh_all.py.

Single source of truth for the three watchlist URLs, their xlsx family
prefixes, and the Notes!B4 universe-note strings — introduced 2026-09-18 when
the manual refresh-eps-screener-web workflow (.claude/skills/refresh-eps-screener-web/SKILL.md)
was automated (see scripts/koyfin_scrape.py, scripts/koyfin_refresh_all.py).

Naming note: the short keys below ("screener"/"smallcap"/"largecap") are NOT
the Koyfin watchlist tab labels — those are "dd_screener"/"dd_smallcap"/
"dd_largecap" (see `watchlist_tab`). The short keys match the raw-txt filename
convention already in use from the manual runs (e.g.
data/eps-estimates/raw/koyfin_largecap_raw_20260918.txt,
koyfin_smallcap_raw_20260917.txt — see the two notes files those runs
produced), so automated and manual raw files land in the same place with the
same name shape. koyfin_scrape.py maps a short key to the Koyfin tab label for
navigation and for the on-page "which tab is active" check.

stdlib-only (plain dict), importable unchanged by both python3 (3.9.6,
Playwright) and python3.12 (the rest of this repo's tooling).
"""

# family short-key -> config. Order matters for `--all` (screener first,
# mirrors the historical run order: dd_screener existed long before
# dd_smallcap/dd_largecap were added on 2026-09-17/18).
FAMILIES = {
    "screener": {
        "watchlist_tab": "dd_screener",
        "url": "https://app.koyfin.com/myw/3f1528f1-c3fb-452d-975a-57dbc269e716",
        "xlsx_family": "DD_universe_EPS_estimates_",
        # dd_screener's xlsx has never carried a Notes!B4 Universe row (it's
        # the original/default family) — omit --universe-note for it.
        "universe_note": None,
    },
    "smallcap": {
        "watchlist_tab": "dd_smallcap",
        "url": "https://app.koyfin.com/myw/4b480dbd-996d-4c8e-b47f-2d3ebf1b6ae9",
        "xlsx_family": "DD_smallcap_EPS_estimates_",
        "universe_note": (
            "dd_smallcap watchlist (screen dd_smallcap_v5: US, $1-20B, "
            "ROIC>=15, FCF>=10)"
        ),
    },
    "largecap": {
        "watchlist_tab": "dd_largecap",
        "url": "https://app.koyfin.com/myw/0270b5a3-a66d-4e38-9b33-78916ca2bc53",
        "xlsx_family": "DD_largecap_EPS_estimates_",
        "universe_note": (
            "dd_largecap watchlist (screen dd_largecap_v5: US, >=$20B, "
            "ROIC>=15, FCF>0)"
        ),
    },
    # 2026-10-09 TW pool (notes/site-internal/root/_koyfin_tw_watchlist_20261009.md).
    # The tab label is "dd_tw_80col", not "dd_tw": the first "dd_tw" watchlist
    # was created with Koyfin's default 8-column view and the 80-column
    # dd_screener layout cannot be applied to an existing watchlist, so the
    # full-layout copy is the one scraped. Koyfin shows TW names as bare codes;
    # build_dd_screener.py --universe tw resolves them to .TW/.TWO.
    "tw": {
        "watchlist_tab": "dd_tw_80col",
        "url": "https://app.koyfin.com/myw/b56fc646-d1b8-41f7-b4d1-438744598421",
        "xlsx_family": "DD_tw_EPS_estimates_",
        "universe_note": (
            "dd_tw watchlist (screen dd_tw_v1: TW, >=$1B, ROIC>=15; FCF>0 removed 2026-10-09)"
        ),
    },
    # 2026-10-21 早報用台股寬名單：市值前 500 大裡有 FY1～FY3 任一 EPS 預估的股票（303 檔，
    # 10-21 靜態成員），含金融股與興櫃。80 欄版面與 dd_tw_80col 相同。只餵
    # build_tw_wide_eps.py -> docs/dd-screener/tw-wide/latest.json（morning-briefing 查表用），
    # 不進席位／stages／FunnelRank／dd-screener 台股頁。
    "tw_wide": {
        "watchlist_tab": "dd_tw_wide",
        "url": "https://app.koyfin.com/myw/3f08da00-3648-4d1e-8864-ece367ccef8c",
        "xlsx_family": "DD_tw_wide_EPS_estimates_",
        # dd_numbers_extra._eps_snapshot_files 跳過這個家族：DD 共識 EPS 的查找順序維持不變。
        "briefing_only": True,
        "universe_note": (
            "dd_tw_wide watchlist (早報用寬名單：市值前 500 大有預估，含金融；"
            "不進席位／stages／FunnelRank)"
        ),
    },
    # 2026-12-18 美股寬名單：早報創高母體 918 檔（S&P 500＋400＋Nasdaq-100）扣掉已在
    # dd_screener／dd_smallcap／dd_largecap 的名字（12-18 靜態成員 559 檔）。從 dd_screener 複製，
    # 80 欄版面相同。只餵 build_us_wide_eps.py -> docs/dd-screener/us-wide/latest.json
    # （個股基本面層與早報功課頁用），不進席位／stages／FunnelRank／dd-screener 頁。
    # 2026-12-29 持有人同意，手動加 LSCC、RIVN、LKNCY：有個股儀表板頁面、但不在任何 Koyfin 名單。
    "us_wide": {
        "watchlist_tab": "dd_us_wide",
        "url": "https://app.koyfin.com/myw/59b36cd8-c3a8-4fb4-af11-892bdb87ecfe",
        "xlsx_family": "DD_us_wide_EPS_estimates_",
        "briefing_only": True,
        "universe_note": (
            "dd_us_wide watchlist (美股寬名單：早報創高母體扣掉 dd_screener／smallcap／largecap；"
            "不進席位／stages／FunnelRank)"
        ),
    },
}

FAMILY_ORDER = ["screener", "smallcap", "largecap", "tw", "tw_wide", "us_wide"]

# 抓取或建置失敗時只印警告、不擋其他家族與推送（koyfin_scrape.py／koyfin_refresh_all.py 讀這個）。
NON_BLOCKING_FAMILIES = ("tw_wide", "us_wide")


def raw_txt_name(family_key: str, date_str: str) -> str:
    """e.g. ("largecap", "20260918") -> "koyfin_largecap_raw_20260918.txt" —
    matches the pre-existing manual-run convention exactly (see module
    docstring)."""
    return "koyfin_{0}_raw_{1}.txt".format(family_key, date_str)


def fingerprint_sidecar_name(family_key: str, date_str: str) -> str:
    return "koyfin_{0}_raw_{1}.fingerprint.json".format(family_key, date_str)
