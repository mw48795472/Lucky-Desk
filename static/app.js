"use strict";
const $ = selector => document.querySelector(selector);
const paths = {
  grid:'<rect x="3" y="3" width="7" height="7" rx="1.4"/><rect x="14" y="3" width="7" height="7" rx="1.4"/><rect x="3" y="14" width="7" height="7" rx="1.4"/><rect x="14" y="14" width="7" height="7" rx="1.4"/>',
  bookmark:'<path d="M5.5 5a2 2 0 012-2h9a2 2 0 012 2v16L12 17l-6.5 4z"/>',
  calendar:'<rect x="3" y="5" width="18" height="16" rx="3"/><path d="M3 10h18M8 3v4m8-4v4"/>',
  checkCircle:'<circle cx="12" cy="12" r="9.5"/><path d="m8 12 3 3 5-6"/>',
  settings:'<path d="m10 2-.5 2.3-2.3 1.3L5 5 3 8.5 4.7 10v3.7L3 15.5 5 19l2.2-.6 2.3 1.3L10 22h4l.6-2.3 2.2-1.3 2.2.6 2-3.5-1.7-1.8V10L21 8.5 19 5l-2.2.6-2.2-1.3L14 2Z"/><circle cx="12" cy="12" r="3.3"/>',
  plus:'<path d="M12 5v14M5 12h14"/>',
  sparkles:'<path fill="currentColor" stroke="none" d="M10 3Q11.5 12 20 13Q11.5 14 10 23Q8.5 14 0 13Q8.5 12 10 3M18 0Q19 5 24 6Q19 7 18 12Q17 7 12 6Q17 5 18 0M19 16Q20 19 23 20Q20 21 19 24Q18 21 15 20Q18 19 19 16"/>',
  arrow:'<path d="M5 12h14m-6-6 6 6-6 6"/>',
  filter:'<path d="M3 7h4m4 0h10M3 17h10m4 0h4"/><circle cx="9" cy="7" r="2.5"/><circle cx="15" cy="17" r="2.5"/>',
  refresh:'<path d="M20 10a8 8 0 0 0-14-4L3 9m0-5v5h5m-4 5a8 8 0 0 0 14 4l3-3m0 5v-5h-5"/>',
  search:'<circle cx="10.5" cy="10.5" r="7"/><path d="m16 16 5 5"/>',
  down:'<path d="m6 9 6 6 6-6"/>',right:'<path d="m9 6 6 6-6 6"/>',left:'<path d="m15 6-6 6 6 6"/>',
  external:'<path d="M14 4h6v6m0-6L10 14M10 5H5a1 1 0 0 0-1 1v13a1 1 0 0 0 1 1h13a1 1 0 0 0 1-1v-5"/>',
  clock:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.5 2"/>',
  gift:'<rect x="3" y="8" width="18" height="4.5" rx="1"/><path d="M5 12.5V20a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1v-7.5M12 8v13M12 8C3 9 4 3 7.5 3 10 3 12 8 12 8Zm0 0c9 1 8-5 4.5-5C14 3 12 8 12 8Z"/>',
  trophy:'<path d="M7 3h10v6c0 5-3 7-5 7s-5-2-5-7ZM7 5H3c0 5 2 7 4.8 7M17 5h4c0 5-2 7-4.8 7M12 16v5m-4 0h8"/>',
  x:'<path d="m6 6 12 12M6 18 18 6"/>', check:'<path d="m5 12 4 4L19 6"/>',
  download:'<path d="M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4"/>',
};
function icon(name, size=18) {
  return `<svg class="ico" aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round">${paths[name]}</svg>`;
}
document.querySelectorAll('[data-icon]').forEach(el=>el.outerHTML=icon(el.dataset.icon));
const esc = s => String(s ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const labels = {open:'미응모',entered:'응모 완료',won:'당첨',lost:'미당첨'};
const blank = () => ({method:'',source:'',sns:'',winners:'',time:''});
const ui = {view:'home',tab:'active',filter:blank(),sort:'end',page:1,query:null,day:'',month:'',busy:false};
let data = {events:[],today:'',feeds:[],methods:[]}, toastTimer;
const eventById = id=>data.events.find(e=>e.id===id);
const byDate = (d,year=false)=>d ? d.slice(year?0:5).replaceAll('-','.') : '미정';
const mmdd = d => d ? d.slice(5).replace('-','.') : '미정';
const modal = $('#modal');
const pageSize = 12;
let autoAI=false;
function syncAiSwitches() {
  document.querySelectorAll('.aiSwitch').forEach(el=>el.setAttribute('aria-checked',String(autoAI)));
}
function toggleAutoAI() {
  autoAI=!autoAI;
  syncAiSwitches();
  try { localStorage.setItem('luckyDesk.autoAI', String(autoAI)) }
  catch { toast('이 탭에서만 설정을 유지합니다.');return }
  if(!modal.open)toast(autoAI?'다음 검색부터 로컬 AI로 요약합니다.':'AI 요약을 수동으로 전환했습니다.');
}
const localDate = () => new Date(Date.now()+9*3600000).toISOString().slice(0,10);
function toast(msg) {
  $('#toast').textContent=msg;
  $('#toast').hidden=false;
  clearTimeout(toastTimer);
  toastTimer=setTimeout(()=>$('#toast').hidden=true,3000);
}
async function api(path, body) {
  const res=await fetch('/api/'+path,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{});
  const info=await res.json();
  if(!res.ok) throw new Error(info.error||'요청을 처리할 수 없습니다.');
  return info;
}
function error(e) {toast(e.message==='Failed to fetch'?'로컬 서버 연결을 확인하세요.':e.message)}
function group(e) {return data.events.filter(other=>other.group===e.group&&e.id!==other.id)}
function endTime(e) {return e.until && !e.until.includes('T00:00:00') ? e.until.slice(11,16) : ''}
function deadline(e) {
  const value=e.closed?'마감':e.days===null?'미정':e.days===0?'오늘 마감':'D-'+e.days;
  return `<div class="deadline ${e.closed?'closed':e.days!==null&&e.days<=2?'urgent':''}"><b>${value}</b><small>${e.end?mmdd(e.end):''} ${endTime(e)}</small></div>`;
}
function art(e) {
  const s=e.title.toLowerCase();
  const art = /네이버|페이/.test(s)?['pay','<path fill="#08c75a" d="M6 5h28v30H6z" rx="8"/><path fill="white" d="M12 12h5l6 8.5V12h5v16h-5l-6-8.5V28h-5Z"/>']:
    /커피|라떼|아메리카노|카페|스타벅스|투썸|음료|라테/.test(s)?['coffee','<g transform="rotate(10 20 20)"><path fill="#fcfaf3" d="M9 11h22l-3.2 24q-8 3-15.6 0Z"/><path fill="#e4d5be" d="M25 12h6l-3 23-4 .8Z"/><path fill="#92532e" d="M8 7h24l1.3 5H6.7Z"/><path fill="#653924" d="M10 4h20l1 4H9Z"/><path fill="#169367" d="m9.5 16 21 .1L29 29H11Z"/><circle cx="20" cy="22" r="4.6" fill="#fffcdf"/><path d="M18 24q-3-5 4-5-3 1-4 5M22 20q3 5-3 5Z" fill="#37825f"/></g>']:
    /치킨|버거|피자|햄버거/.test(s)?['food','<path stroke="#fff6e7" stroke-linecap="round" stroke-width="6" d="M9 31l11-11M7 28l4 5"/><path fill="#e68220" d="M11 24C10 14 19 3 27 5c12 2 11 20-4 22l-8 1Z"/><path stroke="#ffc65b" stroke-linecap="round" stroke-width="4" d="M18 16q3-7 9-6"/>']:
    /상품권|쿠폰|권|카드|기프티|티켓/.test(s)?['ticket','<g transform="rotate(-15 20 20)"><rect x="6" y="8" width="30" height="21" rx="4" fill="#7c64d8"/><rect x="3" y="12" width="31" height="20" rx="4" fill="#ac8bfd"/><path d="M25 12v20" stroke="#fff" stroke-dasharray="3 2"/><path fill="#fff" d="m14 15 2 4.5 5 .7-3.6 3.6.9 5-4.3-2.4-4.3 2.4.9-5L7 20l5-.5Z"/></g>']:
    ['box','<rect fill="#ff876e" x="6" y="14" width="28" height="21" rx="3"/><path stroke="#eb6b57" stroke-width="3" fill="none" d="M20 13Q4 11 10 5Q16 1 20 13Q24 1 30 5Q36 11 20 13Z"/><rect fill="#ff624f" x="3" y="12" width="34" height="8" rx="2"/><path fill="#ffe082" d="M17 12h6v23h-6z"/>'];
  return `<span class="art ${art[0]}"><svg viewBox="0 0 40 40" width="34" height="34" aria-hidden="true">${art[1]}</svg></span>`;
}
function bookmark(e) {
  const label=e.saved?'보관함에서 빼기':'보관함에 담기';
  return `<button data-action="save" data-id="${e.id}" class="icon save ${e.saved?'on':''}" title="${label}" aria-label="${esc(e.title)} ${label}" aria-pressed="${e.saved}">${icon('bookmark',20)}</button>`;
}
function link(e,cls='outline',label='응모하기') {
  return e.url ? `<a class="${cls}" href="${esc(e.url)}" target="_blank" rel="noopener noreferrer" title="${esc(e.source)}에서 열기">${label}${icon('external',15)}</a>` : '';
}
function row(e) {
  const duplicate=group(e).some(other=>other.state!=='open');
  const entered=e.state!=='open';
  return `<article data-row="${e.id}" class="row ${e.closed?'past':''}">
    ${bookmark(e)}
    <button class="event" data-id="${e.id}" data-action="detail">${art(e)}
      <span class="desc"><strong>${esc(e.title)}</strong><small>${esc(e.host)}<em>·</em>${esc(e.source)}${duplicate?' <b class="alert">유사 응모</b>':''}</small></span></button>
    <div class="type"><span class="tag m${data.methods.indexOf(e.method)}">${esc(e.method)}</span></div>
    <div class="people">${e.winners?e.winners.toLocaleString()+'명':'미정'}</div>
    ${deadline(e)}
    <div class="rowActions">
    ${entered?`<button class="status ${e.state}" data-id="${e.id}" data-action="detail">${icon(e.state==='won'?'trophy':'check',16)}${labels[e.state]}</button>`:
    (e.closed||!e.url?`<button class="outline" data-id="${e.id}" data-action="detail">상세 보기</button>`: link(e)) +
    `<button class="icon done" data-id="${e.id}" data-action="done" aria-label="${esc(e.title)} 응모 완료로 표시" title="응모 완료로 표시">${icon('checkCircle',22)}</button>`}
    </div></article>`;
}
function counters() {
  const active=data.events.filter(e=>!e.closed);
  const values=[['gift','진행 중','active',active.length],['clock','오늘 마감','today',active.filter(e=>e.days===0).length],
    ['checkCircle','응모 완료','entered',data.events.filter(e=>e.state!=='open').length],
    ['trophy','당첨','won',data.events.filter(e=>e.state==='won').length]];
  $('#stats').innerHTML=values.map(([img,label,key,count])=>`<button data-stat="${key}">
    <span class="statIcon ${key}">${icon(img,24)}</span><span class="statText">${label}<b>${count.toLocaleString()}<small>건</small></b></span>${icon('right',16)}</button>`).join('');
}
function tabs() {
  if(ui.query) return [['all','검색 결과'],['new','미응모'],['saved','보관함']];
  if(ui.view==='history') return [['entered','전체'],['pending','발표 대기'],['won','당첨'],['lost','미당첨']];
  if(ui.view==='saved') return [['all','전체'],['new','미응모'],['closed','마감']];
  if(ui.view==='calendar') return [['all','전체'],['end','마감일'],['announcement','발표일']];
  return [['active','진행 중'],['today','오늘 마감'],['new','미응모'],['manual','직접 등록'],['closed','마감']];
}
function filtered() {
  let rows=ui.query ? ui.query.ids.map(eventById).filter(Boolean) : [...data.events];
  if(ui.view==='saved') rows=rows.filter(e=>e.saved);
  if(ui.view==='history') rows=rows.filter(e=>e.state!=='open');
  if(ui.view==='calendar') rows=rows.filter(e=>(ui.tab!=='announcement'&&e.end===ui.day)||(ui.tab!=='end'&&e.state!=='open'&&e.announcement===ui.day));
  const rules={active:e=>!e.closed,today:e=>e.days===0&&!e.closed,new:e=>!e.closed&&e.state==='open',
    saved:e=>e.saved,manual:e=>e.source==='직접 등록',closed:e=>e.closed,pending:e=>e.state==='entered',
    won:e=>e.state==='won',lost:e=>e.state==='lost'};
  if(rules[ui.tab]) rows=rows.filter(rules[ui.tab]);
  const {method,source,sns,winners,time}=ui.filter;
  const term=$('#keyword').value.trim().toLowerCase().replaceAll(' ','');
  rows=rows.filter(e=>(!method||method===e.method)&&(!source||source===e.source)&&(!sns||e.sns===(sns==='yes'))&&
    (!winners||e.winners>=Number(winners))&&(!time||(!e.closed&&e.days!==null&&e.days<=Number(time)))&&
    (!term||[e.host,e.title,e.steps,e.prize,e.source,e.platform,e.details,e.memo].join(' ').toLowerCase().replaceAll(' ','').includes(term)));
  const when = e=>(e.end||'9999')+'T'+(endTime(e)||'23:59');
  if(ui.sort==='end') {
    const seen=new Set(), repeats=new Set();
    for(const e of rows) {
      if(seen.has(e.group))repeats.add(e.id);
      seen.add(e.group);
    }
    rows.sort((a,b)=>when(a).localeCompare(when(b))||Number(repeats.has(a.id))-Number(repeats.has(b.id))||b.winners-a.winners);
  }
  if(ui.sort==='newest') rows.sort((a,b)=>b.created.localeCompare(a.created));
  if(ui.sort==='most') rows.sort((a,b)=>b.winners-a.winners);
  if(ui.sort==='applied') rows.sort((a,b)=>b.applied.localeCompare(a.applied));
  if(ui.sort==='result') rows.sort((a,b)=>(a.announcement||'9999').localeCompare(b.announcement||'9999'));
  return rows;
}

function opts(items, selected) {
  return items.map(v=>{const [key,label]=Array.isArray(v)?v:[v,v];return `<option value="${esc(key)}" ${selected===key?'selected':''}>${esc(label)}</option>`}).join('');
}
function list() {
  const items=filtered();
  const pages=Math.ceil(items.length/pageSize);
  ui.page=Math.max(1,Math.min(ui.page,pages));
  const start=(ui.page-1)*pageSize;
  const names={home:ui.query?'검색 결과':'이벤트 목록',saved:'보관함',history:'응모 내역',calendar:mmdd(ui.day)+' 일정'};
  $('#listTitle').textContent=names[ui.view];
  $('#count').textContent=items.length;
  $('#tabs').innerHTML=tabs().map(([key,label])=>`<button data-tab="${key}" aria-pressed="${key===ui.tab}">${label}</button>`).join('');
  const sorts=[['end','마감 임박순'],['newest','최신 등록순'],['most','당첨 인원순'],['result','발표일순']];
  if(ui.view==='history') sorts.unshift(['applied','응모 최신순']);
  if(ui.query) sorts.unshift(['rank','관련도순']);
  $('#sort').innerHTML=opts(sorts,ui.sort);
  const filters=Object.entries(ui.filter).filter(([,val])=>val);
  $('#filterCount').textContent=filters.length||'';
  $('#filterBtn').classList.toggle('selected',!!filters.length);
  $('#appliedFilters').innerHTML=filters.map(([key,val])=>`<button class="chip" data-clear="${key}">${esc(({sns:val==='no'?'SNS 없이':'SNS 참여',winners:val+'명 이상',time:val+'일 이내 마감'})[key]||val)}${icon('x',14)}</button>`).join('');
  const empty=ui.busy?'공개 이벤트를 불러오고 있습니다.':ui.view==='calendar'?'이 날짜에 해당하는 일정이 없습니다.':ui.view==='saved'?'책갈피를 눌러 관심 있는 이벤트를 담아보세요.':ui.view==='history'?'참여 후 체크하면 응모 내역이 여기에 모입니다.':'조건에 맞는 이벤트가 없습니다.';
  $('#results').innerHTML=items.length?`<div class="columns"><span></span><span>이벤트 · 경품</span><span>참여 방식</span><span>당첨 인원</span><span>마감일</span><span>응모 관리</span></div>`+
     items.slice(start,start+pageSize).map(row).join(''):`<div class="empty">${icon('gift',32)}${empty}<button class="outline" data-nav="home">전체 목록 보기</button></div>`;
  let nums='';
  const first=Math.max(1,Math.min(pages-4,ui.page-2));
  for(let n=first;n<=Math.min(pages,first+4);n++) nums+=`<button class="${n===ui.page?'active':''}" data-page="${n}">${n}</button>`;
  $('#pages').innerHTML=pages<2?'':`<button data-page="${ui.page-1}" ${ui.page===1?'disabled':''} aria-label="이전 페이지">${icon('left')}</button>${nums}<button data-page="${ui.page+1}" ${ui.page===pages?'disabled':''} aria-label="다음 페이지">${icon('right')}</button>`;
}
function calendar() {
  const month=new Date(ui.month+'-01T00:00:00Z'), year=month.getUTCFullYear(), m=month.getUTCMonth();
  const days=new Date(Date.UTC(year,m+1,0)).getUTCDate();
  let html='<div class="calHead"><button class="icon" data-month="-1" aria-label="이전 달">'+icon('left')+'</button><h2>'+year+'년 '+(m+1)+'월</h2><button class="icon" data-month="1" aria-label="다음 달">'+icon('right')+'</button><button class="outline" data-month="0">오늘</button></div>';
  html+='<div class="week">'+Array.from('일월화수목금토').map(d=>'<b>'+d+'</b>').join('')+'<span></span>'.repeat(month.getUTCDay());
  for(let i=1;i<=days;i++) {
    const day=ui.month+'-'+String(i).padStart(2,'0');
    const end=data.events.filter(e=>e.end===day).length;
    const announce=data.events.filter(e=>e.state!=='open'&&e.announcement===day).length;
    html+=`<button class="${ui.day===day?'chosen':''} ${day===data.today?'now':''}" data-day="${day}"><b>${i}</b>${end?'<small>마감 '+end+'</small>':''}${announce?'<small class="prize">발표 '+announce+'</small>':''}</button>`;
  }
  $('#calendar').innerHTML=html+'</div>';
}
function render() {
  document.querySelectorAll('nav button').forEach(el=>el.classList.toggle('active',ui.view===el.dataset.nav));
  $('#hero').hidden=ui.view!=='home';
  $('#stats').hidden=ui.view!=='home'||!!ui.query;
  $('#calendar').hidden=ui.view!=='calendar';
  $('#response').hidden=!ui.query;
  if(ui.view==='calendar') calendar();
  if(ui.query) showAnswer();
  const stamp=data.feeds.map(x=>x.fetched).filter(Boolean).sort().pop();
  $('#syncTime').textContent=ui.busy?'수집 중…':stamp?(stamp.startsWith(data.today)?'오늘':mmdd(stamp))+' '+stamp.slice(11,16)+' 업데이트':'목록 새로고침';
  $('.refresh').disabled=ui.busy;
  const errors=data.feeds.filter(f=>f.error);
  $('#warning').hidden=!errors.length;
  $('#warning').textContent=errors.map(f=>f.source+' 수집 실패 · '+f.error).join(' ');
  counters();list();
}
function go(view='home',tab='',query=null) {
  Object.assign(ui,{view,tab,query,filter:blank(),page:1,day:data.today,month:data.today.slice(0,7),
     sort:query?'rank':view==='history'?'applied':'end'});
  ui.tab=tab||tabs()[0][0];
  $('#keyword').value='';
  $('#question').value=query?.text||'';
  render();
  window.scrollTo(0,0);
}
async function load() {
  data=await api('data');
  render();
}
async function refresh(auto=false) {
  if(ui.busy)return;
  ui.busy=true;
  const prev=data.events.length;
  render();
  try {
    await api('refresh',{auto});
    await load();
    if(!auto) toast(data.feeds.some(f=>f.error)?'수집 상태를 확인하세요.':`새 이벤트 ${Math.max(0,data.events.length-prev)}건 · 기존 기록을 유지했습니다.`);
  } finally {ui.busy=false;render()}
}
function dialog(title,body,cls='') {
  modal.className=cls;
  modal.innerHTML=`<div class="dialogTop"><h2 id="dialogTitle">${esc(title)}</h2><button class="icon" data-action="close" aria-label="닫기">${icon('x',22)}</button></div>${body}`;
  if(!modal.open)modal.showModal();
  modal.scrollTop=0;
}
function filters() {
  const f=ui.filter;
  const select=(key,label,items)=>`<label>${label}<select name="${key}">${opts([['','전체'],...items],f[key])}</select></label>`;
  dialog('상세 필터',`<form id="filters" class="form">
    ${select('source','수집처',[...data.feeds.map(f=>f.source),'직접 등록'])}
    ${select('method','참여 방식',data.methods)}
    ${select('sns','소셜 미디어',[['no','SNS 없이 참여'],['yes','SNS 참여']])}
    ${select('winners','당첨 인원',['10','50','100','500'].map(v=>[v,v+'명 이상']))}
    ${select('time','마감일',['1','3','7'].map(v=>[v,v+'일 이내 마감']))}
    <div class="bottom"><button class="outline" type="button" data-action="reset">초기화</button><button class="primary">필터 적용</button></div></form>`);
}
function details(e) {
  const info=(key,value)=>value?`<dt>${key}</dt><dd>${esc(value)}</dd>`:'';
  const similar=group(e);
  const manual=e.source==='직접 등록';
  dialog('이벤트 상세',`<div class="detail">
    <div class="heading">${art(e)}<div><small>${esc(e.host)}</small><h3>${esc(e.title)}</h3></div>${bookmark(e)}</div>
    ${similar.length?`<section class="notice">주최사와 마감일, 인원이 같은 공지가 있습니다. 중복 응모 여부를 확인하세요.
    ${similar.map(s=>`<button data-action="detail" data-id="${s.id}">${esc(s.title)} · ${labels[s.state]} ${icon('right',14)}</button>`).join('')}</section>`:''}
    <dl>${info('마감일',byDate(e.end,true)+' '+endTime(e))}${info('발표일',byDate(e.announcement,true))}${info('참여 방식',e.platform+' · '+e.method)}
    ${info('당첨 인원',e.winners?e.winners.toLocaleString()+'명':'미정')}${info('경품',e.prize)}${info('참여 방법',e.steps)}${info('공지 내용',e.details)}${info('발표 안내',e.result!==e.announcement?e.result:'')}
    ${info('출처',e.source+(e.url?' · '+new URL(e.url).hostname:''))}${info('응모 기록',e.applied?byDate(e.applied.slice(0,10),true)+' '+e.applied.slice(11,16):'')}</dl>
    <form class="form" id="record" data-id="${e.id}"><label>응모 상태<select name="state">${opts(Object.entries(labels),e.state)}</select></label>
    <label>개인 메모<textarea name="memo" maxlength="2000" rows="2" placeholder="응모 계정, 수령 여부 등을 메모하세요.">${esc(e.memo)}</textarea></label>
    <div class="bottom">${link(e,'outline','원문 열기')}<button class="primary">기록 저장</button></div></form>
    ${manual?`<div class="modify"><button data-action="edit" data-id="${e.id}">이벤트 수정</button><button class="alert" data-id="${e.id}" data-action="delete">삭제</button></div>`:''}</div>`,'wide');
}
function edit(e={}) {
  function input(key,label,placeholder='',type='text',extra='') {
    return `<label>${label}<input name="${key}" value="${esc(e[key])}" placeholder="${placeholder}" type="${type}" ${extra}></label>`;
  }
  dialog(e.id?'이벤트 수정':'이벤트 추가',`<form class="form" id="edit" data-id="${e.id||''}">
    ${input('title','이벤트명 *','예: 연말 만족도 조사','text','required maxlength="200"')}
    ${input('url','원문 링크','https://','url','maxlength="2048"')}
    <div class="two">${input('host','주최사','기관 또는 브랜드')}${input('platform','참여 사이트','웹사이트, 인스타그램 등')}</div>
    ${input('prize','경품','예: 아메리카노 1잔','text','maxlength="500"')}
    <div class="two">${input('end','마감일','','date')}${input('announcement','발표일','','date')}</div>
    <div class="two"><label>참여 방식<select name="method">${opts(data.methods,e.method||'기타')}</select></label>${input('winners','당첨 인원','미정','number','min="0" max="99999999"')}</div>
    <label class="checkbox"><input type="checkbox" name="sns" ${e.sns?'checked':''}>SNS 계정이 필요해요</label>
    <label>참여 방법과 공지 본문<textarea rows="4" name="steps" maxlength="12000" placeholder="응모 조건과 유의사항을 붙여 넣으면 AI 검색에 활용됩니다.">${esc(e.steps)}</textarea></label>
    <div class="bottom"><button type="button" class="outline" data-action="close">취소</button><button class="primary">이벤트 저장</button></div></form>`,'wide');
}
async function settings() {
  dialog('설정 및 데이터',`<div class="settings"><h3>공개 이벤트 수집</h3>
    <p>대시보드를 열 때 마지막 수집 후 6시간이 지나면 갱신합니다. 수동 새로고침은 1분 간격으로 가능합니다.</p>
    ${data.feeds.map(f=>`<div class="feed"><a href="${esc(f.url)}" target="_blank" rel="noopener noreferrer">${esc(f.source)} ${icon('external',14)}</a><small>${f.fetched?f.fetched.slice(0,16).replace('T',' ')+' · '+f.size+'건':'수집 전'}</small></div>`).join('')}
    <h3>로컬 AI 요약</h3><p id="model">Ollama 연결 확인 중…</p>
    <button class="aiSwitch" data-action="autoAI" role="switch" aria-checked="false">검색할 때 AI 자동 요약<span></span></button>
    <p>검색한 상위 공지 2건과 질문만 이 PC의 Qwen3에 보냅니다. 메모는 포함하지 않습니다. 응모와 발표 확인은 원문에서 직접 진행하세요.</p>
    <h3>내 데이터</h3><p>등록된 이벤트 ${data.events.length}건과 개인 기록은 이 PC의 SQLite 파일에 저장됩니다.</p>
    <button class="outline" data-action="export">${icon('download')} 전체 기록 내보내기 (.json)</button></div>`);
  syncAiSwitches();
  const model=await api('model');
  if($('#model'))$('#model').textContent=model.ready?'연결됨 · '+model.model:'Ollama에서 qwen3:4b를 실행하면 AI 요약을 사용할 수 있습니다.';
}
function exportData(){
  const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));
  const a=document.createElement('a');a.href=url;a.download='LuckyDesk-'+data.today+'.json';a.click();
  setTimeout(()=>URL.revokeObjectURL(url),2000);
}

function showAnswer() {
  const q=ui.query, rows=(q.refs||q.ids).slice(0,2).map(eventById).filter(Boolean);
  const msg=rows.length?rows.map((e,i)=>{
    const date=q.text.includes('발표')?'발표 '+(e.announcement||e.result||'미정'):'마감 '+mmdd(e.end);
    const text=/자격|주의|제한/.test(q.text)&&e.details?e.details:e.steps||e.method;
    return `[${i+1}] ${e.host} · ${e.title} (${date}) — ${text.slice(0,125)}${text.length>125?'…':''}`;
  }).join('\n'):'일치하는 자료가 없습니다. 경품명이나 참여 방식으로 다시 검색해 보세요.';
  $('#response').innerHTML=`<div class="titlebar"><h3>${icon('sparkles')} ${q.answer?'AI 요약':'공지 검색'} · ${esc(q.text)}</h3><button class="icon" data-nav="home" aria-label="검색 종료">${icon('x')}</button></div>
    <p>${esc(q.answer||msg)}</p><div class="sources">${rows.map((e,i)=>`<button class="chip" data-action="detail" data-id="${e.id}">[${i+1}] ${esc(e.host)} ${icon('right',14)}</button>`).join('')}
    ${!q.answer&&rows.length?`<button class="primary" data-action="ai" ${q.loading?'disabled':''}>${icon('sparkles',16)}${q.loading?'로컬 AI 요약 중…':'AI로 요약하기'}</button>`:''}</div>
    ${q.note?'<small>'+esc(q.note)+'</small>':''}`;
}
let serial=0;
async function search(text) {
  if(!text.trim())return;
  const ticket=++serial;
  const {ids}=await api('search',{question:text});
  if(ticket!==serial)return;
  go('home','all',{text,ids});
  if(autoAI&&ids.length)await generate();
}
async function generate() {
  const q=ui.query;
  if(!q||q.loading)return;
  q.loading=true;q.note='이 PC의 Qwen3가 공지를 읽는 동안 아래 목록을 이용할 수 있습니다.';showAnswer();
  const started=performance.now();
  const timer=setInterval(()=>{
    const label=$('#response [data-action="ai"]');
    if(ui.query===q&&label)label.textContent='로컬 AI 요약 중 · '+Math.floor((performance.now()-started)/1000)+'초';
  },1000);
  try {
    const out=await api('answer',{question:q.text});
    q.answer=out.answer;
    q.refs=out.refs;
    const messages={
      cached:'Qwen3 · 같은 질문과 공지의 이전 요약입니다. 응모 전 원문을 확인하세요.',
      generated:'Qwen3 · 응모 전 원문을 확인하세요.',
      busy:'이전 요약을 생성 중입니다. 잠시 후 다시 시도하세요.',
      offline:'Ollama 또는 qwen3:4b를 찾지 못했습니다. 공지 검색은 계속 이용할 수 있습니다.',
      invalid:'답변의 출처를 확인하지 못해 공지 내용을 보여드립니다.',
      empty:'일치하는 공지가 없습니다. 다시 검색해 보세요.'
    };
    q.note=messages[out.status]||'로컬 AI 요약에 실패해 공지 내용을 보여드립니다.';
  } catch(e) {q.note='AI 요약에 실패했습니다. 공지 내용은 계속 볼 수 있습니다.'}
  finally {clearInterval(timer);q.loading=false;if(ui.query===q)showAnswer()}
}
async function mark(id,fields) {
  await api('mark',{id,...fields});
  await load();
  if(modal.open&&modal.querySelector('#record')?.dataset.id===id&&'saved' in fields) {
    modal.querySelector('.save').outerHTML=bookmark(eventById(id));
  }
}
async function click(event) {
  const btn=event.target.closest('button');
  const hit=btn||event.target.closest('[data-row]');
  if(!hit||event.target.closest('a'))return;
  const d=hit.dataset;
  const id=d.id||d.row, e=eventById(id);
  if(d.nav)go(d.nav);
  else if(d.stat)go(['won','entered'].includes(d.stat)?'history':'home',d.stat);
  else if(d.tab){ui.tab=d.tab;ui.page=1;list()}
  else if(d.query)await search(d.query);
  else if(d.page){ui.page=Number(d.page);list();$('#listing').scrollIntoView()}
  else if(d.clear){ui.filter[d.clear]='';ui.page=1;list()}
  else if(d.day){ui.day=d.day;ui.tab='all';ui.page=1;render()}
  else if(d.month){
    const dt=new Date(ui.month+'-01T00:00:00Z');dt.setUTCMonth(dt.getUTCMonth()+Number(d.month));
    ui.day=d.month==='0'?data.today:dt.toISOString().slice(0,10);
    ui.month=ui.day.slice(0,7);ui.page=1;render();
  } else if(d.action==='save') {
    await mark(id,{saved:!e.saved});toast(e.saved?'보관함에서 뺐습니다.':'보관함에 담았습니다.');
  } else if(d.action==='done') {
    await mark(id,{state:'entered'});toast('응모 완료로 기록했습니다. 상세 화면에서 변경할 수 있습니다.');
  } else if(d.action==='detail'||d.row)details(e);
  else if(d.action==='create')edit();
  else if(d.action==='edit')edit(e);
  else if(d.action==='close')modal.close();
  else if(d.action==='filters')filters();
  else if(d.action==='reset'){ui.filter=blank();modal.close();ui.page=1;list()}
  else if(d.action==='settings')await settings();
  else if(d.action==='export')exportData();
  else if(d.action==='refresh')await refresh();
  else if(d.action==='ai')await generate();
  else if(d.action==='autoAI')toggleAutoAI();
  else if(d.action==='delete') {
    dialog('이벤트 삭제',`<div class="form"><p>‘${esc(e.title)}’ 이벤트와 응모 기록을 삭제할까요?</p><div class="bottom"><button class="outline" data-id="${id}" data-action="detail">취소</button><button class="danger" data-id="${id}" data-action="remove">삭제</button></div></div>`);
  } else if(d.action==='remove') {
    await api('delete',{id});modal.close();await load();toast('삭제했습니다.');
  }
}
async function submit(form) {
  const fields=Object.fromEntries(new FormData(form));
  const id=form.dataset.id;
  if(form.id==='ask')await search($('#question').value.trim());
  else if(form.id==='filters'){ui.filter=fields;ui.page=1;modal.close();list()}
  else if(form.id==='record'){
    await mark(id,fields);modal.close();toast('기록을 저장했습니다.');
  } else if(form.id==='edit') {
    const result=await api('save',{...fields,id,sns:fields.sns==='on'});
    modal.close();await load();go('home','manual');details(eventById(result.id));toast('저장했습니다.');
  }
}
document.addEventListener('click',ev=>click(ev).catch(error));
document.addEventListener('submit',ev=>{
  ev.preventDefault();
  const form=ev.target;
  form.querySelector('.error')?.remove();
  submit(form).catch(e=>{
    if(form.id==='ask')return error(e);
    const p=document.createElement('p');p.className='error';p.textContent=e.message;form.querySelector('.bottom').before(p);
  });
});
modal.addEventListener('click',ev=>{
  if(ev.target===modal){
    const b=modal.getBoundingClientRect();
    if(ev.clientX<b.left||ev.clientX>b.right||ev.clientY<b.top||ev.clientY>b.bottom)modal.close();
  }
});
$('#keyword').addEventListener('input',()=>{ui.page=1;list()});
$('#sort').addEventListener('change',e=>{ui.sort=e.target.value;ui.page=1;list()});
async function start() {
  try { autoAI=localStorage.getItem('luckyDesk.autoAI')==='true' } catch { autoAI=false }
  syncAiSwitches();
  await load();
  if(data.feeds.some(f=>!f.attempted||Date.now()-Date.parse(f.attempted)>=21600000))await refresh(true);
  setInterval(()=>{
    if(!document.hidden&&!modal.open&&(localDate()!==data.today||data.events.some(e=>!e.closed&&e.until&&Date.parse(e.until)<=Date.now())))load().catch(error);
  },30000);
  document.addEventListener('visibilitychange',()=>{if(!document.hidden&&!modal.open)load().catch(error)});
}
start().catch(error);
