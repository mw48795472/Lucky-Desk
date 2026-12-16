"use strict";
// Runs only on the user's loopback dashboard, never in an SNS page.
const dashboard=location.origin==="http://127.0.0.1:8765" && location.pathname==="/" &&
  document.querySelector("#listing");
if (dashboard && /^#clip=[a-f0-9-]{36}$/.test(location.hash)) {
  const key = location.hash.slice(6);
  chrome.runtime.sendMessage({key}, payload=>{
    window.postMessage({type:"lucky-clip",key,payload:chrome.runtime.lastError?null:payload},location.origin);
  });
}

if (dashboard) {
  document.documentElement.dataset.ticketForward="ready";
  document.addEventListener("click", event=>{
    const button=event.target.closest("button[data-ticket-link]");
    if(!event.isTrusted || !button || button.disabled || !button.closest("dialog[open] .entryLink"))return;
    button.disabled=true;
    chrome.runtime.sendMessage({type:"openTicket",url:button.dataset.ticketLink,until:button.dataset.until},ok=>{
      if(chrome.runtime.lastError || !ok) {
        document.documentElement.removeAttribute("data-ticket-forward");
      }
      button.disabled=false;
    });
  });
}
