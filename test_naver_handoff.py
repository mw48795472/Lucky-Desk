"""Exercise the packaged extension from the actual web draft panel, fully offline."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import io
import json
import sys
import zipfile

from cloud_survey.apply import package_assist
import test_naver_fill as fixture

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'cloud_survey' / 'survey-release'
SITE = 'https://lucky-desk.vercel.app/'
WEB = """<!doctype html><html lang="ko"><meta charset="utf-8">
<dialog id="modal"><div id="record" data-id="123"></div></dialog>
<script src="/survey.js"></script>
<script>
const data={account:'tester'};
const icon=()=>'';
const modal=document.getElementById('modal');
const cloudRequest=async (op,body)=>(await fetch('/api/cloud?op='+op,{
  method:'POST',body:JSON.stringify(body)
})).json();
document.getElementById('record').innerHTML=SurveyDraft.panel();
SurveyDraft.bind({id:'123',title:'문화 행사',saved:true});
modal.showModal();
</script></html>"""


def run(context):
    with patch.object(sys, 'path', [str(SOURCE), *sys.path]):
        import survey_forms
    rows = [fixture.LONG, fixture.SHORT]
    raw = dict(status='IN_PROGRESS', pages=[dict(questions=[
        dict(id=int(r['qid']), type=r['type'], title=r['question']) for r in rows])])
    doc = dict(url=fixture.URL, answers=[
        dict(question=r['question'],answer=r['answer'],field='') for r in rows])
    doc['answers'].append(dict(question='새로 변경된 질문',answer='전송 금지',field=''))
    sent = []
    rejected = []
    form = fixture.form(fixture.group(rows[0]),fixture.group(rows[1], value='기존 답변'))

    def mock(route):
        request = route.request
        if request.method == 'GET':
            if request.url == SITE:
                return route.fulfill(content_type='text/html', body=WEB)
            if request.url == SITE+'survey.js':
                return route.fulfill(path=SOURCE/'static'/'survey.js')
            if request.url == fixture.URL:
                return route.fulfill(content_type='text/html', body=form)
        if request.url==SITE+'api/cloud?op=survey' and request.method=='POST':
            body=request.post_data_json
            sent.append(body)
            if body==dict(action='load',id='123'):
                return route.fulfill(json=dict(rev=3,document=doc))
            if body==dict(action='prepare',id='123',rev=3):
                with patch.object(survey_forms,'read',return_value=json.dumps(raw)):
                    return route.fulfill(json=survey_forms.prepare(doc))
        rejected.append(request.method)
        return route.abort()

    context.route('**/*',mock)
    page=context.pages[0]
    page.goto(SITE)
    page.locator('.surveyDraft>summary').click()
    page.locator('.sd-prepare').click()
    expect(page.locator('.sd-summary')).to_contain_text('자동 입력 가능 2개')
    # Chromium may start a chrome.tabs.create navigation before Playwright can
    # intercept its first request. Keep that navigation offline by opening the
    # new tab blank and loading the fixture below, after routing is installed.
    # Keep all extension messaging, permissions and script injection intact.
    worker = context.service_workers[0] if context.service_workers else context.wait_for_event('serviceworker')
    worker.evaluate("""expected => {
        const create = chrome.tabs.create.bind(chrome.tabs);
        chrome.tabs.create = async options => {
            if (options.url !== expected) throw Error('Unexpected destination');
            const tab = await create({active: true, url: 'about:blank'});
            return new Promise(resolve => {
                function ready(id, change, current) {
                    if (id !== tab.id || current.url !== expected || current.status !== 'complete') return;
                    chrome.tabs.onUpdated.removeListener(ready);
                    resolve(current);
                }
                chrome.tabs.onUpdated.addListener(ready);
                chrome.tabs.get(tab.id).then(current => ready(tab.id, {}, current));
            });
        };
    }""", fixture.URL)
    with context.expect_page(timeout=7000) as opened:
        page.locator('.sd-naver-fill').click()
    target=opened.value
    assert target.url == 'about:blank'
    target.goto(fixture.URL)
    target.wait_for_url(fixture.URL)
    expect(target.locator('textarea')).to_have_count(2)
    expect(target.locator('textarea').first).to_have_value(rows[0]['answer'],timeout=8000)
    expect(target.locator('textarea').last).to_have_value('기존 답변')
    target.locator('textarea').first.fill('직접 수정')
    expect(target.locator('textarea').first).to_have_value('직접 수정')
    expect(page.locator('.sd-naver-status')).to_contain_text('열린 네이버폼')
    assert len(sent)==2 and not rejected
    assert target.url == fixture.URL
    print('PASS web panel → reviewed metadata → packaged MV3 → one exact blank field, no submission')


if __name__=='__main__':
    from playwright.sync_api import expect, sync_playwright
    with TemporaryDirectory() as tmp, sync_playwright() as p:
        folder=Path(tmp)/'extension'
        artifact = package_assist(ROOT/'naver_assist')
        with zipfile.ZipFile(io.BytesIO(artifact)) as bundle:
            bundle.extractall(folder)
        browser = p.chromium.launch_persistent_context(
            str(Path(tmp)/'profile'),headless=True,channel='chromium',
            args=[f'--disable-extensions-except={folder}',f'--load-extension={folder}',
                  '--disable-background-networking'])
        try:
            run(browser)
        finally:
            browser.close()
