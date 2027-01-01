# Repo-wide instructions

## 模型路由表（spawn sub-agent 預設模型）

用戶未指定模型時照此表；用戶明講「用 opus / 用 sonnet」時以用戶為準。**鐵律：writer 與 critic 永不同模型**（跨模型冷讀，writer 不得自任 critic）——改任一端時必須同時檢查另一端。

| 任務類型 | 預設模型 |
|---|---|
| **Orchestrator（主線程大腦）** | **opus**（路由判斷、並行 session git 風險判讀、A/B 與衝突裁定；不因「只是跑 pipeline」降級） |
| **DD 深度報告 writer（stock-analyst / ddreport）、多檔並行生產批** | **sonnet**（2026-08-08 起全面採用、無升 opus 例外，見下） |
| **DD 寫稿後 critic（QC-41 / QC-48 / QC-50 / row 8b）** | **opus**＋強化職責書（見下） |
| **v20 DD（2026-09-17 起預設；2026-10-13 舊鏈正式退役）** | 入口 `scripts/dd2/run.py`（skill `ddreport` v5.1，2026-09-23 持有人改：Fable 太貴）：採證 **sonnet** 每軸一通／判斷 **opus** 單輪預設思考／閘 **sonnet** 單輪＋一通 patch map（AMD 實測判斷 $1.5／6.5 分、閘每輪 $0.5）／散文 **sonnet** 前後半並行；週線均線六態與程式欄漂移歸因由程式算；9/17 起 42 份 DD 全走 v20、無回退紀錄，舊鏈於 2026-10-13 正式退役 |
| **v17 DD（舊鏈，2026-10-13 已退役；以下為歷史紀錄）** | Stage 0／0e **sonnet**／判斷 **Fable**／閘 **opus**／快速版零 LLM／散文（`--full`）**sonnet**；orchestrator 只跑一條指令（**2026-09-06 持有人拍板維持**：opus 判斷 A/B（FIX 同證據包）思考 89K 對 Fable 22K、31 分對 13 分、$5.5 對 $5.6，還寫壞 JSON——判斷留 Fable、其餘便宜模型；指揮 session 用 opus，勿用 Fable，DD 批次用 `ddreport.py batch` 跑完只讀摘要） |
| 產業 ID / 供應鏈 / macro 新報告寫稿（重研究、判斷密集） | opus（**維持不動**，DD 的證據不外推到此列） |
| ID / macro / synthesis 的 cold-review critic（industry-thesis-critic、id-review） | sonnet（該列 writer 仍是 opus，故 critic 維持 sonnet） |
| 報告可讀性打磨 / 中文改寫潤色（如 macro 打磨） | sonnet |
| 大型 PDF 平行讀取拆 digest | sonnet |
| 網站樣板 / 資料同步 / 機械層 script（無判斷） | sonnet |

**註記**：v16.2 試點期間本表 DD writer／critic 兩列不適用於 `ddreport --v16`（該鏈流程內無 critic，判斷與呈現拆成兩個 agent；設計稿 `notes/site-internal/dd/_v16_design_spec_20260903.md` §13、§16）。 **2026-09-05 持有人拍板：任何 DD 觸發語（「跑 X dd report」「ddreport X」「X DD」「X 全套」）預設一律走 repo 內最新版管線（現為 v20，`scripts/dd2/run.py`），不需帶 `--v16` 旗標；ddreport／stock-analyst SKILL.md 的預設文字若落後，以本條為準。用戶明講「v15」「舊鏈」才走 v15.2。** 同日拍板 v17：預設產物快速版，完整版 `--full`；入口 `scripts/ddreport.py`；skill 合併為 `ddreport` v4.0。

**v17 起本段僅適用 `--full` 散文段；判斷層＝Fable、閘＝opus，kill condition 見 rule_ledger「v17 Stage 1G」列。**

**DD writer 路由（2026-08-08 持有人拍板：全面 sonnet，取代 2026-08-06 的四情境升 opus 分層）**——**所有 DD 一律 sonnet writer＋opus critic**，不再有升 opus writer 的例外情境。品質前提兩件（永不隨成本降級）：①critic＝opus＋強化職責書（覆蓋面掃描＋量化模組抽查，見下段）；②**機械驗算 gate `scripts/verify_dd_math.py`**（pre-commit 對 v15+ 檔重算 EV/IRR/AR/Max DD 恆等式/情境樹年期/必交模組存在性/版本戳，FAIL 擋 commit，0 token）——2026-08-08 SHOP/ANET 同尺稽核證實兩模型都會犯的純算術錯由 gate 攔，LLM critic 只管判斷與覆蓋。**實測依據**：2026-08-06 TSM（乾淨檔，sonnet ≈ opus 水準、唯一帶內 84KB）＋PLTR 盲測（爭議檔，已知 8 發現覆蓋 5/8＋1 個 opus 沒有的新發現、決策層 7/8 欄獨立同值；漏的集中在社會容忍度/priced-in 軸）。**退場訊號（可證偽，比照 rule_ledger 精神）**：sonnet 所寫 DD 於 90 天內因「writer 當時應見未見的既有證據」（非新資訊）被翻面 → 該類型立即收回 opus；累積兩例 → 整條預設道收回並檢討。critic=opus 端與「無效輸出必重試」（stock-analyst QC-41/48 條文）為本路由的品質前提，**永不隨成本降級**。

### DD 層 writer↔critic 對調（2026-08-06 持有人拍板，**試行至 2026-10 校準輪**）

**v17 起本段僅適用 `--full` 散文段；判斷層＝Fable、閘＝opus，kill condition 見 rule_ledger「v17 Stage 1G」列。**

**證據（僅兩點，不得擴大解釋）**：TSM（2026-08-06，84KB）與 PLTR B 版（2026-08-06，93KB）由 sonnet-writer 產出，**裁決方向與 opus 完全一致**（TSM 進場｜核心、PLTR 進場｜衛星），而**篇幅落在 v15 帶內**——同期 opus 四份（PLTR-A 139.9／LLY／BKNG 228.9／KLIC 143.6KB）全數超帶。判斷機器沒失真、篇幅紀律真實，故 writer 改 sonnet。

**但 sonnet-writer 有兩類系統性缺陷，攔截責任全落在 critic**（PLTR A/B 對質實測，紀錄見 `notes/site-internal/dd/_abtest_PLTR_adjudication_20260806.md`）：

1. **整軸覆蓋缺口**——B 版全文對德國／歐盟**零提及**（A 版 18／11 處），連帶 §5.R 社會容忍度誤判 🟢、丟失美政府營收 kill metric、Rule of 40 絆線、德國國防軍決標催化劑，且 NHS break clause 只寫在散文未落 `catalysts[]`（下游 monitor 看不見）。
2. **量化模組退化**——§5.R 未實算（再投資率寫「估計約 10-15%」無推導，且結果 37% 低於自身共識 CAGR 68.6% ＝ sanity check 失敗卻未處理）；情境樹退化（Bull FY30 EPS 僅比 Base +3.6%，Bull 幾乎全靠終端倍數）；§10.5 IRR 與 §10.6 分解不對帳。

**故 DD critic 的職責書除既有 checklist 外，強制新增兩項**：
- **(a) 覆蓋面掃描**——逐軸點名「哪一軸整個沒查」（法規／地緣／各主要終端市場／政策）。核心軸（`coverage-axes.md` 的 `core_axes`）整軸沒查即 🔴，不需先證明結論錯；只缺非核心軸 🟡；依業態不適用（`not_applicable_by_archetype`）不算缺。（2026-10-20 由「缺軸本身即 🔴」改寫，見 `knowledge/rule_ledger.md` 同日條目）
- **(b) 量化模組完整性抽查**——§5.R（增量 ROIC × 再投資率是否真算、內生天花板是否與共識 CAGR 交叉檢查）、情境樹（Bull/Base/Bear 的 EPS 價差是否實質，非只有倍數差）、IRR 內部對帳（§10.5 ↔ §10.6 ↔ 5Y/10Y 年化是否自洽）逐項驗算。

**Kill condition（登記 `knowledge/rule_ledger.md`）**：2026-10 校準輪若出現任一 → 撤回本條、DD writer 復歸 opus：① sonnet-writer 報告的裁決與 opus 重跑出現方向級分歧（進場↔迴避）≥1 例；② critic 未攔下的整軸覆蓋缺口 ≥2 例；③ 量化模組退化在 critic 通過後仍上站 ≥2 例。反向若三項皆零且篇幅持續帶內，則轉常設。

## Decision-time critic：思考產業 thesis 動部位前必先 spawn

當用戶討論以下任一情境，**必須先 spawn `industry-thesis-critic` sub-agent** 對相關 ID 跑冷讀，再給投資建議。這是 Boris verify-app pattern 在投資決策的翻譯 — 寫 ID 的 agent 與驗 thesis 的 agent 不同。

**觸發情境**（任一即觸發）：
- 「考慮加倉 / 減倉 / 新進 / 退出 X 產業 theme」
- 「{theme} thesis 還活著嗎」
- 「該不該對 {industry} 增加 / 降低曝險」
- 「{ID 主題} 現在還能 act 嗎」
- 用戶提及具體 ID 主題並表達決策意圖（不是純資訊查詢）

**Spawn 方式**：
```
Agent({
  description: "Cold review {theme} thesis",
  subagent_type: "general-purpose",
  model: "sonnet",
  prompt: "You are operating as the industry-thesis-critic sub-agent. Read spec at /Users/ivanchang/.claude/agents/industry-thesis-critic.md. ID: {path}. Intent: {user 意圖}. Save report to notes/site-internal/id/_critic_{Theme}_{YYYYMMDD}.md."
})
```

**並讀知識帳本**（2026-06 新增）：對決策涉及的每個 ticker，先跑 `python knowledge/q.py <TICKER>` 載入歷次裁決 / thesis 演進 / 已回填 outcome 再給建議——不要從零重推一個我可能早有定見的名字；產業層級用 `python knowledge/q.py --theme {關鍵字}` 看成員現裁決分布。帳本（我過去實際下的判斷）與 critic（事前冷讀）互補，是動部位前的另一隻錨。衍生物若不在則 `q.py` 會自動 rebuild；細節見 `knowledge/README.md`。

**並讀用戶自己的思考筆記**（2026-07-08 新增）：同時跑 `python knowledge/q.py --note <TICKER>` 撈該 ticker 的 usernote（用戶在蒙格清單/獵場/寫作間親手寫的裁決、殺手假設、費曼解釋——在 `knowledge/vault/notes/`），與 `--falsifiers` 看其未對帳假設。**用戶寫過的判斷是最高優先級的錨**：給建議時必須引用或明確反駁，不可無視；若其殺手假設已觸發，先指出這件事再談別的。

**蒙格腦（第三隻錨，2026-07-08 新增）**：用戶說「問蒙格」/「蒙格會怎麼看 {X}」/「用蒙格的方法檢查 {ticker}」時，spawn `munger-mind` sub-agent（spec：`~/.claude/agents/munger-mind.md`；語料在 `knowledge/munger/`，corpus 缺檔先跑 `python3 knowledge/munger/fetch_corpus.py`）。它執行蒙格的判斷程序（能力圈→四過濾器→反過來想→激勵→傾向掃描→與庫內裁決對質），輸出存 `notes/site-internal/munger/`。與 critic（產業冷讀）、q.py（用戶歷史）互補；「太難籃子」是合法輸出。動大部位時三隻錨並用。

**不觸發**（僅資訊查詢）：
- 「ID_X 寫了什麼」/「{theme} 是什麼」/「介紹一下 {industry}」 — 純解釋型問題，直接回答即可
- 寫稿過程中（that's a separate write-time critic, P2 未實作）

**例外**：用戶明確說「不用跑 critic」/「我自己看就好」可跳過。

**聚合層名單的使用邊界（2026-07-11 持有人拍板）**：站上各聚合層（三軌架構／picks 精選榜／engine GRP 席位／quality-entry 等）對同一名字的態度常不一致，這是職能分工不是 bug。使用鐵律：**多層交集＝高信心觀察池；層間分歧＝研究隊列**（分歧才有邊際資訊——資格在但榜上降溫、或動能亮但架構未收，都是該查原因的訊號，不是矛盾要修）。「值得投資」的最終判定不歸任何聚合層——一律走 DD 統一裁決（#decision）→ 決策三錨（critic × q.py × usernote）→ 時機燈（engine `grp.timing_lamp()`，/cockpit/「時機怎麼判定」；2026-10-20 持有人拍板取代 sop-funnel 板機，sop-funnel 頁照跑但不再是買進步驟）。**名單只回答「看誰」，不回答「買不買」；「何時」只看時機燈**；任何 session 不得因交集強就縮短這條裁決鏈，也不得提議再蓋新的收斂面（2026-07-07 拍板）。此為流程紀律非裁決閘，不適用 rule_ledger kill-condition 登記。

## Site composition：4 repos 共同產生 docs/

公開站 `https://research.investmquest.com/` 由 4 個 repo 共同生成 `docs/` 內容。任何「整站樣板/頁首/頁尾」這類任務，第一步要先判斷該頁路徑屬於哪個 repo，再去對應 repo 改 generator template。

**速查**：
- `qgm/`、`qgm-tw/` → minervini-quality-backtest
- `briefing/YYYY-*`、`weekly/`、可能 `earnings/` 流程 → morning-briefing
- `backtest/`、可能 `six-state/` 報告檔 → v7-backtest
- 其餘（首頁、`earnings/`、`research/`、`pm/`、`dd/`、`id/`、`markets.html`、`sectors.html`、`screener*.html`、`how-to.html`、`briefing/index.html`、`six-state/index.html`）→ 本 repo

不確定時：`git -C <repo> log --oneline -- docs/<path>` 看哪個 repo 有歷史。改外部 repo 是新的 commit/push 範圍，**動手前先跟用戶確認**。

詳細 4-repo 表格 + 每個 repo 的 generator/workflow/commit author：見 `.claude/notes/site-composition.md`。

## 選股體系治理（2026-07-19）

1. **QGM（姊妹 repo minervini-quality-backtest 推入）與 RS+VCP screener（本 repo `scripts/screener*.py`）＝刻意雙軌**：前者是基本面品質 × 成長閘門後再做動能篩選，後者是純技術結構雷達；兩者定位不同，不合併——發現層本來就要雙鏡頭。
2. **`engine/`（甲線，GRP 結構長抱席位）與 `scripts/build_cyclical_track.py`（乙線，循環時機）＝刻意雙軌**：甲乙兩線體系共用 `cyclical_turn` 詞彙，但各自獨立產線，不合併。
3. `scripts/state_machine/study/` 是活的（`daily-taipei-morning.yml` Step 8 呼叫 `write_daily_close.py`）；`scripts/state_machine/` 下其餘檔案已於 2026-07-19 稽核——**除 `test_state_machine.py`（純測試檔，零下游引用，已歸檔）外，`run_daily.py`／`config.py`／`price_cache.py`／`indicators.py`／`state_machine.py` 皆是 `write_daily_close.py` 的 import 依賴鏈，不得移動**。生產六態頁由 `scripts/update_six_state.py` 負責（已退役、僅手動）。
4. 舊 `daily-screener-{jp,my,tw,us}.yml` 等殭屍 workflow 檔＝刻意保留（schedule 已停用、`workflow_dispatch` 留作手動備援，檔頭有整合對照註記），勿誤判為現行排程並刪除。

5. **選股系統 v2（2026-09-02 持有人拍板「照推薦執行」）＝擁有層×時機層分離、DD 降為選配層**：`scripts/engine/grp.py` 排序鍵改 own_score（min(成長，30)＋FY1 盈餘殖利率＋持續期加分－倍數風險）、新增品質閘（ROIC/FCF＋capex 週期豁免）、R 上修降為燈號（否決線 −2%→−10%）；`build_arena.py` 母體＝DD 池 ∪ QGM 品質池無 DD 名字（US／TW）∪ 快審卡，DD 只做 veto（迴避）與角色標籤（≤180 天），遲滯 2/4（DD 180 天內觀望之現任席 2，B4② 降權版 2026-09-04），輸出附錄 B 式等寬看板 `docs/engine/board.txt`（同嵌 `_arena_body.html`）；`build_picks.py` 爆發榜加峰頂守門與共識路徑守門。設計與冷讀依據：`notes/site-internal/root/_picks_first_principles_review_20260902.md`；規則登記 `knowledge/rule_ledger.md`（v2 四條）。**市場範圍（2026-09-02 持有人拍板）：先只做美股（含 ADR），`.TW` 不進母體、席位、爆發正式榜（`engine.grp.market_ok`）；台股之後另建獨立系統。** 後續同日已落地：dd-screener `--include-non-dd` 旗標（2026-09-09 起已在 `daily-taipei-morning.yml` 排程開啟，不再是預設關）、`data/weekly_cache_universe/`（engine 母體週線，與 DD 池 base-rate 母體分離）、tenbagger v0.2 排序鍵（最近 4 季 yoy 中位數＋坡長手填欄）、cockpit／方法論頁／板機頁文案與排序鍵同步 v2。已決（2026-09-03 持有人拍板）：cyclical-track 缺 moat_grade 只列候選、不視為通過品質閘（`scripts/build_cyclical_track.py::passes_moat_floor`／`build_pipeline`，見報告 Part E）。**2026-09-09 v3 席位資格拍板（KILL 同日之前「v2 席位需有 DD」）**：席位不再要求先有 DD——DD 降為選配，迴避裁決仍否決，觀望／進場僅供角色標籤參考；入席資格改綁成長來源本身，只有三年期 Koyfin FY1→FY3 CAGR 才能入席，單年 fallback（含 QGM 供給列）一律進「可選但先不入席：缺三年成長預估」隊列；核心席另需耐久（五年 ROIC 平均 ≥15% 或 QGM 五年穩定度 ≥75%），取代原本的 DD 角色／護城河字母路由。規則登記 `knowledge/rule_ledger.md`（v3 席位資格列）。
6. **引擎帳本只由 weekly-engine 排程以 `--ledger` 寫，手動／重生看板一律唯讀，同日重跑冪等**：v3 席位不需 DD（迴避仍 veto），資格＝品質閘＋Koyfin 三年成長＋市值＋位置，核心需耐久；Koyfin watchlist 四欄（EPS FY1–FY3、ROIC (LTM)、FCF Margin % (LTM)、ROIC (5YAVG)）必須保留，每次抓取一起帶入；dd-screener 每日 `--include-non-dd`；裁決基率母體限定 DD 池。

`scripts/dd_alpha_ranker.py`、`scripts/pm_render.py`、`scripts/state_machine/test_state_machine.py` 於 2026-07-19 歸檔至 `_archived/scripts/`（`dd_alpha_ranker.py` 的 HTML/JSON 輸出 `docs/dd-screener/alpha-rank.*` 沿用既有「noindex stub 留 docs/、完整內容存 `_archived/dd-screener/`」慣例，不另移動——與 targets/bottom-out/breakout/earnings-acceleration 等已封存頁面待遇一致）。

## Workflow: 每次 DD / DCA 必同步 research 頁（DD 組合快照）

任何 DD（`docs/dd/`）或 DCA（`docs/dca/`）的新增、修改、補 patch 後，**commit 前必跑** `python scripts/update_dd_index.py`，以同時更新：
- `docs/research/index.html` 主表（dd-tbody-v12 整段重生 from dd-meta JSON）
- DD 組合快照（DD_AUTO_STATS：訊號分布、最新 8 筆、PEG 便宜 top 5、5Y P/E 分位、2Y upside、X cohort 拆分、DCA Verdict 分布、護城河面板）
- 同跑 `DD_STALE_FRESH` / `PM_LAST_RUN` / `PM_HOLDINGS` / `PM_ACTIONS` 五段標記注入
- **自動觸發** `scripts/build_dd_screener.py`（rebuild `docs/dd-screener/latest.json`），讓 `/research/` 與 `/dd-screener/` 兩個頁面 universe 永遠一致。**2026-09-07 起（P0-3）**：`docs/research/_body.html` 主表與 `docs/dd-screener/latest.json` 是「DD 必須同步的最小權威集合」——任一失敗 `update_dd_index.py` 回非零，`ddreport finish`／`batch-sync` 收到非零就**停止，不 archive、不 commit、不 push**（原本只 warn 照推）。其餘 cascade（供應鏈／picks／consumer layer／quality-entry／site-nav）維持非阻斷，失敗會在結尾以 `[sync-summary] WARN` 重列。同批連寫多檔的 60 秒 debounce 已移除（會讓 latest.json 漏掉本輪 DD）；批次的成本改由 `ddreport batch` 子行程一律 `--sync-later`、批尾單次同步控制。`--skip-dd-screener` 降為純 maintenance 旗標，**不得用於發布**，`ddreport finish`／`batch-sync` 會直接拒絕。

把 `docs/research/index.html`、`docs/dd-screener/latest.json`、`docs/picks/candidates.json`（2026-07-05 起 update_dd_index 自動連鎖 build_picks.py，讓精選清單即時反映新裁決）、DD 新檔**併入同一 commit**，避免任一頁面滯後於底層報告。stock-analyst v13 skill 的 HTML 輸出協議已內建此步（step 3 跑 update_dd_index.py），但**手動 patch / 補 metadata / 改 legacy DCA Verdict** 這類 skill-外路徑也必須遵守此規則。v13 DD 的決策層欄位（dca_verdict 等）在 dd-meta JSON，下游 dual-read 直接讀。

## Workflow: push earnings / 發布財報

當用戶說「push earnings」/「發布財報」/「發佈財報」/「發布新財報」/「更新 earnings index」時，自動觸發 `push-earnings` skill（`.claude/skills/push-earnings/`），照其 9 個 steps 執行。

## Workflow: refresh DD screener with new EPS Excel

當用戶丟新 `DD_universe_EPS_estimates_YYYYMMDD.xlsx`（無論放 Downloads/ 或直接給路徑）並要 update，或說「update eps screener」/「更新 dd-screener」/「DD screener 更新 EPS」/「跑新 Excel 更新 screener」/「refresh EPS estimates」/「{path}.xlsx 更新表格」時，自動觸發 `refresh-eps-screener` skill（`.claude/skills/refresh-eps-screener/`），照其 8 個 steps 執行。

**核心**：同月內 5/20→5/25 這種 intra-month refresh，skill 會先 cp 舊 `{YYYY-MM}.json` snapshot 為 `{YYYY-MM}-DD.json` 保留 baseline（避免被新 snapshot 覆蓋抹掉），讓 build 撿到 prior baseline 算 FY1/FY2/FY3 EPS revision%。**Spot-check 對照 Excel Notes 第 8 列「Updated EPS vs YYYY-MM-DD」是 hard gate**，sanity 不過不要 commit。非美股 (TW/JP/HK/KS/CN/CH) FX 自動換算走既有 pipeline，不用手動處理。

## Workflow: 30 天財報統整 (earnings synthesis)

當用戶說「跑最近財報的統整」/「earnings 統整」/「30 天財報統整」/「月度財報統整」/「財報季統整」/「過去 30 天財報重點」/「earnings synthesis」/「earnings monthly recap」/「earnings 30-day recap」/「monthly earnings rollup」時，自動觸發 `earnings-synthesis` skill（`.claude/skills/earnings-synthesis/`）。

**定位**：消費端 skill — 假設 `docs/earnings/earnings_YYYY-MM-DD.html` 30 天日報已存在。重點是把 vertical 日報串成 horizontal sector-level 敘事 + investment implication，不重做 per-company 分析。

**輸出**：
- HTML：`docs/earnings/synthesis_YYYY-MM-DD.html`（同階層；prefix `synthesis_` 不與日報 regex 衝突，push-earnings 不會誤抓）
- 索引：`docs/earnings/index.html` 在 hero 之後 / 日報列表之前插入 `<section id="monthly-synthesis">` highlight card（CSS 已預備在 index.html `.synthesis-tag` / `.synthesis-list` 規則）

**素材結構**：本地日報的 §2/§3/§4/§5 + lede + report-meta（複用 push-earnings 的 parsing 邏輯）+ **缺失交易日 web fill-gap**（mkt cap ≥ $50B 的當日 earnings，light WebFetch 取 EPS/rev/guidance/reaction）+ 中量 WebSearch / WebFetch（3-5 輪/主題）做趨勢深掘。Ticker → 子產業 mapping 走 `docs/id/ID_*.html` id-meta `related_tickers[]` 為主、`docs/dd/dd-meta` industry 補強、inline 硬表 fallback。本地深度料 vs web 補料在內部區分（2026-11-01 起內文不加來源標籤，web 補料公司列在 §1 fill-gap 表與 §6 信心度註腳），§6 add/cut/hold 建議只用本地深度料當主錨。

**Critic**：無強制 gate（v1 政策同 push-earnings）。用戶可在發布後手動跑 `id-review --mode synthesis`（未來 Phase 2 才有此 mode；現階段用一般 cold-review）。

**git flow**：commit 訊息格式 `Add earnings synthesis: window YYYY-MM-DD → YYYY-MM-DD`，直接 push main。

## Workflow: 個股大方向篩選（stock-screen-v1，接在 DD 之前）

四格 triage（供給／價格／漏水／存續）只回答**「值不值得花時間做完整 DD」**，不回答買不買、不給總分／目標價／評等。與 `stock-analyst` 是**上下游**不是競爭關係，觸發面已切乾淨：

| 用戶說 | 走哪支 |
|---|---|
| **裸 ticker**（`NVDA`／`2330`，句中無其他限定詞）、「這檔如何」「值不值得研究」「幫我看一下這家」「先篩一下 X」「X 快篩」「X 大方向」 | `stock-screen-v1` |
| 「{ticker} DD」「個股分析 {ticker}」「{ticker} 定見」「該不該進場 {ticker}」「買不買 {ticker}」「最終判斷 {ticker}」 | `stock-analyst`（**不經 triage，直接全套**） |
| 「{ticker} 全套」「ddreport {ticker}」 | `ddreport` |

**短路檢查（screen 開跑前必做）**：`ls docs/dd/DD_{TICKER}_*.html` — 有 90 天內 DD 就**不跑篩選器**，直接報統一裁決問要不要重跑；>90 天可跑但**跑完才准讀那份 DD**（防錨定，比照 QC-52）；分岔是訊號不是要對齊的錯誤。screen 判定「值得」時輸出結尾一律問「要跑 `ddreport {ticker}` 嗎」——路由判錯的代價是一行字，不是漏掉一份 DD。

⛔ **本層不是收斂面**：輸出不寫檔、不進 picks／GRP 席位／三軌／dd-screener／cockpit 任何清單，不得被引用為「某檔在篩選器上是 ○」（2026-07-07 拍板不得再蓋新收斂面，本層合規的唯一方式就是不落檔）。判斷類規則（四格判準／✗ 分軌處置／archetype 判定軸／供給格份額次問句／事件驅動前置閘／禁令 1-2／三危險組合）已登記 `knowledge/rule_ledger.md`。**首輪 10 檔已於 2026-07-26 試跑並完成審計**（`notes/site-internal/root/_screen_v1_round1_audit_20260726.md`）：假陰性 2 檔觸發主 kill、archetype 純比率誤分率 40%、ZIM 暴露無事件驅動閘 → 已出 **v1.1** 四項修正。第二輪 2026-10 與裁決校準同步，**須由未接觸 DD 裁決的執行脈絡跑**（首輪防錨定控制破損）。

## Workflow: 個股深度報告（v15 DD，含決策層）— DCA 已併入

**2026-06-22 起 DCA 已併入 stock-analyst（現 v15.0，2026-08-05 商業本質優先重排＋75–105KB 帶）。** 個股深度研究與投資決策層整併成**單一報告** `docs/dd/DD_{TICKER}_{YYYYMMDD}.html`：Part I 基本面深度（§1-§10，排序＝結論→論點→產業→商模→護城河〔含 §5.R〕→成長→財務品質→財報→治理→估值）+ Part II 決策層（§11 矛盾裁決 / §12 pre-mortem+Max DD / **§13 統一裁決** / §14 複審），收斂為**一個人面對裁決：進場 / 觀望 / 迴避**。基本面評級 A+/A/B/C/X 降為 metadata（餵 screener），不再是並列 headline。

當用戶說「幫我跑 {ticker} dca」/「{ticker} 定見」/「conviction analysis {ticker}」/「最終判斷 {ticker}」/「該不該進場 {ticker}」/「買不買 {ticker}」/「個股分析 {ticker}」/「{ticker} DD」時，一律自動觸發 `stock-analyst` skill（v15，`.claude/skills/stock-analyst/`）。`deep-conviction-analyst` 已退役為 deprecation stub，dca/定見 觸發語改觸發 stock-analyst。

**輸出**：
- HTML：單一 `docs/dd/DD_{TICKER}_{YYYYMMDD}.html`（schema v15.0；§13 帶 `id="decision"` 錨點；**不再產獨立 `docs/dca/DCA_*.html`**）
- dd-meta v13：新增決策層欄位 `dca_verdict`/`dca_role`/`moat_trend`（權威）/`runway_post_y5`/`ev5y_pct`（+ 選填 `irr_base_pct`/`max_dd_pct`），下游聚合器直接讀
- Research 頁同步：跑 `python scripts/update_dd_index.py` 後，「定見」欄連到該 ticker 報告的 `/dd/DD_X.html#decision` 錨點

**Legacy（2026-10-13 起自網站移除）**：343 份既有 DCA 檔已搬到 `_archived/dca/`，原 `docs/dca/DCA_*.html` URL 先改為轉址樁，2026-10 起轉址樁也已刪除，舊網址由 `docs/404.html` 照 `docs/assets/legacy-redirects.json` 轉到該 ticker 最新 DD（v13+ 帶 `#decision`，無 DD 則到 /research/）；舊 `/t/{代號}.html` 轉址樁同樣刪除、同一份對照表接住（轉到 `/stock-dash/?t={代號}#research`），`build_ticker_hubs.py` 不再產生它們。下游不再讀檔：舊檔的 5Y EV 與護城河趨勢凍結在 `data/legacy_dca_frozen.json`（v13+ 的 dd-meta 仍優先疊加），數字與排名與移除前逐列相同；dd-meta 欄位 `dca_verdict`／`dca_role` 照舊不改名。設計細節見 `docs/_handoff_v13_dd_design_20260621.md`。

## Workflow: 產業 DS — 已退役（2026-06-11 併入 industry-analyst v2.0）

DS 觸發語現一律觸發 `industry-analyst`；legacy DS 維護走 `id-review --mode ds`。全文見 `.claude/notes/deprecated-workflows.md`。

## Workflow: 多股對比（multi-stock comparator）

當用戶說「比較 {T1} {T2} 用 DCA」/「比較 {T1} {T2} {T3} 看 DD」/「多檔比較」/「同類對比」/「該選哪一家」/「DCA 對比分析」時，自動觸發 `multi-stock-comparator-v1` skill（`.claude/skills/multi-stock-comparator-v1/`）。

**定位**：消費端 skill — 假設目標 ticker 的個股報告已存在（v13 `docs/dd/DD_*.html`，內含基本面 + 決策層；或 legacy `docs/dca/` + `docs/dd/`），不自動觸發 `stock-analyst`。對 2-5 檔執行四層時間框架（<12M / 2-3Y / 3-5Y / 5-10Y）橫向打分，每層獨立排序 + 判斷邏輯，最後給推薦標的 + 不選其他檔的具體理由。**v13 注意**：新報告的決策層（裁決/IRR/Max DD/pattern match）已在 DD 檔 Part II，不再有獨立 DCA 檔——讀 v13 DD 即可；legacy ticker 才需讀 `docs/dca/`。

**輸出**：
- HTML：`docs/comparisons/MS_{T1}vs{T2}_{YYYYMMDD}.html`（4 檔以上用底線連接：`MS_T1_T2_T3_T4_YYYYMMDD.html`）
- 索引：`docs/comparisons/index.html`（skill 在 `<ul class="reports">` 最上方 insert `<li>` 卡片；首份報告產出後自動移除 `.empty-state` div）
- 上站路徑：`https://research.investmquest.com/comparisons/`

**股價來源**：固定走 `WebSearch`（`scripts/fetch_prices.py` 是 weekly GitHub Actions batch，不收 ticker 參數，無法 ad-hoc）。報告日 >3 天時重抓現價並重算 Fwd PE / PEG（v1.3 無痕呈現規則）。

**Plumbing**：無 pre-commit validator（與 DCA 同政策）；無 build script（listing 是 skill-appended，類似 `push-earnings` 模式）；目前無 `push-comparisons` skill，git flow 是手動 `add / commit / push`。

## Workflow: 期望落差綜合研判（expectations-synthesis）

當用戶說「{ticker} 期望綜合」/「{ticker} 綜合研判」/「{ticker} 趨勢期望」/「expectations synthesis {ticker}」，或丟下一個 `…/007美股/{ticker}/` 券商報告資料夾並要做綜合判讀時，自動觸發 `expectations-synthesis` skill（`.claude/skills/expectations-synthesis/`）。

**定位**：消費端 / 綜合層 skill — 假設目標 ticker 的 DD（`docs/dd/DD_*.html`）與相關 ID / 供應鏈已存在，**不重做基本面或競爭分析**。把站內深度料（ID / 供應鏈 / DD / 知識帳本）＋ 外部賣方報告（CLSA / Nomura / HSBC / UBS / Barclays…）＋ 法說與分析師會議逐字稿，收斂成單一投資判斷。骨架＝ A 趨勢定位（選股漏斗上游）＋ B 期望落差（市場對未來 EPS 的預估是否過高或過低）＋ 退出觸發，雙鏡頭依 mandate 取捨。與 `multi-stock-comparator-v1` 並列（皆消費端），與 `stock-analyst` 互補（後者做單檔 DD）。

**輸出**：
- HTML：`docs/research/synthesis/{TICKER}_{YYYYMMDD}.html`（noindex；模板 `.claude/skills/expectations-synthesis/template.html`）
- 索引：`docs/research/synthesis/index.html` 列表頁（skill append 卡片）；nav「研究 ▾ → 期望落差綜合研判」入口已建於 `scripts/site_nav.py`
- 上站路徑：`https://research.investmquest.com/research/synthesis/`

**硬規則**（詳見 SKILL.md）：§2+§3 都要寫且 §Δ 必須收斂兩面、§5 只連出 DD/ID/供應鏈不複製、專業賣方口吻無 slang/自我對話、**每份報告獨立成立不跨檔對照**、股價＝最新收盤、大 PDF 一律先 `pdftotext`。內建**決策時 critic**（spawn `industry-thesis-critic`，存 `notes/site-internal/id/_critic_{TICKER}_*.md`）。

**Plumbing**：無 pre-commit validator（同 comparisons / DCA 政策）；列表卡片 skill-appended（同 push-earnings）。**預設停下複審**，用戶說 push 才走 3 檔 commit（synthesis 頁 + `research/synthesis/index.html` + critic md），push 前先 `git pull --rebase`。參考實作：`docs/research/synthesis/GLW_20260625.html`、`TSM_20260625.html`。

## Workflow: 產業供應鏈互動地圖（supply-chain map）

當用戶說「跑 {topic} 供應鏈地圖」/「{topic} 供應鏈」/「畫 {topic} 供應鏈」/「supply-chain {topic}」/「{topic} supply chain map」時，自動觸發 `supply-chain-cartographer` skill（`.claude/skills/supply-chain-cartographer/`）。

**定位**：與 industry-analyst v2.0（敘事為骨、表格為窗的產業深度報告，含供需循環敘事 + 決策層）並列的**另一種產業視角** — 互動式節點圖，看「製程節點上誰是脆弱依賴點」。同 theme 可與 ID 並存。

**輸出**：
- JSON：`docs/supply-chain/data/{topic}.json`（節點圖資料，schema 見 SKILL.md）
- HTML：`docs/supply-chain/{topic}.html`（thin template，~60 行，load engine.js）
- Manifest：把 `docs/supply-chain/data/topics.json` 該 topic 的 `active` 翻成 `true`
- 上站路徑：`https://research.investmquest.com/supply-chain/{topic}.html`

**Row 數彈性**：3-6 列由產業敘事決定（半導體製造 3 列 / 光電混合 5 列 / IC 設計 5 列 / 機器人 6 列）— 引擎不強制。

**核心規則**：
- 每個 ⚑（客戶獨家／關鍵單點）必須 ≥2 來源、信心度標註（high/med + 條件文字）
- TW 中文源（TechNews / Money Weekly / 工商時報 / 鉅亨 / 法說 vocus）至少 30%
- ⚑ 子類用 4-bucket 框架（近乎獨佔 / 客戶獨家 / 鎖喉點 / 封裝級單點）
- 禁止 stingtao voice 殘留（「本版補齊」「先前漏掉」等）

**Plumbing**：
- `scripts/validate_supply_chain_meta.py`：驗 `docs/supply-chain/data/*.json`（pre-commit hook 會跑、staged-only；validator 自身變動時 full-sweep 全部 topic）
- `scripts/build_supply_chain_dd_index.py`：scan docs/dd/ 重建 `dd_links.json`。**已掛 update_dd_index.py 自動鏈** — 跑 DD/DCA 同步時會自動 rebuild 一次，不需手動。 另 `.github/workflows/dd-downstream-sync.yml`（DD 推上 main 即觸發＋每日 20:37 台北兜底）會在 CI 重生並 commit `dd_links.json`、`search-index.json`＋首頁最新發布條、`rss.xml`；本機鏈跑出的這些檔不必再手動補 commit。
- engine 完全抽離（`assets/engine.{css,js}`），新 topic 不需動 code

**現況**：manifest 共 40 個 topic，全部 `active: true` 上線（2026-10-13 核對）。

## Workflow: 擁擠交易監測（crowding monitor）

當用戶說「跑擁擠交易監測」/「crowding monitor」/「擁擠交易月報」/「新一期 crowding」/「positioning monitor」時，自動觸發 `crowding-monitor` skill（`.claude/skills/crowding-monitor/`）。

**定位（2026-11-01 起 v2.0）**：`/crowding/` 是一頁持續更新的儀表，不再出月刊（創刊號 `CROWDING_20260705.html` 留作檔案）。五個來源：BofA 基金經理人調查的最擁擠交易與現金水位（月）、CFTC 15 市場投機部位（週）、AAII 散戶（週，1987 起）、NAAIM 顧問曝險（週，2006 起）、S&P 500 與 11 個產業 ETF 加 SMH 的資金流（日）。每條有歷史序列與現在的分位，狀態列由程式依分位自動產生。**描述器非擇時訊號**，不給買賣指令。

**誰更新**：`scripts/crowding/fetch_sentiment.py`（抓 AAII／NAAIM 官方 Excel）＋`scripts/crowding/build_dash.py`（組 `docs/crowding/data/dash.json`、累積 `data/crowding_monitor/etf_flows_daily.csv`）掛在 `intel-2-daily.yml` 週日步驟，接在 `build_crowding.py`（COT 與 `latest.json`，detective 仍在讀）之後。`docs/crowding/data/bofa_fms_monthly.csv` 每月那一列由雲端 `idea-watch`（每天 05:15）在 12 日以後自動搜尋補上並重跑 build_dash（2026-11-01 起）；skill 的人工工作只剩數字換區間時在 `docs/crowding/data/readings.json` 寫一則幾句話的判讀，以及自動補失敗時手動補列。細節見 skill。

**硬規則**：中文全形；描述器定位禁買賣指令句；每個數字帶日期與來源、找不到留空不捏造；不改 `build_crowding.py` 的 COT 與主題分數部分；只 add 自己動的檔；commit 前跑 `scripts/qc.py`。

## Workflow: 市場監測解讀（monitor-read）

當用戶說「解讀市場監測」/「解讀今天的市場監測」/「今天市場怎麼看」/「monitor 解讀」/「market read」/「跑 monitor read」時，自動觸發 `monitor-read` skill（`.claude/skills/monitor-read/`）。

**定位**：`/monitor/` 是機械層（cron 日更 96 條 series＋統計異常，零 LLM）＋解讀層（本 skill）兩層結構。skill 唯讀機械層，把當日異常收斂成 3-5 個跨資產主題判讀＋watch list，寫 `docs/monitor/data/editorial.json`（monitor-editorial-v1）由頁面渲染；前端內建過期防呆（editorial.as_of ≠ latest.as_of 整塊標灰）。**機械層（build_monitor.py／latest.json／alerts.json／monitor-daily.yml）skill 不碰。**

**硬規則**：描述器紀律（禁擇時結論、禁買賣指令）；每個判讀句錨定機械層具體數字；預設不上網；訊號矛盾明說不硬編故事；中文全形標點；git flow＝預設停下複審、用戶說 push 才 commit。

## Workflow: 市況判讀（market-read，市況主控台判讀層）

當用戶說「跑市況判讀」/「market read」/「本週市況判讀」/「更新市況主控台判讀」時，自動觸發 `market-read` skill（`.claude/skills/market-read/`）。

**定位**：`/market/` 兩層＝機械證據層（`build_market_state.py` 日更零 LLM，含 `evidence` 塊）＋判讀層（本 skill）。**判讀由 orchestrator 自己寫（opus 級），不外包 sonnet、不上 cron**；週頻＋事件觸發（壓力分數週變動 ≥10／引信觸及／VIX ≥25／判讀過期 10 天）。輸出 `docs/market/data/read.json`（三股力量／傳導／部位／類比／各期限文字判讀／證偽表），機械 critic `scripts/check_market_read.py` 過後即可。**2026-10-13 起已降為文字評論**（SPRT 判紅，`rule_ledger` #137）：不寫機率、不落帳（`mode: commentary`），歷史命題與記分保留。設計稿 `notes/site-internal/root/_market_read_design_20260903.md`。**2026-09-03 起另有全自動路徑**：雲端 routine `market-read-auto`（每日 08:00 台北，週一必跑、其餘日期由 `scripts/check_read_triggers.py` 事件觸發判定）依 skill 的「Auto 模式」跑完整判讀鏈並自行 commit push，判讀結果的 email 摘要由 `.github/workflows/market-read-notify.yml`（push 觸發、零 LLM）寄出。

**硬規則**：描述器紀律（禁買賣指令語）；每個判斷句錨定 ref＋as_of；歷史類比必附不同之處；白話全形；不改機械層任何檔；git flow＝做完停下複審、用戶說 push 才 commit。

## Workflow: 總經深度報告（macro-analyst）

當用戶說「總經研究 {主題}」/「macro {topic}」/「{主題} 總經報告」/「總體經濟分析 {主題}」/「宏觀分析 {主題}」/「{主題} 宏觀傳導」時，自動觸發 `macro-analyst` skill（v1.2，`.claude/skills/macro-analyst/`）。

**定位**：與 industry-analyst（產業 ID）平行的**總經深度研究層**——輸入跨資產／政策／利率／匯率／財政／流動性層級主題，四軸 web 研究（歷史 base rate／政策與流動性／盈餘傳導／市場定價），輸出「機制 → base rate → 數據錨 → 傳導鏈 → 情境樹 → 證偽表 → 組合 read-through」HTML。**描述器紀律＝憲法**（生於 2026-07-08 短期轉折判死裁決之後）：環境判讀與情境準備，禁擇時結論、禁買賣指令。主題有明確產業供需錨 → 走 industry-analyst，不觸發本 skill。

**輸出**：`docs/macro/MACRO_{Slug}_{YYYYMMDD}.html`（macro-meta JSON schema=macro-v1）＋ `docs/macro/index.html` insert 卡片＋critic 報告 `notes/site-internal/macro/`；上站 `https://research.investmquest.com/macro/`。低頻深度層（每月 0-2 份，不做週期性自動產出）。

**硬規則**：中文標點全形；T1（Fed/FRED/Treasury/BLS/IMF/BIS 一手）floor 45%；每數字帶來源＋as-of；**證偽表每條必附現值＋as-of**（v1.1，查不到現值不准上表）；**站內引用忠實性**（v1.1，原文的分歧／保留不得轉述為一致）；**數據紀律八條**（v1.2：轉引 T1 條款／T1 結構天花板聲明／T3 現值取捨／觸及紀錄與當局行動強制查證／證據新鮮度標籤／carry-forward 數字二次查證／質性 base rate 出口／衝突數字割捨）；寫稿後強制 cold-review critic（7 條 checklist＋數字抽查；writer 不得自任 critic）；判斷類規則已登記 rule_ledger（stance 反騎牆＋證偽表強制＋tool-level 90 天引用 kill）；git flow＝預設停下複審、用戶說 push 才 commit。

## Workflow: 投資想法頁（/ideas/）

寫新想法、整頁改寫或補舊頁時，照 `idea-writing` skill（`.claude/skills/idea-writing/`）：四個視角必走、五題必答、反方由 sonnet 獨立冷讀。寫完後的每日追蹤歸 `idea-watch`。此為寫作紀律非裁決閘，不適用 rule_ledger 登記。

**查核點被推翻後 7 天內要檢視該頁**：任何查核點的狀態轉為推翻（`research.json` 的 `refutes`，不限關鍵查核點），從 `since` 那天起 7 天內要檢視該頁。結果只能三選一：改結論、結案、在頁面上寫明結論為什麼不變。結案由持有人決定，Claude 只提建議。

**結案的做法**：`docs/ideas/ideas.json` 該筆 `status` 改 `closed`，填 `closed_date`、`closed_type`（被推翻／已驗證／併入別頁／不再追蹤，四選一）、`closed_reason`（一到兩句）。頁首用 `scripts/archive_banner.py` 的 `text_banner()`＋`put_banner()` 放結案橫幅，標籤「追蹤中」改「已結案」，原網址與內容保留。想法首頁會自動把它收進下方的已結案清單。

## Report 篇幅預算（下界＝深度閘門，上界＝token 成本預算）

DD 報告雙向 size budget：**下界＝深度閘門（擋 commit）；上界＝token 成本預算（只警告不硬擋——硬擋只會逼出寫完後的二次壓縮重寫，篇幅控制必須放在寫作指令裡，見 stock-analyst QC-38）**。達標正道＝真量化模組×sourced 數字，反灌水鐵律不變。

| 類型 | hard floor（commit 擋下） | soft warn 下界 | 上界警告 | skill 目標 |
|---|---|---|---|---|
| **v15 DD**（`"schema":"v15`，現行） | < 70KB | < 80KB | **> 115KB** | **75–105KB（~100KB）**；Part I ≥60%、§3–§7 商業本質五章是重心；決策層 §11–§14 合計 ≤12KB 只渲染結論物 |
| v13/v14 DD（`"schema":"v13`／`v14`，legacy 帶，不再新增） | < 110KB | < 150KB | > 200KB | 150–200KB |
| legacy v12 DD（`docs/dd/DD_*.html`） | < 80KB | < 90KB | — | ~90–100KB |
| legacy DCA（`docs/dca/DCA_*.html`，已退役不再新增） | < 50KB | < 55KB | — | — |

**分章節 byte 主閘** ＝ `python3 scripts/dd_sections.py bytes FILE`（各章預算見 stock-analyst QC-38）。**品質不可退讓清單（一句話版）**：五個量化深度模組、七個量化表格、四個 critic gate（QC-41／48／50／row 8b）與 sourcing 密度，一律不得因篇幅改制而砍。**只對「新增」檔生效**（`git diff --cached --diff-filter=A`）— 全新報告永遠是新 `*_YYYYMMDD.html`（Add），對 legacy 報告補 metadata 是 Modify，不會被擋；gate 寫在 `scripts/hooks/pre-commit`，真要放行特殊報告用 `git commit --no-verify`；**存量 400KB 級報告不回頭重寫**。

沿革、實測數據與省法三條見 `.claude/skills/stock-analyst/references/changelog.md` 與 stock-analyst QC-38。

## 規則治理：判斷類規則的加與刪（2026-07-07 起）

任何 skill 中**會影響裁決輸出的規則**（veto / gate / 救援 / critic / hysteresis 這類「判斷類」；純 sourcing/格式/防灌水不在此列）適用三條治理鐵律：

1. **無 kill condition 不准新增**——新規則必須同時登記進 `knowledge/rule_ledger.md`，寫明「什麼數據出現就該刪或降級」。說不出 kill condition 的規則是教條，不是紀律。
2. **加一提刪一**——新增判斷類規則時，必須在 commit 訊息提名一條既有規則作候刪審查對象（可以審後保留，但必須過一次審視）。
3. **每輪裁決校準附規則審計**——校準（下輪 2026-10，三份：legacy DCA / v13 DD / ID）同時回填 ledger 審計欄：零救援實績或誤傷 > 救援的規則直接 KILL，不辯護。
4. **改判斷類閘的標準程序（2026-07-07 校準輪固化）**——(a) **回溯考卷**：先組已知答案案例組（miss 組＋save 組，如 ALAB/AMAT/SEZL/DELL vs GLW/FORM/AXTI/RKLB），新閘必須乾淨分開兩組才可上線；(b) **資料命中率檢查**：資格條件先驗其變數在實檔的可得性與觸發率——0 命中的閘是裝飾不是紀律（AR≥4 教訓）；(c) 門檻數字上線即 PREREG 凍結至下輪校準，期間不因單一案例動門檻。

WHY：2026-07 全鏈驗屍證實，五月那批僵化閘（MA Soft Veto / AR≥4 / 動能過熱）的共同點是**不可證偽**——沒人知道它們擋掉的名字後來怎樣，所以安穩活了三個月，錯過尾 3× 躲掉尾。教條與紀律的分界＝可證偽性。另：skill 結構膨脹時優先「核心＋references/ 條件載入」拆分（stock-analyst v14.7 模式），不要讓 always-on context 無限長大。

## Parallel-session git hygiene（commit 前自檢）

常同時跑多個 session 對同一 working tree，歷史上多次被並行 session 清空 `_build`、catalog 掉條目、wrong-cwd commit、untracked sibling 被廣域 `git add` 掃進來（見 memory `feedback_supply_chain_precommit_sweeps_untracked` / `feedback_no_fixtures_in_docs`）。**commit 前固定四步**：

1. 確認 cwd 是對的 repo（4-repo 同站，改錯 repo 是真風險）。
2. `git status` 看 `??` 區 — 確認沒有別的 session 留下的 orphan 檔會被一起 commit；只 `git add` 你這次真的要動的檔，**不要盲 `git add -A`**。
3. push 前重查 `docs/research/index.html` / `docs/dd-screener/latest.json` / 相關 catalog 沒被並行 session 覆蓋掉你剛產的條目。
4. 驗證 fixture 一律放 `/tmp`，**不要放 `docs/` 追蹤目錄**（並行 cron/session 會掃上線）。

## QC gate：任何 commit 前跑 qc.py

任何 commit 前必跑 `python3 scripts/qc.py`（預設 changed-files 模式，`--all` 全掃；exit non-zero = 不可 commit，先修完再 commit）。此為單一品質總閘，取代先前散落的「commit 前跑標點檢查」等 prose 提醒；pre-push hook 會強制擋。

## 改產物路徑或預設輸出形態時，必須逐一點名既有的閘還掃不掃得到（2026-09-07）

改變報告的輸出路徑、檔名前綴或預設產物形態（例如 v17 把預設從完整版改成 `docs/dd/brief/BRIEF_*.html` 快速版）時，**必須逐一檢查既有品質閘的取檔範圍是否仍涵蓋新產物**，並在 commit 訊息裡點名檢查過哪幾道閘。

WHY：2026-09-05 快速版變成預設輸出，`scripts/verify_dd_math.py` 的取檔是 `DD_DIR.glob("DD_*.html")`、pre-commit 是 `find docs/dd -maxdepth 1`，兩者都掃不到 brief 子目錄——CLAUDE.md 明訂「永不隨成本降級」的機械驗算閘，就這樣**沒有人做錯任何事地失效了三天**，13 份快速版全數繞過，7 份帶純算術錯上站（IRR 偏高 4、Max DD 恆等式違反 2、AR 假紅 1），方向一致偏樂觀。抓到它的不是任何自動檢查，是「為什麼這個安全網沒響」這個問句。

**檢查清單（改路徑／改預設產物時逐條回答）**：`scripts/verify_dd_math.py`、`scripts/hooks/pre-commit`（size floor、meta validator、math gate）、`scripts/qc.py`、`scripts/update_dd_index.py` 的掃描面、各 build 腳本的 glob。任一道答不出「涵蓋」就當作不涵蓋，先補接線再改預設。

此為流程紀律非裁決閘，不適用 rule_ledger kill-condition 登記。

## Git pre-commit hook

Repo 有 pre-commit hook（`core.hooksPath=scripts/hooks`，已啟用）跑：dd/id-meta validator、cache schema、supply-chain schema、`.nojekyll` guard、supply-chain hub rollup，以及 **DD/DCA size-floor gate（added-only，見上）**。新 clone 啟用方式（`bash scripts/install_hooks.sh`）與 bypass 細節（`--no-verify`）：見 `scripts/README.md`。

標準 ticker pipeline（一句指令跑完，v15）：`stock-analyst`（v15 單一 DD，含決策層 + 統一裁決）→ `python scripts/update_dd_index.py`（同步 research 頁 + screener）→ commit/push。**DCA 已併入 v13，無獨立 DCA 步驟。** 給單一 ticker 時可順帶自動偵測同產業 peer 一起跑（如 KLAC → ASML / LRCX），但**動部位前先按 repo 頂部「Decision-time critic」規則 spawn `industry-thesis-critic`**。`/ddreport` skill（v2.0）把這條鏈固化。
