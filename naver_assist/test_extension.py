"""Offline isolated-world bridge + worker tests. Only Chrome's extension APIs are mocked.

Run python3 -B naver_assist/test_extension.py with Chromium and Playwright available.
"""
import json
from pathlib import Path
from shutil import which
import sys

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
import test_naver_fill as fixture

SITE = "https://lucky-desk.vercel.app/"
FORM = fixture.URL
ROW = fixture.LONG
WEB = """<!doctype html><meta charset="utf-8"><button class="sd-naver-fill">네이버폼에 입력</button>
<button id="another">다른 작업</button><script>
window.results = [];
document.addEventListener('luck-bunny-naver-result', e => results.push(e.detail));
function ask(){
  document.dispatchEvent(new CustomEvent('luck-bunny-naver-fill', {detail: JSON.stringify(current)}));
}
document.querySelector('.sd-naver-fill').onclick = () => {
  ask();
  ask(); // A single click must not authorize two tabs.
};
document.querySelector('#another').onclick = ask;
</script>"""
MOCK = """
function importScripts(path) {
  if (path !== 'fill.js') throw Error('Unexpected worker script');
  // fill.js is injected by the fixture before the service worker.
}
const handlers = {};
const listener = key => ({addListener: fn => {handlers[key] = fn;}});
const created = [], injected = [];
const sender = {id:'test', origin:location.origin, url:location.href, frameId:0,
                documentLifecycle:'active', tab:{id:1}};
let currentURL = '';
const chrome = {
  runtime: {
    id:'test', onMessage:listener('message'),
    sendMessage:value => new Promise(resolve => handlers.message(value, sender, resolve))
  },
  tabs: {
    onUpdated:listener('updated'), onRemoved:listener('removed'), onReplaced:listener('replaced'),
    create:async options => {created.push(options); return {id:created.length + 1};},
    get:async id => ({id, status:'loading'})
  },
  scripting:{executeScript:async options => {
    injected.push(options);
    return [{frameId:0, documentId:'d1', result:currentURL}];
  }}
};
function complete(id, url, actual=url) {
  currentURL=actual;
  handlers.updated(id, {status:'complete'}, {status:'complete', url});
}
"""


def isolate(page, js):
    """Use a private world in a synthetic test tab, independent of the page's own globals."""
    session = page.context.new_cdp_session(page)
    contexts = []
    session.on("Runtime.executionContextCreated", lambda event: contexts.append(event["context"]))
    session.send("Page.enable")
    session.send("Runtime.enable")
    session.send("Page.addScriptToEvaluateOnNewDocument", {"source": js, "worldName": "local-test"})

    def call(expression):
        context = next(c for c in reversed(contexts) if c["name"] == "local-test")
        result = session.send("Runtime.evaluate", dict(
            contextId=context["id"], expression=expression, awaitPromise=True, returnByValue=True
        ))
        assert "exceptionDetails" not in result, "Script error in test world"
        return result["result"].get("value")

    return call


def run(context):
    def mock(route):
        req = route.request
        assert req.method == "GET" and req.url in (SITE, FORM, "https://other.test/")
        body = WEB
        if req.url == FORM:
            body = fixture.form(fixture.group(ROW), fixture.group(fixture.SHORT))
            body += "<script>window.installLuckBunnyNaver=()=>{document.body.dataset.leak='1'}</script>"
        route.fulfill(content_type="text/html", body=body)

    context.route("**/*", mock)
    context.set_default_timeout(5000)
    page = context.new_page()
    scripts = ("fill.js", "background.js", "bridge.js")
    app = isolate(page, MOCK + "\n".join((ROOT / name).read_text() for name in scripts))
    page.goto("https://other.test/")
    assert not page.evaluate("document.documentElement.dataset.luckBunnyNaver")
    page.goto(SITE)
    expect(page.locator("html")).to_have_attribute("data-luck-bunny-naver", "1")
    valid = {"url": FORM, "rows": [ROW, fixture.SHORT]}
    page.evaluate("value => {window.current = value; ask(); document.querySelector('button').click()}", valid)
    page.click("#another")
    page.evaluate("ask()")
    assert page.evaluate("window.results.length") == 0
    assert app("created.length") == 0

    malformed = [
        {"url": FORM + "?x=1", "rows": [ROW]},
        {"url": FORM.replace(".com", ".com.evil.test"), "rows": [ROW]},
        {"url": FORM, "rows": []},
        {"url": FORM, "rows": [ROW, ROW]},
        {"url": FORM, "rows": [dict(ROW, qid="0")]},
        {"url": FORM, "rows": [dict(ROW, page=0)]},
        {"url": FORM, "rows": [dict(ROW, type="CHOICE")]},
        {"url": FORM, "rows": [dict(ROW, answer="x" * 1001)]},
        {"url": FORM, "rows": [dict(ROW, extra=True)]},
        {"url": FORM, "rows": [dict(ROW, answer="010-1234-5678")]},
        {"url": FORM, "rows": [dict(ROW, question="주소")]},
        {"url": FORM, "rows": [ROW, dict(ROW, qid="101")]},
        # Personal rows come only from the dashboard on this PC, never the web app.
        {"url": FORM, "rows": [dict(ROW, question="이름", answer="홍길동")], "personal": True},
        {"url": FORM, "rows": [ROW], "personal": True},
    ]
    for number, payload in enumerate(malformed, 1):
        page.evaluate("value => { window.current = value; }", payload)
        page.click(".sd-naver-fill")
        page.wait_for_function("n => results.length === n", arg=number)
        assert page.evaluate("results.at(-1)") == "failed"
    assert app("created.length") == 0
    assert not app("validSender({...sender,frameId:1})")
    assert not app("validSender({...sender,origin:'https://other.test'})")
    assert not app("validSender({...sender,id:'unrelated'})")
    local = "{...sender,origin:'http://127.0.0.1:8765',url:'http://127.0.0.1:8765/'}"
    assert app(f"validSender({local})")
    assert not app("validSender({...sender,origin:'http://127.0.0.1:9999',url:'http://127.0.0.1:9999/'})")
    personal = json.dumps(json.dumps({"url": FORM, "personal": True,
                                      "rows": [dict(ROW, question="이름", answer="홍길동")]}))
    assert app(f"!!parsePayload({personal}, true)")
    assert not app(f"!!parsePayload({personal}, false)")

    page.evaluate("value => { window.results = []; window.current = value; }", valid)
    for i in range(1, 5):
        page.click(".sd-naver-fill")
        page.wait_for_function("n => results.length === n", arg=i)
    assert app("created") == [{"url": FORM, "active": True}] * 4
    assert app("injected.length") == 0
    app("const formURL=created[0].url; complete(99,formURL); handlers.removed(2); complete(2,formURL)")
    app("handlers.updated(3,{url:formURL+'?redirect'},{}); complete(3,formURL)")
    assert app("injected.length") == 0
    app("complete(4,formURL,formURL+'?redirect')")
    assert app("injected.length") == 1
    app("complete(5,formURL); complete(5,formURL)")
    assert app("pending.size") == 0 and app("injected.length") == 3
    assert app("injected[1]") == {
        "target": {"tabId": 5}, "world": "ISOLATED", "files": ["fill.js", "target.js"]
    }
    assert app("injected[2].target") == {"tabId": 5, "documentIds": ["d1"]}
    assert app("injected[2].world") == "ISOLATED"
    assert page.evaluate("results") == ["opened"] * 4

    tab = context.new_page()
    target = isolate(tab, (ROOT / "fill.js").read_text() + (ROOT / "target.js").read_text())
    tab.goto(FORM)
    assert target("typeof globalThis.luckBunnyInputOnce") == "function"
    call = "(" + app("injected[2].func.toString()") + ")(..." + json.dumps(app("injected[2].args")) + ")"
    target(call)
    expect(tab.locator("textarea").first).to_have_value(ROW["answer"])
    expect(tab.locator("textarea").last).to_have_value(fixture.SHORT["answer"])
    assert not tab.locator("body").get_attribute("data-leak")
    assert target("typeof globalThis.luckBunnyInputOnce") == "undefined"
    tab.reload()
    tab.evaluate("history.replaceState({}, '', location.pathname+'?redirect')")
    target(call)
    tab.wait_for_timeout(200)
    expect(tab.locator("textarea").first).to_have_value("")
    print("모의 확장 API와 Chromium 격리 환경에서 클릭, 탭·문서 제한, 실제 입력 함수 통과")


if __name__ == "__main__":
    manifest = json.loads((ROOT / "manifest.json").read_text())
    assert manifest["permissions"] == ["scripting"]
    assert manifest["host_permissions"] == ["https://form.naver.com/*"]
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, executable_path=which("chromium"))
        try:
            run(browser.new_context(service_workers="block"))
        finally:
            browser.close()
