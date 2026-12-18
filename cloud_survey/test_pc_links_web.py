"""Offline Chromium checks for the cloud PC link detail panel."""
from pathlib import Path
from shutil import which

from playwright.sync_api import expect, sync_playwright

WEB = Path(__file__).resolve().parent / "survey-release" / "web"
FORM = 'https://form.naver.com/response/testcity'
HTML = """<!doctype html><html lang="ko"><meta charset="UTF-8"><body>
<dialog id="modal" style="max-width:80vw"><div class="entryLink">
<details class="linkEditor" open><input type="url"></details></div>
<form id="record" data-id="a"><textarea></textarea></form>
<details class="surveyDraft" data-unsaved><input value="답안"></details></dialog>
<script>
const modal = document.querySelector('#modal');
modal.showModal();
const data = {account:'test', events:[{id:'a', state:'open', source:'프리티켓', end:'2099-01-01'}]};
const eventById=id=>data.events.find(e=>e.id===id);
const localDate=()=>'2026-06-21';
const entryPanel=e=>'<div class="entryLink"><a href="'+e.directUrl+'">응모</a><details class="linkEditor"></details></div>';
let renders=0;
function render(){renders++}
const calls=[];
let respond;
function cloudRequest(op,body){
  calls.push({op,body});
  return new Promise(resolve=>respond=resolve);
}
</script></body></html>"""


def checks(page):
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.set_default_timeout(2500)
    page.set_content(HTML)
    page.add_style_tag(path=WEB / "pc-links.css")
    page.add_script_tag(path=WEB / "pc-links.js")
    bind = 'PcLinks.bind(data.events[0])'
    panel = page.locator('.pcLinks')
    enqueue = page.get_by_role('button', name='최종 링크 탐색 요청')
    reload = page.get_by_role('button', name='결과 새로고침')
    page.evaluate(bind)
    expect(panel).to_have_count(0)
    page.evaluate('data.pcLinks={connected:false,jobs:[]};'+bind)
    expect(panel).to_be_visible()
    expect(enqueue).not_to_be_visible()
    page.evaluate('data.pcLinks.connected=true')
    for bad in ({'state': 'entered'}, {'closed': True}, {'end': ''}, {'end': '2000-01-01'},
                {'source': '직접 등록'}, {'directKind': 'saved'}):
        page.evaluate('bad=>PcLinks.bind({...data.events[0],...bad})', bad)
        expect(panel).to_have_count(0)
    page.evaluate(bind)
    expect(enqueue).to_be_visible()
    assert page.evaluate('modal.scrollWidth<=modal.clientWidth')
    page.locator('#record textarea').fill('작성 중')
    page.locator('.linkEditor input').fill('https://example.org/user')
    assert not page.evaluate('calls')
    enqueue.click()
    page.evaluate("document.querySelector('.pcLinks button').click()")
    assert page.evaluate('calls') == [{'op': 'pc', 'body': {'action': 'queue', 'id': 'a'}}]
    page.evaluate("respond({ok:true,jobId:'j1',state:'queued'})")
    expect(enqueue).not_to_be_visible()
    reload.click()
    assert page.evaluate('calls.at(-1)') == {'op': 'data', 'body': {}}
    page.evaluate("""respond({...data, pcLinks:{connected:true,
        jobs:[{id:'a',state:'review',url:'https://example.org/candidate'}]}})""")
    expect(panel).to_contain_text("공식 경로")
    expect(page.locator('.entryLink a')).to_have_count(0)
    reload.click()
    page.evaluate("""url=>respond({...data, events:[{...eventById('a'),directKind:'pc',directUrl:url}],
        pcLinks:{connected:true,jobs:[{id:'a',state:'verified',url}]}})""", FORM)
    expect(page.locator('.entryLink a')).to_have_attribute('href', FORM)
    expect(page.locator('.linkEditor input')).to_have_value('https://example.org/user')
    expect(page.locator('#record textarea')).to_have_value('작성 중')
    expect(page.locator('.surveyDraft input')).to_have_value('답안')
    assert page.evaluate('renders') == 1
    reload.click()
    page.evaluate("""respond({...data, account:'other',
        events:[{...eventById('a'),directUrl:'https://example.org/other'}]})""")
    expect(page.locator('.entryLink a')).to_have_attribute('href', FORM)
    reload.click()
    page.evaluate("""modal.close();respond({...data,
        events:[{...eventById('a'),directUrl:'https://example.org/late'}]})""")
    assert page.evaluate('renders') == 1
    assert not errors, errors


if __name__ == '__main__':
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=which('chromium'))
        for width in [320, 1280]:
            page = browser.new_page(viewport={'width': width, 'height': 820}, offline=True)
            checks(page)
            page.close()
        browser.close()
    print('PC link controls, isolated refresh and draft retention passed')
