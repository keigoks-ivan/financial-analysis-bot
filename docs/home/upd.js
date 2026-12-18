/* 自動更新檢查：來源清單與判斷沿用舊首頁，按下才抓 */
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
      return fetch(IMQ.B+s.url,{cache:'no-store'}).then(function(r){return r.ok?r.json():null;}).catch(function(){return null;})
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
          var nm=r.s.href?('<a href="'+IMQ.url(r.s.href==='#risk-chart'||r.s.href==='#msCockpit'?'/#':r.s.href)+'">'+r.s.name+'</a>'):r.s.name;
          var row=document.createElement('div');row.className='uc-row';
          row.innerHTML='<span class="uc-ico">'+ico+'</span><span class="uc-nm">'+nm+'</span><span class="uc-ts">'+r.e.ts+'</span><span class="uc-st '+r.e.cls+'">'+r.e.lab+'</span>';
          w.appendChild(row);
        });
        host.appendChild(w);
      });
      document.getElementById('ucSum').innerHTML='<b>'+nOk+'</b> 已更新'+(nW?' · <b style="color:#a97a25">'+nW+'</b> 落後':'')+(nP?' · '+nP+' 待跑':'')+(nE?' · <b style="color:#b83a2e">'+nE+'</b> 抓不到':'');
      document.getElementById('ucNote').textContent='檢查於 '+today+' '+tp.hour+':'+tp.minute+'（台北）。時戳＝各來源最後更新（台北時間）。';
      document.getElementById('ucFoot').textContent='註：美股／台股休市日部分來源不更新屬正常；「落後」在假日後首個交易日清晨可能短暫出現、稍後自動追上。台北早盤與下午／傍晚來源在各自時點前顯示「尚未到點」（GitHub 排程常延遲 2–5 小時，時點已放寬）。每週來源平日顯示上一期為正常。';
      
    });
  }
  IMQ.checkUpdates=run;
})();
