// Generated from src/naver_assist/bridge.ts by npm run build.
'use strict';
(() => {
    // The web app, or the Luck Bunny dashboard on this PC (server.py, default port).
    const origins = ['https://lucky-desk.vercel.app', 'http://127.0.0.1:8765', 'http://localhost:8765'];
    if (window !== top || !origins.includes(location.origin))
        return;
    // A synthetic click or a later event during Chrome's transient activation
    // window must not be able to reuse a previous user gesture.
    let gesture = null;
    window.addEventListener('click', event => {
        gesture = null;
        if (!event.isTrusted || event.button !== 0 || !navigator.userActivation.isActive)
            return;
        if (!(event.target instanceof Element))
            return;
        const button = event.target.closest('button.sd-naver-fill, button.ae-naver-fill');
        if (button?.isConnected && !button.disabled)
            gesture = event;
    }, true);
    function result(detail) {
        document.dispatchEvent(new CustomEvent('luck-bunny-naver-result', { detail }));
    }
    document.addEventListener('luck-bunny-naver-fill', async (event) => {
        if (event.target !== document || !gesture || gesture.eventPhase === Event.NONE ||
            !navigator.userActivation.isActive)
            return;
        gesture = null;
        if (!(event instanceof CustomEvent) || typeof event.detail !== 'string' || event.detail.length > 131072)
            return result('failed');
        try {
            const reply = await chrome.runtime.sendMessage(event.detail);
            result(reply === 'opened' ? 'opened' : 'failed');
        }
        catch {
            result('failed');
        }
    });
    function ready() {
        document.documentElement.dataset.luckBunnyNaver = '1';
    }
    if (document.documentElement)
        ready();
    else
        document.addEventListener('DOMContentLoaded', ready, { once: true });
})();
