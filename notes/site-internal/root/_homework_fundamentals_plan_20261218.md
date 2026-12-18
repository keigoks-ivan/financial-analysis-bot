# 個股基本面層（全母體）＋功課頁改讀它：交接計畫（2026-12-18）

持有人 2026-12-18 拍板：個股儀表板先把所有股票的基本面資料建好，每日功課頁只是去拿資料、連過去。
Koyfin 由 Claude 設定（「koyfin 你幫我用好」）。分析師人數不要。

## 目標

- 母體＝早報創高母體：美股 918（S&P 500＋400＋Nasdaq-100）、台股市值前 500。
- 每檔都有：EPS 2025～2028（實際年份，照公司會計年度）、ROIC 近一年、ROIC 五年平均、明年 EPS 預估近 90 天調整。
- 一個小檔放全部（約 1 MB），不是每檔一個 100 KB 的完整儀表板。原本 436 檔完整頁面不動。
- 個股儀表板：不在完整名單裡的股票，也能打開，至少顯示這層基本面（目前會 404 或空白，例 KOD）。
- 功課頁：EPS 表與 ROIC 改讀這個檔，不再自己抓；每檔都連到個股儀表板。

## 資料來源分工

| 資料 | 來源 |
|---|---|
| EPS 2026～2028、ROIC 近一年、ROIC 五年平均 | Koyfin（dd-screener 各名單＋新的美股寬名單） |
| 去年實際 EPS | Yahoo（dd-screener 本來就這樣） |
| 預估 90 天調整 | Yahoo `eps_trend`；Koyfin 每日快照（`data/eps-estimates/daily/`，10-21 起）滿 90 天後可改用 Koyfin |
| 會計年度 | Yahoo 原始 `endDate`（0y），dd-screener 數字用 `fiscal_year()` 比對 15% 以內才標年份 |
| 股價 | Yahoo（不變） |

## 步驟

1. **Koyfin 美股寬名單 `dd_us_wide`**（照台股 `dd_tw_wide` 的做法，見 `_koyfin_tw_watchlist_20261009.md` 第 105 行起）
   - 從 80 欄版面的 watchlist 複製（`dd_tw_wide` 是從 `dd_tw_80col` 複製的；美股從 `dd_screener` 複製）。
   - 成員＝918 檔扣掉已在 dd_screener／dd_smallcap／dd_largecap 的（約 565 檔）。先確認 Koyfin 單一 watchlist 有沒有上限，超過就拆兩份。
   - 加股票可改 `scripts/koyfin_watchlist_sync.py`（現在只對 dd_screener 加 P10／手動名單）成可指定 watchlist 與名單。
   - `koyfin_families.py` 加 family（`briefing_only: True`），抓取失敗只警告、不擋其他名單。
   - 下游比照 `build_tw_wide_eps.py` 出 `docs/dd-screener/us-wide/latest.json`。

   **12-18 已做**：
   - Watchlist `dd_us_wide`：https://app.koyfin.com/myw/59b36cd8-c3a8-4fb4-af11-892bdb87ecfe（從 dd_screener 按 Duplicate，
     全選→Bulk Actions→Delete 清空，再貼上代號）。80 欄版面，553 檔。沒碰到上限。
   - 918 扣掉三份名單＝563 檔（母體檔 `~/morning-briefing/data/us_universe_gics.json` 是 10-07 版）。其中 10 檔
     Koyfin 標「Inactive」（已下市或被併購）加不進去：AES、KVUE、PSKY、ROKU、TCBI、BKH、NWE、TECH、WBD、VAL。
   - Koyfin 的 B 股不寫點：BRK.B＝`BRKB`、BF.B＝`BFB`、MOG.A＝`MOGA`。`build_us_wide_eps.py` 換回有點的寫法。
   - 加股票的做法：Add Ticker 的輸入框可直接貼上整串代號（一行一個），會跳「Import Securities」確認表，
     每列顯示對到的代號；只收對到美股的（例如 ABT→ABT.US）。對到別國（BF.B→BF.IT、WBD→WBD.IT）或 Nothing Found 的，
     改在輸入框打字、從下拉選 NYSE／NASDAQ 那一列。確認表一次只顯示約 14 列，要捲動才讀得到全部。
   - 成員 12-18 固定，不會跟著母體變。`koyfin_watchlist_sync.py` 沒改（只管 dd_screener）。
   - 程式：`koyfin_families.py` family `us_wide`（`briefing_only`、不擋其他名單）；`eps_daily.py` 每日快照群組
     `us_wide`（`data/eps-estimates/daily/us_wide/`）；`koyfin_refresh_all.py` 下游最後一步
     `build_us_wide_eps.py` → `docs/dd-screener/us-wide/latest.json`，失敗只警告。
   - v7 `tools/sync_site_data.py` 已加 `daily/us_wide` 同步（v7 2927b38，持有人 12-18 同意）；第一份快照 12-19 排程後才有。

2. **基本面檔產生器**（財經站 repo，新 workflow 或接在 Koyfin 推送之後）
   - 輸出 `docs/stock-dash/fund/us.json`、`tw.json`：`{as_of, rows: {代號: {fy, fe, y:[4], cagr, roic, roic5, rev, src, d}}}`。
   - Yahoo 部分（去年實際、90 天調整、會計年度）分批輪流更新、沿用舊值，避免 429。
   - 可直接搬 morning-briefing 未推的改動（見下）：`yahoo_eps()` 取 `endDate`、`fiscal_year()`、`roic5`。

3. **個股儀表板**：頁面讀 `fund/{us,tw}.json`，沒有完整資料的代號顯示精簡版（基本面＋外部連結）。

4. **功課頁**：EPS 表改四欄實際年份（2025／2026（估）／2027（估）／2028（估）），非 12 月結束的年度註明幾月底結束；
   加 ROIC 近一年／五年平均；列表加 ROIC 欄；拿掉分析師人數與「只有 1 位分析師」提醒；每檔都連個股儀表板。
   `homework.py` 的 `attach_eps()` 改成讀基本面檔（或整個拿掉，由頁面直接讀）。

## 已做、還沒推的

- morning-briefing worktree `/Volumes/X10 Data/worktrees/hw-fy-mb`（從 origin/main 開，已 `git add`，未 commit）：
  `homework.py` 加 `fiscal_year()`、`yahoo_eps()` 取 Yahoo `endDate`、`attach_eps()` 多帶 `roic5`；`tests/test_homework.py` 16 項全過。
  實測 40 檔全部標得到年份；AVGO 的 FY2026 已結束但資料商還沒換年，比對法標 2026 正確。
- 這些在新設計裡會搬到步驟 2；用完把 worktree 刪掉（`git -C ~/morning-briefing worktree remove --force "/Volumes/X10 Data/worktrees/hw-fy-mb"`）。

## 已知限制

- Koyfin 是 Mac mini 每週二到週六 08:15 抓，早報 06:15，功課頁的預估比股價晚一天。
- 台股約 190 檔、美股少數沒有分析師預估，只能顯示「沒有預估」。
- 網站 docs 823 MB／上限 1 GB；基本面檔約 1 MB，沒問題，但不要改成每檔一個完整儀表板。

## 第 2～4 步（12-18 已做）

- 產生器 `scripts/build_stock_fund.py` → `docs/stock-dash/fund/us.json`（1,095 檔）、`tw.json`（507 檔），合計約 220 KB。
  每列多帶 `n`（名稱）、`c`（非本國幣才寫）；沒有預估的母體股票只留名稱。接在 `koyfin_refresh_all.py` 下游最後一步，失敗只警告，
  跟 Koyfin 推送同一個 commit。Yahoo 快取 `data/stock_fund/yahoo_{us,tw}.json`（進 git），每次更新最舊的 400 檔、最多 7 分鐘。
  12-18 首跑：美股有 EPS 1,094、標得到年份 1,023、ROIC 987；台股有 EPS 347、年份 318。
- 美股 A／B／C 股給 Yahoo 時換成 `BRK-B`；`.T`、`.AX` 等外國後綴照原樣。
- 個股儀表板 `docs/stock-dash/index.html`：`data/{代號}.json` 抓不到就讀 fund 檔顯示精簡版（EPS 四欄實際年份、ROIC、90 天調整、
  精簡版 DD／護城河連結、外部連結）；母體外的代號（例 KOD，不在 918 檔）顯示「找不到」加外部連結，不再是空白。台股可只打代號（2330）。
- 功課頁 `docs/homework/index.html`：EPS 表、列表的 EPS 成長／預估調整／新 ROIC 欄都讀 fund 檔；拿掉分析師人數；每檔都連個股儀表板。
- morning-briefing：拿掉 `attach_eps()`／`yahoo_eps()` 與 main.py 步驟 2.75（早報少約 90 秒 Yahoo 呼叫）。
  舊 worktree `hw-fy-mb` 的 `fiscal_year()` 已搬進 `build_stock_fund.py`，worktree 已刪。
- 限制：90 天調整是輪流更新，每檔約 3～4 天一次，日期寫在 EPS 表下；Koyfin 週二到週六才抓，週日、週一功課頁用前一份。
