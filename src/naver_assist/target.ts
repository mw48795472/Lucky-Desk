'use strict';

declare var luckBunnyInputOnce: ((payload: NaverPayload) => void) | undefined;

// Loaded after fill.js in the extension's isolated world in the new tab only.
(() => {
  if (window !== top || location.origin !== 'https://form.naver.com' ||
      !/^\/response\/[A-Za-z0-9_-]{5,100}$/.test(location.pathname) ||
      location.search || location.hash || typeof installLuckBunnyNaver !== 'function') return null;
  const expected = location.href;
  globalThis.luckBunnyInputOnce = payload => {
    delete globalThis.luckBunnyInputOnce;
    if (window === top && location.href === expected && payload.url === expected) {
      // The worker accepted a personal payload only from the local dashboard.
      installLuckBunnyNaver(payload, payload.personal === true);
    }
  };
  return expected;
})();
