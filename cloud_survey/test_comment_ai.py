"""Comment assistant contracts. No network, account credentials or posting."""
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent / 'survey-release'))
import comment_ai as ai
from comment_ai import forms

BODY = dict(topic='봄밤 독서 행사', notes='야외에서 시집을 읽고 싶어요', interests='야간 산책',
            consent=True, tone='다정하게', emoji=False)
DRAFTS = ['봄밤에 펼쳐 볼 시집을 벌써 고르고 싶어요.', '시 한 편을 나누며 봄을 느끼고 싶어요!',
          '저녁 산책 길에 잠시 앉아 시집을 읽으면 좋겠어요.']
FREE = dict(id=forms.MODEL, pricing=dict(input=0, output='0'))
CATALOG = json.dumps(dict(data=[FREE]))


def generated(values, reason='stop'):
    text = values if isinstance(values, str) else json.dumps(values, ensure_ascii=False)
    return json.dumps(dict(choices=[dict(finish_reason=reason, message=dict(content=text))]))


class Comments(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {'AI_GATEWAY_API_KEY': 'fake-key'}, clear=True))
        self.enterContext(patch.object(forms, 'build_opener', side_effect=AssertionError('offline')))
        self.read = self.enterContext(patch.object(forms, 'read'))

    def test_no_request_until_explicit_consent_and_validation(self):
        for changes in [
                dict(consent=1), dict(consent=False), dict(topic=' '), dict(topic='가' * 301),
                dict(notes='가' * 301), dict(interests='가' * 151), dict(emoji=1), dict(tone='기타'),
                dict(topic=42), dict(contacts=[]), dict(token='secret'), dict(model='another'),
                dict(topic='이벤트 #축제'), dict(notes='@tag'), dict(notes='＠tag'), dict(notes='＃행사'),
                dict(interests='휴대폰 번호'), dict(notes='０１０ １２３４ ５６７８'),
                dict(notes='010-1234-5678'), dict(notes='user@example.com'),
                dict(topic='https://example.invalid/'), dict(interests='example.co/path'),
                dict(notes='x.yz'), dict(topic='친구\u200b태그'), dict(notes='비밀\u200b번호'),
                dict(notes='token=hello'), dict(notes='sk-' + 'a' * 18)]:
            with self.subTest(keys=list(changes)), self.assertRaises(forms.Problem):
                ai.draft(BODY | changes, {})
        for body in [None, [], {}, dict(consent=True)]:
            with self.assertRaises(forms.Problem):
                ai.validate(body)
        self.read.assert_not_called()

    def test_three_candidates_one_call_with_limited_fields(self):
        self.read.side_effect = [CATALOG, generated(DRAFTS)]
        result = ai.draft(BODY, {'HTTP_COOKIE': 'test-session'})
        self.assertEqual(result, dict(drafts=DRAFTS))
        discovery, generate = self.read.call_args_list
        self.assertEqual(discovery.args, (forms.GATEWAY + 'models',))
        self.assertNotIn('token', discovery.kwargs)
        self.assertEqual(generate.args, (forms.GATEWAY + 'chat/completions',))
        self.assertEqual(generate.kwargs['token'], 'fake-key')
        req = json.loads(generate.kwargs['payload'])
        self.assertEqual(req['model'], forms.MODEL)
        self.assertNotIn('test-session', str(req))
        system, user = req['messages']
        self.assertIn(BODY['tone'], system['content'])
        self.assertEqual(json.loads(user['content']), {k: BODY[k] for k in ai.LIMITS})

    def test_missing_key_and_platform_oidc(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(forms.Problem):
                ai.draft(BODY, {'HTTP_X_VERCEL_OIDC_TOKEN':'not-vercel'})
            self.read.assert_not_called()
            os.environ['VERCEL'] = '1'
            for proof in ('test-one', 'test-two'):
                self.read.side_effect = [CATALOG, generated({'drafts': DRAFTS})]
                ai.draft(BODY, {'HTTP_X_VERCEL_OIDC_TOKEN':proof})
                self.assertEqual(self.read.call_args.kwargs['token'], proof)

    def test_block_paid_missing_or_ambiguous_model(self):
        for entries in ([], [FREE, FREE], [dict(FREE, id='wrong')], [dict(FREE, pricing={'input':0})],
                        [dict(FREE, pricing=dict(input=0, output='1e-500'))],
                        [dict(FREE, pricing=dict(input='0.01', output=0))],
                        [dict(FREE, pricing=dict(input=False, output=0))]):
            self.read.reset_mock()
            self.read.return_value = json.dumps({'data': entries})
            with self.assertRaises(forms.Problem):
                ai.draft(BODY, {})
            self.assertEqual(self.read.call_count, 1)

    def test_no_partial_or_duplicate_drafts_and_bounded_retry(self):
        rejected = generated(['한글과 English가 섞임', *DRAFTS[1:]])
        self.read.side_effect = [CATALOG, rejected, generated(DRAFTS)]
        with patch.object(ai.time, 'monotonic', side_effect=[100,100,120]):
            self.assertEqual(ai.draft(BODY, {})['drafts'], DRAFTS)
        first, retry = [json.loads(c.kwargs['payload']) for c in self.read.call_args_list[1:]]
        self.assertEqual(first['messages'][1], retry['messages'][1])
        self.assertNotIn('English', str(retry))
        self.assertEqual(self.read.call_args.kwargs['timeout'], 33)
        for invalid in [None, DRAFTS[:2], DRAFTS + DRAFTS, [DRAFTS[0], DRAFTS[0] + '!', DRAFTS[1]],
                        [False, *DRAFTS[1:]], '잘못된 형식', ['메인 key', *DRAFTS[1:]],
                        ['팔로우 완료!', *DRAFTS[1:]], ['어제 다녀왔어요.', *DRAFTS[1:]],
                        ['초안 1. 좋은 행사네요.', *DRAFTS[1:]], ['#즐거워요', *DRAFTS[1:]]]:
            self.read.reset_mock()
            self.read.side_effect = [CATALOG, generated(invalid), generated(invalid)]
            with self.assertRaises(forms.Problem):
                ai.draft(BODY, {})
            self.assertEqual(self.read.call_count, 3)

    def test_expired_budget_privacy_and_truncated_response_stop(self):
        self.read.side_effect = [CATALOG, generated('잘못된 형식')]
        with patch.object(ai.time, 'monotonic', side_effect=[1,1,53]), self.assertRaises(forms.Problem):
            ai.draft(BODY, {})
        self.assertEqual(self.read.call_count, 2)
        for response in (generated(DRAFTS, 'length'), generated(['전화번호 01012345678', *DRAFTS[1:]])):
            self.read.reset_mock()
            self.read.side_effect = [CATALOG, response]
            with self.assertRaises(forms.Problem):
                ai.draft(BODY, {})
            self.assertEqual(self.read.call_count, 2)

    def test_quiz_needs_supplied_answer_placed_verbatim_and_not_forwarded(self):
        quiz = dict(BODY, topic='독서 행사 퀴즈', notes='', emoji=True)
        with self.assertRaisesRegex(forms.Problem, '퀴즈'):
            ai.draft(quiz, {})
        self.read.assert_not_called()
        answer = '독서왕'
        self.read.side_effect = [CATALOG, generated(['정답은 가을입니다.', *DRAFTS[1:]]),
                                 generated(DRAFTS)]
        results = ai.draft(dict(quiz, notes=answer), {})['drafts']
        self.assertTrue(all(row.startswith(answer + '\n' + text) and len(row) > len(answer + '\n' + text)
                            for row, text in zip(results, DRAFTS)))
        for call in self.read.call_args_list[1:]:
            self.assertNotIn(answer, str(json.loads(call.kwargs['payload'])))


if __name__ == '__main__':
    unittest.main()
