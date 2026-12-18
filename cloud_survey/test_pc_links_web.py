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

    def status(state, provider, hops):
        page.evaluate('job=>{data.pcLinks.jobs=[job];'+bind+'}',
                      dict(id='a', state=state, provider=provider, hops=hops))
        return panel.get_by_role('status').inner_text()

    for provider, label in [('duck', 'DuckDuckGo'), ('naver', '네이버'), ('ollama', 'Ollama 웹 검색')]:
        note = status('verified', provider, 2)
        assert all(x in note for x in ('확인 근거', 'Ollama', label, '최대 2회 이동'))
        assert page.evaluate('modal.scrollWidth<=modal.clientWidth')
    for provider, label in [('source', '행사 원문'), ('directory', '공개 행사 목록')]:
        note = status('verified', provider, 0)
        assert label in note and 'Ollama' not in note and '회 이동' not in note
    for provider, label in [('model_timeout', '응답 시간'), ('search_blocked', '접근을 제한'),
                            ('model_error', '모델 설정')]:
        note = status('error', provider, 1)
        assert label in note and '확인 근거' not in note and provider not in note
    for value in ('<img src=x>', 'constructor', '__proto__', None):
        assert status('verified', value, 2) == 'PC에서 최종 응모 링크를 확인했습니다.'
        assert status('error', value, 2).startswith('탐색에 실패했습니다.')
        assert status(value, 'naver', 2).startswith('공식 참여 버튼')
    for hops in (-1, 11, '2', 1.5, None, True):
        assert '회 이동' not in status('verified', 'naver', hops)
    page.evaluate('data.pcLinks.jobs=[]')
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
        pcLinks:{connected:true,jobs:[{id:'a',state:'verified',provider:'duck',hops:1,url}]}})""", FORM)
    expect(panel).to_contain_text('Ollama 참여 경로 대조')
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
