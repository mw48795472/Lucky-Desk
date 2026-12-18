// Generated from src/test_extension.ts by npm run build.
"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
// Offline test of the service worker, isolated loopback bridge and dashboard handoff.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");
const crypto = require("node:crypto");
function run(file, bindings) {
    vm.runInNewContext(fs.readFileSync(path.join(__dirname, file), 'utf8'), bindings);
}
// A bridge event can originate from an icon inside the button.
class ElementStub {
    button;
    constructor(button) {
        this.button = button;
    }
    closest() { return this.button; }
}
async function test() {
    const manifest = JSON.parse(fs.readFileSync(path.join(__dirname, 'extension/manifest.json'), 'utf8'));
    assert.match(manifest.name, /Luck Bunny/);
    assert.deepEqual(manifest.action.default_icon, manifest.icons);
    for (const size of [16, 32, 48, 128]) {
        const icon = fs.readFileSync(path.join(__dirname, 'extension', manifest.icons[size]));
        assert.equal(icon.toString('ascii', 1, 4), 'PNG');
        assert.equal(icon.readUInt32BE(16), size);
        assert.equal(icon.readUInt32BE(20), size);
    }
    let page = '', active = '';
    let click = () => assert.fail('No action handler');
    let message = () => assert.fail('No message handler');
    let context;
    const local = 'http://127.0.0.1:8765/';
    const store = {};
    const chrome = {
        action: { onClicked: { addListener: (listener) => { click = listener; } } },
        tabs: {
            create: async ({ url }) => { page = url; return { id: 123 }; },
            update: async (id, params) => { assert.equal(id, 123); active = params.url; },
            onRemoved: { addListener: () => { } }
        },
        contextMenus: { onClicked: { addListener: (listener) => { context = listener; } } },
        storage: { session: {
                set: async (values) => Object.assign(store, values),
                get: async (k) => ({ [k]: store[k] }),
                remove: async (keys) => keys.forEach(k => delete store[k])
            } },
        runtime: {
            onInstalled: { addListener: () => { } },
            onMessage: { addListener: (listener) => { message = listener; } },
            sendMessage(req, cb) {
                message(req, { tab: { id: 123 }, url: page, frameId: 0 }, cb);
            }
        }
    };
    run('extension/background.js', { chrome, URL, crypto });
    await click({ url: 'https://example.org' });
    assert.equal(page, local + '#sns');
    const tab = { url: 'https://x.com/sample/status/123', title: '댓글 이벤트' };
    await click(tab);
    assert.ok(page.startsWith(local + '#clip=') && !page.includes('sample'));
    const location = new URL(page);
    let trigger = () => assert.fail('No bridge handler');
    const document = {
        querySelector: () => true,
        documentElement: { dataset: {} },
        addEventListener(name, listener) { if (name === 'click')
            trigger = listener; }
    };
    let receive = () => assert.fail('No receiver');
    const window = {
        addEventListener(_name, fn) { receive = fn; },
        removeEventListener: () => { },
        postMessage(data, origin) { receive({ source: window, origin, data }); }
    };
    const bindings = { location, window, document, setTimeout, clearTimeout };
    run('static/social.js', bindings);
    const ready = vm.runInContext('captured', bindings);
    const key = location.hash.slice(6);
    const refuse = () => assert.fail('Unauthorized response');
    assert.equal(message({ key }, { url: 'https://other.example/', frameId: 0 }, refuse), undefined);
    assert.equal(message({ key }, { url: page, frameId: 0 }, refuse), undefined);
    assert.equal(message(null, { url: page, frameId: 0 }, refuse), undefined);
    run('extension/bridge.js', { window, location, chrome, document, Element: ElementStub });
    const result = await ready;
    assert.ok(result && typeof result === 'object' && 'url' in result && 'title' in result);
    assert.equal(result.url, tab.url);
    assert.equal(result.title, tab.title);
    assert.equal(await new Promise(resolve => chrome.runtime.sendMessage({ key }, resolve)), null);
    assert.equal(typeof context, 'function');
    console.log('Extension handoff, URL privacy and one-time consumption OK');
    const url = 'https://freeticket.co.kr/deal/test-2026/';
    const until = '2099-12-17T00:00:00+09:00';
    const visit = { type: 'openTicket', url, until };
    const send = (req, sender) => new Promise(resolve => {
        assert.equal(message(req, { frameId: 0, ...sender }, resolve), true);
    });
    assert.equal(message(visit, { url: 'https://other.example/', frameId: 0 }, refuse), undefined);
    for (const bad of [url + '?x=1', url + '#next', url.replace('test', 'ad-test'),
        url.replace('co.kr', 'co.kr.example'), url.replace('test', 'a%2Fb'), url.replace('test', '%'), null]) {
        assert.equal(await send({ ...visit, url: bad }, { url: local }), false);
    }
    assert.equal(await send({ ...visit, until: '2000-01-01' }, { url: local }), false);
    const entry = { dataset: { ticketLink: url, until }, closest: () => true };
    const target = new ElementStub(entry);
    trigger({ target, isTrusted: false });
    assert.equal(active, '');
    const opened = new Promise(resolve => {
        chrome.runtime.sendMessage = (req, cb) => send(req, { url: local }).then(ok => { cb(ok); resolve(ok); });
    });
    trigger({ target, isTrusted: true });
    assert.equal(await opened, true);
    assert.equal(active, url);
    const sender = { url, tab: { id: 123, active: true } };
    const take = { type: 'takeVisit' };
    assert.equal(await send(take, { url, tab: { id: 124, active: true } }), null);
    // Two concurrent messages must never both see the same stored visit.
    assert.deepEqual(await Promise.all([send(take, sender), send(take, sender)]), [until, null]);
    await send(visit, { url: local });
    let clicks = 0;
    const button = {
        getClientRects: () => [1], hasAttribute: () => false, dataset: { go: '12' },
        innerText: '공식 페이지에서 참여 ↗', click: () => clicks++
    };
    const article = { dataset: { deal: 'test-2026', ends: until }, querySelectorAll: () => [button] };
    const ticketDoc = { visibilityState: 'visible', querySelectorAll: () => [article] };
    async function land() {
        let completed;
        chrome.runtime.sendMessage = (req, cb) => { completed = send(req, sender).then(cb); };
        run('extension/freeticket.js', { chrome, location: new URL(url), document: ticketDoc });
        assert.ok(completed);
        await completed;
    }
    await land();
    assert.equal(clicks, 1);
    await land();
    assert.equal(clicks, 1);
    button.innerText = '공식 페이지에서 참가하기 ↗';
    await send(visit, { url: local });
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
        await send(visit, { url: local });
        await land();
        assert.equal(clicks, 2);
    }
    console.log('Single requested visit, exact destination, deadline and original button OK');
}
test().catch(e => { console.error(e); process.exitCode = 1; });
