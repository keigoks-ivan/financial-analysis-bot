/* 首頁三風格共用：抓資料 → 整理成 M → 交給目前的風格畫。風格檔各自註冊到 IMQ.styles。 */
(()=>{
const LIVE=location.hostname==='research.investmquest.com',B=LIVE?'':'https://research.investmquest.com',SRC=new URL(document.currentScript.src),DIR=new URL('.',SRC).href,VER=SRC.search,Q=new URLSearchParams(location.search),KEY='imq-home-style';
const $=(s,r=document)=>r.querySelector(s),$$=(s,r=document)=>[...r.querySelectorAll(s)];
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const url=u=>{u=String(u||'#');if(u.startsWith('/#'))return u.slice(1);return /^(https?:|#)/.test(u)?u:u.startsWith('/')?B+u:'#'};
const H=window.IMQ={styles:{},B,DIR,$,$$,esc,url,Q};
const NAMES={star:['星空','每個產業是一團星星'],pro:['專業','白底大字，看數字最清楚'],isle:['海島','從天空一路潛到海底'],classic:['原版','深藍色的老樣子，資料最齊']};
/* ---- 資料 ---- */
const get=u=>{const c=new AbortController(),t=setTimeout(()=>c.abort(),9000);return fetch(B+u,{cache:'no-cache',signal:c.signal}).then(r=>r.ok?r.json():null).catch(()=>null).finally(()=>clearTimeout(t))};
const num=v=>typeof v==='number'&&isFinite(v);
const seed=()=>{const s=$('#seed'),link=a=>({t:a.textContent.trim(),u:url(a.getAttribute('href'))});
  return{nav:$$('body > .imq-nav-root .imq-menu > *').map(e=>e.matches('a')?link(e):{t:$('button',e).firstChild.textContent.trim(),sub:$$('a',e).map(link)}).filter(x=>x.t!=='首頁'),
  stats:$$('.stat',s).map(e=>[$('.stat-num',e).textContent.trim(),$('.stat-label',e).textContent.trim()]),
  feed:$$('.lf-chip',s).map(a=>({b:$('.lf-badge',a)?.textContent||'',d:$('.lf-d',a)?.textContent||'',u:url(a.getAttribute('href')),t:[...a.childNodes].filter(n=>n.nodeType===3).map(n=>n.textContent).join('').trim()})),
  cats:$$('.entry-col',s).map(c=>({links:$$('li a',c).map(a=>({n:$('.ec-name',a).textContent,d:$('.ec-desc',a).textContent,u:url(a.getAttribute('href')),k:a.getAttribute('href')}))}))}};
const CN=[['選股','挑出現在可以買的'],['研究','一家公司，看到底'],['市場','今天的風險有多大'],['系統','照規則算該放多少']];
const leg=(n,f,w)=>num(f)&&num(w)&&w>0?{n,w:Math.round(w*100),t:f,l:Math.round(f/w)}:null;
async function load(){
  const M=seed();M.cats.forEach((c,i)=>[c.t,c.d]=CN[i]);
  const[st,rh,ps,hz,pl,ar]=await Promise.all(['/market/data/state.json','/cache/risk_history.json','/long-track-w52-adaptive/state.json','/horizon/data/horizon.json','/backtest/viable/panic_multi/lamp.json','/engine/arena.json'].map(get));
  const c=st?.home_card;M.headline=c?.headline||st?.read_headline||'';M.asof=c?.data_as_of||st?.as_of||'';M.readAt=c?.read_as_of||'';M.expired=!!c?.read_expired;
  M.groups=(c?.groups||[]).filter(g=>g.lines?.length).map(g=>({t:g.claim,lines:g.lines.slice(0,2).map(l=>({n:l.label,v:l.value_text,p:num(l.pct_1y)?l.pct_1y:null,x:l.position_text||''}))}));
  M.mo=c?.momentum?.cells?{asof:c.momentum.as_of,rows:['strong_up','strong_down','weak_up','weak_down'].map((k,i)=>({t:['強，而且變強','強，但轉弱','弱，但轉強','弱，而且變弱'][i],items:(c.momentum.cells[k]?.items||[]).map(x=>({n:x.label,k:x.ticker,now:x.change?.text||''}))}))}:null;
  M.gauges=(c?.gauges?.now||[]).map(g=>({n:g.name,v:String(g.value_text).replace(/^-/,'−'),l:g.label||'',note:g.note||'',u:url(g.key==='risk_gauge'?'#risk':g.href)}));
  M.warn=c?.new_warnings||null;
  M.risk=rh?.weeks?.length>60?rh:null;M.score=M.risk?M.risk.score.at(-1):null;
  const tk=ps?.tickers,w=ps?.weights||{},L2=ps?.tw_l2;
  if(tk?.QQQ&&tk?.['0050']){const f=k=>tk[k]?.final_weight_pct;M.pos={us:{t:'美股指數部',tot:ps.combined_exposure_us_pct,legs:[leg('QQQ',f('QQQ'),w.QQQ),leg('SMH',f('SMH'),w.SMH)].filter(Boolean)},tw:{t:'台股指數部',tot:ps.combined_exposure_tw_pct,legs:[leg('0050',f('0050'),w['0050']),leg('台積電',f('2330'),w['2330']),L2?.applied&&num(L2.target_pct)?{n:'正二',w:Math.round(L2.weight_pct),t:L2.target_pct,l:Math.round(L2.level_pct)}:null].filter(Boolean)},ov:[['公債 IEF',ps.overlay?.ief],['黃金 GLD',ps.overlay?.gld]].filter(x=>num(x[1]?.target_pct)).map(x=>[x[0],x[1].target_pct]),asof:ps.data_asof||ps.data_date}}
  M.top=(hz?.top||[]).slice(0,3).map(t=>({t:t.text,u:url(t.link||'/horizon/'+(t.anchor||''))}));
  M.panic=pl?.markets?[['TW','台股'],['SPX','標普 500'],['NDX','那斯達克 100']].map(([k,n])=>[n,!!pl.markets[k]?.on]):null;
  M.seats=(ar?.core_seats||[]).map(x=>x.ticker).filter(Boolean);return M}
/* ---- 共用小零件 ---- */
H.val=v=>{v=String(v??'');const d=v.match(/^\$([\d.,]+)$/),p=v.match(/^([−\-+]?[\d.,]+)\s*(%|[^\d.,\s].*)$/);return d?esc(d[1])+'<small>美元</small>':p?esc(p[1])+'<small>'+esc(p[2])+'</small>':esc(v)};
H.split=s=>String(s).split(/(?<=[，；])/).map(x=>'<span class="k">'+esc(x)+'</span>').join('');
H.pct=v=>num(v)?(Math.round(v*10)/10)+'%':'—';
H.md=d=>{const m=String(d||'').match(/(\d{4})-(\d\d)-(\d\d)/);return m?+m[2]+' 月 '+ +m[3]+' 日':''};
H.sgn=v=>(v<0?'−':v>0?'+':'')+Math.abs(v).toFixed(2);
H.panic=M=>{if(!M.panic)return'';const on=M.panic.filter(x=>x[1]).map(x=>x[0]);return'<p class="panic'+(on.length?' lit':'')+'">恐慌訊號：'+(on.length?esc(on.join('、'))+'亮了':'台股、標普 500、那斯達克 100 都沒亮')+'</p>'};
H.warn=M=>{const w=M.warn;if(!w)return'';return'<div class="warn'+(w.items.length?' on':'')+'"><p class="wh"><span>今天的新警訊</span><b>'+esc(w.headline)+'</b></p>'+(w.items.length?'<ul>'+w.items.map(i=>'<li><b>'+esc(i.title)+'</b><span>'+esc(i.text)+'</span></li>').join('')+'</ul>':'')+'<p class="wn">'+esc(w.note)+' <a href="'+esc(H.url(w.href))+'">看全部訊號</a></p></div>'};
H.posNote=M=>'占各市場指數部的比例。'+M.pos.ov.map(x=>esc(x[0])+' '+H.pct(x[1])).join('，')+(M.pos.ov.length?'（各自最多 20%）。':'')+'資料日 '+esc(M.pos.asof)+'。';
H.searchBox=ph=>'<form class="sb" action="'+B+'/search.html" method="get" role="search"><input type="search" name="q" id="sq" placeholder="'+ph+'" aria-label="全站搜尋" autocomplete="off"><button>搜尋</button></form>';
H.feed=M=>M.feed.slice(0,6).map(f=>'<a href="'+esc(f.u)+'"><b>'+esc(f.b?f.b+(f.t&&f.t!=='Earnings'?'　'+f.t:'分析'):f.t)+'</b><span>'+esc(f.d.slice(5))+'</span></a>').join('');
H.more=()=>[['個股總覽','/t/'],['裁決實績','/track-record/'],['公開資料','/data.html'],['RSS','/rss.xml']].map(([t,u])=>'<a href="'+url(u)+'">'+t+'</a>').join('');
const nav=M=>'<header class="nv"><div class="nin"><a class="logo" href="'+(LIVE?'/':'#')+'">InvestMQuest. Research</a><button class="bg" aria-expanded="false" aria-controls="nvm">選單</button><nav id="nvm" aria-label="主選單">'+M.nav.map(x=>x.sub?'<div class="dd"><button aria-expanded="false">'+esc(x.t)+'</button><div class="pop">'+x.sub.map(s=>'<a href="'+esc(s.u)+'">'+esc(s.t)+'</a>').join('')+'</div></div>':'<a href="'+esc(x.u)+'">'+esc(x.t)+'</a>').join('')+'</nav></div></header>';
const foot=()=>'<footer><div class="in"><span>© 2026 InvestMQuest Research</span><a href="'+url('/disclosures.html')+'">方法論與揭露</a><button class="upb">自動更新檢查</button><span>本站內容僅供研究參考，不構成投資建議</span></div></footer>';
/* ---- 換風格 ---- */
let M,cur=null,clean=[],busy=false;const js={},css={};
const script=f=>js[f]||=new Promise((ok,no)=>{const s=document.createElement('script');s.src=/^https?:|^\//.test(f)?f:DIR+f+VER;s.onload=ok;s.onerror=()=>{delete js[f];no(new Error(f))};document.head.append(s)});
H.load=script;const sheet=f=>css[f]?.p||(()=>{const l=document.createElement('link');l.rel='stylesheet';l.href=DIR+f+VER;l.media='print';css[f]={l,p:new Promise((ok,no)=>{l.onload=ok;l.onerror=no})};document.head.append(l);return css[f].p})();
const gl=()=>{try{const c=document.createElement('canvas');return!!(c.getContext('webgl2')||c.getContext('webgl'))}catch{return false}};
async function go(k,first){
  if(busy||k===cur)return;busy=true;document.documentElement.classList.add('wait');
  try{
    await Promise.all([sheet(k+'.css'),script(k+'.js'),script('risk.js'),k==='star'?script('three.min.js'):0]);
    const S=H.styles[k];if(S.need)await S.need();
    const swap=()=>{clean.forEach(f=>{try{f()}catch{}});clean=[];Object.entries(css).forEach(([f,c])=>{if(f!=='core.css')c.l.media=f===k+'.css'?'all':'print'});const ns=$('#imq-nav-style');if(ns)ns.media=k==='classic'?'all':'not all';
      document.body.dataset.s=k;$('#app').innerHTML=S.bare?S.html(M,H):nav(M)+S.html(M,H)+foot();cur=k;scrollTo(0,0);
      $$('.risk').forEach(e=>{if(M.risk)clean.push(H.risk(e,M.risk))});const f=S.mount?.(M,$('#app'),H);if(f)clean.push(f);wire()};
    if(!first&&document.startViewTransition&&!matchMedia('(prefers-reduced-motion:reduce)').matches)await document.startViewTransition(swap).updateCallbackDone;else swap();
    if(!first)try{localStorage.setItem(KEY,k)}catch{}
    $$('#pk [data-k]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.k===k));
  }catch(e){console.error(e);busy=false;document.documentElement.classList.remove('wait');if(k!=='pro'&&first)return go('pro',true);if(!first)$('#pkm').textContent='這個風格載入失敗，請再按一次。';return}
  busy=false;document.documentElement.classList.remove('wait');document.documentElement.classList.add('ready');
  if(first&&location.hash==='#risk-chart')($('#app #risk-chart')||$('#app #risk'))?.scrollIntoView()}
function wire(){
  if(H.styles[cur].bare)return;const n=$('.nv'),bg=$('.bg',n),sc=()=>n.classList.toggle('on',scrollY>60);addEventListener('scroll',sc,{passive:true});clean.push(()=>removeEventListener('scroll',sc));sc();
  bg.onclick=()=>bg.setAttribute('aria-expanded',n.classList.toggle('open'));
  $$('.dd>button',n).forEach(b=>b.onclick=()=>{const o=b.parentElement.classList.toggle('open');b.setAttribute('aria-expanded',o);$$('.dd.open',n).forEach(d=>{if(d!==b.parentElement){d.classList.remove('open');d.firstChild.setAttribute('aria-expanded',false)}})});
  $('.upb').onclick=async()=>{const d=$('#upd');d.showModal();await script('upd.js');H.checkUpdates()}}
document.addEventListener('click',e=>{if(!e.target.closest('.dd'))$$('.dd.open').forEach(d=>{d.classList.remove('open');d.firstChild.setAttribute('aria-expanded',false)});if(!e.target.closest('#pk'))pk(false)});
if(!LIVE)document.addEventListener('click',e=>{const a=e.target.closest('#app a'),u=a&&a.getAttribute('href');if(u&&u[0]==='/'&&u[1]!=='/')a.href=B+u},true);
document.addEventListener('keydown',e=>{if(e.key==='Escape')pk(false)});
const pk=o=>{const b=$('#pkb');if(!b)return;$('#pk').classList.toggle('open',o);b.setAttribute('aria-expanded',!!o)};
async function boot(){
  document.body.insertAdjacentHTML('beforeend','<div id="pk"><div id="pkp" role="group" aria-label="選一個首頁風格"><p id="pkm">選一個你喜歡的樣子，下次來會記得。</p>'+Object.entries(NAMES).map(([k,[t,d]])=>'<button data-k="'+k+'" aria-pressed="false"><img src="'+DIR+'img/th_'+k+'.webp" alt="" width="320" height="200" loading="lazy"><b>'+t+'</b><i>'+d+'</i></button>').join('')+'</div><button id="pkb" aria-expanded="false" aria-controls="pkp">換風格</button></div><dialog id="upd" aria-label="自動更新檢查"><div class="uh"><h2>自動更新檢查</h2><button class="x">關閉</button></div><p id="ucSum">檢查中…</p><p id="ucNote"></p><div id="ucGroups"></div><p id="ucFoot"></p></dialog>');
  $('#pkb').onclick=()=>pk(!$('#pk').classList.contains('open'));$$('#pk [data-k]').forEach(b=>b.onclick=()=>{pk(false);go(b.dataset.k)});
  $('#upd .x').onclick=()=>$('#upd').close();$('#upd').onclick=e=>{if(e.target.id==='upd')e.target.close()};
  let k=Q.get('style');if(!NAMES[k])try{k=localStorage.getItem(KEY)}catch{}
  if(!NAMES[k])k='star';if(k==='star'&&!gl())k='pro';
  sheet(k+'.css');script(k+'.js').catch(()=>{});if(k==='star')script('three.min.js').catch(()=>{});
  M=await load();H.M=M;await go(k,true)}
boot().catch(e=>{console.error(e);document.documentElement.classList.remove('js')});
})();
