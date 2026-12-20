#!/usr/bin/env python3
"""Canonical site header (imq-nav) — single source of truth + idempotent injector.

The canonical nav is defined here once. Running this script over docs/ will:
  1. strip every known legacy/variant site header (imq-nav-root header blocks,
     dedicated nav <style> blocks, imq-dd toggle <script>s, legacy
     <nav class="imq-nav">, supply-chain <header class="site">, the old
     six-state plain header, the tools/ wordpress header)
  2. re-insert the canonical unit (style + header + script) right after <body>,
     with the active group/item derived from the file's path
  3. for /dd-screener/ pages, append the section sub-nav strip (sibling pages)
     below the site header — mirroring the /backtest/ pill-bar pattern

Idempotent: re-running produces identical output. New pages from any skill or
generator are picked up on the next run (update_dd_index.py calls this).

External generators (v7-backtest, morning-briefing, minervini-quality-backtest)
embed a copy of NAV_STYLE / NAV_HTML / NAV_SCRIPT — when changing the nav here,
re-sync those templates too (see .claude/notes/site-composition.md).

Usage:
    python3 scripts/site_nav.py            # apply to docs/
    python3 scripts/site_nav.py --check    # report variants, change nothing
    python3 scripts/site_nav.py --include-external   # 另含外部 repo 擁有的歷史頁（見 Change log 2026-10-21）

Change log:
    2026-07-17：系統群 11→8，三波動率追蹤條整併為單一「波動率追蹤家族」入口。
    2026-07-17 晚：voltrack 入口改指現行主系統 W52 × 自適應波動率
        （/long-track-w52-adaptive/），label 簡化為「波動率追蹤」；舊三頁歸檔，
        PREFIX_ACTIVE 映射保留供歸檔頁高亮，並新增 long-track-w52-adaptive/ 映射。
    2026-07-19：復活兩張孤兒頁並掛 nav——(1) 頂層新增「投資流程」(/flow/) 連結，
        置於「使用指南」旁（howto 模式，group key "flow"）；(2) 系統群 tr 之後新增
        「持倉週掃」("pm", "/pm/")＝position-thesis-monitor 週掃報告索引。PREFIX_ACTIVE
        加 pm/ 與 flow/ 映射；pm/index.html 自 SKIP_FILES 移除（改為可注入 nav）。
        v7-backtest/site_nav_snippet.py 同步（build_nav flow_cls＋MENU system pm），
        full_nav_block 輸出對 canonical byte-identical。
    2026-07-23 Phase B：長線追蹤家族重整。系統群移除 ltsmh／lttw／sleeve 三條目，
        新增「追蹤總覽」("lthub", /long-track/)（排 voltrack 之後）；voltrack label
        由「波動率追蹤」改「實單主系統」（url 不變）。PREFIX_ACTIVE：long-track-smh／
        long-track-tw／turtle-sleeve／long-track-gld／long-track/ 全改 (system, lthub)；
        w52-adaptive 家族與三個 vt 頁維持 voltrack。★first-match：泛用 long-track/ 排在
        所有具體 long-track-*/ 之後★。退役 generator（smh/tw/turtle）＋GLD 追蹤頁＋總覽
        builder 的 full_nav_block 呼叫改 lthub；smh/tw cron 停更、加凍結 banner。
        v7-backtest/site_nav_snippet.py 同步、byte-identical 驗證。
    2026-08-20 intel 2.0 Phase C：市場群 13→7 收斂。移除 mon／det／rot／crowd／
        regime／cat 六條目（整併進 /intel/ 分頁殼：儀表＝monitor iframe、變化＝
        detective、週更＝crowding＋regime＋rotation、行事曆＝catalyst）；intel 升
        市場群首位。原頁全保留可直達、刻意不轉址（monitor 被 gauges.html iframe，
        其餘是 intel「完整互動頁」外連目的地）。雷達依持有人 2026-08-19 決定獨立
        保留。PREFIX_ACTIVE 六個舊前綴改 ("market", None)（群高亮、無選單項）。
        外部 repo snippet 同步待各 repo 自己的 commit（見 site-composition.md）。
    2026-08-20 選股入口整頓第二批：選股群收斂＋市場偵探回掛系統群。(1) 選股 ▾
        下拉移除 DD Screener／QGM 美股／QGM 台股／RS+VCP Screener／Momentum-5
        五條目——五者已收進 /cockpit/ 總覽分頁新增的「想法四路（發現層）」純
        連結區塊，不再需要獨立佔頂層下拉席位。移除後 MENU["pick"] 只剩「選股
        主控台」單一目的地，故整組下拉改頂層直連 <a href="/cockpit/">選股</a>
        （比照其他頂層項 2-4 字慣例，捨長版「選股主控台」）；PREFIX_ACTIVE 的
        pick 群映射不變，僅 build_nav() 渲染路徑改為 flat link。(2) 市場偵探
        （/detective/）於 8/20 Phase C 收斂時被移出市場群選單，但 how-to.html
        仍把它列為每日晨檢第一步的四磚之一——現改掛回系統群（"det" 排首位，
        緊接裁決實績／持倉週掃兩個既有監控類條目之前），PREFIX_ACTIVE 的
        detective/ 映射由 ("market", None) 改 ("system", "det")。
    2026-08-20 研究區整併第二階段（nav 瘦身，見 notes/site-internal/root/
        _consolidation_research_20260820.md §7）：研究 ▾ 下拉從 7 項收斂為
        3 項——「個股研究」(thub, /t/)／「產業研究」(id, /id/)／「Tier
        Matrix」(tier, /id/tier_matrix.html)；維持下拉形態，不降頂層直連
        （與同日選股群單一目的地改直連不同——研究群仍有 3 個真實目的地）。
        移除的 4 個舊條目（個股 DD／多股對比／期望落差綜合研判／供應鏈地圖）
        第一階段已收進 /t/ 或 /id/ 分頁，其實體頁面（stub／獨立頁／deep
        report）PREFIX_ACTIVE 映射同步改點到吸收方的 item，不再指向已消失
        的選單鍵：docs/research/（stub）、docs/dd/（個別 DD 報告）、
        docs/dca/、docs/report/、docs/comparisons/（stub＋MS_*.html 報告）、
        docs/research/synthesis/（stub＋{TICKER}_{date}.html 報告）一律改
        ("research","thub")（個股研究是這些「個股研究地圖三種切法」的收斂
        點）；docs/supply-chain/（獨立完整頁＋子地圖）改 ("research","id")
        （供應鏈地圖是 /id/ 的一個分頁，屬產業研究鏡頭）。效果：這些頁面
        瀏覽時「研究」下拉的對應項與群同時高亮，不再退化成純群高亮。
    2026-08-23 系統群 nav 瘦身（見 notes/site-internal/root/
        _consolidation_system_20260823.md）：MENU["system"] 8→4 項，只留
        「系統主控台」(lthub, /long-track/，label 由「追蹤總覽」改名)／
        「量化回測」(bt)／「期貨部位計算機」(tools)／「公開資料」(data)；
        市場偵探(det)／裁決實績(tr)／持倉週掃(pm)／實單主系統(voltrack) 四個
        item 鍵移除。PREFIX_ACTIVE：track-record/、pm/、long-track-w52-adaptive/
        與三個 vt 家族頁改掛 ("system","lthub")；detective/ 不進市場群選單
        （維持不轉址直達頁），改掛 ("market","intel")——比照 crowding/regime/
        rotation 的「同源完整互動頁」判定。順手清掉 2026-08-20 選股群收斂時
        遺留的 dangling PREFIX_ACTIVE 鍵：("pick","dds")／mom5／qus／qtw／scr
        五個已消失的下拉項鍵，統一改 ("pick", None)（群高亮、無選單項，
        與同批市場群六條目的處理方式一致）。build_nav() 不變——系統群仍是 4
        項，維持下拉形態，不觸發選股群式的單項 flat-link 特例。
    2026-09-02 市況主控台上線：MENU["market"] 新增「市況主控台」("market", /market/)
        置於群首位（原首位情報監視器順移第二）；PREFIX_ACTIVE 新增 market/ 前綴映射。
        見 notes/site-internal/root/_market_cockpit_design_20260902.md。
    2026-09-23：研究 ▾ 下拉新增「個股儀表板」("sdash", /stock-dash/)，緊接在「個股
        研究」(thub) 之後；PREFIX_ACTIVE 新增 stock-dash/ 前綴映射到 ("research",
        "sdash")。外部 3 repo synced literal 同步（v7-backtest／morning-briefing／
        minervini-quality-backtest，見 site-composition.md）。
    2026-09-23 晚：研究 ▾ 下拉新增「投資想法」("ideas", /ideas/)，置於「產業研究」
        (id) 之後、「Tier Matrix」(tier) 之前；PREFIX_ACTIVE 新增 ideas/ 前綴映射
        到 ("research", "ideas")。外部 3 repo synced literal 同步（v7-backtest／
        morning-briefing／minervini-quality-backtest，見 site-composition.md）。
    2026-09-24：研究 ▾ 下拉新增「ETF 儀表板」("etfd", /etf-dash/)，緊接在「個股
        儀表板」(sdash) 之後；PREFIX_ACTIVE 新增 etf-dash/ 前綴映射到 ("research",
        "etfd")。外部 3 repo synced literal 尚未同步（見 site-composition.md，
        待這批 ETF 儀表板原型驗收後再一併處理）。
    2026-09-30：「個股研究」(thub, /t/) 改名「研究清單」——個股內容已併入個股儀表板
        （/t/{T}.html 改轉址樁），/t/ 改預設開 DD 清單分頁。/t/ 轉址樁不注入 nav。
        外部 3 repo synced literal 尚未同步（見 site-composition.md）。
    2026-10-05：研究 ▾ 下拉加回「DD Screener」("dds", /dd-screener/)，緊接「研究清單」
        (thub) 之後（2026-08-20 曾移出改由 /cockpit/ 想法四路連結，持有人要求加回）；
        PREFIX_ACTIVE 的 dd-screener/ 由 ("pick", None) 改 ("research", "dds")。
        外部 3 repo synced literal 同步（v7-backtest／morning-briefing／
        minervini-quality-backtest，見 site-composition.md）。
    2026-10-08：市場 ▾ 下拉新增「總經資料庫」("macrodb", /macro/db/)，緊接「總經深度報告」
        (macro) 之後；PREFIX_ACTIVE 新增 macro/db/ 前綴（須排在 macro/ 之前，否則被
        macro/ 吃掉）。外部 3 repo synced literal 同步。
    2026-10-16：市場 ▾ 下拉新增「AI 信用監測」("aicredit", /ai-credit/)，緊接「總經資料庫」
        (macrodb) 之後；PREFIX_ACTIVE 新增 ai-credit/ 前綴。外部 3 repo synced literal
        已同步為各 repo 的 ai-credit-nav 分支（只 commit，未 push）。
    2026-10-19：入口整理（持有人拍板）。(1) 研究 ▾ 下拉移除「Tier Matrix」；PREFIX_ACTIVE 的
        id/tier_matrix.html 專屬映射一併刪除，落回 id/ 前綴（研究群、產業研究項）。(2) 頂層移除
        「使用指南」(/how-to.html)——使用指南併入投資流程，how-to.html 改成轉址樁（入 SKIP_FILES，
        不注入 nav）；頂層只留「投資流程」(/flow/)。外部 3 repo synced literal（v7-backtest／
        morning-briefing／minervini-quality-backtest）2026-10-19 已同步，byte-identical。
    2026-10-29：總經與籌碼 ▾ 的「全球市場」改連 /etf-dash/?view=overview&tab=countries、
        「產業板塊」改連 /etf-dash/?view=overview&tab=sectors（名稱不變）；舊 sectors.html
        改轉址樁（入 SKIP_FILES），markets.html 只留風險偏好儀表。PREFIX_ACTIVE：sectors.html
        映射刪除，markets.html 改 ("macrochip", None)；etf-dash/ 維持 ("research","etfd")
        （active 只看路徑，分不出分頁）。外部 3 repo synced literal 同步（nav-etfdash-tabs-1029 分支）。
    2026-10-29 晚：持有人指出選單重複——「ETF 儀表板」「全球市場」「產業板塊」三項都開 /etf-dash/，
        其中 ETF 儀表板預設就是產業分頁，跟「產業板塊」畫面完全一樣。持有人選只留研究 ▾ ETF 儀表板：
        總經與籌碼 ▾ 移除「全球市場」「產業板塊」兩項（剩 5 項）；國家／產業／大盤在頁內分頁切換。
        外部 3 repo synced literal 同步。
    2026-10-29 晚（續）：拿掉「全球市場」後 /markets.html 的風險偏好儀表在選單沒有入口，持有人同意補：
        市場 ▾ 在「資產輪動雷達」之後加「風險偏好儀表」("riskg", /markets.html)，市場群變 6 項；
        PREFIX_ACTIVE 的 markets.html 改 ("market", "riskg")。外部 3 repo synced literal 同步。
    2026-10-30：研究 ▾ 下拉新增「RS 排行」("rs", /screeners.html)，緊接「DD Screener」(dds) 之後
        （持有人拍板；RS 排行表三頁 7e95e909ee 恢復後在選單沒有入口）。PREFIX_ACTIVE 的
        screeners.html／screener.html／screener-tw.html 由 ("pick", None) 改 ("research", "rs")；
        revmom-picks/ 新增 ("pick", None) 映射（其 generator 寫死該群，否則注入後丟高亮）；
        screener-jp.html／screener-my.html（封存頁）與 rs-turn/、stages/ 維持 ("pick", None)。
        外部 3 repo synced literal 同步（各 repo nav-rs-1030 分支）。
    2026-10-21：市場 ▾ 拆組（持有人拍板）。(1) 市場 ▾ 只留 5 項（市況主控台／情報監視器／每日
        簡報／資產輪動雷達／財報分析）；(2) 新增下拉「總經與籌碼 ▾」（group key "macrochip"），
        排在市場 ▾ 之後、選股直連之前，7 項：總經深度報告／總經資料庫／AI 信用監測／台股籌碼／
        韓股籌碼／全球市場（原 Markets）／產業板塊（原 Sectors）。PREFIX_ACTIVE 的 macro/db/、
        macro/、ai-credit/、tw-chips/、kr-chips/、markets.html、sectors.html 改到 macrochip
        （★first-match：macro/db/ 仍須排在 macro/ 之前★）；macro_db/render.py、
        ai_credit/aic_page.py 的 full_nav_block 呼叫同步改 group。(3) 新增
        `--include-external`：把 EXTERNAL_TREES（qgm／qgm-tw／briefing／weekly／backtest）裡
        「已有站頭」的歷史頁一併重注入（無站頭的頁面、SKIP_FILES 一律不碰）。2026-10-21 前
        這些歷史頁沒人更新：預設 sweep 整棵跳過、外部 generator 只重產當期頁，每次改 nav 後
        約 400–700 支歷史頁停在舊版。往後改 nav：同步三個外部 snippet 之後，必須再跑一次
        `python3 scripts/site_nav.py --include-external`，並以 `--include-external --check`
        驗證 0 筆待更新。外部 3 repo synced literal 2026-10-21 同步（各 repo nav-regroup-1021 分支）。
    2026-10-22：全站放寬（持有人拍板「全站都放寬」）。各頁自己寫死的頁面寬度（880–1,240px）在大螢幕
        兩邊留白，改由這裡統一蓋成上限 1700px，視窗窄時照舊。(1) 站頭 .imq-nav-inner／.imq-subnav-inner
        與內容同寬。(2) NAV_STYLE 加一條：.wrap／.container／各種頁首 inner／.crumb 一律
        max(1240px, min(1700px, 100% − 48px))：兩邊留 24px，原本靠負邊距伸進留白的元件（如 ID 頁
        .cat-jump）才不會撐出橫捲軸；底線 1240px 是各頁原本最寬的上限，保證不會比原本窄。供應鏈頁的
        .shell 原本 1480，底線另設 1480。只在視窗 ≥1280px 生效，筆電以下維持各頁原樣。選擇器前面
        加 html body 提高權重，蓋過各頁 <head> 的設定；更深一層的元件規則（如 .chart .container）權重更高，
        不受影響。(3) body、main 只有報告類頁面（DD、ID、早報、週報）有寬度上限，滿版頁沒有；直接蓋會讓
        滿版頁在超過 1700px 的螢幕上被縮窄、靠左。所以 NAV_SCRIPT 尾端先量：body 本身、以及一個暫時插入
        的 <main class="page"> 的 max-width 若在 600–1700px，才在 <html> 加 imq-wb／imq-wm，並把原值記在
        --imq-wb0／--imq-wm0 當底線，CSS 只對有這兩個 class 的頁面放寬。這段在站頭位置同步執行（head 的樣式表已載入），量完立刻移除，不閃動。放在下拉選單程式之後，
        STRIP_PATTERNS 才認得整段 <script>。
        供應鏈頁（.shell，見上）、學習課程（.lc-wrap）、心智模型頁（.mm-*）各自的外框也列進去。
        (4) DD v19 版型（.v19-frame 固定 1200 寬、目錄 208＋內文 900 的橫排）另外放寬外框，內文加
        min-width:0，否則內文最寬的表格會把 flex 欄撐出畫面。
        外部 3 repo synced literal 同日同步。
    2026-10-24：頂層重新排序（持有人拍板「照看盤到下單的流程排」）：首頁｜市場 ▾｜總經與籌碼 ▾｜
        研究 ▾｜選股｜系統 ▾｜投資流程｜模擬｜心智模型｜搜尋。研究 ▾ 移到選股之前，心智模型從選股與
        系統之間移到模擬之後；只換位置，各項名稱、下拉內容、PREFIX_ACTIVE 都沒動。
        外部 3 repo synced literal 同日同步。
    2026-10-29：全站連結不再用瀏覽器預設的藍／紫（持有人拍板）。NAV_STYLE 加
        `:where(a){color:#0d2244}`（權重 0，各頁自訂連結色不受影響，只取代預設色）；
        三個外部 repo 的 NAV_STYLE 副本同步。
    2026-11-21：研究 ▾ 在「CAN SLIM 選股」之後加「大跌領導股」(leaders, /leaders/)：美股大跌後
        等 QQQ 週線翻多，用排名版挑 30 檔的名單專頁（產生器 v7 src/drawdown_leaders/generate_page.py）。
        PREFIX_ACTIVE 加 leaders/ → ("research", "leaders")。外部 3 repo synced literal 同日同步。
    2026-12-20：研究 ▾ 拿掉「個股裁決實績」(/track-record/)（持有人：過時了），頁面改轉址樁 → /stock-dash/。
        產生程式 build_track_record.py 與價格快取一併刪除。
    2026-12-07：研究 ▾ 在「大跌領導股」之後加「個股燈號」(lamps, /lamps/)：標普 500／Nasdaq 100／台股燈號表（週線趨勢五種燈）、
        歷史頁、模擬帳回放頁三頁一組（產生器 v7 src/stock_lamps/，每天排程發布）。PREFIX_ACTIVE 加 lamps/ → ("research", "lamps")。
    2026-12-08：美術改版 A（紙本刊物，持有人拍板；規格 ~/Projects/imq-redesign/SPEC.md）。只改 NAV_STYLE，選單項目、
        順序、active 邏輯、NAV_SCRIPT、build_nav 輸出都沒動。(1) 站頭改報頭：站名置中 Playfair Display 800、句點朱紅，
        下方雙線，導覽列置中、襯線，目前頁朱紅字加 3px 朱紅底線；下拉白底（#faf8f3）1px 黑框、無圓角無陰影；不再 sticky
        （position:static，long-track／dd5 的「站頭是否黏住」判斷會自動走 static 分支）。手機站名 30px、導覽列換行，
        下拉改成導覽列下方整排兩欄（.open 機制不變）。(2) 字體用 <style> 第一行的 @import 載入（Noto Sans TC、Noto Serif TC、
        Playfair Display、Source Serif 4）：包在 imq-nav-style 裡，原本的 STRIP_PATTERNS 就會整段拿掉、重跑不疊加，
        build_yc_equity／build_track_record 這類「從頁面抓整段站頭樣式」的程式也會一起帶走，不必另加 <link> 與 strip 規則。
        (3) :root 定義共用色票 --imq-paper／--imq-ink／--imq-red…（--imq-bg、--imq-accent 已被五頁自己用掉，所以換名），
        供之後各頁改版用；站頭樣式不覆蓋各頁內文。(4) 站頭明確寫死 position／border／box-shadow／border-radius 等屬性，
        擋掉各頁 header{…}、nav a{…}、button{…} 這類泛用規則滲進來。(5) :where(a) 連結色改墨色 #15120e。
        外部 3 repo synced literal 尚未同步。
    2026-12-08（同日）：持有人改選美術方向 D（深藍典藏），取代上一條的 A；規格 ~/Projects/imq-redesign/SPEC.md，
        樣板 index.html＋d.css。同樣只改 NAV_STYLE，選單項目、順序、active 邏輯、NAV_SCRIPT、build_nav 輸出都沒動。
        (1) 站頭深藍底（--imq-navy）、內容區高 60px＋下緣 1px 淺金線（30% 透明），改回 position:sticky;top:0（跟 A 之前
        一樣黏在頂端；long-track 分頁列、dd5 的「站頭是否黏住」判斷、tw／kr／us-chips 的 fixNavOffset 都是量
        offsetHeight，會自動跟上新高度）。站名靠左 Playfair 20px 白字、句點淺金；導覽靠右 13.5px 白字 72%，目前頁白字加
        2px 淺金底線（inset box-shadow，不佔高度）。下拉深藍底、1px 淺金框、6px 圓角、陰影，目前項淺金字。子導覽列 navy2 底、
        較矮、同樣淺金底線標目前頁。寬度回到改版前的 1140px 上限（root 左右 20px），≥1280px 放寬規則照舊。
        (2) 900px 以下站頭改兩列：站名一列、導覽一列可換行；下拉沿用 A 的做法，在導覽列下方整排展開兩欄。
        (3) :root 色票換成 D 的值（沿用的名稱只換值），新增 navy／navy2／brass／brass2／brass-ink／surface／zebra／sh／band
        （頁首色帶的漸層）與字體 --imq-f-display／brand／body／num；A 的 --imq-red、--imq-f-logo／head／sans 留作別名。
        字體仍由 <style> 第一行 @import 載入（Inter、Noto Sans TC、Noto Serif TC、Playfair Display、IBM Plex Mono）。
        (4) :where(a) 連結色改 --imq-ink 的值 #0c1a30。外部 3 repo synced literal 尚未同步。
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "docs"

# ---------------------------------------------------------------- canonical

NAV_STYLE = """<style id="imq-nav-style">
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Noto+Sans+TC:wght@400;500;700&family=Noto+Serif+TC:wght@600;700&family=Playfair+Display:wght@700&family=IBM+Plex+Mono:wght@400;500;600&display=swap');
/* 2026-12-08 美術改版 D（深藍典藏）：共用色票與字體。變數一律 --imq- 開頭；--imq-bg／--imq-accent 已被 data、search、t、track-record、mental-models 五頁自己用掉，所以底色叫 paper。A 版留下的 --imq-red、--imq-f-logo／head／sans 保留成別名。站頭只用這些變數畫自己，不改各頁內文。 */
:root{--imq-paper:#f5f1e8;--imq-surface:#fffdf8;--imq-ink:#0c1a30;--imq-ink2:#4c5a72;--imq-ink3:#8590a3;--imq-line:#e3dccd;--imq-rule:#0a1d3b;--imq-navy:#0a1d3b;--imq-navy2:#132f5c;--imq-brass:#b8924a;--imq-brass2:#d9bd84;--imq-brass-ink:#9a7430;--imq-up:#1c7a4a;--imq-down:#b83a2e;--imq-red:#b83a2e;--imq-track:#e8e1d2;--imq-grid:#ebe5d8;--imq-zebra:#faf6ec;--imq-sh:0 1px 2px rgba(10,29,59,.05),0 10px 30px rgba(10,29,59,.07);--imq-band:radial-gradient(90% 130% at 85% 0%,#1d4480 0%,#132f5c 34%,#0a1d3b 78%);--imq-s1:#1f4e96;--imq-s2:#a97a25;--imq-s3:#1f8a70;--imq-s4:#b83a2e;--imq-s5:#7a5bb5;--imq-s6:#d4628f;--imq-f-display:'Noto Serif TC',Georgia,serif;--imq-f-brand:'Playfair Display','Noto Serif TC',Georgia,serif;--imq-f-body:'Inter','Noto Sans TC',-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;--imq-f-num:'IBM Plex Mono',ui-monospace,SFMono-Regular,Menlo,monospace;--imq-f-logo:var(--imq-f-brand);--imq-f-head:var(--imq-f-display);--imq-f-sans:var(--imq-f-body)}
/* 2026-10-29 持有人不要連結沒點藍、點過變紫：:where 權重為 0，各頁自己寫的連結顏色都會蓋過，只取代瀏覽器預設色（2026-12-08 改 --imq-ink） */
:where(a){color:#0c1a30}
.imq-nav-root{position:sticky;top:0;display:block;background:var(--imq-navy);color:#fff;margin:0;padding:0 20px;border:0;border-bottom:1px solid rgba(217,189,132,.3);border-radius:0;box-shadow:none;backdrop-filter:none;height:auto;min-height:0;font-size:13.5px;line-height:1.3;text-align:left;font-family:var(--imq-f-body);font-style:normal;z-index:1000}
.imq-nav-inner{box-sizing:border-box;max-width:1140px;height:60px;margin:0 auto;padding:0;position:relative;display:flex;flex-direction:row;flex-wrap:nowrap;align-items:stretch;justify-content:space-between;gap:16px}
.imq-logo{display:block;align-self:center;flex-shrink:0;font-family:var(--imq-f-brand) !important;font-size:20px;font-weight:700;font-style:normal;letter-spacing:.005em;line-height:1.2;white-space:nowrap;color:#fff !important;text-decoration:none !important;background:none !important;padding:0 !important;margin:0;border:0}
.imq-logo:hover{color:#fff !important;text-decoration:none !important}
.imq-logo span{color:var(--imq-brass2)}
.imq-menu{position:static;display:flex;justify-content:flex-end;align-items:stretch;flex-wrap:nowrap;gap:0;margin:0 0 0 auto;padding:0;list-style:none;background:none;border:0;box-shadow:none}
.imq-menu > a,.imq-dd-btn{display:inline-flex;align-items:center;gap:4px;height:auto;margin:0;padding:2px 13px 0;border:0;border-radius:0;background:none;box-shadow:inset 0 -2px 0 transparent;color:rgba(255,255,255,.72) !important;font-family:var(--imq-f-body);font-size:13.5px;font-weight:500;font-style:normal;letter-spacing:.03em;line-height:1.3;text-transform:none;text-decoration:none !important;white-space:nowrap;cursor:pointer;transition:color .15s}
.imq-menu > a:hover,.imq-dd-btn:hover,.imq-dd:hover > .imq-dd-btn,.imq-dd.open > .imq-dd-btn{color:#fff !important;background:none}
.imq-menu > a.active,.imq-dd.active > .imq-dd-btn{color:#fff !important;background:none;box-shadow:inset 0 -2px 0 var(--imq-brass2)}
.imq-dd{position:relative;display:flex;align-items:stretch}
.imq-dd-menu{display:none;position:absolute;top:100%;left:0;margin:0;padding:6px 0;min-width:190px;background:var(--imq-navy);border:1px solid rgba(217,189,132,.5);border-radius:6px;box-shadow:0 14px 34px rgba(5,14,30,.32),0 2px 6px rgba(5,14,30,.2);text-align:left;z-index:1001}
.imq-dd:hover .imq-dd-menu,.imq-dd:focus-within .imq-dd-menu,.imq-dd.open .imq-dd-menu{display:block}
.imq-dd-menu a{display:block;margin:0;padding:8px 16px;border:0;border-radius:0;background:none;box-shadow:none;color:rgba(255,255,255,.78) !important;font-family:var(--imq-f-body);font-size:13.5px;font-weight:500;letter-spacing:.02em;line-height:1.4;text-decoration:none !important;white-space:nowrap;transition:color .12s,background .12s}
.imq-dd-menu a:hover{color:#fff !important;background:rgba(217,189,132,.12)}
.imq-dd-menu a.active{color:var(--imq-brass2) !important;font-weight:600;background:rgba(217,189,132,.08)}
.imq-caret{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;font-size:10px;opacity:.55;margin-left:1px}
.imq-subnav{background:var(--imq-navy2);margin:0;padding:0 20px;border:0;border-bottom:1px solid rgba(217,189,132,.22);font-family:var(--imq-f-body)}
.imq-subnav-inner{box-sizing:border-box;max-width:1140px;margin:0 auto;padding:0;display:flex;flex-wrap:wrap;gap:0 4px}
.imq-subnav a{margin:0;padding:9px 10px 8px;border:0;border-radius:0;background:none;box-shadow:inset 0 -2px 0 transparent;color:rgba(255,255,255,.66) !important;font-size:12.5px;font-weight:500;letter-spacing:.03em;line-height:1.4;text-decoration:none !important}
.imq-subnav a:hover{color:#fff !important;background:none}
.imq-subnav a.active{color:#fff !important;font-weight:600;background:none;box-shadow:inset 0 -2px 0 var(--imq-brass2)}
@media(min-width:1280px){.imq-nav-inner,.imq-subnav-inner,html body .wrap,html body .container,html body .masthead-inner,html body .crumb,html body .header-inner,html body .hero-inner,html body .cover-inner,html body header.top .inner,html body header.masthead .inner,html body header.site .inner,html body header.dd-head .hrow,html body header.top .hdr-row,html body .imq-foot .in,html body #tw .container,html body #us .container,html body #global .container,html body .lc-wrap,html body .course-nav-inner,html body .mm-hero,html body .mm-table-wrap,html body .mm-lolla-inner,html body .mm-tray-inner,html body .v19-frame{max-width:max(1240px,min(1700px,calc(100% - 48px)))}html body .shell,html body header.site .hdr-inner{max-width:max(1480px,min(1700px,calc(100% - 48px)))}html.imq-wb body{max-width:max(var(--imq-wb0),min(1700px,calc(100% - 48px)))}html.imq-wm body main,html.imq-wm body main.page{max-width:max(var(--imq-wm0),min(1700px,calc(100% - 48px)))}html body .v19-frame{width:auto}html body.v19-dd main.page{min-width:0}}
@media(max-width:900px){
  .imq-nav-root{padding:0 12px}
  .imq-nav-inner{height:auto;flex-wrap:wrap;gap:0;padding:10px 0 0}
  .imq-logo{width:100%;padding:0 0 2px 2px !important}
  .imq-menu{width:100%;margin:0;justify-content:flex-start;flex-wrap:wrap}
  .imq-menu > a,.imq-dd-btn{font-size:13px;padding:9px 8px 8px;letter-spacing:.02em}
  .imq-dd{position:static}
  .imq-dd-menu{top:100%;left:0;right:0;min-width:0;padding:4px 0}
  .imq-dd:hover .imq-dd-menu,.imq-dd:focus-within .imq-dd-menu,.imq-dd.open .imq-dd-menu{display:grid;grid-template-columns:1fr 1fr}
  .imq-dd-menu a{white-space:normal;padding:9px 14px}
  .imq-subnav{padding:0 12px}
  .imq-subnav a{font-size:12px;padding:8px 8px 7px}
}
</style>"""

NAV_SCRIPT = """<script>(function(){document.querySelectorAll('.imq-dd-btn').forEach(function(btn){btn.addEventListener('click',function(e){e.preventDefault();var dd=btn.closest('.imq-dd');document.querySelectorAll('.imq-dd.open').forEach(function(d){if(d!==dd)d.classList.remove('open')});dd.classList.toggle('open')})});document.addEventListener('click',function(e){if(!e.target.closest('.imq-dd'))document.querySelectorAll('.imq-dd.open').forEach(function(d){d.classList.remove('open')})});})();(function(){var h=document.documentElement,b=document.body;if(!b)return;function cap(el){var m=parseFloat(getComputedStyle(el).maxWidth);return m>=600&&m<1700?m:0}var m=cap(b);if(m){h.classList.add('imq-wb');h.style.setProperty('--imq-wb0',m+'px')}var p=document.createElement('main');p.className='page';b.appendChild(p);m=cap(p);if(m){h.classList.add('imq-wm');h.style.setProperty('--imq-wm0',m+'px')}b.removeChild(p)})();</script>"""

# (group, item, href, label) — groups: home / pick / research / market / system / mm
# 2026-07-07 整站 IA v2（見 notes/site-internal/root/_proposal_site_ia_20260707.md）：
# 三群 catch-all（研究/市場/工具）改為四群意圖式（選股/研究/市場/系統）——
# 選股系統原散在研究+工具兩選單，收斂為單一「選股」群；跨資產三頁（描述器）
# 自研究移入市場；每日簡報已暫停自 nav 移除（/briefing/ 歸檔頁仍可直達）。
MENU = {
    # 2026-07-10 選股主控台整併（見 notes/site-internal/root/_consolidation_stock_console_20260710.md）：
    # 精選榜／選股流程／席位排序（＋原駕駛艙總覽）四頁已收斂進單一 /cockpit/ 四分頁，
    # 故下拉移除 picks／pipe／eng 三個舊條目，只留單一「選股主控台」入口。
    # 舊 URL 皆為活 redirect stub，外部書籤與外部 3 repo 舊 nav 仍可用。
    # 2026-08-20 選股入口整頓第二批：DD Screener／Momentum-5／QGM 美股／QGM 台股／
    # RS+VCP Screener 五條目移除——已收進 /cockpit/ 總覽分頁「想法四路（發現層）」
    # 純連結區塊，發現層職能不需要重複佔頂層下拉席位。移除後本組只剩「選股主控台」
    # 一項，build_nav() 因此不再對 "pick" 呼叫 dd()，改渲染成頂層直連連結；
    # 各頁 PREFIX_ACTIVE 仍映射 ("pick", ...) 供群高亮沿用，不受影響。
    "pick": [
        ("cockpit", "/cockpit/", "選股主控台"),
    ],
    # 2026-08-20 nav 瘦身第二階段（研究區整併第一階段的後續，見
    # notes/site-internal/root/_consolidation_research_20260820.md §7）：
    # 個股 DD／供應鏈地圖／多股對比／期望落差綜合研判四條目已在第一階段收進
    # /t/ 或 /id/ 分頁，故選單只留三個真實頂層目的地；下拉形態不變。
    "research": [
        ("sdash", "/stock-dash/", "個股儀表板"),
        ("moat", "/moat/", "護城河資料庫"),  # 2026-12-17 每家同樣題目作答、GPT／Gemini 並排（產生器 moat-judge skill scripts/page5/build_site.py）
        ("dds", "/dd-screener/", "DD Screener"),  # 2026-10-05 持有人要求加回（08-20 曾移出），緊接研究清單之後
        ("rs", "/screeners.html", "RS 排行"),  # 2026-10-30 持有人拍板：RS 排行表（美股／台股）入口，緊接 DD Screener 之後
        ("canslim", "/canslim/", "CAN SLIM 選股"),  # 2026-10-17 CAN SLIM × 品質關每週名單，緊接 DD Screener 之後
        ("leaders", "/leaders/", "大跌領導股"),  # 2026-11-21 大跌後等 QQQ 週線翻多、排名版 30 檔（產生器 v7 src/drawdown_leaders/generate_page.py）
        ("lamps", "/lamps/", "個股燈號"),  # 2026-12-07 個股週線趨勢燈號（美股＋台股）、歷史、模擬帳回放（產生器 v7 src/stock_lamps/）
        ("etfd", "/etf-dash/", "ETF 儀表板"),
        ("aetf", "/active-etf/", "主動式 ETF"),  # 2026-09-25 新增，緊接 ETF 儀表板之後
        ("id", "/id/", "產業研究"),
        ("ideas", "/ideas/", "投資想法"),
    ],
    # 2026-08-20 intel 2.0 Phase C：市場群 13→7 收斂——monitor／detective／crowding／
    # regime／rotation（產業輪動）／catalyst 六個監看入口整併進情報監視器分頁殼
    # （儀表＝monitor iframe、變化＝detective、週更＝crowding＋regime＋rotation、
    # 行事曆＝catalyst）。原頁全數保留可直達、刻意「不轉址」：/monitor/ 被
    # /intel/gauges.html iframe，其餘是 intel 各分頁「完整互動頁」連結的目的地
    # （內容比 intel 分頁更全）。資產輪動雷達依持有人 2026-08-19 決定獨立保留。
    # PREFIX_ACTIVE 的六個舊前綴映射改 ("market", None)：頁面仍歸市場群高亮，
    # 但不再對應任何選單項目。
    "market": [
        # 2026-09-02 市況主控台（market cockpit）上線：把十一條市況管線的今日狀態收成
        # 單頁合成層（state.json，日更零 LLM），置於市場群首位（原首位情報監視器順移）。
        ("market", "/market/", "市況主控台"),
        ("intel", "/intel/", "情報監視器"),  # 2026-08-19 新增；2026-08-20 Phase C 升為市場群首位
        ("brief", "/briefing/", "每日簡報"),  # 2026-08-17 日報恢復（週一至週六 06:15），重新掛回頁首
        ("hw", "/homework/", "每日功課"),  # 2026-12-17 持有人拍板：創高與 RS 線新高名單的每日功課頁，緊接每日簡報之後（資料由 morning-briefing 隨早報產生）
        ("radar", "/rotation/radar.html", "資產輪動雷達"),
        ("riskg", "/markets.html", "風險偏好儀表"),  # 2026-10-29 全球市場選單項拿掉後補回的入口
        ("earn", "/earnings/", "財報分析"),
        # 2026-07-11 週報已停更，自頁首移除（/weekly/ 頁面保留可直達；
        # PREFIX_ACTIVE 的 weekly/ 映射保留，使其頁面仍歸市場群 active）
    ],
    # 2026-10-21 市場 ▾ 拆組（持有人拍板）：市場群只留 5 項日常看盤入口（市況主控台／情報
    # 監視器／每日簡報／資產輪動雷達／財報分析），總經與籌碼資料另立「總經與籌碼 ▾」，
    # 排在市場 ▾ 之後、選股直連之前。全球市場／產業板塊兩頁由英文 Markets／Sectors
    # 改中文標籤（頁面內容分別是全球股市比較、美股產業 ETF 比較）。
    "macrochip": [
        ("macro", "/macro/", "總經深度報告"),
        ("macrodb", "/macro/db/", "總經資料庫"),  # 2026-10-08 美台總經數據庫（官方原始數據、每日更新）
        ("aicredit", "/ai-credit/", "AI 信用監測"),  # 2026-10-16 AI 信用風險 12 條指標（每日更新、越線時通知）
        ("tchips", "/tw-chips/", "台股籌碼"),  # 2026-10-17 台股籌碼十年趨勢（外資／投信／融資／期貨選擇權，每日更新）
        ("kchips", "/kr-chips/", "韓股籌碼"),  # 2026-10-17 韓股籌碼十年趨勢（外資／機構／個人／預託金／融資／借券，每日更新）
        ("uchips", "/us-chips/", "美股籌碼"),  # 2026-11-03 美股籌碼趨勢（ETF 申購贖回／期貨大戶／放空／槓桿 ETF／選擇權帳戶別／波動率／融資，每日更新）
    ],
    # 2026-08-23 系統群瘦身（8→4，見 notes/site-internal/root/
    # _consolidation_system_20260823.md）：市場偵探／裁決實績／持倉週掃／實單
    # 主系統四條目移除——四者皆為「監控/裁決」類分頁，語意上收斂進 /long-track/
    # 總覽（該頁已是四分頁系統主控台，見 2026-08-20 Phase 1）。lthub 項標籤由
    # 「追蹤總覽」改「系統主控台」（URL 不變，仍 /long-track/）；市場偵探不落回
    # 市場群選單（維持不轉址、直達頁），改由 PREFIX_ACTIVE 群層映射處理。
    "system": [
        ("lthub", "/long-track/", "系統主控台"),
        ("bt", "/backtest/", "量化回測"),
        ("tools", "/tools/", "期貨部位計算機"),
        ("data", "/data.html", "公開資料"),
    ],
}
GROUP_LABELS = {"pick": "選股", "research": "研究", "market": "市場", "macrochip": "總經與籌碼", "system": "系統"}


def build_nav(group=None, item=None):
    def dd(name):
        # 2026-09-13：f-string 運算式內不能有反斜線（Python 3.9），把 class 片段先算好；輸出不變。
        active_attr = ' class="active"'
        links = "\n".join(
            f'          <a href="{href}"{active_attr if group == name and item == key else ""}>{label}</a>'
            for key, href, label in MENU[name]
        )
        act = " active" if group == name else ""
        return (
            f'      <div class="imq-dd{act}">\n'
            f'        <button type="button" class="imq-dd-btn">{GROUP_LABELS[name]}<span class="imq-caret">▾</span></button>\n'
            f'        <div class="imq-dd-menu">\n{links}\n        </div>\n'
            f"      </div>"
        )

    home_cls = ' class="active"' if group == "home" else ""
    # 2026-08-20 選股群收斂至單一目的地（/cockpit/）後改頂層直連，不再走 dd()。
    pick_cls = ' class="active"' if group == "pick" else ""
    mm_cls = ' class="active"' if group == "mm" else ""
    flow_cls = ' class="active"' if group == "flow" else ""
    # 2026-09-13：補回全站模擬入口，避免重建頁面遺失。
    simulation_cls = ' class="active"' if group == "simulation" else ""
    search_cls = ' class="active"' if group == "search" else ""
    # 2026-12-18 持有人拍板：台股專區（/tw/）頂層直連，放首頁之後；站上台股工具、名單、研究的單一入口。
    tw_cls = ' class="active"' if group == "tw" else ""
    return f"""<header class="imq-nav-root">
  <div class="imq-nav-inner">
    <a class="imq-logo" href="/">InvestMQuest<span>.</span> Research</a>
    <nav class="imq-menu">
      <a href="/"{home_cls}>首頁</a>
      <a href="/tw/"{tw_cls}>台股專區</a>
{dd("market")}
{dd("macrochip")}
{dd("research")}
      <a href="/cockpit/"{pick_cls}>選股</a>
{dd("system")}
      <a href="/flow/"{flow_cls}>投資流程</a>
      <a href="/simulation/"{simulation_cls}>模擬</a>
      <a href="/mental-models/"{mm_cls}>心智模型</a>
      <a href="/search.html"{search_cls}>搜尋</a>
    </nav>
  </div>
</header>"""


def full_nav_block(group=None, item=None, subnav=""):
    return NAV_STYLE + "\n" + build_nav(group, item) + subnav + "\n" + NAV_SCRIPT


# ------------------------------------------------------------- section subnav

# 2026-07-07 選股頁面整理：targets / bottom-out / breakout / 盈餘加速 /
# entry-state（含回測）/ alpha-rank / state-machine 已封存（noindex stub），
# 從子選單移除；見 notes/site-internal/root/_proposal_stock_pages_cleanup_20260707.md。
DD_SCREENER_SUBNAV = [
    ("/dd-screener/", "總覽"),
    # 2026-10-09 台股池（build_dd_screener.py --universe tw → tw/latest.json，
    # 頁面由 build_dd_screener_tw_page.py 從主頁衍生），緊接總覽之後。
    ("/dd-screener/tw/", "台股池"),
    ("/dd-screener/roic-matrix.html", "ROIC 矩陣"),
    ("/cockpit/#pipeline", "選股主控台"),
    ("/dd-screener/sop-funnel.html", "SOP Funnel"),
    ("/dd-screener/sop-funnel-backtest.html", "SOP 回測"),
]


ENGINE_SUBNAV = [
    ("/engine/", "總覽 · 方法論"),
    ("/engine/radar.html", "全市場雷達"),
    ("/engine/cards.html", "決策卡"),
    ("/engine/arena.html", "席位擂台"),
    ("/engine/scoreboard.html", "形狀記分板"),
]


def build_subnav(links, current):
    # 2026-09-13：同上，Python 3.9 的 f-string 運算式內不能有反斜線；輸出不變。
    active_attr = ' class="active"'
    items = "".join(
        f'<a href="{href}"{active_attr if href == current else ""}>{label}</a>'
        for href, label in links
    )
    return f'\n<div class="imq-subnav"><div class="imq-subnav-inner">{items}</div></div>'


# ----------------------------------------------------------- active mapping

PREFIX_ACTIVE = [
    # 選股群
    ("cockpit/", ("pick", "cockpit")),
    # 2026-10-09 台股選股主控台：不另開選單項，頁內有美股／台股切換；歸選股群高亮。
    ("cockpit-tw/", ("pick", None)),
    # picks/ · dd-screener/pipeline.html · engine/ 皆為 redirect stub / iframe 片段（全在 SKIP_FILES，
    # 不會被注入 nav）；保留前綴僅為「選股群高亮」的語意錨，不再對應下拉條目（item=None）。
    ("picks/", ("pick", None)),
    ("dd-screener/pipeline.html", ("pick", None)),
    # 2026-08-23 清 dangling keys：dds/mom5/qus/qtw/scr 五個 item 鍵已於
    # 2026-08-20 選股群收斂（8 項→單一 cockpit）時從 MENU["pick"] 移除，
    # 但 PREFIX_ACTIVE 當時漏改，殘留指向不存在的下拉項（active_for() 永遠
    # 比對不到，等同無聲退化成無高亮）。統一改 ("pick", None)：頁面仍歸
    # 選股群高亮，不再假裝有對應下拉項。
    ("dd-screener/", ("research", "dds")),  # 2026-10-05 隨 DD Screener 掛回研究 ▾ 下拉，改歸研究群
    ("engine/", ("pick", None)),
    ("research/momentum-5/", ("pick", None)),
    ("research/momentum-5-short/", ("pick", None)),
    ("research/momentum-5-fast/", ("pick", None)),
    ("research/price-momentum/", ("pick", None)),
    ("research/price-momentum-tw/", ("pick", None)),
    ("qgm/", ("pick", None)),
    ("qgm-tw/", ("pick", None)),
    ("revmom-picks/", ("pick", None)),  # 2026-10-30 generate_picks_page.py 寫死 ("pick", None)；補映射避免全站注入丟掉選股高亮
    ("trough-picks/", ("pick", None)),  # 2026-11-03 build_trough_picks.py 寫死 ("pick", None)；同 revmom-picks，補映射避免全站注入丟掉選股高亮
    ("screeners.html", ("research", "rs")),
    ("screener.html", ("research", "rs")),
    ("screener-tw.html", ("research", "rs")),
    ("screener-jp.html", ("pick", None)),
    ("screener-my.html", ("pick", None)),
    ("rs-turn/", ("pick", None)),  # 轉強觀察（2026-09-08 新增；純技術結構雷達，與 screener 家族同待遇）
    ("stages/", ("pick", None)),  # 個股階段雷達（2026-09-08 新增；發現層描述器，與 rs-turn/screener 同待遇）
    ("earnings/tw/", ("tw", None)),  # 台股財報日報（2026-12-18 新增，歸台股專區；要排在 earnings/ 前面）
    ("tw/", ("tw", None)),  # 台股專區（2026-12-18 新增，頂層直連）
    ("tw-revenue/", ("tw", None)),  # 台股月營收資料庫（2026-12-18 新增，歸台股專區）
    ("homework/", ("market", "hw")),  # 每日功課（2026-12-17 新增，掛市場 ▾ 每日簡報之後）
    # 研究群
    # 2026-08-20 nav 瘦身第二階段：下拉只剩 thub/id/tier 三項，故舊 dd/cmp/syn/sc
    # 四個 item 鍵已從 MENU["research"] 移除。以下映射改點到吸收方的 item——
    # 個股 DD／多股對比／期望落差三頁是「個股研究地圖的三種切法」，改指
    # "thub"；供應鏈地圖是 /id/ 的一個分頁，改指 "id"。效果＝這些頁面瀏覽時
    # 對應下拉項與群一起高亮，不退化成純群高亮。
    # 2026-12-17 持有人拍板：「研究清單」(/t/) 自研究 ▾ 移除（沒在用），頁面保留可直達；以下前綴只留研究群高亮。
    ("t/", ("research", None)),  # 個股研究（2026-07-11 新增；2026-08-20 改名）
    ("moat/", ("research", "moat")),  # 護城河資料庫（2026-12-17 新增）
    ("stock-dash/", ("research", "sdash")),  # 個股儀表板（2026-09-23 新增）
    ("etf-dash/", ("research", "etfd")),  # ETF 儀表板（2026-09-24 新增）
    ("active-etf/", ("research", "aetf")),  # 主動式 ETF（2026-09-25 新增）
    ("tw-chips/", ("macrochip", "tchips")),  # 台股籌碼趨勢（2026-10-17 新增）
    ("kr-chips/", ("macrochip", "kchips")),  # 韓股籌碼趨勢（2026-10-17 新增）
    ("us-chips/", ("macrochip", "uchips")),  # 美股籌碼趨勢（2026-11-03 新增）
    ("canslim/", ("research", "canslim")),  # CAN SLIM 選股名單（2026-10-17 新增）
    ("leaders/", ("research", "leaders")),  # 大跌領導股（2026-11-21 新增）
    ("lamps/", ("research", "lamps")),  # 個股燈號（2026-12-07 新增）
    ("ideas/", ("research", "ideas")),  # 投資想法（2026-09-23 新增）
    ("research/synthesis/", ("research", None)),
    ("research/", ("research", None)),
    ("dd/", ("research", None)),
    ("dca/", ("research", None)),
    ("report/", ("research", None)),
    ("id/", ("research", "id")),
    ("ds/", ("research", "id")),
    ("comparisons/", ("research", None)),
    ("supply-chain/", ("research", "id")),
    # 市場群
    ("market/", ("market", "market")),  # 市況主控台（2026-09-02 新增，合成層 hub）
    ("earnings/", ("market", "earn")),
    # 2026-08-20 Phase C：六個舊監看入口自選單移除後，其頁面映射改
    # ("market", None)——仍歸市場群高亮，但不再有對應選單項目。
    ("catalyst/", ("market", None)),
    ("monitor/", ("market", None)),  # 全資產市場監測（2026-07-10；Phase C 併入 intel 儀表分頁）
    ("intel/", ("market", "intel")),  # 情報監視器 Phase 1（2026-08-19 新增）
    ("markets.html", ("market", "riskg")),  # 2026-10-29 只剩風險偏好儀表，入口在市場 ▾
    ("crowding/", ("market", None)),
    # rotation/radar.html 是「資產輪動雷達」獨立項目；須排在 rotation/ 之前，
    # 否則會被 rotation/ 前綴吃掉。index.html 與 ROTATION_*.html 歸市場群（無選單項）。
    ("rotation/radar.html", ("market", "radar")),  # 資產輪動雷達（2026-07-11 新增）
    ("rotation/", ("market", None)),
    ("regime/", ("market", None)),
    ("macro/db/", ("macrochip", "macrodb")),  # 總經資料庫（2026-10-08）；須排在 macro/ 之前
    ("ai-credit/", ("macrochip", "aicredit")),  # AI 信用風險監測（2026-10-16 新增）
    ("macro/", ("macrochip", "macro")),  # 總經深度報告（2026-07-09），nav 已掛項目
    ("weekly/", ("market", "week")),
    ("briefing/", ("market", "brief")),  # 2026-08-17 恢復更新，nav 項目已掛回
    # 市場偵探：2026-08-23 系統群瘦身時移出系統群——它是 /intel/ 變化分頁的
    # 同源完整互動頁，比照 crowding/regime/rotation 的不轉址判定，改掛市場群
    # intel 項；頁面本身不轉址，維持獨立可直達。
    ("detective/", ("market", "intel")),  # 市場偵探（2026-07-16 新增；2026-08-20 曾掛系統群；2026-08-23 改掛市場群 intel）
    # 系統群（2026-08-23 瘦身：det/tr/pm/voltrack 四個 item 鍵自 MENU["system"]
    # 移除，收斂進「系統主控台」單一入口，故以下前綴一律改掛 lthub）
    ("pm/", ("system", "lthub")),  # 持倉週掃（2026-07-19 復活；2026-08-23 併入系統主控台）
    # 2026-08-23 voltrack 項移除，實單主系統與三個 vt 家族頁改掛 lthub。
    ("long-track-w52-adaptive/", ("system", "lthub")),
    ("fear-greed/", ("system", "lthub")),  # 市場溫度計（2026-10-14 新增；提醒頁，掛追蹤總覽）
    ("long-track-qs-vt/", ("system", "lthub")),
    ("long-track-adaptive-vt/", ("system", "lthub")),
    ("long-track-tw-vt/", ("system", "lthub")),
    # 2026-07-23 Phase B：退役頁（STX50/E3）與前瞻候選頁（GLD／商品 sleeve）改歸
    # 「追蹤總覽」(lthub)。★first-match 陷阱★：泛用前綴 long-track/ 必須排在所有具體
    # long-track-*/ 前綴之後，否則會吃掉 long-track-w52-adaptive/ 等頁的高亮。
    ("long-track-smh/", ("system", "lthub")),
    ("long-track-tw/", ("system", "lthub")),
    ("long-track-gld/", ("system", "lthub")),
    ("turtle-sleeve/", ("system", "lthub")),
    ("long-track/", ("system", "lthub")),   # 泛用前綴：排在所有 long-track-*/ 之後
    ("backtest/", ("system", "bt")),
    ("tools/", ("system", "tools")),
    # 2026-07-17 cache/ 獨立條目移除（併入公開資料）；保留前綴映射避免
    # /cache/ 頁面失去群/項高亮 —— 判斷：cache 是全站資料層新鮮度儀表板
    # （4 個 cache JSON 通用狀態，非 backtest 專屬），與 /data.html（公開
    # 資料端點文件）同屬「資料層」語意，故映射到 data 而非 bt。
    ("cache/", ("system", "data")),
    ("data.html", ("system", "data")),  # 公開資料（2026-07-11 新增）
    # 2026-09-13：補回模擬頁高亮，與全站入口保持一致。
    ("simulation/", ("simulation", None)),
    # 頂層
    ("flow/", ("flow", None)),  # 投資流程（2026-07-19 復活孤兒頁；頂層連結，howto 模式）
    ("mental-models/", ("mm", None)),
    ("search.html", ("search", None)),  # 搜尋（2026-07-11 新增頂層連結）
    ("index.html", ("home", None)),
]

SKIP_DIRS = {"_archived", "private"}
# 外部三 repo（+ 其 cron）擁有的 docs/ 子樹（見 .claude/notes/site-composition.md）：
#   qgm / qgm-tw → minervini-quality-backtest；briefing / weekly → morning-briefing；
#   backtest → v7-backtest。這些頁面的 nav 由各自 repo 內嵌的 canonical literal 重生，
#   本 repo 的 re-inject sweep 必須跳過整棵樹（否則會在工作區改動 400+ 支外部檔，
#   且下次外部 cron push 會覆蓋）。改 nav 時：本 repo re-inject 只動自有頁面，
#   外部樹靠 step「re-sync 三個外部 repo 的 synced literal」重生 byte-identical。
EXTERNAL_TREES = {"qgm", "qgm-tw", "briefing", "weekly", "backtest"}
SKIP_FILES = {
    "track-record/index.html",                  # 2026-12-20 個股裁決實績撤下，redirect stub -> /stock-dash/
    "jot.html",                                 # 私人餵腦框（noindex 獨立小頁，不掛站 nav）
    "six-state/index.html",                     # redirect stub -> /backtest/six_state/status/
    "backtest/six_state/status/index.html",     # live status sub-page, intentionally headerless
    # 2026-07-10 選股主控台整併：舊 4 頁折進 /cockpit/ 四分頁。
    # 這 3 個 redirect stub 與 3 個 nav-less iframe 片段一律不注入站 nav
    # （片段被灌 nav 會在 iframe 內冒出整條站選單；stub 應保持極簡）。
    "picks/index.html",                         # redirect stub -> /cockpit/#picks
    "dd-screener/pipeline.html",                # redirect stub -> /cockpit/#pipeline
    "engine/index.html",                        # redirect stub -> /cockpit/#seats
    "picks/_embed.html",                        # iframe 片段（精選榜分頁）
    "dd-screener/_pipeline_body.html",          # iframe 片段（選股流程分頁）
    "engine/_index_body.html",                  # iframe 片段（席位排序·席位總表子分頁）
    # 2026-07-10 engine 四子頁收編成 /cockpit/#seats 子分頁：
    # 舊 4 URL → redirect stub；builder 改產 nav-less _*_body 片段（供子分頁 iframe）。
    "engine/radar.html",                        # redirect stub -> /cockpit/#seats-radar
    "engine/arena.html",                        # redirect stub -> /cockpit/#seats-arena
    "engine/cards.html",                        # redirect stub -> /cockpit/#seats-cards
    "engine/scoreboard.html",                   # redirect stub -> /cockpit/#seats-scoreboard
    "engine/_radar_body.html",                  # iframe 片段（雷達子分頁）
    "engine/_arena_body.html",                  # iframe 片段（擂台子分頁·M5 對照組 PREREG 凍結）
    "engine/_board_body.html",                  # 純片段（選股看板 v2，嵌 cockpit 陣容區與擂台頁；無 html/head/body）
    "engine/_cards_body.html",                  # iframe 片段（決策卡子分頁）
    "engine/_scoreboard_body.html",             # iframe 片段（記分板子分頁）
    "engine/_research_body.html",               # iframe 片段（出場研究子分頁，2026-10-20；產生器在 v7-backtest tools/build_seat_exit_research_page.py）
    "engine/_grid_research_body.html",          # iframe 片段（全格子研究子分頁，2026-10-21；產生器在 v7-backtest tools/build_seat_full_grid_page.py）
    "engine/_replay_body.html",                 # iframe 片段（過去一年回放子分頁，2026-10-23；產生器在 v7-backtest tools/build_seat_replay_page.py）
    "long-track/_scoreboard_body.html",         # iframe 片段（實單前瞻記分板，嵌 /long-track/#live；2026-09-05）
    # 2026-08-20 研究區整併第一階段：/研究/ 群 7 頁收斂成 /t/ + /id/ 兩個主控台。
    # 3 個 redirect stub 與 4 個 nav-less iframe 片段一律不注入站 nav（原因同上）。
    "research/index.html",                      # redirect stub -> /t/#dd
    "comparisons/index.html",                   # redirect stub -> /t/#compare
    "research/synthesis/index.html",            # redirect stub -> /t/#synthesis
    "research/_body.html",                      # iframe 片段（/t/ DD 清單分頁）
    "comparisons/_body.html",                   # iframe 片段（/t/ 多股對比分頁）
    "research/synthesis/_body.html",            # iframe 片段（/t/ 期望落差分頁）
    "supply-chain/_body.html",                  # iframe 片段（/id/ 供應鏈地圖分頁；
                                                 # supply-chain/index.html 本身維持獨立完整頁，不進此清單）
    # 2026-08-23 系統群整併第一批：/long-track/ 升級四分頁主控台，
    # 3 個舊獨立 URL 改 redirect stub、3 個 builder 改產 nav-less iframe 片段。
    # long-track-w52-adaptive/leverage.html／tw-semivol.html 不在此批範圍內，
    # 仍維持獨立完整頁、照常注入站 nav。
    "long-track-w52-adaptive/index.html",        # redirect stub -> /long-track/#live
    "long-track-w52-adaptive/_body.html",        # iframe 片段（實單主系統分頁）
    "pm/index.html",                             # redirect stub -> /long-track/#positions
    "pm/_body.html",                             # iframe 片段（持倉週掃分頁）
    # 2026-09-23：/stock-dash/full.html 是 assemble_prod.py::build_full_redirect() 產出的純
    # meta-refresh redirect stub（不含 <body> 實質內容），每次 assemble_prod.py 跑都會整檔改寫
    # 回這個純版本——若不排除，site_nav.py 全站 sweep 會注入 nav，下次 assemble_prod.py 一跑
    # 又被蓋掉，兩邊互相打架、反覆造成 diff churn（比照 picks/index.html 等既有 redirect stub）。
    "stock-dash/full.html",                      # redirect stub -> index.html
    # 2026-10-21：macro_db/render.py 產的六個搬家轉址樁（meta refresh，<body> 與 </body> 同一行），
    # 不該有站頭；先前每次 sweep 都灌 nav、generator 重產又蓋掉，--check 永遠回報 6 筆待更新。
    "macro/db/an/id.html",
    "macro/db/an/my.html",
    "macro/db/an/sg.html",
    "macro/db/an/th.html",
    "macro/db/an/tradewar.html",
    "macro/db/an/vn.html",
    "sectors.html",                              # redirect stub -> /etf-dash/?view=overview&tab=sectors（2026-10-29 併入 ETF 儀表板產業分頁）
    "how-to.html",                               # redirect stub -> /flow/（2026-10-19 使用指南併入投資流程）
}


def active_for(rel: str):
    for prefix, ga in PREFIX_ACTIVE:
        if rel == prefix or rel.startswith(prefix):
            return ga
    return (None, None)


# ------------------------------------------------------------ legacy removal

STRIP_PATTERNS = [
    # canonical + all imq-nav-root header variants
    re.compile(r'[ \t]*<header class="imq-nav-root"[^>]*>.*?</header>\n?', re.S),
    # dedicated nav style blocks (canonical id= form and bare legacy form)
    re.compile(r'[ \t]*<style id="imq-nav-style">.*?</style>\n?', re.S),
    re.compile(r"[ \t]*<style>\s*\.imq-nav-root\{.*?</style>\n?", re.S),
    # dropdown toggle scripts
    re.compile(r"[ \t]*<script>\(function\(\)\{document\.querySelectorAll\('\.imq-dd-btn'\).*?</script>\n?", re.S),
    # legacy hover-nav used by earnings dailies
    re.compile(r'[ \t]*<nav class="imq-nav">.*?</nav>\n?', re.S),
    # supply-chain hub/topic header
    re.compile(r'[ \t]*<header class="site">.*?</header>\n?', re.S),
    # old six-state plain header
    re.compile(r'[ \t]*<header>\s*<div class="container hdr-inner">.*?</header>\n?', re.S),
    # tools/ wordpress-site header
    re.compile(r'[ \t]*<header class="site-header">.*?</header>\n?', re.S),
    # injected sub-nav strip (re-runs)
    re.compile(r'[ \t]*<div class="imq-subnav">.*?</div></div>\n?', re.S),
]

BODY_RE = re.compile(r"<body[^>]*>")


def process(path: Path, check=False, include_external=False):
    rel = str(path.relative_to(ROOT))
    parts = path.relative_to(ROOT).parts
    if any(part in SKIP_DIRS for part in parts):
        return "skip"
    external = bool(parts and parts[0] in EXTERNAL_TREES)
    if external and not include_external:
        return "skip-external"
    if rel in SKIP_FILES:
        return "skip"
    if rel.startswith("dca/"):  # 2026-10-13 DCA 退役：整個目錄只剩 meta-refresh 轉址樁，不注入 nav
        return "skip"
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return "non-utf8"
    # 2026-09-29 起 /t/{T}.html 多數改成轉址樁（→ /stock-dash/?t={T}#research，由
    # build_ticker_hubs.py 產出），同 stock-dash/full.html 理由不注入 nav，免得兩支腳本互相改寫。
    # 名單外仍保留完整頁的 ticker 不是轉址樁，照常注入。
    if rel.startswith("t/") and 'http-equiv="refresh"' in text[:1500]:
        return "skip"
    m = BODY_RE.search(text)
    if not m:
        return "no-body"

    stripped = text
    for pat in STRIP_PATTERNS:
        stripped = pat.sub("", stripped)

    # 外部樹只換「已有站頭」的頁面：沒有站頭的（iframe 片段、獨立狀態頁等）不能被灌 nav。
    if external and stripped == text:
        return "skip-external-nonav"

    group, item = active_for(rel)
    subnav = ""
    if rel.startswith("dd-screener/"):
        subnav = build_subnav(DD_SCREENER_SUBNAV, "/" + rel)
    elif rel.startswith("engine/"):
        cur = "/engine/" if rel == "engine/index.html" else "/" + rel
        subnav = build_subnav(ENGINE_SUBNAV, cur)
    block = full_nav_block(group, item, subnav)

    m = BODY_RE.search(stripped)
    new = stripped[: m.end()] + "\n" + block + stripped[m.end():]
    if new == text:
        return "unchanged"
    if not check:
        path.write_text(new, encoding="utf-8")
    return "updated"


def main():
    check = "--check" in sys.argv
    include_external = "--include-external" in sys.argv
    counts = {}
    issues = []
    for path in sorted(ROOT.rglob("*.html")):
        status = process(path, check=check, include_external=include_external)
        counts[status] = counts.get(status, 0) + 1
        if status in ("no-body", "non-utf8"):
            issues.append((status, str(path.relative_to(ROOT))))
    for k, v in sorted(counts.items()):
        print(f"{k:10s} {v}")
    for status, rel in issues:
        print(f"  ⚠️  {status}: {rel}")


if __name__ == "__main__":
    main()
