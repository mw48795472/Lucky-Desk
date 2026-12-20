"""Personal PC link worker tests with no network."""
from io import BytesIO
import json
from pathlib import Path
import re
import subprocess
from unittest import TestCase
from unittest.mock import patch
from urllib.error import HTTPError

import pc_worker as pc
from pc_link_rules import allowed_destination
from test_entry_directory import EVENT, FORM


JOB = '0f19db08-03d2-42c3-ae3f-b3d14b072b8c'
NOTICE = dict(EVENT, state='open', closed=False, id='item1')
CLAIM = dict(ok=True, id='item1', event=NOTICE, jobId=JOB)
OK = dict(ok=True)


class Response(BytesIO):
    status = 200

    def __init__(self, data):
        super().__init__(json.dumps(data).encode())


class PcWorkerTests(TestCase):
    def setUp(self):
        self.client = self.enterContext(patch('pc_worker.build_opener')).return_value
        self.enterContext(patch('socket.getaddrinfo', side_effect=AssertionError('unexpected network')))
        self.calls = []

    def login(self, *answers, user='tester', actor='tester'):
        queue = iter([OK, dict(account=actor), *answers])

        def send(req, timeout):
            self.assertEqual(req.get_header('Origin'), pc.ORIGIN)
            self.assertEqual(req.get_header('Content-type'), 'application/json')
            self.assertEqual(timeout, 30)
            self.assertTrue(req.full_url.startswith(pc.ORIGIN+'/api/cloud?op='))
            self.assertNotIn('passphrase', req.full_url)
            self.calls.append((req.full_url.split('=')[-1], json.loads(req.data),
                               req.get_header('X-lucky-account')))
            return Response(next(queue))

        self.client.open.side_effect = send
        return pc.Worker(user, 'passphrase', source_only=True)

    def test_account_bound_session_and_verified_completion(self):
        worker = self.login(OK, CLAIM, OK, OK, OK, OK)
        self.assertEqual(self.calls[0], ('sign-in', dict(username='tester', password='passphrase'), None))
        self.assertEqual(self.calls[1], ('data', {}, None))
        worker.connect()
        result = dict(state='verified', url=FORM, provider='source', hops=1)
        with patch('pc_worker._bounded', return_value=result) as discover:
            self.assertEqual(worker.process_one(), dict(id='item1', jobId=JOB, result=result))
            self.assertIsNone(worker.process_one())
            discover.assert_called_once_with(NOTICE, True)
        worker.close()
        worker.close()
        key = self.calls[2][1]['worker']
        self.assertRegex(key, r'^[a-f0-9]{64}$')
        for op, body, account in self.calls[2:]:
            self.assertEqual(account, 'tester')
            self.assertNotIn('passphrase', str(body))
            if op == 'pc':
                self.assertEqual(body['worker'], key)
        self.assertEqual(self.calls[4][1], dict(worker=key, action='complete', jobId=JOB, result=result))
        self.assertEqual(self.calls[-2][1]['action'], 'disconnect')
        self.assertEqual(self.calls[-1][0], 'logout')
        with self.assertRaises(pc.WorkerError):
            worker.connect()

    def test_email_bound_and_no_forward_after_session_change(self):
        worker = self.login(dict(account='other'), user='TEST@example.org', actor='em'+'f'*30)
        self.assertEqual(self.calls[0][0], 'password-login')
        self.assertEqual(self.calls[0][1]['email'], 'test@example.org')
        with self.assertRaises(pc.WorkerError):
            worker.request('data')
        with self.assertRaises(pc.WorkerError):
            worker.request('../signin')
        with self.assertRaises(pc.WorkerError):
            self.login(OK, actor='other')

    def test_rejects_wrong_event_before_network(self):
        worker = self.login(OK, dict(CLAIM, id='different'))
        worker.connect()
        with patch('pc_worker._bounded', side_effect=AssertionError), self.assertRaises(pc.WorkerError):
            worker.process_one()

    def test_no_redirect_or_server_errors_echoed(self):
        self.assertIsNone(pc.NoRedirect().redirect_request(None, None, 307, '', {}, 'https://other.example'))
        self.client.open.side_effect = HTTPError('unknown', 401, 'private', {}, BytesIO(b'private'))
        with self.assertRaises(pc.WorkerError) as raised:
            pc.Worker('tester', 'private')
        self.assertEqual(raised.exception.code, 401)
        self.assertNotIn('private', str(raised.exception))

    def test_source_only_no_model_and_no_sensitive_result(self):
        data = dict(status='offline', verified=FORM, links=[{'url':'other'}], labels=['memo'],
                    web=dict(provider='source', hops=1))
        with patch('rag.ready', side_effect=AssertionError), patch('event_agent.discover_cloud', return_value=data) as call:
            self.assertEqual(pc._discover(NOTICE, True), dict(state='verified', url=FORM, provider='source', hops=1))
            self.assertFalse(call.call_args.args[2])
        self.assertEqual(pc._summary(dict(data, verified=''))['state'], 'review')
        self.assertEqual(pc._summary(dict(data, verified='', links=[]))['state'], 'offline')
        for url in (FORM+'?token=x', 'https://example.com/post', 'https://localhost/a', '//evil', 1):
            summary = pc._summary(dict(data, verified=url))
            self.assertEqual(summary['state'], 'review')
            self.assertNotIn('url', summary)

    def test_deadline_and_safe_child_import(self):
        with patch('subprocess.run', side_effect=subprocess.TimeoutExpired([], 145)) as run:
            self.assertEqual(pc._bounded(NOTICE, True)['state'], 'error')
            self.assertLess(run.call_args.kwargs['timeout'], 180)
        # Real subprocess exits on a rejected event before any external call.
        self.assertEqual(pc._bounded(dict(NOTICE, closed=True), True)['state'], 'error')

    def test_same_destination_formats_as_private_rpc(self):
        sql = (Path(__file__).parent/'cloud_survey/survey-release/pc_links.sql').read_text()
        regex = re.search(r"coalesce\(result->>'url',''\) !~ '([^']+)'", sql).group(1)
        for url in (FORM,'https://www.instagram.com/news/p/abcd/', 'https://forms.gle/defgh',
                    'https://docs.google.com/forms/d/e/abcdefghijkL/viewform',
                    'https://bizformplus.kakao.com?formId=MA-1', 'https://www.youtube.com/watch?v=abcdefghijk',
                    'https://blog.naver.com/official/44', 'https://x.com/test/status/1234',
                    'https://www.facebook.com/team/posts/12', FORM+'?secret=1', FORM+'\n', FORM+'#answer',
                    'https://www.facebook.com/../posts/12', 'http://example.org'):
            sql_accept = bool(re.fullmatch(regex, url) and not re.search(r'/[.][.]?/', url))
            self.assertEqual(allowed_destination(url), sql_accept, url)


class CloudWorkerTests(TestCase):
    def setUp(self):
        self.client = self.enterContext(patch('pc_worker.build_opener')).return_value
        self.sent = []

    def answer(self, *replies):
        queue = iter(replies)

        def send(req, timeout):
            self.assertEqual(req.full_url, pc.ORIGIN + '/api/cloud?op=pc')
            self.assertIsNone(req.get_header('Cookie'))
            self.sent.append((json.loads(req.data), req.get_header('X-lucky-cloud-key')))
            return Response(next(queue))

        self.client.open.side_effect = send

    def test_needs_a_long_key(self):
        with self.assertRaises(pc.WorkerError):
            pc.CloudWorker('short')

    def test_claims_any_account_job_and_completes_with_the_key(self):
        self.answer(CLAIM, OK, OK)
        worker = pc.CloudWorker('k' * 40)
        with patch('pc_worker._bounded', return_value=dict(state='review', provider='ollama', hops=0,
                                                         why='original=skip search=ok')) as run:
            done = worker.process_one()
            self.assertEqual((done['state'], done['why']), ('review', 'original=skip search=ok'))
            self.assertIsNone(worker.process_one())
        run.assert_called_once_with(NOTICE, False, explain=True)
        self.assertNotIn('why', self.sent[1][0]['result'])
        self.assertEqual([s[0]['action'] for s in self.sent], ['cloud-claim', 'cloud-complete', 'cloud-claim'])
        self.assertEqual(self.sent[1][0]['jobId'], JOB)
        self.assertEqual({s[1] for s in self.sent}, {'k' * 40})

    def test_lost_lease_is_not_fatal_but_wrong_key_is(self):
        worker = pc.CloudWorker('k' * 40)
        conflict = HTTPError(pc.ORIGIN, 409, 'conflict', {}, BytesIO())
        self.client.open.side_effect = [Response(CLAIM), conflict]
        with patch('pc_worker._bounded', return_value=dict(state='error', provider='source', hops=0)):
            self.assertEqual(worker.process_one()['state'], 'error')
        self.client.open.side_effect = [HTTPError(pc.ORIGIN, 401, 'denied', {}, BytesIO())]
        with self.assertRaises(pc.WorkerError) as err:
            worker.process_one()
        self.assertEqual(err.exception.code, 401)


class ExplainTests(TestCase):
    def test_reason_codes_carry_no_notice_text_or_links(self):
        why = pc._explain(dict(original='unavailable', search='ok', status='done', links=['https://a.example/x'],
                               web=dict(state='error', reason='Model Error!', blocked=True), title='비밀 제목'))
        self.assertEqual(why, 'original=unavailable search=ok status=done web=error reason=modelerror links=1 blocked')
        self.assertNotIn('example', why)
