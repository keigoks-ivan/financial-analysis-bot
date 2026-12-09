/* imq-dash-links.js — 選股類頁面：股票代號本身連到個股儀表板（/stock-dash/?t=<代號>）。2026-12-09 起（持有人拍板）：
 * 代號沒有連結就把代號包成連結；代號本身是一般連結（連 DD、外站）就改連儀表板；代號所在的連結是頁面按鈕（href 是 # 或 javascript:）
 * 或連結裡還有別的字，才照舊在後面補一個「儀表板」小連結。
 * 只替「有儀表板」的代號加連結。名單 /stock-dash/tickers.json（代號陣列）由 deploy-pages.yml 部署時
 * 用 scripts/build_stock_dash_all.py --write-tickers 產生（同 load_tickers() 來源，不進 git）。
 * 規則：文字節點「整段就是代號」才處理（不動句子裡的字）；該處已有儀表板連結就跳過；單字母代號不加（欄位標頭易誤判）。
 * 頁面動態重繪（分頁切換、fetch 後填表）用 MutationObserver 補。名單讀不到就什麼都不做。 */
(function () {
  if (window.__imqDashLinks) return;
  window.__imqDashLinks = true;
  var SKIP = /^(SCRIPT|STYLE|OPTION|SELECT|TEXTAREA|SVG|TITLE|BUTTON|TH|THEAD|CODE|PRE|NOSCRIPT|INPUT|LABEL)$/;
  var TK = /^[A-Z][A-Z0-9.\-]{1,9}$/, DIGITS = /^\d{4,6}[A-Z]?$/;
  var set = {}, ready = false, busy = false, timer = null;
  function get(u) { return fetch(u, { cache: 'no-cache' }).then(function (r) { if (!r.ok) throw 0; return r.json(); }).catch(function () { return null; }); }
  function css() {
    var s = document.createElement('style');
    s.textContent = '.imq-dash-lnk{font-size:.7rem;font-weight:400;margin-left:.3em;color:var(--muted,#6b7280);text-decoration:none;white-space:nowrap}.imq-dash-lnk:hover{text-decoration:underline}.imq-dash-tk{color:inherit;text-decoration:underline dotted;text-underline-offset:2px}.imq-dash-tk:hover{text-decoration-style:solid}';
    document.head.appendChild(s);
  }
  var CODE_NAME = /^(\d{4,6}[A-Z]?)\s+[^\s\d][^\d]{0,24}$/;
  function twCode(c) { var k = [c + '.TW', c + '.TWO']; for (var i = 0; i < k.length; i++) if (set[k[i]]) return k[i]; return null; }
  function resolve(txt, el) {
    if (TK.test(txt)) return set[txt] ? txt : null;
    var m = CODE_NAME.exec(txt); if (m) return twCode(m[1]);   // 「2466 冠西電」整段
    if (DIGITS.test(txt) && el && el.tagName === 'TD') {        // 表格裡單獨一格代號，旁邊那格是中文名
      var nx = el.nextElementSibling; if (nx && /^[\u4e00-\u9fff*A-Za-z\-\s]{2,12}$/.test(nx.textContent.trim()) && /[\u4e00-\u9fff]/.test(nx.textContent)) return twCode(txt);
    }
    if (DIGITS.test(txt) && el && (/^(B|STRONG|A)$/.test(el.tagName) || /tk|tick|code/i.test(el.className || ''))) {
      var c = [txt + '.TW', txt + '.TWO']; for (var i = 0; i < c.length; i++) if (set[c[i]]) return c[i];
    }
    return null;
  }
  function hasDash(n) { return n && n.nodeType === 1 && ((n.tagName === 'A' && /\/stock-dash\//.test(n.getAttribute('href') || '')) || (n.querySelector && n.querySelector('a[href*="/stock-dash/"]'))); }
  function scan() {
    if (!ready || busy) return; busy = true;
    try {
      var w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, null), n, hits = [];
      while ((n = w.nextNode())) {
        var t = n.nodeValue.trim(); if (t.length < 2 || t.length > 40) continue;
        var p = n.parentNode, bad = false;
        for (var e = p; e && e !== document.body; e = e.parentNode) { if (SKIP.test(e.tagName) || (e.classList && (e.classList.contains('imq-nav-root') || e.classList.contains('imq-dash-lnk') || e.classList.contains('imq-dash-tk')))) { bad = true; break; } }
        if (bad) continue;
        var code = resolve(t, p); if (!code) continue;
        hits.push([n, p, code]);
      }
      hits.forEach(function (h) {
        var n = h[0], p = h[1], code = h[2], anchor = n;
        // 外面包著 a／b／strong 且該元素只含這段代號：連結放在包裝元素後面
        var up = p; while (up && /^(A|B|STRONG|SPAN)$/.test(up.tagName) && up.textContent.trim() === n.nodeValue.trim() && up.parentNode && up.parentNode !== document.body) { anchor = up; up = up.parentNode; }
        for (var e = p; e && e !== document.body; e = e.parentNode) { if (e.tagName === 'A' && /\/stock-dash\//.test(e.getAttribute('href') || '')) return; }
        var sib = anchor.nextSibling; while (sib && sib.nodeType === 3 && !sib.nodeValue.trim()) sib = sib.nextSibling;
        if (hasDash(sib) || (sib && sib.nodeType === 1 && sib.classList.contains('imq-dash-lnk'))) return;
        if (anchor.parentNode && anchor.parentNode.tagName === 'TD' && hasDash(anchor.parentNode) ) return;
        var url = '/stock-dash/?t=' + encodeURIComponent(code), own = null;
        for (var e2 = p; e2 && e2 !== document.body; e2 = e2.parentNode) { if (e2.tagName === 'A') { own = e2; break; } }
        if (own) {
          var href = own.getAttribute('href') || '';
          if (own.textContent.trim() === n.nodeValue.trim() && href && href.charAt(0) !== '#' && !/^javascript:/i.test(href)) {
            own.setAttribute('href', url); own.removeAttribute('target'); return;   // 代號本身的一般連結改連儀表板
          }
          var a = document.createElement('a'); a.className = 'imq-dash-lnk'; a.href = url; a.textContent = '儀表板';
          anchor.parentNode.insertBefore(a, anchor.nextSibling);
          return;
        }
        var w2 = document.createElement('a'); w2.className = 'imq-dash-tk'; w2.href = url;
        n.parentNode.insertBefore(w2, n); w2.appendChild(n);   // 代號沒有連結：代號本身包成連結
      });
    } finally { busy = false; }
  }
  function later() { clearTimeout(timer); timer = setTimeout(scan, 250); }
  function start() {
    get('/stock-dash/tickers.json').then(function (r) {
      if (Array.isArray(r)) r.forEach(function (k) { set[String(k).trim()] = 1; });
      if (!Object.keys(set).length) return;
      css(); ready = true; scan();
      new MutationObserver(function (m) { if (!busy) later(); }).observe(document.body, { childList: true, subtree: true });
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();
