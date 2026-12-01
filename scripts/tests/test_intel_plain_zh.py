"""Unit tests for scripts/intel/plain_zh.py display translators."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "intel"))

from plain_zh import (  # noqa: E402
    dedup_calendar_entries,
    plain_alert_breakdown,
    plain_calendar_label,
    plain_composite_row,
    plain_cot_dir,
    plain_cot_market,
    plain_data_card_text,
    plain_kill_metric,
    plain_kill_unit,
    plain_signal_msg,
    plain_signal_name,
    plain_theme_name,
    plain_tier_label,
)


def test_plain_theme_name():
    assert plain_theme_name("DollarCycle") == "美元週期"
    assert plain_theme_name("GlobalLiquidity") == "全球流動性"
    assert plain_theme_name("USEconomy") == "美國經濟"
    assert plain_theme_name("Leading Edge Node") == "先進製程節點"
    assert plain_theme_name("Leading-Edge Node") == "先進製程節點"
    assert plain_theme_name("HBM Supercycle") == "HBM 高頻寬記憶體循環"
    assert plain_theme_name("Aerospace Specialty Metals") == "航太特種金屬"
    assert plain_theme_name("AerospaceMetals") == "航太特種金屬"
    assert plain_theme_name("Wafer Fab Equipment Five-Oligopoly") == "晶圓廠設備五大寡占"


def test_plain_signal_name():
    assert plain_signal_name("DollarCycle 否證指標") == "美元週期報告警戒線"
    assert plain_signal_name("GlobalLiquidity 否證指標") == "全球流動性報告警戒線"
    assert plain_signal_name("USEconomy 否證指標") == "美國經濟報告警戒線"
    assert plain_signal_name("fear_greed") == "市場恐懼與貪婪指數"
    assert plain_signal_name("USD/TWD") == "美元兌台幣"
    assert plain_signal_name("EUR/USD") == "歐元兌美元"
    assert plain_signal_name("USD/JPY") == "美元兌日圓"
    assert plain_signal_name("IG OAS 投資級利差") == "投資級企業債利差"
    assert plain_signal_name("STLFSI 金融壓力指數") == "聯準銀行金融壓力指數"
    assert plain_signal_name("SPHB/SPLV 高低波比") == "高波動股與低波動股比值"
    assert plain_signal_name("SPCX 財測落差") == "SPCX 市場獲利預估落差"
    assert plain_signal_name("EUR (Euro FX) 投機部位") == "歐元期貨大額持倉"
    assert plain_signal_name("主題擁擠：Leading Edge Node") == "資金擁擠：先進製程節點"


def test_plain_signal_msg():
    assert (
        plain_signal_msg("S&P 500 單日漲幅 ▲ 4.73%，為一年日波動的 5.21 倍標準差", "S&P 500")
        == "單日大漲 4.73%（波動達近一年平均的 5.21 倍）"
    )
    assert (
        plain_signal_msg("台灣加權 單日跌幅 ▼ 6.23%，為一年日波動的 3.38 倍標準差", "台灣加權")
        == "單日大跌 6.23%（波動達近一年平均的 3.38 倍）"
    )
    assert (
        plain_signal_msg("IG OAS 投資級利差 現值 0.98% 進入一年歷史高位前 0.0%（分位 100.0）")
        == "目前 0.98%，創近一年最高點"
    )
    assert (
        plain_signal_msg("HY OAS 高收益利差 現值 3.72% 進入一年歷史高位前 0.4%（分位 99.6）")
        == "目前 3.72%，位在近一年前 0.4% 高檔"
    )
    assert (
        plain_signal_msg("5Y 通膨預期 現值 2.11% 落到一年歷史低位後 0%（低分位警示）")
        == "目前 2.11%，創近一年最低點"
    )
    assert (
        plain_signal_msg("XLY/XLP 消費風險偏好 現值 1.2617 落到一年歷史低位後 1%（低分位警示）")
        == "目前 1.2617，位在近一年後 1% 低檔"
    )
    kill_out = plain_signal_msg(
        "DollarCycle｜DXY 技術位置＋COT 已越線：現值 103.8 vs 閾值 >= 102 DXY 指數"
        "（源 MACRO_DollarCycle_20260710）。建議以產業論點冷讀複審該 thesis"
    )
    assert "冷讀複審" not in kill_out
    assert "MACRO_" not in kill_out
    assert "103.8" in kill_out and ">= 102" in kill_out

    assert (
        plain_signal_msg("SKEW 一年分位三點路徑 36.9→87.3→19.4，先升後回落（峰頂翻折），兩腿皆 ≥30 分位點")
        == "由高點明顯反轉回落（近一年排序由 87.3% 降至 19.4%）"
    )
    assert (
        plain_signal_msg("USD/JPY 一年分位三點路徑 83.7→30.6→60.7，先落後回升（谷底翻折），兩腿皆 ≥30 分位點")
        == "由低點明顯反彈回升（近一年排序由 30.6% 升至 60.7%）"
    )
    assert (
        plain_signal_msg("成熟股 EFA 象限 領先→落後（RS-M 跌破 100，已確認）")
        == "走勢由強轉弱（動能跌破強弱分界）"
    )
    assert (
        plain_signal_msg("CDNS FY2026E 共識 EPS 較 DD 基準漂移 -42.4%（紅旗門檻 −15%）")
        == "FY2026E 市場預估獲利較本站基準變動 -42.4%（警戒線 −15%）"
    )
    assert (
        plain_signal_msg("CNN Fear & Greed 進入極端恐懼區：10")
        == "CNN 恐懼與貪婪指數落入「極端恐懼」區間（10 分）"
    )
    cot_out = plain_signal_msg("EUR (Euro FX) COT net short、5 年分位 1.2（偏空極端；淨 -16.48% OI）")
    assert "淨空頭" in cot_out and "net short" not in cot_out
    sec_out = plain_signal_msg("XBI 生技 單日 +3.1σ，同日 S&P 500 -0.6σ——漲勢集中於單一產業")
    assert "——" not in sec_out and "+3.1" in sec_out


def test_plain_composite_row():
    for rid in ("R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8", "R9"):
        name, desc = plain_composite_row(rid, "raw", "raw desc")
        assert name and desc
        assert "…" not in desc
        assert "波動的波動" not in desc
        assert "邊際趨緊" not in desc
        assert "窄基礎領導" not in desc
        assert "——" not in desc


def test_plain_cot_and_tier_and_breakdown():
    assert plain_cot_market("EUR (Euro FX)") == "歐元期貨"
    assert plain_cot_market("WTI Crude") == "西德州原油期貨"
    assert plain_cot_dir("net short") == "淨空頭"
    assert plain_cot_dir("net long") == "淨多頭"
    assert plain_tier_label("T1") == "官方核心"
    assert plain_tier_label("T2") == "主流媒體"
    assert plain_tier_label("T3") == "延伸來源"
    assert plain_kill_metric("DXY 技術位置＋COT") == "美元指數與期貨大額部位"
    assert plain_kill_unit("%（=350bp）") == "%"
    assert (
        plain_alert_breakdown("1 組複合規則只差一個條件就成立")
        == "1 組多重警戒條件只差 1 項就成立"
    )


def test_plain_calendar_and_dedup():
    assert plain_calendar_label("CRM 財報（估 EPS 3.4466）") == "CRM 財報（預估每股盈餘 3.45 美元）"
    assert plain_calendar_label("CRDO 下一次財報（yfinance 預估）") == "CRDO 市場預估財報日"
    assert (
        plain_calendar_label("DELL Q3 FY27財報（ISG OM連2季>12%確認窗口）")
        == "DELL Q3 FY27財報（資料中心事業營業利益率連 2 季能否守穩 12%）"
    )
    entries = [
        {"text": "CRM Q3 FY2027財報（cRPO/有機成長/Agentforce ARR續驗）", "hi": False},
        {"text": "CRM：Q3 FY2027財報（cRPO/有機成長/Agentforce ARR續驗）", "hi": True},
        {"text": "CRWD 下一次財報（yfinance 預估）", "hi": False},
        {"text": "CRWD：下一次財報（yfinance 預估）", "hi": False},
        {"text": "CRWD Q3 FY27財報", "hi": True},
    ]
    deduped = dedup_calendar_entries(entries)
    texts = [d["text"] for d in deduped]
    assert len(texts) == 2
    assert any("CRM" in t for t in texts)
    assert any("CRWD Q3 FY27財報" in t for t in texts)
    assert all("yfinance" not in t for t in texts)


def test_plain_data_card_text():
    assert (
        plain_data_card_text("kill metric 已突破：USEconomy — HY OAS 信用利差")
        == "警戒線已觸發：美國經濟（高收益企業債利差）"
    )
    assert (
        plain_data_card_text("XBI 生技 單日漲幅 ▲ 6.56%，為一年日波動的 3.33 倍標準差")
        == "美股生技類股（XBI） 單日大漲 6.56%（波動達近一年平均的 3.33 倍）"
    )
    assert (
        plain_data_card_text("IG OAS 投資級利差 現值 0.98% 進入一年歷史高位前 0.0%（分位 100.0）")
        == "投資級企業債利差 目前 0.98%，創近一年最高點"
    )
