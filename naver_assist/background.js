'use strict';

const SITE = 'https://lucky-desk.vercel.app';
const NAVER = /^https:\/\/form\.naver\.com\/response\/[A-Za-z0-9_-]{5,100}$/;
const pending = new Map();

function validSender(sender) {
  return sender.id === chrome.runtime.id && sender.origin === SITE &&
    sender.url?.startsWith(SITE + '/') && sender.frameId === 0 &&
    sender.documentLifecycle === 'active' && Number.isInteger(sender.tab?.id) && sender.tab.id >= 0;
}

function shape(obj, keys) {
  return obj && typeof obj === 'object' && !Array.isArray(obj) &&
    Object.keys(obj).sort().join(',') === keys;
}

function validText(text, limit) {
  return typeof text === 'string' && text.trim() && Array.from(text).length <= limit &&
    !/[\x00-\x08\x0B\x0C\x0E-\x1F\x7F\uD800-\uDFFF]/u.test(text);
}

function validate(message) {
  if (typeof message !== 'string' || message.length > 131072) return;
  let payload;
  try { payload = JSON.parse(message); } catch { return; }
  if (!shape(payload, 'rows,url') || typeof payload.url !== 'string' || !NAVER.test(payload.url) ||
      !Array.isArray(payload.rows) || payload.rows.length < 1 || payload.rows.length > 12) return;
  const seen = new Set();
  for (const row of payload.rows) {
    if (!shape(row, 'answer,page,qid,question,type') ||
        !validText(row.question, 600) || !validText(row.answer, 1000) ||
        !Number.isSafeInteger(row.page) || row.page < 1 ||
        !['SHORT_TEXT', 'LONG_TEXT'].includes(row.type) ||
        typeof row.qid !== 'string' || !/^[1-9][0-9]{0,9}$/.test(row.qid) || seen.has(row.qid)) return;
    seen.add(row.qid);
  }
  return payload;
}

// A fresh tab receives exactly one handoff. Navigation, closure, timeout or
// worker shutdown loses the pending data. No session or disk persistence.
function discard(tabId) {
  const entry = pending.get(tabId);
  if (!entry) return;
  pending.delete(tabId);
  clearTimeout(entry.timer);
  return entry.payload;
}

async function deliver(tabId, payload) {
  // First identify the exact main document without exposing any answers.
  const [frame] = await chrome.scripting.executeScript({
    target: {tabId}, world: 'ISOLATED', files: ['fill.js', 'target.js']
  });
  if (!frame?.documentId || frame.frameId !== 0 || frame.result !== payload.url) return;
  // A navigation between calls invalidates the documentId. Same-document
  // URL changes are checked again inside the isolated world.
  await chrome.scripting.executeScript({
    target: {tabId, documentIds: [frame.documentId]}, world: 'ISOLATED',
    func: data => { globalThis.luckBunnyInputOnce?.(data); },
    args: [payload]
  });
}

function checkTab(tabId, tab) {
  const entry = pending.get(tabId);
  if (!entry) return;
  if (tab.pendingUrl && tab.pendingUrl !== entry.payload.url) return discard(tabId);
  if (tab.status !== 'complete' || tab.pendingUrl) return;
  const payload = discard(tabId);
  if (tab.url === payload.url) deliver(tabId, payload).catch(() => {});
}

chrome.tabs.onUpdated.addListener((tabId, change, tab) => {
  const entry = pending.get(tabId);
  if (!entry) return;
  if (change.url && change.url !== entry.payload.url) return discard(tabId);
  if (change.status === 'complete') checkTab(tabId, tab);
});
chrome.tabs.onRemoved.addListener(tabId => { discard(tabId); });
chrome.tabs.onReplaced.addListener((_, oldTabId) => { discard(oldTabId); });

chrome.runtime.onMessage.addListener((message, sender, reply) => {
  const payload = validSender(sender) && validate(message);
  if (!payload) {
    reply('failed');
    return false;
  }
  chrome.tabs.create({url: payload.url, active: true}).then(tab => {
    const id = tab.id;
    if (!Number.isInteger(id) || id < 0 || id === sender.tab.id) return reply('failed');
    pending.set(id, {payload, timer: setTimeout(() => discard(id), 25000)});
    // Only report tab creation. Never report Naver activity to Luck Bunny.
    reply('opened');
    // Cover loads that completed before the tab creation promise resolved.
    chrome.tabs.get(id).then(current => checkTab(id, current), () => discard(id));
  }, () => reply('failed'));
  return true;
});
