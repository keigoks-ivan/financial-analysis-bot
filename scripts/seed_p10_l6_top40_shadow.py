"""一次性：建立 P10 美股快線舊規則對照線（shadow_lines.L6T40，2026-12-07 持有人要求）。

快線 12-05 換倉起改成「合格就續抱」；對照線從同一次換倉起照舊規則（前 40 名才續抱）另外記帳。
做法：
1. 從 git 取 12-05 換倉前的 track.json（快線換倉前的持股、股數、現金）。
2. 用 12-05 當時的成分股、跟 12-05 完整建置相同的程式重算 12-04 收盤的快線排名，先驗證：照新規則換倉的結果
   要跟 track.json 裡快線 12-05 實際換倉一模一樣（持股、排名、分數、股數），換倉前淨值要相同。
3. 驗證過才照舊規則（hold_all=False）換倉，寫成 shadow_lines.L6T40；rebalance_history 沿用快線
   12-05 以前的紀錄。12-04 以前的淨值列 nav_L6T40 = nav_L6（同一條線）；12-04 之後的列用對照線持股重算。

只能跑一次：shadow_lines 已有 L6T40 就停。
用法：python3 scripts/seed_p10_l6_top40_shadow.py [--dry-run]
"""
import copy
import json
import subprocess
import sys

import build_price_momentum as B
import p10_price_integrity as PI

EXEC = '2026-12-05'        # 12-05 換倉（週六建置）
TRADE = '2026-12-04'       # 用 12-04 收盤排名、成交
PRE_COMMIT = '64ab2d5c7c^'  # 12-05 週建置之前的 track.json
REL = 'docs/research/price-momentum/track.json'
# 12-05 建置當時的成分股（Wikipedia 2026-11-08 版；12-07 才改成 SN 取代 AES、RKT 取代 TECH）
WIKI_AT_EXEC = 'https://en.wikipedia.org/w/index.php?title=List_of_S%26P_500_companies&oldid=1384572480'


def main():
    dry = '--dry-run' in sys.argv
    state = B.load_state()
    if (state.get('shadow_lines') or {}).get(B.SHADOW_KEY):
        sys.exit('shadow_lines.L6T40 已存在，不重建')
    l6 = state['lines']['L6']
    rb = l6['rebalance_history'][-1]
    assert rb['date'] == EXEC and rb['event'] == 'rebalance', rb

    pre = json.loads(subprocess.run(['git', 'show', f'{PRE_COMMIT}:{REL}'], cwd=B.ROOT, check=True,
                                    capture_output=True, text=True).stdout)
    pre_l6 = pre['lines']['L6']
    assert pre_l6['rebalance_history'][-1]['date'] < EXEC
    assert l6['rebalance_history'][:-1] == pre_l6['rebalance_history'], '快線 12-05 以前的換倉紀錄不一致'

    # ── 12-04 收盤的快線排名（跟 build() 同一段程式） ──
    B.WIKI_URL = WIKI_AT_EXEC
    tickers, _ = B.build_universe()
    px, spy = B.download_prices_with_retry(tickers)
    px, spy = PI.cap_frame(px, TRADE), PI.cap_frame(spy, TRADE)
    assert PI.day(spy.index[-1]) == TRADE, spy.index[-1]
    rows = {}
    for t in tickers:
        try:
            c = px[t]['Close'].dropna()
        except Exception:
            continue
        if len(c) < B.MIN_CLOSES:
            continue
        base, _, sig = B.compute_ticker(c)
        if sig is not None:
            row = dict(base)
            row.update(sig)
            row['eligible'] = bool(sig['ret'] > 0 and base['above200'])
            rows[t] = row
    elig = B.build_elig(rows)
    print(f'L6 合格 {len(elig)} 檔（12-05 紀錄 {rb["eligible_count"]}）')
    if len(elig) != rb['eligible_count']:
        sys.exit('合格家數跟 12-05 紀錄不同，停')

    # ── 12-04 收盤價（未還原除息，跟 build() 相同） ──
    held = [h['ticker'] for h in pre_l6['holdings']]
    cands = [t for t in elig.head(2 * B.N_SEATS).index if t not in held]
    rpx, _ = B.download_holdings_prices(held + cands)
    price_now = {}
    for t in held + cands:
        p = PI.close_on(B._close_series(rpx, t), TRADE)
        if p is None:
            sys.exit(f'{t} 缺 {TRADE} 收盤，停')
        price_now[t] = p

    # ── 驗證：新規則重做 12-05 換倉要跟實際一樣 ──
    nav_pre, stale = B.mark_to_market(pre_l6['cash'], copy.deepcopy(pre_l6['holdings']), price_now)
    assert not stale
    row_1204 = next(r for r in state['nav_series'] if r['date'] == TRADE)
    print(f'換倉前淨值 {nav_pre:.4f}（淨值列 {row_1204["nav_L6"]}）')
    assert abs(nav_pre - row_1204['nav_L6']) < 0.006
    chk, chk_cash, _, _, _ = B.do_rebalance(nav_pre, copy.deepcopy(pre_l6['holdings']), elig, price_now, EXEC,
                                            hold_all=True)
    want = {h['ticker']: (h['rank'], h['score'], round(h['units'], 6)) for h in rb['holdings']}
    got = {h['ticker']: (h['rank'], h['score'], round(h['units'], 6)) for h in chk}
    if want != got:
        sys.exit(f'重算的 12-05 快線換倉跟實際不同，停\n  實際 {want}\n  重算 {got}')
    print('重算 12-05 快線換倉＝實際紀錄 ✓')

    # ── 舊規則換倉 ──
    holdings, cash, sells, buys, cash_seats = B.do_rebalance(
        nav_pre, copy.deepcopy(pre_l6['holdings']), elig, price_now, EXEC, hold_all=False)
    for h in holdings:
        h['eligible'] = True
    hist = copy.deepcopy(pre_l6['rebalance_history'])
    hist.append({
        'date': EXEC, 'event': 'rebalance', 'sells': sells, 'buys': buys,
        'holdings': [{'ticker': h['ticker'], 'rank': h['rank'], 'score': h['score'],
                      'units': round(h['units'], 6)} for h in holdings],
        'eligible_count': rb['eligible_count'], 'cash_seats': cash_seats, 'n_sells': len(sells),
    })
    shadow = {'cash': cash, 'holdings': holdings, 'rebalance_history': hist,
              'flags': B.compute_turnover_flags(hist), 'source_line': 'L6', 'since': EXEC,
              'hold_rule': f'合格名單前 {B.TOP_HOLD} 名才續抱（快線 12-04 改規則前的做法）'}
    print(f'舊規則 12-05：賣 {sells}、買 {buys}')
    print(f'  持股 {[(h["ticker"], h["rank"]) for h in holdings]}，現金席 {cash_seats}')

    state.setdefault('shadow_lines', {})[B.SHADOW_KEY] = shadow
    key = f'nav_{B.SHADOW_KEY}'
    for r in state['nav_series']:
        if r['date'] <= TRADE and r.get('nav_L6') is not None:
            r[key] = r['nav_L6']
    later = [r['date'] for r in state['nav_series'] if r['date'] > TRADE]
    if later:
        closes = {t: B._close_series(rpx, t) for t in [h['ticker'] for h in holdings]}
        _, rspy = B.download_holdings_prices([h['ticker'] for h in holdings])
        dates = [(d, d) for d in later]
        sv = dict(state)
        sv['lines'] = {B.SHADOW_KEY: shadow}
        new = PI.mark_rows(sv, (B.SHADOW_KEY,), closes, rspy, dates, B.KEYS)
        by = {r['date']: r for r in state['nav_series']}
        for n in new:
            by[n['date']][key] = n[key]
            p = n.get('provisional')
            if p:
                by[n['date']]['provisional'] = sorted(set(by[n['date']].get('provisional') or []) | set(p))
        for h in holdings:
            p = PI.close_on(closes.get(h['ticker']), later[-1])
            if p is not None:
                h['last_price'] = p
        print(f'12-04 之後的淨值列重算：{[(n["date"], n[key]) for n in new]}')
    B._add_deploy_notes(state)
    if dry:
        print('dry-run，不寫檔')
        return
    B._write_track(state)


if __name__ == '__main__':
    main()
