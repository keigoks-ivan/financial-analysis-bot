"""今天的新警訊：只列今天才發生的壞消息，合成白話一行一類。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
import new_warnings as nw  # noqa: E402

D = "2026-12-10"


def _sig(key, fact, state="new", first=D, esc=()):
    return {"key": key, "fact": fact, "state": state, "first_seen": first, "escalations": list(esc), "label": key}


def _drop(key, pct, **kw):
    return _sig(key, f"X 單日跌幅 ▼ {pct}%，為一年日波動的 2.50 倍標準差", **kw)


def _build(*sigs, composites=()):
    return nw.build({"as_of": D, "signals": list(sigs), "composites": list(composites)})


def test_quiet_day_says_none():
    r = _build()
    assert r["count"] == 0 and r["items"] == [] and r["headline"] == "12/10 收盤，沒有新警訊"


def test_missing_data_returns_none():
    assert nw.build(None) is None and nw.build({"as_of": D}) is None


def test_drops_merge_into_one_line_sorted_by_size():
    r = _build(_drop("monitor:indices:sp500:down", 2.91), _drop("monitor:indices:ndx:down", 3.25))
    assert r["count"] == 1
    assert r["items"][0] == {"title": "美股大盤大跌", "text": "那斯達克 100 跌 3.2%、標普 500 跌 2.9%。"}


def test_rises_are_not_warnings():
    assert _build(_sig("monitor:indices:sp500:up", "S&P 500 單日漲幅 ▲ 3.19%，為一年日波動的 3.26 倍標準差"))["count"] == 0


def test_lingering_level_is_not_repeated_but_worsening_is():
    fact = "HY OAS 高收益利差 現值 3.89% 進入一年歷史高位前 0.4%（分位 99.6）"
    old = dict(state="active", first="2026-10-19")
    assert _build(_sig("monitor:credit:hy_oas", fact, **old))["count"] == 0
    assert _build(_sig("monitor:credit:hy_oas", fact, esc=[{"date": D, "type": "sustained"}], **old))["count"] == 0
    r = _build(_sig("monitor:credit:hy_oas", fact, esc=[{"date": D, "type": "sev_jump"}], **old))
    assert r["count"] == 1 and "多 3.9 個百分點" in r["items"][0]["text"]


def test_second_big_drop_in_a_row_is_listed_and_cooling_is_not():
    assert _build(_drop("monitor:indices:twii:down", 5.07, state="active", first="2026-12-09"))["count"] == 1
    assert _build(_drop("monitor:indices:twii:down", 5.07, state="cooling", first="2026-12-09"))["count"] == 0


def test_unadjusted_split_is_dropped():
    assert _build(_drop("monitor:factors:mtum:down", 76.26))["count"] == 0


def test_composite_only_on_the_day_it_fires():
    c = {"id": "R2", "fired": True, "fired_since": D, "sev": "yellow",
         "members": [{"desc": "VVIX 波動的波動 z ≥2（恐慌指數本身晃得很兇）", "met": True}]}
    assert _build(composites=[c])["items"][0]["text"] == "害怕的程度忽高忽低。"
    assert _build(composites=[dict(c, fired_since="2026-12-04")])["count"] == 0
    assert _build(composites=[dict(c, id="R6")])["count"] == 0        # 過熱面不算


def test_no_jargon_in_output():
    r = _build(_sig("monitor:vol:vix:up", "VIX 單日漲幅 ▲ 26.53%，為一年日波動的 2.79 倍標準差"),
               _sig("monitor:liquidity:nfci", "NFCI 金融條件 現值 -0.422 進入一年歷史高位前 0.0%（分位 100.0）"),
               _drop("monitor:credit:hyg:down", 0.51), _drop("monitor:sectors:xle:down", 4.81))
    body = "".join(i["title"] + i["text"] for i in r["items"])
    for w in ("標準差", "分位", "OAS", "σ", "複合", "XLE", "NFCI", "▲", "▼"):
        assert w not in body, w
    assert r["count"] == 4
