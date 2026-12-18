// Offline test of the service worker, isolated loopback bridge and dashboard handoff.
import assert = require('node:assert/strict');
import fs = require('node:fs');
import vm = require('node:vm');
import path = require('node:path');
import crypto = require('node:crypto');

function run(file: string, bindings: vm.Context) {
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, file), 'utf8'), bindings);
}

interface Sender {
  url: string;
  frameId?: number;
  tab?: {id: number; active?: boolean};
}
type Reply = (data: unknown) => void;
type Message = (request: unknown, sender: Sender, reply: Reply) => boolean | undefined;
type Click = (tab: {url: string; title?: string}) => Promise<void>;
type Trigger = (event: {target: ElementStub; isTrusted: boolean}) => void;
type Receive = (event: {source: object; data: unknown; origin: string}) => void;

// A bridge event can originate from an icon inside the button.
class ElementStub {
  constructor(private readonly button: object) {}
  closest() { return this.button; }
}

async function test() {
  const manifest: {name: string; action: {default_icon: object}; icons: Record<number, string>} =
    JSON.parse(fs.readFileSync(path.join(__dirname, 'extension/manifest.json'), 'utf8'));
  assert.match(manifest.name, /Luck Bunny/);
  assert.deepEqual(manifest.action.default_icon, manifest.icons);
  for (const size of [16, 32, 48, 128]) {
    const icon = fs.readFileSync(path.join(__dirname, 'extension', manifest.icons[size]));
    assert.equal(icon.toString('ascii', 1, 4), 'PNG');
    assert.equal(icon.readUInt32BE(16), size);
    assert.equal(icon.readUInt32BE(20), size);
  }

  let page = '', active = '';
  let click: Click = () => assert.fail('No action handler');
  let message: Message = () => assert.fail('No message handler');
  let context: unknown;
  const local = 'http://127.0.0.1:8765/';
  const store: Record<string, unknown> = {};
  const chrome = {
    action: {onClicked: {addListener: (listener: Click) => { click = listener; }}},
    tabs: {
      create: async ({url}: {url: string}) => { page = url; return {id: 123}; },
      update: async (id: number, params: {url: string}) => { assert.equal(id, 123); active = params.url; },
      onRemoved: {addListener: () => {}}
    },
    contextMenus: {onClicked: {addListener: (listener: unknown) => { context = listener; }}},
    storage: {session: {
      set: async (values: Record<string, unknown>) => Object.assign(store, values),
      get: async (k: string) => ({[k]: store[k]}),
      remove: async (keys: string[]) => keys.forEach(k => delete store[k])
    }},
    runtime: {
      onInstalled: {addListener: () => {}},
      onMessage: {addListener: (listener: Message) => { message = listener; }},
      sendMessage(req: unknown, cb: Reply) {
        message(req, {tab: {id: 123}, url: page, frameId: 0}, cb);
      }
    }
  };
  run('extension/background.js', {chrome, URL, crypto});
  await click({url: 'https://example.org'});
  assert.equal(page, local + '#sns');
  const tab = {url: 'https://x.com/sample/status/123', title: '댓글 이벤트'};
  await click(tab);
  assert.ok(page.startsWith(local + '#clip=') && !page.includes('sample'));
  const location = new URL(page);
  let trigger: Trigger = () => assert.fail('No bridge handler');
  const document = {
    querySelector: () => true,
    documentElement: {dataset: {}},
    addEventListener(name: string, listener: Trigger) { if (name === 'click') trigger = listener; }
  };
  let receive: Receive = () => assert.fail('No receiver');
  const window = {
    addEventListener(_name: string, fn: Receive) { receive = fn; },
    removeEventListener: () => {},
    postMessage(data: unknown, origin: string) { receive({source: window, origin, data}); }
  };
  const bindings = {location, window, document, setTimeout, clearTimeout};
  run('static/social.js', bindings);
  const ready: unknown = vm.runInContext('captured', bindings);
  const key = location.hash.slice(6);
  const refuse: Reply = () => assert.fail('Unauthorized response');
  assert.equal(message({key}, {url: 'https://other.example/', frameId: 0}, refuse), undefined);
  assert.equal(message({key}, {url: page, frameId: 0}, refuse), undefined);
  assert.equal(message(null, {url: page, frameId: 0}, refuse), undefined);
  run('extension/bridge.js', {window, location, chrome, document, Element: ElementStub});
  const result = await ready;
  assert.ok(result && typeof result === 'object' && 'url' in result && 'title' in result);
  assert.equal(result.url, tab.url);
  assert.equal(result.title, tab.title);
  assert.equal(await new Promise(resolve => chrome.runtime.sendMessage({key}, resolve)), null);
  assert.equal(typeof context, 'function');
  console.log('Extension handoff, URL privacy and one-time consumption OK');

  const url = 'https://freeticket.co.kr/deal/test-2026/';
  const until = '2099-12-17T00:00:00+09:00';
  const visit = {type: 'openTicket', url, until};
  const send = (req: unknown, sender: Sender) => new Promise(resolve => {
    assert.equal(message(req, {frameId: 0, ...sender}, resolve), true);
  });
  assert.equal(message(visit, {url: 'https://other.example/', frameId: 0}, refuse), undefined);
  for (const bad of [url + '?x=1', url + '#next', url.replace('test', 'ad-test'),
    url.replace('co.kr', 'co.kr.example'), url.replace('test', 'a%2Fb'), url.replace('test', '%'), null]) {
    assert.equal(await send({...visit, url: bad}, {url: local}), false);
  }
  assert.equal(await send({...visit, until: '2000-01-01'}, {url: local}), false);
  const entry = {dataset: {ticketLink: url, until}, closest: () => true};
  const target = new ElementStub(entry);
  trigger({target, isTrusted: false});
  assert.equal(active, '');
  const opened = new Promise(resolve => {
    chrome.runtime.sendMessage = (req, cb) => send(req, {url: local}).then(ok => { cb(ok); resolve(ok); });
  });
  trigger({target, isTrusted: true});
  assert.equal(await opened, true);
  assert.equal(active, url);
  const sender = {url, tab: {id: 123, active: true}};
  const take = {type: 'takeVisit'};
  assert.equal(await send(take, {url, tab: {id: 124, active: true}}), null);
  // Two concurrent messages must never both see the same stored visit.
  assert.deepEqual(await Promise.all([send(take, sender), send(take, sender)]), [until, null]);
  await send(visit, {url: local});
  let clicks = 0;
  const button = {
    getClientRects: () => [1], hasAttribute: () => false, dataset: {go: '12'},
    innerText: '공식 페이지에서 참여 ↗', click: () => clicks++
  };
  const article = {dataset: {deal: 'test-2026', ends: until}, querySelectorAll: () => [button]};
  const ticketDoc = {visibilityState: 'visible', querySelectorAll: () => [article]};
  async function land() {
    let completed: Promise<void> | undefined;
    chrome.runtime.sendMessage = (req, cb) => { completed = send(req, sender).then(cb); };
    run('extension/freeticket.js', {chrome, location: new URL(url), document: ticketDoc});
    assert.ok(completed);
    await completed;
  }
  await land();
  assert.equal(clicks, 1);
  await land();
  assert.equal(clicks, 1);
  button.innerText = '공식 페이지에서 참가하기 ↗';
  await send(visit, {url: local});
  await land();
  assert.equal(clicks, 2);
  for (const change of [
    () => { ticketDoc.visibilityState = 'hidden'; },
    () => { article.dataset.ends = '2099-12-18'; },
    () => { button.innerText = '발표 확인'; },
    () => { article.querySelectorAll = () => [button, button]; }
  ]) {
    ticketDoc.visibilityState = 'visible';
    article.dataset.ends = until;
    button.innerText = '공식 페이지에서 참여';
    change();
    await send(visit, {url: local});
    await land();
    assert.equal(clicks, 2);
  }
  console.log('Single requested visit, exact destination, deadline and original button OK');
}

test().catch(e => { console.error(e); process.exitCode = 1; });
