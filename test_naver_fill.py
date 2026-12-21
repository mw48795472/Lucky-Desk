"""Offline Chromium checks for the shared Naver Form helper.

Run with python -m unittest test_naver_fill. No requests leave the test browser.
"""
import json
import shutil
import unittest
from html import escape
from pathlib import Path

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

URL = 'https://form.naver.com/response/LbTest123'
SOURCE = Path(__file__).with_name('naver_assist').joinpath('fill.js')
LONG = dict(question='어떤 점을 개선하면 좋을까요?', answer='주말 일정도 볼 수 있으면 좋겠습니다.',
            type='LONG_TEXT', qid='16', page=1)
SHORT = dict(question='원하는 기능', answer='달력', type='SHORT_TEXT', qid='20', page=1)


def group(row, *, hidden=False, extra='', value='', description=''):
    """Only public DOM structure, with synthetic questions and identifiers."""
    short = row['type'] == 'SHORT_TEXT'
    attr = f'id="nsv-survey-question-{escape(row["qid"])}-short-text-input"' if short else 'maxlength="2000"'
    kind = 'short_answer' if short else 'essay'
    marker = '<span class="nsv_survey_question_required_text">필수 응답</span>' if short else ''
    return f'''<div class="nsv_survey_item nsv_survey_question" role="group" style="display:{'none' if hidden else 'block'}">
      <div class="nsv_survey_item_inner">
        <strong role="heading" class="nsv_survey_reply_question_title">{marker}<span class="nsv_survey_reply_question_title_highlight">24. </span>{escape(row['question'])}</strong>
        <div class="nsv_survey_reply_question_description"><div class="ql-editor" contenteditable="false">{escape(description)}</div></div>
        <div class="nsv_survey_question_text"><textarea class="nsv_survey_question_{kind} nsv_survey_question_input_text" {attr} {extra}>{escape(value)}</textarea></div>
      </div></div>'''


def form(*groups, progress=''):
    marker = f'<span class="nsv_survey_reply_progress_bar_text nsv_font_ui">{escape(progress)}</span>' if progress else ''
    return f'<!doctype html><html lang="ko"><meta charset="utf-8"><body>{marker}<form class="nsv_survey_reply">{"".join(groups)}</form></body></html>'


@unittest.skipUnless(sync_playwright and shutil.which('chromium'), 'Requires Playwright and Chromium')
class NaverFillTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch(executable_path=shutil.which('chromium'),
                                             args=['--disable-background-networking'])
        cls.js = SOURCE.read_text(encoding='utf-8')

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()

    def setUp(self):
        self.ctx = self.browser.new_context(offline=True, service_workers='block')
        self.addCleanup(self.ctx.close)
        self.p = self.ctx.new_page()
        self.p.set_default_timeout(2000)
        self.errors = []
        self.requests = []
        self.p.on('pageerror', lambda err: self.errors.append(str(err)))
        self.ctx.route('**/*', self.serve)

    def serve(self, route):
        if route.request.url == URL and route.request.method == 'GET' and route.request.is_navigation_request():
            route.fulfill(content_type='text/html; charset=utf-8', body=self.html)
        else:
            self.requests.append(route.request.method)
            route.abort()

    def tearDown(self):
        self.assertEqual(self.requests, [])
        self.assertEqual(self.errors, [])
        if self.p.url.startswith(URL):
            self.assertEqual(self.p.evaluate('events.filter(e=>e==="submit"||e==="click")'), [])

    def render(self, *groups, progress=''):
        self.html = form(*groups, progress=progress)
        self.p.goto(URL)
        self.p.evaluate('''() => {
          window.events = [];
          for (const type of ['input','change','submit','click']) {
            document.addEventListener(type, e => {
              events.push(type);
              if (type === 'submit') e.preventDefault();
            });
          }
        }''')

    def install(self, *rows, isolated=False, url=URL, personal=None, allow=False):
        packet = dict(url=url, rows=rows) if personal is None else dict(url=url, rows=rows, personal=personal)
        payload = json.dumps(packet, ensure_ascii=True)
        flag = ', true' if allow else ''
        wrapped = '(() => {\n' + self.js + '\nreturn installLuckBunnyNaver(' + payload + flag + ');})()'
        if isolated:
            cdp = self.ctx.new_cdp_session(self.p)
            frame = cdp.send('Page.getFrameTree')['frameTree']['frame']['id']
            world = cdp.send('Page.createIsolatedWorld', dict(frameId=frame, worldName='offline-test'))
            result = cdp.send('Runtime.evaluate', dict(expression=wrapped, contextId=world['executionContextId']))
            self.assertNotIn('exceptionDetails', result)
            return result['result']['value']
        return self.p.evaluate(wrapped)

    def values(self):
        self.p.wait_for_timeout(180)
        return self.p.locator('textarea').evaluate_all('list => list.map(x => x.value)')

    def test_both_controls_and_native_events(self):
        for isolated in (True, False):
            with self.subTest(isolated=isolated):
                self.render(group(LONG), group(SHORT))
                self.p.evaluate('''() => {
                  for(const item of document.querySelectorAll('textarea')){
                    Object.defineProperty(item, 'value', {
                      get: Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').get,
                      set: () => { throw Error('must use native setter'); }
                    });
                  }
                }''')
                self.assertTrue(self.install(LONG, SHORT, isolated=isolated))
                self.assertEqual(self.values(), [LONG['answer'], SHORT['answer']])
                self.assertEqual(self.p.evaluate('events'), ['input', 'change'] * 2)
                self.assertEqual(self.p.locator('small[role=status]').count(), 2)
                self.assertEqual(self.p.evaluate('typeof window.installLuckBunnyNaver'), 'undefined')

    def test_only_visible_page_and_edited_answers_stay_cleared(self):
        self.render(group(LONG), group(SHORT, hidden=True), progress='1/2')
        self.assertTrue(self.install(LONG, SHORT | dict(page=2)))
        self.assertEqual(self.values(), [LONG['answer'], ''])
        self.p.evaluate("""() => {
          const field = document.querySelector('textarea');
          field.value=''; field.dispatchEvent(new Event('input', {bubbles:true}));
          document.querySelectorAll('[role=group]')[1].style.display='block';
        }""")
        self.assertEqual(self.values(), ['', ''])
        self.p.locator('.nsv_survey_reply_progress_bar_text').evaluate("e=>e.textContent='2/2'")
        self.assertEqual(self.values(), ['', SHORT['answer']])
        self.assertEqual(self.p.locator('small[role=status]').count(), 1)

    def test_dynamic_render_manual_input_before_scan_and_initial_value(self):
        self.render(group(LONG, value='직접 쓴 답변'), group(SHORT))
        self.assertTrue(self.install(LONG, SHORT))
        self.p.evaluate("""() => {
          const field = document.querySelectorAll('textarea')[1];
          field.value='기존 입력'; field.dispatchEvent(new Event('input', {bubbles:true}));
          field.value=''; field.dispatchEvent(new Event('input', {bubbles:true}));
        }""")
        self.assertEqual(self.values(), ['직접 쓴 답변', ''])
        self.render()
        self.assertTrue(self.install(LONG))
        self.assertEqual(self.values(), [])
        self.p.locator('form').evaluate('(form, html)=>form.innerHTML=html', group(LONG))
        self.assertEqual(self.values(), [LONG['answer']])

    def test_ambiguous_title_mismatch_wrong_id_or_type_never_filled(self):
        self.render(group(LONG), group(LONG, hidden=True), group(SHORT))
        self.assertTrue(self.install(LONG, SHORT | dict(qid='21')))
        self.assertEqual(self.values(), ['', '', ''])
        self.render(group(LONG), group(SHORT))
        self.assertTrue(self.install(LONG | dict(type='SHORT_TEXT'), SHORT | dict(question='다른 제목')))
        self.assertEqual(self.values(), ['', ''])

    def test_private_description_hidden_readonly_and_other_controls(self):
        cases = [group(LONG, description='연락처를 적어 주세요'), group(LONG, hidden=True),
                 group(LONG, extra='readonly'), group(LONG, extra='disabled'),
                 group(LONG, extra='aria-hidden="true"'), group(LONG, extra='style="opacity:0"'),
                 group(LONG).replace('maxlength="2000"', 'maxlength="3"'),
                 group(LONG).replace('nsv_survey_question_essay', 'nsv_survey_question_respondent_input')]
        for html in cases:
            with self.subTest(html=html[-220:]):
                self.render(html)
                self.assertTrue(self.install(LONG))
                self.assertEqual(self.values(), [''])
                self.assertEqual(self.p.evaluate('events'), [])

    def test_invalid_messages_rejected(self):
        self.render(group(LONG))
        for field, bad in [('qid', '0'), ('qid', 'a'), ('qid', 1), ('qid', '1' * 11), ('page', 0),
                           ('page', '1'), ('type', 'NAME'), ('question', '동의'), ('answer', ' '),
                           ('answer', '010-1234-5678'), ('answer', 'a' * 1001)]:
            self.assertFalse(self.install(LONG | {field: bad}))
        self.assertFalse(self.install(LONG, LONG))
        self.assertFalse(self.install(LONG, url=URL + 'different'))
        self.assertFalse(self.install(LONG, url=URL + '?from=another'))
        self.assertEqual(self.values(), [''])

    def test_personal_rows_only_when_the_app_opts_in(self):
        name = dict(question='이름', answer='홍길동', type='SHORT_TEXT', qid='30', page=1)
        phone = dict(question='연락처', answer='010-1234-5678', type='SHORT_TEXT', qid='31', page=1)
        self.render(group(name), group(phone, description='연락처를 적어 주세요'))
        # The extension path never accepts personal rows or the personal flag.
        self.assertFalse(self.install(name, phone))
        self.assertFalse(self.install(name, phone, personal=True))
        self.assertFalse(self.install(name, phone, personal=False, allow=True))
        self.assertEqual(self.values(), ['', ''])
        self.assertTrue(self.install(name, phone, personal=True, allow=True))
        self.assertEqual(self.values(), ['홍길동', '010-1234-5678'])

    def test_no_leak_after_navigation_or_expiry(self):
        for action in ("history.pushState({}, '', '/response/Another123')",
                       "window.dispatchEvent(new Event('pagehide'))",
                       "Date.now=()=>Number.MAX_SAFE_INTEGER"):
            with self.subTest(action=action):
                self.render(group(LONG, hidden=True))
                self.assertTrue(self.install(LONG))
                self.p.evaluate("() => {" + action + ";document.querySelector('[role=group]').style.display='block'}")
                self.assertEqual(self.values(), [''])
                self.assertEqual(self.p.evaluate('events'), [])

    def test_redirect_during_first_input_stops_second_fill(self):
        self.render(group(LONG), group(SHORT))
        self.p.evaluate("""() => document.addEventListener('input', () => {
          history.replaceState({}, '', '/response/Other12345');
        }, {once:true})""")
        self.assertTrue(self.install(LONG, SHORT, isolated=True))
        self.assertEqual(self.values(), [LONG['answer'], ''])
        self.assertEqual(self.p.evaluate('events'), ['input'])


if __name__ == '__main__':
    unittest.main()
