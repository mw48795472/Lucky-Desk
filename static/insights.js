/* Shared by the local dashboard and the browser-only analysis page. */
'use strict';
const WinInsights = (()=>{
  const states={won:'당첨',lost:'미당첨',entered:'결과 대기'};
  const num=n=>n.toLocaleString('ko-KR');
  const percent=p=>{
    if(p==null)return '—';
    if(p>0 && p<.0001)return '0.01% 미만';
    if(p<1 && p>.9999)return '99.99% 초과';
    return Number((100*p).toFixed(p<.01||p>.99?2:1))+'%';
  };
  const escape=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const shift=(date,n)=>new Date(Date.parse(date+'T00:00:00Z')+n*86400000).toISOString().slice(0,10);
  const day=e=>(e.applied||'').slice(0,10);
  const recorded=e=>Object.hasOwn(states,e.state);
  function chance(e){
    const k=e.drawWinners??e.winners, n=e.applicants;
    return Number.isInteger(k)&&Number.isInteger(n)&&k>0&&k<=n&&n<=999999999?k/n:null;
  }
  function records(events,today,days){
    const from=days?shift(today,1-days):'';
    return events.filter(e=>recorded(e)&&(!days||(day(e)>=from&&day(e)<=today)));
  }
  function summary(rows){
    let won=0,lost=0,pending=0,known=0,logMiss=0;
    for(const e of rows){
      if(e.state==='won')won++;
      if(e.state==='lost')lost++;
      if(e.state==='entered'){
        pending++;
        const p=chance(e);
        if(p!==null){known++;logMiss+=Math.log1p(-p)}
      }
    }
    const decided=won+lost;
    return {won,lost,pending,known,decided,total:decided+pending,rate:decided?won/decided:null,
            atLeastOne:known?(logMiss===-Infinity?1:Math.min(1-Number.EPSILON,-Math.expm1(logMiss))):null};
  }
  function breakdown(rows,key){
    const groups=new Map();
    for(const e of rows){
      if(!recorded(e))continue;
      const name=e[key]||'기타';
      if(!groups.has(name))groups.set(name,[]);
      groups.get(name).push(e);
    }
    return [...groups].map(([name,items])=>({name,...summary(items)}))
      .sort((a,b)=>(b.rate??-1)-(a.rate??-1)||b.decided-a.decided);
  }
  function trend(rows,today,days){
    // A missing result leaves a gap. It is never plotted as a loss.
    return Array.from({length:6},(_,i)=>{
      let from,to,label;
      if(days){
        from=shift(today,1-days+i*days/6);
        to=shift(from,days/6-1);
        label=from.slice(5).replace('-','.');
      }else{
        const d=new Date(today.slice(0,7)+'-01T00:00:00Z');
        d.setUTCMonth(d.getUTCMonth()+i-5);
        from=d.toISOString().slice(0,10);
        label=(d.getUTCMonth()+1)+'월';
        d.setUTCMonth(d.getUTCMonth()+1);
        to=shift(d.toISOString().slice(0,10),-1);
        if(to>today)to=today;
      }
      return {from,to,label,...summary(rows.filter(e=>day(e)>=from&&day(e)<=to))};
    });
  }
  const glyphs={
    trophy:'<path d="M7 4h10v5c0 4-2 7-5 7s-5-3-5-7zM7 6H3c0 4 1 6 4.5 7M17 6h4c0 4-1 6-4.5 7M12 16v4m-4 1h8"/>',
    trend:'<path d="M3 17l6-6 4 4 8-10m-6 0h6v6"/>',
    bars:'<path d="M4 4v16h16M8 15h9M8 10h6M8 5h11"/>',
    calc:'<rect x="4" y="2" width="16" height="20" rx="3"/><path d="M8 7h8m-8 5h.1m4 0h.1m4 0h.1m-8 5h.1m4 0h.1m4 0h.1"/>',
    list:'<rect x="4" y="4" width="16" height="17" rx="3"/><path d="M8 2v4m8-4v4M8 11h8m-8 5h5"/>',
    plus:'<path d="M12 5v14M5 12h14"/>',
    edit:'<path d="M4 20l4-1L20 7l-3-3L5 16zM14 7l3 3"/>'
  };
  const icon=name=>`<svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${glyphs[name]}</svg>`;
  function segments(key,options,active){
    return `<div class="wi-switch">${options.map(([k,label])=>`<button type="button" data-wi="${key}" data-param="${k}" aria-pressed="${k===active}">${label}</button>`).join('')}</div>`;
  }
  function overview(s){
    return `<section class="wi-score">
      <div class="wi-scoreTop"><div><h3>내 당첨률</h3><strong>${percent(s.rate)}</strong>
      <p>${s.decided?`결과 확정 ${num(s.decided)}건 중 ${num(s.won)}건 당첨`:'결과가 확정되면 집계됩니다'}</p></div>
      <div class="wi-ring" aria-hidden="true">
        <svg viewBox="0 0 120 120"><circle cx="60" cy="60" r="51" fill="none" stroke="#ffffff26" stroke-width="11"/>
          <circle cx="60" cy="60" r="51" fill="none" stroke="#a0f4bd" stroke-width="11" stroke-linecap="${s.rate?'round':'butt'}" pathLength="100" stroke-dasharray="${100*(s.rate||0)} 100" transform="rotate(-90 60 60)"/></svg>${icon('trophy')}
      </div></div>
      <div class="wi-counts">${[['총 응모',s.total],['당첨',s.won],['미당첨',s.lost],['결과 대기',s.pending]].map(([label,n])=>`<div>${label}<b>${num(n)}<small>건</small></b></div>`).join('')}</div>
    </section>`;
  }
  function chart(rows,today,days){
    const bins=trend(rows,today,days);
    const max=Math.max(.2,Math.ceil(Math.max(...bins.map(b=>b.rate||0))*5)/5);
    const x=i=>4+i*18.4,y=b=>100-(b.rate||0)*100/max;
    const runs=[];
    bins.forEach((b,i)=>{
      if(b.rate===null)return;
      if(!i||bins[i-1].rate===null)runs.push([]);
      runs.at(-1).push([x(i),y(b)]);
    });
    const paths=runs.filter(p=>p.length>=2).map(points=>{
      const line='M'+points.map(p=>p.join(',')).join(' L');
      return `<path d="${line} V100 H${points[0][0]} Z" fill="url(#wi-area)"/>
        <path d="${line}" fill="none" vector-effect="non-scaling-stroke" stroke="#06a771" stroke-linejoin="round" stroke-width="3"/>`;
    }).join('');
    return `<section class="wi-card wi-trend"><div class="wi-head"><h3>${icon('trend')}당첨률 추이</h3><span>${days?days/6+'일 단위':'최근 6개월'} · 응모일 기준</span></div>
      <div class="wi-chart">
      ${[0,.5,1].map(v=>`<div class="wi-gridline" data-bottom="${v*100}"><span>${percent(v*max)}</span></div>`).join('')}
      <svg aria-hidden="true" viewBox="0 0 100 100" preserveAspectRatio="none">
      <defs><linearGradient id="wi-area" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#21c78b" stop-opacity=".24"/><stop offset="1" stop-color="#21c78b" stop-opacity=".02"/></linearGradient></defs>${paths}</svg>
      ${bins.map((b,i)=>`<div class="wi-tick" data-left="${x(i)}">${b.label}</div>
        <div class="wi-point ${b.rate==null?'gap':''}" tabindex="0" data-left="${x(i)}" data-top="${y(b)}" role="img" aria-label="${b.from} ~ ${b.to}, 당첨 ${b.won}건, 확정 ${b.decided}건, 당첨률 ${percent(b.rate)}">
        <b>${percent(b.rate)}</b><span class="wi-tip ${i<2?'first':i>3?'last':''}">${b.from.slice(5)} ~ ${b.to.slice(5)}<br>당첨 ${b.won} / 확정 ${b.decided}건</span></div>`).join('')}
      ${!runs.length?'<p>이 기간에 확정된 결과가 없어요.</p>':''}
      </div></section>`;
  }
  function bars(rows,key){
    const groups=breakdown(rows,key);
    return `<section class="wi-card"><div class="wi-head"><h3>${icon('bars')}유형별 당첨률</h3>
      ${segments('group',[['method','참여 방식'],['source','수집처']],key)}</div>
      <div class="wi-sub">당첨 건수 / 결과 확정 건수</div>
      <div class="wi-groups">${groups.map(g=>`<div class="wi-bar"><span title="${escape(g.name)}">${escape(g.name)}</span>
        <div><i data-width="${100*(g.rate||0)}"></i></div><span>${g.won} / ${g.decided}</span><b>${percent(g.rate)}</b></div>`).join('')||'<p>기록한 응모를 참여 유형별로 비교할 수 있어요.</p>'}</div></section>`;
  }
  function forecast(s){
    return `<div class="wi-forecast"><div><b>대기 중 한 건 이상 당첨될 확률</b><p>${s.known?`결과 대기 ${s.pending}건 중 인원을 저장한 ${s.known}건만 계산 · 독립 추첨 가정`:'결과 대기 행사에 추첨 인원을 저장하면 계산됩니다.'}</p></div><strong>${percent(s.atLeastOne)}</strong></div>`;
  }


  function create(root,actions){
    let events=[],today='',days=0,key='method',status='all',page=0,chosen=null,draft=null;
    const size=8;
    const find=s=>root.querySelector(s);
    const target=()=>events.find(e=>e.id===chosen);
    function calculator(){
      const e=target();
      const options=events.map((e,i)=>[e,i]).filter(([e])=>!e.closed||recorded(e))
        .sort(([a],[b])=>priority(a)-priority(b)||day(b).localeCompare(day(a)));
      function priority(e){return e.state==='entered'?0:e.state==='open'?1:2}
      if(e&&!options.some(([other])=>other===e))options.unshift([e,events.indexOf(e)]);
      const selected=options.map(([row,i])=>`<option value="${i}" ${row===e?'selected':''}>${escape(row.title)} · ${states[row.state]||'미응모'}${row.host?' · '+escape(row.host):''}</option>`).join('');
      const counts=draft||{winners:e?.drawWinners??(e?.winners||''),applicants:e?.applicants??''};
      const field=(name,title,example)=>`<label>${title}<span class="wi-input"><input name="${name}" type="number" min="1" max="999999999" step="1" inputmode="numeric" value="${escape(counts[name])}" placeholder="예) ${example}">명</span></label>`;
      return `<section class="wi-card" id="winCalc"><div class="wi-head"><h3>${icon('calc')}이벤트별 당첨 가능성</h3>
        ${e?.applicants?'<button type="button" data-wi="clear">저장값 삭제</button>':''}</div>
        <select aria-label="확률 계산할 이벤트" id="wi-event"><option value="">직접 계산</option>${selected}</select>
        <div class="wi-fields">${field('winners','당첨 인원','10')}${field('applicants','전체 응모자 수','500')}</div>
        <div class="wi-result"><div role="status" id="wi-odds"></div>${e?'<button type="button" data-wi="save">인원 저장</button>':''}</div>
        <p class="wi-sub">1인 1회 균등 추첨을 가정합니다. 예상 인원을 넣으면 결과도 추정치입니다.</p></section>`;
    }
    function liveOdds(){
      const winners=Number(find('[name=winners]').value);
      const applicants=Number(find('[name=applicants]').value);
      const p=chance({winners,applicants});
      const save=find('[data-wi=save]');
      if(save)save.disabled=p===null;
      const prompt=!winners||!applicants?'두 인원을 모두 입력하세요.':
        winners>applicants?'응모자 수가 당첨 인원보다 적습니다.':'1~999,999,999 사이의 정수를 입력하세요.';
      find('#wi-odds').innerHTML=p===null?`<span>${prompt}</span>`:
        `<strong>${percent(p)}</strong><span>${num(winners)}명 / ${num(applicants)}명</span>`;
    }
    function table(rows){
      const list=rows.filter(e=>status==='all'||e.state===status).sort((a,b)=>
        day(b).localeCompare(day(a))||String(b.applied).localeCompare(String(a.applied)));
      const pages=Math.ceil(list.length/size);
      page=Math.max(0,Math.min(page,pages-1));
      return `<section class="wi-card wi-records" id="winRecords"><div class="wi-head">
        <h3>${icon('list')}응모 기록 <span>${num(list.length)}건</span></h3>
        ${segments('status',[['all','전체'],['entered','결과 대기'],['won','당첨'],['lost','미당첨']],status)}</div>
        <div class="wi-lines">
        ${list.slice(page*size,(page+1)*size).map(e=>{
          const i=events.indexOf(e);
          return `<div class="wi-row">
            <button type="button" class="wi-title" data-wi="edit" data-i="${i}"><b>${escape(e.title)}</b>
              <span>${escape([e.host,e.method,day(e)?.replaceAll('-','.')||'응모일 미정'].filter(Boolean).join(' · '))}</span></button>
            <button type="button" data-wi="calc" data-i="${i}" title="추첨 인원 입력">${chance(e)==null?'확률 계산':'추첨 '+percent(chance(e))}</button>
            <button type="button" class="wi-state ${e.state}" data-wi="edit" data-i="${i}" aria-label="${escape(e.title)} · ${states[e.state]} 수정">${states[e.state]}${icon('edit')}</button></div>`;
        }).join('')||'<p>이 조건에 해당하는 응모 기록이 없습니다.</p>'}
        </div>${pages>1?`<div class="wi-pages"><button type="button" data-wi="prev" ${page===0?'disabled':''}>이전</button>
        ${page+1} / ${pages}<button type="button" data-wi="next" ${page+1===pages?'disabled':''}>다음</button></div>`:''}</section>`;
    }
    function render(){
      const rows=records(events,today,days),s=summary(rows);
      root.innerHTML=`<div class="wi-top"><div><h2>나의 당첨 분석 ${actions.demo?.()?'<small>예시 데이터</small>':''}</h2>
        <p>${days?shift(today,1-days).replaceAll('-','.')+' ~ ':''}${today.replaceAll('-','.')}${days?'':' 기준'} · 응모일 기준으로 집계합니다.</p></div>
        ${segments('period',[[30,'최근 30일'],[90,'최근 90일'],[0,'전체']],days)}</div>
        ${!events.some(recorded)?`<div class="wi-empty">응모 결과를 기록하면 내 당첨률을 볼 수 있어요. <button data-wi="add" type="button">기록 추가</button></div>`:''}
        <div class="wi-layout">${overview(s)}${chart(rows,today,days)}${bars(rows,key)}${calculator()}</div>
        ${forecast(s)}${table(rows)}
        <details class="wi-help"><summary>당첨률과 추첨 확률 계산법</summary>
          <p>내 당첨률은 당첨 건수를 당첨과 미당첨을 합한 건수로 나눕니다. 대기, 미응모, 보관만 한 행사는 제외하며, 확정된 결과가 없으면 — 로 표시합니다. 기록 한 건을 응모 한 건으로 집계합니다. 표본이 적거나 당첨만 기록하면 실제 경향과 다를 수 있습니다.</p>
          <p>이벤트별 추첨 확률은 입력한 당첨 인원 ÷ 전체 응모자 수입니다. 독립된 추첨에서 한 건 이상 당첨될 확률은 1에서 각 미당첨 확률을 모두 곱한 값을 뺍니다. 동일한 행사의 중복 기록, 심사·선착순·가중치 추첨에는 맞지 않습니다.</p></details>`;
      // Use style properties for dynamic measurements under the desktop CSP.
      for(const prop of ['left','top','bottom','width']){
        root.querySelectorAll(`[data-${prop}]`).forEach(el=>el.style[prop]=el.dataset[prop]+'%');
      }
      liveOdds();
    }
    function select(id){
      chosen=id;draft=null;
      find('#winCalc').outerHTML=calculator();liveOdds();
      find('#winCalc').scrollIntoView({block:'center'});
      find('[name=applicants]').focus({preventScroll:true});
    }
    root.addEventListener('input',ev=>{
      if(ev.target.matches('.wi-input input')){
        draft={winners:find('[name=winners]').value,applicants:find('[name=applicants]').value};
        liveOdds();
      }
    });
    root.addEventListener('change',ev=>{
      if(ev.target.id==='wi-event')select(events[ev.target.value]?.id||'');
    });
    root.addEventListener('click',async ev=>{
      const button=ev.target.closest('[data-wi]');
      if(!button)return;
      const {wi,param,i}=button.dataset;
      if(wi==='edit')return actions.edit(events[i]);
      if(wi==='add')return actions.add();
      if(wi==='calc')return select(events[i].id);
      if(wi==='save'||wi==='clear'){
        const e=target();
        if(!e)return;
        button.disabled=true;
        try{
          const counts=wi==='clear'?{clear:true}:{drawWinners:Number(find('[name=winners]').value),applicants:Number(find('[name=applicants]').value)};
          if(!counts.clear&&chance(counts)==null)throw Error('인원을 확인해 주세요.');
          await actions.save(e,counts);
          draft=null;render();
        }catch(error){button.disabled=false;actions.error(error.message)}
        return;
      }
      if(wi==='period'){days=Number(param);page=0}
      if(wi==='group')key=param;
      if(wi==='status'){status=param;page=0}
      if(wi==='prev')page--;
      if(wi==='next')page++;
      render();
      const focus=find(`[data-wi="${wi}"]${param?'[data-param="'+param+'"]':''}`);
      focus?.focus({preventScroll:true});
      if(wi==='next'||wi==='prev')find('#winRecords').scrollIntoView({block:'start'});
    });
    return {select,update(items,date,reset=false){
      if(reset){chosen=null;draft=null;page=0;days=0;status='all'}
      events=items;today=date;
      if(chosen===null||(chosen&&!target())){
        chosen=(items.find(e=>e.state==='entered'&&chance(e)!=null)||
          items.find(e=>e.state==='entered')||items.find(e=>!e.closed&&e.winners))?.id||'';
        draft=null;
      }
      render();
    }};
  }
  return {create,chance,records,breakdown,trend,percent,summary,escape,shift,icon};
})();
if(typeof module!=='undefined')module.exports=WinInsights;
