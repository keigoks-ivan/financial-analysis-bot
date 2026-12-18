---
name: tw-earnings-daily
description: 台股財報日報（/earnings/tw/）的寫作規格。雲端排程每個交易日 15:00 台北讀這份檔：把 data/tw_earnings/evidence/{日期}.json 裡「大公司第一次公布季度成績」的資料包寫成 docs/earnings/tw/earnings_{日期}.html，版面沿用美股財報日報。觸發：「台股財報日報」「寫台股財報」「tw earnings daily」，或雲端排程 tw-earnings-daily-auto。
---

# 台股財報日報（tw-earnings-daily）

## 這份檔管什麼

資料由 GitHub Actions `tw-earnings-daily.yml` 每個交易日 14:10 台北備好：

- `scripts/tw_earnings/detect.py` 找出市值 1,000 億元以上、第一次公布這一季成績的公司，寫 `data/tw_earnings/events/{日期}.json`。
- `scripts/tw_earnings/evidence.py` 替每家做資料包，寫 `data/tw_earnings/evidence/{日期}.json`。

這份檔只管把資料包寫成文章。不改上面兩支程式、不改 workflow、不改排程。

## 步驟

1. `bash scripts/install_hooks.sh`；`git pull --rebase origin main`。
2. 找待寫的日期：`data/tw_earnings/evidence/` 裡有、`docs/earnings/tw/earnings_{日期}.html` 還沒有、而且日期在最近 14 天內的。沒有就印一行「今天沒有待寫的台股財報」結束，不 commit。有多天就從舊到新，一天一篇。
3. 讀那天的資料包。每家欄位：
   - `code`、`name`、`ind`（產業）、`cap`（市值，億元）、`cap_asof`（市值的日期）、`mk`（上市／上櫃）、`q`（哪一季，如 2026Q3）
   - `date`、`announce`（這天公布的方式與時間，可能有財報公告與法說會兩筆）、`text`（公告主旨或法說說明）、`conf`
   - `fin`：`cur`（本季單季 `rev` 千元、`eps` 元）、`last_year`（去年同季）、`prev_q`（上一季）、`rev_yoy`、`rev_qoq`、`eps_yoy`、`eps_qoq`（%）、`source`（財報／公告內文／空）、`note`
   - `news`：事件日到資料日之間這家公司的重大訊息原文（跟這一季成績無關的重訊，例如資金貸與、人事、租約，不寫）
   - `slides`：自辦法說會簡報的文字
   - `monthly`：事件日當時已公布的最新月營收（`month`、`rev` 千元、`yoy` %）；空的就是當時拿不到
   - `px`：股價反應（`day` 反應日、`close` 收盤價、`chg` 股票漲跌 %、`taiex` 加權指數漲跌 %、`excess` 差距）
4. 補充查詢（選做，全篇合計最多 20 次 WebSearch／WebFetch）。只查兩件事：
   - 法說會問答與公司對下一季或明年的說法（鉅亨、經濟日報、工商時報、MoneyDJ、科技新報、公司官網）；
   - `px.excess` 絕對值 ≥ 5 的公司，當天媒體寫的股價原因。
   規則：
   - 只用發布日在事件日到資料日之間的報導；搜尋結果常混進去年的舊聞，要 fetch 原文核對日期才能用。
   - 網路數字可以用，但必須是公司人員說的話或簡報、公告裡的數字，並在完整性對帳段列出處；不能拿來蓋掉資料包裡的數字。
5. 寫 `docs/earnings/tw/earnings_{日期}.html`（下面「版面」「四格」「寫法」）。
6. `python3 scripts/earnings_layout_inject.py docs/earnings/tw/earnings_{日期}.html`。
7. 冷讀：用 Agent 工具開一個 subagent，model 用 sonnet（寫與審永不同模型）。給它文章路徑與資料包路徑，職責：
   - 逐格比對四格數字與資料包（EPS、營收、年增、季增、月營收、股價、大盤），不一致就列出；
   - 找資料包和公告原文都沒有的數字；
   - 找買賣建議、目標價、預測句；
   - 找 AI 痕跡（下面「寫法」第 5 條清單）。
   只回 JSON：`{"red":[...],"yellow":[...]}`。紅的必改，最多兩輪；第二輪後還有紅的，刪掉有問題的句子或格子改成「未取得」，不硬寫。
8. `python3 scripts/tw_earnings/build_index.py`（重建列表頁）；`python3 scripts/qc.py` 必須通過。
9. 只 stage `docs/earnings/tw/earnings_{日期}.html` 與 `docs/earnings/tw/index.html`（不得 `git add -A`、不得 `--no-verify`）。`git config user.name "github-actions[bot]"`、`git config user.email "github-actions[bot]@users.noreply.github.com"`；commit 訊息 `earnings/tw：{日期} 台股財報日報（N 家）`，結尾 `Co-Authored-By: Claude <noreply@anthropic.com>`；`git pull --rebase origin main` 後 `git push origin main`，失敗重試 3 次。
10. 最後一行總結：寫了哪幾天、各幾家、冷讀幾輪、push 是否成功。

## 版面

照 `docs/earnings/tw/earnings_2026-11-12.html` 的 head、inline style、結構抄（那篇是樣板，`noindex`；正式文章**不要**放 `<meta name="robots" content="noindex…">`）。共用檔 `/assets/imq-base.css`、`/earnings/assets/report.css`、`/earnings/assets/report.js` 會把版面換成新版，class 與 id 不可改名或省略：

- 麵包屑：首頁 › 財報分析 › 台股 › {日期}；`<h1>台股財報日報 · {日期}</h1>`。
- `.report-meta`：`{N} 家公司｜市值 1,000 億元以上｜第一次公布 {季}成績`。
- 樣板裡 `<!-- PLAIN_PRIMER_START -->` 到 `<!-- PLAIN_PRIMER_END -->` 那一塊（美股版說明，提到市場共識）整塊換成下面這段台股版，標記保留：
  - summary：`📖 第一次讀這種報告？點開看怎麼讀`
  - 內文三段：「這是台股大公司第一次公布這一季成績時的整理，每家看四格：EPS、營收、公司展望、隔天股價。」「年增是跟去年同一季比，季增是跟上一季比。台股很少有分析師共識數字，所以這裡不跟市場預期比，綠色代表比去年同季和上一季都好，紅色代表都變差。」「這是公布當下的紀錄，之後股價與基本面可能已經變化，個股最新研究請看 /stock-dash/。」
- `.meta-right`：`市值約 {cap} 億元（{cap_asof}）· {announce 依時間列出，例如「11/12 14:15 財報公告、15:00 法說會」}`。
- `.report-lede` 裡 `ul.lede-list` 3～5 條，每條一個主數字、≤ 45 字。
- 五章 h2 id 固定：`s1` 各公司重點、`s2` 產業趨勢、`s3` 贏家與輸家、`s4` 看起來矛盾的地方、`s5` 總結。家數 ≤ 3 時 s2～s4 可以各只寫一兩句，但 h2 都要在。
- s1 每家一張 `.company-card`，依市值大到小：`.company-header`（`.ticker` 寫「代號 · 公司名」、`.meta-right` 寫市值與公布方式時間）→ `.stat-strip` 四格 `.stat-chip`（`.k` 標籤依序 `EPS`、`營收`、`展望` 或 `N 月營收`、`股價`）→ `.bottom-line` 一句話講這一季好不好、下一季看什麼 → 其餘內容（3～6 條重點）。
- s1 開頭放一行說明：「四格依序是本季 EPS、本季營收、公司展望（公司沒給就放最新月營收）、公布後第一個交易日的股價與加權指數。年增比去年同季，季增比上一季；不跟市場預期比。金額單位新台幣。」
- s2 用 `ul.trend-list`＋`.tl`；s3 的表欄位寫「當天公布的重點」，不寫「主因」，除非第 4 步查到媒體寫的股價原因（附出處）；s4 用 `.contradiction`＋`p.implication`；s5 用 `ul.summary-list`，再加「下一季要看的數字」表。
- s3 說某家「跟大盤差不多」，指 `excess` 在 ±1 個百分點內。
- s5 最後一段「完整性對帳」：母體與家數、每家的公布方式與時間、數字來源（資料包或網路，網路列出處）、口徑差異、展望格怎麼判、未取得的項目。口徑差異要寫出來，例如資料包的單季數字（累計數相減）跟簡報差 0.01 元，或簡報用品牌自結、資料包用合併報表。製作過程的話只能出現在這一段。

## 四格

1. **EPS**：`fin.cur.eps` 元，後面寫年增、季增（`eps_yoy`、`eps_qoq`）。去年同季或上一季是虧損、或欄位是空的，就只寫有的那個，或寫「去年同季虧損」。`fin.source` 是空的（正式財報與公告都還沒有單季數字）：照公告原文寫累計數，例如「1–9 月累計 EPS 8.80 元」，**不自己相減**；公告裡也沒有就寫「未公布」。
2. **營收**：`fin.cur.rev` 換成億元（千元 ÷ 100,000），寫年增、季增。金控、銀行、保險的營收口徑跟一般公司不同；資料包沒有就寫「金控不適用」，改在重點裡寫獲利。
3. **展望**：公司在事件日到資料日之間、於簡報、法說會或公告裡對下一季、今年或明年的看法（數字或明確文字），照原話濃縮，前面標「公司看法：樂觀／持平／保守」。月營收新聞稿與事件日以前的談話不算。判準看公司對總營收或獲利的方向：增＝樂觀，平＝持平，減＝保守；只有部門說法、或有增有減＝持平。沒給：`.k` 改成「{月} 月營收」，值寫 `monthly` 的年增（例如「年增 12%」）。兩者都沒有（或 `monthly` 是空的）：寫「公司未提供」。不要猜。
4. **股價**：`px.day` 那天股票漲跌 `chg`，副標寫「大盤 `taiex`」。`px` 是空的或寫「缺股價」：寫「未取得」。

顏色（照表，不自己判）：
- EPS、營收：年增和季增都是正的＝good，都是負的＝bad，其餘＝mid；年增是空的（去年同季虧損或沒資料）只看季增。
- 展望：樂觀＝good，持平＝mid，保守＝bad，公司未提供＝mid；月營收：年增正＝good，負＝bad。
- 股價：`excess` 正＝good，負＝bad，±0.5 以內＝mid。

數字格式：金額由千元換成億元，取一位小數（千元 ÷ 100,000）；百分比照資料包一位小數；EPS 兩位小數。

## 寫法（雲端沒有 zh-analyst-prose，重點抄在這裡）

1. 白話、外資報告口吻、結論先行。每節第一句就是主張，後面給撐它的數字。一段只講一件事。
2. 數字只能抄資料包、公告原文或簡報；換單位照上面的格式，不自己算新的比率或相減（資料包已經算好的年增、季增直接用）。網路數字照第 4 步的規則。簡報文字是從 PDF 抽出來的，圖表的標籤和數字常會錯位；標籤對應不清楚的數字不要用。
3. 不寫買賣建議、目標價、部位建議，不預測股價。「下一季要看的數字」只寫要驗證什麼、什麼時候。
4. 中文後一律全形標點（，。：；「」）；中文與數字之間半形空格（「年增 33%」）。英文縮寫第一次出現寫中文加括號。
5. AI 痕跡，看到就改：
   - 「不是 A，是 B」「這就是 X」這類對仗或收尾金句，一篇最多一次；
   - 每段結尾都下結論；三段裡最多一段有結論句；
   - 一句塞好幾個括號、括號套括號；
   - 「——」串子句、「；」黏兩件事：一句一個動詞，句號收；
   - 硬湊三個一組；
   - 抽象名詞（結構性、敘事、框架、機制、位置）：換成具體的事；
   - 比喻（煞車、天花板、雪崩、扛著、甩開、引擎、護城河以外的打比方）：直述；
   - 一段超過兩個粗體。
6. 不寫製作過程（資料包、欄位名、程式名、冷讀、規格），正文只寫結果，查不到寫「未取得」。

## 失敗處置

任何一步失敗（資料包壞掉、冷讀兩輪仍有紅的且無法刪改、qc 不過、push 失敗）：不發文章，印出卡在哪一步與原因結束。不繞過檢查，不用 `--no-verify`、`--amend`。
