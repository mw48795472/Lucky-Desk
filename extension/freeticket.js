// Generated from src/extension/freeticket.ts by npm run build.
"use strict";
// Navigate via the site's own visible control only for a single dashboard request.
// Other visits, reloads, next-event suggestions and result buttons are untouched.
chrome.runtime.sendMessage({ type: "takeVisit" }, (until) => {
    if (chrome.runtime.lastError || typeof until !== "string" || document.visibilityState !== "visible")
        return;
    const deadline = Date.parse(until);
    if (!(deadline > Date.now()))
        return;
    const articles = document.querySelectorAll("article.deal.detail[data-deal][data-ends]");
    if (articles.length !== 1)
        return;
    const article = articles[0];
    const { deal, ends } = article.dataset;
    if (!deal || !ends || Date.parse(ends) !== deadline)
        return;
    try {
        if (decodeURIComponent(location.pathname) !== "/deal/" + deal + "/")
            return;
    }
    catch {
        return;
    }
    const buttons = article.querySelectorAll(".detail-actions[data-live-only] button.btn-primary[type=button][data-go]:not([data-go-for])");
    if (buttons.length !== 1)
        return;
    const button = buttons[0];
    if (button.disabled || !button.getClientRects().length || button.hasAttribute("aria-busy") ||
        !/^\d+$/.test(button.dataset.go || "") || !/^공식\s*페이지에서\s*참(?:여|가)(?:하기)?\s*↗?$/.test(button.innerText.trim()))
        return;
    button.click();
});
