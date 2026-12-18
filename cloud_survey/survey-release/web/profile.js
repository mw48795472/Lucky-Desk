'use strict';
// Keep optional contact fields separate from event records, AI requests and survey drafts.
const MemberProfile=(()=>{
  const dialog=document.getElementById('profileDialog');
  const key=()=>data.cloud?(data.account||'@email'):null;
  const field=id=>dialog.querySelector('#profile'+id);
  const domestic=/^0[0-9]{8,10}$/;
  const validName=value=>Array.from(value).length<=40&&/\p{L}/u.test(value)&&/^[\p{L}\p{M} '’·.-]+$/u.test(value);
  const digits=value=>value.replace(/[ -]/g,'');
  let session=null;

  function formatted(value){
    if(!domestic.test(value))return value;
    const prefix=value.startsWith('02')?2:3;
    return [value.slice(0,prefix),value.slice(prefix,-4),value.slice(-4)].join('-');
  }
  function formatOnBlur(input){
    input.addEventListener('blur',()=>{
      const value=digits(input.value.trim());
      if(domestic.test(value))input.value=formatted(value);
    });
  }
  function validate(nameInput,phoneInput){
    const name=nameInput.value.normalize('NFC').trim().replace(/ +/g,' ');
    const entered=phoneInput.value.trim(),phone=digits(entered);
    if(name&&!validName(name))return {field:nameInput,error:'이름은 글자와 공백, 붙임표, 작은따옴표, 점을 사용해 40자 이내로 입력하세요.'};
    if(entered&&!domestic.test(phone))return {field:phoneInput,error:'국내 전화번호는 0으로 시작하는 숫자 9~11자리로 입력하세요.'};
    return {name,phone};
  }
  function valid(record){
    return record&&Number.isSafeInteger(record.rev)&&record.rev>=0&&
      typeof record.name==='string'&&(!record.name||validName(record.name))&&
      typeof record.phone==='string'&&(!record.phone||domestic.test(record.phone));
  }

  async function request(actor,body,signal){
    if(!actor||actor!==key())throw new Error('계정이 바뀌었어요. 다시 로그인하세요.');
    const res=await fetch('/api/cloud?op=profile',{
      method:'POST',cache:'no-store',credentials:'same-origin',signal,
      headers:{'Content-Type':'application/json','X-Lucky-Account':actor},
      body:JSON.stringify(body)
    });
    if(res.status===401){
      close();
      location.replace('/');
      throw new Error();
    }
    if(res.status===409)throw new Error('계정 또는 저장된 정보가 바뀌었어요. 최신 정보를 다시 불러오세요.');
    if(!res.ok)throw new Error('내 정보를 처리하지 못했어요. 잠시 후 다시 시도해 주세요.');
    const result=await res.json();
    if(actor!==key()||!valid(result))throw new Error();
    return result;
  }

  async function saveNew({name,phone,actor}){
    // Never apply registration details to a different account loaded in another tab.
    if(!actor||actor!==key()||(!name&&!phone))return false;
    try{
      await request(actor,{action:'save',name,phone,rev:0},AbortSignal.timeout(15000));
      return true;
    }catch{return false;}
  }

  function retryNotice(){
    if(document.getElementById('profileRetry'))return;
    const banner=document.createElement('div');
    banner.id='profileRetry';
    banner.setAttribute('role','status');
    banner.innerHTML='회원가입은 완료됐지만 내 정보 저장을 확인하지 못했어요. <button type="button" data-profile-open aria-haspopup="dialog">내 정보 확인</button>';
    document.querySelector('main').prepend(banner);
  }

  function close(){
    if(session){
      session.abort.abort();
      session.record=null;
      session=null;
    }
    if(dialog.open)dialog.close();
    dialog.replaceChildren();
  }
  function message(text,bad=false){
    field('Note').textContent=text;
    field('Note').toggleAttribute('data-error',bad);
  }
  function renderValues(){
    const {name,phone}=session.record;
    const visible=field('Reveal').getAttribute('aria-pressed')==='true';
    const chars=Array.from(name);
    field('NameValue').textContent=!name?'미등록':visible?name:chars.length===1?'•':chars[0]+'••';
    field('PhoneValue').textContent=!phone?'미등록':visible?formatted(phone):formatted(phone).replace(/-\d+-/,'-••••-');
    field('Reveal').textContent=visible?'가리기':'보기';
    field('Reveal').disabled=field('Clear').disabled=!name&&!phone;
    field('CopyName').disabled=!name;
    field('CopyPhone').disabled=!phone;
    field('Edit').textContent=name||phone?'정보 수정':'정보 입력';
  }
  function display(record){
    session.record=record;
    field('Editor').hidden=true;
    field('Form').reset();
    field('View').hidden=false;
    field('Reload').hidden=true;
    field('Reveal').setAttribute('aria-pressed','false');
    renderValues();
    if(record.name||record.phone)document.getElementById('profileRetry')?.remove();
  }
  async function transact(body,success){
    const current=session;
    if(current.busy)return;
    current.busy=field('Controls').disabled=true;
    field('Reload').hidden=true;
    message(body.action==='load'?'내 정보를 불러오고 있어요.':'저장하고 있어요.');
    try{
      const result=await request(current.actor,body,current.abort.signal);
      if(session!==current||!dialog.open)return;
      if(current.actor!==key())return close();
      display(result);
      message(success);
    }catch(err){
      if(session!==current||!dialog.open)return;
      if(current.actor!==key())return close();
      message(err.message.startsWith('계정')?err.message:'지금은 내 정보를 처리할 수 없어요. 잠시 후 다시 시도해 주세요.',true);
      field('Reload').hidden=false;
    }finally{
      if(session===current)current.busy=field('Controls').disabled=false;
    }
  }
  async function copy(property){
    const current=session;
    if(current.actor!==key())return close();
    const value=current.record[property];
    if(!value)return;
    const label=property==='name'?'이름을':'전화번호를';
    try{
      await navigator.clipboard.writeText(value);
      if(session===current)message(label+' 복사했어요. 원하는 입력칸에 직접 붙여 넣으세요.');
    }catch{
      if(session===current)message('복사가 차단됐어요. 보기를 눌러 직접 복사하세요.',true);
    }
  }
  function open(){
    if(dialog.open||!key()||document.body.classList.contains('signedOut'))return;
    session={actor:key(),busy:false,record:null,abort:new AbortController()};
    dialog.innerHTML='<div class="dialogTop"><h2 id="profileHeading">내 정보</h2>'+
      '<button type="button" class="icon" id="profileClose" aria-label="내 정보 닫기">'+icon('x',21)+'</button></div>'+
      '<div class="profileBody"><p>웹과 앱에서 함께 사용하는 내 응모 정보입니다.</p>'+
      '<button type="button" data-comment-prefs aria-haspopup="dialog" class="cpShortcut">댓글 설정'+icon('right',16)+'</button>'+
      '<form id="profileForm" method="post"><fieldset id="profileControls">'+
      '<div id="profileView" hidden>'+
      '<div class="profileCaption"><strong>기본 정보</strong><button type="button" id="profileReveal" aria-pressed="false">보기</button></div>'+
      '<div class="profileValues">'+
      '<div><span>이름</span><strong id="profileNameValue"></strong><button type="button" class="outline" id="profileCopyName" aria-label="이름 복사">복사</button></div>'+
      '<div><span>전화번호</span><strong id="profilePhoneValue"></strong><button type="button" class="outline" id="profileCopyPhone" aria-label="전화번호 복사">복사</button></div>'+
      '</div><p class="profileHelp">복사를 누르면 해당 정보만 클립보드에 복사돼요. 설문에 직접 붙여 넣으세요.</p>'+
      '<div class="profileActions"><button type="button" id="profileClear">정보 지우기</button>'+
      '<button type="button" class="primary" id="profileEdit">정보 수정</button></div></div>'+
      '<div id="profileEditor" hidden><div class="profileFields">'+
      '<label>이름<input id="profileName" autocomplete="name" spellcheck="false" placeholder="이름 입력"></label>'+
      '<label>전화번호<input id="profilePhone" type="tel" autocomplete="tel-national" inputmode="tel" placeholder="010-0000-0000"></label></div>'+
      '<p class="profileHelp">두 항목 모두 선택 사항입니다. 내용을 비우고 저장하면 해당 정보가 지워집니다.</p>'+
      '<div class="profileActions"><button type="button" class="outline" id="profileCancel">취소</button>'+
      '<button class="primary" id="profileSave" type="submit">저장</button></div></div>'+
      '<button type="button" id="profileReload" class="outline" hidden>최신 정보 불러오기</button>'+
      '</fieldset></form><p id="profileNote" role="status"></p>'+
      '<p class="profilePrivacy">'+icon('checkCircle',17)+'이 정보는 AI나 외부 설문에 자동 전송되지 않아요.</p></div>';
    formatOnBlur(field('Phone'));
    field('Close').onclick=close;
    field('Reveal').onclick=()=>{
      if(session.actor!==key())return close();
      field('Reveal').setAttribute('aria-pressed',String(field('Reveal').getAttribute('aria-pressed')!=='true'));
      renderValues();
    };
    field('CopyName').onclick=()=>copy('name');
    field('CopyPhone').onclick=()=>copy('phone');
    field('Edit').onclick=()=>{
      if(session.actor!==key())return close();
      field('Name').value=session.record.name;
      field('Phone').value=formatted(session.record.phone);
      field('Reveal').setAttribute('aria-pressed','false');
      renderValues();
      field('View').hidden=true;
      field('Editor').hidden=false;
      field('Name').focus();
      message('');
    };
    field('Cancel').onclick=()=>{display(session.record);message('');field('Edit').focus();};
    field('Form').onsubmit=ev=>{
      ev.preventDefault();ev.stopPropagation();
      if(!session.record||field('Editor').hidden)return;
      const values=validate(field('Name'),field('Phone'));
      if(values.error){message(values.error,true);values.field.focus();return;}
      transact({action:'save',...values,rev:session.record.rev},'내 정보를 저장했어요.');
    };
    field('Clear').onclick=()=>{
      if(confirm('웹과 앱에 저장한 이름과 전화번호를 모두 지울까요?')){
        transact({action:'save',name:'',phone:'',rev:session.record.rev},'저장된 내 정보를 지웠어요.');
      }
    };
    field('Reload').onclick=()=>{
      if(!field('Editor').hidden&&!confirm('수정 중인 내용을 지우고 최신 정보를 불러올까요?'))return;
      transact({action:'load'},'최신 정보를 불러왔어요.');
    };
    dialog.showModal();
    transact({action:'load'},'');
  }
  dialog.addEventListener('cancel',ev=>{ev.preventDefault();close();});
  dialog.addEventListener('close',()=>{if(!dialog.open)close();});
  document.addEventListener('click',event=>{
    if(event.target.closest('button[data-profile-open]'))open();
  });
  function reset(){
    window.LuckyProof.close();
    CommentDraft.reset();
    close();
    document.getElementById('profileRetry')?.remove();
  }
  window.addEventListener('pagehide',reset);
  return {close:reset,validate,formatOnBlur,saveNew,retryNotice};
})();
