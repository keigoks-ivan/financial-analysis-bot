/* 財報日報的共用版面（所有 earnings_YYYY-MM-DD.html 都載入）。
   文章內容不動，只重排：最上面總表、每家公司先看重點、細節收起來、白話標籤、手機表格改直式。
   沒有 JS 時頁面維持原樣。 */
(function () {
  'use strict';
  var C = document.querySelector('.container');
  if (!C || !document.querySelector('.company-card')) return;
  document.body.classList.add('er3');

  var WORD = { BEAT: '超預期', MISS: '不如預期', INLINE: '符合預期', 'IN-LINE': '符合預期', RAISE: '上調', RAISED: '上調',
    MAINTAIN: '維持', MAINTAINED: '維持', REAFFIRM: '維持', LOWER: '下調', LOWERED: '下調', CUT: '下調', INITIATE: '首次給出', NEW: '首次給出' };
  var WORD_RE = /\b(BEAT|MISS|IN-LINE|INLINE|RAISED|RAISE|MAINTAINED|MAINTAIN|REAFFIRM|LOWERED|LOWER|CUT|INITIATE)\b/g;
  var H4 = { 'stock reaction': '股價反應', 'earnings call重點': '法說會重點', 'earnings call 重點': '法說會重點', 'earnings call': '法說會重點' };
  var TL = { 'implication': '對投資的意義', '可證偽': '什麼情況代表看錯', '跨日比較': '跟前幾天比', '上下游一致性': '上下游對照' };
  var SEC = { s1: '各公司重點', s2: '產業趨勢', s3: '贏家與輸家', s4: '看起來矛盾的地方', s5: '總結' };

  function txt(el) { return (el && el.textContent || '').replace(/\s+/g, ' ').trim(); }
  function el(tag, cls, html) { var e = document.createElement(tag); if (cls) e.className = cls; if (html != null) e.innerHTML = html; return e; }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function plain(s) { return s.replace(WORD_RE, function (w) { return WORD[w] || w; }); }
  function eachText(root, fn) {
    var w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, null), n, list = [];
    while ((n = w.nextNode())) list.push(n);
    list.forEach(fn);
  }
  function wrapRest(parent, from, label, open) {
    if (!from) return null;
    var d = el('details', 'er-more'); if (open) d.open = true;
    d.appendChild(el('summary', null, label));
    parent.insertBefore(d, from);
    var n = from; while (n) { var nx = n.nextSibling; d.appendChild(n); n = nx; }
    return d;
  }

  /* 1. 拿掉「（§1／§4矛盾1）」這類章節代號；標題去掉 §N */
  eachText(C, function (n) {
    var v = n.nodeValue, v2 = v.replace(/[（(]\s*§[^）)]{0,40}[）)]/g, '');
    if (v2 !== v) n.nodeValue = v2;
  });
  /* 內文常見英文術語換白話（新文章規格已要求白話，這段主要照顧舊文章） */
  var PROSE = [[/\bbeat\s*[+＋]\s*raise\b/gi, '超預期又上調財測'], [/\bguidance\b/gi, '財測'], [/\bguides?\b/gi, '財測'],
    [/\bbeats?\b/gi, '超預期'], [/\bmiss(es)?\b/gi, '不如預期'], [/\bin-?line\b/gi, '符合預期'], [/\bslight(ly)?\b/gi, '小幅'], [/\bflat\b/gi, '持平'], [/\bYoY\b/g, '年增'], [/\bQoQ\b/g, '季增']];
  eachText(C, function (n) {
    if (n.parentNode.closest('code, .ticker')) return;
    var v = n.nodeValue, v2 = v;
    PROSE.forEach(function (x) { v2 = v2.replace(x[0], x[1]); });
    if (v2 !== v) n.nodeValue = v2;
  });
  [].forEach.call(C.querySelectorAll('h2[id]'), function (h) {
    if (SEC[h.id]) h.textContent = SEC[h.id]; else h.textContent = txt(h).replace(/^§\s*\d+\s*/, '');
  });

  /* 2. 燈號與表格標籤改白話 */
  [].forEach.call(C.querySelectorAll('.stat-chip, .tag'), function (c) {
    eachText(c, function (n) { n.nodeValue = plain(n.nodeValue); });
  });
  [].forEach.call(C.querySelectorAll('.company-card h4'), function (h) {
    var k = txt(h).toLowerCase(); if (H4[k]) h.textContent = H4[k];
  });
  [].forEach.call(C.querySelectorAll('.tl'), function (t) {
    var k = txt(t).toLowerCase(); if (TL[k]) t.textContent = TL[k];
  });
  [].forEach.call(C.querySelectorAll('strong'), function (s) {
    var t = txt(s);
    if (/^→?\s*implication\s*[:：]?$/i.test(t)) s.textContent = '對投資的意義：';
    else if (/^可證偽(條件)?\s*[:：]$/.test(t)) s.textContent = '什麼情況代表看錯：';
    else if (/^cross-day\s*驗證\s*[:：]$/i.test(t)) s.textContent = '跟前幾天比：';
  });
  var meta = C.querySelector('.report-meta');
  if (meta) meta.textContent = txt(meta).replace(/(\d+)\s*companies analyzed/i, '$1 家公司').replace(/\s*·\s*/g, '｜');

  /* 3. 每家公司：抓燈號，做總表；細節收起來 */
  var rows = [];
  [].forEach.call(C.querySelectorAll('.company-card'), function (card, i) {
    var tk = txt(card.querySelector('.ticker')), parts = tk.split(/\s*[·・|｜]\s*/);
    var code = (parts[0] || tk).trim(), name = parts.slice(1).join(' ').trim();
    card.id = card.id || ('co-' + code.replace(/[^A-Za-z0-9.]/g, '') + '-' + i);
    var r = { id: card.id, code: code, name: name, eps: null, rev: null, guide: null, px: null };
    var strip = card.querySelector('.stat-strip');
    if (strip) {
      [].forEach.call(strip.querySelectorAll('.stat-chip'), function (c) {
        var k = txt(c.querySelector('.k')), v = txt(c).slice(k.length).trim();
        var tone = /\bgood\b/.test(c.className) ? 'up' : /\bbad\b/.test(c.className) ? 'down' : 'mid';
        var cell = { v: v, t: tone };
        // 台股第三格是「展望」，公司沒給時改放「N 月營收」，要先於一般營收判斷
        if (/EPS/i.test(k)) r.eps = cell;
        else if (/指引|財測|展望|guid/i.test(k) || /\d+\s*月營收/.test(k)) { if (/月營收/.test(k)) cell.v = k + ' ' + v; r.guide = cell; }
        else if (/營收|revenue/i.test(k)) r.rev = cell; else if (/股價|price/i.test(k)) r.px = cell;
      });
    } else {
      [].forEach.call(card.querySelectorAll('table tbody tr'), function (tr) {
        var tag = tr.querySelector('.tag'); if (!tag) return;
        var lab = txt(tr.cells[0]), cl = tag.className, tone = /beat|raise/.test(cl) ? 'up' : /miss|lower/.test(cl) ? 'down' : 'mid';
        var cell = { v: txt(tag), t: tone };
        if (!r.guide && /raise|maintain|lower/.test(cl)) r.guide = cell;
        else if (!r.eps && /EPS/i.test(lab)) r.eps = cell;
        else if (!r.rev && /營收|revenue|sales/i.test(lab)) r.rev = cell;
      });
    }
    if (!r.px) {
      var mv = card.querySelector('.meta-right .stock-move') || card.querySelector('.stock-move');
      if (mv) r.px = { v: txt(mv), t: /down/.test(mv.className) ? 'down' : /up/.test(mv.className) ? 'up' : 'mid' };
    }
    rows.push(r);
    var tkEl = card.querySelector('.ticker');
    if (tkEl && name) tkEl.innerHTML = '<span class="er-tk">' + esc(code) + '</span><span class="er-nm">' + esc(name) + '</span>';

    /* 卡片：只留標題、燈號、一句重點，其餘收起來（數字已在最上面總表） */
    var start = (card.querySelector('.bottom-line') || strip || card.querySelector('.company-header')).nextElementSibling;
    wrapRest(card, start, '看完整數字、法說會、分析師看法');
  });

  function cell(c, l) { return c ? '<td data-l="' + l + '" class="t-' + c.t + '"><span class="er-dot"></span>' + esc(c.v) + '</td>' : '<td data-l="' + l + '" class="t-na">–</td>'; }
  var hdr = C.querySelector('.report-header');
  if (hdr && rows.length) {
    var box = el('section', 'er-board');
    var TW = /\/earnings\/tw\//.test(location.pathname), G = TW ? '展望' : '財測';
    box.innerHTML = '<h2 class="er-h">今天這 ' + rows.length + ' 家</h2><p class="er-note">點一列跳到那家公司。' +
      (TW ? '綠色＝比去年同期或上一季好，紅色＝變差；展望沒給時改看最新月營收。' : '綠色＝比預期好，紅色＝比預期差。') + '</p>' +
      '<div class="er-scroll"><table class="er-tab"><thead><tr><th>公司</th><th>EPS</th><th>營收</th><th>' + G + '</th><th>股價</th></tr></thead><tbody>' +
      rows.map(function (r) {
        return '<tr data-go="' + esc(r.id) + '" tabindex="0"><td class="er-co"><b>' + esc(r.code) + '</b>' + (r.name ? '<span>' + esc(r.name) + '</span>' : '') + '</td>' +
          cell(r.eps, 'EPS') + cell(r.rev, '營收') + cell(r.guide, G) + cell(r.px, '股價') + '</tr>';
      }).join('') + '</tbody></table></div>';
    hdr.parentNode.insertBefore(box, hdr.nextSibling);
    box.addEventListener('click', function (e) {
      var tr = e.target.closest('tr[data-go]'); if (tr) document.getElementById(tr.dataset.go).scrollIntoView({ behavior: 'smooth', block: 'start' });
    });
    box.addEventListener('keydown', function (e) {
      var tr = e.target.closest('tr[data-go]'); if (tr && e.key === 'Enter') document.getElementById(tr.dataset.go).scrollIntoView({ behavior: 'smooth', block: 'start' });
    });
  }
  /* 標題上方小字、章節序號、說明框 */
  var h1 = C.querySelector('.report-header h1'), dm = location.pathname.match(/(\d{4}-\d{2}-\d{2})/);
  if (h1) { var ov = el('div', 'er-over', '財報日報' + (dm ? ' · ' + dm[1] : '')); h1.parentNode.insertBefore(ov, h1); }
  [].forEach.call(C.querySelectorAll('h2[id]'), function (h, i) {
    var t = h.textContent; h.innerHTML = '<span class="n">' + (i < 9 ? '0' : '') + (i + 1) + '</span>' + esc(t);
  });
  [].forEach.call(document.querySelectorAll('body > details'), function (d) {
    if (/第一次讀/.test(txt(d.querySelector('summary')))) d.classList.add('er-primer');
  });
  var lede = C.querySelector('.report-lede > strong');
  if (lede && /核心發現/.test(lede.textContent)) lede.textContent = '今天重點';

  /* 4. 目錄改成一排按鈕 */
  var toc = C.querySelector('.toc');
  if (toc) {
    var links = [].map.call(C.querySelectorAll('h2[id]'), function (h) { var lb = h.querySelector('.n') ? h.lastChild.textContent : txt(h); return '<a href="#' + h.id + '">' + esc(lb) + '</a>'; });
    toc.className = 'er-toc'; toc.innerHTML = links.join('');
    if (box) box.parentNode.insertBefore(toc, box.nextSibling);
  }

  /* 5. 產業趨勢：先看「趨勢」與「對投資的意義」，證據收起來 */
  [].forEach.call(C.querySelectorAll('ul.trend-list'), function (ul) {
    var lis = [].slice.call(ul.children), keep = [], hide = [];
    lis.forEach(function (li) {
      var k = txt(li.querySelector('.tl'));
      (k === '趨勢' || /意義/.test(k) || li.classList.contains('impl') ? keep : hide).push(li);
    });
    if (!hide.length || !keep.length) return;
    var d = el('details', 'er-more er-in'), s = el('summary', null, '看細節與推論（' + hide.length + ' 點）'), inner = el('ul', 'trend-list');
    d.appendChild(s); hide.forEach(function (li) { inner.appendChild(li); }); d.appendChild(inner);
    var li = el('li', 'er-li'); li.appendChild(d); ul.insertBefore(li, keep[0].nextSibling);
  });

  /* 5b. 舊格式產業趨勢（小標題＋段落）：每個小標題下只留「趨勢」「意義」，其餘收起來 */
  var s2 = document.getElementById('s2');
  if (s2 && !C.querySelector('ul.trend-list')) {
    var groups = [], g = null, n = s2.nextElementSibling;
    while (n && n.tagName !== 'H2') {
      if (n.tagName === 'H3') { g = { h: n, items: [] }; groups.push(g); }
      else if (g) g.items.push(n);
      n = n.nextElementSibling;
    }
    groups.forEach(function (gr) {
      var keep = [], hide = [];
      gr.items.forEach(function (x) {
        var lead = txt(x.querySelector(':scope > strong:first-child'));
        (x.tagName === 'P' && /^(趨勢|對投資的意義)/.test(lead) ? keep : hide).push(x);
      });
      if (!hide.length || !keep.length) return;
      var d = el('details', 'er-more er-in'); d.appendChild(el('summary', null, '看細節與推論'));
      keep[0].parentNode.insertBefore(d, keep[0].nextSibling);
      hide.forEach(function (x) { d.appendChild(x); });
      keep.slice(1).forEach(function (x) { d.parentNode.insertBefore(x, d.nextSibling); });
    });
  }

  /* 6. 矛盾段：先看標題與意義，說明收起來 */
  [].forEach.call(C.querySelectorAll('.contradiction'), function (b) {
    var ps = [].filter.call(b.children, function (x) { return x.tagName === 'P' && !x.classList.contains('implication'); });
    if (!ps.length) return;
    var d = el('details', 'er-more er-in'); d.appendChild(el('summary', null, '看說明'));
    b.insertBefore(d, ps[0]); ps.forEach(function (p) { d.appendChild(p); });
    var imp = b.querySelector('.implication'); if (imp) b.insertBefore(imp, d);
  });

  /* 7. 製作過程的對帳說明收到最下面 */
  [].forEach.call(C.querySelectorAll('p'), function (p) {
    if (!/完整性對帳|覆核模式檢查|財報季狀態檔/.test(p.textContent)) return;
    var d = el('details', 'er-more er-proc'); d.appendChild(el('summary', null, '這份報告怎麼做的（查證與對帳紀錄）'));
    p.parentNode.insertBefore(d, p); d.appendChild(p);
  });

  /* 8. 手機：表格每列改直式，欄名放在值前面 */
  [].forEach.call(C.querySelectorAll('table'), function (t) {
    if (t.classList.contains('er-tab')) return;
    var heads = [].map.call(t.querySelectorAll('thead th'), txt);
    if (!heads.length) return;
    t.classList.add('er-stack');
    [].forEach.call(t.querySelectorAll('tbody tr'), function (tr) {
      [].forEach.call(tr.cells, function (td, i) { if (heads[i]) td.setAttribute('data-l', heads[i]); if (i && /^[—–\-]?$/.test(txt(td))) td.className += ' er-empty'; });
    });
  });
})();
