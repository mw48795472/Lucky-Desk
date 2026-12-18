'use strict';
// Form providers can appear inside a post from a different event platform.
const SurveyPlatforms=(()=>{
  const fixed=['','네이버폼','구글폼','댓글형','구독 인증'];
  let selection='';
  function names(event){
    const platforms=new Set();
    const name=String(event.platform||'').trim();
    if(name)platforms.add(name);
    const links=SurveyDraft.links(event);
    if(links.some(u=>u.startsWith('https://form.naver.com/'))||/네이버\s*폼|naver\s*form/i.test(name))platforms.add('네이버폼');
    if(links.some(u=>/^https:\/\/(?:docs\.google\.com|forms\.gle)\//.test(u))||/구글\s*(?:폼|설문)|google\s*form/i.test(name))platforms.add('구글폼');
    if(CommentDraft.eligible(event))platforms.add('댓글형');
    if(ProofEvents.eligible(event))platforms.add('구독 인증');
    return platforms;
  }

  function filter(rows,refresh){
    const bar=document.getElementById('surveyPlatforms');
    const counts=new Map();
    const filtered=[];
    for(const row of rows){
      const providers=names(row);
      if(!selection||providers.has(selection))filtered.push(row);
      for(const name of providers)counts.set(name,(counts.get(name)||0)+1);
    }
    if(!bar.childElementCount){
      for(const value of fixed){
        const button=document.createElement('button');
        button.type='button';
        button.value=value;
        button.textContent=value||'전체 플랫폼';
        button.append(document.createElement('span'));
        button.onclick=()=>{selection=value;refresh();};
        bar.append(button);
      }
      const select=document.createElement('select');
      select.setAttribute('aria-label','다른 응모 플랫폼');
      select.onchange=()=>{selection=select.value;refresh();};
      bar.append(select);
    }
    for(const b of bar.querySelectorAll('button')){
      b.setAttribute('aria-pressed',String(selection===b.value));
      b.firstElementChild.textContent=b.value?(counts.get(b.value)||0):rows.length;
    }
    const select=bar.querySelector('select');
    const rest=[...counts.keys()].filter(name=>!fixed.includes(name)).sort((a,b)=>a.localeCompare(b,'ko'));
    if(!fixed.includes(selection)&&!counts.has(selection))rest.unshift(selection);
    select.hidden=!rest.length;
    select.replaceChildren(new Option('다른 플랫폼',''),...rest.map(name=>
      new Option(name+' ('+(counts.get(name)||0)+')',name,false,name===selection)));
    return filtered;
  }
  return {filter,clear(){selection='';}};
})();
