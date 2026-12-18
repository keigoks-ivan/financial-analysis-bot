/* home-card.js — 市況主控台卡片（首頁與 /market/ 共用）
 * 資料：state.json 的 home_card（schema market-home-card-v1），由 scripts/build_market_state.py 產生。
 * 本檔只負責呈現，不算數字。對外介面 window.MarketHomeCard：
 *   isValid(card)                      是否為可渲染的 home_card
 *   renderHeadline(card)               ① 一句結論＋一行日期（renderDates 只出日期那一行）
 *   renderGroups(card)                 ② 依主張分組的證據
 *   renderMomentum(card)               ③ 資產動能 2×2
 *   renderWarnings(card)               今天的新警訊（2026-12-18 取代警戒度分數）
 *   renderGauges(card, opts)           ④ 儀表：「現在」「接下來一個月」
 *   renderAll(card, opts)              ①～④ 全部
 *   bind(container)                    儀表卡點擊導頁（卡片可能包在 <a> 內，所以用 data-href）
 * opts.spark：儀表卡內放 sparkline 掛載點（首頁用）；opts.nowOnly：只畫「現在」那組（首頁用，2026-12-18）；opts.detail：顯示儀表的補充說明（/market/ 用）。
 */
(function (global) {
  "use strict";

  // 2026-12-08 美術改版 D（深藍典藏）：只用站頭定義的 --imq-* 變數（後備值是 D 的值）。卡片樣式只在這裡定一份，
  // 首頁與 /market/ 長得一樣（字級、編號、顏色照樣板 #d-home 的四個判讀）；首頁只另外放大一句結論與調整區塊間距。
  var CSS = [
    ".hc{--hc-text:var(--imq-ink,#0c1a30);--hc-sec:var(--imq-ink2,#4c5a72);--hc-muted:var(--imq-ink3,#8590a3);",
    "--hc-soft:var(--imq-zebra,#faf6ec);--hc-line:var(--imq-line,#e3dccd);--hc-accent:var(--imq-navy,#0a1d3b);",
    "--hc-card:var(--imq-surface,#fffdf8);--hc-num:var(--imq-f-num,'IBM Plex Mono',monospace);--hc-display:var(--imq-f-display,'Noto Serif TC',serif);",
    "--hc-sh:var(--imq-sh,0 1px 2px rgba(10,29,59,.05),0 10px 30px rgba(10,29,59,.07));color:var(--hc-text)}",
    ".hc *{min-width:0}",
    ".hc-nb{display:inline-block}",
    ".hc-head{margin:0 0 .9rem}",
    ".hc-headline{font-family:var(--hc-display);font-size:1.05rem;font-weight:700;line-height:1.6;margin:0;max-width:60ch;color:var(--hc-accent)}",
    ".hc-dates{font-family:var(--hc-num);font-size:12px;color:var(--hc-muted);margin-top:.25rem;letter-spacing:.02em}",
    ".hc-dates b{font-weight:600;color:var(--hc-sec)}",
    ".hc-groups{counter-reset:hcg;display:grid;grid-template-columns:minmax(0,1fr);gap:18px;margin:.4rem 0 1.1rem}",
    "@media(min-width:640px){.hc-groups{grid-template-columns:repeat(2,minmax(0,1fr))}}",
    "@media(min-width:1100px){.hc-groups{grid-template-columns:repeat(auto-fit,minmax(240px,1fr))}.hc-claim{min-height:3em}}",
    ".hc-group{counter-increment:hcg;background:var(--hc-card);border:1px solid var(--hc-line);border-top:3px solid var(--hc-accent);border-radius:6px;",
    "box-shadow:var(--hc-sh);padding:20px 22px 12px}",
    ".hc-group::before{content:counter(hcg,decimal-leading-zero);display:block;font-family:var(--hc-num);font-size:12px;font-weight:500;",
    "letter-spacing:.1em;line-height:1.4;color:var(--imq-brass-ink,#9a7430);margin-bottom:6px}",
    ".hc-claim{font-family:var(--hc-display);font-size:17.5px;font-weight:700;line-height:1.5;margin:0 0 12px;color:var(--hc-accent)}",
    ".hc-line{display:grid;grid-template-columns:minmax(0,1fr) auto;column-gap:10px;row-gap:2px;align-items:baseline;padding:10px 0;",
    "border-top:1px solid var(--hc-line);font-size:12.5px;line-height:1.5;color:var(--hc-sec)}",
    ".hc-line .l{font-weight:500}",
    ".hc-line .v{font-family:var(--hc-num);font-size:15.5px;font-weight:600;color:var(--hc-text);text-align:right;white-space:nowrap}",
    ".hc-line .b{grid-column:1/-1;display:flex;align-items:center;gap:10px;margin-top:1px}",
    ".hc-line .bar{flex:1 1 auto;height:4px;background:var(--imq-track,#e8e1d2);border-radius:2px;position:relative}",
    ".hc-line .bar i{position:absolute;left:0;top:0;bottom:0;width:calc(var(--p)*1%);border-radius:2px;background:linear-gradient(90deg,var(--imq-navy2,#132f5c),var(--imq-navy,#0a1d3b))}",
    ".hc-line .bar i::after{content:\"\";position:absolute;right:-1px;top:-3px;width:2px;height:10px;background:var(--imq-brass,#b8924a)}",
    ".hc-line .bp{font-family:var(--hc-num);font-size:11.5px;color:var(--hc-muted);min-width:2.6em;text-align:right;flex:none}",
    ".hc-line .p,.hc-line .r,.hc-line .h{grid-column:1/-1;color:var(--hc-muted);font-size:11.5px;line-height:1.55}",
    ".hc-sec-h{font-family:var(--hc-display);font-size:20px;font-weight:700;line-height:1.3;color:var(--hc-text);margin:0 0 14px;display:flex;flex-wrap:wrap;",
    "gap:.2rem .6rem;align-items:baseline;padding-left:14px;border-left:3px solid var(--imq-brass,#b8924a)}",
    ".hc-sec-h small{font-family:var(--hc-num);font-size:12px;font-weight:400;color:var(--hc-muted)}",
    ".hc-mom{margin:0 0 1.1rem}",
    ".hc-mom-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:18px}",
    "@media(max-width:639px){.hc-mom-grid{grid-template-columns:minmax(0,1fr)}}",
    ".hc-cell{background:var(--hc-card);border:1px solid var(--hc-line);border-radius:6px;box-shadow:var(--hc-sh);padding:14px 18px 16px}",
    ".hc-cell-t{font-size:12.5px;font-weight:700;color:var(--hc-accent);letter-spacing:.04em;margin-bottom:10px}",
    ".hc-chips{display:flex;flex-wrap:wrap;gap:6px}",
    ".hc-chip{display:inline-flex;align-items:baseline;gap:.25rem;font-size:13.5px;line-height:1.6;color:var(--hc-text);",
    "background:#fff;border:1px solid var(--hc-line);border-radius:3px;padding:1px 8px}",
    ".hc-chip i{font-style:normal;font-family:var(--hc-num);font-size:11px;color:var(--hc-muted)}",
    ".hc-tag{font-style:normal;font-size:11px;font-weight:600;line-height:1.4;padding:0 4px;border-radius:3px;border:1px solid var(--hc-accent);align-self:center}",
    ".hc-tag.on{background:var(--hc-accent);color:#fff}",
    ".hc-tag.near{background:transparent;color:var(--imq-brass-ink,#9a7430);border-color:var(--imq-brass2,#d9bd84)}",
    ".hc-none{font-size:12px;color:var(--hc-muted)}",
    ".hc-mom-note{font-size:12px;color:var(--hc-muted);line-height:1.55;margin-top:10px}",
    ".hc-warn{margin:0 0 28px}.hc-warn>p{margin:0;font-family:var(--hc-display);font-size:17px;font-weight:700;line-height:1.6;color:var(--hc-accent)}",
    ".hc-warn ul{list-style:none;margin:10px 0 0;padding:0;display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,18rem),1fr));gap:14px}",
    ".hc-warn li{background:var(--hc-card);border:1px solid var(--hc-line);border-top:3px solid var(--imq-down,#b83a2e);border-radius:6px;box-shadow:var(--hc-sh);padding:14px 16px;font-size:14px;line-height:1.7;color:var(--hc-sec)}",
    ".hc-warn li b{display:block;font-size:15px;color:var(--hc-text)}.hc-warn .hc-g-note{margin-top:8px}.hc-warn a{color:inherit;text-decoration:underline;text-underline-offset:3px}",
    ".hc-gauges{display:grid;grid-template-columns:minmax(0,1fr);gap:28px 40px}",
    "@media(min-width:900px){.hc-gauges{grid-template-columns:minmax(0,3fr) minmax(0,2fr)}}",
    ".hc-gauges.hc-now{grid-template-columns:minmax(0,1fr)}",
    ".hc-gset-cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,10rem),1fr));gap:14px}",
    ".hc-gauge{background:var(--hc-card);border:1px solid var(--hc-line);border-top:3px solid var(--hc-accent);border-radius:6px;",
    "box-shadow:var(--hc-sh);padding:14px 16px 12px;display:flex;flex-direction:column;gap:3px;transition:border-color .15s,transform .15s}",
    ".hc-gauge[data-href]{cursor:pointer}.hc-gauge[data-href]:hover{border-color:var(--imq-brass,#b8924a);transform:translateY(-2px)}",
    ".hc-g-name{font-size:12px;color:var(--hc-muted)}",
    ".hc-g-val{font-family:var(--hc-display);font-size:14px;font-weight:700;color:var(--hc-accent);line-height:1.35}",
    ".hc-g-val b{font-family:var(--hc-num);font-size:26px;font-weight:500;letter-spacing:-.01em}",
    ".hc-g-val span{font-size:14px;font-weight:700;color:var(--hc-sec)}",
    ".hc-g-note{font-size:12px;line-height:1.6;color:var(--hc-muted)}",
    ".hc-g-detail{font-size:12px;line-height:1.6;color:var(--hc-sec)}",
    ".hc-spark{display:block;width:100%;line-height:0;margin-top:.2rem}.hc-spark svg{display:block;width:100%;height:28px}",
    ".hc-old{font-size:.68rem;color:var(--hc-muted);margin-left:.4rem;font-weight:400}"
  ].join("");

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c];
    });
  }
  function md(d) {
    var m = /^\d{4}-(\d{2})-(\d{2})/.exec(String(d || ""));
    return m ? m[1] + "-" + m[2] : "";
  }
  function injectCss() {
    if (document.getElementById("hc-style")) return;
    var s = document.createElement("style");
    s.id = "hc-style";
    s.textContent = CSS;
    document.head.appendChild(s);
  }
  function isValid(card) {
    return !!(card && card.schema === "market-home-card-v1" && card.headline);
  }

  function renderDates(card) {
    var dates = [];
    if (card.data_as_of) dates.push("資料 " + md(card.data_as_of));
    if (card.read_as_of && card.read_as_of !== card.data_as_of && !card.read_expired) dates.push("判讀 " + md(card.read_as_of));
    return '<div class="hc-dates">' + esc(dates.join(" · ")) +
      (card.read_expired ? (dates.length ? " · " : "") + "判讀已過期，顯示機械摘要" : "") + "</div>";
  }
  // 中文大標按詞組斷行（規格「中文大標按詞組斷行」）：全形逗號、冒號、問號、分號、驚嘆號之後切開，全形左括號之前切開，
  // 每段包一個 inline-block。只加標籤不改字；切不出兩段就照原樣。不用 regex lookbehind，舊版 Safari 才不會整支 script 解析失敗。
  function phraseHtml(s) {
    var t = String(s == null ? "" : s), parts = [], cur = "", i, c;
    for (i = 0; i < t.length; i++) {
      c = t.charAt(i);
      if (c === "（" && cur) { parts.push(cur); cur = ""; }
      cur += c;
      if ("，：？；！".indexOf(c) >= 0) { parts.push(cur); cur = ""; }
    }
    if (cur) parts.push(cur);
    if (parts.length < 2) return esc(t);
    return parts.map(function (x) { return '<span class="hc-nb">' + esc(x) + "</span>"; }).join("");
  }
  function renderHeadline(card) {
    return '<div class="hc-head"><p class="hc-headline">' + phraseHtml(card.headline) + "</p>" + renderDates(card) + "</div>";
  }

  function renderLine(l) {
    var h = '<div class="hc-line"' + (l.hint ? ' title="' + esc(l.hint) + '"' : "") + ">" +
      '<span class="l">' + esc(l.label) + "</span>" +
      '<span class="v">' + esc(l.value_text) + "</span>";
    if (l.read_value_text && l.read_value_text !== l.value_text) {
      h += '<span class="r">（判讀時 ' + esc(l.read_value_text) + "）</span>";
    }
    var pc = l.pct_1y;
    if (typeof pc === "number" && isFinite(pc)) {   // 舊 json 沒有 pct_1y：只顯示下面那句文字
      pc = Math.max(0, Math.min(100, Math.round(pc)));
      h += '<div class="b" role="img" aria-label="近一年位置 ' + pc + '%"><span class="bar" style="--p:' + pc + '"><i></i></span><span class="bp">' + pc + "%</span></div>";
    }
    if (l.position_text) h += '<span class="p">' + esc(l.position_text) + "</span>";
    return h + "</div>";
  }
  function renderGroups(card) {
    var groups = card.groups || [];
    if (!groups.length) return "";
    return '<div class="hc-groups">' + groups.map(function (g) {
      return '<div class="hc-group"><p class="hc-claim">' + esc(g.claim) + "</p>" +
        (g.lines || []).map(renderLine).join("") + "</div>";
    }).join("") + "</div>";
  }

  function renderChip(it) {
    var title = [];
    if (it.change && it.change.text) title.push(it.change.text);
    if (it.streak_days != null) title.push("在這格 " + it.streak_days + " 個交易日" + (it.streak_capped ? "以上" : ""));
    var tag = "";
    if (it.change) {
      tag = it.change.status === "confirmed" ? '<em class="hc-tag on">已確認</em>' : '<em class="hc-tag near">未站穩</em>';
    }
    return '<span class="hc-chip" title="' + esc(title.join("；")) + '">' + esc(it.label) +
      (it.ticker ? " <i>" + esc(it.ticker) + "</i>" : "") + tag + "</span>";
  }
  function renderMomentum(card) {
    var m = card.momentum;
    if (!m || !m.cells) return "";
    var order = ["strong_up", "strong_down", "weak_up", "weak_down"];
    var stale = m.as_of && card.data_as_of && m.as_of < card.data_as_of;
    var head = '<div class="hc-sec-h">資產動能' + (stale ? "<small>動能到 " + esc(md(m.as_of)) + "</small>" : "") + "</div>";
    var cells = order.map(function (k) {
      var c = m.cells[k];
      if (!c) return "";
      var items = c.items || [];
      return '<div class="hc-cell" data-cell="' + k + '"><div class="hc-cell-t">' + esc(c.title) + "</div>" +
        (items.length ? '<div class="hc-chips">' + items.map(renderChip).join("") + "</div>" : '<span class="hc-none">—</span>') + "</div>";
    }).join("");
    return '<div class="hc-mom">' + head + '<div class="hc-mom-grid">' + cells + "</div>" +
      (m.note ? '<div class="hc-mom-note">' + esc(m.note) + "</div>" : "") + "</div>";
  }

  function renderGauge(g, opts) {
    var href = g.href ? (g.href.charAt(0) === "#" ? "/" + g.href : g.href) : "";
    return '<div class="hc-gauge" data-key="' + esc(g.key) + '"' + (href ? ' data-href="' + esc(href) + '"' : "") + ">" +
      '<div class="hc-g-name">' + esc(g.name) + "</div>" +
      '<div class="hc-g-val"><b>' + esc(g.value_text) + "</b>" + (g.label ? " <span>" + esc(g.label) + "</span>" : "") + "</div>" +
      (opts.spark && /^(stress|risk_gauge)$/.test(g.key) ? '<span class="hc-spark" data-spark="' + esc(g.key) + '"></span>' : "") +
      (g.note ? '<div class="hc-g-note">' + esc(g.note) + "</div>" : "") +
      (g.detail && opts.detail ? '<div class="hc-g-detail">' + esc(g.detail) + "</div>" : "") +
      "</div>";
  }
  function renderGauges(card, opts) {
    opts = opts || {};
    var g = card.gauges;
    if (!g) return "";
    function set(title, list) {
      if (!list || !list.length) return "";
      return "<div><div class=\"hc-sec-h\">" + esc(title) + '</div><div class="hc-gset-cards">' +
        list.map(function (x) { return renderGauge(x, opts); }).join("") + "</div></div>";
    }
    var inner = set("現在", g.now) + (opts.nowOnly ? "" : set("接下來一個月", g.next_month));
    return inner ? '<div class="hc-gauges' + (opts.nowOnly ? " hc-now" : "") + '">' + inner + "</div>" : "";
  }

  function renderWarnings(card) {
    var w = card.new_warnings;
    if (!w) return "";
    return '<div class="hc-warn"><div class="hc-sec-h">今天的新警訊</div><p>' + esc(w.headline) + "</p>" +
      (w.items && w.items.length ? "<ul>" + w.items.map(function (i) {
        return "<li><b>" + esc(i.title) + "</b>" + esc(i.text) + "</li>";
      }).join("") + "</ul>" : "") +
      '<div class="hc-g-note">' + esc(w.note) + ' <a href="' + esc(w.href) + '">看全部訊號</a></div></div>';
  }

  function renderAll(card, opts) {
    injectCss();
    return '<div class="hc">' + renderHeadline(card) + renderGroups(card) + renderMomentum(card) + renderWarnings(card) + renderGauges(card, opts) + "</div>";
  }

  function bind(container) {
    if (!container || container.__hcBound) return;
    container.__hcBound = true;
    container.addEventListener("click", function (ev) {
      var c = ev.target.closest && ev.target.closest(".hc-gauge[data-href]");
      if (!c || !container.contains(c)) return;
      ev.preventDefault();
      ev.stopPropagation();
      var h = c.getAttribute("data-href");
      if (h.indexOf("/#") === 0 && location.pathname === "/") {
        var t = document.querySelector(h.slice(1));
        if (t) { t.scrollIntoView({ behavior: "smooth", block: "start" }); return; }
      }
      location.href = h;
    });
  }

  injectCss();
  global.MarketHomeCard = {
    isValid: isValid, phraseHtml: phraseHtml, renderDates: renderDates, renderHeadline: renderHeadline, renderGroups: renderGroups,
    renderMomentum: renderMomentum, renderWarnings: renderWarnings, renderGauges: renderGauges, renderAll: renderAll, bind: bind
  };
})(window);
