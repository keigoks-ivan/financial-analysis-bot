# 判斷類規則登記簿（rule ledger）

**目的**：解決規則棘輪——「每次事故 +1 條、從不刪」堆十輪必淤泥化。每條**判斷類規則**（會影響裁決輸出的規則；純 sourcing/格式/防灌水規則不登記）在此登記：生日、觸發事故、**kill condition（什麼數據出現就該刪或降級）**、歷輪審計結果。**說不出 kill condition 的判斷類規則不准新增**（見 repo CLAUDE.md 規則治理條款）。

**審計節奏**：與裁決校準同步（下一輪 2026-10；方法＝grep 報告中的規則觸發標記 × settlement forward return）。審計結果三態：`KEEP`（有救援實績）/ `TIGHTEN|LOOSEN`（方向對但門檻偏）/ `KILL`（零救援或誤傷 > 救援）。

**2026-10 校準輪（2026-10-13）已回填本表審計欄**，數據與逐列證據見 `notes/site-internal/root/_calibration_202610_draft.md`。**2026-12 下旬補一輪**：v13 以上裁決的 182 天樣本到期（最早裁決 2026-06-22 → 12-21）、v20 世代 91 天樣本成熟（約 12-17 起）、席位引擎 12 週窗到期，屆時重跑 `settle_excess.py`／`calib_v13plus.py`／`rule_audit_excess.py`／`id_autopsy.py` 並更新標為 INSUFFICIENT-DATA 的列。

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| §14 row 1-3 Hard Veto（X 訊號/矛盾未解/moat↓+≤B → 迴避） | v13 | 裁決紀律基石 | 被 veto 的名字連兩輪校準系統性跑贏（迴避組超額中位 > +10%） | **2026-10-13 審計 KEEP**：迴避組 td28 超額中位 −6.0%（n=5⚠）、h91 −8.5%（n=4⚠），未碰 >+10% 線；反例 MSTR（X 訊號，+25.7%）。row 1 的 X 未成文例外（5398.KL 案）持有人選 (b)：維持條文字面，不加「X 四子因」分軌。數據 `notes/site-internal/root/_calibration_202610_draft.md` §0-3、§4.1 |
| §14 row 6/7/7a Soft Veto（C 訊號/runway🔴/估值依賴 → ≥觀望） | v13-v14.3 | 長抱 mandate 風控 | 同上，分 row 統計 | **2026-10-13 審計 KEEP**：觸發 16／成熟 8：td28 −5.7%（n=8⚠），3/8 跑贏；未碰 kill 線，樣本薄 |
| §14 row 8 估值燈基線（🟠/🔴 → 觀望）＋「取較嚴」 | v12 | 估值紀律 | 連兩輪「row 8 觀望組」超額顯著為正且 rearm 觸發率低（＝純粹擋住複利股） | **2026-10-13 審計 KEEP**：觸發 114／成熟 96：觀望組 val 🟠/🔴 td28 超額中位 −5.9%（34/96 跑贏），未碰「觀望組顯著為正」線；全體基準 −3.8%，故不宣稱救援效益 |
| 估值燈盲點 1 救援（高確信+PEG<2+AI🟢 → 🟠救🟡） | v12.x | 結構性成長股被分位錨誤傷 | 兩輪 0 觸發，或救援放行組超額為負 | **2026-10-13 審計 KILL（SUPERSEDED @ v19）**：v13+ 結算集內僅 2 例觸發（均仍觀望，td28 −10.1%）；rule_audit 偵測器回報 0 為假零，文字重掃 v12 時代 36 份。v19 起 `val_light` 由判斷者必填，無機械救援路徑；已兩度提名候刪 |
| 估值燈盲點 3 上修救援（FY1/FY2 3 個月上修 ≥+10% → 🟠救🟡） | v14.6 | DELL 型分母過時 miss（calibration_legacy_dca_20260707） | 救援放行組超額 < 0，或兩輪 0 觸發（門檻太嚴＝重蹈 AR≥4） | **2026-10-13 審計 KILL（SUPERSEDED @ v19）**：v14.6 上線四個月 0 觸發；同上，無機械路徑 |
| row 8a 26 週漲幅位置閘（<+100% 放行 / >+150% 擋） | v14.6 | AR≥4 實檔 0 命中死閘;回溯測試錯過組 ≤+101% vs 躲掉組 ≥+178% | 邊界帶（100-150%）誤判率 > 40%，或放行組超額 < 擋下組（＝閘方向反了） | **2026-10-13 審計 KEEP（INSUFFICIENT-DATA）**：手判欄位，v13+ 僅 2 筆「進場·條件式（爆發候選）」，本輪無數據可審；row 8a 持有人拍板保留 |
| row 8b 循環衛星五閘＋位置錶族（QC-42） | v14.5 | 三軌循環軌 0 檔可執行 | 8b 進場組兩輪超額為負;或反動能閘擋下的名字系統性續漲 | **2026-10-13 審計 KEEP**：8b 觸發 55／成熟 33：td28 −9.1%（9/33）；觀望×晚循環 n=8⚠ −12.4%（2/8 跑贏，被擋名字未續漲）；進場×循環鏡頭 n=8⚠ 太薄 |
| §11.5 反偏差防線（Bear ≥20-30% / Base ≤50%，凍結） | v12.x | 誠實機率紀律 | 兩輪校準顯示 Bear 地板系統性高估下行（實現 Bear 頻率 < 押注機率一半） | **2026-10-13 審計 INSUFFICIENT-DATA**：Bear 為 5 年情境，91 天無法對帳；2027 年後再審 |
| QC-48 爆發候選冷讀（downgrade-only;spawn 失敗即降觀望） | v14.3 | AR 分子自己估的，消費端驗證 | 打回組後續超額顯著為正（critic 系統性殺對的）;spawn 失敗降級誤傷 ≥2 例 | **2026-10-13 審計 INSUFFICIENT-DATA**：隨 row 8a 保留；爆發候選 DD 僅 2 筆，無從審 |
| QC-49 裁決 hysteresis（90 天翻面須引觸發器）＋退役例外 | v14.5/v14.6 | 27% 相鄰複查翻面率＝方法論 churn;NOW 型殭屍觀望 | 承繼裁決 vs 反事實翻面的後續報酬差顯著為負（承繼在害人） | **2026-10-13 審計 KEEP**：相鄰 DD（≤90 天）71 組，翻面率 23%（七月 27%）；承繼組後 td28 −2.0%（n=51）、翻面組 +1.9%（n=11⚠），與裁決方向混淆無法做反事實；未碰 kill 線。10-06 已加 wait_for_price 例外 |
| QC-50 錯過成本反向 critic（觀望的向上反駁通道） | v14.6 | 觀望棘輪：全部 critic 單向往下＋錯過尾 3× 躲掉尾 | 兩輪 0 次升級建議被採納，或升級組超額 < 0 | **2026-10-13 審計 INSUFFICIENT-DATA**：觸發僅 1 筆（h91 −0.1%） |
| QC-51 同形狀 peer 裁決一致性對帳 | v14.6 | KLAC/AMAT/MU 同日三裁決無人對帳 | 兩輪從未觸發任何裁決修正或重審（＝純儀式）→ 降為選做 | **2026-10-13 審計 KILL**：從無觸發紀錄；v20 判斷卡已整段丟棄（`scripts/dd2/cards/_droplog_judge.md`） |
| **v17 Stage 1G 判斷層閘**（上站前、跨模型、只擋判斷級 🔴；`ddreport.py` 在快速版／散文段之前呼叫與判斷 agent 不同的模型，讀 `judgment.json`＋證據包跑 gate-checklist ①-⑦，資料級與呈現級不由本閘擋） | v17 (2026-09-05) | 事後抽查制兩度命中判斷級 🔴（2026-09-04 SNOW dry-run 的 Databricks 速度差季數／row 8↔3 分界；2026-09-05 BE 的負向證據在包內未接進判斷物），證明缺的不是「多一個 agent 重讀 80KB」而是「上站前有一個不同模型看判斷物」——位置前移到上站前，成本與事後抽查相同。**舊文保留（PREREG 破例已結案：SNOW dry-run／BE 兩度命中）**：**v16.1 移除流程內 critic gate**（QC-41／QC-48／QC-50／row 8b 由獨立冷讀 critic 改為 writer 交稿前自查表；`ddreport --v16` 兩步制＝sonnet 收資料〔`validate_evidence.py --strict` 過才准開寫〕→ Fable 一次寫完，機械閘全過即上站；驗收改為前三份上站後的流程外事後冷讀抽查，只計數不修補） | **連續 6 份 Stage 1G 首輪判斷級 🔴＝0 → 閘降為抽樣（每 3 份跑 1 份）；任一份 Stage 1G 的 🔴 經判斷 agent 對質不成立（gate_dissent）連續 3 份 ≥2 例 → 檢討 checklist 而非撤閘** | **2026-10-13 審計 KEEP；條文改寫為 v20 版本**：閘 = sonnet、單輪＋一次 patch map（紅燈一通 patch 後再閘一次，仍紅停下交人），取代 v17 的跨模型 opus 閘。49 次 run 中可解析 34 次，首輪有判斷級 🔴 者 5 次（15%），10-11／10-12 兩日即 3 例；「連續 6 份為 0」降級線未碰 |
| **J1 負向證據可追溯**（判斷 agent 對證據包內每條負向 finding 必須擇一：採納並落 `evidence_refs`，或書面不採納並填 `evidence_dismissed` 附理由；validator J1 缺項即 FAIL，不放行） | v17 (2026-09-05) | BE 事後抽查判斷級 🔴 的根因＝負向證據在證據包內、但沒接進判斷物（不是沒查到）；J1 重放基線＝BE 18／CIEN 15／CRDO 14 條負向 finding 待接線 | **連續 8 份 J1 命中的項目全部以 `evidence_dismissed` 帶過、且 Stage 1G 未再出現「證據在未接線」類 🔴 → 降為 WARN；反向若 Stage 1G 仍出現同類 🔴 ≥2 例 → J1 的判定範圍擴到 `direction="0"`** | （加一提刪一：提名 QC-17／QC-18〔`dd_prior.py` 架構性排除〕過審）　｜　**2026-10-13 審計 INSUFFICIENT-DATA**：無逐項觸發紀錄；`evidence_dismissed` 命中數待 v20 判斷物統計 |
| **退役執行（v17）**：QC-7／14／36（gen_dd_tables 同源人工核對）、QC-17／18（`dd_prior.py` 架構性排除）、QC-8（一次寫條款）、QC-2／10／24／25 的「禁自算」警語 | v17 (2026-09-05) | 這四組條文防的動作路徑在無頭三段制下已不存在：頁首／decision／dd-meta 由 `gen_dd_tables.py` 自同一份 `judgment.json` 機械生成、判斷 agent 無工具權限故無從自算、一次 Write 由程式保證。留著是教條不是紀律 | 校準輪查到 `gen_dd_tables.py` 或 validator 本身造成不同源／漏擋 → 證明 retirement 誤判，恢復原條文 | **2026-10 校準輪前先降級為腳本註解，條文保留（門檻數字全部留在 judgment-rules）**　｜　**2026-10-13 審計 SUPERSEDED @ v17**：v17 起退役，條文保留供 lineage |
| QC-7／QC-14／QC-36 同源一致人工核對（頁首儀表板／§13／附錄 A／dd-meta 的 Fwd PE・PEG・R:R・5Y 目標價須人工核對三/四處一致） | v12-v14 | 追溯登記（`references/v16/retire-candidates.md` 已提名，此處正式入簿）：多處手抄同一數字會抄歪 | （加一提刪一：配對本次新增的「v16.1 移除流程內 critic gate」）v16 起頁首／decision／dd-meta／附錄 A 皆由 `gen_dd_tables.py` 自同一份 `judgment.json` 機械生成，v16.1 兩步制下更無第二個 agent 會重抄——「抄三次可能抄歪」的動作路徑已不存在，條文是在防一個不會再發生的錯。**建議 2026-10 校準輪 KILL，降級為 `gen_dd_tables.py` 一句實作說明**；若校準查到 `gen_dd_tables.py` 本身有 bug 造成不同源，則證明 retirement 誤判，恢復人工核對條款 | **候刪提名 2026-09-04**　｜　**2026-10-13 審計 SUPERSEDED @ v17**：v17 退役；09-04 候刪提名成立 |
| QC-42 反動能硬閘（晚循環禁新建、倍數 vs 自身歷史等） | v14.1-v14.4 | 防在 blow-off 喊買 | 擋下的建立點兩輪後續報酬中位 > +20%（擋錯方向） | **2026-10-13 審計 KEEP**：觸發 16／成熟 8：觀望×晚循環 td28 −12.4%（n=8⚠），反動能閘擋下者未續漲 |
| GRP R 閘單月 −2% 一票否決（scripts/engine/grp.py） | 2026-07-04 | 寧缺勿濫 mandate | 季檢記分板：被否決席位後續跑贏保留席位（owner＝GRP 季檢，非本 skill） | **候刪提名 2026-09-02**（v2 以 −10% 否決＋遲滯取代；核心席兩個月換三席＝時機雜訊當擁有層訊號；by_shape 動能重估 n=237 中位 −6.3%／虧損率 66%）　｜　**2026-10-13 審計 SUPERSEDED @ v2**：現行為 `EPS_REV_3M_VETO`（三月上修）；單月 −2% 否決已不在程式中（09-02 候刪提名成立） |
| **v2 擁有層排序鍵** own_score＝min(G，30)＋FY1 盈餘殖利率＋(ROIC≥30 +2)−(PEG>2 −5)（scripts/engine/grp.py） | 2026-09-02 | 持有人「減少 DD、主靠 dd-screener＋價格、要選股系統」；R×P 排序挑到站內最差形狀（by_shape 動能重估中位 −6.3%）；核心席兩個月換三席 | 甲軌前 15 名 12 個月超額中位 < dd_verdict_base_rates p_clim（365d 0.582）連兩輪 → 排序鍵重審；或 v1 R 排序（arena.json score_v1）對照組同期超額顯著更高 → 撤回 | **2026-10-13 審計 SUPERSEDED @ v5**：排序鍵由 own_score 改為純上修＋tie-break（見 v5 列） |
| **v2 品質閘**（ROIC≥15∧FCF≥10；capex 週期豁免 ROIC≥25∧FCF≥0；金融另軌不判）（grp.quality_gate） | 2026-09-02 | 母體納入無 DD 名字後需機械資格閘；FCF margin 在資本週期上半場量投資強度非賺錢能力（MSFT／GOOGL／AMZN／META 全被踢） | 豁免放行組 12 個月超額 < 被擋組連兩輪（豁免方向錯）→ 刪豁免；金融另軌兩輪未建閘 → 金融名字直接排除 | **2026-10-13 審計 SUPERSEDED @ v5**：品質閘 ROIC≥15∧FCF≥10 被 v5 沿用，精神保留；本列不再獨立審計 |
| **v2 遲滯**（新席連 2 次週跑過閘；現任連 4 次不過才下；硬 veto＝DD 迴避／FY+1 ≤−10%／市值不足）（build_arena） | 2026-09-02 | 席位換手率不該高於長抱倉；替代單月 −2% 一票否決 | 遲滯保留的「觀察中現任」後續 12 週中位報酬 < 立即下席反事實連兩輪 → 縮短為 2 次；或新席延後入席的錯過成本中位 > +10% → 取消新席遲滯 | **候刪提名 2026-09-05**（B4② 降權版新增時依加一提刪一提名；審點：現任 4 次遲滯保留的觀察中席位後續 12 週報酬 vs 立即下席反事實）。2026-09-09：遲滯以排程跑次計，手動跑不寫帳本（`--ledger` 限 weekly-engine）；同日重跑冪等。 **已由 v4 席位引擎（2026-09-17）取代**：週遲滯（2/4 次）整批換成月頻輪動＋六項硬否決立即下席、空位遞補，見下方 v4 列；HYST_* 常數與相關程式碼已自 build_arena.py 移除。　｜　**2026-10-13 審計 SUPERSEDED @ v5.2**：v5.2 起每日亮燈選席，月頻輪動與遲滯機制不再存在 |
| **v2 席位需有 DD**：QGM 品質池無 DD 名字可入母體、可列『可選但先不入席』隊列，不得入席／候補、不計遲滯（build_arena） | 2026-09-08 | 單年成長（yfinance FY1→FY2）與三年 CAGR（Koyfin）兩把尺不等長，封頂 30 讓單年基期效應直接拿滿分；2026-09-08 VRTX／INCY 以 33 分擠掉 LLY（27.2，三年口徑） | 隊列名字 60 天內從未被跑 DD → 無節流價值，降級為純顯示；或校準輪發現被擋在隊列的名字 12 週中位報酬跑贏同期席位 ≥ +10 個百分點連兩輪 → 撤回、改為單年成長封頂 20 的折衷版 | **KILLED 2026-09-09**（持有人拍板：未來不會每檔跑 DD，席位資格不能綁 DD 存在與否；量級落差問題本身沒變，改用「成長是不是三年期」當資格線，見下一列 v3 席位資格） |
| **v3 席位資格**：品質閘 ∩ 三年成長預估（Koyfin）必備 ∩ 市值 ∩ 位置；核心席需耐久（五年 ROIC 平均 ≥15% 或 QGM 五年穩定度 ≥75%）；DD 選配，迴避仍 veto（scripts/engine/grp.py `quality_gate`/`grp_route`、`build_arena.py` seat_universe） | 2026-09-09 | 持有人拍板：未來不會每檔都跑 DD，席位資格不能綁 DD 存在與否——KILL 上一列「v2 席位需有 DD」，改回 v2 設計初衷的母體構成（DD 池 ∪ QGM 品質池 ∪ 快審卡），但把「有沒有 DD」換成「成長是不是三年期」當入席資格線（單年 FY1→FY2 與三年 FY1→FY3 CAGR 兩把尺不等長的量級落差問題不變，只是換一個可證偽、不綁 DD 存在的資格條件）；核心席另加耐久判定（五年 ROIC 平均或 QGM 五年穩定度），取代原本的 DD 角色/護城河字母路由——DD 角色標籤降為純顯示（role_mismatch 對照用），不再決定軌別；DD 迴避仍是硬 veto，觀望／進場僅供角色標籤參考，180 天新鮮度規則與 B4② 遲滯降權不變 | **無 DD 入席名字 12 週中位報酬落後同期有 DD 席位 ≥10 個百分點連兩輪 → 恢復 DD 必備；或無 DD 席位觸發證偽／迴避的比例 ≥ 有 DD 席位兩倍 → 同上** | **部分由 v4 席位引擎（2026-09-17）取代**：耐久判定（OR 邏輯）、DD 選配、三年成長必備等精神保留並沿用；成長門檻本身對 durable_5y=True 放寬到 10%（v3 原為單一 15%），見下方 v4 列。　｜　**2026-10-13 審計 SUPERSEDED @ v5**：見該列既有註記；成長門檻 v5.2 統一 15% |
| **v4 席位引擎**（2026-09-17）：成長閘三年期必備，durable_5y 者門檻 15%→10%；上修否決改看三月上修（FY 加權 0.2/0.3/0.5）≤−5%（FY+1 單月 ≤−10% 僅缺值 fallback）；新增硬否決（quality_veto_level==拒絕／decline_signal_light==⛔／DD 迴避 180 天內）；過熱（12-1 月動能 >150%，缺值 fallback 26 週 >80%）不再是資格閘，只排除核心候選；頂點（roic_vs_5y_x ≥1.3）純顯示不排除；own_score 改五個百分位（三月上修／12-1 月動能／成長封頂 30／品質／盈餘殖利率）在 ELIGIBLE 集合內平均，品質＝FCF/淨利與稀釋率百分位平均、incremental_roic_pct ≥15 者免計 FCF/淨利；無產業/主題集中度上限；週遲滯（2/4）換成月頻輪動——每月第一次 `--ledger` 跑整批重選，期間僅六項硬否決（迴避／拒絕／⛔／三月上修 ≤−5／市值不足／連兩週跌破 52 週線）可下席，空位遞補（`scripts/engine/grp.py` `grp_score`/`own_score_v4`/`timing_lamp`、`scripts/engine/build_arena.py` `rotate_roster`/`hard_veto_v4`） | 2026-09-17 | 席位跟著換 7/4→9/17 核心 −3.8%／核心＋衛星 −8.4% vs SPY +1.2%；首批 B&H +1.0%；10 週 23 檔坐過 10 席——換手率遠高於長抱倉定位，週遲滯在保護雜訊而非訊號；同批把三月上修取代 FY+1 單月（更抗雜訊）、過熱與頂點分離（過熱是「該讓時機燈接手」，頂點是「賺得比五年均值快」的健康訊號，回溯 NVDA／CLS 皆頂點仍穩居核心候選前 5 佐證兩者不可混用同一否決） | 12 週席位中位報酬落後 SPY ≥5 個百分點，連兩次月度輪動 → 檢討排序公式或月頻節奏；或月換手 > 5 檔連兩月 → 硬否決條件過鬆，收緊；或頂點（peak）不排除核心候選這條在下一輪校準顯示頂點組跑輸非頂點核心組 ≥2 次 → 恢復頂點排除核心候選 | **部分由 v5 席位引擎（2026-09-17 同日再改，見下方列）取代**：own_score 五百分位排序降為僅供「v4 對照」tooltip 顯示，不再是排序鍵（v5 改用上修單一變數＋tie-break）；月頻輪動機制（`rotate_roster`／整批重選）沿用，但核心改為「池前 5」，不再用 `core_candidate`／過熱排除概念；六項硬否決追加融券高為第七項。　｜　**2026-10-13 審計 SUPERSEDED @ v5**：見該列既有註記 |
| **v4.1 融券比 >10% 只能衛星**（2026-09-17）：short_interest_pct_float > 10% → high_short_interest=True，比照 overheated 待遇——不進 own_score 排序、不是資格閘，只排除核心候選資格（衛星照樣能坐）；內部人買賣（insider_net_buy_3m／insider_signal）全程只是 build_arena 席位表的備註 badge，不是排序因子、不是資格閘（`scripts/engine/grp.py` `grp_score`／`scripts/engine/build_arena.py` `row_dict`） | 2026-09-17 | 持有人拍板加兩個 Koyfin 籌碼面欄位（融券占流通股比、內部人淨買賣 3M）進 dd-screener 與席位引擎；依據＝高融券預測低報酬的學術證據集中在尾巴（>10-20% 流通股），大型優質股母體內 1-3% 的差異是雜訊，故不進排序、只當核心候選排除條件 | 融券高組（high_short_interest=True 的衛星席）12 週中位報酬 ≥ 未標記席位，連兩次月度輪動 → 撤回此旗標（改回純顯示，不排除核心候選） | **已由 v5 席位引擎（2026-09-17，見下方列）取代**：融券高從「只排除核心候選」升級為整體資格閘排除——v5 沒有衛星軌可以收留，`grp_score()` 新增 `veto_high_short_interest`，`pass` 直接反映排除。　｜　**2026-10-13 審計 SUPERSEDED @ v5**：見該列既有註記：融券高升級為整體資格閘 |
| **v4.1 基期效應＋循環股守門**（2026-09-17）：成長閘與 own_score 的 g，若 FY1→FY2 因低基期跳增（>1.6x）且 FY2→FY3 成長 <20%，改用 FY2→FY3 成長率取代三年 CAGR（`_base_effect_growth()`，同時作用於 `grp_score` 與 `own_raw`）；循環股守門＝毛利率四點跨距 >20pp 或資本支出佔營收 >15%（cyclical）且 PEG（live_peg 優先，fallback peg）<0.3（cycle_guard）時，own_score_v4 的成長分位／盈餘殖利率分位封頂 50（`scripts/engine/grp.py` `own_raw`／`own_score_v4`） | 2026-09-17 | DD 技能既有機械規則搬進引擎，不新創判準。實測：MRK（2.75→9.55→10.62）三年 CAGR 幾何平均虛高，FY2→FY3 只有 +11.2%，校正後 g≈11.2% 只能靠 durable 10% 放寬過關；MU（73.4→156.3→171.6）FY2→FY3 只有 +9.8%，校正後直接跌出成長閘；NVDA（9.31→15.61→21.06，FY2→FY3 +34.9% ≥20%）未觸發，證明門檻方向正確（basis 是「FY2→FY3 是否夠快」而非「FY1→FY2 是否夠快」） | 基期校正組（base_effect=True 且因此跌出成長閘或降級的名字）12 個月後 FY2→FY3 實際成長顯著優於校正值（校正方向錯，原三年 CAGR 才是對的）連兩輪 → 撤回，復歸原始三年 CAGR；或循環守門組（cycle_guard=True）12 週中位報酬 ≥ 未觸發組連兩輪 → 撤回封頂邏輯 | **部分由 v5 席位引擎（2026-09-17，見下方列）取代**：基期效應（`_base_effect_growth()`）本身不變，仍作用於成長閘；循環股守門的百分位封頂降為僅供「v4 對照」tooltip 沿用，不再影響 v5 實際池排序（`grp.pool_sort_key()` 純上修＋tie-break，無百分位可封頂）。　｜　**2026-10-13 審計 SUPERSEDED @ v5**：基期效應仍作用於成長閘；循環守門百分位封頂已不影響 v5 池排序 |
| **上修改為財報後錨定**（2026-09-17）：`eps_rev_3m_pct`（own_score 排序輸入＋三月上修否決線）固定 ~90 天日曆 baseline 改成每檔認自己的財報日——`build_dd_screener.py` 新增 `get_earnings_calendar()`（`data/earnings_calendar_cache.json` 持久快取，`yf.get_earnings_dates()` 同既有手法）算出 `last_earnings_date`/`next_earnings_date`，`pick_strictly_before_baseline()`（純函式）在 canonical 月度 snapshot 中挑 snapshot_date 嚴格早於該檔財報日的最新一筆當 baseline，`_compute_eps_rev_since_earnings()` 逐字重用 `_compute_fy_eps_revision()` 與拆出的 `_fold_eps_rev_fy_weighted()` 算出 `eps_rev_since_earnings_pct`／`eps_rev_since_earnings_baseline_date`／`eps_rev_anchor`（"earnings"/"calendar_3m"）／`eps_rev_since_earnings_days`；查無合格 baseline（未進入本輪財報季）退回 `eps_rev_3m_pct`。`grp._revision_anchor()` 統一 own_raw()／grp_score() 上修否決要讀哪個值，`EPS_REV_3M_VETO=-5.0` 否決線本身不動；`build_arena.py` 席位表欄「三月上修%」改標「財報後上修%」＋新增「下次財報」欄（`scripts/engine/grp.py` `_revision_anchor`/`own_raw`/`grp_score`、`scripts/build_dd_screener.py` `get_earnings_calendar`/`pick_strictly_before_baseline`/`_compute_eps_rev_since_earnings`、`scripts/engine/build_arena.py` 席位表渲染） | 2026-09-17 | 固定日曆窗對報告日期分散的母體不公平：早報者的上修動能一個月後就因日曆理由過期出窗而假性歸零，晚報者反而卡在接近零，兩者不是同一把尺——2026-09-17 sanity 驗證 NVDA（財報 08-26，2026-08 快照 08-28 反而晚於財報日 2 天、正確被跳過改用 2026-07）與 DELL（財報 09-01，晚於 08-28、正確採用 2026-08）兩個邊界案例證實 picker 的「嚴格早於」規則有效攔下會混入財報後修正的快照 | 兩次月度輪動下來，若拿舊制日曆三個月排序重算會產生更好的 12 週席位報酬（財報錨定反而是雜訊） → 撤回，`own_raw()`/`grp_score()` 退回 `eps_rev_3m_pct`；或財報錨定組（`rev_anchor=="earnings"`）12 週中位報酬顯著落後日曆錨組，連兩輪 → 同上撤回 | **2026-10-13 審計 INSUFFICIENT-DATA**：v5 於 2026-09-17 上線，kill 看兩次月度輪動後 12 週，窗未到（最早 12-10） |
| **時機燈日更、席位月更**（2026-09-17）：`build_arena.py --lamp-only` 唯讀重算既有席位／候補的時機燈與倉位（above_w52／p_label／dist_hi／price／overheated／lamp／action），不重跑選股或月頻輪動、不寫 `arena-ledger.json`；掛進 `daily-taipei-morning.yml`（實際排程班次）Step 1 之後，`weekly-engine.yml` 的 `--ledger` 跑次維持不變（仍是唯一會寫帳本、推進月頻輪動時鐘的路徑） | 2026-09-17 | 燈的原料每天動、燈一週才算一次，最多落後 6 天——`docs/stages/data/lamp.json`／dd-screener `timing.*`／`ma.*` 本來就跟著 `daily-taipei-morning.yml` 每日更新，但過去只有 `weekly-engine.yml` 的 `--ledger` 跑次會讀進來重算燈號 | `--lamp-only` 日更燈號與下一次 `--ledger` 週跑重算的燈號連續 4 週出現方向性分歧（同一席位日更綠燈、週跑紅燈或反之）→ 表示日更用的 P 閘/overheated 計算與週跑不同步，撤回、改回燈號只跟週頻走；或日更燈號從未改變任何一席的顯示值連續 8 週（原料事實上未日變）→ 降級為裝飾，改回純週更 | **已由 v5「daily 全量重跑」取代**（見下方 v5 席位引擎列／`build_arena.py` 檔頭 `--daily` 段）：`--lamp-only` 窄流程（只刷時機燈，不重算池/排序）已刪除，`--daily`（`--lamp-only` 保留為向下相容別名）改呼叫與無旗標相同的完整計算路徑，因為 v5 池排序本身夠便宜，沒有必要只刷一部分欄位。　｜　**2026-10-13 審計 SUPERSEDED @ v5**：見該列既有註記：`--lamp-only` 已刪 |
| **v5 席位引擎：品質派資格 × 上修排序 × 歷史新高板機（2026-09-17）**：資格改一次到位的「品質派」——品質閘（ROIC≥15∧FCF≥10，或 ROIC≥25∧FCF≥0 資本週期豁免）×三年成長（Koyfin FY1→FY3 CAGR≥15%，耐久者 10%）×站上 52 週線×耐久一致性（`grp.durable_5y_v5()`：QGM 五年穩定度≥75%，OR Koyfin 五年平均∧三年平均∧現值三者皆≥15%——不再是單一數字的五年均值，一次性獲利撐高五年均值但三年/現值已退燒的名字不再算耐久）；財報後上修≤−5%（缺財報錨定退回三個月）／體質拒絕／衰退⛔／DD 迴避／融券占流通股比>10% 皆整體排除（v5 起無衛星軌可以收留，融券高與耐久都從「只排除核心候選」升級為「整體資格排除」，`grp_score()` 新增 `veto_high_short_interest`）。排序徹底簡化：池＝資格全過名字中財報後上修≥+5%（`grp.in_pool()`）者，池內依上修（財報後錨定，缺值退回三月）降冪排序，同值 tie-break `implied_growth_pct`、再 tie-break 盈餘殖利率（`grp.pool_sort_key()`）——過熱、頂點、循環、稀釋率等 v4 五百分位排序鍵全數退出排序，only 保留 own_score_v4() 五百分位平均一輪供「v4 對照」tooltip，不影響排序。板機换成距歷史新高：`timing_lamp()` 全面改讀 `ma.dist_ath_pct`（還原權息全歷史最高收盤，`build_dd_screener.compute_ath_highs()`，`data/ath_cache.json` 7 天 TTL＋每日高水位刷新，全歷史查詢失敗時 fallback `high_5y_daily_price` 並標 `ath_source="5y"`）與 200 日線——綠＝距新高≥−3%且站上 200 日線；黃＝−10%~−3%；紅＝距新高<−10%或跌破 200 日線；橘（過熱，12-1 月動能>150%）需同時滿足綠燈級距離才降級半倉，否則按原距離判黃/紅；RS 與生命週期階段降為 tooltip 資訊。核心＝池前 5，月頻輪動機制不變（`rotate_roster()`：每月第一次 `--ledger` 跑整批重選，期間僅七項硬否決（原六項＋融券高）能讓現任核心席下席，空位由池遞補，`hard_veto_v5()`）；衛星軌整個取消——沒卡進核心前 5 的池成員叫「等待池」，依時機燈分「②可買（綠/橘燈）」與「③等待池（其餘）」兩段顯示，資格全過但上修未達 +5% 的名字進收合區「④品質過閘、上修未達 5%」供複審不進池。`arena.json` 的 `sat_seats` key 保留向下相容，內容改成整個等待池（每列帶 `track:"pool"`）。`build_arena.py --daily`（`--lamp-only` 保留為向下相容別名）取代 v4 的窄流程「只刷時機燈」：全量重跑資格/池/排序/時機燈/距歷史新高，但不寫 `arena-ledger.json`——核心席名單仍從帳本 `roster.core` 讀，現任核心席命中硬否決本次即顯示替換，下一次真正的 `--ledger` 排程跑次才落帳（`scripts/engine/grp.py` `durable_5y_v5`/`pool_sort_key`/`in_pool`/`timing_lamp`/`grp_score`、`scripts/build_dd_screener.py` `compute_ath_highs`／`enrich_ticker` 耐久判準改版、`scripts/engine/build_arena.py` `select_fresh_roster_v5`/`hard_veto_v5`/`rotate_roster`/主流程池建構） | 2026-09-17 | 持有人拍板 thesis「品質派 ∩ 獲利上修 ∩ 突破還原權息歷史新高」：品質是資格門檻，獲利上修才是排序的唯一依據，價格動能整個退出排序，買點訊號收斂成單一變數——突破還原權息歷史新高；依據為買方實務慣例（Polen/Fundsmith/Jensen 一類的品質派管理人把品質當篩選閘而非排序因子、Driehaus 一類的動能/成長管理人把盈餘上修當核心排序訊號、52 週高效應〔George & Hwang 2004〕的學術實證）與 2026-09-17 同日校準：v4 的五百分位排序把上修、動能、成長、品質、殖利率五個異質變數硬拗成一個分數，稀釋了驗屍證明最強的單一訊號（上修）；耐久若只看五年均值會被一次性獲利誤判，需要三年均值與現值同時達標的一致性檢驗 | 兩輪月度輪動下來，v4 的五百分位排序（`own_v4` 對照分）在 12 週席位報酬上系統性跑贏 v5 的純上修排序 ≥5 個百分點 → 檢討是否恢復多因子排序；或「可買」清單連續 8 週掛零（SPY 同期創新高）→ 距歷史新高 −3% 的綠燈門檻過嚴，考慮放寬到 −5%；或耐久一致性判準（三點皆需 ≥15%）造成池規模較 v4 耐久判準萎縮 ≥50%（樣本枯竭）→ 放寬為兩點即可 | **2026-10-13 審計 INSUFFICIENT-DATA**：v5 09-17／v5.2 10-09 上線，12 週席位報酬窗未到（最早 12-10）；無逐期席位快照可機械審 |
| **v2 乙軌雙守門**（峰頂：12M >+150% 或 26W >+80% 只列候選；共識路徑下彎：FY+2 EPS < FY+1 不上正式榜）（build_picks） | 2026-09-02 | 2026-09-01 正式榜 5 席 4 席晚循環指紋（SIMO 榜上、DD 觀望、−24%）；8299.TW 共識 FY27 −29% 仍上榜 | 被守門擋下組後續 6 個月中位 > 放行組連兩輪（守門方向錯）→ 撤；兩輪 0 觸發 → 裝飾，刪 | **2026-10-13 審計 SUPERSEDED @ 2026-09-17 爆發組退役**：`build_baofa()` 已刪，規則無呼叫路徑（本簿 197 行已記） |
| **v2 乙軌品質閘缺值處置**（cyclical-track `moat_grade` 缺值＝不通過、另列 `moat_missing` 候選，不進 qualified／正式榜；build_cyclical_track.passes_moat_floor） | 2026-09-03 | 翻 `--include-non-dd` 前待決項；缺值視為通過等於讓無 DD 名字繞過護城河閘（v2 品質閘精神＝母體納入無 DD 名字後需機械資格閘）。命中率：旗標目前關閉，252 檔 moat_grade 皆非空，現刻 0 命中＝預埋 | 翻旗標後兩輪校準 moat_missing 組 12 個月超額中位 > qualified 組（缺值不是風險訊號）→ 改回視為通過或降為燈號；翻旗標後兩輪 moat_missing 恆為 0 → 裝飾，刪 | **2026-10-13 審計 INSUFFICIENT-DATA**：kill 看 12 個月超額，窗未到 |
| **v2 遲滯 B4② 降權**：DD ≤180 天且裁決觀望之現任席，下席門檻 4→2 次（build_arena `HYST_INCUMBENT_FAILS_WATCH`） | 2026-09-04 | 回溯考卷：席位層規則只命中 FIX 一檔；DD 池全體 miss 組（觀望但後續漲）8 檔中位 +39% vs save 組（觀望且後續跌）112 檔中位 −10.5%——miss 尾巴太肥不硬擋，故降權（4→2 次）不硬擋（不做 veto） | (a) 被提早下席（2 次觸發下席）的觀望現任席後續 12 週中位報酬 > 同期保留席位（未降權組）中位，連兩輪 → 撤回降權、復歸 4 次；(b) 兩輪校準 0 觸發（無現任席在 DD 觀望期間連 2 次不過閘）→ 裝飾，刪 | **候刪提名 2026-09-09**（v3 席位資格新增時依加一提刪一提名；審點：DD 選配後有 DD 觀望裁決的現任席覆蓋面縮小——大量席位可能根本沒有 DD、不落入這條規則的適用範圍——本規則的實際觸發率與救援效果是否還撐得住一條獨立降權規則，或該併回一般 4 次遲滯）　｜　**2026-10-13 審計 SUPERSEDED @ v5.2**：程式內已無 `HYST_INCUMBENT_FAILS_WATCH`；09-09 候刪提名成立 |
| **實單主系統規則鏈**（W52 單線閘門 × 自適應 σ_t(756 日中位數) × cap 1.5 真波動率目標 × 執行層 A2；美股 QQQ/SMH、台股 0050/2330；`update_long_track_w52_adaptive.py`） | 2026-07-17 凍結，2026-07-18 實單 | 樣本內迭代第一圈（score5→W52 是看了樣本內診斷後的選擇），頁面自承非先驗；上線後只在四腿驗證過 | (a) 跨標的證偽（`v7 docs/W52_Adaptive_OOS_Spec.md`）pass rate <40% 或 Calmar 比全窗中位數 <1 → kill 訊號；(b) 保險價格比較（`Insurance_Premium_Comparison_Spec.md`）於 2010 後主窗 A 未兩向勝稀釋 B&H → 純深熊保單；(c) bootstrap（`Adopted_System_Bootstrap_Spec.md`）p_B <0.60 → 過尺是運氣；任一觸發＝持有人 10 月回顧點提前檢討，不自動停單。**2026-09-15 修訂**（持有人拍板，見 `notes/site-internal/root/_live_w52_ma_switch_and_redesign_20260915.md`）：股票腿改成「cap 1.5 ＋ 日線均線確認（1% 遲滯）」——五條件（收 > MA60／MA120／MA200＋MA120／MA200 斜率向上 lag 20）全對 cap_eff=1.5、否則退回 1.0，三個價格條件各加 1% 遲滯；理由＝持有人自陳實單上線後跌中還開槓桿曾想手動減碼，把「不在跌中借錢」寫進規則比事後偷偷減碼誠實。回測（v7 `w52_adaptive_ma_confirm_lag20_buf1.json`）：美股年化 14.1%→13.9%、MDD −23.7%→−23.0%、跌中持有超過 100% 天數 591→369；台股年化 23.3%→22.7%、跌中槓桿天數 339→170。同日另測階梯上限、分數乘法、100% 以下退場，皆更差，不採用（`run_w52_adaptive_ma_ladder.py`）。舊規則（無均線層）降為唯讀影子 `noma.html`（前身 `update_long_track_w52_adaptive_ma_confirm.py`）。新增 kill condition：**(d) 均線層 kill**：自 2026-09-15 起前瞻 250 個交易日，若實單（含均線層）年化落後舊規則影子超過 3 個百分點，且「跌中持有超過 100% 的天數」沒有少於舊規則影子的一半 → 均線層撤回，實單復歸舊規則。**(e) 抖動 kill**：任一腿 60 個交易日內 cap_eff 翻轉 ≥ 6 次 → 遲滯參數送 10 月回顧點檢討；連兩季 → 均線層撤回。檢查點：2026-10 回顧點與其後每季，與既有 (a)(b)(c) 一起看。 | **2026-09-05 (a) 觸發**：34 檔 pass 29.4%（Wilson CI 17–46%）、Calmar 比中位數全窗 0.90／H2 0.66、2010 共同窗 23 檔僅 XLK、XLY >1；同日 (b) **未觸發**：QQQ/SMH 2010 起 A 17.4%/−23.7 兩向勝稀釋（k=0.72 稀釋 MDD −30、k=0.56 稀釋 CAGR 13.9），台股同。合讀＝規則不普遍、edge 來自高波科技標的 2022 型慢熊；**同日 (c) 觸發**：價格路徑 bootstrap（L=63，n=1000）p_B 美 0.514／台 0.427（<0.60＝過尺是運氣）；補充敏感度 L=126／252／504 美 0.62／0.69／0.81、台 0.53／0.67／0.73，p 隨 block 單調上升＝edge 依賴多年期持續性、即便保留兩年結構仍未達 0.90。**(c) 方法依賴補記**（`Regime_Bootstrap_Spec.md`）：整段牛熊重抽 R 美 0.955／台 0.925（但熊段可堆疊、B&H 中位 MDD −67% 偏袒閘門）、R-alt 0.66／0.66（強制接復原段、偏袒 B&H）、**中性 R-cycle（整循環重抽，B&H 中位數與真實幾乎相同）0.776／0.734＝邊際帶**。(c) 的誠實讀法＝「edge 依賴 regime 持續性；保留真實循環結構時證據中等（0.7–0.8），不保留時為運氣」。是否改記由持有人決。慢熊 base rate（`Slow_Bear_Base_Rate_Spec.md`）：每十年 0.87 次、十年內至少一次 58%、1990 後未減。三條 kill condition 觸發兩條，持有人 10 月回顧點提前檢討（不自動停單） |
| 台股籌碼五指標預測未來 60 日報酬（外資台指期淨未平倉比／融資餘額 60 日變化／外資現貨 60 日淨買占成交比／賣權買權未平倉比／大額交易人前十大淨部位比；20／80 百分位分組；v7 `docs/TW_Chips_Forecast_Prereg.md`、`results/tw_chips_forecast/`；頁面 `/tw-chips/` 底部「已檢定」區塊） | 2026-10-17 事前登記 v7 a1cc5d7 | 持有人問籌碼能不能預測下一季、能否疊加 W52 引擎；前車之鑑：貪婪／恐懼溫度計、NFCI 疊加、OWN02 皆不通過 | 重提須另開事前登記，不得沿用本次看過的方向，且本輪五次檢定計入多重比較；頁面「測過、沒有預測力」區塊永久保留 | **2026-10-17 結果：全部不通過**，頁面層零個通過、未跑引擎疊加。B 融資餘額 60 日變化驗證期 +13.1 個百分點，但安慰劑 p=0.0665 未過 Holm 門檻 0.0125，W52 之上低組只有 21 個日觀測；A 驗證期高組僅 18 個日觀測，判樣本不足；C／D／E 建立期與驗證期方向相反（驗證期 −7.6／−13.0／−6.4 個百分點） |
| GRP G 閘成長門檻（FY1→FY3 EPS CAGR ≥15%；scripts/engine/grp.py） | 2026-07-04 | GRP mandate：發現力驗屍證明贏家先現於高成長×修正欄；門檻承自漏斗五條件閘 | 邊界帶（CAGR 10–15%）被擋組後續 12M 超額中位 > 放行組，連兩輪（門檻過嚴誤殺）；或全樣本 G 通過與否與後續超額無單調關係（成長軸無資訊量）→ 降門檻或降為排序因子 | **2026-10-13 審計 INSUFFICIENT-DATA**：無席位報酬資料；v5.2 統一 15% 後邊界帶待 2026-12 重算 |
| GRP P 閘位置門檻（站上 52 週線＋未過熱；scripts/engine/grp.py） | 2026-07-04 | 與指數部同一條趨勢紀律：不接刀、不追 blow-off；避免另發明個股時鐘 | 兩半邊分開統計：「跌破 52 週線被擋組」或「過熱帶被擋組」任一組連兩輪超額中位 > 放行組（該半邊方向錯）→ 只降級錯的半邊，不整閘連坐 | **2026-10-13 審計 SUPERSEDED @ v5.2（P 閘）**：位置半邊已由 v5.2 亮燈（距新高 ≥−10% 且站上 200 日線）取代；無席位報酬資料 |
| ID conviction pill 公式（high 需 §9 ≥2 🔴 且 falsification >2σ;industry-analyst） | v2.x | conviction 機械化防灌 | high/mid/low 分級與後續籃子超額無單調關係連兩輪（偽精確無資訊量）;或單純 play 產業被公式壓 mid 的誤判 ≥3 例 | **候刪提名 2026-09-03**（v4.0 起 §9 編號與公式皆不存在於 skill，conviction 改由 writer 判斷＋critic 抽查 D1–D13；公式已無執行點）　｜　**2026-10-13 審計 KILL（SUPERSEDED @ v4.0）**：公式已不存在於 ID skill v4.0（09-03 候刪提名成立）。參考：conviction high h91 +2.4%（n=47）／mid −5.2%（n=24） |
| ID T1 來源占比 floor 分型（industry-analyst；macro／cloud／space 45%，其餘 60%，取代舊統一 60%） | v2.0，分型改版 v4.0 (2026-09-03) | 來源紀律；v3.0 首發 cloud 主題固定 60% 造成 36% 系統性卡稿 | 分型後 45% 組別本身仍系統性卡稿（T1 供給客觀不存在），或 60/45 分界與後續 ID 校準命中率無相關 → 廢除分型改回統一值或降為警語 | **2026-10-13 審計 INSUFFICIENT-DATA**：無命中率指標可算 |
| ID sd_verdict 三選一反騎牆＋split 出口（industry-analyst） | v2.5 | 反騎牆強迫裁決 | split 佔比連兩輪 >30%（出口被當變相騎牆用） | **2026-10-13 審計 KEEP**：sd_verdict 分布 balanced 42／shortage 40／split 12／surplus 1，split 佔 12.6%，低於 30% 線 |
| ID priced_in 落欄＋獵場鍵第四條件 priced_in ≠ high（industry-analyst v2.6） | 2026-07-08 | calibration_id：shortage×PhaseII 勝率 7/25，缺 priced-in 軸 | priced_in=high 的 shortage 籃子兩輪跑贏 priced_in=low（軸方向反了）;或兩輪全樣本 priced_in 與後續超額無相關 | **2026-10-13 審計 INSUFFICIENT-DATA**：priced_in 僅 15 份有值、上線 <6 週、無 low 對照組 |
| QC-52 DD↔ID 對帳（事實先讀結論後對;sd_verdict 只當事實錨;Phase II 打折） | v14.8 (2026-07-08) | calibration_id_20260707：shortage×PhaseII 勝率 7/25 | Phase II 打折連兩輪無差別（ID 時鐘已修準）→ 移除打折 | **2026-10-13 審計 KEEP；v20 判斷卡已丟棄，待補回最小版——DD skill／判斷卡改動交 Codex，本輪不改**：shortage×Phase II 超額 −7.5%（h91，7/24 跑贏，七月 7/25），打折仍被數據支持；kill 線（兩輪無差別）未碰 |
| v14.9 判斷反萃取三件套（§12.4b 三檢：分母爭議/證據 L1-L3/steelman;§13b' 成功但劣化;§11 多尺矛盾） | v14.9 (2026-07-08) | 強模型 override 動作固化（ORCL/SNOW/TSLA/MU 四原型），防弱底座退化成合規清單 | 兩輪校準顯示三檢/13b' 從未改變任何裁決（純儀式）→ 逐項降為選做;或被三檢改變的裁決後續超額更差（程序在幫倒忙） | **2026-10-13 審計 INSUFFICIENT-DATA**：無逐條觸發日誌，無法審計；v20 判斷卡已大幅重編，是否被丟棄待逐條核對 |
| QC-53 DD 情境判斷手冊（32 條，references/judgment-playbook.md）＋§14 四問＋§12 拓撲/三元歸因 | v14.10 (2026-07-08) | 18 份 DD 系統性挖掘（四 agent 去重），情境觸發式防注意力稀釋 | 逐條審計：觸發後從未改變裁決/倉位/觸發器的條目降選做或刪;整本兩輪零影響 → 廢除 QC-53 | **2026-10-13 審計 INSUFFICIENT-DATA**：無逐條觸發日誌，無法審計；v20 判斷卡已大幅重編，是否被丟棄待逐條核對 |
| ID 情境判斷手冊（20 條，industry-analyst references/judgment-playbook.md，Gate 14） | v2.7 (2026-07-08) | 5 份高密度 ID 反萃取（過剩改道/敗局劇本化/錯殺型分歧等） | 同上逐條審計制 | **2026-10-13 審計 INSUFFICIENT-DATA**：無逐條觸發日誌，無法審計；v20 判斷卡已大幅重編，是否被丟棄待逐條核對 |
| id-review V2-12~15（機器欄同步/熱產業時鐘施壓/kill 防呆/手冊實答抽查） | v1.6 (2026-07-08) | 守門員落後受檢對象三代＋校準教訓武器化（shortage×PhaseII 7/25） | 兩輪 critic 記錄顯示某條從未抓到任何 finding → 該條降選做;V2-13 若 ID 時鐘已修準（Phase II 失效格消失）→ 降級 | **2026-10-13 審計 INSUFFICIENT-DATA**：無逐條觸發日誌，無法審計；v20 判斷卡已大幅重編，是否被丟棄待逐條核對 |
| 對比判斷手冊（18 條，multi-stock-comparator references/judgment-playbook.md） | v1.9 (2026-07-08) | 6 份 MS 報告反萃取（對比特有邏輯：opportunity-cost 鏈/便宜法醫學/原版勝複製版等） | 同 playbook 逐條審計制（觸發後從未改變排序/推薦 → 降選做） | **2026-10-13 審計 INSUFFICIENT-DATA**：無逐條觸發日誌，無法審計；v20 判斷卡已大幅重編，是否被丟棄待逐條核對 |
| 供應鏈瓶頸兩層制（機械層＝替代難度×終端封鎖值 對帳 curated T0-T2;cartographer v1.1） | 2026-07-09 | 「最有價值最稀缺」缺跨鏈聚合＋小產業防偏誤（封鎖值用終端市場非節點規模） | 兩輪複審顯示機械提名 0 條被編輯層採納（純噪音）→ 機械段降為 console 輸出;或機械分與後續單點事件（斷供/認證突破）無相關 | **2026-10-13 審計 INSUFFICIENT-DATA**：無機械指標，待供應鏈地圖複審記錄 |
| macro §0 stance 三選一反騎牆＋§7 證偽表強制（macro-analyst v1.0） | 2026-07-08 | 生於短期轉折判死裁決後；防 macro 報告淪為不可證偽的騎牆散文 | stance 與後續 6M 風險資產實際方向連兩輪無相關（stance 無資訊量）→ 降為純敘事欄;或證偽表 kill metric 兩輪從未被查核（純儀式） | **2026-10-13 審計 INSUFFICIENT-DATA**：macro 報告 2026-07 起，6 個月窗未到（2027-01） |
| macro-analyst skill 本體（tool-level；描述器紀律＝禁擇時禁買賣指令） | 2026-07-08 | 系統缺總經深度研究層（描述器三頁只有資料層無敘事層） | 90 天內產出報告無任何 DD §11.5／ID／regime editorial／用戶決策討論實際引用 → skill 降級或砍（automatable ≠ valuable） | **2026-10-13 審計 INSUFFICIENT-DATA**：macro 報告 2026-07 起，6 個月窗未到（2027-01） |
| 宏觀投資時鐘機械層（G×I 兩軸七序列→象限，build_macro_clock.py，PREREG 凍結） | 2026-07-10 | 54 年雙窗驗證：唯一過時滯訊號＝滯脹象限傷股票（+0.7%／−2.2% vs 他象限 +8~14%）、次強＝過熱商品；四象限完整輪動不成立 | 下輪審計滯脹象限股票條件劣勢消失（時滯後滯脹股票 ≥ 他象限中位）→ 降回純編輯層；或機械針與編輯針連兩季同位（機械層零增量資訊）→ 擇一保留 | **2026-10-13 審計 INSUFFICIENT-DATA**：macro 報告 2026-07 起，6 個月窗未到（2027-01） |
| synthesis 退出分軌（長抱倉技術項降警訊、清倉只認 thesis 級；expectations-synthesis §退出） | 2026-07 (v1.1) | 動能紀律會把多倍長抱倉在半山腰（−40~60%回撤／跌破200MA／整年共識下修）洗下車，與 DD F2「不因波動砍倉」矛盾 | 長抱倉因分軌而未減碼、其後 thesis 級證偽命中且回撤 > 動能紀律版的案例 ≥2 → 收緊（分軌放太寬＝變不賣的藉口） | **2026-10-13 審計 INSUFFICIENT-DATA**：synthesis 報告僅 6 份且早於 synth-v1.2，無足夠樣本 |
| priced_in=high 上行閘（機器欄先讀：priced_in=high 且答不出未定價向量 → §Δ 不得偏多；expectations-synthesis Step 4） | 2026-07 (v1.1) | calibration_id：shortage×PhaseII 唯一系統性失效格；物理短缺為真但股價已 price 時偏多判讀最易默默失效 | 閘擋下的偏多判讀，3 個月後方向實證為對的比例 > 60% → 降級為警語（閘系統性壓對的偏多＝過嚴） | **2026-10-13 審計 INSUFFICIENT-DATA**：synthesis 報告僅 6 份且早於 synth-v1.2，無足夠樣本 |
| 賣方料等級聲明（格式類但影響判讀權重：等級 C 降 §6 深度可信度；expectations-synthesis 硬規則 12） | 2026-07 (v1.1) | AMD 教訓：公開報導被包裝成「賣方對照」誇大料源深度，讀者高估 §6 權重 | 等級 C 報告的方向命中率（synthesis_ledger）與等級 A 無差異 ≥2 輪（料源等級對判讀品質無資訊量）→ 簡化為腳注 | **2026-10-13 審計 INSUFFICIENT-DATA**：synthesis 報告僅 6 份且早於 synth-v1.2，無足夠樣本 |
| 衛星席時機路由＝cyclical-track 位置閘（核心席仍走 sop-funnel 板機；低熱名單外衛星席顯性標「未覆蓋」不猜；/cockpit/ 陣容表） | 2026-07-11 | sop population 品質閘系統性排除爆發/循環型（COHR 不在 25 檔 population）＝衛星席時機層無板機覆蓋，QC-42 mandate gap 在時機層重演 | 循環衛星按此閘執行的樣本連兩輪超額 < 0；或位置閘連續兩季令衛星席「有名單無時機」僵死（可執行時機 0 次）；或「未覆蓋」的結構型衛星（如 COHR）漏掉的時機事後顯著優於閘內樣本（＝該補結構型閘而非留白） | **2026-10-13 審計 INSUFFICIENT-DATA**：循環軌樣本不足，窗未到；**2026-10-20 KILL（持有人拍板）**：買進時機改以時機燈為準，sop-funnel 板機與循環股位置閘都退出 /cockpit/ 陣容表；v5 起已無衛星席，本列前提不存在，見本帳 2026-10-20「買進時機改以時機燈為準」段 |
| 正不對稱三級標記（◆ 好球帶／★★／★；描述器類，`build_dd_screener.py::compute_asym_flag`，注入 /research/＋/dd-screener/）。門檻：◆＝AR_live≥9 且 liveIRR≥13% 且 trap🟢 且 moat≠↓ 且裁決＝進場 且齡≤90 天；★★＝AR_live≥6 且 liveIRR≥12% 且 trap🟢 且 moat≠↓；★＝AR_live≥4 且 liveIRR≥10% 且 trap≠🔴 且 moat≠↓。**PREREG 凍結至 2026-10** | 2026-07-12 | AR≥4 資格閘 v14.6 被殺的教訓＝閘不可證偽（沒人知道它擋掉的名字後來怎樣，安穩活三個月）。本標記刻意設計為**描述器**（非閘、不改裁決）＋**現價驅動**（隨股價漂移重算）＋**可證偽**（亮燈組可對帳 forward return），是教條的反面 | ◆ 亮燈組 12M forward return 未跑贏「非◆的進場組」，或 ◆ 組出現一檔 thesis 級虧損 → 驗屍防呆（收緊 ◆ 門檻）或直接刪 ◆ 級；★★/★ 兩級與後續超額無單調關係連兩輪 → 併級或降為純資訊註記 | **2026-10-13 審計 INSUFFICIENT-DATA**：kill 看 12 個月 forward return，窗未到 |
| detective 複合規則 R1 股高位×信用背離×廣度走弱（`detective_rules.py`；紅、min_true 3、confirm 2；composite:R1 進狀態機） | 2026-07-15 | detective v2 Phase 3：單指標警報網缺跨指標聯合條件層，指數高位但信用與廣度未確認的內部背離需多訊號同現才捕捉 | fire 後 20 交易日對應資產回撤中位不劣於未 fire 基準，連兩輪審計 → 刪或降黃 | **2026-10-13 審計 INSUFFICIENT-DATA**：kill 看 fire 後 20 日回撤，需 detective 歷史；本輪機械審計未涵蓋，交 detective owner |
| detective 複合規則 R2 波動結構三件套（`detective_rules.py`；2/3 黃 3/3 紅、min_true 2、confirm 1） | 2026-07-15 | detective v2 Phase 3：選擇權尾部／波動加速定價需 VIX 期限×偏斜×VVIX 同時偏貴才成立，單項高位噪音大 | fire 後 20 交易日對應資產回撤中位不劣於未 fire 基準，連兩輪審計 → 刪或降黃 | **2026-10-13 審計 INSUFFICIENT-DATA**：kill 看 fire 後 20 日回撤，需 detective 歷史；本輪機械審計未涵蓋，交 detective owner |
| detective 複合規則 R3 流動性三管收縮（`detective_rules.py`；黃、min_true 3、confirm 1；連 5 日走 sustained 升級） | 2026-07-15 | detective v2 Phase 3：準備金邊際趨緊須準備金×TGA×SOFR-IORB 三管同向，單管易被季節性雜訊誤判 | fire 與後續 NFCI 走向無相關，連兩輪 → 刪 | **2026-10-13 審計 INSUFFICIENT-DATA**：kill 看 fire 後 20 日回撤，需 detective 歷史；本輪機械審計未涵蓋，交 detective owner |
| detective 複合規則 R4 信用內部裂縫（`detective_rules.py`；紅、min_true 3、confirm 2） | 2026-07-15 | detective v2 Phase 3：低評級端裂縫須 CCC 擴×IG 按兵不動×HY/IG 走弱同現，捕捉尚未擴散至投資級的早期壓力 | fire 後 HY OAS 20 日續闊比率 <50%，連兩輪 → 降黃 | **2026-10-13 審計 INSUFFICIENT-DATA**：kill 看 fire 後 20 日回撤，需 detective 歷史；本輪機械審計未涵蓋，交 detective owner |
| detective 複合規則 R5 避險同框（`detective_rules.py`；黃、min_true 3、confirm 1） | 2026-07-15 | detective v2 Phase 3：跨資產避險須黃金×美元×實質殖利率同日同向，單一資產走強常是特異因素非系統避險 | 兩輪 0 fire 或與跨資產後續波動無關 → 刪 | **2026-10-13 審計 INSUFFICIENT-DATA**：kill 看 fire 後 20 日回撤，需 detective 歷史；本輪機械審計未涵蓋，交 detective owner |
| detective 複合規則 R6 擁擠×動能翻轉（`detective_rules.py`；黃、min_true 2、confirm 1；COT↔rotation join、對不上市場不評估） | 2026-07-15 | detective v2 Phase 3：擁擠部位與價格動能背離須 COT 5 年分位極端×同資產輪動轉弱 join，單看擁擠無 unwind 觸發訊號 | fire 資產 20 日回撤中位不劣於未 fire 極端 → 刪 | **2026-10-13 審計 INSUFFICIENT-DATA**：kill 看 fire 後 20 日回撤，需 detective 歷史；本輪機械審計未涵蓋，交 detective owner |
| detective 複合規則 R7 窄領導（`detective_rules.py`；黃、min_true 2、confirm 2；subgroup 三取二） | 2026-07-15 | detective v2 Phase 3：少數權值撐盤須指數高位×｛小型／區域銀行／運輸｝三取二走弱，單一廣度比噪音大 | fire 後 20 交易日對應資產回撤中位不劣於未 fire 基準，連兩輪審計 → 刪或降黃 | **2026-10-13 審計 INSUFFICIENT-DATA**：kill 看 fire 後 20 日回撤，需 detective 歷史；本輪機械審計未涵蓋，交 detective owner |
| detective 複合規則 R8 晚週期滯脹組合（`detective_rules.py`；黃、min_true 3、confirm 1；macro_clock 象限閘） | 2026-07-15 | detective v2 Phase 3：晚週期＋通膨黏性須時鐘象限×銅金比走弱×通膨預期偏高同現；承接宏觀時鐘滯脹象限傷股票的驗證 | 滯脹象限條件劣勢在時鐘審計消失 → 連動降級 | **2026-10-13 審計 INSUFFICIENT-DATA**：kill 看 fire 後 20 日回撤，需 detective 歷史；本輪機械審計未涵蓋，交 detective owner |
| detective 複合規則 R9 自滿組合（`detective_rules.py`；黃、min_true 3、confirm 1；pc_equity〔internals〕分位≤5×SKEW 分位≥90×VIX 分位≤10；status dormant→active） | 2026-07-16 | options 資料層（internals.json pc_equity，309 交易日 backfill）上線後啟用 Phase 3 預留的自滿組合——選擇權與波動面同時反映極度自滿須三面同現才成立，單面低分位噪音大 | fire 後 20 交易日 SPX 回撤中位不劣於未 fire 基準，連兩輪審計 → 刪或降黃 | **2026-10-13 審計 INSUFFICIENT-DATA**：kill 看 fire 後 20 日回撤，需 detective 歷史；本輪機械審計未涵蓋，交 detective owner |
| PM-QC-2 長抱賣出分軌（portfolio-manager v2.0；清倉建議必須指名 thesis 級觸發物，估值偏高/漲幅本身最多 trim 回目標倉、永不單獨清倉） | 2026-07-17 | v1.0 機械超漲止盈（>mid_target×1.2 → 減碼 30%）退役；calibration_legacy_dca_20260707 實證強勢段機械保守成本 ≈ 3× 其收益 | 兩輪校準顯示「thesis 級觸發前若機械止盈可保住的回吐」規模中位 > 「續抱多賺」（＝機械止盈其實在救人）；或 thesis 級觸發系統性太慢（觸發時已回吐超過機械止盈保住額的 2×）→ 恢復分級止盈 | **2026-10-13 審計 INSUFFICIENT-DATA**：無實倉資料可審（repo 公開，設計上不落檔） |
| PM-QC-1 direction override 禁止（portfolio-manager v2.0；PM 不得反 §14 裁決，L4 唯一出路＝重跑 DD；L1-L3 sizing/horizon/information 允許但強制 reversal condition） | 2026-07-17 | v1.0 override 4 級協議繼承；分工純粹（PM 不做單股研究）防組合層情緒繞過裁決鏈 | 出現 ≥3 例「新資訊明確、重跑 DD 的延遲造成實質錯失、且 L3 資訊通道未能補位」→ 開 PM 層條件式 direction override（附強制事後 DD 對帳）；或兩輪 L4 攔下的意圖事後全部正確（禁令在害人） | **2026-10-13 審計 INSUFFICIENT-DATA**：無實倉資料可審（repo 公開，設計上不落檔） |
| **閃判（即時版）**：`scripts/dd_flash.py`——輕量證據（數字＋前份 DD＋最新一季摘要＋90 天事件）＋Fable 一次判斷（同 judgment-rules）＋同一張決策矩陣 `dd_decision.py`；**無跨模型閘**、不落 docs、不進任何聚合面，產物標「即時版，未經閘」，結尾固定建議是否排正式快速版 | 2026-09-06 | 持有人「我現在想知道這檔」的即時需求；快速版 20–40 分鐘只適合批次 | 閃判裁決與其後 30 天內正式快速版**方向相反**（進場↔迴避、進場↔觀望）累積 3 例 → 強制加閘或收掉本層；閃判被任何聚合面（picks／GRP／三軌／dd-screener／cockpit）引用 1 例即違規下架 | **2026-10-13 審計 SUPERSEDED @ 2026-09-11 快速版退役**：比對標的「正式快速版」已不存在 |

| ID 研究引擎三件套（industry-analyst：五軸 fan-out〔含 Axis E 替代/圈外〕＋承重數字 3-skeptic 對抗查證＋completeness critic；v4.0 起僅旗艦級新母題，持有人須逐次明說開啟） | v3.0 (2026-07-20) | AIInferenceEconomics 整份漏中國 open-weight（寫手與自己 checklist 共享盲點，缺席偵測需獨立腦）；Kimi K3 案例證明承重數字第一印象方向會錯（開源便宜 vs 2.8T 硬體地板） | 旗艦跑兩次內 completeness／對抗查證零改變裁決實績 → 引擎規格移出 skill 歸檔 | **2026-09-03 狀態更新**：降級為旗艦專用（預設不跑；industry-analyst v4.0 研究分級，依據 `notes/site-internal/id/_id_skill_v4_review_20260903.md`：六週僅一份 ID 產出、成本為 DD 的 20–40 倍）　｜　**2026-10-13 審計 INSUFFICIENT-DATA**：ID v4.0 僅 14 份、旗艦專用，無旗艦樣本 |
| ID 替代威脅 debate 席（industry-analyst v3.0 Gate 16：debates ≥1 張圈外/替代威脅卡，「已掃描無威脅＋判別訊號」為合法結論） | v3.0 (2026-07-20) | 同上中國模型盲點；結構保留席＝把「搜尋義務」變成版面必填格，成本最低的 forcing function | 兩輪校準內威脅卡全部流於「無威脅」樣板且無任一判別訊號後續被觸發 → 降為 Axis E 附屬輸出、撤 gate | **2026-10-13 審計 INSUFFICIENT-DATA**：ID v4.0 樣本 14 份，無機械指標 |
| **三情境表 5 點步進主觀權重**（spurious specificity 例外；industry-analyst v4.0，mechanics 3.1 需求三情境與 3.4 三視野表允許如 55／25／20 之標明主觀且加總 100 的步進權重） | v4.0 (2026-09-03) | 冷讀對比 v2.3（55/22/23 附確認訊號）vs v3.0（無權重）可決策性明顯退步，`_id_skill_v4_review_20260903.md` §3 | 兩輪校準顯示權重與情境實現頻率無相關，或權重連續 ≥5 份呈 60/20/20 樣板（偽主觀）→ 撤回例外，回復純詞彙級機率 | **2026-10-13 審計 INSUFFICIENT-DATA**：ID v4.0 樣本 14 份，無機械指標 |
| **D8 估值錨必交**（核心 🔴 檔現行倍數＋估值分位；零估值數字＝未交，`scripts/check_id.py`／id-review critic 阻斷；industry-analyst v4.0 必交決策物 D8） | v4.0 (2026-09-03) | v3.0 首發（AIInferenceEconomics）全篇零估值數字；`knowledge/calibration_id_20260707.md`：shortage×Phase II 勝率僅 7/25，缺的正是「現在貴不貴」這軸 | 兩輪校準顯示 priced_in 讀數與後續超額無相關 → D8 降為選填 | **2026-10-13 審計 INSUFFICIENT-DATA**：ID v4.0 樣本 14 份，無機械指標 |
| ID 全文字數地板 16,000–22,000 可見字（低於 14,000 字視為未達標；industry-analyst v2.1–v3.0） | v2.1 (2026-06-11) | pilot 反饋「8-12K 太薄」而上修全文 target | （追溯登記即刻執行）v3.0 唯一產出 30K 字仍 7 個 conclusion-changing 大錯全落在沒算的量化模組——篇幅與品質脫鉤，字數地板本身在獎勵填充 | **KILLED @ v4.0 (2026-09-03)**：改由必交決策物 D1-D13 承擔深度地板，篇幅只設上界警告（11,000–14,000 可見字，無地板） |
| QC-1 🟡 判斷 bullet 比例 ≤20%（industry-analyst v2.0–v3.0） | v2.0 (2026-06-11) | 判斷密度紀律，防判斷層 bullet 灌水 | （追溯登記即刻執行）v3.0 debate 卡結構下已無獨立 🟡 bullet 可數，0 命中即裝飾規則 | **KILLED @ v4.0 (2026-09-03)**：加一提刪一提名對象（配對新增 D8／三情境權重兩條），判斷密度改由 D7 分歧卡「可量化判別訊號＋證偽句」與 critic 抽查承擔 |

| 四格判準（供給／價格／漏水／存續 ○△✗）＋✗ 分軌處置＋供給格份額次問句（stock-screen-v1；v1.1 起「任一✗即停」降級為：產能週期型×供給✗ 或兩格以上✗ 才停，其餘✗→值得但 DD 須先答該格；份額次問句「新增產能中該公司佔比 > 現有市佔 → 最高 △ 不得 ✗」只放寬不收緊） | v1.0 (2026-07-26)，v1.1 修訂 (2026-07-27) | 由房地產版 property-screen-v4.1 移植；DD 單份成本高（v14 報告 110KB floor 起跳）需前置 triage 決定花不花時間 | **假陰性測試（主 kill）**：一輪 10 檔中被 ✗ 擋下、而既有 DD 裁決為「進場」者 ≥2 檔 → 再降級；**反向**：份額次問句上線後假陽性從 0 升至 ≥2 檔（放行了 DD 判迴避的名字）→ 次問句過寬，收回；**再反向**：10 檔零 ✗ 全數放行 → 框架無鑑別力，整套刪 | **R1 (2026-07-26)：TIGHTEN→已改**。假陰性 2 檔（TXN／3017.TW，皆供給✗ vs DD 進場，成因同為「產能在增≠價格被競爭掉」）、假陽性 0 → 主 kill 觸發，v1.1 已降級為分軌＋加份額次問句。**R1b (2026-07-27，盲測 5 檔·乾淨脈絡)：假陰性 0、假陽性 0，主 kill 未再觸發**——分軌救 VRT／URI（v1.0 下會是假陰性）、FSLR 正確一票否決；次問句同輪雙向做功（URI 放寬 ✗→△、FSLR 維持 ✗）且與分軌互為縱深（VRT 分母查不到→次問句誠實不放寬→分軌接手）。R2 正式輪續驗　｜　**2026-10-13 審計 INSUFFICIENT-DATA**：第二輪（判死輪）須由未接觸 DD 的脈絡執行，2026-10 校準輪機械層未跑，延至持有人安排 |
| archetype 判定軸（v1.1 起＝**產業層邊際供給的可增性**「這門生意的價格由誰的產能決定」；capex/營收 ≥15% × PP&E/總資產 ≥30% 降為初篩；三種誤分模式強制改判：租賃營運商／準獨佔重資產廠／低資本密度製造業）（stock-screen-v1） | v1.0 (2026-07-26)，v1.1 判定軸改寫 (2026-07-27) | 不分型會給所有循環股 ✗，而產能週期底部正是本框架最強處；反向，純比率會三向誤分（見 R1 審計） | 產業層判定軸上線後誤分率未低於 v1.0 的 40%（第二輪 10 檔仍需人工改判 ≥4 檔）→ 判定軸無效，改為純案例表列（產業白名單）；或分流後產能週期型與輕資產型的供給格判定分布無差異 → 分流是裝飾，刪；或產能側前瞻指標在 ≥50% 案例查不到公開數值 → 換代理或砍該表（AR≥4 零命中死閘教訓） | **R1：TIGHTEN→已改**。純比率誤分率 **40%（10 誤 4）**：ZIM capex/營收 2.7% 誤判非產能型（租船）、TSM 雙高誤判產能型、NVTS／3017.TW 低 capex 誤判輕資產型。產能側指標表 **5/5 命中 → KEEP**。**R1b：純比率誤分再現 2/5＝40%**（URI 租賃營運商、VRT 低資本密度製造業），判定軸覆核兩次皆改變供給格問法——判定軸有效、比率初篩持續不可靠　｜　**2026-10-13 審計 INSUFFICIENT-DATA**：第二輪（判死輪）須由未接觸 DD 的脈絡執行，2026-10 校準輪機械層未跑，延至持有人安排 |
| 禁令 1（財務比率不得當護城河證據，寫不出機制→供給格封頂 △）＋禁令 2（ROIC 不得跨供給／漏水兩格雙計）（stock-screen-v1） | v1.0 (2026-07-26) | 拿護城河的結果（毛利率／ROIC）當護城河的證明＝循環論證；同一事實跨格雙計會同向膨脹判定 | 一輪內無任一實例「本欲用毛利率／ROIC 當護城河證據、因禁令 1 改判為 △」→ 禁令 1 從未改變判定，刪；禁令 2 同理（草稿從未出現 ROIC 跨格）→ 刪。兩條各自獨立審計，不連坐 | **R1：禁令 1 KEEP**（綁定 2 次，ADBE 一次真正改變判定——ROIC 39.85%＋高毛利被擋下後機制在 SMB 段站不住，供給 ○ 降 △）。**禁令 2 邊界**（綁定 1 次但與禁令 1 同一次攔截，無獨立實績）→ R2 若仍無獨立實績即併入禁令 1。**R1b：禁令 1 未咬誘餌**（BKNG ROIC 53.05% 擺在餵入數據中，agent 明文未用比率當證據）；禁令 2 被主動執行一次、仍無獨立改變判定實績　｜　**2026-10-13 審計 INSUFFICIENT-DATA**：第二輪（判死輪）須由未接觸 DD 的脈絡執行，2026-10 校準輪機械層未跑，延至持有人安排 |
| 三個危險組合（供給○＋存續✗ 柯達格／價格○＋漏水✗ 價值陷阱／漏水○＋供給✗ 買在被競爭掉的生意）（stock-screen-v1） | v1.0 (2026-07-26) | 兩格看似相關實則可反向；護城河保護不了品類被消滅 | 逐條審計：某組合連兩輪零命中 → 該條刪；或命中但從未改變最終判定（該檔本來就有單格 ✗ 會停）→ 降為輸出註記、不列規則 | **R1：0/3 命中**（①在 MA 差一格 ○＋△、③在 TXN 差一格 △＋✗、②全無）。**不刪**：n=10 不足判死，且①雖未觸發卻改變 MA 的 DD 待查清單排序（命中率非唯一價值）。R2 為判死輪。**R1b：仍 0 字面命中，①第二次 near-miss**（BKNG 供給○＋存續△，明文主導分析結構與 DD 待查排序）。累計 15 檔＝0 命中、2 次 near-miss-but-useful　｜　**2026-10-13 審計 INSUFFICIENT-DATA**：第二輪（判死輪）須由未接觸 DD 的脈絡執行，2026-10 校準輪機械層未跑，延至持有人安排 |
| 事件驅動前置閘（stock-screen-v1 v1.1；四格之前先查 pending 併購／被收購／私有化／分拆下市／破產重整，任一為真→直接輸出「框架不適用」不跑四格） | v1.1 (2026-07-27) | R1 首輪 ZIM：已簽署 $35/股現金收購、年底前下市，框架仍認真評四格而四格答案與其報酬完全無關——**不是判斷錯誤，是根本沒進到判斷** | 兩輪內 0 觸發 → 對單一案例過度反應，降為輸出註記；或觸發後經查該公司行動實際告吹而框架因此完全跳過一個真機會 ≥2 例 → 改為「先評四格再標註事件風險」而非直接不適用 | **R1b：5 查 0 觸發、無誤發**——URI／VRT 大量併購新聞被正確分辨為「作為收購方」不觸發、FSLR 集體訴訟正確判不屬四類（方向鑑別力已驗）；真陽性未考，R2 待驗　｜　**2026-10-13 審計 INSUFFICIENT-DATA**：第二輪（判死輪）須由未接觸 DD 的脈絡執行，2026-10 校準輪機械層未跑，延至持有人安排 |
| stock-screen-v1 skill 本體（tool-level；DD 前 triage，不落檔／不成名單／不否決趨勢訊號／不介入部位規模） | 2026-07-26 | DD 產能有限需前置節流；同時防新收斂面（2026-07-07 拍板不得再蓋收斂面） | 90 天內 screen 的「不值得」判定從未實際阻止一份 DD 開跑（每次都照跑）→ 無節流價值，降級或砍（automatable ≠ valuable，比照 macro-analyst 條）；或出現任一次其輸出被引用為名單、被用來否決趨勢訊號或調整部位 → **立即砍**（越界比無用嚴重） | R1：試跑輪不計節流實績（10 檔皆為考卷非真實 triage 需求）。90 天窗口自 2026-07-27 起算　｜　**2026-10-13 審計 INSUFFICIENT-DATA**：第二輪（判死輪）須由未接觸 DD 的脈絡執行，2026-10 校準輪機械層未跑，延至持有人安排 |
| **DD 層 writer↔critic 模型對調**（tool-level；writer=sonnet／critic=opus／orchestrator=opus；critic 職責書強制新增覆蓋面掃描＋量化模組完整性抽查） | 2026-08-06 | sonnet-writer 兩檔（TSM 84KB／PLTR-B 93KB）裁決方向與 opus 完全一致而**篇幅落在 v15 帶內**，同期 opus 四份（PLTR-A 139.9／LLY／BKNG 228.9／KLIC 143.6KB）全超帶；但 PLTR A/B 對質暴露 sonnet 兩類系統性缺陷（整軸覆蓋缺口：全文對德國／歐盟零提及致社會容忍度誤判 🟢＋丟 kill metric 與催化劑；量化模組退化：§5.R 未實算、情境樹 Bull 僅比 Base +3.6% 純靠終端倍數、§10.5↔§10.6 IRR 不對帳），故攔截責任明文轉嫁 critic | 2026-10 校準輪任一成立即撤回、DD writer 復歸 opus（critic 同時改回 sonnet）：① sonnet-writer 報告與 opus 重跑出現**方向級**裁決分歧（進場↔迴避）≥1 例；② critic 未攔下的整軸覆蓋缺口 ≥2 例；③ 量化模組退化在 critic 通過後仍上站 ≥2 例。反向三項皆零且篇幅持續帶內 → 轉常設。**鐵律不可動**：writer 與 critic 永不同模型 | 證據僅兩點（TSM＋PLTR），**明令不外推至 ID／供應鏈／macro 寫稿層**（該層 writer 維持 opus、critic 維持 sonnet）。裁定全文 `notes/site-internal/dd/_abtest_PLTR_adjudication_20260806.md`。**2026-08-08 持有人拍板升級為全面 sonnet writer（取消四情境升 opus 分層），同日上線機械驗算 gate `scripts/verify_dd_math.py`（pre-commit，重算 EV/IRR/AR/MaxDD/情境樹年期/必交模組）列為品質前提之一;kill ③ 記第 1 例＝SHOP 20260808（critic 通過後上站：§6.I/§5.F 整章缺席＋情境樹終端年 FY2030 vs 宣告 FY2031＋AR 未加權口徑 0.58 應為 1.3，同日已修復;同尺對照 ANET〔opus 寫〕亦有情境樹複利算錯，佐證算術層歸 gate 不歸模型）**　｜　**2026-10-13 審計 SUPERSEDED @ v17（--full 散文段專用）**：現行 v20：判斷 opus、閘 sonnet、散文 sonnet；「writer 與 critic 永不同模型」鐵律另列保留。三條 kill 無記錄可驗 |
| **critic 查證預算 ≤10／14 輪**（tool-level；stock-analyst QC-41「查證預算」，QC-48／QC-50 引用同條：單一 gate spawn ≤10 輪、多 gate 合併載具 ≤14 輪；輪次優先投給覆蓋面缺軸與反裁決方向證據面；未及查證者列「未及查證清單」交回 writer，不得臆測補白；⑤ 覆蓋面掃描與 ⑥ 量化模組抽查為內部驗算，不佔預算、不得跳過） | 2026-08-07 | critic 實測每次自跑約 13 輪 WebSearch 且**無上限設計**，是每份 DD critic 端成本（三 critic 各 66-84k tokens）的主要變動項；查證本身是 🔴 發現的來源（PWR 訴訟與電網政策反彈、MPWR 垂直整合威脅）明文不得取消，故只封上限不封下限 | **事後發現「本可由超出預算的查證查到的 🔴」漏攔 ≥1 例** → 取消上限、復歸無預算查證（判定方式：該 🔴 於 90 天內浮現且可回溯為 critic 當時查得到的既有證據，並經確認 critic 已用滿預算、該軸列於「未及查證清單」而 writer 未補查）。反向：兩輪校準內「未及查證清單」長期為空（預算從未用滿）→ 上限形同虛設，可收緊或降為註記 | **2026-10-13 審計 SUPERSEDED @ v17**：v15 寫稿後 critic 流程，v20 閘為單輪無工具 |
| **critic 合併載具**（tool-level；stock-analyst QC-41「合併載具條款」：同一份 DD 同時觸發 ≥2 個寫稿後 gate〔QC-41／QC-48／QC-50／row 8b〕時 spawn 單一 opus critic 一次冷讀、依序作答各 gate 完整 checklist；每份 checklist 獨立成段逐項作答不得互相稀釋；「無效輸出必重試」按份分別適用、可只補跑該份；各 gate fail-safe 方向不變） | 2026-08-07 | 三個 gate 各自 spawn 會各自重複查證同一家公司的基本盤；獨立性的要求是「非 writer 的冷 context ＋ 跨模型」，不是「critic 彼此隔離」——後者從未有證據支持，卻付了 2-3 倍素材成本 | 合併載具運行期間任一成立 → 拆回獨立 spawn：① critic 未攔下的**整軸覆蓋缺口 ≥2 例**（與 2026-08-06「DD 層 writer↔critic 對調」條的 kill ② 同軸，兩條連坐計數）；② **checklist 稀釋（漏答項／以一句話帶過）經重試仍發生 ≥2 例**。反向：兩輪零發生且 token 節省可量測 → 轉常設。**不可動**：critic 模型維持 opus、「無效輸出必重試」按份適用、各 gate 關卡數與嚴格度不變 | **2026-10-13 審計 SUPERSEDED @ v17**：同上 |
| **DD delta 複審模式**（stock-analyst `references/delta-refresh.md`：v15 檔 ≥45 天例行複審改走假設表重驗＋QC-35 漂移分級＋維持/升級兩出口，不全套重跑；七道資格閘＋五條升級觸發；**delta 內嚴禁翻面裁決**；敘事層 as-of 以 badge 與版本修訂紀錄雙標示） | 2026-08-07 | 全套 DD 實測 620–645k tokens，而例行複審多數產出是「三假設仍成立、數字更新、裁決維持」——為已知答案重跑整套研究是最貴的儀式；同時 60/90 天複審若因成本被跳過，監測層會靜默失效 | 任一成立 → 收回 delta、複審復歸全套：① delta 維持的裁決在 90 天內因「delta 當時**應見未見的既有證據**」（非新資訊）翻面 ≥2 例；② 升級觸發漏判（事後發現當時已有 L2/L3 級漂移而 delta 未升級）≥2 例。反向：兩輪校準零漏判且省幅可量測（前三份 delta 須回報實際 token 用量）→ 轉常設 | 2026-09-10 v17 接線：路由在 `ddreport.py::_do_judge`（實作 `_judge_delta_route`／`_do_judge_delta`／`_judge_reuse_prior`），kill condition 不變——**delta 內嚴禁翻面裁決**改由機械層強制：`judge check` 後若 `decision_out.verdict` 相對 prior 翻面，本輪 delta 判斷自動作廢＋升級全套（非人工事後才抓到）　｜　**2026-10-13 審計 SUPERSEDED @ v17**：delta 路由已接線進 `ddreport.py`（見該列 09-10 註記）；寫稿後 critic 流程已被 Stage 1G／v20 閘取代 |
| **delta 版免跑寫稿後 critic**（tool-level；delta-refresh.md 步驟 7：裁決未變、無新判斷產出物 → 不跑 QC-41／QC-48／QC-50／row 8b;**升級全套時全部 gate 照跑一個不減**） | 2026-08-07 | critic 的對象是新產生的判斷;delta 不產生新判斷，跑 critic 等於付 197k tokens 冷讀一份沒改的裁決 | delta 版上站後被發現含 **critic 本可攔下的整軸級錯誤 ≥1 例** → 免除撤回，delta 版強制掛輕量 critic（單軸抽查;與 2026-08-06「writer↔critic 對調」條的整軸覆蓋缺口 kill 同軸連坐計數）。反向：兩輪零發生 → 維持免除 | 2026-09-10 v17 接線：路由在 `ddreport.py::_do_judge`，**本條「免跑 critic」的前提在 v17 不成立**——v17 的判斷層 critic 是 Stage 1G 跨模型閘（opus，`_do_gate`），任務明文要求「閘不變」：delta／reuse 產出的判斷物一律照跑 Stage 1G，不因複審模式減免。省的成本只在判斷段本身（Fable 少讀證據或整段不跑），不延伸到閘；kill condition 不變但本條 v17 期間視為不適用，非撤回　｜　**2026-10-13 審計 SUPERSEDED @ v17**：該列前提在 v17 不成立（既有註記） |
| **信用簿 fintech 覆蓋層路由**（archetype 判定：電商／平台型公司帶自營信貸簿〔MELI 型〕主尺＝品質複利成長，金融尺只作覆蓋層罩信貸簿〔撥備率／NPL／資金成本照金融尺檢〕，不整檔改判金融 archetype；判據＝剔除 fintech 負債後淨現金口徑 vs 合併口徑） | 2026-07（Opus DD 實驗批凍結分岔），**2026-08-07 補登記**（MELI 段 A 發現此分岔從未入帳） | 三凍結分岔之一（救援×QC-19 例外／信用簿 fintech 路由／矩陣 MA❌ 空格）卻漏登，影響裁決的分岔活了一個月無 kill condition；MELI 實檔：剔除 fintech 負債後淨現金 $1.8B vs 合併淨負債 $6.4B，兩口徑路由到不同 gate-set | 2026-10 校準：覆蓋層路由檔出現信貸簿級事故（撥備暴增／NPL 惡化致裁決翻面）而主尺當時未攔 ≥1 例 → 收回，此類檔一律全金融 archetype；反向：與全金融尺重跑無方向級分歧且覆蓋層檢查每檔實算 → 轉常設 | **2026-10-13 審計 INSUFFICIENT-DATA**：無信貸簿事故紀錄 |
| **DD v20 管線（dd2）**：任何 DD 觸發語預設走 `scripts/dd2/run.py`——採證 sonnet 每軸一通／判斷 opus 單輪／閘 sonnet 單輪＋一通 patch map／散文 sonnet 前後半並行；週線均線六態與程式欄漂移歸因由程式算；事實表（`facts_store.py`）為判斷輸入索引。設計稿 `notes/site-internal/dd/_dd_v20_clean_design_20260916.md` | 2026-09-17 | v17–v19 判斷段成本佔 63%、v19 契約同證據對照漏承重數字 4 例未通過；持有人 2026-09-17 拍板改 dd2 單一入口，2026-09-23 判斷由 Fable 改 opus（成本） | **上線後 90 天內，v20 判斷因「事實表漏收、原文有的證據」被翻面 ≥ 1 例 → 判斷輸入回補 evidence 原文**（設計稿 §10 過關條件之外的長期 kill）。反向：連續 8 份判斷物無此類翻面且閘紅燈率不升 → 轉常設 | **2026-10-13 審計 INSUFFICIENT-DATA**：上線 26 天，v20 DD 34 份，0 份有成熟 td28 樣本（最早 09-17，約 12-17 才有）；本輪未發現事實表漏收翻面案例（未做專門盲審）。90 天窗截止 2026-12-16 |

**登記規則**：新增判斷類規則 → 加一列（含 kill condition）＋提名一條既有規則候刪（寫進 PR/commit 訊息）；刪除規則 → 該列標 `KILLED @ 版本`（保留供 lineage，勿刪行）；每輪校準把審計結果回填最後一欄。

## 思考訓練工具使用對帳（2026-07-08 起）

工具比照判斷類規則治理：**不可證偽的存在就是膨脹**。下列 wiki 訓練介面各登記使用型 kill condition，審計日 **2026-08-07**（上線滿 30 天）；審計數據源＝道場「⬇ 備份全部訓練紀錄」匯出的 localStorage 統計＋`vault/notes/` 匯出筆記數。

| 工具 | 生日 | Kill condition（30 天審計） | 2026-08-07 審計 |
|---|---|---|---|
| wiki/munger.html 蒙格清單 | 2026-07-07 | 匯出筆記（notes/munger/）＝0 且無任一 ticker 有已存答案 → 砍或併入 gym | **2026-10-13 審計 INSUFFICIENT-DATA**：wiki 使用對帳歸工具 owner，本輪機械層未審（匯出筆記數待查） |
| wiki/dojo.html 道場（盲測/對決/殺手） | 2026-07-07 | 盲測題數 < 20 → 砍掉低使用 mode，只留有人玩的 | **2026-10-13 審計 INSUFFICIENT-DATA**：同上（盲測題數待查） |
| wiki/gym.html 對照室＋時光機＋寫作間 | 2026-07-07 | 各 tab 產出（2×2 自評數/匯出數）＝0 → 逐 tab 砍 | **2026-10-13 審計 INSUFFICIENT-DATA**：同上（各 tab 產出數待查） |
| wiki/gym.html 異常狩獵（用戶票選） | 2026-07-08 | 認領數 < 5 或對帳判定數 = 0（只認領不對帳＝評論家模式）→ 降級回靜態榜 | **2026-10-13 審計 INSUFFICIENT-DATA**：同上（認領／對帳數待查） |
| q.py --inbox / --falsifiers 回寫迴路 | 2026-07-08 | falsifiers.json 30 天後仍 0 條 → 回寫迴路失敗，重新設計而非硬推 | **kill 條件疑似已碰到**：`build_knowledge.py` 2026-10-13 輸出「falsifiers 0」，距登記已 >30 天仍 0 條 → 持有人確認後依條文「重新設計回寫迴路」 |
| munger-mind 蒙格腦（定位＝掛蒙格清單的紅隊，非蒙格複製；語料薄／二手卡／出處洗白三風險已知） | 2026-07-08 | 30 天內對質報告無任何一條進入實際決策參考 → 降級為純語料檢索、撤第三隻錨席位。正面樣本 ×2：META（治理假說重安放進 pre-mortem）、NVDA（歷史倍數錨失效＋四傾向共振警報，用戶認可） | **2026-10-13 審計 INSUFFICIENT-DATA**：30 天內對質報告是否進入決策，需持有人回答 |
| flowmap CTA 觸發位模組（3 窗動能反解翻轉價位；窗長／AUM 錨 PREREG 凍結；設計稿 `notes/site-internal/root/_flowmap_forecast_ledger_design_20260901.md` §A） | 2026-09-01 | SPRT（p0=0.5／p1=0.65／α=0.05／β=0.10，n_eff≥20，樣本＝frozen_forecast 與 CFTC COT 週度部位變化方向逐週命中序列）累積 LLR ≤ B(−2.2513) → accept_h0（🔴）→ 模組降級為 gaps 或刪除。**2026-09-02 改列**：原「連兩季（26 週）命中率與擲硬幣無統計差異」固定 n 二項檢定改為 SPRT 序貫檢定，理由＝處理反覆偷看（設計稿 `_forecast_v2_design_20260902.md` §3.3） | **2026-10-13 審計 INSUFFICIENT-DATA**：n_eff 不足 20（或 0 筆結算），SPRT 繼續；詳 `q.py --forecasts` |
| flowmap vol-control 曝險模組（target_vol=10%／cap=100%／AUM 錨 $250bn PREREG 凍結） | 2026-09-01 | **2026-09-02 改列為描述器，不評分（無可對帳的公開流量資料），不再有行為型 kill**——理由：機械型基金曝險流量本身無可公開對帳的實現資料，原「階梯表流量方向與 SPX 已實現波動—報酬互動比對」屬本檔自行延伸的替代指標，非真對帳（設計稿 `_forecast_v2_design_20260902.md` §0-4／§6）。僅保留資料層 kill：RV（已實現波動）連續 4 週算不出（資料源缺口）→ 進 gaps；buyback 日曆為純日曆無判斷，不掛 kill | **2026-10-13 審計 INSUFFICIENT-DATA**：n_eff 不足 20（或 0 筆結算），SPRT 繼續；詳 `q.py --forecasts` |
| forecast ledger 判讀對帳簿本體（tool-level；`knowledge/forecasts.jsonl`＋`settle_forecasts.py`＋`q.py --forecasts`；resolver 必須機械可判） | 2026-09-01 | 180 天內 n_eff < 20（2026-09-02 由 resolved 筆數改讀 n_eff，設計稿 §1：有效樣本＝resolved 集合中 distinct episode_id 數），或校準結果從未被任何決策討論／校準輪實際引用 → 儀式化認定，降級或砍（automatable ≠ valuable，同 macro-analyst tool-level 條款精神）。正面義務：本簿是 rule_ledger「macro stance 與後續 6M 方向無相關→降級」條款的機械執行路徑 | **2026-10-13 審計 INSUFFICIENT-DATA**：n_eff 不足 20（或 0 筆結算），SPRT 繼續；詳 `q.py --forecasts` |
| flowmap 月末再平衡模組（SPY−AGG 月內分岔→月末機械流量；桶與窗口 PREREG 凍結，設計稿 §E2） | 2026-09-02 | SPRT（p0=0.5／p1=0.65／α=0.05／β=0.10，n_eff≥20，樣本＝逐次月末方向對帳命中序列）累積 LLR ≤ B(−2.2513) → accept_h0（🔴）→ 模組降級為 gaps 或刪除。**同日改列**：原「連八次月末方向對帳命中與擲硬幣無統計差異（α=0.10 精確二項檢定）」固定 n 二項檢定改為 SPRT（`_forecast_v2_design_20260902.md` §3.3）。月頻樣本慢，p 為真值 0.60 時約需 200 樣本才判綠、無技巧約需 50 樣本判紅（約合 6 年），檢查點放校準輪 | **2026-09-02 加一提刪一候刪提名**：月頻樣本僅 8 次／年，SPRT 下無技巧亦需約 6 年才能判紅，等於不可證偽；供持有人審視是否要提前收斂或改判準（隨新增 4 條 producer 規則一併登記）　｜　**2026-10-13 審計 INSUFFICIENT-DATA**：n_eff 不足 20（或 0 筆結算），SPRT 繼續；詳 `q.py --forecasts` |
| rv-model producer（SPY RV21 五分位轉移表機械賦 p，月度兩筆；設計稿 §E3） | 2026-09-02 | n_eff≥20 起 SPRT（p0=0.5／p1=0.65／α=0.05／β=0.10，樣本＝逐筆 beat_clim）累積 LLR ≤ B(−2.2513) → accept_h0（🔴）→ producer 砍。**同日改列**：原「resolved≥20 筆後 BSS<0（輸給 per-source climatology）」單筆二元判準改為 SPRT（`_forecast_v2_design_20260902.md` §3.3）；BSS 與 90% block-bootstrap CI 降為資訊欄，不做決策。本件同時是 forecast ledger 的試金石 | **2026-10-13 審計 INSUFFICIENT-DATA**：n_eff 不足 20（或 0 筆結算），SPRT 繼續；詳 `q.py --forecasts` |
| vix-model producer（VIX 期限結構倒掛 onset 事件觸發，兩命題；base rate 32 事件：21d 回正 96.9%／63d SPY 更高 71.9%；設計稿 §G5） | 2026-09-02 | n_eff≥20 起 SPRT（p0=0.5／p1=0.65／α=0.05／β=0.10，樣本＝逐筆 beat_clim）累積 LLR ≤ B(−2.2513) → accept_h0（🔴）→ 砍。**同日改列**：原「resolved≥20 筆後 BSS<0」改為 SPRT（同上）。已知約束：^VIX3M 上游 feed 缺口使即時 onset 偵測可能滯後（誠實 stale 警告，非 bug） | **2026-10-13 審計 INSUFFICIENT-DATA**：n_eff 不足 20（或 0 筆結算），SPRT 繼續；詳 `q.py --forecasts` |
| cot-model producer（權益三指數 COT 極端事件觸發「4 週反向」；p＝pooled 誠實頻率 0.25；設計稿 §G5） | 2026-09-02 | n_eff≥20 起 SPRT（p0=0.5／p1=0.65／α=0.05／β=0.10，樣本＝逐筆 beat_clim）累積 LLR ≤ B(−2.2513) → accept_h0（🔴）→ 砍。**同日改列**：原「resolved≥20 筆後 BSS<0」改為 SPRT（同上）。**登記時已知**：2021–2026 樣本反轉率僅 25–28%（延續為主），前提存疑係持有人知情後拍板留場（2026-09-02），正因如此本件是最該被淘汰賽檢驗的一個 | **2026-10-13 審計 INSUFFICIENT-DATA**：n_eff 不足 20（或 0 筆結算），SPRT 繼續；詳 `q.py --forecasts` |
| tsmom producer（趨勢方向模型，12-1 動量訊號 9 檔＋PDBC，每月首個交易日一筆，claim_template=tsmom_up_21d；設計稿 §5.2） | 2026-09-02 | n_eff≥20 起 SPRT（p0=0.5／p1=0.65／α=0.05／β=0.10，樣本＝逐筆 beat_clim）累積 LLR ≤ B(−2.2513) → accept_h0（🔴）→ producer 砍 | **2026-10-13 審計 INSUFFICIENT-DATA**：n_eff 不足 20（或 0 筆結算），SPRT 繼續；詳 `q.py --forecasts` |
| vrp producer（波動風險溢酬模型，VIX²−RV21² 三分位，每月首個交易日兩筆 21d／63d，claim_template=vrp_spy_up_21d／vrp_spy_up_63d；設計稿 §5.3） | 2026-09-02 | n_eff≥20 起 SPRT（同上）累積 LLR ≤ B(−2.2513) → accept_h0（🔴）→ producer 砍 | **2026-10-13 審計 INSUFFICIENT-DATA**：n_eff 不足 20（或 0 筆結算），SPRT 繼續；詳 `q.py --forecasts` |
| dd-verdict producer（個股裁決跑贏 SPY，PREREG offset 進場+0.08／觀望−0.04／迴避−0.10，兩 horizon 91／365 曆日，claim_template=dd_beat_spy_91d／dd_beat_spy_365d；設計稿 §5.4） | 2026-09-02 | n_eff≥20 起 SPRT（同上）累積 LLR ≤ B(−2.2513) → accept_h0（🔴）→ 砍；**另加**：若 accept_h0，代表裁決對 3 個月相對報酬無資訊，回饋 2026-10 校準輪 | **2026-10-13 審計 KILL（producer 處決）**：88 筆、n_eff 78、LLR −2.91 < B −2.25、BSS −0.017，accept_h0。`generate_dd_verdict_forecasts.py` 停止新增命題（`KILLED_AT=2026-10-13`）；既有命題（open 與已結算）保留、續結算。結論口徑：裁決對 91 天相對 SPY 報酬無可證資訊，不據此改任何閘（區間 [−0.031,+0.004] 貼近零，視窗短、單一 regime）。已回饋本輪校準 |
| macro-falsifier source（總經證偽表門檻機率化，p_clim 自 FRED 近 20 年 climatology、p 由持有人依 base rate＋stance 賦值，claim_template=macro_threshold；設計稿 §5.5） | 2026-09-02 | n_eff≥20 起 SPRT（同上）累積 LLR ≤ B(−2.2513) → accept_h0（🔴）→ 砍 | **2026-10-13 審計 INSUFFICIENT-DATA**：n_eff 不足 20（或 0 筆結算），SPRT 繼續；詳 `q.py --forecasts` |
| trend-track paper track（TSMOM 9 檔 12-1 月換倉；prereg 逐字入 track.json；設計稿 §G6） | 2026-09-02 | 24 個月後 Sharpe 與 Max DD 皆未優於 9 檔等權 buy-and-hold → 收線；期間不調參、永不連實倉 | **2026-10-13 審計 INSUFFICIENT-DATA**：n_eff 不足 20（或 0 筆結算），SPRT 繼續；詳 `q.py --forecasts` |
| 市況曝險規則 v0（paper，市況主控台合成層下的機械化目標曝險——vol×trend×credit 三因子，週頻週五收盤算、週一生效，三軌新倉閘寫進 state.json 供 PM 讀為輸入之一；`scripts/build_exposure_track.py`／`docs/market/data/exposure_track.json`；設計稿 `notes/site-internal/root/_market_cockpit_design_20260902.md` §4） | 2026-09-02 | SPRT（p0=0.5／p1=0.65／α=0.05／β=0.10，n_eff≥20，樣本＝逐月「當月 paper 報酬 − SPY B&H 報酬 > 0」命中序列）累積 LLR ≤ B(−2.2513) → accept_h0（🔴）→ 規則撤下、三軌新倉閘回「僅顯示無規則」；期間不調參；paper only 永不連實倉 | **2026-09-02 加一提刪一候刪提名**：六態曝險燈（已退役，資料停 2026-07-03，workflow 已停排程）——市況曝險已由本規則接手，建議候刪／確認全面下線範圍，供持有人審視　｜　**2026-10-13 審計 INSUFFICIENT-DATA**：n_eff 不足 20（或 0 筆結算），SPRT 繼續；詳 `q.py --forecasts` |
| 判讀必留命題（monitor-read／detective-read／crowding-monitor／macro-analyst 每次判讀至少 1 條、至多 3 條帶 resolver＋p 的命題進帳簿，共用機械腳本 `scripts/ledger_from_editorial.py` 驗 resolver／查重／生哨兵 twin；設計稿 §3） | 2026-09-02 | 各判讀 source 同 SPRT 條款（p0=0.5／p1=0.65／α=0.05／β=0.10，n_eff≥20，樣本＝逐筆 beat_clim）累積 LLR ≤ B(−2.2513) → accept_h0（🔴）→ 該 source 命題產出降級或停。**正面義務**：判讀無命題視為未完成——判讀類 skill 產出大量質性敘述卻無可證偽命題進帳簿，本條把「判讀」升級為「至少留一條可被打臉的話」 | **2026-10-13 審計 INSUFFICIENT-DATA**：n_eff 不足 20（或 0 筆結算），SPRT 繼續；詳 `q.py --forecasts` |
| intel-llm 新聞 LLM 命題（`scripts/intel/prompts/brief.md` 追加 claims 欄 0–2 條，series 白名單機械驗；`scripts/harvest_intel_claims.py` 驗白名單 resolver／查重／p_clim；設計稿 §5） | 2026-09-02 | SPRT（p0=0.5／p1=0.65／α=0.05／β=0.10，n_eff≥20，樣本＝逐筆 beat_clim）累積 LLR ≤ B(−2.2513) → accept_h0（🔴）→ 拿掉 prompt 欄 claims；另 180 天 claims 總數 < 20 → 儀式化認定撤下 | **2026-10-13 審計 INSUFFICIENT-DATA**：n_eff 不足 20（或 0 筆結算），SPRT 繼續；詳 `q.py --forecasts` |
| sop-funnel producer（板機訊號後 91 曆日跑贏 SPY，資料源 `docs/dd-screener/sop-funnel/ledger.json`；claim_template=sop_beat_spy_91d；p 源自建 `data/sop_funnel_base_rates.json`（charter 回測 53 筆 entry_date 起 91 曆日勝率，n≥30 用表否則 PREREG 0.58）；設計稿 §9 F1） | 2026-09-02 | n_eff≥20 起 SPRT（p0=0.5／p1=0.65／α=0.05／β=0.10，樣本＝逐筆 beat_clim）累積 LLR ≤ B(−2.2513) → accept_h0（🔴）→ producer 砍 | **2026-10-13 審計 INSUFFICIENT-DATA**：n_eff 13／20，LLR −2.78 已低於 B 線，待 n_eff 到 20 自動判；維持此勢下輪必處決 |
| grp-seat producer（`docs/engine/arena.json` core_seats／sat_seats 本週席位 91 曆日跑贏 SPY，claim_template=grp_beat_spy_91d；p＝clip(p_clim＋offset)：核心席位 +0.10、衛星席位 +0.05；設計稿 §9 F2） | 2026-09-02 | n_eff≥20 起 SPRT（p0=0.5／p1=0.65／α=0.05／β=0.10，樣本＝逐筆 beat_clim）累積 LLR ≤ B(−2.2513) → accept_h0（🔴）→ producer 砍 | **2026-10-13 審計 INSUFFICIENT-DATA**：n_eff 不足 20（或 0 筆結算），SPRT 繼續；詳 `q.py --forecasts` |
| picks-baofa＋tenbagger producers（`docs/picks/candidates.json` official_baofa 91 曆日跑贏 SPY，claim_template=picks_beat_spy_91d；`docs/picks/tenbagger.json` candidates 365 曆日跑贏 SPY，claim_template=tenbagger_beat_spy_365d；p＝clip(p_clim＋0.05)，十倍股用 p_clim_365d；設計稿 §9 F2） | 2026-09-02 | 各 source 獨立計 n_eff，n_eff≥20 起 SPRT（p0=0.5／p1=0.65／α=0.05／β=0.10，樣本＝逐筆 beat_clim）累積 LLR ≤ B(−2.2513) → accept_h0（🔴）→ 該 producer 砍 | **2026-10-13 審計 SUPERSEDED @ 2026-09-17 精選榜改版**：爆發組退役，來源 0 筆結算；建議停產或改接新來源 |
| risk-gauge producer（`docs/cache/risk_history.json` 1,345 週序列，score 五分位條件 SPY 13 週後更高，claim_template=risk_spy_up_13w；p 源自建 `data/risk_gauge_base_rates.json` 每月首週取樣五分位轉移表；設計稿 §9 F4） | 2026-09-02 | n_eff≥20 起 SPRT（p0=0.5／p1=0.65／α=0.05／β=0.10，樣本＝逐筆 beat_clim）累積 LLR ≤ B(−2.2513) → accept_h0（🔴）→ producer 砍 | **2026-10-13 審計 INSUFFICIENT-DATA**：n_eff 不足 20（或 0 筆結算），SPRT 繼續；詳 `q.py --forecasts` |
| rrg-sector producer（`data/statlab_prices.json` 11 檔 SPDR 對 SPY 象限（Leading／Weakening／Lagging／Improving）條件 63 個交易日跑贏 SPY，claim_template=rrg_beat_spy_63d；p 源自建 `data/rrg_base_rates.json` 3 年月度取樣象限條件表，cell n<30 用 pooled、樣本薄標 lo；設計稿 §9 F5） | 2026-09-02 | n_eff≥20 起 SPRT（p0=0.5／p1=0.65／α=0.05／β=0.10，樣本＝逐筆 beat_clim）累積 LLR ≤ B(−2.2513) → accept_h0（🔴）→ producer 砍 | **2026-09-02 加一提刪一候刪提名**：regime 大類資產環境頁（資料停 2026-07-06、定性非可交易、市況主控台環境磚已吸收其角色）——隨本輪新增 5 條 producer 規則一併登記，供持有人審視是否候刪　｜　**2026-10-13 審計 INSUFFICIENT-DATA**：n_eff 不足 20（或 0 筆結算），SPRT 繼續；詳 `q.py --forecasts` |
| credit-lead producer（信用領先模型：HYG／LQD 比值 21 日對數變化三分位桶條件 SPY 跑贏，claim_template=credit_spy_up_21d／credit_spy_up_63d；p 源自建 `data/credit_base_rates.json`（每月首個交易日取樣，cell n<30 用 pooled）；進議會 spy_up_21d／spy_up_63d 聚合；設計稿 `_forecast_p2_design_20260902.md` §1／§7(b)） | 2026-09-02 | n_eff≥20 起 SPRT（p0=0.5／p1=0.65／α=0.05／β=0.10，樣本＝逐筆 beat_clim）累積 LLR ≤ B(−2.2513) → accept_h0（🔴）→ producer 砍 | **2026-10-13 審計 INSUFFICIENT-DATA**：n_eff 不足 20（或 0 筆結算），SPRT 繼續；詳 `q.py --forecasts` |
| breadth producer（市場廣度模型：11 檔 SPDR 類股 ETF 站上 50 日均線比例固定門檻桶（low<30／mid 30-80／high>80）條件 SPY 跑贏，claim_template=breadth_spy_up_21d／breadth_spy_up_63d；p 源自建 `data/breadth_base_rates.json`；進議會 spy_up_21d／spy_up_63d 聚合；設計稿 §2／§7(b)） | 2026-09-02 | n_eff≥20 起 SPRT（p0=0.5／p1=0.65／α=0.05／β=0.10，樣本＝逐筆 beat_clim）累積 LLR ≤ B(−2.2513) → accept_h0（🔴）→ producer 砍 | **2026-10-13 審計 INSUFFICIENT-DATA**：n_eff 不足 20（或 0 筆結算），SPRT 繼續；詳 `q.py --forecasts` |
| calendar producer（日曆效應模型：月末四日窗／假日前一日條件 SPY 上漲，claim_template=tom_spy_up_4d／preholiday_spy_up_1d；p 源自建 `data/calendar_base_rates.json`；resolver 新增 `vs_base_date` 窗（pxd:／ttp: 域）；兩模板進議會清單但不進 council_summary（窗長不同）；設計稿 §3／§6.1／§7(b)） | 2026-09-02 | n_eff≥20 起 SPRT（p0=0.5／p1=0.65／α=0.05／β=0.10，樣本＝逐筆 beat_clim）累積 LLR ≤ B(−2.2513) → accept_h0（🔴）→ producer 砍 | **2026-10-13 審計 INSUFFICIENT-DATA**：n_eff 不足 20（或 0 筆結算），SPRT 繼續；詳 `q.py --forecasts` |
| kelly_rule paper track（Kelly 傾斜組合：議會 spy_up_21d 邊際 edge＝p−p_clim，edge 絕對值 ≥5 個百分點且 n_sources≥2 且輸入齊全時以四分之一 Kelly 傾斜曝險（E＝clip(1＋0.25×z／σ21, 0.5, 1.5)），否則維持 100%（reason：no_edge／thin_council／missing_input）；`scripts/build_kelly_track.py`／`docs/market/data/kelly_track.json`；paper only 永不連實倉；設計稿 §4） | 2026-09-02 | SPRT（p0=0.5／p1=0.65／α=0.05／β=0.10，n_eff≥20，樣本＝逐月「當月 paper 報酬 − SPY B&H 報酬 > 0」命中序列）累積 LLR ≤ B(−2.2513) → accept_h0（🔴）→ 規則撤下；期間不調參；paper only 永不連實倉。**資料層另計**：連續 8 週因 missing_input E＝1.0 → gaps 標紅（非 kill） | **2026-10-13 審計 INSUFFICIENT-DATA**：n_eff 不足 20（或 0 筆結算），SPRT 繼續；詳 `q.py --forecasts` |
| own-board producer（`docs/engine/arena.json` own_board 中 pass=true 依 score 降冪取前 15（擁有層前 15），claim_template=ownboard_beat_spy_91d／ownboard_beat_spy_365d；p＝clip(p_clim＋0.05)，p_clim 借 `data/dd_verdict_base_rates.json`；設計稿 §11.1） | 2026-09-02 | n_eff≥20 起 SPRT（p0=0.5／p1=0.65／α=0.05／β=0.10，樣本＝逐筆 beat_clim）累積 LLR ≤ B(−2.2513) → accept_h0（🔴）→ producer 砍。**另註**（設計稿 §11.3）：與 D5 甲軌 kill（前 15 名 12 個月超額中位 < 基準連兩輪）互為對照——帳簿以逐筆 BSS／SPRT 判、對方以中位數判，兩者其一觸發即排入校準輪 | **2026-10-13 審計 INSUFFICIENT-DATA**：n_eff 不足 20（或 0 筆結算），SPRT 繼續；詳 `q.py --forecasts` |
| picks-late producer（`docs/picks/candidates.json` baofa 中 late_cycle=true 且 above_w52=true（只因守門被擋、否則會上榜者），claim_template=picks_late_beat_spy_91d；p＝clip(p_clim−0.05)（守門主張晚段跑輸，方向為負才可證偽）；設計稿 §11.1） | 2026-09-02 | n_eff≥20 起 SPRT（p0=0.5／p1=0.65／α=0.05／β=0.10，樣本＝逐筆 beat_clim）累積 LLR ≤ B(−2.2513) → accept_h0（🔴）→ producer 砍。**另註**（設計稿 §11.3）：守門方向檢定＝picks-late 的 BSS 顯著高於 picks-baofa（p 用 −0.05 卻命中率高＝晚段名單其實跑贏）→ 守門撤，回饋對方 D5 | **2026-10-13 審計 SUPERSEDED @ 2026-09-17 精選榜改版**：爆發組退役，來源 0 筆結算；建議停產或改接新來源 |
| mech-nodd producer（`docs/engine/arena.json` own_board 中 src≠"dd-pool" 且 pass=true（無 DD 而機械過閘），claim_template=nodd_beat_spy_91d；p＝clip(p_clim＋0.05)；今日 0 筆，CI 市值回填後才會有；設計稿 §11.1） | 2026-09-02 | n_eff≥20 起 SPRT（p0=0.5／p1=0.65／α=0.05／β=0.10，樣本＝逐筆 beat_clim）累積 LLR ≤ B(−2.2513) → accept_h0（🔴）→ producer 砍。**另註**（設計稿 §11.3）：這條回答持有人的方向題『減少跑 DD、靠機械欄選股』有無實績；與 dd-verdict 進場列同尺對照 | **2026-09-02 加一提刪一提名**：flowmap CTA 複合體尺規（AUM 錨 $250bn 為自估、翻轉位無公開對帳；P3 換 CFTC TFF leveraged funds 前，先審其 flip level 事後命中）——隨本輪新增 7 條 producer／paper track 規則一併登記，供持有人審視是否候刪　｜　**2026-10-13 審計 INSUFFICIENT-DATA**：n_eff 不足 20（或 0 筆結算），SPRT 繼續；詳 `q.py --forecasts` |
| **market-read source**（市況主控台判讀層命題進帳簿；`scripts/ledger_from_editorial.py --source market-read`；`pxd:SPY` 專用改用 25 年 `data/calendar_base_rates_raw_cache.json` 算 p_clim（at_expiry＝t+H_td 收盤 op t 收盤無條件頻率；any_close＝比例 r=value/最後收盤，H_td 內任一收盤穿越 r 的無條件頻率），其餘 pxd／monitor 沿用既有規則；`scripts/check_market_read.py` 機械 critic 取代 LLM critic（schema／ref 可解析／forces／horizons／forecasts 5–8 筆前四型別凍結／禁語／falsifiers／deviations／全形標點十項檢查）；設計稿 `_market_read_design_20260903.md` §2.3） | 2026-09-03 | §0 拍板 2「判讀必進帳簿」——市況主控台判讀層是頁面主體，若不進帳簿受同一把 SPRT 尺檢驗，總經判斷就不受淘汰賽約束；每次判讀 5–8 張命題（三框架方向各一、3 個月回撤一、其餘取自證偽表） | 同 SPRT 條款（p0=0.5／p1=0.65／α=0.05／β=0.10，n_eff≥20，樣本＝逐筆 beat_clim）累積 LLR ≤ B(−2.2513) → accept_h0（🔴）→ 判讀層降為「評論」（頁面拿掉機率、只留文字與證據）。**正面義務**：每週至少一次判讀，無命題視為未完成；判讀 as_of 超過 10 天頁面整塊灰化、只顯機械讀法 | **2026-09-03 加一提刪一候刪提名**：`stock_pulse.fresh` 門檻（60 天 10 筆，`scripts/build_market_state.py::build_stock_pulse`）——判讀層上線後「個股層要不要說話」改由判讀者負責，此機械門檻是否仍需要留存，交 2026-10 校準輪審視　｜　**2026-10-13 審計 SPRT 判紅 → 降為評論（持有人 2026-10-13 拍板）**：21 筆、n_eff 21、LLR −4.66、BSS −0.66，accept_h0。`read.json` 改 `mode: commentary`：不寫機率、不落帳；`ledger_from_editorial.py --source market-read` 略過；頁面拿掉機率；SKILL／AUTO_ROUTINE／check_market_read 同步。歷史命題保留。`stock_pulse.fresh` 門檻候刪提名仍待審 |
| **DD 規則精簡（A1–A4＋撤配額＋B1–B9 條件式）**：A1 反證合併為單一 canonical 紀錄 `premortem.blind_spots[]`（三視角：論點失敗／論點成功但股東經濟變差／價格已反映太多；steelman・失敗故事・第二敗局・自我攻擊・trap 判斷依據・`plain.fears`／`how_to_lose` 一律引用不重寫）；A2 ROIIC／再投資率／內生成長上界只在 `moat.roic_durability` 推導一次，§6.D 與情境 sanity check 改引用並只解釋口徑差；A3 `plain.*` 只保留 dd_brief 無機械 fallback 的子欄位，`reasoning` 撤行數地板；A4 前份 20 欄漂移仍逐欄記值、文字改按 `cause`（價格變動／新證據／方法變動）分組，`prior_field` 接受欄名陣列，validator 與 `dd_delta.py check` 同步改為「每個變動欄須映射到一個原因條目」；撤配額六項（逐字稿 ≥12 條→內容涵蓋、reasoning 行數地板、Pattern match 不得說無可比、Max DD 觸發時點與恢復年數改選填、QC-53 32 條改問題字典撤逐條作文、同一結論多份清單重答）；B1–B9 強制展開改條件式（TAM／分部模型／十年併購史／估值多模型／10Y 壓測／假設三期限／矛盾兩分支／覆蓋軸查詢數／舊季摘要），未展開須填 `{"expanded": false, "reason": …}`＋重新展開觸發，頁面渲染「未展開：理由」（`judgment-rules.md` §0.5、`judgment.schema.json`、`validate_judgment.py`、`validate_digest.py`、`validate_evidence.py`、`dd_delta.py`、`dd_brief.py`、`gen_dd_tables.py`、`dd_prompts/{judge,digest,coverage}.md.tmpl`） | 2026-09-10 | Codex 規則必要性審查（`notes/site-internal/dd/_codex_rule_scope_audit_20260910.md`）：現行條文要求「每個問題另寫一份答案、每個可能性另建一套數字」——同一組反證在 §12 steelman／§13 pre-mortem／§18 自我攻擊／trap 五問／`plain.fears`／`how_to_lose` 被要求重寫五到六次；ROIIC 在 §5.R／§6.D／§10 各推導一次；四個量化區塊不論估值是否承重都強制展開。持有人 2026-09-10 拍板：保留七項基本面骨架，砍「每檔都必須完整展開」與「同一判斷重複寫好幾次」；B10（倉位方案／PM 邊界）與決策矩陣門檻不動 | **同一證據快照盲審（下輪 2026-10 校準同步）若發現：因被取消的必做項導致（a）關鍵反證漏失、（b）數字口徑或來源錯置、或（c）應展開的重大問題未展開，任一 ≥1 例 → 該項立即恢復必做（逐項恢復，不整批撤回）。**方法變更造成有理據的分歧不自動判錯，也不得以「兩模型同意」當作正確；不等股價結果才承認流程漏查。反向：連續 8 份判斷物三視角反證齊備、未展開理由具體可稽核、且 Stage 1G 未因精簡新增判斷級 🔴 → 轉常設 | **加一提刪一：提名 QC-51 同形狀 peer 裁決一致性對帳**（本簿既有列，2026-10 審計欄仍空白）——v17 無頭三段制下判斷 agent 只讀證據包、`prior_dd` 不含 peer 近期裁決，該條在實檔的觸發率與「觸發後是否真的改過裁決」均無紀錄，與 AR≥4 型死閘同形狀，請 2026-10 校準輪一併裁定 KEEP／KILL　｜　**2026-10-13 審計 INSUFFICIENT-DATA**：需「同一證據快照盲審」（持有人另行安排），本輪機械層未做；加一提刪一提名的 QC-51 已 KILL |

| **v18 基準版（六問骨架＋一次判斷，只精簡內容）**：判斷規則檔改以六個核心問題為骨架（怎麼賺錢／競爭優勢／成長／現金與資本配置／估值／可能看錯在哪），每題列最小交付物＋展開觸發＋硬接線，archetype 換尺優先於六問預設尺；刪掉與 always-on reference 逐條重複的段落（估值燈四色與三個盲點救援、品質分 veto、signal 對映、long_term_confidence 映射→`timing-appendix.md`；ROIC 四象限與四檢查點判準→`roic-durability.md`）、5×5 換尺對照表、固定交表要求與同一結論的第二份抄本；schema required 184→137（固定表格逐欄子項、與權威欄同源的 `appendix_a` 投影欄、`reasoning` 非六問模組改選填，`decision_inputs` 22 欄／`decision_out`／`scenario_ref`／`eps_meta`／dd-meta 直讀欄／`premortem.blind_spots`／`contradictions`／`triggers`／四個條件式區塊 key 全部維持必填）；`plain.six` 六問白話取代 `plain.five`，`gen_dd_tables` 對降選填的投影欄改從權威欄機械投影（`judgment-rules.md`、`judgment.schema.json`、`validate_judgment.py`、`dd_brief.py`、`gen_dd_tables.py`、`dd_prompts/judge.md.tmpl`、`dd_templates/brief.html`） | 2026-09-10 | v18 設計稿 r2（`notes/site-internal/dd/_v18_inverted_design_20260910.md`）＋Codex 二讀（`_codex_v18_r2_review_20260910.md`）：v17 判斷段占成本 63%、Fable 每檔 output 5–18 萬 token 而 `judgment.json` 僅約 37KB，**疑似**大量花在重複作文與整包重寫（未證實）；持有人拍板「查證與計算不能省，重複作文可以省；同一結論不用換五個地方再寫」。本輪只做 prompt／schema／渲染／驗證相容調整，**不做自動補查、不做 undecidable 旗標**（另立工作包） | **成對驗證（同一份證據包、同模型設定，一乾淨一爭議）出現任一即回退規則檔到 WP-E 版（`judgment-rules.md` 45,359 bytes 版本）**：(a) 新版漏掉舊版有的關鍵反證或承重數字 ≥1 例；(b) 新舊裁決分歧且經審為**新版的證據或推理不成立**（方法不同造成的有理據分歧不自動判錯，也不得以「兩模型同意」當作正確）。反向：連續 8 份六問齊備、Stage 1G 未因精簡新增判斷級 🔴，且成對驗證顯示總耗時與總成本改善（output token 只作診斷指標，不單獨當否決線）→ 轉常設 | **加一提刪一：提名「估值燈盲點 1 救援」**（本簿既有列，v12.x，2026-10 審計欄仍空白）——v18 把估值燈全文收斂到 `timing-appendix.md` 單一居所後，盲點1 與盲點3 兩條救援路徑並存且合計上限一級，事後根本分不出是哪一條救的；其觸發率與救援放行組後續報酬從未回填，與 AR≥4 型死閘同形狀，請 2026-10 校準輪一併裁定 KEEP／KILL 2026-09-11 持有人裁定：TXN 成對驗證 1 例反證門檻消失屬待裁定→補措辭（WP-G）後以 FIX 受控比較重驗，不回退。 2026-09-11 第四輪裁定（FIX 受控比較後）：kill 形式觸發第 2 例（kill_metrics 換指標無歸因），持有人裁定**保留 v18**（理由＝研究骨架，非成本），補「門檻變動必歸因」機械檢查與終端年契約；第 3 例直接回退。　｜　**2026-10-13 審計 SUPERSEDED @ v20（2026-09-17 dd2）**：管線已換代；加一提刪一提名的盲點 1 已 KILL |

| **v19 契約（判斷檔只留判斷，其餘由一處程式投影）**：`meta.contract`＝`v19` 為判別；判斷者只寫六問 `answers`（結論句＋短理由＋`fact_refs`＋結構化判斷值）、`scenario_inputs`（三支 EPS 路徑／終端倍數／機率／Max DD 範圍與依據）、`counter_evidence`（三視角反證、矛盾裁定、觸發器、致命指標、行動條件的唯一居所）、`decision_inputs` 九個 judge-owned 欄、`thesis`／`appendix_a`／`eps_meta`；其餘舊頂層欄與 13 個 `decision_inputs` 機械欄由 `scripts/dd_project.py` 一處投影（P-01…P-25），既有檢查與渲染全部改讀該視圖，**檢查語義不變**。事實搬進 `facts.json`（六問事實表＋不按方向裁掉的 `findings_digest`），`answers` 只准引 fact id。程式只做算術與映射：`path_risk`（既有切點）、`capalloc_grade`（既有計分卡加總）、moat 合併分可算；**moat 等級、估值燈、品質分、`signal`、EPS 路徑、機率、Max DD 範圍一律判斷者明示**，缺就留空讓檢查報缺、不填預設。終端年契約定死（判斷日起第 5 個完整會計年度，`base_eps_path`＝共識三年錨），v19 形狀 J2 年期檢查升 FAIL、舊形狀維持 WARN（`judgment.schema.json` 的 `v19_contract`、`dd_project.py`、`dd_facts.py`、`validate_judgment.py`、`gen_dd_tables.py`、`dd_brief.py`、`dd_bundle.py`、`dd_delta.py`、`dd_schema/{facts,judgment-v19,decision_inputs,judgment-to-ddmeta,section_map}`） | 2026-09-11 | v19 計劃書（`notes/site-internal/dd/_v19_plan_20260911.md`）＋Codex 複審（`_codex_v19_plan_review_20260911.md`）：v18 的判斷 agent 要自己從 250KB 證據包挖數字、對口徑，再把同一個結論在評分欄、燈號欄、`plain`、`reasoning`、決策輸入各寫一次；持有人原則「Fable 只在五個關鍵點出手；每個事實只收一次、只判一次、只寫一次」。本包只改契約與接線，不跑模型、不改判斷門檻、不動 `dd_decision.py` 矩陣 | **同證據對照（v18 vs v19 各跑一次判斷＋閘）發現 v19 漏掉 v18 有的關鍵反證或承重數字 ≥1 例 → 該候選未通過，修正後重驗**（不因「將來可能補一句規則」視為通過）；另兩條同時成立即回退 v18 契約：① 投影視圖讓既有檢查（J1／J2／J6／同源／反證三視角）在 v19 檔上靜默略過 ≥1 例；② 程式投影出的欄位與判斷者原意不符 ≥1 例（例如 `capalloc_grade` 加總與判斷者明示的等級相反）。反向：連續 8 份 v19 判斷物的六問齊備、fact_refs 全可追溯、Stage 1G 未因契約改制新增判斷級 🔴，且成對測試顯示判斷段時間與成本下降 → 轉常設 | **加一提刪一：提名「估值燈盲點 3 上修救援」**（本簿既有列，v14.6）——v19 把 `val_light` 明確劃為判斷者必填、並要求 `val_light_derivation` 與分母依據各一句，兩條盲點救援的觸發與救援實績仍從未回填；與盲點 1（v18 已提名）同形狀，請 2026-10 校準輪一併裁定 KEEP／KILL　｜　**2026-10-13 審計 SUPERSEDED @ v20（2026-09-17 dd2）**：v19 同證據對照候選未通過（承重數字漏 4 例）；加一提刪一提名的盲點 3 已 KILL |
| **v19 WP-H2-1（擋門三項、判斷一回合、正規化邊界）**：①**擋門三項**（v19 形狀專屬，舊形狀一字不改）——事實檔缺／不可解析／自身 `dd_facts.py check` 不過即 FAIL；`scenario_meta` 缺或 J2 沒真的算（Max DD 恆等式輸入不全）即 FAIL；`answers[].fact_refs` 指到事實表沒有的 id 即 FAIL。另把 `minItems` 換成「必要項目是否有回答」：§5.R 四檢查點（需求基礎值／決策層級／價值鏈分配／社會容忍度）各要一句判讀或一句不適用理由，同業對照要嘛每家一句 `strategy_note`、要嘛寫 `moat.peer_na_reason`——**空物件與空陣列不算回答**。②**判斷一回合**：`judge.md.tmpl` 改五出手點（論點與唯一致命數字／護城河方向與再投資報酬／情境樹假設／反證裁定／決策輸入），判斷 agent 只 Write `judgment.json` 一個檔（`scenario.json` 由 `dd_project scenario` 產生），`judge check` 由 orchestrator 代跑；bundle 換瘦身包（事實表全文＋不按方向裁的 findings_digest＋最新一季逐字稿＋規則精簡版＋archetype 條件載入，不再帶證據包緊湊版與 digest 全文），schema 速查切到 `v19_contract`。③**正規化邊界**：`dd_project.py normalize` 只准修路徑、確定的欄名映射、單物件包陣列三類；理由／評級／false／門檻／機率一律不補，修不掉就讓 validate FAIL → 一輪 patch map（上限 1）→ 仍 FAIL 即停下印「交指揮者」、不回退 loop、不發布。另：同業數字、期間、口徑、來源搬進 `facts.peer_comparison`，`moat.spread_table`／`competitors` 改由程式投影（`validate_judgment.py`、`dd_project.py`、`dd_facts.py`、`dd_bundle.py`、`ddreport.py`、`dd_schema/{facts.schema,judgment.schema}`、`dd_prompts/{judge.md.tmpl,judge_oneshot_tail.md.tmpl,facts.md.tmpl}`、`references/v16/judgment-rules-v19.md`）　**H2-3 補強（2026-09-11，Codex 複審三裁定＋兩接線缺口）**：①判斷包把前三季摘要以**壓縮全表**帶回（每條一行「季別｜topic｜claim｜方向」，方向欄只有 item 自帶或 `topic=="risk"` 代理，不臆造）——機械初稿不會把只出現在摘要裡的反證抬進事實表，而事實檢查對這種漏失是 0 FAIL、0 WARN；有逐項來源覆蓋檢查前不得移除。事實表 spawn 失手退回機械初稿時 manifest 記 `facts_incomplete=true` 且**判斷段不開跑**（`--replay-from` 除外）。②規則檔改單一人工來源：`judgment-rules.md` 加 `<!-- only:v18/v19 -->` 段落標記，`judgment-rules-v19.md` 降為 `scripts/dd_rules.py build-v19` 的產物並帶來源版本戳，戳不符即拒組判斷包（pre-commit 同擋）。③v19 產物的 70KB 整檔 floor 換成 `scripts/validate_report_v19.py` 的結構驗收（六問各 lead ≤40 字＋≥2 條帶 fact id 的條列／三視角各 ≥1 條／新資金・已持有・清倉三條行動條件／H1–H3・情境樹・觸發器・版本紀錄非空表／數字 ⊆ 白名單／佔位不算過），legacy 版面維持 bytes floor。④正式流程組頁補傳 `--layout v19`；⑤閘 bundle 補上被引用事實的值・期間口徑・來源原文與負向／衝突條目；⑥E5 改讀同業矩陣（優先 `facts.peer_comparison`，舊窄形狀 fallback），撤掉 `render_v19_spread_html` 平行函式 | 2026-09-11 | Codex 對 WP-H1 的複審（`notes/site-internal/dd/_codex_v19_h1_review_20260911.md`）用 fixture 實際重現兩個漏擋：事實檔不存在仍 0 FAIL（引用核對與部分投影靜默跳過）、`scenario_meta` 不存在仍 0 FAIL（J2 算術檢查整段略過，`validate_judgment.py:501`）。「J2 已硬擋」當時只涵蓋『資料存在、算出矛盾』，不涵蓋『資料缺失、根本沒算』。裁定 3 同意護城河表**部分**搬移：同業數字搬事實表，「對手無力價格戰」、優勢持續性與四檢查點燈號仍是判斷。本包不跑模型、不改任何判斷門檻、不動 `dd_decision.py` 矩陣 | **①擋門三項在真跑中誤擋合格判斷物 ≥2 例（事實表本身合格、情境也算過，卻被這三條之一擋下）→ 該條降為 WARN；②「必要項目是否有回答」在 8 份 v19 判斷物中零攔截（從未擋下任何空物件或缺理由）→ KILL，退回 schema 的長度檢查；③正規化邊界：若出現「程式修了形狀但改動了判斷語意」≥1 例 → 立刻收回 normalize、改為純報錯；④patch 上限 1：若「停下交指揮者」在 8 份中觸發 ≥3 次且人工裁定皆為『再跑一輪就會過』→ 上限放寬回 2 並重新計數**　**H2-3 三條**：⑤結構驗收在 8 份 v19 完整版中零攔截（從未擋下任何缺問／空表／佔位）→ KILL，退回 bytes floor 或改門檻；⑥結構驗收誤擋合格報告 ≥2 例（六問真的寫滿、只是 fact id 密度不足）→ `MIN_FACT_REF_BULLETS` 由 2 降為 1 並重新計數；⑦`facts_incomplete` 擋門在 8 份中觸發 ≥3 次且人工裁定皆為『初稿其實夠用』→ 降為 WARN | **加一提刪一：提名「QC-49 裁決 hysteresis」**（本簿既有列）——v19 的 `counter_evidence` 已是觸發器唯一居所、前份觸發器逐條可追，hysteresis 的「引用不出就承繼前裁決」是否仍有邊際救援值得一驗；請 2026-10 校準輪回填其觸發次數與救援／誤傷實績後裁定 KEEP／KILL　｜　**2026-10-13 審計 SUPERSEDED @ v20（2026-09-17 dd2）**：v19 管線已被 dd2 取代；加一提刪一提名的 QC-49 經審保留（KEEP） |

**哨兵（sentinel-noise，非規則，記錄用註記，2026-09-02）**：每筆 producer 落帳（rv／vix／cot／tsmom／vrp／dd-verdict／macro-falsifier）同時 append 一筆哨兵 twin（`id={id}_sn`、`twin_of={id}`，命題／resolver／episode_id／block_key／p_clim 全同本尊，p=clip(p_clim+ε, 0.05, 0.95)，ε~N(0, 0.15)，seed=int(sha256(id).hexdigest()[:8], 16)，設計稿 §3.4）。哨兵不計入任何「本站預測」數字、不進其他 source 的 n_eff，成績單獨立一列。**哨兵判綠＝記分機制壞掉；哨兵遲遲不判紅＝淘汰機制無力**——兩個方向都要看。哨兵本身是驗證機制的對照組，不是待驗證的判斷類規則，故不登記 kill condition。

### 2026-10 審計提名：決策矩陣 row 1（signal=X → 迴避）的未成文例外（v16 回溯考卷發現，2026-09-03）

`scripts/dd_decision.py check-all --infer-from-html` 對 31 份現行 v15 DD 機械重算裁決，30/31 相同；唯一不同＝`DD_5398KL_20260811`：dd-meta `signal=X` 但報告以「X 觸發原因為獲利品質崩壞、非舞弊／持續經營疑慮」自行降為觀望，矩陣條文 row 1 無此分支。**本輪不改條文、不改腳本**（PREREG 凍結）；提名 2026-10 校準輪裁定二選一：(a) row 1 加「X 四子因分軌」並登記 kill condition；(b) 維持 row 1 字面，5398KL 重裁為迴避。另兩條腳本化時發現的歧義同列審計：rows 9 vs 10 重疊無優先序（腳本採「最具體者優先」10>9b>9，NVDA 自述一致）；row 9b「進場·條件式（長波段佈局）」無獨立 `dca_verdict` enum（下游只見「進場」，丟失分批訊號）。歸因細節：`scripts/dd_schema/decision_inputs.md` §5。



## 2026-09-11：持有人授權的 v19 簡化修訂

本次取代前述 H2 的「事實表獨占數字來源」及「判斷包必須比舊版小」要求。事實表維持引用索引，判斷與審核都讀同份原始 evidence 全文；索引漏收可引用來源路徑、期間與口徑，不得捏造 fact id。組包時移除舊技能文字中相衝突的來源限制，技能檔本身不修改。分類正規化撤掉中文關鍵字猜測與 other 備援；未知值交回既有 schema 報錯。審核結果綁定輸入與審核檔內容，修補後最多重審一次；組頁及完成前共用最終驗收，附錄納入原有洩漏詞表。

不增加投資門檻或判斷欄位。驗收使用同份證據回放；若原始來源無法追溯、未知分類被自動改意、修改輸入後仍重用舊審核，或不合格最終產物被放行，該候選立即停止採用並修正。本輪不據單一 FIX 案例宣稱成本改善；完整輸入會增加讀取量，須以之後獲授權的實跑另驗。快速版保留。

## 2026-09-11：研究直接組頁與一次修補的候選流程

持有人授權先完成程式與離線測試。證據完成後，v19 研究正文直接組頁，正常只需研究與獨立審核兩次呼叫；語法、格式與內容修補共用一次，修過內容仍須獨立重審。保留完整來源快照，原始證據與摘要改變須新建 run。反證欄位衝突停止處理，不猜合併；未知催化劑評級不得自動設 null。IRR／EV／asym 的權威來源仍為程式結果。

新增完整性驗收：關鍵數字無法追溯或必要正文缺失，即使沒有判斷紅燈，也不能完成報告。新研究交稿時檢查財務與最新一季的正文，沿用 quality 物件，不另派散文模型。此項不調整投資判斷門檻；未經真實品質對照不能宣稱已可取代正式研究。

淘汰條件：同資料對照出現關鍵反證、數字口徑、推論或行動條件漏失一例，即停止採用直接組頁候選；來源齊全的合格稿被完整性規則誤擋時，保留案例並修正該檢查，不以降低來源或分析要求處理。效率若未達設計目標，記為效率未過，不壓縮證據或降低品質補足。詳見 `_v19_redesign_offline_handoff_20260911.md`。本次未呼叫模型、未發布。

## 2026-09-13：市況訂閱更新的候選完整性檢查

`market_refresh.py` 不新增市場方向或投資門檻。新增證據版本與前版判讀核對、結構化數值／來源日對帳、正文雜湊綁定獨立冷讀，以及頁面機率與真實預測帳簿對帳。來源不完整必須揭露，缺少歷史不得回填舊日判讀。上述是資料完整性要求；若完整合格稿被誤擋，保留案例並修正檢查，不以取消來源對帳解決。若改動正文仍能重用舊冷讀、引用錯批證據仍能發布、或畫面與帳簿不同而未擋下一例，立即停止採用候選發布流程。

候選運作門檻：主要行情（monitor:sp500）的來源日或市況合成日超過四個曆日，阻止新版本發布；其他來源偏舊則揭露，不能假裝更新。淘汰條件：八週內因正常交易所長假而誤擋仍為最新可得行情達兩例，撤掉固定四日門檻，換成交易日曆核對後重新驗收。此門檻不是看多／看空訊號。

本輪只完成程式與離線測試，未啟用雲端任務或放行。詳見 `notes/site-internal/root/_market_subscription_refresh_20260913.md`。

## 2026-09-14：市況待驗證問題板試行

持有人要求補入當下主要／替代解釋、反對證據、尚未解釋現象與下一驗證點，本次由 Codex 訂閱完成。問題板為質性研究追蹤，沒有新增機率、價格目標或實倉決策；保留既有 market-read 機率與落帳日期，不把研究提問當成新數值預測。

每題保存當期引用與獨立冷讀。引用變動、缺失、逾期或驗證日到期，只提示重評，不機械改判。廣度觀察沿用原判讀 60% 的短期均線占比，長期占比以本期保存值核對；信用觀察沿用高收益利差 3.5% 與初領 26 萬。三個日觀測與兩次週報用於安排人工核對，未經回測校準，不構成獨立交易門檻。重疊信用指數不能多算一票，微幅跨線需檢查修訂。

淘汰條件：若引用更新後仍冒充原日已知、過期問題仍顯示有效、正文改動能沿用舊冷讀，任何一例立即停止發布候選並修正。八週後檢查人工重評紀錄；若題目始終不能被證據提高或降低信心，刪除該題或重寫可驗證條件，不以加長解釋維持。若三日／兩週安排反覆將修訂或噪音判成方向改變，撤掉這個持續性條件，重新用實際資料品質與獨立來源定義核對方式。

## 2026-09-16：MA ✅/🟡 對決策矩陣合併（持有人拍板，dd2 v20 TSM 案例）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **MA 🟡（排列完整、W250 13 週斜率 −3～+3%）對 baseline row 9/10 視同 ✅**；🟠／`-` 走 row 9b；❌ 語意不變（`dd_decision.py` `MA_GREEN`／`MA_MID`；decision-layer.md row 9/9b/10；timing-appendix §F 六態照算） | v20 (2026-09-16) | TSM 2026-09-16：W250 斜率 2.91% 差 0.09pp 未過 +3%，核心→衛星；母體 265 檔 W250 斜率中位 1.4%、僅 19% >+3%，140 檔排列完整多頭有 74 檔被標 🟡、22 檔在 2～3% 邊緣——5 年均線斜率是落後指標，卻獨力決定核心／衛星且無遲滯 | ①改判後 90 天內，因本條由 🟡 升 row 9/10 的名字進場後跌破 W104 累積 ≥2 例；②2026-10 校準輪「🟡 進場組」forward return 顯著低於「✅ 進場組」（差 > 10pp）。任一出現 → 撤回，🟡 復歸 9b | **2026-10-13 審計 KEEP（2027-01 再審）**：進場組 MA ✅ td28 −0.6%（n=35）對 🟡 −7.8%（n=15），差 7.2pp 未達 10pp；規則後 🟡 受益樣本僅 2 份（TSM 09-16、TPR 10-05）均未成熟。🟠 進場組也 −7.1%，數據傾向「✅ 優於非 ✅」，下輪再看 |

加一提刪一（本次提名候刪審查）：timing-appendix §F「🟡 觀察池（剛站回 W104，站上 < 4 週）」——從未被任何機械路徑算出（`dd_screener_ma`／`build_quality_entry` 六態映射無此分支），兩輪 0 觸發即為裝飾條文。

## 2026-09-17：精選榜改版（爆發組退役、十倍組改 v5 小市值池）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **精選榜改版：爆發組退役、十倍組改 v5 小市值池**——「爆發・循環上修」組（`scripts/build_picks.py` 原 `build_baofa()`）整組退役，`docs/picks/candidates.json` 的 `official_baofa[]`／`baofa[]` 改寫死為空陣列並掛 `retired_groups.baofa`（比照長熬 2026-07-29 退役先例）；「十倍」組（`scripts/build_tenbagger.py`）**全面重寫**：不再自建結構六條件 gate-set（3 年營收 CAGR／毛利/內部人/稀釋/EV-S 逐檔 yfinance 掃描），改**逐字重用** GRP 席位 v5 資格閘（`scripts/engine/grp.py` `quality_gate`／`durable_5y_v5`／成長閘含基期效應／`grp_score`／`pool_sort_key`／`in_pool`／`timing_lamp`，經 `scripts/engine/build_arena.py` `row_dict`／`_flat_view` 呼叫）跑在 $10億–$200億市值帶（GRP 席位 $200億地板之下，零重疊是設計）；母體讀 `data/engine/universe.json` ∪ `docs/dd-screener/latest.json`（`--include-non-dd` 已把 QGM 品質池併入同一套 v5 欄位），查不到 v5 欄位或市值未知者計入「資料不足」如實列計數，不猜測湊池。無核心席、無月頻輪動（「只看不進倉位」），改為每日隨 GRP 席位 `--daily` 一起重算（`.github/workflows/daily-taipei-morning.yml` Step 2b，鏡射進 `daily-non-fundamental-refresh.yml`）。`scripts/generate_list_forecasts.py` 的 `picks-baofa`／`picks-late` producer 降為 dormant（PREREG claim_template 保留不刪，讀空陣列自然產生 0 筆草案並印明理由）。 | 2026-09-17 | 持有人拍板：爆發（循環拐點型）追的是循環股價格動能，與 v5 席位引擎 thesis「品質派資格 ∩ 獲利上修排序 ∩ 突破還原歷史新高、價格動能整個退出排序」正面矛盾；站上記分板顯示循環轉折形狀（n=20）期中報酬中位數 −2.8%、虧損率 55%，是輸家形狀不是贏家形狀，沒有理由讓精選榜繼續產這個形狀的候選。十倍組原 gate-set（v0.1/v0.2）是與 GRP 席位完全獨立的一把尺（機械抓取六條件 vs 品質派資格＋上修排序＋歷史新高板機），兩把尺長期並存造成「同一頁兩套邏輯、讀者要學兩遍」的認知成本，且原 gate-set 從未做過回溯考卷驗證（未調參常數，見舊檔頭「未調參」標記散布六條件）；統一為同一套已通過 v5 校準的規則，只換市值帶，是更低風險的做法。2026-09-17 追記：原始母體（`data/engine/universe.json` ∪ `docs/dd-screener/latest.json`）只有 56 檔落在 $10–200 億市值帶，池長期掛零主因是母體太窄，不是規則太嚴——新增第二個 Koyfin 母體（篩選器 `dd_smallcap_v5`：美股含 ADR、市值 $1–20B、ROIC≥15%、FCF Margin≥10%，watchlist `dd_smallcap`，209 檔）餵同一套 v5 規則，資格閘與排序邏輯不變，只是把 56 檔的窄母體換成 209 檔（詳見 `notes/site-internal/root/_koyfin_smallcap_watchlist_20260917.md`）。 | 小市值池「可買」名單（時機燈綠/橘）連續 8 週掛零、且同期 GRP 席位可買名單非零（顯示不是市場普遍無標的，是市值帶下規則系統性篩不出東西）→ 檢討是否小市值股結構性缺 Koyfin 三年期成長預估（`eps_fy1_fy3_cagr_pct`），若命中率長期 <10% 則考慮成長閘對此帶降級為 2 年 fallback 可採計（不同於 GRP 席位本身的門檻，需另立分支，不可直接改 `grp.py` 通用常數）；或 12 週小市值池「可買」名字中位報酬連兩次月度對照顯著落後同期 GRP 席位「可買」名字 ≥5 個百分點 → 降為 display-only（拿掉「只看不進倉位」的隱含期待，改標「觀察池，無績效追蹤意義」）。 | **2026-10-13 審計 INSUFFICIENT-DATA**：09-17 上線，kill 看連續 8 週與 12 週報酬，窗未到 |

加一提刪一（本次提名候刪審查）：**v2 乙軌雙守門**（峰頂／共識路徑下彎，`scripts/build_picks.py` 原 `build_baofa()` 內）——隨爆發組整組退役，這條規則已無任何呼叫路徑（orphaned code，本次一併刪除），提名審計欄正式記為「已隨來源退役，非規則本身失效」，供 2026-10 校準輪存查，不再視為待審的獨立判斷類規則。

## 2026-09-18：v5.1 估值閘（機械取代 DD 估值判斷）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **估值閘（v5.1）**：GRP 席位資格閘新增第七道——PEG（`live_peg` 現價重算優先，缺則 `peg` Koyfin）>2.0，或 PE NTM 相對五年均倍數（`pe_vs_5y_x`，dd-screener 已算好）>1.75，任一則紅即整體排除、不進池；兩者皆缺不算否決，標 ⚪ 缺值（僅記錄，不當作綠燈）。這是入池／月頻換席時的資格閘，**不是**月中硬否決——`build_arena.hard_veto_v5()` 七項維持不動，核心席不因估值轉紅在月中被踢，要等下一次月頻整批重選才反映（`scripts/engine/grp.py` `valuation_gate()`／`grp_score()` 新增 `veto_valuation`／`valuation`；`scripts/engine/build_arena.py` 池表與全母體看板新增「估值」欄、legend／rule_line 補一句、why chip 新增比對規則；`docs/cockpit/index.html` 陣容段文案同步） | 2026-09-18（倍數門檻 1.5→1.75 同日改） | 持有人 2026-09-18 拍板：估值進場判斷從 DD 報告移交機械——DD 報告才有的五年本益比分位是 DD-only 欄位（沒 DD 的名字沒有這欄），v5.1 起沒 DD 也要能判估值，故改用 dd-screener 既有的 PE NTM 相對五年均倍數（`pe_vs_5y_x`）代替分位；門檻不是新創數字，PEG >2.0 沿用既有品質閘 `peg` 欄門檻（`threshold: 2.0`），倍數 >1.5 沿用 dd-screener 既有 `pe_vs_5y_flag`（`pe_vs_5y_x > 1.5`）的既定切點 | 兩季（約 6 個月）內，被本閘剔除（估值閘紅燈、其餘資格皆過）的名字事後報酬中位數優於同期池中位數 → 撤回此閘，估值判斷交還 DD 或降級為純顯示；或兩季內紅燈剔除名字 <3 檔（樣本不足以判斷）→ 延長觀察期一輪，暫不下結論 | **2026-10-13 審計 INSUFFICIENT-DATA**：09-18 上線，kill 看兩季，窗未到 | **（月頻、月中不踢的部分已被 2026-11-05 估值閘續抱列取代：現行為每週六重選，還沒切換 Supertrend 的現任只差估值閘時續抱、不加碼。）**

## 2026-09-18：主母體加 Koyfin 大市值來源（DD 選配落實）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **主母體第三來源（largecap-koyfin）**：dd-screener 主母體（`UNIVERSE_MODE=="dd"`）在既有 DD 池 ∪ QGM 供給列之外，新增第三個 ticker 來源——Koyfin 篩選 `dd_largecap_v5`（美股含 ADR、市值 ≥$200 億、ROIC LTM ≥15、FCF Margin LTM >0），xlsx family `DD_largecap_EPS_estimates_`，供給列 `universe_source="largecap-koyfin"`，不設 `--include-non-dd` 之外的獨立開關（跟 QGM 供給列不同，largecap 來源在 dd mode 一律載入）。實作沿用小市值池的 `_smallcap_universe_entries()`（新增 `source`／`existing_tickers` 參數化，不複製一份），Koyfin xlsx 快照合併進 `enrich_ticker()` 讀取的 `excel_snapshot`（DD_universe 快照撞名優先）；`scripts/engine/build_arena.py` main() 母體過濾只留 `universe_source=="largecap-koyfin"` 列不被下修，不比照 QGM 供給列整批丟給 `load_qgm_rows()`——耐久／市值等欄位走既有 `enrich_ticker()`／`fetch_caps()` None-safe 路徑，同 QGM／smallcap 供給列先例。 | 2026-09-18 | 母體實際只有 252 檔 DD 加 27 檔 QGM，「DD 選配」形同虛設——沒 DD、也不在 QGM 品質池的大型股進不了引擎候選池。持有人 2026-09-18 沿用小市值池同一套 Koyfin 篩選骨架，市值帶改成 ≥$200 億；FCF 門檻從小市值池的 ≥10 放寬到 >0，因為品質閘本體的資本支出豁免路（ROIC ≥25 且 FCF ≥0）需要這批名字先進得了清單才吃得到豁免，門檻不放寬會在清單這一關就先被擋掉。 | 第二份 `DD_largecap_EPS_estimates_` 快照建立（上修基準補齊）後兩個月內，largecap-koyfin 供給列裡通過 `durable_5y` 耐久閘、入池後又因 FCF 轉負被品質閘剔除的比率 ≥50%（豁免路誤放閘）→ FCF 門檻收緊回 ≥10 或另立門檻；或連續兩次月頻換席，largecap-koyfin 供給列合格入池數維持 0 → 檢討 Koyfin 篩選骨架是否系統性篩不出大型股候選，重新校準門檻。 | **2026-10-13 審計 INSUFFICIENT-DATA**：第二份快照建立後兩個月，窗未到 |

## 2026-09-18：VCP 深度 1（底部緊度只當標籤與 🟡 排序）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **VCP 深度 1（底部緊度只當標籤與 🟡 排序）**：dd-screener（`scripts/build_dd_screener.py` `compute_vcp_tag()`）對距還原權息歷史新高 10% 以內（`ma.dist_ath_pct ≥ −10`，與 `timing_lamp()` 紅燈同一條線）的名字，重用既有 5 年日線（`compute_daily_5y_highs()` 已下載的 High/Low/Close/Volume，不再多開一次全母體下載）跑 `vcp_core.calc_vcp()`（原在 `scripts/screener.py`，因 import-time 副作用搬出成獨立模組），算出回檔段數、末段回檔%、量縮比、底部天數與 `vcp_gate`（pass／contraction／trend）。`build_arena.py` 只用這個結果做兩件事：③等待池 🟡（接近新高）組內排序改成先看 `vcp_tight`（回檔一次比一次小＋量縮才算緊）再看既有上修排序鍵（`grp.pool_sort_key()`），🔴／⚫ 兩組與核心席、②可買排序不動；新增「底部」欄純顯示（🟢／🟠 標「緊縮後突破」或「鬆散突破」）。不進 `timing_lamp()`／`grp_score()`／`LAMP_ACTION`，燈號與倉位大小完全不受影響。 | 2026-09-18 | `timing_lamp()` 板機只量距歷史新高與 200 日線兩個數字，量不出同樣站在距新高 10% 內的兩檔，一檔是回檔一次比一次小、量縮的紮實底部，另一檔是鬆散震盪。VCP（Minervini 收縮型態）能補上這個差，但本站沒有 VCP 自己的歷史記分板可驗證勝率，持有人 2026-09-18 拍板深度只做到「標籤加排序」，不讓它進資格或倉位判斷。 | 三個月後（約 2026-12）若 🟡 組裡 `vcp_tight=True` 的名字轉綠燈（突破）的速度沒有比 `vcp_tight=False` 的名字快 → 撤回這個排序，🟡 組退回純上修排序，「底部」欄留著純顯示或一併拿掉；或 🟡 組長期只有個位數名字落在 `vcp_scope=="computed"`（多數卡在 `insufficient_bars`）→ 檢討是否放寬資料門檻。 | **2026-10-13 審計 INSUFFICIENT-DATA**：kill 看三個月後（約 2026-12） |


## 2026-09-18：③b 太貴不入池（估值閘紅燈名單給持有者看）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **③b 太貴不入池**：席位排序頁在 ③ 等待池之後加一區，列「其他資格全過、只有估值閘紅燈」的名字（`grp.grp_score()` 新欄 `pass_ex_valuation` 為 True 且 `pass` 為 False），依上修排序，欄位同池表（估值／時機燈／衰退／體質／DD／底部）。純顯示，不進池、不佔席、不改任何排序（`scripts/engine/build_arena.py` `too_expensive_rows()`／`_too_expensive_section_html()`，ASCII 版同段）。同日估值閘倍數門檻 1.5→1.75（持有人看過 39 檔合格名字的分布後定：1.5 只砍 DELL 1.74，2.0 砍不到任何名字，1.75 讓這道閘在極端才動）。 | 2026-09-18 | 持有人持有 TSM、DELL 等名字，問「持有的股票漲貴被移除後怎麼看」。查證發現全母體看板只列資格全過的 40 檔，估值紅的名字整頁消失，持有者看不到它的燈號與四個壞訊號（衰退 ⛔／體質拒絕／DD 迴避／跌破 200 日線）。估值紅的語意是「不加碼」不是「賣」，所以要有一區把這些名字留在頁上。 | 若三個月內 ③b 長期為空（估值閘幾乎不動）或持有人不看，併回 ④ 收合區。 | **2026-10-13 審計 INSUFFICIENT-DATA**：kill 看三個月（約 12-18），窗未到 | **（已被 2026-11-05 估值閘續抱列取代：實作補上後，估值紅的現任續抱不加碼；2026-11-05 實作漏接修正：市值不足的名字不再誤列。）**

## 2026-09-18：Koyfin 三份清單月度重抓自動化

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **指紋校驗與分割／異常 gate，在自動化路徑裡繼續當硬 stop**：`scripts/koyfin_refresh_all.py` 對 `dd_screener`／`dd_smallcap`／`dd_largecap` 三份 watchlist，逐一驗 djb2 指紋（瀏覽器與 Python 各自獨立算一次，兜不起來 exit 5、不落檔——`scripts/koyfin_scrape.py`）與 FY1 盈餘估值機械篩（|變動| ≥35% 或翻號 exit 6、不建 xlsx、不跑任何下游指令）。判斷本體（分割／壞資料／真實分析師修正三選一，`.claude/skills/refresh-eps-screener-web/SKILL.md` Step 5 決策樹）維持人工，程式只找出可疑名單，不自動放行。 | 2026-09-18 | 手動流程每月要開 Chrome 跑 8 步、15-30 分鐘，三份 watchlist 疊起來是重複勞動，故寫程式接手。但自動化本身的風險是把原 skill「零轉抄」與「分割 gate 不准想當然」兩條硬規則，在改寫成程式時悄悄鬆掉——若自動化路徑對指紋兜不起來或 FY1 大幅跳動的情況靜默略過或自動放行，壞資料或誤判的分割會直接流進 dd-screener 母體與席位引擎，比手動漏做更難事後查出來。 | 連續兩個月，scraper 因 Koyfin 改版（表格結構整個換掉，不只是 class 後綴輪換——`koyfin_scraper.js` 已用前綴選擇器擋掉後綴輪換）而失敗 → 退回手動 skill（`.claude/skills/refresh-eps-screener-web/SKILL.md`）逐月操作，直到重新核對並校準 `koyfin_scraper.js` 的表頭陣列 `F`。 | **2026-10-13 審計 INSUFFICIENT-DATA**：scraper 連兩月失敗才觸發，目前無失敗紀錄 |

## 2026-09-22：FunnelRank v2 逐層法（dd-screener 主排序鍵換代）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **FunnelRank v2 逐層法**：dd-screener 主排序鍵從 v1 加權合成分（`0.40·財務品質分 + 0.30·護城河分 + 0.30·上修動能分`）換成五層側寫逐層排序——護城河／事業品質／再投資引擎／期望落差／價格五個面向各自在全母體算百分位（缺值不參與該層排名，該層記 null），切五分位 tier，排序鍵 `(護城河tier, 事業品質tier, 再投資引擎tier, 期望落差tier, 價格tier)` 由大到小逐層比，同鍵再比五層百分位中位數、再比 ticker。護城河層有三條來源鏈（記 `moat_source`）：①`docs/stock-dash/data/moat/{T}.json` 的 `current.score` 非 null（`reviewed`／`provisional`）；②否則 DD `moat_score × 趨勢乘數`（`dd-legacy`）；③否則 5 年 ROIC 均值與現值 ROIC 百分位平均代理（`footprint-proxy`），三條鏈換算到同量級後一起排名。硬否決沿用 v1 既有旗標（`quality_veto_level=="拒絕"`／`decline_signal_light=="⛔"`／`veto_all_downgrade`），命中即 `funnel_v2_rank=null` 沉底；五層少於 3 層有值同樣不排名（標「資料不足」）。v1 的 moat-down cap（`funnel_cap_moat_down`）與 quality 降一級 cap（`funnel_cap_quality` 的「降一級」分支）**本次停用**（護城河與品質已是獨立層，轉弱會自然反映在該層 tier，不需要封頂模擬同樣效果）；「拒絕」封頂併入上面的硬否決。v1 三個子分（`funnel_rank`／`quality_gate`／`moat_score_adj`／`revision_score`）與其餘旗標仍照算保留一版（v1 legacy，下一版移除）。**同日補丁（資料就緒條件，非判斷規則，故不另立列）**：鏈①（moat-review rubric 分數）要等 `FUNNEL_V2_MOAT_RUBRIC_MIN_COVERAGE=0.8`（「有 DD 名字」裡完整五格給分的比例）達標才整體啟用，未達標一律走鏈②／③；達標後每一檔仍個別檢查自己的 rubric 是否五格全給分，半成品分數（如 NVDA 只給 2/5 格）即使全域已達標仍落到鏈②——修掉「rubric 落在 4–9 分、DD 集中 8–9.5 分，過渡期混排系統性壓低已初始化名字」（NVDA 200 名）這個實測到的問題。`funnel_v2_summary` 新增 `moat_rubric_coverage`／`rubric_chain_active`。**同日二次定案（護城河設計正式拍板，本段取代上面覆蓋率守門段落——鏈①②③與覆蓋率守門三者這次全部刪除，不是再疊一層）**：`.claude/skills/moat-review/SKILL.md` v1.0「下游」段拍板護城河判斷方法論後，護城河層改讀單一來源——moat-review 判斷檔 `current.score`（schema `moat-v2`，狀態「初判」／「已複審」皆可用，不分軒輊）——並改**絕對分層**（非母體百分位）：`9–10→4`／`7–8→3`／`5–6→2`／`3–4→1`／`0–2→0`；沒有判斷檔 → tier `-1`（缺），仍會排進 `funnel_v2_rank`，只是自然排在所有有判斷的名字後面（-1 小於 0 不需特殊處理）。過渡開關 `FUNNEL_V2_MOAT_JUDGMENT_ENABLED`（常數，預設 `False`）：關閉時護城河 tier 一律 `-1`（`funnel_v2_profile` 的護城河欄位仍照實記錄原始 0–10 分供對照，不受開關影響），排序退化成先比事業品質再引擎／落差／價格；批次初判覆蓋率夠了由持有人手動切 `True`。`funnel_v2_median`（tier 全平時的次要 tie-break）改成只取事業品質／引擎／落差／價格四層百分位的中位數，護城河的絕對分不計入（量級不同，0–10 分混進 0–100 百分位會系統性失真）。`moat_source` 只剩 `judgment`／`missing` 兩值；新增 `moat_judgment_date`（判斷日期）、`moat_review_due`（`review_due.due`，真則頁面顯示「待重看」）兩個純顯示欄位，皆不影響排序。實作：`scripts/build_dd_screener.py` `compute_funnel_v2()`／`_load_moat_v2_judgment()`／`_moat_v2_absolute_tier()`／`FUNNEL_V2_MOAT_JUDGMENT_ENABLED`；設計稿：`notes/site-internal/root/_funnel_v2_design_20260922.md` §5（已同步改寫，覆蓋率守門段落 §5.1 作廢）。**最終定案（同日三度拍板，取代上面兩次護城河設計）**：護城河不進排序；護城河三題制同日放棄，不留任何護城河顯示欄位——`moat_questions_url`／`moat_review_due`／`_load_moat_v2_display()`／`FUNNEL_V2_MOAT_DIR` 全數自程式碼刪除，`latest.json` 不再有任何 `moat_*` 欄位屬於 FunnelRank v2。名次格改為每列一個「儀表板」連結，連到 `/stock-dash/?t={T}`（個股儀表板，另一條產線，已上線）。**2026-09-23 修正**：排序改最弱層先比（原程式與設計稿文字不符，實作成固定順序，品質一層決定大半名次）；價格層拿掉 DD 抄來的 pct_5y；FCF／淨利封頂 0.8；目標價缺漏改用 yfinance 補。 | 2026-09-22 | v1 加權合成分丟掉三件事（2026-09-19 快照 339 檔實測）：①上修動能分只看方向不看幅度，213/339（62.8%）卡在中性值 0.50；②護城河 87/339（25.7%）缺值一律退回 0.50，「不知道」跟「普通」拿一樣的分；③沒用到 2026-09-16 之後新接的機械層（ROIC 分解／財報後上修／估值反向欄），排序鍵跟主表其他機械欄位脫節。持有人拍板不做影子並行、不等 10 月校準直接換代。 | **2026-10 校準輪起**：v2 前 20 名 91 天內超額報酬勝率若連兩輪低於 v1 legacy 前 20 名 ≥5pp → 回退 v1 或改層序。候刪提名（本次已實際停用，非僅提名審查）：v1 的 moat-down cap（`FUNNEL_MOAT_DOWN_CAP`／`funnel_cap_moat_down`）與 quality 降一級 cap（`FUNNEL_QUALITY_DOWNGRADE_CAP`／`funnel_cap_quality` 的降一級分支）。前 20 名凍結進帳簿追蹤超額報酬的接法尚待接線，見設計稿 §7 TODO。 | **2026-10-13 審計 INSUFFICIENT-DATA**：09-22 上線，v2 前 20 對 v1 前 20 的 91 天勝率最早 12-22 才有；且條文要連兩輪 |

## 2026-10-05：wait_for_price（價格合理但要等，判斷者可把進場降為觀望）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **`decision_inputs.wait_for_price`＝true 時，baseline row 9／9b／10 的進場改觀望（row_hit `8w(原N)`）**；只往保守方向（2026-10-12 起含 8a／8b 條件式路徑，見下方追記）、不能把觀望升進場；必須同填 `wait_for_price_condition`（等哪個價位或哪件事），缺則 `validate_judgment.py` FAIL（`dd_decision.py`、`dd_project.py` 覆寫層、`judge_card.md`、`gate_card.md` §④） | v20 (2026-10-05) | TPR 2026-10-05：判斷者寫「估值合理不算便宜、條件不成立就不追、等 Q1」，但 signal B＋val 🟡＋MA 🟡 機械命中 row 9 → 進場；矩陣沒有任何輸入能表達「價格合理但要等」，結論與理由互斥，閘 ④ 判紅、patch 後仍紅，報告無法發布 | ①下次裁決校準時，被本條由進場壓成觀望的名字，判斷日後 6 個月報酬中位數 ≥ 同期 row 9／10 進場組（等待沒有換到更好價格，只是少賺）；②判斷者在 val 🟢 名字上也頻繁勾選（≥ 勾選總數三成），代表被當成逃避下結論的出口 | **2026-10-13 審計 KEEP**：10-05 起 25 份 DD 中 22 份勾選（88%），全落觀望；val 🟢 2 份均未勾（kill ② 未觸發）。勾選率近樣板；「被它由進場壓成觀望」的案件需落欄（`row_hit` 現未入 dd-meta）——交 Codex，本輪不改 |

加一提刪一（本次提名候刪審查）：QC-49 裁決 hysteresis（`qc49_inherit_prior`）——TPR 同日閘 ⑧ 紅燈即源於此欄語意模糊（判斷者寫「前份重新進場條件已觸發」並填 false，閘認為矛盾），欄位定義誰都讀不一致時，承繼與否實際由誰說了算不可審。

追記（2026-10-06，持有人拍板）：**QC-49 不得把 wait_for_price 的觀望承繼回進場**（`dd_decision.py` `evaluate()` QC-49 段）。3017 案：判斷者寫「不追、等 2,900 元以下」並填 wait_for_price＝true，矩陣出觀望，QC-49 以前份 07-11 進場（86 天）承繼翻回進場，閘 ④ 兩輪皆紅。QC-49 仍可承繼其他方向；kill condition 併入上列 wait_for_price 列。

追記（2026-10-12，持有人拍板）：**wait_for_price＝true 時，row 8a（爆發候選）與 row 8b（循環衛星）的條件式進場也改觀望**（row_hit `8w(原8a)`／`8w(原8b)`；`dd_decision.py` 共用 `_wait_for_price_out`；8a 仍先過 QC-48，critic 不放行照舊落 row 8）。觸發事故：AMAT 2026-10-12 判斷者寫「等 440 美元附近再談」並填 wait_for_price＝true（基準年化 3.2%），矩陣 8a 資格全過、QC-48 pass → 進場·條件式（爆發候選）｜衛星；閘 ④ 判裁決與理由互斥，patch 想改 valuation_dependent（程式擁有欄）被 J2 擋，報告無法發布。6187.TWO 2026-10-11 是同一個矛盾（判斷者「等 900 元以下」），當時靠 QC-48 fail 碰巧落觀望。歷史 8a 命中僅 3 檔（BE、BWXT 2026-09-05，AMAT 2026-10-12），基準年化皆 < 7%，前兩檔早於 wait_for_price 欄位。回溯：25 份含完整投影輸入的 v20 run 以舊／新矩陣重算，只有 AMAT 一份改變（TXN 09-24 也命中 8a，但沒宣告等價格，不變）。kill condition 併入上列 wait_for_price 列，另加：③下次裁決校準時，被本條由 8a／8b 壓成觀望的名字，判斷日後 6 個月報酬中位數 ≥ 同期 8a／8b 進場組 → 範圍退回 row 9／9b／10。

加一提刪一（本次提名候刪審查）：row 8a 26 週漲幅位置閘（<+100% 放行／>+150% 擋）——v14.6 上線以來 8a 只命中 3 次、三次 26 週漲幅都在 +100% 以下，校準時查它有沒有實際擋下過任何一檔；0 擋＝裝飾閘，依本表 KILL 規則處理。

## 2026-10-09：成長閘統一 15%（取消耐久者放寬至 10%）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **成長閘 FY1→FY3 Koyfin EPS CAGR ≥15%，`durable_5y` 不再放寬至 10%**（`grp.py` `G_MIN_CAGR_DURABLE` 10→15；三年期 Koyfin 數字仍為硬性必備、基期校正不變） | v5.2 (2026-10-09) | 持有人重新檢視選股目標＝「創還原權息歷史新高 ∧ 未來成長」；v7-backtest `results/two_stage_breakout/` 時點回看（S&P 500 2016–2026）顯示耐久條件對結果零貢獻（拿掉後 CAGR 14.6% vs 14.5%），且耐久偏好的正是 KO／KMB／CL 類低成長名字；v4 放寬是讓這類名字用 10% 混進池，與目標相反。當日 34 檔合格池無人靠放寬入池，改動零即時影響 | ①未來六個月因本條被擋的 durable 名字（CAGR 10～15%）事後 120 日報酬中位數 ≥ 同期入池者（擋錯人）；②合格池縮到 <15 檔持續兩個月（門檻讓池子枯竭） | **2026-10-13 審計 INSUFFICIENT-DATA**：2026-10-09～10-10 上線，kill 看 60～120 日報酬或兩次季審，窗未到 |

加一提刪一（本次提名候刪審查）：`durable_5y` 耐久一致性閘本身——同一份回看說它零貢獻；暫留為資格閘但列入下次審查，候選處置＝降為顯示旗標。

## 2026-10-09：耐久降為顯示旗標（不再擋資格）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **`durable_5y` 不再進 `grp_score()` 的 all_pass 與 why；判準（QGM 五年穩定度 ≥75%，或 Koyfin 五年∧三年∧現值皆 ≥15%）照算、照顯示（dur 欄 Y／—、hover 數字）**；`grp_route()` 的 core／satellite 標籤保留為顯示用 | v5.2 (2026-10-09) | v7-backtest `results/two_stage_breakout/` 時點回看：拿掉耐久 CAGR 14.6% vs 14.5%、120 日超額 +1.0% vs +0.8%，零貢獻；同時它是把 KO／KMB／CL 留下、把 AMZN／STX 擋掉的那一關，方向與「未來成長」目標相反。當日模擬（dd-screener 339 檔）：合格 31→42，①核心席②可買不變，③等待池 +PLTR／ATI／WDC／CRDO，④ +VRT／GEV／SPOT／VIK／DXCM；OSCR／VICR 仍被市值門檻擋 | ①因本條新進池的名字（durable_5y≠True）日後 120 日報酬中位數比同期耐久達標入池者低 ≥5pp 且持續兩次季審（旗標其實有資訊）；②新進名字裡出現盈餘頂點反轉（DECK／ODFL 型）占比明顯高於耐久達標組 | **2026-10-13 審計 INSUFFICIENT-DATA**：2026-10-09～10-10 上線，kill 看 60～120 日報酬或兩次季審，窗未到 |

加一提刪一：本條本身就是刪——耐久從資格閘降為旗標；不另提名。

## 2026-10-09：核心席不必選滿——每日亮燈選席取代月頻輪動（v5.2）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **核心席＝池內時機燈亮著（green／hot／yellow＝距還原權息歷史新高 ≥−10% 且站上 200 日線）的名字依池序（上修）取前 5；亮燈不足就空席，不拿紅燈湊數；**週頻**——只在週六（台北）`--ledger` 排程（週五收盤）重算，`--daily` 沿用帳本席位只刷燈（席位＝週收盤決策、燈號＝每日倉位，與回測週收盤口徑一致）**（`build_arena.select_lit_roster_v52()`；`rotate_roster()`／`hard_veto_v5()`／月頻時鐘保留不呼叫） | v5.2 (2026-10-09) | 排名制下席位永遠填滿：2026-10-08 核心 STX／LRCX／KLAC／CLS 距新高 −21～−35% 全紅燈零倉——席位是排名不是決策。v7-backtest 兩段式回看：觸發是市場給的（每年 30～45 次、有些月份零次），硬填 5 席＝沒訊號的月份把最像訊號的雜訊放上去。當日套用：核心＝DELL／ANET／TSM／NTAP／NVDA，原四席全退等待池 | ①空席月份佔比 >50% 持續兩季（規則讓席位長期空轉，等於沒有系統）；②亮燈入席者 120 日報酬中位數低於同期被擋的紅燈池成員 ≥5pp 且持續兩次季審（亮燈反而選到追高）；③−10% 邊界抖動：同一名字單月進出 ≥3 次者佔席位變動 >30%（需加「連續兩週收盤」確認，而非緩衝參數） | **2026-10-13 審計 INSUFFICIENT-DATA**：2026-10-09～10-10 上線，kill 看 60～120 日報酬或兩次季審，窗未到 | **（下席條件已被 2026-11-05 Supertrend 切換列取代：已切換者只在週線翻空或基本面不合格時下席；美股另有大盤多頭續抱，見 2026-10-21 列。）**

已知未做（記下以免被當成遺漏）：亮燈／熄燈在 −10% 邊界附近仍可能週週抖（週頻已壓掉日內抖動），暫不加確認機制；出場規則（跌破突破價／拉回低點上移）尚未接入，目前下席＝紅燈。帳本 `last_rotation_month`／`w52_fail_streak` 仍照寫但主流程不讀。

加一提刪一：`rotate_roster()`／`hard_veto_v5()` 月頻輪動機制——本條已停用，兩個函式與 `scripts/tests/test_arena_rotation_v4.py` 前 12 個測試留作對照，下次審查若無人引用即刪。

## 2026-10-09：台股池現金流條件改看營業現金流（扣資本支出之前）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **台股池（`--universe tw`）四條件的 FCF 利潤率 ≥10% 換成營業現金流利潤率 ≥10%（＝FCF 利潤率＋資本支出占營收）；FunnelRank v2 品質層的 fcf／fcf_ni_ratio 同步換成 ocf／ocf_ni_ratio；門檻數字不變；美股主檔／smallcap／largecap 不動**（`build_dd_screener.py` `TW_OCF_CRITERION`／`_apply_tw_cash_criteria()`） | 台股池 v1 (2026-10-09) | 持有人：「台股的很多是較重的資本投入，fcf margin 應該要調整」。當日 69 檔有 21 檔 FCF 利潤率 <10%，其中 17 檔營業現金流利潤率 ≥10%，多是擴產中的名字（資本支出占營收：聯亞 24.8%、嘉澤 15.5%、金像電 11.1%）。直接降 FCF 門檻會先放行不是資本支出造成的（創意、旭隼），擴產最重的反而仍不過，所以改量法、不改門檻。資本支出划不划算交給 ROIC ≥15% | ①因本條放行的名字（FCF <10% 但營業現金流 ≥10%）之後 120 日報酬中位數比同期 FCF ≥10% 的名字低 ≥5pp，且持續兩次季審（擴產其實在燒錢）；②放行組一年內 ROIC 跌破 15% 的比例比 FCF 達標組高 ≥20pp（擴產沒換到報酬） | **2026-10-13 審計 INSUFFICIENT-DATA**：2026-10-09～10-10 上線，kill 看 60～120 日報酬或兩次季審，窗未到 |

加一提刪一：台股池的體質 veto `fcf_ni` 與衰退訊號「FCF 遜於淨利」。改量法後它們對擴產股重複扣分（只當警示，不擋資格），下次審查候選處置＝台股池改用營業現金流／淨利。（2026-10-09 持有人決定提前執行，見「台股池母體拿掉 FCF >0」一節。）

已知未做：Koyfin 篩選器 `dd_tw_v1` 的母體條件「自由現金流 >0」沒改，擴產中 FCF 為負的名字進不了池（例如台光電：FCF 利潤率 −1.1%、資本支出占營收 11.6%、ROIC 28.8%）。是否改成營業現金流 >0，待持有人決定。（2026-10-09 持有人決定直接拿掉，台光電已進池，見「台股池母體拿掉 FCF >0」一節。）

## 2026-10-09：台股池母體拿掉 FCF >0；體質與衰退警示的現金項改看營業現金流

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **Koyfin 篩選器 `dd_tw_v1` 拿掉「FCF 利潤率 >0」，母體只剩市值 ≥10 億美元、ROIC ≥15%**（Koyfin 端設定；`koyfin_families.py` 的 universe_note 同步） | 2026-10-09 | 持有人決定（上一節「已知未做」）。FCF >0 會把擴產中、FCF 暫時為負的高 ROIC 名字擋在池外，例如台光電（FCF 利潤率 −1.1%、ROIC 28.8%），跟四條件改看營業現金流的理由相同。池子 69 → 86 檔，原 69 檔全留。新進 17 檔只有台光電、健鼎、旺矽四條件全過（台股池全過 41 → 44），其餘 14 檔營業現金流利潤率也不到 10% | ①新進名字四條件全過者之後 120 日報酬中位數比原池全過組低 ≥5pp，連續兩次季審 → 母體改回「營業現金流 >0」；②兩次季審後新進名字仍只有 ≤3 檔四條件全過，且沒有一檔成為 DD 候選 → 擴池沒有產出，同樣改回 | **2026-10-13 審計 INSUFFICIENT-DATA**：2026-10-09～10-10 上線，kill 看 60～120 日報酬或兩次季審，窗未到 |
| **台股池體質 veto 的現金對淨利一項（標籤「OCF/淨利」，門檻 0.7）與衰退訊號「營業現金流遜於淨利」（0.75）改看營業現金流／淨利；資本支出缺值時退回 FCF。「資本支出侵蝕 FCF」不動；美股各池不動**（`build_dd_screener.py` `CASH_BASIS`） | 2026-10-09 | 持有人決定（上一節加一提刪一）。照 FCF 算會對擴產股重複扣分。原 69 檔亮這項 veto 的從 31 檔降到 11 檔，仍亮的智邦、致茂、金像電等是營運資金吃掉現金。86 檔裡衰退訊號「營業現金流遜於淨利」亮 28 檔 | ①因本條熄燈的名字（FCF／淨利 <0.7 但營業現金流／淨利 ≥0.7）之後 120 日報酬中位數比從未亮燈的名字低 ≥5pp，連續兩次季審 → 資本支出其實是警訊，改回 FCF；②兩次季審內仍亮燈的名字報酬不比未亮的差 → 這項 veto 在台股池沒有鑑別力，拿掉 | **2026-10-13 審計 INSUFFICIENT-DATA**：2026-10-09～10-10 上線，kill 看 60～120 日報酬或兩次季審，窗未到 |

加一提刪一：台股池的衰退訊號「資本支出侵蝕 FCF」（86 檔亮 17 檔）。母體已刻意收進擴產股，這條在台股池描述的是擴產本身，不一定是衰退。下次審查看亮燈組之後 120 日報酬是否比未亮組差，不差就在台股池停用。

已知未做：
- 金融股（中信金、新產，以及原本就在池內的中再保）的營業現金流與 ROIC 跟一般公司算法不同，四條件與 veto 對它們沒有意義，目前沒有排除。
- 7924 在 Koyfin 幾乎沒有資料（FY1～FY3 全空、FCF 利潤率 −1,227%），四條件 0 條過，留在池內。

## 2026-10-09：台股池成長條件改看今年到明年（Koyfin FY+1→FY+2）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **台股池（`--universe tw`）四條件的 EPS 成長一條改看 Koyfin FY+1→FY+2 單年成長 ≥15%，只用 Koyfin，缺值算不過。門檻數字不變，美股各池仍是 FY+1→FY+3 年化**（`build_dd_screener.py` `EPS_GROWTH_SPAN`／`_apply_tw_growth_criterion()`） | 台股池 v1 (2026-10-09) | 持有人決定，看過三種算法的過關家數後選定。台股 69 檔 Koyfin 有 FY2 的 53 檔、有 FY3 的只有 45 檔。原本實際生效的是 yfinance「上一財年實際 → FY+1」（見下一節），跟「台股用 Koyfin」的決定不一致。改後 53 檔有數字、46 檔過 15%。跟改前比 6 檔翻轉：漢測、義隆、旭隼轉過。光聖、聯亞（Koyfin 無預估）與儒鴻（7.8%）轉不過。四條件全過 42 → 41 | ①FY+1→FY+2 過關但 FY+1→FY+3 年化 <15% 的名字（單年跳升），之後 120 日報酬中位數比兩者都過的名字低 ≥5pp，連續兩次季審；②Koyfin 台股 FY3 覆蓋升到 FY2 的 95% 以上（缺第三年的理由消失，改回與美股一致） | **2026-10-13 審計 INSUFFICIENT-DATA**：2026-10-09～10-10 上線，kill 看 60～120 日報酬或兩次季審，窗未到 |

已知未做：FunnelRank v2 的成長面向（engine 層 `eps_fy1_fy3_cagr_pct`）與月修正（快照 `eps_cagr_2y`）仍是 FY+1→FY+3 年化，台股頁成長欄因此拿掉月修正 chip。

## 2026-10-09：美股成長條件恢復成 Koyfin FY+1→FY+3 年化（修復，非新規則）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **美股各池（主檔、smallcap；largecap 已併入主檔）EPS 成長一條回到條件名稱寫的 Koyfin FY+1→FY+3 年化 ≥15%。Koyfin 預算欄空白時由 FY1／FY3 自己算。缺 FY3 照 v1.9 原樣退回 yfinance**（`build_dd_screener.py` `_koyfin_eps_growth()`） | v1.9 原規則，2026-10-09 修復 | Koyfin 從 2026-06-23 的匯出起，FY1→FY3 年化這一欄整欄空白，v1.9 的 Koyfin 覆寫因此沒生效。約三個半月裡，條件實際讀的是 yfinance「上一財年實際 → FY+1」兩年年化，跟條件名稱、頁面顯示的 Koyfin 數字都不同（例如 MU：yfinance 421%，Koyfin 7.4%）。修復後主檔四條件全過 92 → 61，成長一條翻轉 102 檔（29 檔轉過、73 檔轉不過）。小市值池 62 → 57，翻轉 46 檔（20 檔轉過）。用同一天的其他欄位、只換回舊成長數字重算，三池全過家數都回到 92／62／42，差異全部來自成長一條 | ①主檔 Koyfin FY3 覆蓋率跌破 80%（2026-10-09 為 318／339＝94%），條件多半又在讀 yfinance，名稱不再成立。屆時改成缺值算不過，或比照台股改看 FY+1→FY+2 | **2026-10-13 審計 INSUFFICIENT-DATA**：2026-10-09～10-10 上線，kill 看 60～120 日報酬或兩次季審，窗未到 |

加一提刪一：缺 FY3 時退回 yfinance 的 fallback（主檔 21 檔、小市值池 25 檔）。台股池已改成缺值算不過，下次審查候選處置＝美股比照，條件名稱跟數字來源才會完全一致。（2026-10-09 持有人決定提前執行，見「美股成長條件拿掉 yfinance 退路」一節。）

下游：`state_machine/run_daily.py` 用四條件全過當 quality_pass，`build_breakout.py`／`build_quality_entry.py` 把通過條數當評分的一項，下次每日 CI 起跟著變。GRP 席位引擎讀 `eps_fy1_fy3_cagr_pct`，缺 FY3 時先讀 `eps2y_live`，不受影響。

## 2026-10-09：美股成長條件拿掉 yfinance 退路

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **美股各池（主檔、smallcap）EPS 成長一條只用 Koyfin FY+1→FY+3 年化，Koyfin 算不出來就算不過。只有整份 xlsx 讀不到時才用 yfinance**（`build_dd_screener.py` eps2y 段） | 2026-10-09 | 持有人決定（上一節加一提刪一）。主檔 339 檔有 21 檔沒有數字：Koyfin 完全沒預估 3 檔、ABB 沒有 Koyfin 列（watchlist 剛換成 ABBN，等下次重抓）、FY1 ≤0 的 10 檔、缺 FY3 的 7 檔。四條件全過 61 → 59，真正因本條掉出的是 Disco（6146.T）、Advantest（6857.T），Koyfin 對兩家完全沒預估。小市值池 208 檔有 25 檔沒有數字（Koyfin 全空 9 檔、缺 FY3 16 檔），全過 57 → 51，掉出 NUTX、COCO、INOD、BLKB、BRC、RAMP | ①Koyfin FY3 覆蓋率跌破 80%（2026-10-09 主檔 318／339＝94%、小市值池 183／208＝88%）→ 改看 FY+1→FY+2，或恢復退路；②只因缺值算不過的名字（其他三條全過），之後 120 日報酬中位數比四條件全過組高 ≥5pp，連續兩次季審 → 缺值擋掉的是好名字，恢復退路 | **2026-10-13 審計 INSUFFICIENT-DATA**：2026-10-09～10-10 上線，kill 看 60～120 日報酬或兩次季審，窗未到 |

本條是刪除，不適用加一提刪一。

已知未做：
- GILD 的 FY1 是 −0.42（調整後 EPS 含併購研發費用一次性費損），FY1 ≤0 算不出成長。是否對這類名字改用 FY+2→FY+3，待持有人決定。
- 主檔重建當天 TER 因 yfinance 限流缺 PEG 少過一條，跟本條無關，下次每日 CI 會覆蓋。GRP 席位引擎缺 FY3 時讀 `eps2y_live`（yfinance），本條不碰。

## 2026-10-09：台股階段燈（個股階段雷達擴到台股池）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **台股階段燈沿用美股個股階段雷達的全部判定與門檻（import `build_stages.compute_stage_frame()`，不複製），只換三個跟市場綁定的輸入：①比較基準 0050 還原權息（美股相對強弱用 QQQ、相對強弱線新高用 SPY，台股兩處都用 0050）；②流動性門檻近 20 日平均成交值 ≥500 萬美元，依當天匯率換成台幣（美股 2,000 萬美元）；③領先（S4）要求的相對強弱百分位，跟 0050＋0051＋00714 成分股加台股池一起排（約 230 檔）。股價下限 5 元照讀成新台幣 5 元，這個母體沒有低於 5 元的名字**（`scripts/build_stages_tw.py` → `docs/stages/data/lamp_tw.json`，亞股收盤帶每日 08:00 UTC） | 2026-10-09 | 持有人要 cockpit-tw 跟美股一樣有階段燈。三個輸入由持有人選定：用還原權息是因為台股殖利率高，價格指數（^TWII）會讓個股的相對強弱系統性偏高；美股 2,000 萬美元的門檻會擋掉台股池多數中小型股。首日（2026-10-08 收盤）225 檔有價格、182 檔過流動性與資料量。台股池 86 檔：領先 10、高檔整理 7、築底 23、轉強 2、弱勢 7、過渡 37。過渡裡 12 檔成交值不足、5 檔上市未滿一年（1 檔兩者皆是）、21 檔過門檻但不屬任何階段 | ①台股池「領先」組之後 60 日報酬中位數不比「過渡」組高，連續兩次季審 → 階段燈在台股沒有鑑別力，從 cockpit-tw 拿掉；②0050 跟台積電近一年日報酬相關係數升到 0.95 以上（2026-10-08 為 0.91），「轉強／弱勢」實質變成跟台積電一檔比 → 基準改成 0051 或等權 | **2026-10-13 審計 INSUFFICIENT-DATA**：2026-10-09～10-10 上線，kill 看 60～120 日報酬或兩次季審，窗未到 |

加一提刪一：無。本條是新增顯示，不進任何資格或排序。

已知未做：
- 只寫當天的燈號，沒有歷史檔與轉換統計，/stages/ 頁仍只有美股。
- 0051、00714 成分股裡有 4 檔 yfinance 抓不到（3657、4161、6750、6856），可能是代號要改 .TWO，沒處理。

## 2026-10-10：台股核心席（美股核心席規則跑台股池）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **台股核心席沿用美股 v5.2 核心席的資格、入池、排序與時機燈（import `scripts/engine/grp.py`、`build_arena.py`，兩檔不改），只換三處：①品質閘的自由現金流利潤率換成營業現金流利潤率，門檻不變（ROIC ≥15% 且 ≥10%，或 ROIC ≥25% 且 ≥0）；②不另設市值門檻，用台股池本身的 10 億美元下限；③上修資料出來前核心席空著，資格全過且時機燈亮的名字列「候補」，不排名。成長條件照美股用 Koyfin 今年到後年年化 ≥15%，不用台股池的今年到明年。下次財報缺日期時用法定期限推算（第一季 5/15、第二季 8/14、第三季 11/14、年報 3/31）。席位每週六（台北）依週五收盤重選，其餘日子只更新時機燈**（`scripts/build_seats_tw.py` → `docs/cockpit-tw/data/`，daily-taipei-morning Step 2a-tw-seats） | 2026-10-10 | 持有人要 cockpit-tw「做成像美股這樣」。三個選擇由持有人定：上修出來前「先空席、列候補」；市值「不另設」；成長「三年的」。首日（2026-10-09 收盤）台股池 86 檔，資格全過 31 檔，有上修數字 0 檔，所以核心席 0 席；候補 12 檔（漢唐、台積電、奇鋐、富世達、建準、健策、大量、健鼎、萬潤、台光電、高力、研華）；估值閘擋下 3 檔（雍智、創意、聯發科） | ①台股有上修數字後，連續兩次季審，入選核心席的名字之後 60 日報酬中位數不比「資格全過、沒入席」的名字高 → 上修排序在台股沒有鑑別力，核心席停用，頁面只留候補；②到 2027-01 底，資格全過的名字仍有一半以上沒有上修數字 → 台股 Koyfin 匯出跟不上，核心席停用 | **2026-10-13 審計 INSUFFICIENT-DATA**：2026-10-09～10-10 上線，kill 看 60～120 日報酬或兩次季審，窗未到 |

加一提刪一：無。本條新增一份台股研究名單，美股規則一條沒動。

已知未做：
- 台股 Koyfin 快照只有 2026-10 一份。第一筆上修要等第三季財報後再匯出一次（台積電 10/15，其餘 11/14 前）。
- 台股池有 22 檔沒有可靠的財報日期（14 檔停在 2026-05 以前、8 檔沒有），上修會退回日曆三個月錨定，最早 2027-01 才有數字。改用「該季最早可能公布日之前的快照」當基準，待持有人決定。
- 財報後到下一次 Koyfin 匯出之間，上修會掉回財報前的小幅漂移，名字會掉出池子。美股同樣有這個問題，改法待持有人決定。
- 沒有美股的「全母體看板」和雷達。

## 2026-10-10：財報空窗（匯出早於財報日時沿用上一季；台股缺財報日用季底前快照）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **①最新一次 Koyfin 匯出日早於或等於這檔的財報日時，財報後上修先不換基準：錨定在匯出日之前最近的一次財報，算的是上一季財報後到現在的上修，上修欄標「待財報後匯出」（`eps_rev_anchor = "earnings_pending"`）。財報後第一份匯出進來才換成這次財報。現值來自 yfinance 的名字不適用，它是即時數字。②台股 yfinance 沒有財報日、或財報日早於「法定期限已過的最近一季」的季底隔天時，基準取該季季底前的快照，例如第三季用 9 月的快照（`"quarter_end"`）。季度要等法定期限過了（第一季 5/15、第二季 8/14、第三季 11/14、年報 3/31）才往前推，期限前留在上一季**（`scripts/build_dd_screener.py` `_compute_eps_rev_since_earnings()`、`tw_quarter_anchor_date()`；期限表 `scripts/tw_filing_calendar.py`） | 2026-10-10 | 財報後到下一次匯出之間，現值還是財報前的共識，基準卻已換到財報前的快照，上修讀到的只是財報前幾週的小幅漂移。以 2026-10-09 的數字推算，台積電 ADR（TSM）10/15 財報後若沒重新匯出，上修從 +15.8% 掉到約 +1.2%，ASML 從 +29.5% 掉到約 +0.3%，兩檔都會因為匯出時點掉出入池線。同日也算待匯出：百事排在 10/08 公布（慣例在美東開盤前），當天的匯出檔在台北 17:01 落地（美東清晨 5:01），裡面還沒有這次財報。台股 86 檔有 22 檔沒有可靠的財報日（14 檔停在 2026-05 以前、8 檔沒有）。季度等期限過了才推進，是為了跟①一致：期限前公司可能還沒公布，太早換會把上一季的調整丟掉。10-09 的台股快照不能當第三季基準：南亞科 2021、2024 年都在 10/08 公布第三季，德律 2008 年在 10/07。上線當天兩市場沒有任何一檔受影響（美股匯出日 10-08、台股 10-09，沒有財報日晚於匯出日的名字），到 10/31 前美股 339 檔有 166 檔、台股 86 檔有 14 檔會公布 | ①每個財報季結束後，比對「待財報後匯出」期間沿用的上修，和財報後第一份匯出算出的上修：兩者落在 +5% 入池線同一側的比例不到一半 → 沿用比「當作沒資料」更差，改成空窗期上修視為缺值；②任一季「待財報後匯出」狀態超過 21 天的名字占入池名字三成以上 → 匯出頻率跟不上，席位靠舊數字撐著，改回不沿用並在頁面提示匯出；③台股缺財報日的名字之後補到真日期，季底基準與真日期基準算出的上修在 +5% 入池線不同側的比例過半 → 停用季底基準，退回日曆三個月 | **2026-10-13 審計 INSUFFICIENT-DATA**：2026-10-09～10-10 上線，kill 看 60～120 日報酬或兩次季審，窗未到 |

加一提刪一：無。①是讓「財報後上修」照定義去算，資格、入池線、排序都沒改；②只作用在台股缺日期的名字。

已知未做：
- 台股快照只有 10-09 一份，沒有 9 月快照，22 檔缺日期的名字照②要到 2027 年 3/31 年報期限過後、而且有 12 月快照才有季底基準。在那之前它們落到既有的「日曆三個月」後備：下一次台股匯出時，那邊會以 10-09 當基準（只有這一份比匯出日早），所以會先出現標「日曆三個月」的數字。若其中有公司在 10/09 前就公布第三季，這個數字會漏掉它的財報調整。
- 每月 2 日的快照排程用當月最後一份匯出覆蓋同月份的快照檔。台股 2026-10.json（10-09）是台積電（10/15）、南亞科（10/12）等名字唯一的財報前基準；若 10 月下旬再匯出一次台股，11/02 的排程會把它換成較晚的那份，這些名字就沒有財報前基準。改法待持有人決定。

## 2026-10-10（補）：月快照檔不再被同月較晚的匯出覆蓋

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **每月 2 日的 EPS 快照排程寫 `{YYYY-MM}.json` 時，若該檔已存在且是別天的快照，就不覆蓋，改寫成 `{YYYY-MM-DD}.json`；同一天的快照重跑照舊覆蓋**（`scripts/snapshot_eps_estimates.py` `_output_path()`，美股、小型股、台股三個目錄都適用） | 2026-10-10 | 上一條「財報空窗」的已知未做第二點，持有人 10-10 決定做。財報後上修只讀 `{YYYY-MM}.json` 當基準。台股 2026-10.json（10-09）是台積電（10/15）、南亞科（10/12）唯一的財報前快照；若 10 月下旬再匯出台股，11/02 的排程原本會把它換成財報後的那份。美股幾乎沒影響：現在用的匯入流程（refresh-eps-screener-web）不寫快照，月檔過去都是 2 日排程寫的，每月只寫一次。較晚的那份照樣存下來，同月內的匯出比較（`_load_prev_month_snapshot()` 讀日期檔）和個股頁的估值走勢（讀全部檔）都用得到 | ①被保留的月檔覆蓋的名字不到同月較晚那份的一半（例如當月第一次匯出是殘缺檔）→ 改成保留覆蓋較完整的那份；②任何頁面的上修基準日期因這條而早於該檔財報日前 45 天以上，且同月有較晚、仍在財報前的日期檔 → 讓財報錨定也讀日期檔 | **2026-10-13 審計 INSUFFICIENT-DATA**：2026-10-09～10-10 上線，kill 看 60～120 日報酬或兩次季審，窗未到 |

加一提刪一：無。只改資料保存方式，選股規則沒動。

已知未做：
- 舊的 refresh-eps-screener skill（2026-05-25 版）Step 4 寫著「覆蓋 prior」，這句現在不對了：月檔會留著，新的一份寫成日期檔。它 Step 2 先把月檔另存日期檔的做法照樣能讓同月比較找到基準。skill 檔沒改，等持有人決定。

## 2026-10-10（補）：台股缺財報日的名字改用公開資訊觀測站的董事會通過日

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **台股 yfinance 沒有財報日、或財報日早於「法定期限已過的最近一季」季底隔天時，改用公開資訊觀測站重大訊息裡董事會通過財報的公告日當財報日（`earnings_date_source = "mops_board"`）。yfinance 有當期日期的名字照用 yfinance。下次財報日不取公開資訊觀測站，仍是 yfinance 或法定期限。公開資訊觀測站也查不到時，照舊走「財報空窗」②的季底基準**（`scripts/tw_mops_earnings.py`；`build_dd_screener.py --universe tw` 在 Step 0 查詢、`enrich_ticker()` 合併；快取 `data/tw_mops_earnings_cache.json`，3 天內不重查，網路失敗就用舊快取） | 2026-10-10 | 台股池 86 檔有 22 檔沒有可靠的財報日（14 檔停在 2026-05 以前、8 檔沒有）。照「財報空窗」②，它們要等 2027 年 3/31 年報期限過後才有季底基準，在那之前只能用日曆三個月。公開資訊觀測站 22 檔都查得到第二季日期，上市、上櫃、興櫃都有。董事會通過日跟 yfinance 日期對照：池內 61 檔兩邊都有日期，370 個季度裡兩者相差的中位數是 0 天，93% 在 3 天內。晚很多的是先開法說會的大公司：台積電每季晚約 26 天，南亞科晚 23～45 天，聯發科、聯詠的年報晚 14～33 天。缺日期的 22 檔多是中小型股，但它們本來就沒有 yfinance 日期，晚幾天無法直接對照 | ①每個財報季後重跑一次對照：董事會通過日比 yfinance 晚超過 7 天的季度超過兩成（2026-10 是 7%）→ 這個來源太晚，停用，退回季底基準；②CI 連續兩週的台股 build 都印出「serving cached dates only」→ CI 連不上公開資訊觀測站，改成本機跑完再 commit 快取，或停用；③抽查發現解析出的日期不是財報公告（更正、子公司、預告），一季兩筆以上 → 停用，修好解析再開 | **2026-10-13 審計 INSUFFICIENT-DATA**：2026-10-09～10-10 上線，kill 看 60～120 日報酬或兩次季審，窗未到 |

加一提刪一：無。只補資料來源，資格、入池線、排序都沒動。

上線當天 22 檔改用董事會通過日，沒有任何一檔缺財報日。台股還沒有財報前的快照，所以今天的上修數字不變（86 檔都是日曆三個月）。改變發生在第三季：這 22 檔的財報日會落在 11 月，第三季之後第一份台股匯出就能以 10-09 的快照當基準，算出財報後上修，不必等到 2027 年。「財報空窗」已知未做的第一點因此縮短。

解析規則：主旨要有「通過、決議、提報、發布」其中之一，加上「財務報告、財務報表、財報、財務資訊」其中之一，以及期別（第 N 季、上半年、年度）；含「子公司、預計、召開、更正、補正、重編、變更」的不算；公告日要在期末之後 150 天內；同一期取最早一筆。年份接受民國數字、西元與中文數字（緯穎寫「民國一一四年」）。

已知未做：
- CI 能不能連上公開資訊觀測站還沒驗證，要看台北週一早上那次 build。連不上時會用 repo 裡的快取（2026-10-10 查的第二季日期），第三季日期得在本機跑一次再 commit 快取才進得來。CI 不會把快取 commit 回 repo。
- 只出半年報的興櫃公司（山太士、和淞等）沒有第一、三季財報，11/14 第三季期限過後會落回季底基準。
- 公開資訊觀測站在短時間大量查詢後會回 502（2026-10-10 約 300 次後出現）。程式連續 3 次失敗就停查、用舊快取。日常 build 只查缺日期的名字，每檔 2 次。
- 下次財報日沒有從公開資訊觀測站取：日期只出現在預告句裡，寫法不一。

## 2026-10-10（補二）：台股池不列入金融保險業與興櫃；成分股名單對照最新持股更新

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **台股池在 build 時拿掉官方產業別「金融保險業」和櫃買中心興櫃名冊上的名字，Koyfin watchlist 本身不動。興櫃公司轉上市或上櫃後，名冊上的市場別會變，下一次 build 自動放回來。0050、0051、006201 三份成分股名單，依 2026-10-08 元大投信持股與櫃買中心富櫃50 成分股全面更新。原本標成「00714」的名單其實是富櫃50（006201 追蹤的指數），改名為 006201**（`scripts/build_dd_screener.py` `TW_EXCLUDED_INDUSTRIES`／`TW_EXCLUDED_MARKETS`；`scripts/screener_tw.py`） | 2026-10-10 | 持有人 2026-10-10 決定。金融：品質閘看營業現金流利潤率，銀行和保險的營業現金流混著存放款與保費進出，這個比率對它們沒有意義。興櫃：沒有漲跌幅限制、成交量小，山太士、和淞只出半年報。拿掉 3 檔金融（中信金、中再保、新產）和 5 檔興櫃（山太士、和淞、貝爾威勒、元鈦科、TLC-KY）後，台股池從 86 檔變 78 檔；這 8 檔都不在候補，核心席不受影響。成分股名單先前查出 8 個錯代號，對照日也不明；更新後 0050 50 檔、0051 100 檔、006201 50 檔，198 檔有價格，缺的 2 檔（中光電投控、漢測）上市未滿 25 個交易日 | ①持有人為銀行、保險訂出專用的品質條件 → 金融股回到台股池，改套那套條件；②一年內有 2 檔以上被拿掉的興櫃公司，在轉上市或上櫃之前股價已漲超過一倍 → 排除讓台股池系統性晚到，改成興櫃另列一區、不進核心席 | **2026-10-13 審計 INSUFFICIENT-DATA**：2026-10-09～10-10 上線，kill 看 60～120 日報酬或兩次季審，窗未到 |

加一提刪一：本條只縮小母體，不新增條件。

已知未做：
- 成分股名單仍寫死在 `scripts/screener_tw.py`。富櫃50 下次調整 2026-10-19 生效（1、4、7、10 月審核），臺灣50 與中型100 下次在 2026-12（3、6、9、12 月審核），調整後要手動更新。
- 資料來源：元大投信 0050／0051 持股頁（頁面內嵌資料，渲染出來的表格只列前 7 名）、櫃買中心富櫃50 成分股 API（`indexInfo/r50`，表單參數要帶 `type=cnst`）。部分名稱後面的「*」號意義未查，已拿掉。

## 2026-10-10（補三）：台股個股階段雷達頁、階段燈歷史、全母體看板、全市場雷達

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **新增 `/stages/tw/`：每次從美股 `/stages/` 頁重新產生，改讀 `history_tw.json`、`latest_tw.json`。比較基準換成 0050 還原權息；流動性門檻 500 萬美元用當天匯率換成新台幣，過去的日子也用同一個匯率。品質×時機矩陣和個股徽章拿掉，因為它們讀的是美股檔案。另有兩條台股專用的資料處理：①某一天有收盤價的個股不到一半，整天拿掉；②轉場基率（進了某一段的名字 60 個交易日後去了哪）的窗口，從「資料量檢查通過、且已經有 252 日報酬」的第一天算起，不直接取最後 250 天，目前是 232 天**（`scripts/build_stages_tw.py` `drop_sparse_dates()`、窗口起點；`scripts/build_stages_tw_page.py`；daily-asia-close） | 2026-10-10 | 持有人要台股的階段頁和燈號歷史。第一版的轉場基率整張表都是 0 筆。原因是 yfinance 的 2025-08-01：當天正常交易，0050 有成交，但台股個股全部沒有資料，重新下載也一樣。只要缺這一天，每檔「近 252 天有 252 筆收盤」的檢查就一路過不了，直到 2026-08-20，窗口裡九成的格子都變成過渡。修好之後還剩暖機期的問題。兩年的台股交易日只有 484 天，美股約 500 天，所以最後 250 天的前 17 天一定是過渡。暖機結束那天，近兩百檔同時「進場」；隔天又有 25 檔從高檔整理變成領先，因為領先要用 252 日報酬，要晚一天才算得出來。這兩天合計約 140 筆假事件。修完之後，轉強 356 筆，期間曾到收縮完成以上的比例是 24.2%；對照組 11,270 筆，比例 28.7%。收縮完成只有 17 筆，標「樣本不足」。兩次修正前後，今天的燈號完全相同 | 只供展示，不影響選股。①yfinance 補回台股 2025-08-01 的個股資料，或價格改用別的來源 → 拿掉①；②價格快取改成抓三年以上 → ②不再起作用，窗口自動回到 250 天，程式不用改 | **2026-10-13 審計 INSUFFICIENT-DATA**：上線 <1 週；多屬展示／保護機制，非判斷類，建議不入下輪審計 |
| **cockpit-tw 席位分頁加「全母體看板」：資格全過的名字依 v4 對照分排序，取前 40 名，比上面的表多一欄「席」。v4 對照分是五項百分位的平均（上修、近 12 個月股價動能、成長、品質、盈餘殖利率），至少要有 4 項。台股沒有上修數字，所以分數是其餘四項的平均。這張表只供對照，核心席和候補都不從這裡挑**（`scripts/build_seats_tw.py` `board_rows()`；`seats_tw.json` 的 `board_v4`） | 2026-10-10 | 持有人要台股的全範圍看板，對應美股的全母體看板。首日資格全過 31 檔，全部上榜，第一名華邦電 82.7 分 | 無（只供展示）。台股有上修數字之後，分數會自動變成五項平均，說明文字也由程式自動切換 | **2026-10-13 審計 INSUFFICIENT-DATA**：上線 <1 週；多屬展示／保護機制，非判斷類，建議不入下輪審計 |
| **cockpit-tw 席位分頁下方加台股全市場雷達。母體是 0050、0051、006201 成分股加台股池，共 216 檔。程式自己下載 25 個月週線，不寫任何快取，每週六（台北）依週五收盤掃一次。四種形狀的門檻沿用美股雷達（`engine/build_radar.P`、`tag_shapes()`），有兩處換成台股：①美股「主題下沉」要求 S&P 400 成分股，台股換成 0051（中型 100）成分股；②「熱門產業」至少要 5 檔，美股沒有這個下限。美股雷達的第二階段判定和三閘主榜這裡沒有。有 56 週以上週線的名字不到七成時，不寫檔**（`scripts/build_radar_tw.py` → `docs/cockpit-tw/data/radar_tw.json`、`_radar_tw_body.html`；daily-taipei-morning Step 2a-tw-radar） | 2026-10-10 | 持有人要台股全市場雷達。首日是 2026-10-05 那一週，213 檔週線夠長。結果：動能重估 16 檔、循環轉折 4 檔、長基期突破帶 1 檔、主題下沉 1 檔，其中 13 檔不在台股池。熱門產業是通信網路業、金融保險業、其他電子業。台股池不收金融股，但雷達母體是成分股，所以金融保險業會出現在熱門產業。「至少 5 檔」是 Claude 設計時選的數字，持有人還沒審：台股的產業別分得粗、母體又小，沒有下限的話，2、3 檔的產業就會被算成熱門 | 只用來找名字，不影響選股。①熱門產業連續 8 週都是同樣 2、3 個大產業 → 台股產業別太粗，這個條件分不出東西，「主題下沉」改成不看熱門產業；②持有人不同意「至少 5 檔」→ 改成持有人定的數字，並在本表記一筆 | **2026-10-13 審計 INSUFFICIENT-DATA**：上線 <1 週；多屬展示／保護機制，非判斷類，建議不入下輪審計 |

加一提刪一：三項都只供展示，不新增選股條件。

已知未做：
- 美股 `/stages/` 頁沒有切換到台股的按鈕；台股頁有切回美股的按鈕。
- 台股雷達沒有上修欄，也沒有三閘主榜，因為台股還沒有上修數字。
- 成分股名單仍是手動維護（見補二），富櫃50 2026-10-19 調整後要更新，雷達和階段頁的母體會跟著變。

## 2026-10-10（補四）：持有人審定台股雷達的兩條設計、美股階段頁加切換按鈕

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **台股雷達「熱門產業至少 5 檔」維持不變，改為持有人審定**（`scripts/build_radar_tw.py` `HOT_MIN_MEMBERS`） | 2026-10-10 | 補三記的「Claude 選的數字、持有人還沒審」。審之前試算過三種下限（2026-10-05 那一週）：不設下限時第一名是油電燃氣業，母體裡只有 1 檔；3 檔時是塑膠工業、通信網路業、電子通路業；5 檔時是通信網路業、金融保險業、其他電子業。三種下限列出的名字完全一樣，只差熱門產業那一行。持有人選 5 檔 | 補三的①仍然有效：熱門產業連續 8 週都是同樣 2、3 個大產業 → 「主題下沉」改成不看熱門產業 | **2026-10-13 審計 INSUFFICIENT-DATA**：上線 <1 週；多屬展示／保護機制，非判斷類，建議不入下輪審計 |
| **台股雷達不列出金融保險業，也不讓它參加熱門產業排名；但 RS 百分位照舊跟全部 213 檔比，金融股算在比較對象裡。階段頁照舊全收**（`build_radar_tw.py` 引用 `build_dd_screener.TW_EXCLUDED_INDUSTRIES`；`radar_tw.json` 的 `excluded_industries`、`excluded_n`） | 2026-10-10 | 雷達是幫台股池找名字的，台股池不收金融股，列出來也接不下去。實作時發現，如果連 RS 的比較對象都拿掉金融股，萬潤近 12 個月漲 311%，RS 會從 90.1 掉到 89.3，跌破動能重估的 90 門檻而消失。拿掉哪個產業就會讓其他名字的 RS 跟著動，所以持有人決定 RS 照舊跟整個母體比。改完之後四種形狀的名單和 RS 跟改之前完全相同（17 檔金融股本來就不在任何形狀裡），熱門產業變成通信網路業、其他電子業、電腦及週邊設備業 | 只影響展示。排除清單直接引用台股池的常數，台股池哪天開始收金融股，雷達會自動跟著列出，不用另外改 | **2026-10-13 審計 INSUFFICIENT-DATA**：上線 <1 週；多屬展示／保護機制，非判斷類，建議不入下輪審計 |
| **美股 `/stages/` 頁標題上方加「美股｜台股」切換按鈕，樣式跟台股頁相同。台股頁的衍生程式改成把美股頁的按鈕換成台股的，樣式直接沿用美股頁；美股頁的按鈕或樣式不見時，台股頁不更新**（`docs/stages/index.html`；`scripts/build_stages_tw_page.py` `HERO_RE`、`render()` 的按鈕檢查） | 2026-10-10 | 補三的已知未做：台股頁可以切回美股，美股頁切不過去。美股頁是手動維護的靜態頁，只加了按鈕一行和樣式四行。台股頁改完後重新產生，跟改之前逐位元相同，沒有出現兩組按鈕 | 無（只供展示） | **2026-10-13 審計 INSUFFICIENT-DATA**：上線 <1 週；多屬展示／保護機制，非判斷類，建議不入下輪審計 |

加一提刪一：第二條讓雷達少列 17 檔金融股，不新增選股條件；另外兩條只供展示。

已知未做（更新補三）：
- 補三第一條（美股頁沒有切換按鈕）已完成。
- 台股雷達沒有上修欄、沒有三閘主榜；成分股名單仍是手動維護，富櫃50 2026-10-19 調整後要更新。

## 2026-10-10（補五）：台股雷達查不到產業別時不寫檔

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **台股雷達有名字查不到官方產業別時，只重抓缺的那幾檔，最多重試 3 次，每次間隔 20 秒；還是缺，就保留上一次的檔案，並在 CI 留警告**（`scripts/build_radar_tw.py` `industries_complete()`、`INDUSTRY_RETRIES`） | 2026-10-10 | 雷達第一次在 CI 上跑（台北 14:49），下載櫃買中心上櫃名冊時連線中斷。31 檔上櫃股沒有產業別，程式只印警告就照樣寫檔：電子零組件業少算 6 檔，中位數變高，擠進熱門產業第三名，主題下沉因此從 1 檔變成 6 檔，多出華通、志聖、華新科、禾伸堂、聯茂。本地模擬同樣的斷線，結果跟 CI 完全相同。名冊正常時 216 檔全部有產業別，所以缺任何一檔都代表名冊出了問題。持有人選「重試，仍缺就不更新」，沒選「沿用上次的產業別」，後者要多一層快取。修完重跑，結果跟斷線前那一版逐檔相同 | 只是保護機制，不影響選股。連續兩個週六都因此沒更新 → 改成沿用上次成功的產業別，或在 `tw_listing_suffix` 加下載重試 | **2026-10-13 審計 INSUFFICIENT-DATA**：上線 <1 週；多屬展示／保護機制，非判斷類，建議不入下輪審計 |

## 2026-10-10（補六）：台股池不寫美股週線快取

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **`build_dd_screener.py` 跑台股池（`--universe tw`）時，均線不用 `data/weekly_cache`，每次直接向 yfinance 抓 5 年週線，不寫檔。目錄裡 10-09 之後加進來的 71 檔台股週線移除；原本就在的 16 檔台股 DD 名字保留**（`_ma_uses_cache()`） | 2026-10-10 | 均線的快取寫入是 5 月建的，不分模式都會寫。10-09 台股池上線後，台股池的名字一起寫進這個目錄：10-09 加了 60 檔，10-10 CI 又加了 11 檔。這個目錄是美股 DD 池的週線來源，`engine/build_radar.py` 的註解寫明非 DD 名字寫進來會稀釋基率。有兩支程式會掃整個目錄：①漏斗總覽頁的回看鏡，每週一台北 02:00 跑，若不處理，12 個月漲幅前 30 名會有 13～14 檔是台股池名字，而且是新台幣報酬；②DD 裁決基率，2026-11-25 前後重算，掃描母體會從約 253 檔變成 518 檔。其他十幾支程式照名單讀，不受影響。改完後驗算：三檔台股不用快取算出的均線，跟台股池頁上的數字完全相同；用移除後的目錄重算回看鏡，前 30 名沒有台股池名字。持有人選這個做法，沒選「台股另開快取目錄」，後者要改美股也在用的共用模組 | 台股池需要增量下載或斷線容錯時（例如 yfinance 連續抓不到、台股池頁均線大量空白）→ 改成台股自己的快取目錄，不要寫回 `data/weekly_cache` | **2026-10-13 審計 INSUFFICIENT-DATA**：上線 <1 週；多屬展示／保護機制，非判斷類，建議不入下輪審計 |

已知未做：
- **美股小型股模式（`--universe smallcap`，2026-09-17 起）也把非 DD 名字寫進同一個目錄**，目前約 194 檔。漏斗頁回看鏡已經列出其中 7 檔（DAVE、ETON、INSW 等），可能是刻意的（「動能盲區」本來就要找 DD 沒涵蓋的名字）。但 DD 裁決基率 2026-11-25 前後重算時也會算進去，跟 `build_radar.py` 註解的規則衝突。**要在 11-25 前決定**：小型股不寫快取，或基率改用 DD 名單白名單。持有人 2026-10-10 決定這次先不處理。
- 美股主池把 5274（信驊）、8299（群聯）記成 `.TW`，快取檔是 `.TWO`，回看鏡因此把它們標成沒有 DD 的盲區。10-04 那版就是這樣，跟這次無關。
- `data/ath_cache.json` 也有台股池的鍵，但只有 `build_dd_screener.py` 照代號讀，不會混進任何統計，不處理。

## 2026-10-10（補七）：DD 裁決基率只算 DD 名單；回看鏡對上上櫃股代號

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **`build_dd_verdict_base_rates.py` 的 p_clim 母體改成白名單：只掃主池 `latest.json` 裡 `dd_status=="dd"` 的名字，代號經 `build_dd_screener._yf_ticker_for_ma()` 轉成快取檔名後比對**（`_load_dd_allow_set()`，取代 `_load_non_dd_exclude_set()`） | 2026-10-10 | 補六「已知未做」第一條。舊做法是排除主池裡的非 DD 名字，擋不到不在主池的名字：美股小型股模式 2026-09-17 起寫進約 194 檔。當天驗算：舊做法掃 447 檔，白名單掃 253 檔，差額 194 檔全是小型股；253 檔 DD 名字每一檔都對得到快取檔。早先不用白名單是怕 `5274.TW`↔`5274.TWO.json` 這類別名比不到，改用寫檔端同一個轉換函式後沒有這個問題。基率 2026-09-01 建、下次約 2026-11-25 重算，所以現行數字不受影響。持有人選這個做法，小型股照寫快取，回看鏡照舊列小型股 | 重算後 `n_files` 明顯少於主池 DD 檔數（代號轉換漏接），或 CI 印出「載入 build_dd_screener 失敗」→ 查轉換函式，不要退回排除法 | **2026-10-13 審計 INSUFFICIENT-DATA**：上線 <1 週 |
| **漏斗頁回看鏡判斷有沒有 DD 時，先用快取檔名查，查不到再用 `_yf_ticker_for_ma()` 轉過的主池代號查**（`build_pipeline_page.py` `by_cache_name`） | 2026-10-10 | 補六「已知未做」第二條。主池把 5274（信驊）、8299（群聯）記成 `.TW`，快取檔是 `.TWO`，兩檔有 DD 卻被標成「盲區·無 DD」。改完重跑，頁面只有這兩列變動，改標「DD 99 天」「DD 131 天」，超過 90 天仍留在複審清單 | 主池代號改成 `.TWO` 之後這條變成多餘，可刪 | **2026-10-13 審計 INSUFFICIENT-DATA**：上線 <1 週；多屬展示／保護機制，非判斷類，建議不入下輪審計 |

## 2026-10-12：虧損公司情境樹改走營收 × 終端 EV/S（CRWV 案）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **DD v20 的估值口徑由程式決定：事實表 `f_consensus_eps_fy1` ≤ 0 → `valuation_basis="sales_multiple"`，情境樹用營收路徑 × 終端 EV/S，終端價＝max(0,(營收×EV/S−淨負債)÷股數)；否則維持 EPS × 本益比。判斷者填的 valuation_basis 一律被覆寫並記 `mechanical_overrides`**（`scripts/dd2/run.py::decide_valuation_basis`、`scripts/dd_scenario.py`） | 2026-10-12 | CRWV（虧損、負債重）judged 段失敗：起點 EPS −3.94，`cagr_pct(終端 EPS÷起點 EPS)` 拋 ValueError；Bear 終端 EPS 為負、pe＝0（股權算零）`cagr_pct(0)` 也拋。規則卡 QC-45 早就寫虧損公司估值主錨＝EV/S，情境樹沒跟上，管線在最需要判斷的公司上直接停擺。持有人拍板：觸發由程式決定、判斷者不選，避免判斷者為了讓 EPS 路徑好算而自選口徑 | ①sales 模式啟用後 90 天內，用此模式出的 DD 有 ≥2 檔因 `net_debt_y5`／`shares_y5` 判斷者一律填 null（沿用目前值）而讓 Bear 價虛高，且閘未攔到 → 降級為必填；②FY1 EPS ≤ 0 但 FY2 EPS 已明顯轉正（EPS 路徑可用）的公司因此被迫走 EV/S 且判斷者反映失真 ≥2 例 → 觸發條件改看 FY2；③同一檔 eps_pe 與 sales 兩口徑結果方向級分歧時，不得互相證明 | **2026-10-13 審計 INSUFFICIENT-DATA**：上線 <1 週；kill 看 90 天 |

加一提刪一：本次新增判斷類口徑切換規則，候刪審查對象為「未獲利高成長 archetype 的 trailing PE／PEG 拿掉」那條（`judge_addendum_archetype.md` QC-45）——兩條現在指向同一件事，審後保留（QC-45 管 gate-set，本條管情境樹算術）。

## 2026-10-13：ID 判斷步驟強制基準率作答（id2 管線）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **id2 判斷步驟的基準率義務：裁決落在 shortage × Phase II（或前版在該格）時，判斷 JSON 的 `base_rate` 必須原文引用 `knowledge/id_autopsy.py` 該格歷史命中率，並以證據包內的具體差異說明這次為何不同，說不出就降級（`action=downgraded`）；程式（`scripts/id2/run.py::mech_checks`）把「該格但沒填／維持卻無附證據的差異點」直接判紅燈，gate 再抽查差異是否只是重述「這次不同」** | 2026-10-13 | 2026-10 校準輪重現 shortage × Phase II 91 天超額 −7.5%、勝率 7/24（七月 7/25），熱產業樂觀偏誤是 ID 唯一系統性失效格；v4 流程只在寫完後由 critic 抽查（J6），HBM 等案修補最貴 | ①下一輪校準（id2 產出的 ID 至少 6 份、含 ≥3 份 shortage × II 前版）shortage × Phase II 命中率與 v4 同期相比沒有改善（勝率差 <10pp）；②規則在 id2 產出中從未改變任何一份的裁決或信心（全部 `action=kept` 且差異點為套話，由 critic 判定）→ 兩者任一即 KILL，回到 v4 的 J6 事後抽查 | 新規則，上線 <1 週；kill 看下一輪校準 |

加一提刪一：候刪審查對象為「ID conviction pill 公式（high 需 §9 ≥2 🔴 且 falsification >2σ）」那條（v2.x 舊制，與 high/mid/low 後續超額無單調關係的證據已在 2026-10 校準出現：conviction high 與 shortage × II 高度重疊，不是獨立訊號）——審後建議降級，由持有人在校準輪拍板。

## 2026-10-13（續）：id2 裁決格切換須表態

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **id2 gate 的裁決格切換表態：判斷 JSON 的 sd_verdict × clock_phase 與前版 id-meta 不同格時，程式把兩格的基準率（n、勝率、超額中位）並排寫進 gate 輸入，gate 必須輸出 `grid_switch.justified`，並說明換格是否由證據包內的基本面證據支持；未表態或 justified=false 即紅燈（`scripts/id2/run.py::grid_block`／`gate_once`）。不改任何門檻** | 2026-10-13 | AIStorage 乾跑：judge 把前版 shortage×II（n=24，勝率 7/24）改成 split×II（n=2，勝率 1/2），新格歷史數字較好看、樣本卻只有 2 筆，基準率義務因此可能被「換格」繞過 | ①id2 產出至少 6 份後，gate 對換格的 justified 判定與事後 critic 判定不一致 ≥3 份（閘形式化）；②規則從未擋下任何一份換格（全數 justified=true 且 critic 無異議）→ KILL，回到僅靠 base_rate 義務 | 新規則，上線 <1 週；kill 看下一輪校準 |

加一提刪一：候刪審查對象為「QC-52 DD↔ID 對帳（Phase II 打折）」——v20 判斷卡已整段丟棄、規則實質停擺，2026-10 校準仍未決（KEEP 或恢復），建議在校準輪正式二選一，不再懸著。

## 2026-10-14：id2 判斷跑三次取多數，2:1 標「交界」（持有人拍板）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **id2 判斷步驟同一 prompt 平行跑三次，sd_verdict 與 clock_phase 各取多數；2:1 時 id-meta 寫多數值並加 `sd_verdict_boundary`／`clock_phase_boundary`（例 `"II/III"`），頁面燈號註腳與核心判斷寫「第二／第三階段交界」；1:1:1 停下交人。代表判斷＝第一個兩欄都與多數相符的跑次，不另設保守取值規則；gate 的 patch 只能在三次出現過的值或前版值之間選——**三次都換到新格、但閘判換格證據不足時，閘優先、改回前版值**（持有人 2026-10-14 拍板；理由：投票處理判斷的隨機性，閘處理系統性偏誤，三票同向不代表沒有偏誤），id-meta 記 `*_gate_reverted`（三次的票），頁面寫「三次判斷皆判 X，換格證據不足，維持原判」（`scripts/id2/run.py::do_judge`／`normalize_votes`／`mech_checks`／`boundary_notes`）** | 2026-10-14 | HBM 穩定度測試（同證據、同 prompt，只重跑判斷）：sd_verdict 3/3 相同，clock_phase II／III／III，單次判斷的週期階段不可重現（`notes/site-internal/id/_id2_paired_HBM_20261014.md`「穩定度」節） | ①id2 產出滿 12 份時三次判斷全部 3:0（零交界）→ 單次已穩，降回單次判斷省成本；②交界標記出現在半數以上報告 → 標記失去資訊量，改檢討換相雙閘的定義，不再靠投票；③1:1:1 出現 ≥2 份 → 判斷本身在該處不可用，停用本規則、重設計時鐘判準；④閘改回前版值的報告，下一輪校準若事後 critic 判定「三票的新格才對」≥3 份 → 閘優先改為投票優先 | **2026-10-14 審計（12 份跑完）：②觸發**——交界標記 6／12 份（供需 shortage／split 3 份：AIStorage、NuclearRenaissance、TokenEconomics；週期 II／III 3 份：AICybersecurityDoubleEdge、CommercialAerospace、CopperSupercycle），恰好半數，「半數以上」含本數。①未觸發（6 份交界）、③未觸發（零 1:1:1）、④待下輪校準（閘改回 2 份：AINetworking 供需、AIStorage 週期）。處置照登記：本批 12 份照實標交界照常發布；下一批 ID 開跑前先重訂換相雙閘與 shortage／split 判準，不再靠加投票次數解決。AINetworking 冷讀指出閘對反方證據用的標準不對稱（排除一邊的二手來源、接受另一邊的），單一案例不另立新規則（PREREG 不因單案動閘），併入重訂判準時一起處理 |

加一提刪一：候刪審查對象為「id-review V2-13 熱產業時鐘施壓」——id2 已有判斷步驟的基準率義務（2026-10-13）與本條時鐘多數決，V2-13 在寫完後再施壓一次同一件事，且 2026-10 審計 INSUFFICIENT-DATA（無逐條觸發日誌）；建議 12 份 id2 跑完後檢視 critic 記錄，V2-13 若從未產出 base_rate 義務之外的新發現即降為選做。

## 2026-10-19：實單主系統改美股債金版、台股不借錢版（持有人 2026-10-17 拍板）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **實單主系統自 2026-10-19 起：美股＝股票部分上限 100% 不借錢（W52 閘門 × 自適應 σ_t × A2 執行層，單腿 clamp 50pp）＋公債 IEF、黃金 GLD 各最多 20% 的週線三條件疊加（週收 >40 週均、>52 週均、>52 週前，每成立一條加三分之一，週五判定、下一交易日換倉）；台股＝上限 100% 不借錢，無債金。舊規則（cap 1.5＋日線均線確認）轉為對照線，每日更新、不寄信**（`update_long_track_w52_adaptive.py` `NEW_RULE_TAG`／`RULE_SWITCH_DATE`、`--profile cap15`；債金條件沿用 `update_long_track_w52_adaptive_c1.py` 的研究定義，未改任何參數） | 2026-10-19 | 持有人 2026-10-17 拍板。研究依據：債金版回測（`c1_backtest.json`；六條判準事前登記、全窗數字定門檻前已看過，故全窗不算新證據），最大回撤不比舊規則差、Ulcer 與低於前高 10% 的時間縮短、年化未降。已知弱點：升息期債券與股票同跌時債金疊加沒有保護；債券與黃金 2005 至 2026 年整體順風；只在美股測過 | **（持有人 2026-10-19 確認，數字照草案）** 上線後滿 60 個交易日，或組合首次出現 ≥10% 回撤時回顧；下列任一成立即降級回對照線規則：①美股實盤累計淨值落後同期舊規則對照線超過 5 個百分點且債金疊加的貢獻為負；③債金條件一年內換倉超過 24 次（換手成本壓過保護）。（原②「債金疊加連續兩次升息期式同跌而疊加部位未減」2026-10-19 刪除：股債同跌是債券腿的問題，改由下方④只拿掉債券腿處理，不整套退回。） | 尚未審計（2026-10 輪之後上線） |

加一提刪一：候刪審查對象為「日線均線長多確認層」（2026-09-15 加入的 cap_eff 1.5／1.0 切換）——2026-10-19 起上限固定 1.0，這一層不再影響實盤曝險，只在對照線 cap15 裡運作；對照線滿 120 個交易日後若沒有拿來回答過任何決策問題，即從主程式移除。

**債券腿單獨拿掉的條件（持有人 2026-10-19 確認，數字照草案）**：2026-10-18 由 Fable 提出，口徑與歷史回看由 v7 `results/bond_leg_review/results.md`（commit 1d27181）重算。下列任一成立 → 債券上限改 0，黃金不動。這三條只管債券腿，和上面整套退回對照線的①③分開看。④和原②都在抓股債同跌，持有人 2026-10-19 選④、刪②。
- ④ 股債連三年同向：連續三個日曆年，QQQ 對 IEF 的週報酬相關（週五還原收盤）每年都高於 +0.1，且這三年內沒有任何一段 52 週滾動相關低於 −0.2。現況：2025 年 −0.41，2026 年到 10/16 是 +0.15，最新 52 週 +0.11，最早要到 2029 年底才可能成立。回看：2003 年起只在 2024 年底成立一次（2022～24 年各 +0.23、+0.28、+0.17）。照這條會在 2025 年 2～4 月 QQQ 跌 22.8% 之前拿掉債券，錯過 IEF 贏現金 2.2% 的那一段（對指數部 +0.37 個百分點）。用標普 500 對重建 10 年債回看到 1962 年，成立 4 段，其中 2 段之後債券有賠付。
- ⑤ 三年淨拖累：上線滿三年後（最早 2029-10-19），債券腿對指數部的滾動三年累計貢獻（持有比例 × 20% ×（IEF 報酬 − 3 個月國庫券報酬），未扣成本）低於 −1.5 個百分點，且這三年內沒有 QQQ 跌 15% 以上的事件。1.5 是三年累計，不是每年。現況：截至 2026-10-16 的三年累計 −1.42。回看 2005 年起 0 次成立，主要是因為 21 年裡有 8 次 QQQ 跌 15%，三年窗內沒有事件的只占 6.9%，這條實際上很難成立。
- ⑥ 股災時沒用：QQQ 從前高跌 15% 以上的事件中，高點當天 IEF 分數 ≥ 2/3，區間內 IEF 卻輸給現金，五年內出現兩次。現況：IEF 0/3。回看 2005 年起符合 2 次（2006-01、2021-12），相隔 16 年。

同次回看也查了債券賺錢時股票是不是已經先降曝險：2005～2026 IEF 腿累計 +6.36 個百分點，只有 25% 發生在股票曝險 ≥ 50% 的日子，這類日子占全部交易日的 78%。2007～08 那次，股票在 QQQ 只跌 6% 時就降到 50% 以下，區間平均曝險 10%，債券的錢主要是股票降曝險之後賺到的額外報酬。股票還滿檔時債券真的擋到跌的是 2020、2025 兩次急跌，2020 那次 +0.70 個百分點，組合區間最大跌幅淺 1.0 個百分點。全期最大跌幅債金 −23.2%、只加金 −23.7%。

已知未做（記下以免被當成遺漏）：
- 前瞻記分板（PREREG 2026-09-05）事前登記的對象是舊規則，2026-10-19 是規則斷點。持有人 2026-10-19 決定：舊規則階段凍結，記分板只計到 2026-10-16，最後計入的月份是 2026-09（`build_live_scoreboard.py` 的 `OLD_STAGE_END_EXCL`）；新規則不另外事前登記，用上面確認的①③與④⑤⑥判。
- 記分板的實單 NAV 只計股票四腿，不含美股債金疊加的收益。
- MNQ 追蹤 NDX、不是半導體，用它補 SMH 腿的曝險有基差；實作上是否單獨以 SMH 相關工具處理待持有人決定。

## 2026-10-20：DD 閘 ⑤ 覆蓋面改程式規則（核心軸）＋不適用軸（持有人 2026-10-20 核准）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **DD 閘 ⑤ 覆蓋面燈號改由程式依 `evidence.json` 的 coverage 判定：任一核心軸 none（含 pending、整軸缺席）→ 🔴 並直接停下（印「核心軸缺證據：…」，不跑 patch、不再閘）；只有非核心軸 none → 🟡；全部 found／not_applicable → 🟢。閘 agent 回的 ⑤ 被程式覆寫，不同時記進 manifest `mechanical_overrides`，閘 agent 只評論。核心軸＝共用四條（競爭份額、供需持續性、終端市場、客戶集中度）＋各 archetype 加項（循環：供給紀律與新產能、庫存價格位置；未獲利：稀釋軌跡、轉正路徑；金融：資本信用週期；轉機：催化劑時程、清算價值底；公用：費率案與准許 ROE；EMS：稼動率與資本支出週期；品質複利無加項）；其餘為非核心。金融的 `customer_second_source`、`customer_concentration_credit` 由程式標 not_applicable，stage0 不派 agent**（清單與理由見 `coverage-axes.md` 的 `core_axes`／`not_applicable_by_archetype`；實作 `dd_evidence.py::coverage_gate`、`dd2/run.py::_coverage_gate`） | 2026-10-20 | 持有人 2026-10-20 核准。普查 53 次 v20 執行：閘 agent 對同型空軸判得不一致——10-11 八檔台股各空 3～7 軸全放行、2059 空 5 軸放行，6515 只空反壟斷一軸卻被擋紅；最終輪 52 份 gate_result 的 ⑤ 紅 2、黃 41、綠 9。另有 5 個空軸 note 明寫「本軸不適用此業態」（金融、藥廠、零售的客戶第二來源），卻因 `na_allowed=false` 只能回 none | 上線後 30 份 v20 DD 內，若有 ≥1 例 ⑤ 為黃而放行、其空軸恰為事後 90 天內實際發生的負面事件面向（例如反壟斷調查、主要客戶轉單），撤回改回閘 agent 判定 | 尚未審計（2026-10 輪之後上線）。回溯考卷見下 |

加一提刪一：候刪審查對象為「覆蓋面缺軸本身即 🔴」（repo CLAUDE.md DD critic 職責書 (a)；`gate_contract.md` §⑤ 與 `critic-gates.md` ⑤ 同文）——本規則取代它：缺軸不再自動紅，只有核心軸缺證據才紅。持有人 2026-10-20 決定統一：CLAUDE.md (a)、`gate_contract.md` §⑤、`critic-gates.md` ⑤、`v16/agent-prompts.md` ⑤ 同日改成本規則，舊條文刪除。

**回溯考卷（2026-10-20，唯讀 `.dd_build/runs/*_202609*、*_202610*`）**：83 夾中 53 份有閘結果且證據完整（另 6 份 evidence 為 pending，排除），新規則燈號與實際閘 agent 的 ⑤ 逐夾對照：
- 分布：實際紅 2／黃 42／綠 9 → 新規則紅 9／黃 33／綠 11。
- 變紅 8：2059、3017.TW_20261005、3189、3665、6223（五檔台股，皆因客戶集中度 none，年報主要銷貨客戶表常匿名、搜尋 2～4 次查無）；ALAB、LEVI、MSCI（競爭份額 none；其中 ALAB、LEVI 是 stage0 丟掉無 as_of 的 finding 才變 none）。
- 變不紅 1：6515 紅→黃（只空反壟斷，非核心）。2317 維持紅，原因由三軸缺軸改為客戶集中度一軸。其餘 🟡↔🟢 的變動不影響放行。
- 資料命中率：核心軸 none 共 9 份（客戶集中度 6、競爭份額 3），其餘核心軸 0 次；台股 14 份中 6 份紅、美股 39 份中 3 份紅。若客戶集中度改列非核心，紅只剩 ALAB、LEVI、MSCI 三份，台股 0 份紅。
- 已知限制：核心軸依 plan 時的 archetype 查表；有閘結果的 53 份裡 9 份判斷者另歸類，其專屬軸沒採證（⑤ reason 註明、不計燈號）。

**凍結**：核心軸清單與不適用軸清單上線即凍結至下輪校準（2026-12 下旬），期間不因單一案例改動；要改須另登記。

## 2026-10-20：外部策略檢驗標準不加「賣家回測期間也要賺」（持有人 2026-10-20 拍板）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **外部（賣家）策略過關仍只看兩頭：賣家回測開始前、賣家上架截止日之後。賣家自己回測的中間那段（KVS13／KVS15 為 2017-06-21～2025-02-11）不加「也要賺」的條件。** 2026-10-01 第三批結果提出此條件（KVS13 中段 PF 1.01），持有人 2026-10-20 決定不加 | 2026-10-20 | v7 `docs/Vendor_KVS15_LongShort_20261020.md`：KVS15 多空拆開看，2010-01～2026-09 實單台股半邊虧錢的 74 個月，空單合計 +65.7 個百分點、多單 −31.2；拿掉空單，月相關由 0.01 升到 0.54。空單全期年化 −0.1%、中段虧 9.5 萬元（小台 1 口），只在 2018、2022 賺。中段賺得少是空單在多頭年虧，而空單正是分散來源；加這條會把以後的篩選推向偏多、與實單同漲同跌的策略（同 10-02 OWN05 的教訓：空單只在年線下做→與實單相關 0.54，第二關不過） | 兩頭都過、中段打平或虧的策略，進紙上追蹤後連兩支「紙上沒過」且敗因是實單虧月合計 <0（即空單沒有在該賺的時候賺）→ 重審本條。KVS15 紙上判定日 2027-03-10 為第一個樣本 | 尚未審計 |

已知限制：證據只有 KVS15 一支（KVS13 與它每週相關 0.72，不算第二支）。中段整體其實淨賺 26.7 萬元、PF 1.10，所以此條件加不加對 KVS15 本身都過；決定的意義在以後的篩選方向。
## 2026-10-20：買進時機改以時機燈為準，sop-funnel 板機退出決策鏈（持有人拍板）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **「何時買」只看 engine 時機燈（`grp.timing_lamp()`；燈號規則本身不變，kill 見本帳 v5／v5.2／v5.3 各列）。CLAUDE.md 聚合層使用邊界的裁決鏈末端由 sop-funnel 板機改為時機燈；/cockpit/ 席位明細拿掉板機欄（核心席的 sop-funnel 訊號、等待池的 cyclical-track 位置閘），第 3 分頁「流程板機・能不能買」改名「選股流程・漏斗全貌」；「品質 × 時機」矩陣改名「品質 × 階段」（`imq-badge.js`，徽章彈出框同步改「階段」）。sop-funnel 頁、每日排程與預測帳本記分照跑，只是不再是買進步驟；循環股頁照跑** | 2026-10-20 | 持有人看 cockpit「時機怎麼判定」表時指出：時機燈、sop-funnel 板機、循環股位置閘三處同時回答「何時買」，互相衝突。依據：sop-funnel 5/17 起實際紀錄 A2 型 4 筆 13 週報酬中位數 −12.1%（0 筆賺錢）、C 型 6 筆 −4.8%；producer 的 SPRT 累積 LLR −2.78 已低於淘汰線 −2.25（n_eff 13／20，見 L129）。B 型（突破後首次回測站回）2022-01 起 11 次訊號中 9 次當日時機燈已亮（距還原新高 ≥−10% 且站上 200 日線），只有 VRT 2025-11（−15.2%）、FSLR 2026-06（−25.9%）是紅燈 | 不新增判斷規則，本列不設 kill；sop-funnel producer 照 L129 的 SPRT 自動判 | — |

同日：紅燈說明改照程式寫——重新亮燈的條件是回到距新高 10% 內（跌破 200 日線者另需站回），不是突破新高；`trigger` 由固定「突破還原歷史新高」改為依紅燈原因組字，`why` 的「需再漲 X%」改為算到距新高 −10% 那條線。只改顯示字串，燈號與倉位不變。

B 型「突破後回測站回」併入時機燈：持有人同意後先登記再跑（v7 `docs/RetestLamp_Prereg.md` 8b75ff8 → 結果 `docs/RetestLamp_Results.md` eba4816）。**第 1 條命中數沒過**：2010-01 至 2026-10「現行紅燈、回測狀態有效」的額外亮燈段 219 段（中位長度 1 天），週五資格成立、可持有的只有 6 段（門檻 30），依登記屬裝飾、不採用，`timing_lamp()` 不改。描述數字：設計 (i) Calmar 0.392 對現行 0.393，設計 (ii) 1,000 種子 990 個完全相同。觸發日與 SOP `scan_ticker()` 全 613 檔對照，差 3 筆，皆來自錨作廢用 250 日線代理。

同日（持有人拍板）：看板「② 可買」改收時機燈亮著的全部名字（綠／黃／橘，與核心席入席同一組 `LIT_LAMP_CODES`），「③ 等待池」只剩燈號未亮者。美股看板、台股席位頁、十倍股頁三處一起改。原因：黃燈 10/18 起已是倉位 1.0、可入核心席，原分組把它放在「還沒突破、等板機」，與燈號表矛盾。② 內再分突破帶／🟡 接近新高／🟡 資料缺；「VCP 深度 1」的排序照舊作用在 🟡 接近新高組（組別從 ③ 移到 ②，排序與 kill 檢驗不變）。只改分組顯示，燈號與倉位不變。

## 2026-10-21：Koyfin EPS 改每日抓，閘門改逐檔處理，財報後基準改用財報前最後一天

持有人 10-21 拍板四項：全年週二到週六每天抓、閘門逐檔處理、財報後基準用財報前最後一份每日快照、席位引擎規則不動（只是資料變新）。程式在 `scripts/eps_daily.py`、`scripts/koyfin_refresh_all.py`、`scripts/build_dd_screener.py`。

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **FY1 35% 閘門改逐檔處理**（取代 2026-09-18「異常 gate 硬 stop」列的 exit 6 部分；指紋校驗不變）：前後兩次 FY1 絕對值都小於 0.10 美元不算異常；最近 3 個交易日內發過財報的照收並列出；其餘只把 EPS 預估六欄（FY1–FY3 EPS、PE NTM、預估營收／EPS 三年成長）沿用前一份，同一新值連續兩次抓到（差 1% 內、相隔 ≤5 天）才放行；同一家族扣住超過 max(10, 5% 列數) 才整批停（exit 6） | 2026-10-21 | 10/3、10/10、10/17 三次週六更新都被 MP（0.02→0.01）、SPCX（−0.09→−0.01）這類接近零的 EPS 擋下，EPS 停在 10/08 兩週，下游頁面全部用舊數字；改每天抓之後，財報後大幅修正是常態，整批停會天天卡住 | ①90 天內有 ≥2 檔「連兩天相同放行」事後查明是 Koyfin 壞資料或未處理的股票分割，且已流進席位排名 → 放行條件改回人工；②扣住的股票 90 天內 ≥80% 最後都被放行且無一例是壞資料 → 扣住規則多餘，改為只記錄不扣 | 新登記，下輪校準（2026-12）審 |
| **財報後上修的基準改用財報前最後一份每日快照**（修改 2026-09-17「上修改為財報後錨定」列的基準來源；錨點、否決線 −5%、排序不動）：取抓取時間早於財報日 10:00 UTC（台股 05:30 UTC）且距財報日 ≤10 天的最新每日快照；沒有就照舊用月快照。`eps_rev_since_earnings_baseline.kind` 標 daily／monthly | 2026-10-21 | 月快照可能是財報前三週的數字，財報前就已經在改的預估會被算進「財報後」；有每日資料後可以只量財報造成的修正 | 兩次月度輪動後，基準為 daily 的名字與同期基準為 monthly 的名字相比，財報後上修 ≥+5% 入池者 12 週報酬中位數落後 ≥5 個百分點 → 退回月快照基準 | 新登記，最早 2027-01 審 |

加一提刪一：候刪審查對象為 2026-09-18「指紋校驗與分割／異常 gate，在自動化路徑裡繼續當硬 stop」列的指紋校驗部分。每天抓之後，指紋兜不起來（exit 5）的實績要在下輪校準檢查，若 90 天內 0 次觸發且 Koyfin 未改版，考慮降為只記錄。

## 2026-10-21：席位 v5.7 四項破例決定（持有人拍板；v7 席位全格子測試的登記結論是三個市場都「現行維持」）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **台股核心席拿掉「上修 ≥5% 才進池」**：池＝資格全過（含估值閘；估值閘紅燈仍列「③b 太貴不入池」），上修只用來排序（`grp.pool_sort_key`）。看大盤切換出場、大盤空頭週不補新席、黃燈滿倉、五席、週六重選都不變。美股看板與十倍股頁同日也拿掉了同一道門檻（見下方第四項）（`scripts/build_seats_tw.py`） | v5.7 (2026-10-21) | 台股資格全過 30 檔，上修最高不到 3%，核心席自 2026-10-09 上線一直是空的。回測（v7 `docs/SeatFullGrid_Results.md`）的台股規則本來就沒有上修門檻（台股沒有歷史預估），估值閘、三年成長閘回測也沒有 | 2027-10-21 上線一年回顧：台股席位與同期 0050 比較（年化報酬、最深跌幅），結果交持有人決定是否退回「上修 ≥5% 才進池」（常數與路徑已拆開，改回只動 `select()` 一行） | 新登記，非登記通過（破例） |
| **美股看板賣法改「大盤空頭才看紅燈」**：決策日 SPY 還原收盤 < 200 日均線＝大盤空頭（與台股 v5.4 同一種判法）。大盤多頭週在席者只在資格不成立（出池，資格含站上 52 週線）時下席，所有紅燈都續抱（回測定義是紅燈 ∧ 大盤空頭，不是看大盤切換），倉位沿用最近一次非紅燈的倉位（狀態檔 `docs/engine/arena_state.json`）；大盤空頭週照現行；大盤資料缺或超過 7 天退回現行賣法。大盤資料取 `data/flowmap_prices.json` 的 SPY（`scripts/engine/seat_tm.py`、`scripts/engine/build_arena.py`） | v5.7 (2026-10-21) | 依據：美股大型股從「紅燈就賣」換成「大盤空頭才看紅燈」，配對格全期 100%、前段 81%、後段 91% 變好。但大型股在登記裡只當參考，判定母體（美股中小型）偏好紅燈就賣，所以不是登記通過。研究依據 `/cockpit/#seats-grid` | 2027-10-21 上線一年回顧：美股看板與同期「紅燈就賣」反事實比較（同一批資格與入場，只差賣法），結果交持有人決定是否退回現行賣法（`select_roster()` 傳 `market=None` 即與 v5.6 逐位元相同） | 新登記，非登記通過（破例） |
| **十倍股頁做成真的 10 席**：每週六（台北）依週五收盤重選（狀態檔 `docs/picks/tenbagger_seats.json`；第一次跑沒有狀態檔就直接補）；在席者紅燈或資格不成立／出池就下席（紅燈就賣）；空席從池中時機燈亮著的名字照池序補，最多 10 席；在席者不被排名更高的新名字擠掉；倉位綠 1.0／黃 1.0／橘 0.5，空席放現金。池同樣不看上修門檻（見下方第四項）（`scripts/build_tenbagger.py`） | v5.7 (2026-10-21) | 依據：美股中小型 5 席換 10 席，配對格全期 100%、前段 94%、後段 100% 變好；但台股前段只有 46%，登記要兩個市場都過，所以不是登記通過。原本這頁只列池子與亮燈名單、不進倉位，沒有任何可追蹤的持倉 | 2027-10-21 上線一年回顧：十倍股十席與同期 IJH（S&P 中型股）比較（年化報酬、最深跌幅），並列出平均在席數，結果交持有人決定是否退回只看不進倉位。結構性條件：若連續 26 週平均在席不到 3 席（池太薄，十席沒有意義），提早回顧 | 新登記，非登記通過（破例） |
| **美股看板與十倍股頁拿掉「上修 ≥5% 才進池」**：池＝資格全過（估值閘紅燈仍列「③b 太貴不入池」，上修否決 ≤−5% 照舊是資格不成立），上修只用來排序（`grp.pool_sort_key`，缺上修數字的排最後，與台股 v5.7 相同）。美股看板「④ 品質過閘、上修未達 5%」區拿掉，出池原因不再顯示「低於 5% 入池門檻」；`arena.json`／`tenbagger.json` 的 `not_in_pool` key 保留、恆為空。`grp.POOL_REV_MIN`、`grp.in_pool()` 保留但三個頁面都不再呼叫（`scripts/engine/build_arena.py`、`scripts/build_tenbagger.py`） | v5.7 (2026-10-21) | 持有人拍板：回測的美股規則也沒有這道門檻，與台股同一天的決定一致。非登記通過（破例）。研究依據 `/cockpit/#seats-grid` | 2027-10-21 上線一年回顧：兩頁的實際在席名單，與同期「保留 ≥5% 門檻」的假想名單（同一批資格、同一個賣法，只差門檻）比較，結果交持有人決定是否退回 | 新登記，非登記通過（破例） |
| **PEG 口徑統一（持有人指示「PEG 口徑統一處理」）**：全站 PEG ＝（現價 ÷ 明年預估 EPS）÷ 三年 EPS 年化成長（Koyfin `eps_fy_next`、`eps_fy1_fy3_cagr_pct`，現價用 `ma.price`），主名單、小型股、台股全部列同一算法，不分有沒有 DD；另有 `fpe_next`＝現價 ÷ 明年預估 EPS，同一列對得起來。算不出來（明年 EPS 缺或 ≤0、成長缺或 ≤0、EPS 與股價幣別對不上又無可靠匯率）就留空，不再退回 QGM 或 yfinance 的 PEG；舊 `peg` 欄改成與 `live_peg` 同值，舊值另存 `peg_old_ref` 只供查核。估值閘 PEG 那一半的輸入改成新定義，門檻 2.0 不變，`pe_vs_5y_x` 那一半不動；循環守門、擁有層扣分、四條件 PEG、sop 品質閘同步只讀 `live_peg`（`scripts/peg_unified.py`、`scripts/build_dd_screener.py`、`scripts/engine/grp.py`、`scripts/engine/build_arena.py`、`scripts/sop_funnel/engine.py`） | v5.7 同日 (2026-10-21) | 同一個 PEG 欄在不同列來源不同：有 DD 的列是現價重算，沒 DD 的列是 QGM 或 yfinance 的舊值，成長口徑也不同（單年、兩年、三年）；馬股 `.KL` 的 EPS 是美元、股價是馬幣，直接相除放大約 4 倍。影響（模擬，未重產）：當時席位池子、等待名單、在席共 79 檔（美股看板、台股席位、十倍股頁各名單合計，ROKU 不在 dd-screener 母體不計），估值閘燈號改變 1 檔：台股 6409.TW 由 🔴（太貴不入池，舊值 PEG 6.02 為過期的備援值）轉 🟢（新 PEG 0.94），其餘 78 檔燈號不變 | 2027-10-21 上線一年回顧（與 v5.7 同日）：新舊口徑下估值閘紅燈名單的後續報酬比較；退回條件＝新口徑讓估值閘紅燈的名字後續報酬系統性優於未紅者（紅燈失去區辨力），或 PEG 缺值比例高到估值閘多半只剩五年均倍數那一半（模擬：主名單缺值約 15%、小型股約 19%、台股約 33%）。 | 新登記，持有人指示，非登記通過 |

**同日對帳（只回報，未補）**：`knowledge/rule_ledger.md` 目前找不到 v5.4（台股看大盤切換出場 X1）、v5.5（FCF > 0 品質閘）、v5.6（台股大盤空頭不補新席）的專屬列，v5.3 只在一列內被順帶提到。這三項各自的 commit 訊息與程式檔頭有依據，但帳上沒有 kill condition。

## 2026-10-21：台股核心席每月依波動分配（v5.8，持有人拍板；v7 每月調倉測試的登記結論是「單一市場」）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **台股核心席每月依波動分配每席大小**：每月第一個週六重選（決策日與上一個決策日不同月份）時，在席者的基本占比＝（有波動數字的檔數 ÷ 5）×（1/σ）÷ Σ（1/σ），σ＝決策日往前 61 個還原收盤（yfinance）的 60 個日報酬樣本標準差；算不出來（收盤不足、缺值、單日漲跌超過 10% 漲跌幅上限＝資料錯誤）的拿 20%。當週與月中新進席用 20%，到下個月第一個週六一起調。本月占比＝基本占比 × 倉位倍數，占台股席位總資金，空席放現金；月中燈號改變照現有金額加減。調倉日有在席者就寄信＋Discord（`scripts/build_seats_tw.py`、`docs/cockpit-tw/data/seats_tw_state.json` 的 `vol_rebal`、daily-taipei-morning） | v5.8 (2026-10-21) | v7 `docs/SeatRebal_Results.md`（2c8aaca，決定 6b78bfb）：依波動分配在台股 5 席六條全過，1,000 種補席順序中 750 種較好，Calmar 中位數 0.799→0.872、年化 24.3%→22.9%、最深跌幅 −30.6%→−26.2%；美股中小型只差後段 Calmar 一條，登記結論「單一市場」，持有人比照 v5.4、v5.6 台股破例。拉回等權（R1）三個市場都不過，不上。同一份資料當天測了四種規則，只有這一項在一個市場過關。σ 的資料錯誤防呆（10% 漲跌幅）不在登記裡 | 2027-10-21 上線一年回顧：台股席位實際占比與「同一批席位等權」反事實比較（年化、最深跌幅），結果交持有人決定是否退回等權（不呼叫 `update_vol_rebal`、`seat_weights` 全用 1/5 即回到 v5.7） | 新登記，非登記通過（破例）；第一次調整 2026-11-07（依 11-04 收盤） |

## 2026-10-23：台股核心席撤回每月依波動分配（v5.9，持有人決定）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **台股核心席 v5.9 撤回 v5.8 波動分配，恢復每檔等權**：每席基本占比回到 1/5，本月占比欄、調倉日寄信＋Discord、`vol_rebal` 狀態鍵一併拿掉，倉位倍數（綠 1.0／黃 1.0／橘 0.5／紅 0）不變，等於回到 v5.7 的席位大小（`scripts/build_seats_tw.py`、`docs/cockpit-tw/index.html`、daily-taipei-morning）。上一列（v5.8）保留作歷史紀錄，已被本列取代 | v5.9 (2026-10-23) | 持有人決定，不是檢定結論。過去一年回放（2025-10-22 空手到 2026-10-22，同樣 10 筆進出）：有波動分配 +29.6%、最大跌幅 −33.6%；等權 +39.8%、最大跌幅 −34.0%；0050 +74.0%。2010–2026 的 1,000 種子檢定（v7 `docs/SeatRebal_Results.md`）是波動分配年化少 1.4 點、Calmar 0.80→0.87。持有人看過這兩組數字後決定拿掉 | 無（退回為等權，回到 v5.7 規則）。v5.8 條件欄的 2027-10-21 一年回顧不再執行 | 持有人破例決定，非登記結論；v5.8 於 2026-10-23 撤回，上線不滿一個月，第一次調整日 2026-11-07 不會發生 |

## 2026-10-24：QGM 補入列改用 dd-screener 數值（資料口徑統一，持有人 10-24 拍板）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **QGM 補入列改用 dd-screener 數值（資料口徑統一，持有人 10-24 拍板）**：美股看板的 QGM 品質池補入列（`latest.json` 裡 `universe_source="qgm-us"`、`dd_status="none"`），在 dd-screener 有同一檔資料時，ROIC、自由現金流率、負債比、三年 EPS 成長、EPS 今／明／後年、預估本益比、PEG、上修、距歷史新高與 200 日線（`ma.*`、`timing.*`）、基本面欄（`fund`）、增量 ROIC、再投資率、隱含成長、營運槓桿一律取 dd-screener 的值，鍵名與讀法跟一般 DD 池列、largecap-koyfin 列相同。dd-screener 缺值才用 QGM 原值。規則與門檻都沒改（`scripts/engine/build_arena.py` `_overlay_latest_none()`） | 2026-10-24 | 這批列原本只帶 QGM 自己算的少數欄位，沒有距歷史新高，時機燈一律落「🟡 資料缺」半倉，被排進可買區；席位表 dd-screener 數字欄全空。修正後 29 檔 QGM 補入列只有 INCY 資格改變：用 dd-screener 的基期效應校正後三年成長 5.3%（門檻 15%），本益比是五年均值的 3.16 倍（估值閘上限 1.75 倍），出池。EXPE、DXCM 轉紅燈（距新高 −14.7%、−52.1%），VRTX 改「🟡 接近」（−6.1%）。核心席五檔都是 DD 池列，不受影響 | 無（資料修正，不是新規則） | 資料修正，持有人拍板，非登記結論 |

## 2026-10-30：美股看板空席依 PEG 由低到高補（v5.10，持有人裁量，檢定未過）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **美股看板（大型股，`scripts/engine/build_arena.py`）池排序由「財報後上修降冪」改「PEG 由低到高」**：新增 `grp.pool_sort_key_peg(peg, rev, implied_growth, ey)`，PEG 取列上的 `live_peg`（現價 ÷ 明年預估 EPS ÷ 三年成長）；PEG 有值且大於 0 的由小到大，缺值或 ≤0 排最後，PEG 同值（或都沒有）再依序比上修降冪、隱含成長降冪、盈餘殖利率降冪。核心席的補席順序用這個排序（現任抱著見下一節 v5.11），等待池、②可買、VCP 分組隨池序一起變成 PEG 低先；擠出前 5 的下席理由文字同步改成「PEG 排名第 n」。財報後上修仍是資格否決條件（≤−5% 排除），只是不再決定名次。**不動**：中小型精選榜（`scripts/build_tenbagger.py`）、台股（`scripts/build_seats_tw.py`）、③b 太貴不入池的排序（`too_expensive_rows`，仍用 `pool_sort_key`）、M5 對照組頁（`_arena_body.html`，PREREG 凍結文字） | v5.10 (2026-10-30) | **持有人裁量，不是檢定通過。** 依據 v7-backtest `docs/SeatPEG_Results.md`（v7 b9885bc）：補席順序改 PEG 低先的事前登記檢驗，兩個母體都判「沒有證據」，整體沒過。美股大型股 5 席全期 Calmar 0.566，對 1,000 組隨機中位數 0.362，贏 999 組；但前半段（2019 年底以前）0.599 輸給隨機的 0.696。美股中小型 10 席 0.316 對 0.363，只贏 100 組。**與回測的差異**：網站用 `live_peg`（現價 ÷ 明年預估 EPS ÷ 三年成長），回測用 Koyfin 未來 12 個月本益比 ÷ 5 年成長，網站口徑沒測過，持有人知情。原本的第二個差異（網站核心席無狀態、現任會被擠出前 5）已由下一節 v5.11 的現任抱著消除，補席做法與回測一致，只剩 PEG 口徑不同 | **退回條件**：(a) v7-backtest `docs/ForwardGP_Prereg.md` 的 Koyfin 改寫檢查任何一次判定「Koyfin 會改寫舊的預估」→ 美股看板排序退回上修（`build_arena.py` 的 `_pool_key` 換回 `pool_sort_key`）。**複審條件**：(b) 上線後 13 週內，核心席平均每週換掉超過 1 席 → 提交持有人複審。已知弱點：前半段輸隨機、live_peg 口徑未測 | — |

## 2026-10-30：三套席位現任抱著到出場、空席才補（v5.11，持有人拍板）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **美股看板、美股中小型精選榜、台股三套核心席改「現任抱著」**：每次重選（週六 `--ledger`，或各套現行的重選時點），上期核心席先保留，只在①出池（資格不成立，含各套硬否決）②時機燈依各套現行規則轉紅時下席（美股看板沿用 `seat_tm` 大盤多頭留任紅燈規則，台股沿用現行 x1／e1 賣法，精選榜沿用現行）。**拿掉「被排名擠出前 5」這條下席路**，現任不因池內有更前名次而下席。空席才補：從池內亮燈、尚未在席的名字依池序補到滿，亮燈不足留空。排序：美股看板用 `grp.pool_sort_key_peg`，精選榜與台股維持上修。台股大盤空頭週不補新席（`bear_no_buy`）照舊；每日跑（`--daily`／`--lamp-only`）不變。實作：`build_arena.select_hold_roster()` 取代 `select_lit_roster_v52()`（美股看板、台股呼叫它；精選榜 `build_tenbagger.select_seats()` 本來就是現任抱著，未改）。M5 對照組頁維持原上修池序（`sat_seats_m5` 另用 `pool_sort_key` 算）、③b 太貴不入池排序不動 | v5.11 (2026-10-30) | 持有人 10-30 認為換手太頻繁：美股看板 2026-09-01～10-24 共 14 次更新換掉 29 個席次，10-09 整批 5 檔、10-17 清空、10-24 再換 5 檔。v7 所有席位回測都是「現任抱到出場、空席才補」，網站 v5.2 的每次重排沒有回測過。v7「價格與獲利誰先動」研究顯示股價跑在前之後多半是預估追上來（美股個股之後兩季預估平均 +5.6%），因排名擠掉漲多的現任跟這點相反。v7 SeatSwap 檢定「依漲幅汰弱換強」在台股與中小型都變差。這是持有人拍板，把網站做法改回與回測一致，沒有新增檢定 | **退回條件**：Koyfin 改寫檢查（v7-backtest `docs/ForwardGP_Prereg.md`）判定會改寫 → 美股看板排序退回上修（與 v5.10 同一條）。**複審條件**：上線後 13 週內，任一套核心席平均每週換掉超過 1 席 → 提交持有人複審 | — |

## 2026-10-30：財報後下修否決檢定（現行維持）

v7-backtest 事前登記檢定 `docs/RevVeto_Prereg.md`／`docs/RevVeto_Results.md`（v7 ce088e0、3ce560b）：在三套席位（美股大型股 5 席、美股中小型 10 席、台股 5 席，現任抱著、空席隨機補）比較有無「財報後 EPS 預估下修 ≤ −5% 出池」。三個母體都判「沒有證據」（不是「有害」），依登記寫死的處理，**否決規則現行維持**，持有人 10-30 確認照登記。方向偏向否決讓結果變差：1,000 組配對中有否決只贏 377（大型股）／44（中小型）／198（台股）；全期 Calmar 設計 (ii) 中位數 0.362→0.344、0.363→0.323、0.778→0.668。否決 16 年約觸發 16～24 次下席，觸發率 3～4% 的候選格，檢定力有限。同一份資料不要再用別的門檻重測這條否決；要重提須新登記並說明是第幾次檢驗。

## 2026-10-31：實單執行層減碼門檻 20pp → 10pp（2026-10-30 收盤那筆起適用、11-02 第一次下單，持有人裁量，檢定未過）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **實單執行層（美股、台股）自 2026-10-30 收盤那筆起（持有人 10-31 將生效日由 11-02 改為 10-30，照「當天收盤判斷、下一個交易日調整」的慣例）：目標比現持低 ≥ 10pp 就減碼，高 ≥ 20pp 才加碼；取整 10%、單腿上限 50pp、債金疊加不變**（`update_long_track_w52_adaptive.py` 的 `exec_down_band_for`／`EXEC_ASYM_DATE`，`band_exec_replay`、`next_exec`、email 的 `detect_changes` 共用；依紀錄的規則標籤與日期判斷，生效日前的紀錄照舊用 20pp 重放；cap15 對照線不變；NFCI 影子線照其登記「執行層照實單」一起改；TradingView 指標 `tools/tradingview/w52_adaptive_vt.pine` 同步） | 2026-11-02 | **持有人裁量，不是檢定通過。** 持有人 10-31 想調整 A2 門檻，選「只降低減碼門檻」。依據 v7 `docs/Exec_Asym_Down_Prereg.md`（登記 3b1735e、結果 db07caa）：快崩區間少跌通過（美股五個週錨在 2020 疫情、2025 關稅兩段都少跌 1.2～5.1 個百分點；台股三段都少跌），但年化少 0.7～0.9 個百分點（上限 0.3）、台股每年調整次數多 44%（上限 30%），整體沒過，持有人知情採用。採用前補做的對照：跟「現行規則、平均少抱同樣多股票」比，新規則在疫情、關稅兩段美股五個週錨與台股都跌得較少，年化美股中位數少 0.19、台股多 0.22 個百分點；美股 2018 年第四季慢跌較差 | **退回條件（持有人 2026-10-31 確認，數字照草案）**：上線滿一年（2027-11-02）回顧，以同一份實單紀錄改用 20pp 對稱門檻重放當對照：① 任一市場實單淨值落後對照超過 2 個百分點，且同期最大回撤沒有比對照小 → 退回 20pp；② 任一市場一年內調整次數比對照多 6 次以上（回測多 1.7／2.3 次）→ 退回 20pp。 | 尚未審計（2026-10 輪之後上線） |

加一提刪一：候刪審查對象為 2026-07-22 的「Calmar 上升不作績效宣稱、不得以此為由繼續加寬門檻」條款（防參數擇優滑坡）。審後保留：這次是收窄減碼門檻，理由是快崩時少跌，不是 Calmar；只測一組寫死的規則，照登記判定為沒過，持有人知情採用。

已知弱點：
- 回測只有一條歷史路徑（美股 2005 年起、台股 2014 年起），快崩區間只有三段。
- 減碼門檻變窄後，盤中資料造成的假訊號影響變大。台股收盤那一輪排程（07:00 UTC）常延遲到美股開盤後才跑，會用盤中價格寫美股當日紀錄（10-30 那筆在紐約 09:51 寫入），要等美股收盤那一輪才覆蓋。持有人 2026-10-31 決定修：`fetch_close` 的 `drop_unsettled_us_bar`，美股最新一根是紐約今天且紐約時間未到 16:30 就不採用（共用 `fetch_close` 的 NFCI 影子線一起生效）。

## 2026-11-08：台股指數 Supertrend 的 K 線改還原全息（持有人拍板）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-11 審計 |
|---|---|---|---|---|
| **台股指數部 0050、2330 的週線、月線 Supertrend 與下軌接回的週收盤 z，K 線由未調股息改成還原全息（高、低、收 × Adj Close／Close，`supertrend_core.tw_adjust`）。美股 QQQ、SMH、IEF、GLD 維持未調股息；個股席位本來就用還原權息，不動。** | 2026-11-08（11-06 收盤的水位兩種口徑相同，都是 0050、2330 水位 50） | 持有人 11-08 說明：所有系統的台股指數 Supertrend 用還原全息、美股不用。程式 11-04 上線時兩邊都用未調股息，線值跟持有人的說明不一致。 | 持有人決定，沒有檢定門檻。**退回條件（持有人 2026-11-10 確認）：不設績效退回，生效滿一年 2027-11-08 回顧時只記錄、不改。** | 11-05 v7 `results/supertrend_vs_live/adj_signal.json`（2006-09～2026-10-16，描述性）：未調股息 年化 15.17%、最大跌幅 −20.2%、Calmar 0.75；兩檔都還原 15.15%、−22.2%、0.68；水位不同的天數 0050 約 11%、2330 約 8%。報酬面一律含息，不受影響。 |

## 2026-11-06：指數部加「下軌接回」，週線空、月線多時週收盤跌破 20 週下軌 2.5σ，水位由 30 改 50（持有人拍板）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-11 審計 |
|---|---|---|---|---|
| **實單指數部四檔（QQQ、SMH、0050、2330）各自加一層「下軌接回」。z ＝（週收盤 − 20 週均線）÷ 20 週母體標準差，只用已收完的週 K，與 Supertrend 用同一份未調股息週 K。觸發：週收盤 z ≤ −2.5，且當週的趨勢水位剛好是 30（週線空、月線多）→ 水位改 50。結束，先到的為準：① 週收盤 z ≥ 0（回到 20 週均線），水位回到趨勢水位 30；② 趨勢水位離開 30（週線翻多 → 100，月線翻空 → 0）。不設時間上限，不設價格停損。結束後 z 要先回到 −1 以上，才能再觸發。** 水位只有 100／70／30／0 四種的描述，改為接回期間另有 50。占指數部淨值仍是水位 × 該檔權重（接回期間 QQQ 35%、SMH 15%、0050 與 2330 各 25%）。Supertrend 本身（0.7 週＋0.3 月、ATR 參數）、債金疊加（不適用接回）、權重、執行方式（訊號日收盤判定、下一個交易日一次調到目標）都不動。**生效：2026-11-06 收盤的訊號、2026-11-09 第一次下單**，之前的紀錄不改寫。程式在 `scripts/supertrend_core.py` 的 `takeback_table`／`takeback_asof`／`takeback_daily`，生效日常數 `BB_TAKEBACK_CUTOVER_DATE`（環境變數 `W52_BB_TAKEBACK_CUTOVER_DATE` 只供本機模擬）；每次從整段歷史重播，不存狀態。實單頁、提醒信、`supertrend_alert.py`、前瞻記分板、`build_horizon.py` 都呼叫同一組函式。首日：2026-11-06 週五收盤，0050 z −2.80、2330 z −3.20 同時觸發，兩檔水位都是 50（2330 同一週週線翻空，水位 100 → 50），台股指數部 50% | 2026-11-06 收盤的訊號（11-09 第一次下單） | 趨勢規則在急跌之後接回太慢，跌了才賣、漲回才買。持有人 11-06 要「減少指數在多頭時期快速下跌的影響」，不要債金，要跟股票相關的做法。依據 v7 `docs/BB_Extreme_Overlay_Results.md`「追加：接到 50」（commit fe66464，帳本 BB_EXTREME_OVERLAY-019～028）：美股代理 1995 年起 12 筆，合計占指數部 +15.8 個百分點，年化 14.33% → 14.86%，最大跌幅 −31.7% 不變；台股 2006 年起 10 筆，合計 +3.4 個百分點，年化 15.17% → 15.34% | **退回條件**：2027-11-06 回顧。上線後接回事件對指數部的合計影響是賠的，就拿掉；美股、台股分開看，各自判斷 | 尚未審計（2026-11 輪之後上線） |

加一提刪一：上軌減碼測過不成立，沒有上線，所以沒有要另外刪的既有規則。

已知弱點：
- 先看過「接到 70」的結果，才改成接到 50；2.5σ 的門檻和出場條件也是看過結果才定的。
- 美股真正獨立的只有 7 段。
- 台股 0050 合計大約是 0，10 筆裡 4 筆賠，賺的都來自 2330。
- 全部事件都在 2011 年以後，之前水位都是 0，被擋掉。
- 「反彈之後又跌一段、還抱著」的情況，歷史上沒出現過，量不到。

## 2026-11-08：台股不預設持有個股，資金全部照水位配 0050／2330（持有人拍板）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-11 審計 |
|---|---|---|---|---|
| **台股資金不再切 70／30：0050、2330 各占台股資金的一半 × 水位，沒投入的放現金。台股席位只當研究名單，不列動作、不算持股；台積電的持股只算 2330 那條腿。美股指數部 70%、個股 30% 不變。生效：2026-11-09 下單。** 訊號與水位規則不動。 | 2026-11-08 | 持有人：「台股我沒有預設要持有台股的個股 除了2330以外」。主控台原本把台股資金算成指數部 70%、個股 30%，還列出賣出五檔席位，跟實際持有方式不符。 | 持有人決定恢復預設持有台股個股時改回，不設績效退回。 | 沒有新回測。台股回測本來就把指數部當成全部資金，報告數字不變。 |

加一提刪一：本次沒有新增規則，被取代的是「兩市場指數部各占該市場資金 70%」裡台股的部分。

## 2026-11-05：美股指數部權重由 QQQ 50／SMH 50 改為 QQQ 70／SMH 30（持有人拍板）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-11 審計 |
|---|---|---|---|---|
| **美股指數部兩檔權重改為 QQQ 70%／SMH 30%；台股 0050／2330 各半不變。每檔占指數部淨值＝水位 × 該檔權重（QQQ 水位 100 → 占 70%、70 → 49%、30 → 21%；SMH 水位 100 → 30%、70 → 21%、30 → 9%）。生效：2026-11-04 收盤的訊號、2026-11-05 下單（持有人 11-05 拍板，當天生效；原寫 11-05 收盤起，同日改為提前一天，理由＝比例改變不需等新訊號）；之前照各半。** Supertrend 規則本身（0.7 週＋0.3 月、ATR 14／倍數 3、水位 100／70／30／0）、債金疊加（IEF／GLD 各最多 20%）、台股全部不動。生效日寫在 `scripts/supertrend_core.py` 的 `LEG_WEIGHTS_CUTOVER_DATE`，權重由 `leg_weights(資料日)` 給，實單頁、首頁曝險條、提醒信、顯示層 NAV 共用。切換當天提醒信要求持有人一次調到位：以 11-04 收盤水位（QQQ 100、SMH 30）算，QQQ 占指數部 50% → 70%、SMH 15% → 9%，美股指數部股票曝險 65% → 79%。舊 W52 對照線維持各半不改。前瞻記分板 Supertrend 版同步依資料日分段改權重（`scripts/build_live_scoreboard.py`，持有人 2026-11-05 同意）；舊規則階段凍結不變。 | 2026-11-05 | **持有人裁量，理由是降低單一循環曝險，不是績效。** SMH UCITS 明年度預估盈餘 55% 來自記憶體（美光、SK 海力士，權重 18%；etf-dash 2026-10-31 EPS、11-04 收盤），WSTS 2026-08-06 新聞稿：2026 上半年記憶體營收年增 305%、全年半導體推算 1.655 兆美元（+108%）。看穿後美股指數部半導體 66% → 52%、記憶體曝險 9 → 5.4 個百分點。證據：v7 `src/supertrend_vs_live/proxy_ext_test.py`（e850d53）用 ^SOX／^NDX／^GSPC 代理把同一套規則延伸到 1995-01～2026-10，QQQ70／SMH30 年化 14.33% 對現行 14.85%，差 0.5 點、21 日區塊拔靴 90% 區間 [−0.47, +1.56] 跨 0；最大跌幅 −31.7% 對 −36.2%；2000-03 起水下 7.3 年對 10 年；2000-03 起五年年化 −0.92% 對 −1.79%。規則側三個回補改法（v7 `docs/ST_Reentry_Prereg.md`，`reentry_variants_test.py` 4c9f17b）四條事前判準都沒過，所以改權重不改規則。加 SPY 的版本（QQQ40／SPY40／SMH20）31 年每年少 3.1 點、區間 [1.04, 5.42] 不跨 0，排除。**已知代價**：半導體領先的年份少拿，2020–2026 代理年化 20.7% 對 23.8%、2010–2019 8.3% 對 9.0%。 | **退回條件（持有人 2026-11-05 確認）：**不設績效退回；結構退回＝SMH 盈餘中記憶體占比回到 30% 以下、且五大雲端資本支出占營運現金流回到 70% 以下，兩者同時成立才重談 50／50。2027-11-05 一年回顧只記錄不改。 | 代理回測沒有股息、^SOX 成分與 SMH 不同（2005 起單檔年化差 2.1 點），判讀用改善幅度不用絕對值。持有人事前講好的三條標準（1995–2004 最大跌幅 −25% 內、2000-03 起五年年化非負、水下 ≤ 4 年）現行三條全沒過，70／30 也沒全過（−31.7%、−0.92%、7.3 年）；2000 年 3～4 月的急跌是週線規則反應速度的問題，權重與回補邏輯都碰不到。 |

加一提刪一：本次改的是權重常數，沒有新增規則；被取代的是 2026-11-04 條目裡「兩檔各占各市場指數部的一半、水位 ÷ 2」的描述（台股仍適用，美股改為水位 × 權重）。

## 2026-11-04：實單指數部四檔由 W52 × 自適應波動率改為 Supertrend 週線＋月線（持有人拍板）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **實單指數部四檔（QQQ、SMH、0050、2330）改為 Supertrend：每檔水位 ＝ 0.7 × 週線 ＋ 0.3 × 月線，只做多，水位 100／70／30／0%；不借錢、無 A2 執行層，訊號日收盤判定、下一個交易日一次調到目標水位。** 演算法為 TradingView `ta.supertrend`（ATR 用 RMA、價格 hl2），用未調股息的 OHLC；美股 ATR 14／倍數 3，台股 ATR 14／倍數 2。週線 W-FRI、月線取日曆月底，K 棒要等該週期最後一個交易日的收盤定案才算數（與 `supertrend_alert.is_complete` 同一邏輯）。**生效：2026-11-04 收盤的訊號、2026-11-05 下單**；11-03 收盤（含）以前仍照舊規則。生效日寫在 `scripts/supertrend_core.py` 的 `ST_CUTOVER_DATE`（環境變數 `W52_ST_CUTOVER_DATE` 可覆寫，只供模擬）。切換當天提醒信要求持有人把每檔從現持水位一次調到 Supertrend 水位。**債金疊加（美股 IEF／GLD 各最多 20%）同日也改 Supertrend（持有人 2026-11-04 看過比較後決定）**：IEF、GLD 各自 0.7 週線＋0.3 月線，ATR 14／倍數 3、未調股息 OHLC，水位 20／14／6／0%（占指數部），生效日同上，之前照週線三條件；換倉方式不變（多→賣 XNAS 換 CBU0／IGLN、另一帳戶加等量 MNQ，少→反向），只是每次的量變成水位差。程式開關 `DEFENSIVE_RULE = "supertrend" \| "three_condition"`（預設前者，改回後者即退回三條件）。依據：美股整體回測，債金三條件版 Calmar 0.80、債金 Supertrend 版 0.74（2026-11-04 用最新資料重算；比較頁同一組合寫 0.78，是較早資料日的結果），年化少約 0.5 個百分點（14.7%，最大跌幅 −19.9%），債金每年變動約 15 次降到約 4 次。舊規則（W52 × 自適應 × A2）降為對照線 `/long-track-w52-adaptive/w52.html`，每日更新、不寄信，首頁實單頁連結；記分板舊規則階段仍凍結在 2026-10-16，不另計 Supertrend 階段。`scripts/supertrend_alert.py` 的提醒參數同步改為 SMH.L／SMH／QQQ 14／3、0050／2330 14／2，首次執行只重建狀態檔、不補寄。 | 2026-11-04 | **持有人裁量，依據是回測頁而不是檢定通過。** 頁面 `/backtest/supertrend_vs_live/`：美股 2005-01 至 2026-10，Supertrend 年化 15.2%、最大回撤 −19.9%、Calmar 0.78、每年 3.1 次交易，對照實單規則 14.1%、−18.5%、0.76、7.7 次；台股 2006-09 起 15.2%、−20.2%、0.75、5.5 次，對照實單 12.9%、−30.6%、0.42、8.1 次（台股 2010 年起 Calmar 0.76 對 0.83，優勢集中在 2008 前後）。兩個市場的 bootstrap 90% 區間都跨 0，差距不能說顯著。33 檔跨市場補測（`docs/Supertrend_Cross_Market_Results.md`）：Calmar 贏實單規則的有 14／33，比值中位數 0.88，最大回撤中位數深 1.5 個百分點，每年交易次數中位數 1.9 對 4.4，亦即優勢主要是換手少，不是報酬高。**參數（美 14／3、台 14／2）是看過鄰近參數表後挑的，不是事前凍結**；債金疊加另依持有人 11-04 看過的比較改 Supertrend（見規則欄）；債金只在美股測過、2005–2026 債金順風、升息期（2022–23）沒保護，改 Supertrend 也沒有補上這一點；債金改 Supertrend 的已知弱點是 2022 年債市、2013 年黃金出場比三條件慢 | **退回條件（持有人 2026-11-10 確認，含債金改動）：不設績效退回，生效滿一年 2027-11-04 回顧時只記錄、不改。** 持有人裁量，不是績效判斷；原寫「待持有人訂」。 | 尚未審計（2026-10 輪之後上線） |

加一提刪一：本次沒有新增需要另外刪的規則；被取代的是 2026-10-19 的 W52 × 自適應波動率、2026-10-31 的減碼門檻 10pp（A2 執行層）兩條，兩條都保留在 W52 對照線中原樣運作，生效日前的實單紀錄不改寫。

已知弱點：
- 台股優勢只在 2010 年以前；2010 年起 Calmar 落後（0.76 對 0.83）。
- 33 檔跨市場補測沒有贏一半，優勢集中在換手少。
- 週線月線 K 棒要等最後一個交易日收盤定案，月線一次翻轉會讓水位在一天內差 30%。
- 實單 SMH 是倫敦的愛爾蘭 UCITS 版（IE00BMC38736），回測與本次訊號用美股 SMH，兩者價差、匯率與交易日不同；是否改用 SMH.L 的訊號待持有人決定。

## 2026-10-31：Koyfin 品質欄空白沿用前值、修正 yfinance 營業利益取錯列（資料修正，持有人拍板）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **① 品質來源順序改為 Koyfin 今天 → Koyfin 前值（10 個日曆天內）→ QGM → yfinance**（`scripts/load_eps_estimates_xlsx.py` 的 `KoyfinCarry`、`resolve_koyfin_roic_fcf`，`scripts/build_dd_screener.py` 接線）：今天的 Koyfin 那列存在、但 ROIC 或 FCF margin 空白時，兩欄各自往回找同一族（同一個 universe 的檔名前綴，不含 `*_supplement_*`）較早的 xlsx，取最近一份有值的；來源仍標 `koyfin-xlsx`，另寫 `quality_koyfin_carried`（沿用的欄位）與 `quality_koyfin_carried_stamp`（前值快照日，兩欄不同天取較舊）。今天整列不存在的 ticker 不沿用。篩選表 ROIC／FCF 格沿用時加星號與 hover「Koyfin 前值 MM-DD」。**② `fundamentals_us._row` 改成先找完全同名的列，找不到才用包含比對**：舊寫法找「Operating Income」時，會先碰到排在前面的「Other Non Operating Income Expenses」（小寫後也含這串字），把營業外收支當成營業利益 | 2026-10-31 | LLY 在 10-29／30 公布財報，10-31 的 Koyfin xlsx 裡 LLY 的 ROIC 與 FCF margin 暫時空白，退到 QGM（名單當天週更把 LLY 拿掉）再退到 yfinance。本站 `_row` 取錯列，把 LLY 2025 年的營業外收支 −5.71 億當成營業利益（同表稅前淨利 257 億），ROIC 被算成 −0.66%，品質閘不過，LLY 在 10-31 週更被誤下席，空席補 UTHR。改後 LLY 的 Koyfin 前值是 ROIC 40.06、FCF margin 22.83（10-30 快照）。同一個取錯列的問題也讓 MRK（0.7%，實際營業利益 221 億）、緯穎、健鼎等走 yfinance 的列 ROIC 接近 0 | 若沿用的前值造成另一種誤判（例如公司財報後 ROIC 真的明顯下滑，前值卻讓它多留一天品質閘通過），就取消沿用、改回「Koyfin 空白即退 QGM／yfinance」 | 未跑回測，屬資料錯誤修正，不改任何門檻。盤點 10-31 當天 Koyfin 空白的列：沿用後品質閘翻轉的有 LLY（不過→過）與 MRK（不過→過，yfinance 把 ROIC 算成 0.7，Koyfin 前值 21.69）；MRK 不在 10-31 美股看板名單內。10-31 席位已更正：dd-screener 的 LLY 列改為 Koyfin 前值（ROIC 40.06、FCF 22.83，10-30 快照），品質閘過、耐久過，漏斗 v2 名次與全表百分位一併重算；美股看板核心席回到 MSFT、LLY、SBUX、PLTR、MA，UTHR 不補入、留在等待池可買名單；arena-ledger 10-31 那筆沒有核心異動並加 correction 欄位，roster_notify_state 的美股席位與排隊同步改好，下次排程不會再發「LLY 進、UTHR 出」。沿用前值同時讓 MRK 的品質閘由不過變過（MRK 的 DD 裁決是迴避，不進美股看板，不影響席位）。其他 15 檔 FCF 沿用前值的列要等下一次 dd-screener 重建才會更新 |

## 2026-11-05：估值閘轉紅的現任持股續抱、不加碼，不再當成出池賣掉（持有人拍板，沒有回測）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-11 審計 |
|---|---|---|---|---|
| **還沒切換 Supertrend 的現任持股，只有估值閘不過、其他資格全過時，繼續坐席，只是不加碼。** 「其他資格全過」＝`grp.grp_score` 的 `pass_ex_valuation`（含品質閘）為真、估值閘紅燈、市值帶 `cap_ok` 過關。倉位取「照現行燈號規則算出的倉位」與「估值轉紅前最後一次週六記帳的倉位」兩者較小的，狀態檔記錄（美股 `docs/engine/seat_valhold_state.json`、台股 `docs/cockpit-tw/data/seat_valhold_state_tw.json`，實際新規則線、舊規則對照線、假設線各一份；生效週若已是估值紅則無紀錄，當週倉位當上限並標 fallback）。空席補人不變：非現任仍要 `pass` 全過才入池，估值紅的名字只列在 ③b。燈號規則不動：大盤空頭紅燈照樣倉位降到 0、週六下席；大盤多頭紅燈續抱的例外照舊。已切換 Supertrend 的持股不受影響（出池本來就只看基本面、倉位滿倉）。三條線同一套（美股看板與台股席位的實際新規則線、`roster_legacy` 舊規則對照線、`hypo_step` 假設線），三條線的比較才不會因這次改動失真；精選榜（`build_tenbagger.py`）不動。席位名單上標「估值偏貴・不加碼」。**同時修兩個實作漏接（非規則變更）**：`build_arena.py` 事後把 `grp.pass` 改成 False 的兩處（yfinance 30 天下修 ≤ −10% 的保守否決、`apply_cap` 市值不足）沒有同步改 `pass_ex_valuation`，使 ③b 誤列市值不足的名字（例如 OSCR）、也會讓這些名字被當成「只差估值」續抱；yfinance 保守否決也沒有改 `fundamental_pass`，使已切換持股漏接持有人定義的『上修否決』。現在兩處都一起改。實作 `scripts/engine/seat_valhold.py`（選席前把這類現任補回池尾，選席函式本身不改），生效日常數 `seat_valhold.CUTOVER_DATE`（2026-11-07 週六席位排程起，與折衷組同一天；生效日前逐位不變；本機模擬用環境變數 `SEAT_VALHOLD_CUTOVER_DATE`）。 | 2026-11-05 | 09-18 帳本（③b 太貴不入池列）與 `hard_veto_v5()` 的原意是「估值紅＝不加碼，不是賣」，頁面 ③b 區也這樣寫。但 v5.11（2026-10-30）起席位改週頻、現任抱著，池＝`pass` 為真，而 `pass` 含估值閘，估值一轉紅現任就在週六被當成「出池」賣掉，實作與原意不一致。持有人 2026-11-05 拍板改回原意。 | **持有人拍板，沒有回測**：估值閘沒有歷史資料，前面 17 組席位回測（含 Supertrend 比較）都沒有估值閘，所以這條規則的報酬影響沒有量過，也不是檢定通過。**退回條件（持有人 2026-11-10 確認）：不設績效退回，生效（2026-11-07 週六席位排程）滿一年 2027-11-07 回顧時只記錄、不改；2027-03 估值閘兩季回顧時一起看。** | 尚未審計（2026-11 輪之後上線） |

加一提刪一：本條補上 09-18「③b 太貴不入池」列的原意（估值紅＝不加碼，不是賣），被取代的是 v5.11 週頻實作下「估值紅現任＝出池、週六賣出」的非預期後果；不新增進場或選股條件。

## 2026-11-05：美股看板與台股席位出場規則改為「盤整突破或停損線高過買進價就切換 Supertrend，之後只在週線 Supertrend 翻空或出池才賣」

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-11 審計 |
|---|---|---|---|---|
| **美股看板、台股席位的在席持股，每週五收盤用還原權息週線判定一次，任一成立就永久切換成 Supertrend 出場：(a) 盤整突破＝這週收盤高於之前所有週收盤，且離上一次創還原新高至少 8 週；(b) 這檔週線 Supertrend（ATR 14、倍數 3，兩市場同）為多方，且停損線高過買進價。切換後只有「週線 Supertrend 翻空」或「出池」才賣；跌 10% 紅燈、跌破 200 日線、台股看大盤切換出場、美股看板大盤多頭續抱例外，一律不看；倉位固定滿倉。沒切換的持股照原規則與時機燈倉位。** 進場、補席、排隊順序、時機燈倉位、估值閘、資格關卡、台股大盤空頭不補新席、美股看板空席 PEG 低先補全部不動；美股精選榜（中小型）不動。已切換者的「出池」＝`grp.grp_score` 的 `fundamental_pass`（成長閘、品質閘、上修否決含 yfinance 30 天下修 ≤−10%、體質拒絕、衰退 ⛔、180 天內 DD 迴避）；沒切換者的出池仍是網站現行全部資格判定（`pass`）。**生效：2026-11-06（週五）收盤的週訊號，由 2026-11-07（週六）席位排程判定**；現任持股用帳本快照日當買進日、當日還原收盤當買進價回推切換狀態。實作 `scripts/engine/seat_st.py`（生效日 `CUTOVER_DATE`，環境變數 `SEAT_ST_CUTOVER_DATE` 只供模擬），狀態檔 `docs/engine/seat_st_state.json`、`docs/cockpit-tw/data/seat_st_state_tw.json`。舊規則另算在席名單，只寫進 `arena.json`／`seats_tw.json` 的 `legacy_rule`，網頁收合區塊顯示，不寄信。 | 2026-11-05 | **持有人裁量，理由是「跟實際做法一致」（實單改 Supertrend 後，席位的出場邏輯想跟實單同一套），不是績效通過。** 依據 v7 `docs/SeatSupertrendCompare_Prereg.md` 第七～十一節與比較頁 `/backtest/seat_supertrend/`：這一組（第十一節）美股看板 Calmar 0.38 對現行 0.36、台股席位 0.78 對 0.78，兩者打平，沒有改善。**試驗次數 17 組，全部看過前面結果才加下一組，參數（8 週、ATR 14／倍數 3）沿用前面各組，這組是 17 組裡持有人挑的一組，沒有事前判準。** 其中第九節組（切換後完全不看出池）比現行差，才分出第十一節的折衷。 | **退回條件（持有人 2026-11-05 確認）：2027-11-06 回顧一次，若折衷組實際名單的報酬落後舊規則對照線、而且最大跌幅比對照線深（兩者同時成立），就改回舊規則；不同時成立就維持。中途不因落後而改。美股看板、台股席位各自判斷。** 記帳：`scripts/engine/seat_st.py` 的 `update_nav`，每週六 `--ledger` 跑次追加新規則名單與舊規則對照名單的週淨值（每個席位占 1/5 資金、空席是現金、已切換者滿倉、其餘照時機燈倉位；舊規則照現行倉位；上次與這次週五還原收盤），存 `docs/engine/seat_st_nav.json`、`docs/cockpit-tw/data/seat_st_nav_tw.json`，從 2026-11-07 起累積，網頁對照區塊顯示累計報酬與最大跌幅。 | 尚未審計（2026-11 輪之後上線） |

已知差異與弱點：
- 已切換持股的「出池」只看基本面（持有人 2026-11-05 拍板）：成長閘、品質閘（美股 ROIC≥15 且 FCF>0；台股營業現金流版）、上修否決（上修 ≤−5%）、體質拒絕、衰退訊號 ⛔、180 天內 DD 迴避，以及市場／代號限制；不看站上 52 週線、估值閘、20B 市值帶、融券 >10%。由 `grp.grp_score` 新增的分項欄位 `fundamental_pass` 給（`pass` 行為不變）。沒切換的持股照網站現行全部出池條件。回測的出池只含品質閘與成長閘，實盤多看上修否決、體質、衰退、DD 迴避，所以實盤會比回測多賣一些。
- 回測買進價用買進日開盤價；實盤現任沒有紀錄買進價，用帳本快照日（週六）前最後一個交易日的還原收盤。
- Supertrend 用 Yahoo 還原權息日線的週 K（回測面板同口徑），不是實單用的未調股息 OHLC；買進價與停損線同一價格尺度。
- 被 Supertrend 翻空賣掉的持股，同一週不從池補回；下一週起若仍符合進場條件可再入席（回測沒有禁止回補）。

## 2026-11-10：台股指數部改為 00631L 20%、0050 40%、2330 40%（持有人拍板，2026-11-10 收盤的訊號起；原訂 2026-11-13，持有人同日提前）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-11 審計 |
|---|---|---|---|---|
| **台股指數部加 00631L（元大台灣50正2）占 20%，0050、2330 由各 50% 改各 40%。00631L 只看 0050 的週線 Supertrend（14／2、還原全息）：週線多水位 100、週線空水位 0，不看月線；週線空時週收盤 z ≤ −2.5（20 週均線、母體標準差）水位改 30（占指數部 6%），週收盤 z ≥ 0 或週線翻多就結束，z > −1 才能再觸發，不設時間上限與價格停損。** 0050、2330 的訊號規則不動，美股不動。程式 `scripts/supertrend_core.py` 的 `l2_table`、`TW_L2_CUTOVER_DATE`，全史重播、不存狀態。資料日 2026-11-10（週二）收盤的訊號起，2026-11-11 第一次下單（原訂 11-13 收盤、11-16 下單，持有人同日提前）。 | 2026-11-10 | 持有人要多拿台股曝險。回測（v7 `src/l2_vs_981a/sleeve_20_40_40.py`，帳本 TW-SLEEVE-L2-20-40-40）2014-10-31 起年化 20.9%、最大回撤 −21.7%、夏普 1.05，現行 18.8%、−22.3%、1.04；2007 起 15.7%、−23.2%、0.86，現行 14.4%、−22.3%、0.86。 | 2027-11-10 回顧，報酬落後現行配置且最大回撤更深，就退回 0050、2330 各半。正二滾動 12 個月落後 2 倍含息加權超過 12.5%、到回顧日還沒改善，也退回。 | 新規則 |

已知弱點：
- 多賺來自多曝險。平均曝險 92% 對 77%，最高 123% 對 101%，夏普沒有變好。
- 規則是看過結果才定的，帳本 16 組試驗、DSR 0.999 偏樂觀，不是事前登記。接回看不看月線也是看過結果才定：加月線條件的版本會在月線翻空時提早結束，五次實際接回全被提早結束，所以不加。
- 2014-10-31 之前的正二是假設序列（2 倍指數扣費用），2007 起的數字含這段。
- 打平點約每年再多落後 11.9 個百分點；近 12 個月已落後 2 倍含息加權 12.6%，上線當下離退回條件很近。
- 「不借錢」現在只指沒有融資。台股持有 00631L 時股票曝險可到 120%，首頁與曝險欄位把 00631L 按 2 倍計算。

加一提刪一：本條新增一條持有規則，提審 2026-11-06「下軌接回」的 0050 那一腿。依據是該條回測 0050 貢獻約 0，而這次正二又用同一個觸發條件多加一層 0050 的接回曝險。只提審，不改規則。

## 2026-11-10：cap 1.5 對照線停止更新；W52 對照線因 NFCI 前瞻測試照跑（持有人拍板停兩條，W52 待持有人再確認）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-11 審計 |
|---|---|---|---|---|
| **cap 1.5 對照線（`update_long_track_w52_adaptive.py --profile cap15`，輸出 `cap15.html`／`cap15_state.json`）2026-11-10 起停止每日更新。** 實單 workflow 拿掉這一步與這兩個檔的提交；頁面留最後一版數字，頁首加「2026-11-10 起停止更新」橫幅（`scripts/archive_banner.py` 的 `CONTROL_STOP`；主程式 `--profile cap15` 手動重產時也會帶上）。腳本與 profile 分支都留著，要恢復把 workflow 那一步加回即可。**W52 對照線（`--profile w52`，`w52.html`／`w52_state.json`）持有人原本也要停，但 NFCI 前瞻影子線（2026-10-18 事前登記，2029-10-19 起判）每天讀 `w52_state.json` 的目標水位（`scripts/update_nfci_forward.py` 的 `LIVE_STATE`），實單 workflow 每次也會觸發它；停了登記中的測試會斷資料，所以先照跑，等持有人決定 NFCI 改讀什麼或一起停。** 以後要比較 Supertrend 和舊規則，用重跑的回測（例如 `/backtest/supertrend_vs_live/`），不看對照線的每日數字。 | 2026-11-10 | 持有人 2026-11-10 拍板：兩條對照線不寄信、不影響下單，每天重算只多花執行時間。 | 不適用（停更，不是新規則）。 | 停之前查過誰讀這兩條線的每日數字：①退回條件與回顧：2026-10-19 條目的退回①比的是 cap15 對照線，但那條規則 2026-11-04 已被 Supertrend 取代，現行規則的退回條件都不讀 cap15；②前瞻記分板 `build_live_scoreboard.py` 預設只讀 `state.json`（`--w52` 是手動凍結重建）；③讀 `cap15_state.json` 的只剩 c1／noma／tw_semivol 三支已歸檔、不在 CI 的腳本；④NFCI 前瞻影子線讀 `w52_state.json`，所以 W52 不停。2026-10-19 條目說 cap15 線滿 120 個交易日沒有回答過任何決策問題就從主程式移除，本次只停更、不刪程式。 |

加一提刪一：本條沒有新增規則，停掉的是 2026-10-19 起每日更新的 cap 1.5 對照線。主程式裡因此沒有排程呼叫的程式（`--profile cap15` 分支、`seed_cap15_state` 等）照規定不刪，留給之後清理。

## 2026-11-19：台股指數部的台積電集中度是刻意押注，權重與擇時規則都維持現行（持有人拍板）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-11 審計 |
|---|---|---|---|---|
| **台股指數部維持 00631L 20%、0050 40%、2330 40%，Supertrend 水位規則不動（同日另拿掉台股下軌接回，見下一條）。滿水位時台股資金大約 87% 的曝險在台積電，這是刻意押注，不是沒注意到。** 87% 是估計：0050 裡台積電約 61%、加權指數約 45～51%（2026 年日報酬回歸估的，還沒用投信與證交所公告核對）；正二約 115%（11-17 投信公告台積電股票 39.95%、台指期 155.91%，台指期按加權裡約 48% 算）。同日一併決定：台股擇時不採用 Supertrend 與三檔輪動半倉版的融合（三種融合都測過）；正二不改用小台或微台（持有人不想每月換月）；不用 0056 降台積電。 | 2026-11-19（不改任何程式與水位） | Fable 設計備忘（v7 `docs/TW_Sleeve_Redesign_Fable.md`）指出這個集中度從沒當成一個決定談過。持有人不要 0056，選測「把單獨那 40% 台積電移到 0050」（v7 `docs/TW_TSMC_Weight_Prereg.md`，帳本 TW-SLEEVE-L2-20-40-40 累計 42 組，資料到 2026-11-18）：移一半（正二 20／0050 60／台積電 20）2014 起年化 19.0%、最大跌幅 −21.5%，2007 起 14.3%、−24.0%；全部移（正二 20／0050 80）17.2%、−21.5%，12.9%、−26.9%；現行 20.9%、−21.7%，15.7%、−23.2%。每年少賺 1.4～3.7 個百分點，跌幅沒有變淺，台積電曝險只降到約 79%／71%。歷史上台積電沒有單獨出事過，回測看不到要防的風險，只看得到代價 | 待持有人訂 | 尚未審計（2026-11 輪之後） |

加一提刪一：本條沒有新增或刪除規則，只把既有配置的集中度寫成明文。

已知弱點：
- 0050 與加權指數的台積電權重是估計值，官方數字若明顯較低，87% 要重算。
- 不含台積電的台股跟 SMH 的月相關 0.72～0.74，不比台積電低。所以就算降台積電，也只降低台積電單獨出事的風險，AI 循環的風險降不了。

## 2026-11-19：台股指數部拿掉下軌接回（0050、2330、00631L），美股照舊（持有人拍板）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-11 審計 |
|---|---|---|---|---|
| **台股指數部三檔都不再做下軌接回：0050、2330 的水位回到 Supertrend 趨勢水位（100／70／30／0），00631L 回到週線水位（週線多 100、空 0）。美股 QQQ、SMH 的接回照 2026-11-06 條不動。** 首日：2026-11-19 收盤 0050、2330 都是週線空、月線多（趨勢水位 30），接回中的 50 降回 30；00631L 週線空，30 降到 0；台股指數部投入由 46% 降到 24%。程式在 `knowledge/live_rules.toml` 的 change `tw-no-takeback`，`supertrend_core.TW_TAKEBACK_END_DATE`（環境變數 `W52_TW_TAKEBACK_END_DATE` 只供本機模擬）；之前的紀錄不改寫。 | 2026-11-19 收盤的訊號（11-20 第一次下單） | 2026-11-06 觸發的接回加碼後（0050、2330 11-09 加到 50，00631L 11-11 買進 30），台股 11-11 反彈後又跌回來，到 11-18～19 接回多買的部分約虧台股指數部 1.8%（00631L 那筆約 −17%）。持有人問「那不要接回呢」，看完回測選三檔都不接回。依據 v7 `docs/TW_Sleeve_No_Takeback_Prereg.md`（帳本 TW-SLEEVE-L2-20-40-40，這一題累計 56 組；資料到 2026-11-18）：現行 2014 年起年化 20.9%、最大跌幅 −21.7%，2007 年起 15.7%、−23.2%；三檔都不接回 20.3%、−21.7%，15.6%、−21.7%。接回整體每年只多 0.1～0.6 個百分點；正二的接回不看月線，2008-07 那次一路抱到 2009-03（−64%，2014 年以前的正二是模擬的），讓 2007 年起的最大跌幅深 1.5 個百分點。持有人知情：決定是在這次接回進行中、虧錢時做的，拿掉等於在 11-20 實現這次接回的虧損；歷史上接回結束時多半是賺的（0050、2330 10 次有 7 次，正二 8 次有 6 次，樣本內）。 | **退回條件待持有人訂。** 原 2026-11-06 條台股部分的退回條件（上線後接回事件合計賠就拿掉）由本條提前執行。 | 尚未審計（2026-11 輪之後上線） |

加一提刪一：本條刪一條規則（台股的下軌接回），沒有新增。

已知弱點：
- 依據是同一段歷史、全部樣本內，每年 0.1～0.6 個百分點的差距在雜訊範圍內。這是把規則變簡單的決定，不是證明接回沒用。
- 再出現 2020-03、2025-04 那種急跌後 V 型反彈，台股會比有接回時少賺；0050、2330 的接回 2006 年起合計多 3.4 個百分點，大多來自 2330。
- 美股照舊接回，美台兩邊的規則不再一致。

## 2026-11-19：美股指數部也拿掉下軌接回（QQQ、SMH），下軌接回整條退役（持有人拍板）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-11 審計 |
|---|---|---|---|---|
| **美股 QQQ、SMH 也不再做下軌接回，水位回到 Supertrend 趨勢水位（100／70／30／0）。加上同日台股那條，2026-11-06 上線的下軌接回整條退役，美台四檔與 00631L 都只看趨勢水位。** 首日：2026-11-19 收盤 QQQ、SMH 都是週線空、月線多（趨勢水位 30），接回中的 50 降回 30；美股指數部投入由 50% 降到 30%（QQQ 占 35%→21%、SMH 15%→9%），債金不變。程式在 `knowledge/live_rules.toml` 的 change `us-no-takeback`；之前的紀錄不改寫。 | 2026-11-19 收盤的訊號（11-20 美股盤中第一次下單） | 同日先拿掉台股接回、美股照舊；持有人隨後問「美股不是也不接回嗎」，看完美股接回的資料後選美股也拿掉。資料（v7 實單回測報告，現行規則套回 2002-01-02～2026-11-18）：有接回年化 12.12%、最大回撤 −20.4%（2018 年）；沒有接回 11.53%、−18.4%。已結束的 13 次接回賺 12 次，唯一賠的是 QQQ 2018-11（−4.6%），每年多 0.59 個百分點，代價是最大回撤深 2 個百分點。2026-11-06 那次接回到 11-18 QQQ −3.4%、SMH −6.1%。原上線依據 v7 `docs/BB_Extreme_Overlay_Results.md`（美股代理 1995 起 12 筆合計占指數部 ＋15.8 個百分點、最大跌幅不變）。持有人知情：Claude 建議美股留著（紀錄比台股好、又是在接回虧錢時做決定），持有人選美台一致、都不接回。 | **退回條件待持有人訂。** 2026-11-06 條的退回條件（2027-11-06 回顧、上線後接回事件合計賠就拿掉）由本條與前一條提前執行，該條整條退役。 | 尚未審計（2026-11 輪之後上線） |

加一提刪一：本條刪一條規則（美股的下軌接回），沒有新增。

已知弱點：
- 美股接回的歷史紀錄是正的（13 次賺 12 次、每年多 0.59 個百分點），拿掉是為了規則簡單、美台一致，不是因為證據說接回沒用。
- 決定是在這次接回進行中、虧錢時做的，拿掉等於在 11-20 實現這次接回的虧損。
- 再出現 2020-03、2025-04 那種急跌後 V 型反彈，美股會比有接回時少賺；2018 年那種接回後續跌，則會少跌。

## 2026-11-22：美股看板席位改跟 QQQ 比，輸了而且跌更深就併回指數部；大跌領導股另外記錄（持有人拍板）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-11 審計 |
|---|---|---|---|---|
| **美股看板席位系統名單的每週淨值（`docs/engine/seat_st_nav.json` 的 new 線，空席與沒投入的部分算現金）加一條 QQQ 對照線（還原收盤、買進持有，起點 2026-11-06 收盤）。2027-11-06 回顧時，若看板席位累計報酬低於 QQQ、而且最大跌幅比 QQQ 深，美股個股部位（美股資金的 30%）併回指數部。** 只比系統名單，不記持有人實際成交（持有人選的）。折衷組對舊規則對照線的退回條件照舊，兩條各自判。大跌領導股不適用這條：每次照當下做法觸發（10% 以上修正後 QQQ 週線翻多），存下前 10 名單與當天可買股票，12 個月後記前 10 等權報酬、QQQ、可買股票平均，不設併回或收掉條件（v7 `src/drawdown_leaders/live_track.py`）。 | 2026-11-22 | 持有人問怎麼選股最合理，Fable 診斷（v7 `research/stock_selection_fable_20261122.md`）：設計時沒用過的資料上，沒有一條選股規則贏過只持有指數；美股大型股席位回測年化 12.1%、最大跌幅 −39.5%，同期 QQQ 18.7%、−35.1%（v7 `docs/SeatFullGrid_Results.md`）。大跌領導股排名版前 10 在定名單之後才測的另外 10 次修正，全部贏可買股票平均，平均多 20.5 個百分點，拿掉每次最好一檔還多 8.9（v7 `docs/DrawdownLeaders_Corrections_Results.md` 第五節），所以兩樣分開處理。 | 本條本身是回顧條件，2027-11-06 判一次。大跌領導股的紀錄只描述。 |

加一提刪一：本條沒有新增選股或擇時規則，只加回顧條件與紀錄。

已知弱點：
- 看板席位淨值含空席與時機燈的現金，多頭時報酬本來就會落後全額持有的 QQQ，跌幅也會比較淺。所以要報酬輸、跌幅又更深，兩個都成立才併回。
- 只比系統名單，量不到持有人自己再研究一次才買那一關；實際持股可能跟名單不同。
- 一年只有約 52 個週資料點，結果受這一年行情影響很大。
- 大跌領導股平均一年不到一次觸發，到 2027-11-06 可能一筆都還沒滿 12 個月。

## 2026-12-04：dd-screener 主母體加手動名單，第一檔 OKTA（持有人拍板）

| 規則 | 生日 | 觸發事故（WHY） | Kill condition（出現即刪/降級） | 2026-10 審計 |
|---|---|---|---|---|
| **主母體第四來源：手動名單 `knowledge/dd_screener_manual.json`。** 持有人指定、但沒有完整 DD、也不在品質池與 Koyfin 大市值篩選裡的股票，照大市值列的格式加進母體（`universe_source="manual"`，只加不重複）；席位引擎 `build_arena.py` 比照大市值列放行，所以會跑資格、排序與時機燈。Koyfin 表裡沒有的股票，EPS 改用 yfinance，報酬率與現金流欄位可能空白。程式 `build_dd_screener.py` Step 1-2e。 | 2026-12-04 | 持有人問 OKTA 為什麼不在個股儀表板，要它進 dd-screener。OKTA 市值約 400 億美元，但資本報酬率低於 15%，進不了大市值篩選，也沒有完整 DD，原本沒有入口。 | 2027-06-04 回顧：名單上的股票已改由其他來源進母體（有完整 DD 或通過篩選）就移出；名單超過 10 檔要重談，避免手動名單變成繞過篩選的捷徑。 | 尚未審計（2026-12 上線） |
| **主母體第五來源：P10 價格動能兩條線（L12、L6）的現任持股。** dd-screener 每次建置讀 `docs/research/price-momentum/track.json` 的 holdings，用非 DD 列加進母體（`universe_source="momentum-p10"`），換倉後自動進出；席位引擎同樣放行。本機排程每天檢查現任持股，沒有精簡版 DD 的自動跑一份並寄信通知。程式 `build_dd_screener.py` Step 1-2f、`build_arena.py` `_direct_sources`。 | 2026-12-04 | 持有人要動能頁上的股票在 dd-screener、個股儀表板、精簡版 DD 都有，而且之後換倉自動跟上、DD 也自動跑。**這一條改掉 P10 事前登記（2026-09-01 凍結）「不進任何清單、不當選股依據」那一句，持有人知情選擇。**P10 本身的選股、換倉與淨值不受影響；當天 15 檔裡有 6 檔（HUM、ILMN、MRNA、PSX、TGT、TRGP）是因此新進母體。 | 2027-06-04 回顧：靠這個來源進母體的股票，有沒有被席位選上；一檔都沒有就拿掉這個來源（只留儀表板與 DD）。選上的若持有期間表現落後同期 QQQ，也重談。 | 尚未審計（2026-12 上線） |

## 2026-12-24：手動名單加第二檔 4661.T 東方樂園（持有人指定）

- 持有人 2026-12-24 要東京迪士尼（東方樂園）的個股儀表板、精簡版 DD 與護城河報告。這檔不在品質池與 Koyfin 篩選裡，照 2026-12-04 條的做法放進 `knowledge/dd_screener_manual.json`；移出條件同該條。
- 進母體後，席位引擎會跟其他手動名單股票一樣替它跑資格、排序與時機燈。
- Koyfin 匯出表沒有這檔，獲利預估、本益比、毛利率等欄位目前空白；放進匯出表後會自動補上。
- 同時修正個股儀表板：整組財務欄位都空時寫「資料不足」，不再誤寫成銀行、保險不適用（`scripts/build_stock_dash.py`）。
