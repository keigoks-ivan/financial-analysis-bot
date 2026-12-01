#!/usr/bin/env python3
"""scripts/intel/plain_zh.py — /intel/ 顯示層白話翻譯器（純函式、決定性）。

所有函式僅用於 HTML 渲染層，絕不改寫底層 JSON 或影響 build_detective.py /
build_monitor.py 的解析邏輯與既有測試。遵循 zh-analyst-prose 規範：
白話直述、不用比喻、不用「——」串句、中文與數字間加半形空格、保留原始數字。
"""
from __future__ import annotations

import re

# ------------------------------------------------------------------ 1. 主題名

THEME_NAME_ZH: dict[str, str] = {
    # 總經報告 slugs
    "DollarCycle": "美元週期",
    "GlobalLiquidity": "全球流動性",
    "USEconomy": "美國經濟",
    "USFiscalDeficit": "美國財政赤字",
    "AICapexMacro": "AI 資本支出",
    "YenCarry": "日圓套利交易",
    "CreditCycle": "信用週期",
    "LongEndYields": "長天期公債殖利率",
    "ChinaEconomy": "中國經濟",
    "TaiwanEconomy": "台灣經濟",
    # 產業／擁擠／輪動英文與雙語 slugs
    "Leading Edge Node": "先進製程節點",
    "Leading-Edge Node": "先進製程節點",
    "HBM Supercycle": "HBM 高頻寬記憶體循環",
    "HBM 超級循環": "HBM 高頻寬記憶體循環",
    "Aerospace Specialty Metals": "航太特種金屬",
    "AerospaceMetals": "航太特種金屬",
    "Wafer Fab Equipment Five-Oligopoly": "晶圓廠設備五大寡占",
    "晶圓廠設備（WFE）與測試設備": "晶圓廠與測試設備",
    "核融合商業化（Fusion Commercialization）": "核融合商業化",
    "Hybrid Bonding / SoIC 混合鍵合與 3D 堆疊": "混合鍵合與 3D 堆疊（SoIC）",
    "Hybrid Bonding / SoIC": "混合鍵合與 3D 堆疊（SoIC）",
    "AI Data Center": "AI 資料中心",
    "GLP-1 Restaurant Impact": "減重藥對餐飲業衝擊",
    "Edge AI / On-Device Inference": "邊緣 AI 與裝置端推論",
    "AINetworking": "AI 高速網路",
    "AI Networking": "AI 高速網路",
    "後段組裝與封裝設備（Back-End Assembly & Packaging Equipment）": "後段組裝與封裝設備",
    "Data Center Liquid Cooling": "資料中心液冷散熱",
    "GLP-1 vs Packaged Food": "減重藥對包裝食品衝擊",
    "Nuclear Renaissance": "核電復興",
    "NuclearRenaissance": "核電復興",
    "Foundry Geography 全球擴產": "晶圓代工全球擴產",
    "Foundry Geography": "晶圓代工全球擴產",
    "Data Center REIT Duopoly": "資料中心不動產雙寡頭",
    "DataCenterREITDuopoly": "資料中心不動產雙寡頭",
    "AdvancedPackaging": "先進封裝",
    "Advanced Packaging": "先進封裝",
    "GlassSubstrate": "玻璃基板",
    "CUDA / ROCm Moat": "AI 軟體生態（CUDA／ROCm）",
    "CUDA / ROCm Software Moat": "AI 軟體生態（CUDA／ROCm）",
    "AI Accelerator Demand": "AI 加速器需求",
    "AI Data Center Power Infrastructure": "AI 資料中心電力基建",
    "Beverage + Energy Drink Landscape": "飲料與能量飲市場",
    "Global Hotel Chains": "全球連鎖飯店",
    "AI Inference Economics": "AI 推論經濟學",
    "TokenEconomics": "AI 推論與 Token 經濟學",
    "Token 經濟學 / AI 推論商業化": "AI 推論與 Token 經濟學",
    "Hyperscaler 雲端三巨頭 — AWS / Azure / GCP": "雲端三巨頭（AWS／Azure／GCP）",
    "HyperscalerCloudBigThree": "雲端三巨頭（AWS／Azure／GCP）",
    "Athletic Footwear Sub-Segments": "運動鞋細分市場",
    "Fast Casual Bifurcation": "快速休閒餐飲分化",
    "Co-brand Credit Card Ecosystem (Master)": "聯名信用卡生態系",
    "Memory Supercycle Master DRAM + NAND": "記憶體大循環（DRAM 與 NAND）",
    "Defense Modernization Master（全球國防現代化母題）": "全球國防現代化",
    "Humanoid Industrial Robotics": "人形與工業機器人",
    "Card Network Duopoly (Visa / Mastercard)": "信用卡組織雙寡頭（Visa／Mastercard）",
    "GLP-1 跨域擴散母題（Cross-Domain Master）": "減重藥跨域影響",
    "US Restaurant Chains": "美國連鎖餐飲",
    "AI Storage SSD NVMe": "AI 高速儲存（SSD／NVMe）",
    "AIStorage": "AI 高速儲存（SSD／NVMe）",
    "Beef Supercycle Value Chain": "美國牛肉供應鏈循環",
    "Athleisure Private Entrants & Dupe Ecosystem": "運動休閒品牌與平替生態",
    "氫能 / 燃料電池（Hydrogen / Fuel Cell）": "氫能與燃料電池",
    "Industrial Automation": "工業自動化",
    "Quantum Computing": "量子運算",
    "AI 跨領域衝擊（Master）": "AI 跨領域衝擊",
    "LATAM E-commerce Ecosystem": "拉美電商生態系",
    "Space Economy": "太空經濟",
    "Publishers / 媒體結構性重置": "出版與媒體業轉型",
    "Cruise & Luxury Travel": "郵輪與高端旅遊",
    "Discount Retail K-shape — Off-Price + Dollar Store 雙模型": "折扣零售分流（暢貨中心與一元商店）",
    "OTA & AI Travel Distribution": "線上旅遊與 AI 訂房通路",
    "Baby Boomer Travel Supercycle (Master)": "嬰兒潮世代旅遊循環",
    "Casual Dining Turnaround": "休閒餐飲轉機",
    "AICybersecurityDoubleEdge": "AI 與資安雙向影響",
    "AI × 資安雙刃": "AI 與資安雙向影響",
    "Great Wealth Transfer 25-year (Master)": "25 年世代財富轉移",
    "Stablecoin + Payment Infrastructure": "穩定幣與支付基建",
    "Heavy Machinery & Mining": "重型機械與礦業設備",
    "HeavyMachineryMining": "重型機械與礦業設備",
    "Global E-commerce Consolidation": "全球電商整併",
    "Apparel & Footwear": "服飾與鞋類",
    "AI EDA + IP": "AI 晶片設計工具與矽智財（EDA／IP）",
    "AIEDAIP": "AI 晶片設計工具與矽智財（EDA／IP）",
    "Robotaxi / 自動駕駛 vertical AI": "自駕計程車與自動駕駛 AI",
    "Global Bank ROE Structure": "全球銀行獲利結構",
    "CopperSupercycle": "銅礦長期循環（AI、電網與電動車）",
    "Copper Supercycle (AI + Grid + EV)": "銅礦長期循環（AI、電網與電動車）",
    "Apparel Channel Power Reversion": "服飾通路議價權重組",
}


def plain_theme_name(theme: str) -> str:
    t = (theme or "").strip()
    if not t:
        return ""
    return THEME_NAME_ZH.get(t, t)


# ------------------------------------------------------------------ 2. COT 期貨

COT_MARKET_ZH: dict[str, str] = {
    "S&P 500 E-mini": "標普 500 期貨",
    "S&P 500": "標普 500 期貨",
    "Nasdaq-100 E-mini": "那斯達克 100 期貨",
    "Nasdaq-100": "那斯達克 100 期貨",
    "Russell 2000 E-mini": "羅素 2000 期貨",
    "VIX futures": "VIX 恐慌指數期貨",
    "VIX 期貨": "VIX 恐慌指數期貨",
    "US Treasury 2Y": "美國 2 年期公債期貨",
    "美國 2Y 公債": "美國 2 年期公債期貨",
    "US Treasury 5Y": "美國 5 年期公債期貨",
    "美國 5Y 公債": "美國 5 年期公債期貨",
    "US Treasury 10Y": "美國 10 年期公債期貨",
    "美國 10Y 公債": "美國 10 年期公債期貨",
    "US Treasury Bonds (30Y)": "美國 30 年期公債期貨",
    "美國 30Y 公債": "美國 30 年期公債期貨",
    "US Dollar Index (DX)": "美元指數期貨",
    "美元指數 DX": "美元指數期貨",
    "EUR (Euro FX)": "歐元期貨",
    "JPY (Japanese Yen)": "日圓期貨",
    "日圓 JPY": "日圓期貨",
    "Gold": "黃金期貨",
    "黃金 Gold": "黃金期貨",
    "Silver": "白銀期貨",
    "白銀 Silver": "白銀期貨",
    "Copper": "銅期貨",
    "銅 Copper": "銅期貨",
    "WTI Crude": "西德州原油期貨",
    "WTI 原油": "西德州原油期貨",
}

COT_DIR_ZH: dict[str, str] = {
    "net short": "淨空頭",
    "net long": "淨多頭",
    "淨空": "淨空頭",
    "淨多": "淨多頭",
}


def plain_cot_market(name: str) -> str:
    n = (name or "").strip()
    return COT_MARKET_ZH.get(n, n)


def plain_cot_dir(direction: str) -> str:
    d = (direction or "").strip()
    return COT_DIR_ZH.get(d.lower(), COT_DIR_ZH.get(d, d))


# ------------------------------------------------------------------ 3. 訊號名稱

SIGNAL_NAME_ZH: dict[str, str] = {
    "fear_greed": "市場恐懼與貪婪指數",
    "USD/TWD": "美元兌台幣",
    "EUR/USD": "歐元兌美元",
    "USD/JPY": "美元兌日圓",
    "USD/CNY": "美元兌人民幣",
    "AUD/USD": "澳幣兌美元",
    "IG OAS 投資級利差": "投資級企業債利差",
    "HY OAS 高收益利差": "高收益債利差",
    "HY OAS": "高收益債利差",
    "CCC OAS 最低評級利差": "最低評級企業債利差",
    "STLFSI 金融壓力指數": "聯準銀行金融壓力指數",
    "NFCI 金融條件": "芝加哥聯準銀行金融條件指數",
    "SPHB/SPLV 高低波比": "高波動股與低波動股比值",
    "VTV/VUG 價值成長比": "價值股與成長股比值",
    "RSP/SPY 等權比": "標普等權重與市值權重比值",
    "SOX/NDX 半導體比": "半導體與那斯達克比值",
    "XLY/XLP 消費風險偏好": "非必需消費與必需消費比值",
    "HYG/LQD 信用比": "高收益債與投資級債比值",
    "ITB/SPY 住宅營建比": "住宅營建股與大盤比值",
    "VIX9D/VIX 期限比": "短期與標準恐慌指數比值",
    "VIX": "美股恐慌指數（VIX）",
    "VIX9D": "9 日短期恐慌指數（VIX9D）",
    "VVIX": "恐慌指數波動率（VVIX）",
    "SKEW": "選擇權尾端風險指數（SKEW）",
    "10Y 期限溢價（Kim–Wright）": "美國 10 年期公債期限溢價",
    "10Y−3M 利差": "美債 10 年減 3 個月殖利率差",
    "5Y 通膨預期": "美國 5 年期通膨預期",
    "Brent 原油": "布蘭特原油",
    "Ethereum": "以太幣",
    "Bitcoin": "比特幣",
    "TLT 長債 ETF": "美國長天期公債 ETF（TLT）",
    "EMB 新興美元債": "新興市場美元債（EMB）",
    "VT 全球股票": "全球股市（VT）",
    "EEM 新興市場": "新興市場股市（EEM）",
    "FNGS 大型科技": "美國大型科技股（FNGS）",
    "XLK 科技": "美股科技類股（XLK）",
    "XBI 生技": "美股生技類股（XBI）",
    "XLC 通訊": "美股通訊服務（XLC）",
    "XLI 工業": "美股工業類股（XLI）",
    "XLY 非必需消費": "美股非必需消費（XLY）",
    "XLP 必需消費": "美股必需消費（XLP）",
    "XLB 材料": "美股原物料類股（XLB）",
    "XLV 醫療": "美股醫療保健（XLV）",
    "XLE 能源": "美股能源類股（XLE）",
    "XLF 金融": "美股金融類股（XLF）",
    "ARKK 投機偏好": "創新成長股（ARKK）",
    "MTUM 動能": "美股動能因子（MTUM）",
    "EM Equities 動能": "新興市場股市動能",
    "Developed ex-US 動能": "美國以外成熟股市動能",
    "Gold 動能": "黃金動能",
    "Silver 動能": "白銀動能",
    "Nasdaq 100 動能": "那斯達克 100 動能",
    "S&P 500 動能": "標普 500 動能",
    "High Yield 動能": "高收益債動能",
    "美元 UUP 動能": "美元指數動能",
    "黃金 GLD 動能": "黃金動能",
    "成熟股 EFA 動能": "美國以外成熟股市動能",
}


def plain_signal_name(name: str) -> str:
    n = (name or "").strip()
    if not n:
        return ""
    if n in SIGNAL_NAME_ZH:
        return SIGNAL_NAME_ZH[n]
    if n.endswith(" 否證指標"):
        theme = n[: -len(" 否證指標")].strip()
        return f"{plain_theme_name(theme)}報告警戒線"
    if n.endswith(" 財測落差"):
        ticker = n[: -len(" 財測落差")].strip()
        return f"{ticker} 市場獲利預估落差"
    if n.endswith(" 投機部位"):
        mkt = n[: -len(" 投機部位")].strip()
        return f"{plain_cot_market(mkt)}大額持倉"
    if n.startswith("主題擁擠："):
        theme = n[len("主題擁擠：") :].strip()
        return f"資金擁擠：{plain_theme_name(theme)}"
    return n


# ------------------------------------------------------------------ 4. 警戒指標名

KILL_METRIC_ZH: dict[str, str] = {
    "DXY 技術位置＋COT": "美元指數與期貨大額部位",
    "DXY／美元 COT": "美元指數與期貨大額部位",
    "HY OAS 信用利差": "高收益企業債利差",
    "USD/CNY 與外儲": "美元兌人民幣匯率與外匯存底",
    "核心 PCE 年增": "美國核心個人消費支出物價年增率",
    "10Y breakeven 通膨預期": "美國 10 年期市場通膨預期",
    "10Y/30Y 殖利率": "美國 10 年與 30 年期公債殖利率",
}

KILL_UNIT_ZH: dict[str, str] = {
    "DXY 指數": "點",
    "%（=350bp）": "%",
    "% YoY": "%",
    "USD/CNY": "元",
}


def plain_kill_metric(metric: str) -> str:
    m = (metric or "").strip()
    return KILL_METRIC_ZH.get(m, m)


def plain_kill_unit(unit: str) -> str:
    u = (unit or "").strip()
    return KILL_UNIT_ZH.get(u, u)


# ------------------------------------------------------------------ 5. 訊號內文

_RE_DAILY_MOVE = re.compile(
    r"單日(漲幅|跌幅)\s*[▲▼]?\s*([\d.]+%)，為一年日波動的\s*([\d.]+)\s*倍標準差"
)
_RE_HIGH_PCT = re.compile(
    r"現值\s*([^\s]+)\s*進入一年歷史高位前\s*([\d.]+)%(?:（分位\s*[\d.]+）)?"
)
_RE_LOW_PCT = re.compile(
    r"現值\s*([^\s]+)\s*落到一年歷史低位後\s*([\d.]+)%(?:（低分位警示）)?"
)
_RE_KILL_LINE = re.compile(
    r"(?:([A-Za-z0-9_]+)｜)?(.+?)\s*已越線：現值\s*([^\s]+)\s*vs\s*閾值\s*([<>]=?)\s*([^（。]+)(?:（[^）]*）)*"
)
_RE_REVERSAL_PEAK = re.compile(
    r"一年分位三點路徑\s*([\d.]+)→([\d.]+)→([\d.]+)，先升後回落（峰頂翻折），兩腿皆\s*≥30\s*分位點"
)
_RE_REVERSAL_TROUGH = re.compile(
    r"一年分位三點路徑\s*([\d.]+)→([\d.]+)→([\d.]+)，先(?:降|落)後(?:反彈|回升)（谷底翻折），兩腿皆\s*≥30\s*分位點"
)
_RE_QUADRANT = re.compile(
    r"象限\s*([^→\s]+)→([^（\s]+)（RS-M\s*(跌破|升破)\s*100，已確認）"
)
_RE_EPS_DRIFT = re.compile(
    r"(?:[A-Za-z0-9.\-_]+\s+)?(FY\d{2,4}E)\s*共識\s*EPS\s*較\s*DD\s*基準漂移\s*([+-−]?[\d.]+%)（紅旗門檻\s*([^）]+)）"
)
_RE_FEAR_GREED = re.compile(
    r"CNN Fear & Greed 進入(極端恐懼|恐懼|中性|貪婪|極端貪婪)區：(\d+)"
)
_RE_COT_CROWD = re.compile(
    r"COT\s*(net short|net long)、5\s*年分位\s*([\d.]+)（(偏空極端|偏多極端)；淨\s*([^）]+?)\s*OI）"
)
_RE_MOM_CROWD = re.compile(
    r"動能分位\s*([\d.]+)、偏離分位\s*([\d.]+)"
)
_RE_THEME_CROWD = re.compile(
    r"擁擠分\s*([\d.]+)（五維綜合，排名第\s*(\d+)）"
)
_RE_SECTOR_CONC = re.compile(
    r"單日\s*([+-][\d.]+)σ，同日\s*S&P 500\s*([+-][\d.]+)σ——(漲勢|跌勢)集中於單一產業"
)
_RE_VIX_TERM = re.compile(
    r"VIX 短天期比長天期貴中：VIX9D/VIX\s*=\s*([\d.]+)\s*>\s*1"
)
_RE_STREAK = re.compile(r"連續\s*(\d+)\s*日(上漲|下跌)")
_RE_RAW_SOURCE = re.compile(r"（源\s*MACRO_[^）]+）")

_QUAD_TRANS_ZH = {
    ("領先", "落後"): "走勢由強轉弱",
    ("領先", "轉弱"): "強勢動能放緩",
    ("轉弱", "領先"): "走勢由弱轉強",
    ("改善", "落後"): "反彈轉弱",
    ("改善", "領先"): "走勢轉為領先",
    ("落後", "改善"): "跌勢出現止穩",
    ("轉弱", "落後"): "走勢持續轉弱",
}


def _strip_redundant_prefix(msg: str, raw_label: str) -> str:
    if raw_label and msg.startswith(raw_label):
        rest = msg[len(raw_label) :].lstrip(" ：:｜")
        if rest:
            return rest
    return msg


def plain_signal_msg(msg: str, raw_label: str = "") -> str:
    text = (msg or "").strip()
    if not text:
        return ""

    # 1. 單日大幅漲跌
    m = _RE_DAILY_MOVE.search(text)
    if m:
        verb = "大漲" if m.group(1) == "漲幅" else "大跌"
        return f"單日{verb} {m.group(2)}（波動達近一年平均的 {m.group(3)} 倍）"

    # 2. 一年歷史高位
    m = _RE_HIGH_PCT.search(text)
    if m:
        val, pct = m.group(1), m.group(2)
        if float(pct) == 0.0:
            return f"目前 {val}，創近一年最高點"
        return f"目前 {val}，位在近一年前 {pct}% 高檔"

    # 3. 一年歷史低位
    m = _RE_LOW_PCT.search(text)
    if m:
        val, pct = m.group(1), m.group(2)
        if float(pct) == 0.0:
            return f"目前 {val}，創近一年最低點"
        return f"目前 {val}，位在近一年後 {pct}% 低檔"

    # 4. 推翻假設警戒線（kill metric）
    m = _RE_KILL_LINE.search(text)
    if m:
        metric = plain_kill_metric(m.group(2).strip())
        val = m.group(3).strip()
        op = m.group(4).strip()
        thresh = m.group(5).strip()
        for old_u, new_u in KILL_UNIT_ZH.items():
            thresh = thresh.replace(old_u, new_u).strip()
        return f"已觸發警戒線（{metric}）：目前 {val}（門檻 {op} {thresh}），原報告假設需重新檢視"

    # 5. 三點反轉（峰頂／谷底）
    m = _RE_REVERSAL_PEAK.search(text)
    if m:
        return f"由高點明顯反轉回落（近一年排序由 {m.group(2)}% 降至 {m.group(3)}%）"
    m = _RE_REVERSAL_TROUGH.search(text)
    if m:
        return f"由低點明顯反彈回升（近一年排序由 {m.group(2)}% 升至 {m.group(3)}%）"

    # 6. 輪動象限轉換
    m = _RE_QUADRANT.search(text)
    if m:
        frm, to, dir_s = m.group(1), m.group(2), m.group(3)
        phrase = _QUAD_TRANS_ZH.get((frm, to), f"走勢由{frm}轉為{to}")
        return f"{phrase}（動能{dir_s}強弱分界）"

    # 7. EPS 預估落差
    m = _RE_EPS_DRIFT.search(text)
    if m:
        period, drift, thresh = m.group(1), m.group(2), m.group(3)
        return f"{period} 市場預估獲利較本站基準變動 {drift}（警戒線 {thresh}）"

    # 8. CNN 恐懼與貪婪
    m = _RE_FEAR_GREED.search(text)
    if m:
        return f"CNN 恐懼與貪婪指數落入「{m.group(1)}」區間（{m.group(2)} 分）"

    # 9. COT 部位極端
    m = _RE_COT_CROWD.search(text)
    if m:
        dir_zh = plain_cot_dir(m.group(1))
        pct, ext, oi = m.group(2), m.group(3), m.group(4)
        return f"大額期貨呈{dir_zh}，處近 5 年 {pct}% 分位（{ext}，淨持倉占未平倉量 {oi}）"

    # 10. 資產動能極端
    m = _RE_MOM_CROWD.search(text)
    if m:
        return f"價格動能處近一年 {m.group(1)}% 分位，偏離均線幅度處 {m.group(2)}% 分位"

    # 11. 主題擁擠分數
    m = _RE_THEME_CROWD.search(text)
    if m:
        return f"資金擁擠度 {m.group(1)} 分（追蹤主題第 {m.group(2)} 名）"

    # 12. 單一類股集中波動
    m = _RE_SECTOR_CONC.search(text)
    if m:
        return (
            f"單日波動 {m.group(1)} 倍標準值，明顯偏離大盤（標普 500 為 {m.group(2)} 倍），"
            f"{m.group(3)}集中於單一類股"
        )

    # 13. VIX 期限結構倒掛
    m = _RE_VIX_TERM.search(text)
    if m:
        return f"短期恐慌指標高於標準恐慌指標（比值 {m.group(1)}），市場急於為短期下跌買保險"

    # 14. 連續漲跌
    m = _RE_STREAK.search(text)
    if m:
        return f"已連續 {m.group(1)} 個交易日{m.group(2)}"

    # Fallback 清理
    cleaned = _strip_redundant_prefix(text, raw_label)
    cleaned = _RE_RAW_SOURCE.sub("", cleaned)
    cleaned = cleaned.replace("kill metric 已突破：", "警戒線已觸發：")
    cleaned = cleaned.replace("kill metric", "警戒線")
    cleaned = cleaned.replace("建議以產業論點冷讀複審該 thesis", "原報告假設需重新檢視")
    cleaned = cleaned.replace("冷讀複審該 thesis", "重新檢視原報告假設")
    cleaned = cleaned.replace("——", "，")
    return cleaned.strip(" 。")


_RE_DATA_KILL = re.compile(r"^kill metric\s*(已突破|接近門檻|已觸發)：\s*([A-Za-z0-9_]+)\s*[—\-–]\s*(.+)$")
_RE_DATA_MOVE = re.compile(
    r"^(.+?)\s+單日(漲幅|跌幅)\s*[▲▼]?\s*([\d.]+%)，為一年日波動的\s*([\d.]+)\s*倍標準差$"
)
_RE_DATA_HIGH = re.compile(
    r"^(.+?)\s+現值\s*([^\s]+)\s*進入一年歷史高位前\s*([\d.]+)%(?:（分位\s*[\d.]+）)?$"
)
_RE_DATA_LOW = re.compile(
    r"^(.+?)\s+現值\s*([^\s]+)\s*落到一年歷史低位後\s*([\d.]+)%(?:（低分位警示）)?$"
)


def plain_data_card_text(text: str) -> str:
    """data 卡（kind=='data'）的完整標題／摘要白話化（保留資產名）。"""
    t = (text or "").strip()
    if not t:
        return ""
    m = _RE_DATA_KILL.match(t)
    if m:
        st = "警戒線已觸發" if m.group(1) in ("已突破", "已觸發") else "逼近警戒線"
        theme_zh = plain_theme_name(m.group(2).strip())
        metric_zh = plain_kill_metric(m.group(3).strip())
        return f"{st}：{theme_zh}（{metric_zh}）"
    m = _RE_DATA_MOVE.match(t)
    if m:
        asset = plain_signal_name(m.group(1).strip())
        verb = "大漲" if m.group(2) == "漲幅" else "大跌"
        return f"{asset} 單日{verb} {m.group(3)}（波動達近一年平均的 {m.group(4)} 倍）"
    m = _RE_DATA_HIGH.match(t)
    if m:
        asset = plain_signal_name(m.group(1).strip())
        val, pct = m.group(2), m.group(3)
        if float(pct) == 0.0:
            return f"{asset} 目前 {val}，創近一年最高點"
        return f"{asset} 目前 {val}，位在近一年前 {pct}% 高檔"
    m = _RE_DATA_LOW.match(t)
    if m:
        asset = plain_signal_name(m.group(1).strip())
        val, pct = m.group(2), m.group(3)
        if float(pct) == 0.0:
            return f"{asset} 目前 {val}，創近一年最低點"
        return f"{asset} 目前 {val}，位在近一年後 {pct}% 低檔"
    return plain_signal_msg(t)


# ------------------------------------------------------------------ 6. 多重預警規則

COMPOSITE_PLAIN_ZH: dict[str, tuple[str, str]] = {
    "R1": (
        "指數創高但內部轉弱",
        "大盤處於近一年高檔，但高收益債相對投資級債轉弱，且多數成分股跑輸大盤，代表漲勢僅靠少數權值股支撐。",
    ),
    "R2": (
        "選擇權避險成本全面飆高",
        "短天期波動、尾端避險成本與波動率本身同時處於高檔，顯示市場願付高價買下跌保險（達 2 項亮黃燈，3 項全中亮紅燈）。",
    ),
    "R3": (
        "銀行體系資金同步收緊",
        "銀行準備金減少、美國財政部回補帳戶資金且隔夜拆款利率高於準備金利率，代表金融體系可用資金正在收縮。",
    ),
    "R4": (
        "低評級企業債出現壓力",
        "最低評級（CCC）企業債利差急升，但投資級債仍平穩，代表信用緊縮壓力已先從體質最弱的企業浮現。",
    ),
    "R5": (
        "避險資產同步走強",
        "黃金與美元同時上漲，且美國 10 年期實質殖利率走低，顯示資金正同步轉往避險資產。",
    ),
    "R6": (
        "熱門擁擠交易動能反轉",
        "市場部位已處近 5 年極端擁擠的資產，價格走勢同步轉弱，容易引發獲利了結與連鎖賣壓。",
    ),
    "R7": (
        "少數權值股獨撐大盤",
        "大盤指數仍在近一年高檔，但小型股、區域銀行與運輸股多數轉弱，市場上漲家數明顯收窄。",
    ),
    "R8": (
        "景氣末段與通膨黏性並存",
        "總經環境處於過熱或滯脹階段，同時銅金比轉弱且 5 年期通膨預期偏高，屬於成長放緩但通膨難降的格局。",
    ),
    "R9": (
        "市場情緒過度樂觀",
        "選擇權買權比例偏高、恐慌指數處於近一年極低檔，但尾端風險定價偏貴，反映市場對短期下跌缺乏防備。",
    ),
}


def plain_composite_row(rule_id: str, name: str, desc: str) -> tuple[str, str]:
    rid = (rule_id or "").strip()
    if rid in COMPOSITE_PLAIN_ZH:
        return COMPOSITE_PLAIN_ZH[rid]
    clean_desc = (desc or "").replace("——", "，").replace("；", "，").strip()
    return (name or rid), clean_desc


# ------------------------------------------------------------------ 7. 警戒度計分

_RE_DRV_NEAR = re.compile(r"(\d+)\s*組複合規則只差一個條件就成立")
_RE_DRV_RED = re.compile(r"(\d+)\s*組複合規則成立（紅）")
_RE_DRV_YELLOW = re.compile(r"(\d+)\s*組複合規則成立（黃）")
_RE_DRV_ESCALATED = re.compile(r"(\d+)\s*條訊號今天確認還在持續或加重")
_RE_DRV_SUSTAINED = re.compile(r"(\d+)\s*條紅燈已亮\s*(\d+)\s*天以上")


def plain_alert_breakdown(text: str) -> str:
    t = (text or "").strip()
    if not t:
        return ""
    t = _RE_DRV_NEAR.sub(r"\1 組多重警戒條件只差 1 項就成立", t)
    t = _RE_DRV_RED.sub(r"\1 組多重警戒條件成立（紅燈）", t)
    t = _RE_DRV_YELLOW.sub(r"\1 組多重警戒條件成立（黃燈）", t)
    t = _RE_DRV_ESCALATED.sub(r"\1 條異常訊號持續或加重", t)
    t = _RE_DRV_SUSTAINED.sub(r"\1 條紅燈已持續 \2 天以上", t)
    return t


# ------------------------------------------------------------------ 8. 來源層級

TIER_LABEL_ZH: dict[str, str] = {
    "T1": "官方核心",
    "T2": "主流媒體",
    "T3": "延伸來源",
    "T4": "社群傳聞",
}


def plain_tier_label(tier: str) -> str:
    t = (tier or "").strip().upper()
    return TIER_LABEL_ZH.get(t, tier or "")


# ------------------------------------------------------------------ 9. 行事曆清理與去重

_RE_YFINANCE = re.compile(r"[（(]\s*yfinance\s*預估\s*[）)]")
_RE_EST_EPS = re.compile(r"[（(]估\s*EPS\s*([+-]?\d+(?:\.\d+)?)[）)]")
_RE_CAL_NORM = re.compile(r"[\s：:（）()\-—·/＋+]+")
_RE_TICKER_PREFIX = re.compile(r"^([A-Z0-9.\-]{1,8})(?:[：:\s]+)")


def plain_calendar_label(text: str) -> str:
    t = (text or "").strip()
    if not t:
        return ""
    t = _RE_YFINANCE.sub("（市場預估財報日）", t)

    def _fmt_eps(m: re.Match) -> str:
        try:
            v = float(m.group(1))
            return f"（預估每股盈餘 {v:.2f} 美元）"
        except ValueError:
            return f"（預估每股盈餘 {m.group(1)} 美元）"

    t = _RE_EST_EPS.sub(_fmt_eps, t)
    t = t.replace("下一次財報（市場預估財報日）", "市場預估財報日")
    t = t.replace("ISG OM連2季>12%確認窗口", "資料中心事業營業利益率連 2 季能否守穩 12%")
    t = t.replace("cRPO/有機成長/Agentforce ARR續驗", "檢視待履約訂單、本業成長與 AI 代理年化收入")
    t = t.replace("UBS Global Technology and AI Conference 爐邊談話", "瑞銀全球科技與 AI 大會爐邊談話")
    t = t.replace("（內容本次事實表未涵蓋）", "")
    t = t.replace("——", "，")
    return t.strip()


def _cal_norm_key(text: str) -> str:
    return _RE_CAL_NORM.sub("", text).lower()


def _cal_ticker(text: str) -> str:
    m = _RE_TICKER_PREFIX.match(text.strip())
    return m.group(1).upper() if m else ""


def dedup_calendar_entries(entries: list[dict]) -> list[dict]:
    """同日行事曆去重：
    1. 去除僅差冒號／空格的重複項（如 `CRM Q3...` 與 `CRM：Q3...`），保留較重要或較完整者。
    2. 同一天同一檔股票若已有具體財報／EPS 條目，略過重複的「市場預估財報日」通用佔位。
    每筆 entry 格式：{"text": str, "hi": bool, ...}。
    """
    if not entries:
        return []

    # 第一輪：依標準化字串去重
    by_norm: dict[str, dict] = {}
    order: list[str] = []
    for e in entries:
        clean_txt = plain_calendar_label(e.get("text") or "")
        if not clean_txt:
            continue
        item = dict(e, text=clean_txt)
        key = _cal_norm_key(clean_txt)
        if key not in by_norm:
            by_norm[key] = item
            order.append(key)
        else:
            prev = by_norm[key]
            # 保留 hi=True 或較完整的一筆
            if (item.get("hi") and not prev.get("hi")) or (
                item.get("hi") == prev.get("hi") and len(item["text"]) > len(prev["text"])
            ):
                by_norm[key] = item

    deduped = [by_norm[k] for k in order]

    # 第二輪：同日同標的若已有具體財報條目，略過通用「市場預估財報日」
    tickers_with_specific_earnings: set[str] = set()
    for it in deduped:
        tk = _cal_ticker(it["text"])
        if tk and "財報" in it["text"] and "市場預估財報日" not in it["text"]:
            tickers_with_specific_earnings.add(tk)

    out: list[dict] = []
    for it in deduped:
        tk = _cal_ticker(it["text"])
        if tk in tickers_with_specific_earnings and "市場預估財報日" in it["text"]:
            continue
        out.append(it)
    return out
