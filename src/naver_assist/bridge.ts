'use strict';

(() => {
  if (window !== top || location.origin !== 'https://lucky-desk.vercel.app') return;

  // A synthetic click or a later event during Chrome's transient activation
  // window must not be able to reuse a previous user gesture.
  let gesture: MouseEvent | null = null;
  window.addEventListener('click', event => {
    gesture = null;
    if (!event.isTrusted || event.button !== 0 || !navigator.userActivation.isActive) return;
    if (!(event.target instanceof Element)) return;
    const button = event.target.closest<HTMLButtonElement>('button.sd-naver-fill');
    if (button?.isConnected && !button.disabled) gesture = event;
  }, true);

  function result(detail: 'opened' | 'failed') {
    document.dispatchEvent(new CustomEvent('luck-bunny-naver-result', {detail}));
  }
  document.addEventListener('luck-bunny-naver-fill', async event => {
    if (event.target !== document || !gesture || gesture.eventPhase === Event.NONE ||
        !navigator.userActivation.isActive) return;
    gesture = null;
    if (!(event instanceof CustomEvent) || typeof event.detail !== 'string' || event.detail.length > 131072) return result('failed');
    try {
      const reply: unknown = await chrome.runtime.sendMessage(event.detail);
      result(reply === 'opened' ? 'opened' : 'failed');
    } catch {
      result('failed');
    }
  });

  function ready() {
    document.documentElement.dataset.luckBunnyNaver = '1';
  }
  if (document.documentElement) ready();
  else document.addEventListener('DOMContentLoaded', ready, {once: true});
})();
