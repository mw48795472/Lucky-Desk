// Generated from src/extension/bridge.ts by npm run build.
"use strict";
// Runs only on the user's loopback dashboard, never in an SNS page.
const dashboard = location.origin === "http://127.0.0.1:8765" && location.pathname === "/" &&
    document.querySelector("#listing");
if (dashboard) {
    if (/^#clip=[a-f0-9-]{36}$/.test(location.hash)) {
        const key = location.hash.slice(6);
        chrome.runtime.sendMessage({ key }, (payload) => {
            window.postMessage({ type: "lucky-clip", key, payload: chrome.runtime.lastError ? null : payload }, location.origin);
        });
    }
    document.documentElement.dataset.ticketForward = "ready";
    document.addEventListener("click", event => {
        if (!event.isTrusted || !(event.target instanceof Element))
            return;
        const button = event.target.closest("button[data-ticket-link]");
        if (!button || button.disabled || !button.closest("dialog[open] .entryLink"))
            return;
        button.disabled = true;
        chrome.runtime.sendMessage({ type: "openTicket", url: button.dataset.ticketLink, until: button.dataset.until }, (ok) => {
            if (chrome.runtime.lastError || ok !== true)
                document.documentElement.removeAttribute("data-ticket-forward");
            button.disabled = false;
        });
    });
}
