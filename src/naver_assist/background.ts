'use strict';

// Import the same validation used at the form boundary and in Android.
// This is a classic MV3 service worker, so load all dependencies at startup.
declare function importScripts(...urls: string[]): void;
importScripts('fill.js');

const SITE = 'https://lucky-desk.vercel.app';
// Only the dashboard served on this PC may hand over the user's own name or phone.
const LOCAL = ['http://127.0.0.1:8765', 'http://localhost:8765'];
const pending = new Map<number, {payload: NaverPayload; timer: number}>();

function tabIdValid(id?: number): id is number {
  return id !== undefined && Number.isInteger(id) && id >= 0;
}

function validSender(sender: chrome.runtime.MessageSender) {
  const origin = sender.origin ?? '';
  return sender.id === chrome.runtime.id && (origin === SITE || LOCAL.includes(origin)) &&
    sender.url?.startsWith(origin + '/') && sender.frameId === 0 &&
    sender.documentLifecycle === 'active' && tabIdValid(sender.tab?.id);
}

function parsePayload(message: unknown, local: boolean) {
  if (typeof message !== 'string' || message.length > 131072) return;
  try {
    const payload: unknown = JSON.parse(message);
    return validNaverPayload(payload, local) ? payload : undefined;
  } catch {
    return;
  }
}

// A fresh tab receives exactly one handoff. Navigation, closure, timeout or
// worker shutdown loses the pending data. No session or disk persistence.
function discard(tabId: number) {
  const entry = pending.get(tabId);
  if (!entry) return;
  pending.delete(tabId);
  clearTimeout(entry.timer);
}

async function deliver(tabId: number, payload: NaverPayload) {
  // First identify the exact main document without exposing any answers.
  const [frame] = await chrome.scripting.executeScript({
    target: {tabId}, world: 'ISOLATED', files: ['fill.js', 'target.js']
  });
  if (!frame?.documentId || frame.frameId !== 0 || frame.result !== payload.url) return;
  // A navigation between calls invalidates the documentId. Same-document
  // URL changes are checked again inside the isolated world.
  await chrome.scripting.executeScript({
    target: {tabId, documentIds: [frame.documentId]}, world: 'ISOLATED',
    func: (data: NaverPayload) => { globalThis.luckBunnyInputOnce?.(data); },
    args: [payload]
  });
}

function checkTab(tabId: number, tab: chrome.tabs.Tab, changedUrl?: string) {
  const entry = pending.get(tabId);
  if (!entry) return;
  const {payload} = entry;
  if ((changedUrl && changedUrl !== payload.url) || (tab.pendingUrl && tab.pendingUrl !== payload.url)) {
    return discard(tabId);
  }
  if (tab.status !== 'complete' || tab.pendingUrl) return;
  discard(tabId);
  if (tab.url === payload.url) deliver(tabId, payload).catch(() => {});
}

chrome.tabs.onUpdated.addListener((tabId, change, tab) => checkTab(tabId, tab, change.url));
chrome.tabs.onRemoved.addListener(discard);
chrome.tabs.onReplaced.addListener((_, oldTabId) => discard(oldTabId));

chrome.runtime.onMessage.addListener((message: unknown, sender, reply) => {
  const payload = validSender(sender) && parsePayload(message, LOCAL.includes(sender.origin ?? ''));
  if (!payload) {
    reply('failed');
    return false;
  }
  chrome.tabs.create({url: payload.url, active: true}).then(({id}) => {
    if (!tabIdValid(id) || id === sender.tab?.id) return reply('failed');
    pending.set(id, {payload, timer: setTimeout(() => discard(id), 25000)});
    // Only report tab creation. Never report Naver activity to Luck Bunny.
    reply('opened');
    // Cover loads that completed before the tab creation promise resolved.
    chrome.tabs.get(id).then(current => checkTab(id, current), () => discard(id));
  }, () => reply('failed'));
  return true;
});
