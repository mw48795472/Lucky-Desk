// Generated from src/extension/background.ts by npm run build.
"use strict";
const home = "http://127.0.0.1:8765/";
const domains = ["instagram.com", "facebook.com", "fb.watch", "fb.me", "x.com", "twitter.com",
    "naver.com", "naver.me", "kakao.com", "kakao.link", "kakaotalk.com"];
chrome.runtime.onInstalled.addListener(() => {
    chrome.contextMenus.create({
        id: "lucky", title: "선택한 글과 함께 Luck Bunny에 저장", contexts: ["selection"],
        documentUrlPatterns: domains.map(domain => "https://*." + domain + "/*")
    });
});
async function capture(tab, selection = "", pageUrl = "") {
    const url = new URL(pageUrl || tab.url || home);
    if (url.protocol !== "https:" || !domains.some(d => url.hostname === d || url.hostname.endsWith("." + d))) {
        await chrome.tabs.create({ url: home + "#sns" });
        return;
    }
    // No scraping or cookie access. Nothing private goes in the URL or browser history.
    const key = crypto.randomUUID();
    const payload = { url: url.href, title: (tab.title || "").slice(0, 200), text: selection.slice(0, 12000) };
    await chrome.storage.session.set({ [key]: { payload, expires: Date.now() + 120000 } });
    const { id } = await chrome.tabs.create({ url: home + "#clip=" + key });
    if (id !== undefined)
        await chrome.storage.session.set({ ["tab-" + id]: key });
}
chrome.action.onClicked.addListener(tab => capture(tab));
chrome.contextMenus.onClicked.addListener((info, tab) => {
    if (tab && info.menuItemId === "lucky")
        capture(tab, info.selectionText, info.pageUrl);
});
chrome.tabs.onRemoved.addListener(async (id) => {
    const name = "tab-" + id;
    const key = (await chrome.storage.session.get(name))[name];
    await chrome.storage.session.remove([name, "visit-" + id, ...(typeof key === "string" ? [key] : [])]);
});
function fields(value) {
    return !!value && typeof value === "object" && !Array.isArray(value);
}
// Chrome storage has no atomic read-and-delete. Reject competing requests
// until the first has finished consuming the ticket.
const claiming = new Set();
async function takeOnce(name, ...aliases) {
    if (claiming.has(name))
        return null;
    claiming.add(name);
    try {
        const record = (await chrome.storage.session.get(name))[name];
        await chrome.storage.session.remove([name, ...aliases]);
        return fields(record) && typeof record.expires === "number" && record.expires > Date.now() ? record : null;
    }
    finally {
        claiming.delete(name);
    }
}
// Bind one explicit action to the exact new tab and event. No URL in a fragment,
// no general browsing permission, and no background visit to a participation API.
async function openTicket({ url, until }) {
    if (typeof url !== "string" || typeof until !== "string" || !(Date.parse(until) > Date.now()))
        return false;
    const target = new URL(url);
    const slug = decodeURIComponent(target.pathname);
    if (target.origin !== "https://freeticket.co.kr" || target.username || target.password ||
        target.search || target.hash || !/^\/deal\/[\p{L}\p{N}_.-]+\/$/u.test(slug) ||
        slug.startsWith("/deal/ad-"))
        return false;
    const { id } = await chrome.tabs.create({ url: "about:blank", active: true });
    if (id === undefined)
        return false;
    await chrome.storage.session.set({ ["visit-" + id]: { url: target.href, until, expires: Date.now() + 30000 } });
    await chrome.tabs.update(id, { url: target.href });
    return true;
}
chrome.runtime.onMessage.addListener((request, sender, reply) => {
    if (!fields(request) || sender.frameId !== 0)
        return;
    if (request.type === "openTicket" && sender.url?.split("#")[0] === home) {
        openTicket(request).then(reply, () => reply(false));
        return true;
    }
    const tabId = sender.tab?.id;
    if (tabId === undefined)
        return;
    if (request.type === "takeVisit" && sender.url?.startsWith("https://freeticket.co.kr/deal/")) {
        takeOnce("visit-" + tabId).then(item => {
            reply(item && item.url === sender.url && sender.tab?.active ? item.until : null);
        }, () => reply(null));
        return true;
    }
    const key = request.key;
    if (typeof key !== "string" || !/^[a-f0-9-]{36}$/.test(key) || sender.url !== home + "#clip=" + key)
        return;
    takeOnce(key, "tab-" + tabId).then(item => reply(item?.payload ?? null), () => reply(null));
    return true;
});
