/* 原版：12-17 放小島之前的首頁，程式照原樣搬。由 mkclassic.py 產生 */
(()=>{
const HTML="\n@@NAV@@\n<section class=\"hero\">\n  <div class=\"container\">\n    <span class=\"eyebrow\">Independent Research · 操盤室主控台 · 每日更新</span>\n    <h1>InvestMQuest<span class=\"accent\">.</span> Research</h1>\n    <p class=\"sub\">獨立投資研究 —— 選股系統 × 個股與產業深度研究 × 市場狀態儀表；資料自 2000 年至今，方法公開於揭露頁。</p>\n    <div class=\"stats\">\n      <div class=\"stat\">\n        <div class=\"stat-num\" data-stat=\"dd-count\">651+</div>\n        <div class=\"stat-label\">個股 DD</div>\n      </div>\n      <div class=\"stat\">\n        <div class=\"stat-num\" data-stat=\"id-count\">189+</div>\n        <div class=\"stat-label\">產業 ID</div>\n      </div>\n      <div class=\"stat\">\n        <div class=\"stat-num\">8</div>\n        <div class=\"stat-label\">總經報告</div>\n      </div>\n      <div class=\"stat\">\n        <div class=\"stat-num\">10+</div>\n        <div class=\"stat-label\">量化系統</div>\n      </div>\n      <div class=\"stat\">\n        <div class=\"stat-num\">三軌</div>\n        <div class=\"stat-label\">選股架構</div>\n      </div>\n    </div>\n  </div>\n</section>\n<section class=\"horizon-strip\">\n  <div class=\"container\">\n    <a class=\"hz-head solo\" id=\"hzHead\" href=\"/horizon/\">\n      <span class=\"hz-tag\">CEO 關注清單</span>\n      <span>公司該看的事，照時間遠近排好：未來 2–5 年、60 天內、今天要處理</span>\n      <span class=\"hz-arrow\">&rarr;</span>\n    </a>\n    <ol class=\"hz-top\" id=\"hzTop\" hidden></ol>\n  </div>\n</section>\n<section class=\"simplicity-strip\">\n  <div class=\"container\">\n    <a href=\"/simplicity.html\">\n      <span class=\"ss-tag\">大道至簡</span>\n      <span>全站方法總裁決：如果只能留一套方法，留哪一套？</span>\n      <span class=\"ss-arrow\">&rarr;</span>\n    </a>\n  </div>\n</section>\n<section class=\"learn-strip\">\n  <div class=\"container\">\n    <a href=\"/learn/\">\n      <span class=\"ls-tag\">新課程</span>\n      <span>股票分析完整框架 —— 40 課學會從產業供需、商業本質與護城河、市場定價、判斷與資產配置，到 11 個真實公司案例的完整分析框架（EN／中文、測驗＋試算器）</span>\n      <span class=\"ls-arrow\">&rarr;</span>\n    </a>\n  </div>\n</section>\n<section class=\"mkt-status\" id=\"market-status\" hidden>\n  <div class=\"container\">\n    <div class=\"ms-head\">\n      <div class=\"ms-h2row\"><h2>市場現況</h2><a class=\"ms-panic\" id=\"msPanic\" href=\"/backtest/viable/panic_multi/\" hidden><span class=\"ms-panic-t\">恐慌訊號</span><span class=\"pl\" data-m=\"TW\"><i></i>台股</span><span class=\"pl\" data-m=\"SPX\"><i></i>S&amp;P 500</span><span class=\"pl\" data-m=\"NDX\"><i></i>Nasdaq-100</span></a></div>\n      <span class=\"ms-hint\">實單曝險 · 市況主控台（風險儀表 · 警戒度 · 壓力分數）· 風險走勢圖</span>\n    </div>\n    <a class=\"ms-cockpit\" id=\"msCockpit\" href=\"/market/\" hidden>\n      <div class=\"ms-cockpit-top\">\n        <span class=\"ms-cockpit-tag\">市況主控台</span>\n      </div>\n      <div id=\"mcCard\"></div>\n      <span class=\"ms-cockpit-cta\">打開市況主控台 →</span>\n    </a>\n    <div class=\"ms-grid\">\n      <a class=\"ms-tile\" id=\"msT1\" href=\"/long-track/#live\">\n        <div class=\"ms-col1\">\n        <div class=\"ms-top\"><span class=\"ms-name\">實單執行層目標</span><span class=\"ms-src\">長線 Supertrend</span></div>\n        <div class=\"ms-val\" id=\"ms1val\">—</div>\n        <div class=\"ms-delta\" id=\"ms1delta\"></div>\n        <div class=\"ms-sub\" id=\"ms1sub\"></div>\n        <span class=\"ms-chip\" id=\"ms1chip\">實單主系統</span>\n        <div class=\"ms-date\" id=\"ms1date\"></div>\n        <div class=\"ms-spark\" id=\"ms1spark\"></div>\n        </div>\n        <div class=\"ms-sleeve\" id=\"ms1pos\" data-href=\"/long-track/#live\" hidden></div>\n      </a>\n    </div>\n  </div>\n</section>\n<section class=\"dash-wrap\">\n  <div class=\"container\">\n    <div class=\"dash-grid\">\n<section class=\"risk-chart\" id=\"risk-chart\" style=\"padding:2.2rem 0 0\">\n  <div class=\"container\">\n    <div class=\"rc-card\">\n      <div class=\"rc-head\">\n        <div>\n          <div class=\"rc-title\">市場風險儀表 <span class=\"rc-badge\" id=\"rcBadge\">載入中…</span></div>\n          <div class=\"rc-sub\">六訊號 Risk-On/Off 綜合分數 × 標普500 × NFCI 信用壓力 · 週頻 2000 年至今、每日美股收盤後更新 · 滾輪縮放、拖曳平移 · <a href=\"/markets.html\">六訊號明細 →</a></div>\n        </div>\n        <div class=\"rc-ctrl\">\n          <label class=\"rc-tog\"><input type=\"checkbox\" id=\"rcSoxTog\" checked>費半</label>\n          <label class=\"rc-tog\"><input type=\"checkbox\" id=\"rcNfciTog\" checked>NFCI</label>\n          <label class=\"rc-tog\" id=\"rcNfciRtLbl\" title=\"改看每週第一次公布的 NFCI 數值與紅綠（2011 年 5 月起）\"><input type=\"checkbox\" id=\"rcNfciRtTog\">NFCI 當時公布版</label>\n          <div class=\"rc-ranges\" id=\"rcRanges\">\n            <button data-w=\"52\">1Y</button><button data-w=\"156\">3Y</button><button data-w=\"260\" class=\"active\">5Y</button><button data-w=\"520\">10Y</button><button data-w=\"0\">ALL</button>\n          </div>\n        </div>\n      </div>\n      <div class=\"rc-legend\" id=\"rcLegend\"></div>\n      <div id=\"rcMain\"></div>\n      <div id=\"rcSub\"></div>\n      <div id=\"rcVix\"></div>\n      <div class=\"rc-note\">上欄<span style=\"color:#1f4e96;font-weight:600\">藍線＝標普500（右軸）</span>、<span style=\"color:#7a5bb5;font-weight:600\">紫線＝那斯達克100（左軸，兩軸皆對數）</span>、<span style=\"color:#d4628f;font-weight:600\">粉紅線＝費城半導體指數 SOX（獨立對數刻度、不標座標，數值看圖例，可用「費半」開關隱藏）</span>、<span style=\"color:#a97a25;font-weight:600\">橘線＝標普500 52週均線</span>；下欄色柱＝六訊號綜合分數（+1 ~ −1）：<span style=\"color:#1c7a4a;font-weight:600\">綠 ≥ +0.34 風險偏好</span> · <span style=\"color:#a97a25;font-weight:600\">黃＝中性</span> · <span style=\"color:#b83a2e;font-weight:600\">紅 ≤ −0.34 風險趨避</span>；NFCI 線＝芝加哥聯儲金融條件指數（> 0 代表信用緊縮，發布有一週延遲）：<span style=\"color:#1f8a70;font-weight:600\">青綠＝下行（信用轉鬆）</span> · <span style=\"color:#b83a2e;font-weight:600\">紅＝上行（信用收緊中，對比四週前）</span>。最下欄＝VIX（<span style=\"color:#a97a25;font-weight:600\">橘 ≥ 30</span> · <span style=\"color:#b83a2e;font-weight:600\">紅 ≥ 40</span>），股價圖上的綠色 ▲＝當週 VIX 曾收在 40 以上的恐慌事件（1993 年來僅 10 次）：歷史統計買進後 12 個月勝率 97%、平均 +36%，但 1 個月內勝率僅 62%、常先再跌 10-15%——是中期買點參考，不是短線抄底訊號。儀表定位為環境描述——歷史回測顯示它擅長描述當下風險分布（Risk-Off 時左尾風險倍數放大），但不適合當機械化進出訊號。非投資建議。</div>\n      <div class=\"rc-note\" id=\"rcNfciRtNote\">NFCI 的紅綠預設用今天的數字計算。芝加哥聯儲每週會用新資料重估整段歷史，所以過去的數字和當時公布的不一樣。勾選「NFCI 當時公布版」會改用每週第一次公布的數字，紅綠還原成當時網頁顯示的顏色。2011 年 5 月以來約 <span id=\"rcNfciRtPct\">18</span>% 的週，當時的顏色和今天不同。線由每週不同版本的數字接成，所以看起來比較鋸齒，偶爾也會出現線往上、顏色卻是綠的週。2011 年 5 月以前沒有當時版本，以灰線顯示今天的數字。</div>\n    </div>\n  </div>\n</section>\n    </div>\n  </div>\n</section>\n@@FEED@@\n@@ENTRY@@\n<section class=\"upd-check\" id=\"upd-check\" hidden>\n  <div class=\"container\">\n    <div class=\"uc-card\">\n      <div class=\"uc-head\">\n        <h2>自動更新檢查清單</h2>\n        <span class=\"uc-sum\" id=\"ucSum\">檢查中…</span>\n      </div>\n      <p class=\"uc-note\" id=\"ucNote\"></p>\n      <div id=\"ucGroups\"></div>\n      <p class=\"uc-note\" id=\"ucFoot\"></p>\n    </div>\n  </div>\n</section>\n<footer>\n  <div class=\"container\">\n    &copy; 2026 InvestMQuest Research &nbsp;&middot;&nbsp; <a href=\"/disclosures.html\" style=\"color:inherit\">方法論與揭露</a> &nbsp;&middot;&nbsp; 本站內容僅供研究參考，不構成投資建議\n  </div>\n</footer>\n";
const RUN=fetch=>{

(function(){
  var esc=function(s){return String(s==null?'':s).replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})};
  fetch('/horizon/data/horizon.json',{cache:'no-store'}).then(function(r){return r.json()}).then(function(d){
    if(!d.top||!d.top.length)return;
    var ol=document.getElementById('hzTop');
    ol.innerHTML=d.top.slice(0,3).map(function(t){
      return '<li><a href="'+esc(t.link||('/horizon/'+t.anchor))+'">'+esc(t.text)+'</a></li>'}).join('');
    ol.hidden=false;
    document.getElementById('hzHead').classList.remove('solo');
  }).catch(function(){});
})();

;
// 恐慌訊號燈：讀 panic-multi 每日 CI 寫的 /backtest/viable/panic_multi/lamp.json（亮／不亮的判斷在那邊）。缺檔就不顯示。
(function(){
  fetch('/backtest/viable/panic_multi/lamp.json',{cache:'no-cache'}).then(function(r){if(!r.ok)throw 0;return r.json();}).then(function(d){
    var box=document.getElementById('msPanic'); if(!box||!d||!d.markets)return;
    box.querySelectorAll('.pl').forEach(function(el){
      var x=d.markets[el.getAttribute('data-m')]; var on=!!(x&&x.on);
      el.classList.toggle('on',on);
      el.setAttribute('aria-label',el.textContent+(on?'：亮':'：沒亮'));
    });
    box.hidden=false;
  }).catch(function(){});
})();

;
(function(){
  var anyData=false;
  var DAILY_N=63, WEEKLY_N=13;   // 約 3 個月：日頻 63 交易日、週頻 13 週
  function el(id){return document.getElementById(id);}
  function f1(n){return (Math.round(n*10)/10).toFixed(1);}
  // chip 底色（亮色版，抄自 detective/monitor 的 *-bg token）
  var BG={'#0d2244':'var(--accent-soft)','#16a34a':'#e7f6ec','#b45309':'#fbf3df','#dc2626':'#fbeceb',
          '#15803d':'#eafaef','#a16207':'#fbf3df','#c2410c':'#fdf1e7','#b91c1c':'#fbeceb'};
  function setChip(id,label,color){
    var c=el(id); if(!c)return; c.textContent=label;
    c.style.color=color; c.style.background=BG[color]||'var(--accent-soft)'; c.hidden=false;
  }
  function getJSON(u){return fetch(u).then(function(r){return r.ok?r.json():Promise.reject();});}

  // delta 箭頭：方向（▲/▼/＝）＋符號＋幅度；配色語意 mode ∈ neutral（灰）/up-good/up-bad
  function fmtDelta(cur,prev,dp,mode){
    if(typeof cur!=='number'||typeof prev!=='number'||!isFinite(cur)||!isFinite(prev))return null;
    var d=cur-prev, eps=(dp===0)?0.5:Math.pow(10,-dp)/2;
    if(Math.abs(d)<eps)return {txt:'＝ 0',color:'muted'};
    var arrow=d>0?'▲':'▼', sign=d>0?'+':'−';
    var mag=(dp===0)?String(Math.round(Math.abs(d))):Math.abs(d).toFixed(dp);
    var color=(mode==='neutral')?'muted':(mode==='up-good')?(d>0?'green':'red'):(d>0?'red':'green');
    return {txt:arrow+' '+sign+mag, color:color};
  }
  function setDelta(id,segs){
    var e=el(id); if(!e)return; var h='';
    for(var i=0;i<segs.length;i++){ if(!segs[i])continue; h+='<span class="d-seg d-'+segs[i].color+'">'+segs[i].txt+'</span>'; }
    e.innerHTML=h;
  }
  // sparkline：inline SVG，viewBox 自適應寬（resize 免重繪），非縮放筆畫、末端圓點
  function buildSpark(lines){
    var all=[]; lines.forEach(function(L){ all=all.concat(L.vals||[]); });
    all=all.filter(function(v){return typeof v==='number'&&isFinite(v);});
    if(all.length<2)return '';
    var mn=Math.min.apply(null,all), mx=Math.max.apply(null,all);
    var W=200,H=36,pad=3,rng=(mx-mn)||1;
    function pts(vals){var n=vals.length;return vals.map(function(v,i){
      var x=pad+(n<=1?0:i*(W-2*pad)/(n-1));
      var y=pad+(1-(v-mn)/rng)*(H-2*pad);
      return x.toFixed(1)+','+y.toFixed(1);}).join(' ');}
    var svg='<svg viewBox="0 0 '+W+' '+H+'" preserveAspectRatio="none" aria-hidden="true">';
    lines.forEach(function(L){
      if(!L.vals||L.vals.length<2)return;
      svg+='<polyline fill="none" stroke="'+L.color+'" stroke-width="2" stroke-opacity="'+(L.opacity||0.6)+'" stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke" points="'+pts(L.vals)+'"/>';
    });
    lines.forEach(function(L){
      if(!L.dot||!L.vals||L.vals.length<2)return;
      var v=L.vals[L.vals.length-1];
      var x=W-pad, y=pad+(1-(v-mn)/rng)*(H-2*pad);
      svg+='<circle cx="'+x.toFixed(1)+'" cy="'+y.toFixed(1)+'" r="2.4" fill="'+L.color+'"/>';
    });
    return svg+'</svg>';
  }
  function drawSpark(id,lines){var svg=buildSpark(lines); if(svg)el(id).innerHTML=svg;}

  // 磚 1 — 實單執行層目標（/long-track-w52-adaptive/state.json）
  var p1=getJSON('/long-track-w52-adaptive/state.json').then(function(d){
    var tu=d.combined_exposure_us_pct, tt=d.combined_exposure_tw_pct;
    var eu=0,et=0,t=d.tickers||{};
    for(var k in t){var v=t[k]; if(v.market==='美股')eu+=v.executed_pct||0; else if(v.market==='台股')et+=v.executed_pct||0;}
    if(d.tw_l2&&d.tw_l2.applied)et+=d.tw_l2.exposure_pct||0;
    el('ms1val').innerHTML='<span class="ms-accent">美 '+f1(tu)+'%</span><span class="ms-div">｜</span><span class="ms-accent">台 '+f1(tt)+'%</span>';
    el('ms1sub').textContent='現持 美 '+f1(eu)+'%／台 '+f1(et)+'%';
    // data_date 是週線標籤（週間為未來的週五），顯示改用實際最新交易日
    var ms1asof=d.data_asof||[d.history_us,d.history_tw].map(function(a){return a&&a.length?a[a.length-1].date:'';}).sort().pop()||d.data_date;
    if(ms1asof)el('ms1date').textContent='資料日 '+ms1asof;
    // delta（中性灰，曝險變動無好壞）＋雙線 sparkline（美主線／台次線）
    var hu=d.history_us||[], ht=d.history_tw||[];
    // 只有最後兩筆 source 同源（皆 live）才算 delta——避免 replay→live 接縫被當成單日變動放大誤導；
    // 未來累積到 ≥2 個 live 點後自動恢復，無需再改碼。
    function mktDelta(h,label){
      if(h.length<2)return null;
      var a=h[h.length-1], b=h[h.length-2];
      if(a.source!==b.source)return null; // 跨接縫，隱藏
      var dd=fmtDelta(a.combined_pct,b.combined_pct,1,'neutral');
      return dd?{txt:label+' '+dd.txt,color:'muted'}:null;
    }
    var segs=[];
    var du=mktDelta(hu,'美'); if(du)segs.push(du);
    var dt=mktDelta(ht,'台'); if(dt)segs.push(dt);
    if(segs.length)setDelta('ms1delta',segs);
    var uv=hu.slice(-DAILY_N).map(function(x){return x.combined_pct;});
    var tv=ht.slice(-DAILY_N).map(function(x){return x.combined_pct;});
    drawSpark('ms1spark',[{vals:tv,color:'#a97a25',opacity:.9,dot:false},{vals:uv,color:'#1f4e96',opacity:1,dot:true}]);
    anyData=true;
  }).catch(function(){});

  // intel 2.0 Phase C（2026-08-20）：磚 2/3/4 的「現值／色帶／資料日」唯一事實源＝
  // 情報監視器現況快照（/intel/data/status_snapshot.json，scripts/intel/render.py
  // load_status_snapshot() 落地；下午由 build_home_pulse.py 刷新）。快照缺檔/缺欄時
  // 退回原本各來源 JSON 自算；delta 與 sparkline 仍讀各歷史檔（快照只有最新值）。
  var p0=getJSON('/intel/data/status_snapshot.json').catch(function(){return null;});
  function rgColor(s){return s>=0.34 ? '#1c7a4a' : (s<=-0.34 ? '#b83a2e' : '#a97a25');}

  function mcEsc(s){return String(s==null?'':s).replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];});}

  // 市況主控台合成卡：讀 /market/data/state.json 的 home_card，由 /market/home-card.js 畫四層
  // （結論＋日期、依主張分組的證據、資產動能 2×2、儀表「現在」「接下來一個月」）。
  // 獨立 fail-safe：缺檔／壞檔只讓這張卡不顯示，不影響下方既有四磚。
  // 舊 state（沒有 home_card）退回只顯示 read_headline 一句。
  var HC=window.MarketHomeCard;
  function firstSentence(s){
    s=String(s||'').replace(/\s+/g,' ').trim();
    var m=s.match(/^[^。！？]+[。！？]/);
    return m?m[0]:s;
  }
  var p5=getJSON('/market/data/state.json').then(function(d){
    var box=el('mcCard'), card=d.home_card;
    if(HC&&HC.isValid(card)){
      box.innerHTML=HC.renderAll(card,{spark:true});
      HC.bind(box);
    }else{
      var h=d.read_headline||((d.read_zh||{}).headline);
      if(!h)return;
      var fake={headline:firstSentence(h),data_as_of:d.as_of,read_as_of:d.read_as_of};
      box.innerHTML=HC?'<div class="hc">'+HC.renderHeadline(fake)+'</div>':mcEsc(fake.headline);
    }
    el('msCockpit').hidden=false;
    anyData=true;
  }).catch(function(){});

  // 儀表卡走勢線：警戒度、風險儀表、跨資產壓力。卡片先由 home_card 畫好，這裡只補線。
  function setHcSpark(key,vals,color){
    var s=document.querySelector('.hc-spark[data-spark="'+key+'"]');
    if(!s||!vals||vals.length<2)return;
    s.innerHTML=buildSpark([{vals:vals,color:color,opacity:.7,dot:true}]);
  }
  var MON_COLOR={calm:'#1c7a4a',normal:'#0a1d3b',warming:'#a97a25',tense:'#b83a2e',extreme:'#8a2a21'};
  var DET_COLOR={calm:'#1c7a4a',watch:'#0a1d3b',warming:'#a97a25',tense:'#b83a2e',alert:'#8a2a21'};
  var pSpark=p5.then(function(){
    if(!document.querySelector('.hc-spark'))return;
    return Promise.all([
      getJSON('/cache/risk_history.json').then(function(d){
        var sc=d.score||[]; if(sc.length<2)return;
        setHcSpark('risk_gauge',sc.slice(-WEEKLY_N),rgColor(sc[sc.length-1]));
      }).catch(function(){}),
      getJSON('/monitor/data/score_history.json').then(function(d){
        var series=d.series||[]; if(!series.length)return;
        var sc=series[series.length-1].s, bands=d.bands||{}, band='';
        for(var b in bands){ if(sc>=bands[b][0] && sc<bands[b][1]){band=b;break;} }
        if(!band && bands.extreme && sc>=bands.extreme[0]) band='extreme';
        setHcSpark('stress',series.slice(-DAILY_N).map(function(x){return x.s;}),MON_COLOR[band]||'#0a1d3b');
      }).catch(function(){}),
      Promise.all([
        getJSON('/detective/data/alert_history_backfill.json').catch(function(){return null;}),
        getJSON('/detective/data/alert_history.json').catch(function(){return null;})
      ]).then(function(r){
        var bf=(r[0]&&r[0].points)||[], lv=(r[1]&&r[1].points)||[], map={};
        bf.forEach(function(q){map[q[0]]=q;}); lv.forEach(function(q){map[q[0]]=q;});
        var m=Object.keys(map).sort().map(function(k){return map[k];}); if(m.length<2)return;
        setHcSpark('alert',m.slice(-DAILY_N).map(function(q){return q[1];}),DET_COLOR[m[m.length-1][2]]||'#b83a2e');
      }).catch(function(){})
    ]);
  }).catch(function(){});

  // 實單目前目標持股（讀 /long-track-w52-adaptive/state.json，只取百分比與分數；2026-10-18 起取代原本的 F70 紙上候選卡）
  var pPos=getJSON('/long-track-w52-adaptive/state.json').then(function(d){
    var tk=d.tickers||{}, ov=d.overlay||{};
    if(!tk.QQQ||!tk.SMH||!tk['0050']||!tk['2330'])return;
    var wts=d.weights||{};
    // 權重/水位（例：QQQ 70/30% ＝占指數部權重 70%、目前水位 30%）；水位＝目標持股 ÷ 權重
    function tp(k){var v=tk[k]&&tk[k].final_weight_pct, w=wts[k]; if(typeof v!=='number')return '—'; if(typeof w!=='number'||!(w>0))return Math.round(v)+'%'; return Math.round(w*100)+'/'+Math.round(v/w)+'%';}
    var isNew=(tk.QQQ.rule==='w52a_c1_live'), isST=(tk.QQQ.rule==='st_live');
    var h='<div class="ms-sleeve-h"><span>實單目前目標持股</span><span class="tg">'+(isST?'Supertrend':(isNew?'新規則':'10-19 起換新規則'))+'</span></div>';
    h+='<div class="ms-sleeve-leg" style="color:var(--muted);font-size:.72rem"><span></span><span>權重/水位</span></div>';
    h+='<div class="ms-sleeve-leg"><span>美股 QQQ／SMH</span><span>'+tp('QQQ')+' · '+tp('SMH')+'</span></div>';
    [['ief','IEF 公債'],['gld','GLD 黃金']].forEach(function(x){
      var o=ov[x[0]]; if(!o)return;
      var stOv=(o.rule==='supertrend');
      var dots='<span class="ms-dots">'+(stOv?[o.w>0,o.m>0]:[o.c_ma40,o.c_ma52,o.c_px52]).map(function(v){return '<i class="'+(v?'on':'')+'"></i>';}).join('')+'</span>';
      var tgt=(typeof o.target_pct==='number')?o.target_pct.toFixed(1)+'%':'—';
      h+='<div class="ms-sleeve-leg"><span>'+x[1]+dots+(stOv?'':(typeof o.n==='number'?o.n:'—')+'／3')+'</span><span>目標 '+tgt+'</span></div>';
    });
    var l2=d.tw_l2, l2On=!!(l2&&l2.applied&&typeof l2.target_pct==='number');
    h+='<div class="ms-sleeve-leg"><span>台股 '+(l2On?'00631L／':'')+'0050／2330</span><span>'+(l2On?(typeof l2.weight_pct==='number'&&typeof l2.level_pct==='number'?Math.round(l2.weight_pct)+'/'+Math.round(l2.level_pct)+'%':Math.round(l2.target_pct)+'%')+' · ':'')+tp('0050')+' · '+tp('2330')+'</span></div>';
    var asof=[d.history_us,d.history_tw].map(function(a){return a&&a.length?a[a.length-1].date:'';}).sort().pop()||d.data_date;
    h+='<div class="ms-sleeve-date">'+(isST?'債金：週線七成＋月線三成 Supertrend（燈：週、月）':'美股債金：週線 40 週均 · 52 週均 · 52 週前，各 1/3')+(asof?' · 資料日 '+mcEsc(asof):'')+'</div>';
    var b=el('ms1pos'); b.innerHTML=h; b.hidden=false; anyData=true;
  }).catch(function(){});
  ['ms1pos'].forEach(function(id){el(id).addEventListener('click',function(ev){ev.preventDefault();ev.stopPropagation();location.href=IMQ.url(this.getAttribute('data-href'));});});

  Promise.allSettled([p1,p5,pSpark,pPos]).then(function(){
    if(anyData)el('market-status').hidden=false;
  });
})();

;
(function(){
  function twParts(d){
    var p=new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Taipei',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hour12:false}).formatToParts(d);
    var o={};p.forEach(function(x){o[x.type]=x.value;});return o;
  }
  function twYmd(iso){ // 任何時戳（純日期 / UTC Z / +08:00）→ 台北日曆日 'YYYY-MM-DD'
    if(!iso)return null;
    if(/^\d{4}-\d{2}-\d{2}$/.test(iso))return iso;
    try{var o=twParts(new Date(iso));return o.year+'-'+o.month+'-'+o.day;}catch(e){return null;}
  }
  function twDisp(iso){ // → 顯示用 台北 'MM-DD HH:mm'（純日期則只給日期）
    if(!iso)return '—';
    if(/^\d{4}-\d{2}-\d{2}$/.test(iso))return iso.slice(5);
    try{var o=twParts(new Date(iso));return o.month+'-'+o.day+' '+o.hour+':'+o.minute;}catch(e){return '—';}
  }
  function fixTs(t){return (typeof t==='string')?t.replace(/\+00:00Z$/,'Z'):t;}
  function dow(ds){return new Date(ds+'T12:00:00Z').getUTCDay();}
  function addD(ds,n){var t=new Date(ds+'T12:00:00Z');t.setUTCDate(t.getUTCDate()+n);return t.toISOString().slice(0,10);}
  function prevTradingDay(today){var d=addD(today,-1);while(dow(d)===0||dow(d)===6)d=addD(d,-1);return d;}
  function daysBtw(a,b){return Math.round((new Date(b+'T12:00:00Z')-new Date(a+'T12:00:00Z'))/864e5);}
  function G(d,path){var o=d;var ks=path.split('.');for(var i=0;i<ks.length;i++){if(o==null)return null;o=o[ks[i]];}return o==null?null:o;}

  var WEEKLY_MAX=9;
  var DOW_TW=['週日','週一','週二','週三','週四','週五','週六'];

  // 來源清單。ts＝顯示時戳；cmp＝比對用日期（台北日曆日）。
  var SRC=[
    {g:'us',name:'市場監測',url:'/monitor/data/latest.json',href:'/monitor/',ts:function(d){return G(d,'generated_at');},cmp:function(d){return G(d,'as_of');}},
    {g:'us',name:'資產輪動雷達（日線 RRG）',url:'/rotation/data/radar.json',href:'/rotation/radar.html',ts:function(d){return G(d,'generated_at');},cmp:function(d){return G(d,'as_of');}},
    {g:'us',name:'市場風險儀表',url:'/cache/risk_gauge.json',href:'#risk-chart',ts:function(d){return G(d,'as_of');},cmp:function(d){return G(d,'as_of');}},
    {g:'us',name:'首頁星空',url:'/home/stars.json',href:'/',ts:function(d){return G(d,'generated_at');},cmp:function(d){return G(d,'as_of');}},
    {g:'us',name:'首頁市場脈動',url:'/home/pulse.json',href:'#msCockpit',ts:function(d){return G(d,'generated_at');},cmp:function(d){return G(d,'monitor_as_of');}},
    {g:'us',name:'情報監視器 · 現況快照',url:'/intel/data/status_snapshot.json',href:'/intel/',ts:function(d){return G(d,'stress_date');},cmp:function(d){return G(d,'stress_date');}},
    {g:'us',name:'RS+VCP 選股器（美）',url:'/screener/latest.json',ts:function(d){return G(d,'as_of')||G(d,'date');},cmp:function(d){return G(d,'as_of')||G(d,'date');}},
    {g:'us',name:'轉強觀察（美）',url:'/rs-turn/data/latest.json',ts:function(d){return G(d,'as_of');},cmp:function(d){return G(d,'as_of');}},
    {g:'us',name:'個股階段雷達（美）',url:'/stages/data/latest.json',href:'/stages/',ts:function(d){return G(d,'as_of');},cmp:function(d){return G(d,'as_of');}},
    {g:'us',name:'投資想法查核（每日 05:15）',url:'/ideas/data/research.json',href:'/ideas/',ts:function(d){return G(d,'run.finished');},cmp:function(d){return G(d,'run.date');}},
    {g:'us',name:'偵探警報網',url:'/detective/data/latest.json',href:'/detective/',ts:function(d){return G(d,'generated_at');},cmp:function(d){return G(d,'alert_level.as_of');}},
    {g:'us',name:'AI 信用風險監測',url:'/ai-credit/data/latest.json',href:'/ai-credit/',ts:function(d){return G(d,'generated_at');},cmp:function(d){return G(d,'as_of');}},
    {g:'us',name:'Supertrend 長軌（實單主系統）',url:'/long-track-w52-adaptive/state.json',href:'/long-track/#live',ts:function(d){return G(d,'generated_at');},cmp:function(d){return twYmd(G(d,'generated_at'));}},
    {g:'us',name:'QGM 品質動能榜（台）',url:'/qgm-tw/latest.json',ts:function(d){return G(d,'run_timestamp');},cmp:function(d){return twYmd(G(d,'run_timestamp'));}},
    {g:'tw',name:'DD 選股器（EPS）',url:'/dd-screener/latest.json',href:'/dd-screener/',cutoff:15,ts:function(d){return G(d,'run_timestamp');},cmp:function(d){return twYmd(G(d,'run_timestamp'));}},
    {g:'tw',name:'QGM 品質動能榜（美）',url:'/qgm/latest.json',cutoff:15,ts:function(d){return G(d,'run_timestamp');},cmp:function(d){return twYmd(G(d,'run_timestamp'));}},
    {g:'pm',name:'個股儀表板（NVDA 抽樣）',url:'/stock-dash/data/NVDA.json',href:'/stock-dash/',cutoff:17,ts:function(d){return fixTs(G(d,'generated_at'));},cmp:function(d){return twYmd(fixTs(G(d,'generated_at')));}},
    {g:'pm',name:'ETF 儀表板 · SMH',url:'/etf-dash/data/SMH.json',href:'/etf-dash/?etf=SMH',cutoff:17,ts:function(d){return G(d,'as_of');},cmp:function(d){return G(d,'as_of');}},
    {g:'pm',name:'ETF 儀表板 · SMH（愛爾蘭）',url:'/etf-dash/data/SMH_UCITS.json',href:'/etf-dash/?etf=SMH_UCITS',cutoff:17,ts:function(d){return G(d,'as_of');},cmp:function(d){return G(d,'as_of');}},
    {g:'pm',name:'ETF 儀表板 · QQQ',url:'/etf-dash/data/QQQ.json',href:'/etf-dash/?etf=QQQ',cutoff:17,ts:function(d){return G(d,'as_of');},cmp:function(d){return G(d,'as_of');}},
    {g:'pm',name:'ETF 儀表板 · SPY',url:'/etf-dash/data/SPY.json',href:'/etf-dash/?etf=SPY',cutoff:17,ts:function(d){return G(d,'as_of');},cmp:function(d){return G(d,'as_of');}},
    {g:'pm',name:'ETF 儀表板 · 台灣加權指數',url:'/etf-dash/data/TAIEX.json',href:'/etf-dash/?etf=TAIEX',cutoff:17,ts:function(d){return G(d,'as_of');},cmp:function(d){return G(d,'as_of');}},
    {g:'pm',name:'ETF 儀表板 · 元大台灣50',url:'/etf-dash/data/0050.json',href:'/etf-dash/?etf=0050',cutoff:17,ts:function(d){return G(d,'as_of');},cmp:function(d){return G(d,'as_of');}},
    {g:'pm',name:'ETF 儀表板 · TOPIX',url:'/etf-dash/data/TOPIX.json',href:'/etf-dash/?etf=TOPIX',cutoff:17,ts:function(d){return G(d,'as_of');},cmp:function(d){return G(d,'as_of');}},
    // 2026-09-25 加 9 檔 SPDR 產業 ETF＋RSP（17 檔基金）——只加這一筆總覽檔的
    // checklist 項目，不逐檔加 10 筆（見 build_overview_json() 與總覽頁
    // /etf-dash/?view=overview）。
    {g:'pm',name:'ETF 儀表板 · 總覽（17 檔）',url:'/etf-dash/data/overview.json',href:'/etf-dash/?view=overview',cutoff:17,ts:function(d){return G(d,'generated_at');},cmp:function(d){return G(d,'as_of');}},
    {g:'pm',name:'主動式 ETF · 總覽（22 檔）',url:'/active-etf/data/overview.json',href:'/active-etf/',cutoff:20,ts:function(d){return G(d,'generated_at');},cmp:function(d){return G(d,'as_of');}},
    {g:'pm',name:'條件流向圖',url:'/flowmap/data/latest.json',href:'/market/',cutoff:21,ts:function(d){return G(d,'generated_at');},cmp:function(d){return twYmd(G(d,'generated_at'));}},
    {g:'pm',name:'統計性質面板',url:'/statlab/data/latest.json',href:'/market/',cutoff:21,ts:function(d){return G(d,'generated_at');},cmp:function(d){return twYmd(G(d,'generated_at'));}},
    {g:'pm',name:'市況主控台（合成）',url:'/market/data/state.json',href:'/market/',cutoff:21,ts:function(d){return G(d,'generated_at');},cmp:function(d){return twYmd(G(d,'generated_at'));}},
    {g:'pm',name:'總經資料庫（六區約 3,200 條）',url:'/macro/db/data/run.json',href:'/macro/db/',cutoff:23,ts:function(d){return G(d,'generated_at');},cmp:function(d){return G(d,'as_of');}},
    {g:'pm',name:'CEO 關注清單',url:'/horizon/data/horizon.json',href:'/horizon/',cutoff:23,ts:function(d){return G(d,'generated_at');},cmp:function(d){return twYmd(G(d,'generated_at'));}},
    {g:'wk',name:'Momentum-5 對照',url:'/research/momentum-5/data.json',href:'/research/momentum-5/',due:6,ts:function(d){return G(d,'as_of');},cmp:function(d){return G(d,'as_of');}},
    {g:'wk',name:'Momentum-5 Short',url:'/research/momentum-5-short/short.json',href:'/research/momentum-5-short/',due:6,ts:function(d){return G(d,'as_of');},cmp:function(d){return G(d,'as_of');}},
    {g:'wk',name:'Momentum-5 Fast',url:'/research/momentum-5-fast/fast.json',href:'/research/momentum-5-fast/',due:6,ts:function(d){return G(d,'as_of');},cmp:function(d){return G(d,'as_of');}},
    {g:'wk',name:'P10 價格動能雙線',url:'/research/price-momentum/track.json',href:'/research/price-momentum/',due:6,ts:function(d){return G(d,'as_of');},cmp:function(d){return G(d,'as_of');}},
    {g:'wk',name:'P10 台股價格動能雙線',url:'/research/price-momentum-tw/track.json',href:'/research/price-momentum-tw/',due:6,ts:function(d){return G(d,'as_of');},cmp:function(d){return G(d,'as_of');}},
    {g:'wk',name:'循環時機軌',url:'/dd-screener/cyclical-track.json',due:1,ts:function(d){return G(d,'run_timestamp');},cmp:function(d){return twYmd(G(d,'run_timestamp'));}},
    {g:'wk',name:'決策引擎席位（GRP）',url:'/engine/arena.json',href:'/cockpit/#seats',due:1,ts:function(d){return G(d,'run_timestamp');},cmp:function(d){return twYmd(G(d,'run_timestamp'));}},
    {g:'wk',name:'跨資產週報（擁擠·輪動·regime）',url:'/rotation/data/latest.json',href:'/crowding/',due:0,ts:function(d){return G(d,'generated_at');},cmp:function(d){return twYmd(G(d,'generated_at'));}},
    {g:'wk',name:'催化劑 variance',url:'/catalyst/variance.json',due:6,ts:function(d){return G(d,'generated_at');},cmp:function(d){return twYmd(G(d,'generated_at'));}},
    {g:'wk',name:'CEO 關注清單 · 幕僚備忘',url:'/horizon/data/memo.json',href:'/horizon/',due:1,ts:function(d){return G(d,'as_of');},cmp:function(d){return G(d,'as_of');}},
    {g:'wk',name:'市況判讀（有事件才寫）',url:'/market/data/read.json',href:'/market/',ts:function(d){return G(d,'generated_at');},cmp:function(d){return G(d,'as_of');}},
    {g:'wk',name:'Kill-metrics watch',url:'/detective/data/kill_watch.json',due:0,ts:function(d){return G(d,'generated_at');},cmp:function(d){return twYmd(G(d,'generated_at'));}}
  ];
  var GRPS=[
    {k:'us',t:'每日 · 清晨已可驗（前一交易日）'},
    {k:'tw',t:'每日 · 台北早盤（排 09:00，GitHub 常延遲，15:00 前顯示待跑）'},
    {k:'pm',t:'每日 · 下午／傍晚（接在早盤帶之後或下午排程）'},
    {k:'wk',t:'每週（平日顯示上一期屬正常）'}
  ];

  function ev(s,d,today,hour){
    if(!d)return {st:'err',lab:'抓不到',cls:'uc-err',ts:'—'};
    var cd=s.cmp(d),ts=twDisp(s.ts(d));
    if(s.g==='us'){
      if(!cd)return {st:'warn',lab:'無資料日',cls:'uc-warn',ts:ts};
      var exp=prevTradingDay(today);
      if(cd>=exp)return {st:'ok',lab:'已更新',cls:'uc-ok',ts:ts};
      return {st:'warn',lab:'落後 '+daysBtw(cd,exp)+' 日',cls:'uc-warn',ts:ts};
    }
    if(s.g==='tw'||s.g==='pm'){
      if(cd===today)return {st:'ok',lab:'今日已跑',cls:'uc-ok',ts:ts};
      if(hour<(s.cutoff||9))return {st:'pend',lab:'尚未到點',cls:'uc-pend',ts:ts};
      var exp2=prevTradingDay(today);
      if(cd&&cd>=exp2&&(dow(today)===6||dow(today)===0))return {st:'ok',lab:'已更新',cls:'uc-ok',ts:ts};
      return {st:'warn',lab:'今日未跑',cls:'uc-warn',ts:ts};
    }
    if(!cd)return {st:'warn',lab:'無時戳',cls:'uc-warn',ts:ts};
    var age=daysBtw(cd,today),due=(s.due!=null?'｜下次 '+DOW_TW[s.due]:'');
    if(age<=WEEKLY_MAX)return {st:'ok',lab:'本週內'+due,cls:'uc-ok',ts:ts};
    return {st:'warn',lab:age+' 天前'+due,cls:'uc-warn',ts:ts};
  }

  function run(){
    var now=new Date(),tp=twParts(now),today=tp.year+'-'+tp.month+'-'+tp.day,hour=parseInt(tp.hour,10)+parseInt(tp.minute,10)/60;
    Promise.all(SRC.map(function(s){
      return fetch(s.url,{cache:'no-store'}).then(function(r){return r.ok?r.json():null;}).catch(function(){return null;})
        .then(function(j){return {s:s,e:ev(s,j,today,hour)};});
    })).then(function(res){
      var host=document.getElementById('ucGroups');if(!host)return;host.innerHTML='';
      var nOk=0,nW=0,nP=0,nE=0;
      GRPS.forEach(function(gr){
        var rows=res.filter(function(r){return r.s.g===gr.k;});
        if(!rows.length)return;
        var w=document.createElement('div');w.className='uc-grp';
        var h=document.createElement('div');h.className='uc-grp-h';h.textContent=gr.t;w.appendChild(h);
        rows.forEach(function(r){
          var st=r.e.st;if(st==='ok')nOk++;else if(st==='warn')nW++;else if(st==='pend')nP++;else nE++;
          var ico={ok:'✓',warn:'⚠',pend:'○',err:'✕'}[st];
          var nm=r.s.href?('<a href="'+r.s.href+'">'+r.s.name+'</a>'):r.s.name;
          var row=document.createElement('div');row.className='uc-row';
          row.innerHTML='<span class="uc-ico">'+ico+'</span><span class="uc-nm">'+nm+'</span><span class="uc-ts">'+r.e.ts+'</span><span class="uc-st '+r.e.cls+'">'+r.e.lab+'</span>';
          w.appendChild(row);
        });
        host.appendChild(w);
      });
      document.getElementById('ucSum').innerHTML='<b>'+nOk+'</b> 已更新'+(nW?' · <b style="color:#a97a25">'+nW+'</b> 落後':'')+(nP?' · '+nP+' 待跑':'')+(nE?' · <b style="color:#b83a2e">'+nE+'</b> 抓不到':'');
      document.getElementById('ucNote').textContent='檢查於 '+today+' '+tp.hour+':'+tp.minute+'（台北）。時戳＝各來源最後更新（台北時間）。';
      document.getElementById('ucFoot').textContent='註：美股／台股休市日部分來源不更新屬正常；「落後」在假日後首個交易日清晨可能短暫出現、稍後自動追上。台北早盤與下午／傍晚來源在各自時點前顯示「尚未到點」（GitHub 排程常延遲 2–5 小時，時點已放寬）。每週來源平日顯示上一期為正常。';
      document.getElementById('upd-check').hidden=false;
    });
  }
  if(document.readyState!=='loading')run();else document.addEventListener('DOMContentLoaded',run);
})();

;
(function(){
  var sec=document.getElementById('risk-chart');
  if(!sec||!window.LightweightCharts){if(sec)sec.style.display='none';return;}
  fetch('/cache/risk_history.json').then(function(r){return r.json();}).then(init)
    .catch(function(){sec.style.display='none';});

  function labelOf(s){
    if(s>=0.67)return['強風險偏好','#1c7a4a'];
    if(s>=0.34)return['風險偏好','#1c7a4a'];
    if(s<=-0.67)return['強風險趨避','#b83a2e'];
    if(s<=-0.34)return['風險趨避','#b83a2e'];
    return['中性','#a97a25'];
  }
  function barColor(s){
    return s>=0.34?'rgba(28,122,74,.75)':(s<=-0.34?'rgba(184,58,46,.8)':'rgba(169,122,37,.5)');
  }

  function init(j){
    var W=j.weeks,n=W.length;
    var spxData=[],ndxData=[],soxData=[],scoreData=[],nfciData=[],byTime={};
    function nfciUp(i){ // tightening = NFCI above its level 4 weeks ago
      return i>=4&&j.nfci[i]!=null&&j.nfci[i-4]!=null&&j.nfci[i]>j.nfci[i-4];
    }
    for(var i=0;i<n;i++){
      byTime[W[i]]=i;
      if(j.spx[i]!=null)spxData.push({time:W[i],value:j.spx[i]});
      if(j.ndx&&j.ndx[i]!=null)ndxData.push({time:W[i],value:j.ndx[i]});
      if(j.sox&&j.sox[i]!=null)soxData.push({time:W[i],value:j.sox[i]});
      if(j.score[i]!=null)scoreData.push({time:W[i],value:j.score[i],color:barColor(j.score[i])});
      if(j.nfci[i]!=null)nfciData.push({time:W[i],value:j.nfci[i],color:nfciUp(i)?'#b83a2e':'#1f8a70'});
    }
    // NFCI as first published (ALFRED) with the colour shown at the time (that vintage vs its own value 4 weeks earlier);
    // weeks before the first vintage fall back to today's values in grey
    var rt=j.nfci_rt||[],ru=j.nfci_rt_up||[],rtFirst=-1,rtOn=false,nfciRtData=[];
    for(var i=0;i<rt.length;i++)if(rt[i]!=null&&ru[i]!=null){rtFirst=i;break;}
    var hasRt=rtFirst>=0;
    function rtAvail(i){return hasRt&&rt[i]!=null&&ru[i]!=null;}
    function preRt(i){return hasRt&&i<rtFirst;}
    function rtUp(i){return ru[i]===1;}
    if(hasRt){
      for(var i=0;i<n;i++){
        if(rtAvail(i))nfciRtData.push({time:W[i],value:rt[i],color:rtUp(i)?'#b83a2e':'#1f8a70'});
        else if(preRt(i)&&j.nfci[i]!=null)nfciRtData.push({time:W[i],value:j.nfci[i],color:'#8590a3'});
      }
      if(j.nfci_rt_meta&&j.nfci_rt_meta.disagree_pct!=null)document.getElementById('rcNfciRtPct').textContent=Math.round(j.nfci_rt_meta.disagree_pct);
    }else{
      document.getElementById('rcNfciRtLbl').style.display='none';
      document.getElementById('rcNfciRtNote').style.display='none';
    }
    function vixColor(v){return v>=40?'#b83a2e':(v>=30?'#a97a25':'#8590a3');}
    var vixData=[],vixMarkers=[];
    for(var i=0;i<n;i++){
      if(j.vix[i]==null)continue;
      vixData.push({time:W[i],value:j.vix[i],color:vixColor(j.vix[i])});
      if(j.vixhi[i]!=null&&j.vixhi[i]>=40){
        var fresh=true;   // first >=40 week in 13w = one panic episode, one marker
        for(var k2=Math.max(0,i-13);k2<i;k2++)if(j.vixhi[k2]!=null&&j.vixhi[k2]>=40){fresh=false;break;}
        if(fresh)vixMarkers.push({time:W[i],position:'belowBar',color:'#1c7a4a',
          shape:'arrowUp',text:'VIX '+Math.round(j.vixhi[i])});
      }
    }
    var ma52=new Array(n).fill(null),maData=[],_q=[],_sum=0;
    for(var i=0;i<n;i++){
      var v=j.spx[i];
      if(v==null){_q=[];_sum=0;continue;}
      _q.push(v);_sum+=v;
      if(_q.length>52){_sum-=_q.shift();}
      if(_q.length===52){ma52[i]=_sum/52;maData.push({time:W[i],value:ma52[i]});}
    }
    var cur=j.score[n-1],lab=labelOf(cur);
    var badge=document.getElementById('rcBadge');
    badge.textContent=lab[0]+' '+(cur>0?'+':'')+cur.toFixed(2);
    badge.style.color=lab[1];

    var base={
      layout:{background:{type:'solid',color:'transparent'},textColor:'#8590a3',
              fontFamily:"'IBM Plex Mono','Noto Sans TC',monospace",fontSize:11},
      grid:{vertLines:{color:'#ebe5d8'},horzLines:{color:'#ebe5d8'}},
      crosshair:{mode:0,vertLine:{color:'#8590a3',width:1,style:2,labelBackgroundColor:'#0a1d3b'},
                 horzLine:{color:'#8590a3',width:1,style:2,labelBackgroundColor:'#0a1d3b'}},
      rightPriceScale:{borderVisible:false,minimumWidth:58},
      leftPriceScale:{visible:true,borderVisible:false,minimumWidth:58},
      timeScale:{borderVisible:false},
      handleScroll:true,handleScale:true
    };
    var LWC=window.LightweightCharts;
    var elM=document.getElementById('rcMain'),elS=document.getElementById('rcSub');
    var chM=LWC.createChart(elM,Object.assign({},base,{height:elM.clientHeight,
      timeScale:{visible:false,borderColor:'#e5e7eb'}}));
    var chS=LWC.createChart(elS,Object.assign({},base,{height:elS.clientHeight,
      timeScale:{visible:false,borderColor:'#e5e7eb'}}));
    var elV=document.getElementById('rcVix');
    var chV=LWC.createChart(elV,Object.assign({},base,{height:elV.clientHeight}));

    var sSpx=chM.addLineSeries({color:'#1f4e96',lineWidth:2,priceLineVisible:false,
      lastValueVisible:true,title:''});
    sSpx.setData(spxData);
    var sMa=chM.addLineSeries({color:'#a97a25',lineWidth:1,priceLineVisible:false,
      lastValueVisible:false,crosshairMarkerVisible:false});
    sMa.setData(maData);
    chM.priceScale('right').applyOptions({mode:LWC.PriceScaleMode.Logarithmic});
    // 納斯達克100：獨立左側價格軸（對數），與標普500 右軸並排可讀；副圖左側留同寬空軸以對齊時間軸
    var sNdx=chM.addLineSeries({priceScaleId:'left',color:'#7a5bb5',lineWidth:2,priceLineVisible:false,
      lastValueVisible:true,crosshairMarkerVisible:false});
    sNdx.setData(ndxData);
    chM.priceScale('left').applyOptions({mode:LWC.PriceScaleMode.Logarithmic,scaleMargins:{top:.1,bottom:.1}});
    // 費城半導體：左右軸已被標普／那斯達克占用，改用隱藏的獨立對數刻度疊線，數值看圖例
    var sSox=chM.addLineSeries({priceScaleId:'sox',color:'#d4628f',lineWidth:2,priceLineVisible:false,
      lastValueVisible:false,crosshairMarkerVisible:false});
    sSox.setData(soxData);
    chM.priceScale('sox').applyOptions({mode:LWC.PriceScaleMode.Logarithmic,scaleMargins:{top:.1,bottom:.1}});

    var sScore=chS.addHistogramSeries({priceScaleId:'right',priceLineVisible:false,lastValueVisible:false});
    sScore.setData(scoreData);
    sScore.createPriceLine({price:0.34,color:'#8fb79c',lineWidth:1,lineStyle:LWC.LineStyle.Dashed,axisLabelVisible:false});
    sScore.createPriceLine({price:-0.34,color:'#d99a95',lineWidth:1,lineStyle:LWC.LineStyle.Dashed,axisLabelVisible:false});
    var sNfci=chS.addLineSeries({priceScaleId:'nfci',color:'#1f8a70',lineWidth:3,
      priceLineVisible:false,lastValueVisible:false});
    sNfci.setData(nfciData);
    chS.priceScale('nfci').applyOptions({visible:false,scaleMargins:{top:.05,bottom:.05}});
    chS.priceScale('right').applyOptions({scaleMargins:{top:.12,bottom:.12}});

    var sVix=chV.addLineSeries({color:'#8590a3',lineWidth:2,priceLineVisible:false,lastValueVisible:false});
    sVix.setData(vixData);
    sVix.createPriceLine({price:40,color:'#b83a2e',lineWidth:1,lineStyle:LWC.LineStyle.Dashed,axisLabelVisible:false});
    sVix.createPriceLine({price:20,color:'#e3dccd',lineWidth:1,lineStyle:LWC.LineStyle.Dashed,axisLabelVisible:false});
    chV.priceScale('right').applyOptions({scaleMargins:{top:.12,bottom:.08}});
    sSpx.setMarkers(vixMarkers);

    // ── sync visible range between panes ──
    var syncing=false;
    function link(a,b){
      a.timeScale().subscribeVisibleLogicalRangeChange(function(r){
        if(syncing||!r)return;syncing=true;b.timeScale().setVisibleLogicalRange(r);syncing=false;
      });
    }
    var charts=[chM,chS,chV];
    charts.forEach(function(a){charts.forEach(function(b){if(a!==b)link(a,b);});});

    // equalize right price-scale widths so the three panes' time axes align
    var widthSyncPending=false;
    function syncScaleWidths(){
      if(widthSyncPending)return;
      widthSyncPending=true;
      requestAnimationFrame(function(){
        widthSyncPending=false;
        var w=0;
        charts.forEach(function(c){w=Math.max(w,c.priceScale('right').width());});
        if(w>0)charts.forEach(function(c){c.applyOptions({rightPriceScale:{minimumWidth:w}});});
      });
    }
    charts.forEach(function(c){c.timeScale().subscribeVisibleLogicalRangeChange(syncScaleWidths);});
    syncScaleWidths();

    // ── legend + crosshair sync ──
    var legend=document.getElementById('rcLegend');
    function nfciLegend(i){
      if(rtOn&&rtAvail(i)){
        var up=rtUp(i);
        return '<span>NFCI 當時 <b style="color:'+(up?'#b83a2e':'#1f8a70')+'">'+rt[i].toFixed(2)+(up?' ↑收緊中':'')+'</b>'
          +(j.nfci[i]!=null?' <span style="color:var(--muted)">（今天 '+j.nfci[i].toFixed(2)+'）</span>':'')+'</span>';
      }
      if(rtOn&&!preRt(i))return '<span>NFCI 當時 <b style="color:#8590a3">尚未公布</b></span>';
      if(rtOn)return '<span>NFCI <b style="color:#8590a3">'+(j.nfci[i]!=null?j.nfci[i].toFixed(2):'—')+'（無當時版本）</b></span>';
      return '<span>NFCI <b style="color:'+(nfciUp(i)?'#b83a2e':'#1f8a70')+'">'+(j.nfci[i]!=null?j.nfci[i].toFixed(2)+(nfciUp(i)?' ↑收緊中':''):'—')+'</b></span>';
    }
    function fmtLegend(i){
      var s=j.score[i],l=s!=null?labelOf(s):null;
      legend.innerHTML='<span>'+W[i]+'</span>'
        +'<span>標普500 <b style="color:#1f4e96">'+(j.spx[i]!=null?j.spx[i].toLocaleString():'—')+'</b></span>'
        +'<span>那斯達克100 <b style="color:#7a5bb5">'+(j.ndx&&j.ndx[i]!=null?Math.round(j.ndx[i]).toLocaleString():'—')+'</b></span>'
        +'<span>費城半導體 <b style="color:#d4628f">'+(j.sox&&j.sox[i]!=null?Math.round(j.sox[i]).toLocaleString():'—')+'</b></span>'
        +'<span>52週均線 <b style="color:#a97a25">'+(ma52[i]!=null?Math.round(ma52[i]).toLocaleString():'—')+'</b></span>'
        +'<span>儀表 <b style="color:'+(l?l[1]:'#8590a3')+'">'+(s!=null?((s>0?'+':'')+s.toFixed(2)+' '+l[0]):'—')+'</b></span>'
        +nfciLegend(i)
        +'<span>VIX <b style="color:'+(j.vix[i]!=null?vixColor(j.vix[i]):'#8590a3')+'">'+(j.vix[i]!=null?j.vix[i].toFixed(1)+(j.vixhi[i]!=null&&j.vixhi[i]>=40?' ⚑恐慌買點':''):'—')+'</b></span>';
    }
    fmtLegend(n-1);
    var panes=[
      {ch:chM,series:sSpx,val:function(i){return j.spx[i];}},
      {ch:chS,series:sScore,val:function(i){return j.score[i];}},
      {ch:chV,series:sVix,val:function(i){return j.vix[i];}}
    ];
    panes.forEach(function(src){
      src.ch.subscribeCrosshairMove(function(p){
        if(!p.time){
          panes.forEach(function(o){if(o!==src){try{o.ch.clearCrosshairPosition();}catch(e){}}});
          fmtLegend(n-1);return;
        }
        var i=byTime[p.time];if(i==null)return;
        fmtLegend(i);
        panes.forEach(function(o){
          if(o===src)return;
          try{var v=o.val(i);if(v!=null)o.ch.setCrosshairPosition(v,p.time,o.series);}catch(e){}
        });
      });
    });

    // ── range buttons ──
    var btns=document.querySelectorAll('#rcRanges button');
    function setRange(weeks){
      if(!weeks){chM.timeScale().fitContent();return;}
      chM.timeScale().setVisibleLogicalRange({from:Math.max(0,n-weeks),to:n+2});
    }
    btns.forEach(function(b){b.addEventListener('click',function(){
      btns.forEach(function(x){x.classList.remove('active');});b.classList.add('active');
      setRange(+b.dataset.w);
    });});
    setRange(260);

    document.getElementById('rcSoxTog').addEventListener('change',function(){
      sSox.applyOptions({visible:this.checked});
    });
    document.getElementById('rcNfciTog').addEventListener('change',function(){
      sNfci.applyOptions({visible:this.checked});
    });
    document.getElementById('rcNfciRtTog').addEventListener('change',function(){
      rtOn=this.checked&&hasRt;
      sNfci.setData(rtOn?nfciRtData:nfciData);
      if(rtOn){document.getElementById('rcNfciTog').checked=true;sNfci.applyOptions({visible:true});}
      fmtLegend(n-1);
    });

    // ── responsive width ──
    new ResizeObserver(function(){
      chM.applyOptions({width:elM.clientWidth});
      chS.applyOptions({width:elS.clientWidth});
      chV.applyOptions({width:elV.clientWidth});
      syncScaleWidths();
    }).observe(elM);
  }
})();

};
IMQ.styles.classic={bare:true,
need:()=>Promise.all([IMQ.load('https://cdn.jsdelivr.net/npm/lightweight-charts@4.2.3/dist/lightweight-charts.standalone.production.js').catch(()=>{}),IMQ.load(IMQ.B+'/market/home-card.js').catch(()=>{})]),
html(){
  const q=s=>document.querySelector('#seed '+s),e=q('.entry').cloneNode(true);
  e.querySelectorAll('.door').forEach(d=>d.replaceWith(d.querySelector('h3')));
  const t=document.createElement('template');t.innerHTML=HTML;
  t.content.querySelectorAll('.stat-num[data-stat]').forEach(x=>{const n=q('[data-stat="'+x.dataset.stat+'"]');if(n)x.textContent=n.textContent});
  return t.innerHTML.replace('@@NAV@@',()=>document.querySelector('body > .imq-nav-root').outerHTML).replace('@@FEED@@',()=>q('.latest-feed').outerHTML).replace('@@ENTRY@@',()=>e.outerHTML)},
mount(M,root,H){
  const dd=H.$$('.imq-dd',root);
  dd.forEach(d=>d.querySelector('.imq-dd-btn').onclick=ev=>{ev.preventDefault();dd.forEach(x=>x!==d&&x.classList.remove('open'));d.classList.toggle('open')});
  const off=ev=>{if(!ev.target.closest('.imq-dd'))dd.forEach(d=>d.classList.remove('open'))};
  document.addEventListener('click',off);
  RUN((u,o)=>window.fetch(String(u)[0]==='/'?H.B+u:u,o));
  return()=>document.removeEventListener('click',off)}};
})();
