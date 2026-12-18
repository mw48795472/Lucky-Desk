"""Offline tests. All outbound HTTP is intercepted, including gateway discovery."""
import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import call, patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent / 'survey-release'))
import survey_forms as forms

GOOGLE = 'https://docs.google.com/forms/d/e/abcXYZ1234567/viewform'
SHORT = 'https://forms.gle/ab12CD'
NAVER = 'https://form.naver.com/response/NabcXYZ'
ROWS = [
    [1, '제안 사항', None, 1, [[11, None, 1]]],
    [2, '선호 항목', None, 2, [[12, [['달력'], ['일정']], 0]]],
    [3, '페이지', None, 8],
    [4, '성 명', None, 0, [[13, None, 1]]],
    [5, '기타 의견', None, 0, [[14, None, 0]]],
    [6, '추가 정보', '연락처를 입력하세요', 0, [[15, None, 0]]],
    [7, '파일', None, 13, [[16, None, 0]]],
]
ANSWER = dict(question='제안 사항', answer='달력 개선 & 메모 + 줄바꿈\n#행사', field='11')
DRAFT = dict(question='제안 사항', notes='달력 개선', context='문화 행사', consent=True)


def google(rows=ROWS):
    payload = [None, [None, rows] + [None] * 6 + ['테스트 설문']]
    return '<script>var FB_PUBLIC_LOAD_DATA_ = ' + json.dumps(payload) + ';</script>'


def redirect(url, target):
    return HTTPError(url, 302, 'Redirect', {'Location': target}, None)


def catalog(**pricing):
    return json.dumps({'data': [{'id': forms.MODEL, 'pricing': pricing}]})


def generated(body, reason='stop'):
    return json.dumps({'choices': [{'finish_reason': reason, 'message': {'content': body}}]})


class FormTests(unittest.TestCase):
    def setUp(self):
        self.network = self.enterContext(patch.object(forms, 'build_opener',
                                                       side_effect=AssertionError('offline only')))
        self.enterContext(patch.dict(os.environ, {'AI_GATEWAY_API_KEY': 'unit-test-only'}, clear=True))

    def test_strict_canonical_links(self):
        self.assertEqual(forms.canonical(GOOGLE.replace('/forms/', '/forms/u/1/') +
                                         '/?entry.1=old#private'), GOOGLE)
        self.assertEqual(forms.canonical(NAVER + '?x=y'), NAVER)
        for url in (None, 123, [], 'http://forms.gle/abcd1', 'https://docs.google.com.evil.org/',
                    GOOGLE.replace('/viewform', '/formResponse'), GOOGLE + '/extra',
                    GOOGLE.replace('docs', 'foo@docs'), GOOGLE.replace('.com', '.com:443'),
                    GOOGLE.replace('forms/', 'forms/%2E%2E/'), GOOGLE + '?q=' + 'x' * 2100,
                    SHORT + '\\', SHORT + '\n', 'https://[::1'):
            with self.subTest(url=str(url)[:40]), self.assertRaises(forms.Problem):
                forms.canonical(url)

    def test_follow_only_valid_public_redirects(self):
        with patch.object(forms, 'read', side_effect=[redirect(SHORT, GOOGLE + '?entry.4=old'),
                                                       google()]) as get:
            form = forms.scrape(SHORT + '?track=old')
            self.assertEqual(get.call_args_list, [call(SHORT, timeout=8), call(GOOGLE, timeout=8)])
        self.assertEqual(form['url'], GOOGLE)
        self.assertEqual(form['title'], '테스트 설문')
        rows = form['questions']
        self.assertEqual([q['kind'] for q in rows], ['text', 'choice', 'manual', 'text', 'manual', 'manual'])
        self.assertEqual([q['field'] for q in rows], ['11', '', '', '14', '', ''])
        self.assertEqual(rows[1]['options'], ['달력', '일정'])
        self.assertTrue(rows[0]['required'])
        self.assertEqual(rows[2]['page'], 2)
        for dest in ('https://example.invalid/unsafe', 'http://127.0.0.1', '//localhost/',
                     NAVER, SHORT, 'https://accounts.google.com/login'):
            with patch.object(forms, 'read', side_effect=redirect(SHORT, dest)) as get:
                with self.assertRaises(forms.Problem):
                    forms.scrape(SHORT)
                get.assert_called_once()

    def test_naver_public_questions_and_manual_fallback(self):
        data = {'status': 'IN_PROGRESS', 'title': '시민 설문', 'pages': [
            {'questions': [{'title': '의견', 'type': 'LONG_TEXT', 'options': {'required': True}},
                           {'title': '이메일', 'type': 'SHORT_TEXT'}]},
            {'questions': [{'title': '선택', 'type': 'CHOICE', 'items': [{'value': '예'}]}]}]}
        with patch.object(forms, 'read', return_value=json.dumps(data)) as get:
            rows = forms.scrape(NAVER)['questions']
            self.assertEqual([q['kind'] for q in rows], ['text', 'manual', 'choice'])
            self.assertTrue(all(not q['field'] for q in rows))
            self.assertEqual(rows[2]['page'], 2)
            self.assertEqual(forms.prepare(dict(url=NAVER, answers=[ANSWER])),
                             dict(mode='manual', url=NAVER, filled=0, unfilled=1))
            self.assertEqual(get.call_args_list, [call(forms.NAVER_API + 'NabcXYZ/access', timeout=8)] * 2)
        for extra in ({'restricted': True}, {'status': 'CLOSED'}, {'options': {'allowAnonymous': False}}):
            with patch.object(forms, 'read', return_value=json.dumps(data | extra)):
                with self.assertRaises(forms.Problem):
                    forms.scrape(NAVER)

    def test_naver_prepare_uses_only_current_unique_text_metadata(self):
        rows = [
            dict(id=1, title='어떤 점이 좋았나요?', type='SHORT_TEXT'),
            dict(id=2, title='제안 사항', type='LONG_TEXT'),
            dict(id=3, title='이메일 주소', type='SHORT_TEXT'),
            dict(id=4, title='추천 메뉴', type='CHOICE'),
            dict(id=5, title='별도 의견', type='LONG_TEXT', description='개인정보 동의'),
        ]
        doc = dict(url=NAVER, answers=[dict(question=q['title'], field='', answer='즐거웠습니다.')
                                      for q in rows])
        def review(items, saved=doc):
            source = dict(status='IN_PROGRESS', pages=[{'questions': []}, {'questions': items}])
            with patch.object(forms, 'read', return_value=json.dumps(source)) as fetch:
                result = forms.prepare(saved)
                fetch.assert_called_once_with(forms.NAVER_API + 'NabcXYZ/access', timeout=8)
                self.assertEqual(result['url'], NAVER)
                self.assertNotIn('즐거웠습니다', json.dumps(result, ensure_ascii=False))
                return result

        result = review(rows)
        self.assertEqual(result['mode'], 'naver')
        self.assertEqual(result['filled'], 0)
        self.assertEqual(result['matches'], [
            dict(index=i, type=row['type'], qid=str(row['id']), page=2, question=row['title'])
            for i, row in enumerate(rows[:2])
        ])
        renamed = [dict(q, title=q['title']+' 변경') for q in rows]
        self.assertEqual(review(renamed)['mode'], 'manual')
        duplicate = rows + [dict(rows[0], id=15), dict(rows[1], id=16, title='제안  사항')]
        self.assertEqual(review(duplicate)['mode'], 'manual')
        self.assertEqual(review([dict(q, id=2) for q in rows])['mode'], 'manual')
        self.assertEqual(review([dict(q, id=None) for q in rows])['mode'], 'manual')
        self.assertEqual(review(rows, dict(doc, answers=[dict(x, answer='me@example.org')
                                                         for x in doc['answers']]))['mode'], 'manual')
        with patch.object(forms, 'read', side_effect=TimeoutError()):
            self.assertEqual(forms.prepare(doc)['mode'], 'manual')

    def test_closed_malformed_and_oversized(self):
        for raw in ('https://accounts.google.com/login', 'var FB_PUBLIC_LOAD_DATA_ = [null];',
                    google([]), google([ROWS[0]] * 151), google([[1, '손상']])):
            with patch.object(forms, 'read', return_value=raw):
                with self.assertRaises(forms.Problem):
                    forms.scrape(GOOGLE)
        for err in (TimeoutError(), HTTPError(GOOGLE, 403, 'no', {}, None)):
            with patch.object(forms, 'read', side_effect=err):
                self.assertEqual(forms.prepare(dict(url=GOOGLE, answers=[ANSWER])),
                                 dict(mode='manual', url=GOOGLE, filled=0, unfilled=1))
        self.assertEqual(forms.prepare(dict(url='', answers=[ANSWER]))['url'], '')
        with patch.object(forms, 'read', side_effect=TimeoutError()):
            self.assertEqual(forms.prepare(dict(url=SHORT, answers=[ANSWER]))['url'], '')

    def test_prefill_revalidates_every_time_without_sending_answers(self):
        other = dict(question='기타 의견', answer='일정 공유', field='14')
        doc = dict(url=GOOGLE + '?entry.14=old#hidden', answers=[ANSWER, other])
        with patch.object(forms, 'read', side_effect=[google(), google([ROWS[0]])]) as get:
            first, second = forms.prepare(doc), forms.prepare(doc)
            self.assertEqual(get.call_args_list, [call(GOOGLE, timeout=8)] * 2)
        self.assertEqual(first['mode'], 'prefill')
        self.assertEqual(first['url'].split('?')[0], GOOGLE)
        self.assertEqual(parse_qs(urlsplit(first['url']).query),
                         {'usp': ['pp_url'], 'entry.11': [ANSWER['answer']], 'entry.14': ['일정 공유']})
        self.assertEqual((first['filled'], first['unfilled']), (2, 0))
        self.assertEqual((second['filled'], second['unfilled']), (1, 1))
        self.assertNotIn('entry.14', second['url'])

    def test_never_fill_ambiguous_private_or_changed_fields(self):
        for row in (
            dict(field='12', question='선호 항목'), dict(field='13', question='성 명'),
            dict(field='15', question='추가 정보'), dict(field='16', question='파일'),
            dict(question='변경된 문항'), dict(field=''), dict(field='14'), dict(field=11),
            dict(field='11&entry.12'), dict(answer='qa@example.invalid'),
            dict(answer='가' * 1000), dict(answer=''), dict(answer='A' * 1001)
        ):
            with patch.object(forms, 'read', return_value=google()):
                result = forms.prepare(dict(url=GOOGLE, answers=[ANSWER | row]))
                self.assertEqual(result, dict(mode='manual', url=GOOGLE, filled=0, unfilled=1))
        for rows, answers in (
            (ROWS, [ANSWER, ANSWER]), (ROWS + [ROWS[0]], [ANSWER]),
            ([[1, '제안  사항', None, 1, [[11, None, 1]]]], [ANSWER]),
            ([[1, '제안 사항', None, 0, [[11, None, 1, None, [[2, 102]]]]]], [ANSWER])
        ):
            with patch.object(forms, 'read', return_value=google(rows)):
                self.assertEqual(forms.prepare(dict(url=GOOGLE, answers=answers))['filled'], 0)

    def test_restrict_http_method_url_headers_size_and_deadline(self):
        with self.assertRaises(forms.Problem):
            forms.read(GOOGLE, token='fixture', payload=b'x')
        self.network.assert_not_called()
        with patch.object(forms, 'build_opener') as opener:
            response = opener.return_value.open.return_value.__enter__.return_value
            response.status = 200
            response.read1.side_effect = io.BytesIO(b'abcde').read1
            with self.assertRaises(forms.Problem):
                forms.read(GOOGLE, limit=4)
            request = opener.return_value.open.call_args.args[0]
            self.assertEqual(request.get_method(), 'GET')
            self.assertNotIn('Authorization', request.headers)
            self.assertNotIn('Cookie', request.headers)
            opener.assert_called_with(forms.StopRedirect)
            with patch.object(forms.time, 'monotonic', side_effect=[0, 10]):
                with self.assertRaises(TimeoutError):
                    forms.read(GOOGLE, timeout=8)

    def test_private_inputs_and_explicit_consent(self):
        with patch.object(forms, 'read') as get:
            for text in ('성 함', '연 락 처', '개인정보 동의', '비밀\u200b번호', 'Full Name',
                         'e-mail', 'qa＠example.invalid', '010 1234 5678', '０１０-１２３４-５６７８',
                         'https://example.invalid', 'https: //example.invalid', '신청자 주소', '카카오톡 ID'):
                self.assertTrue(forms.sensitive(text), text)
                with self.assertRaises(forms.Problem):
                    forms.draft(DRAFT | dict(notes=text), {})
            for edit in (dict(question=''), dict(notes=' '), dict(context=[]), dict(consent=1),
                         dict(consent=False), dict(notes='a'*501), dict(context='a'*351),
                         dict(question='a'*601), dict(context='01012345678')):
                with self.assertRaises(forms.Problem):
                    forms.draft(DRAFT | edit, {})
            with patch.dict(os.environ, {}, clear=True), self.assertRaises(forms.Problem):
                forms.draft(DRAFT, {'HTTP_AUTHORIZATION': 'fake'})
            get.assert_not_called()

    def test_vercel_runtime_uses_current_platform_oidc_only(self):
        prices = catalog(input=0, output=0)
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(forms.Problem):
                forms.draft(DRAFT, {'HTTP_X_VERCEL_OIDC_TOKEN': 'untrusted-local'})
            os.environ['VERCEL'] = '1'
            for value in ('first-test-proof','rotated-test-proof'):
                with patch.object(forms,'read',side_effect=[prices,generated('달력 보기')]) as get:
                    forms.draft(DRAFT, {'HTTP_X_VERCEL_OIDC_TOKEN': value})
                    self.assertEqual(get.call_args.kwargs['token'], value)

    def test_no_paid_or_unknown_model(self):
        for prices in (dict(input='0.0001', output='0'), dict(input=0, output='1e-500'),
                       dict(input=0), dict(input=False, output=0), dict(input='NaN', output=0)):
            with patch.object(forms, 'read', return_value=catalog(**prices)) as get:
                with self.assertRaises(forms.Problem):
                    forms.draft(DRAFT, {})
                self.assertEqual(get.call_count, 1)

    def test_one_clean_rewrite_uses_original_opinion_and_preserves_the_time_budget(self):
        rejected = '어두운 길에서 주변을 살피는 것이 key가 됩니다.'
        edited = '야간 보행자 안전 수칙을 짧은 영상으로 알려 주시면 좋겠습니다.'
        body = DRAFT | dict(question='SNS에 바라는 점은?', notes='야간 보행자 안전을 short 영상으로 소개')
        results = [catalog(input=0, output=0), generated(rejected), generated(' “'+edited+'” ')]
        with patch.object(forms, 'read', side_effect=results) as get, \
                patch.object(forms.time, 'monotonic', side_effect=[100, 100, 120]):
            self.assertEqual(forms.draft(body, {}), {'draft': edited})
        self.assertEqual(get.call_count, 3)
        requests = [json.loads(c.kwargs['payload']) for c in get.call_args_list[1:]]
        initial, retry = (r['messages'] for r in requests)
        self.assertIn('영문자', retry[0]['content'])
        self.assertNotEqual(initial[0], retry[0])
        self.assertEqual(initial[1:], retry[1:])
        self.assertNotIn(rejected, str(retry))
        self.assertEqual(json.loads(retry[1]['content'])['notes'], body['notes'])
        self.assertEqual(get.call_args.kwargs['timeout'], 33)

    def test_no_foreign_or_structured_draft_even_on_second_attempt(self):
        for mixed in ['핵심은 safety입니다.', 'Ｋｅｙ가 됩니다.', '야간 安全 수칙', '답변: 중요합니다.',
                      '하나. 둘. 셋. 넷.', 'ㄱ'*4, '필요합니다.'*40, '책\u200b상입니다.']:
            with self.subTest(value=mixed), patch.object(forms, 'read', side_effect=[
                    catalog(input=0, output=0), generated(mixed), generated(mixed)]) as get:
                with self.assertRaisesRegex(forms.Problem, '한국어'):
                    forms.draft(DRAFT, {})
                self.assertEqual(get.call_count, 3)

    def test_time_and_privacy_guards_precede_retry(self):
        prices = catalog(input=0, output=0)
        with patch.object(forms, 'read', side_effect=[prices,generated('핵심은 key입니다.')]) as get, \
                patch.object(forms.time, 'monotonic', side_effect=[0, 0, 51]):
            with self.assertRaisesRegex(forms.Problem, '한국어'):
                forms.draft(DRAFT, {})
            self.assertEqual(get.call_count, 2)
        with patch.object(forms, 'read', side_effect=[prices,generated('이메일은 example@example.invalid')]) as get:
            with self.assertRaises(forms.Problem):
                forms.draft(DRAFT, {})
            self.assertEqual(get.call_count, 2)

    def test_korean_spacing_and_numbers_preserved(self):
        reply = '주말에도 오후 3시까지\n  문을 열어 주시면 좋겠어요.'
        with patch.object(forms, 'read', side_effect=[catalog(input=0, output=0),generated(reply)]) as get:
            self.assertEqual(forms.draft(DRAFT, {})['draft'], '주말에도 오후 3시까지 문을 열어 주시면 좋겠어요.')
            self.assertEqual(get.call_count, 2)

    def test_only_visible_input_fields_sent_to_free_model(self):
        prices = catalog(input=0, output='0')
        with patch.object(forms, 'read', side_effect=[prices, generated('달력을 개선해 주세요.')]) as get:
            result = forms.draft(DRAFT | dict(id='not-forwarded', account='ignored'), {})
            self.assertEqual(result, {'draft': '달력을 개선해 주세요.'})
            first, second = get.call_args_list
            self.assertEqual(first.args, (forms.GATEWAY + 'models',))
            self.assertNotIn('token', first.kwargs)
            self.assertEqual(second.args, (forms.GATEWAY + 'chat/completions',))
            self.assertEqual(second.kwargs['token'], 'unit-test-only')
            payload = json.loads(second.kwargs['payload'])
            self.assertEqual(payload['model'], forms.MODEL)
            fields = json.loads(payload['messages'][1]['content'])
            self.assertEqual(fields, {k: DRAFT[k] for k in ('question', 'context', 'notes')})
        for output in (generated('미완성', 'length'), generated('<think>reasoning'),
                       generated('qa@example.invalid'), generated('010-1234-5678')):
            with patch.object(forms, 'read', side_effect=[prices, output]):
                with self.assertRaises(forms.Problem):
                    forms.draft(DRAFT, {})


if __name__ == '__main__':
    unittest.main()
