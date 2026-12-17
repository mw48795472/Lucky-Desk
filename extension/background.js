"use strict";
const home = "http://127.0.0.1:8765/";
const domains = ["instagram.com","facebook.com","fb.watch","fb.me","x.com","twitter.com",
  "naver.com","naver.me","kakao.com","kakao.link","kakaotalk.com"];

chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.create({
    id: "lucky", title: "선택한 글과 함께 Luck Bunny에 저장", contexts: ["selection"],
    documentUrlPatterns: domains.map(domain => "https://*." + domain + "/*")
  });
});

async function capture(tab, selection="", pageUrl="") {
  const url = new URL(pageUrl || tab.url || home);
  if (url.protocol !== "https:" || !domains.some(d => url.hostname===d || url.hostname.endsWith("."+d))) {
    return chrome.tabs.create({url:home+"#sns"});
  }
  // No scraping or cookie access. Nothing private goes in the URL or browser history.
  const key = crypto.randomUUID();
  const payload = {url:url.href, title:(tab.title||"").slice(0,200), text:selection.slice(0,12000)};
  await chrome.storage.session.set({[key]:{payload,expires:Date.now()+120000}});
  const tabInfo = await chrome.tabs.create({url:home+"#clip="+key});
  await chrome.storage.session.set({["tab-"+tabInfo.id]:key});
}
chrome.action.onClicked.addListener(tab=>capture(tab));
chrome.contextMenus.onClicked.addListener((info,tab) => {
  if(info.menuItemId==="lucky") capture(tab,info.selectionText||"",info.pageUrl);
});
chrome.tabs.onRemoved.addListener(async id=>{
  const name="tab-"+id;
  const key=(await chrome.storage.session.get(name))[name];
  if(key) await chrome.storage.session.remove([key,name]);
  await chrome.storage.session.remove(["visit-"+id]);
});

// Bind one explicit action to the exact new tab and event. No URL in a fragment,
// no general browsing permission, and no background visit to a participation API.
async function openTicket({url,until}) {
  const target=new URL(url);
  const slug=decodeURIComponent(target.pathname);
  if(target.origin!=="https://freeticket.co.kr" || target.username || target.password ||
     target.search || target.hash || !/^\/deal\/[\p{L}\p{N}_.-]+\/$/u.test(slug) ||
     slug.startsWith("/deal/ad-") || !(Date.parse(until)>Date.now()))return false;
  const tab=await chrome.tabs.create({url:"about:blank",active:true});
  const name="visit-"+tab.id;
  await chrome.storage.session.set({[name]:{url:target.href,until,expires:Date.now()+30000}});
  await chrome.tabs.update(tab.id,{url:target.href});
  return true;
}
async function takeVisit(sender) {
  const name="visit-"+sender.tab.id;
  const item=(await chrome.storage.session.get(name))[name];
  if(!item)return null;
  await chrome.storage.session.remove([name]);
  if(item.url!==sender.url || item.expires<=Date.now() || !sender.tab.active)return null;
  return item.until;
}
chrome.runtime.onMessage.addListener((request, sender, reply)=>{
  if(request.type==="openTicket" && sender.frameId===0 && sender.url?.split("#")[0]===home){
    openTicket(request).then(reply,()=>reply(false));
    return true;
  }
  if(request.type==="takeVisit" && sender.frameId===0 && sender.tab &&
     sender.url?.startsWith("https://freeticket.co.kr/deal/")){
    takeVisit(sender).then(reply,()=>reply(null));
    return true;
  }
  const key = request.key;
  if (!/^[a-f0-9-]{36}$/.test(key) || sender.frameId!==0 || sender.url!==home+"#clip="+key) return;
  (async()=>{
    const record=(await chrome.storage.session.get(key))[key];
    await chrome.storage.session.remove([key,"tab-"+sender.tab.id]);
    reply(record && record.expires>Date.now()?record.payload:null);
  })().catch(()=>reply(null));
  return true;
});
