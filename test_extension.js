// Offline test of the service worker, isolated loopback bridge and dashboard handoff.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

function run(file, bindings) {
  return vm.runInNewContext(fs.readFileSync(path.join(__dirname,file),'utf8'),bindings);
}

async function test(){
  const manifest=require('./extension/manifest.json');
  assert.match(manifest.name,/Luck Bunny/);
  assert.deepEqual(manifest.action.default_icon,manifest.icons);
  for(const size of [16,32,48,128]){
    const icon=fs.readFileSync(path.join(__dirname,'extension',manifest.icons[size]));
    assert.equal(icon.toString('ascii',1,4),'PNG');
    assert.equal(icon.readUInt32BE(16),size);
    assert.equal(icon.readUInt32BE(20),size);
  }
  let page, click, context, message;
  const local='http://127.0.0.1:8765/';
  const store={};
  const chrome={
    action:{onClicked:{addListener:f=>click=f}},
    tabs:{create:async({url})=>{page=url;return {id:123}},onRemoved:{addListener:()=>{}}},
    contextMenus:{onClicked:{addListener:f=>context=f}},
    storage:{session:{
      set:async values=>Object.assign(store,values),
      get:async k=>({[k]:store[k]}),
      remove:async keys=>keys.forEach(k=>delete store[k])
    }},
    runtime:{onInstalled:{addListener:()=>{}},onMessage:{addListener:f=>message=f}}
  };
  run('extension/background.js',{chrome,URL,crypto:require('node:crypto')});
  await click({url:'https://example.org'});
  assert.equal(page,local+'#sns');
  const tab={url:'https://x.com/sample/status/123',title:'댓글 이벤트'};
  await click(tab);
  assert.ok(page.startsWith(local+'#clip=') && !page.includes('sample'));
  const location=new URL(page);
  let trigger;
  const document={querySelector:()=>true,documentElement:{dataset:{}},
    addEventListener:(name,listener)=>{if(name==='click')trigger=listener}};
  let receive;
  const window={
    addEventListener:(name,f)=>receive=f,
    removeEventListener:()=>{},
    postMessage:(data,origin)=>receive({source:window,origin,data})
  };
  const bindings={location,window,document,setTimeout,clearTimeout};
  run('static/social.js',bindings);
  const ready=vm.runInContext('captured',bindings);
  const key=location.hash.slice(6);
  assert.equal(message({key},{url:'https://other.example/',frameId:0},()=>assert.fail()),undefined);
  chrome.runtime.sendMessage=(req,cb)=>message(req,{tab:{id:123},url:page,frameId:0},cb);
  run('extension/bridge.js',{window,location,chrome,document});
  const result=await ready;
  assert.equal(result.url,tab.url);
  assert.equal(result.title,tab.title);
  assert.equal(await new Promise(resolve=>chrome.runtime.sendMessage({key},resolve)),null);
  assert.equal(typeof context,'function');
  console.log('Extension handoff, URL privacy and one-time consumption OK');

  const url='https://freeticket.co.kr/deal/test-2026/';
  const until='2099-12-17T00:00:00+09:00';
  const visit={type:'openTicket',url,until};
  const send=(req,sender)=>new Promise(resolve=>message(req,{frameId:0,...sender},resolve));
  assert.equal(message(visit,{url:'https://other.example/',frameId:0},()=>assert.fail()),undefined);
  for(const bad of [url+'?x=1',url+'#next',url.replace('test','ad-test'),
      url.replace('co.kr','co.kr.example'),url.replace('test','a%2Fb')]){
    assert.equal(await send({...visit,url:bad},{url:local}),false);
  }
  assert.equal(await send({...visit,until:'2000-01-01'},{url:local}),false);
  let active='';
  chrome.tabs.update=async(id,params)=>{assert.equal(id,123);active=params.url};
  const entry={dataset:{ticketLink:url,until},closest:()=>true};
  const target={closest:()=>entry};
  trigger({target,isTrusted:false});
  assert.equal(active,'');
  const opened=new Promise(resolve=>{
    chrome.runtime.sendMessage=(req,cb)=>send(req,{url:local}).then(ok=>{cb(ok);resolve(ok)});
  });
  trigger({target,isTrusted:true});
  assert.equal(await opened,true);
  assert.equal(active,url);
  const sender={url,tab:{id:123,active:true}};
  assert.equal(await send({type:'takeVisit'},{url,tab:{id:124,active:true}}),null);
  let clicks=0;
  const button={getClientRects:()=>[1],hasAttribute:()=>false,dataset:{go:'12'},
    innerText:'공식 페이지에서 참여 ↗',click:()=>clicks++};
  const article={dataset:{deal:'test-2026',ends:until},querySelectorAll:()=>[button]};
  const ticketDoc={visibilityState:'visible',querySelectorAll:()=>[article]};
  async function land(){
    let completed;
    chrome.runtime.sendMessage=(req,cb)=>{completed=send(req,sender).then(cb)};
    run('extension/freeticket.js',{chrome,location:new URL(url),document:ticketDoc});
    await completed;
  }
  await land();
  assert.equal(clicks,1);
  await land();
  assert.equal(clicks,1);
  button.innerText='공식 페이지에서 참가하기 ↗';
  await send(visit,{url:local});
  await land();
  assert.equal(clicks,2);
  for(const change of [()=>{ticketDoc.visibilityState='hidden'},
      ()=>{article.dataset.ends='2099-12-18'},()=>{button.innerText='발표 확인'},
      ()=>{article.querySelectorAll=()=>[button,button]}]){
    ticketDoc.visibilityState='visible'; article.dataset.ends=until;button.innerText='공식 페이지에서 참여';
    change();
    await send(visit,{url:local});
    await land();
    assert.equal(clicks,2);
  }
  console.log('Single requested visit, exact destination, deadline and original button OK');
}
test().catch(e=>{console.error(e);process.exitCode=1});
