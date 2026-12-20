"""Private link API regression tests, no remote access."""
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from test_survey_v1_service import fake, RemoteError
with patch.dict(sys.modules, accounts=fake, cloud_store=SimpleNamespace(RemoteError=RemoteError)):
    import pc_link_service as pc


FORM = 'https://form.naver.com/response/abcdef1234'
JOB = 'ab101ab1-9000-4444-bbbb-444444444444'


class PcLinks(unittest.TestCase):
    def setUp(self):
        self.db = Mock()
        self.db.post.return_value = {'ok': True}
        self.env = {'HTTP_COOKIE': 'lb_account=' + 'e'*64, 'HTTP_X_LUCKY_ACCOUNT': 'tester'}
        self.auth = Mock(side_effect=AssertionError('expected account session'))

    def call(self, fields):
        return pc.handle(self.env, fields, 'lb_', [], self.auth, lambda: self.db)[0]

    def test_reject_unknown_fields_and_unsupported_target(self):
        for fields in (None, {'action':'list'}, {'action':'queue','id':'a','url':FORM},
                       {'action':'queue','id':True}, {'action':'claim','worker':'x'}):
            self.assertEqual(self.call(fields), 422)
        for value in ['http://localhost', FORM + '?entry.1=abc', FORM + '#secret', FORM + '/redirect']:
            self.assertEqual(self.call(dict(action='complete', jobId=JOB, worker='a'*64,
                                            result=dict(url=value, state='verified'))), 422)
        self.db.post.assert_not_called()

    def test_no_cross_session_and_safe_rpc_fields(self):
        self.assertEqual(self.call(dict(action='queue', id='ev1')), 200)
        payload = self.db.post.call_args.args[1]
        self.assertEqual(payload['event_id'],'ev1')
        self.assertEqual(payload['actor'],'tester')
        self.assertNotIn('e'*64, str(payload))
        self.assertEqual(self.call(dict(action='complete', jobId=JOB, worker='a'*64,
                                        result=dict(url=FORM,state='verified'))), 200)
        self.assertNotIn('a'*64, str(self.db.post.call_args))
        self.db.post.return_value = {'status':409}
        self.assertEqual(self.call(dict(action='queue', id='ev1')), 409)
        self.env.clear()
        self.assertEqual(self.call(dict(action='queue', id='ev1')), 401)

    def test_cloud_worker_needs_the_server_key_and_no_session(self):
        key = 'k' * 40
        env = {'HTTP_X_LUCKY_CLOUD_KEY': key}
        run = lambda fields, e=env: pc.handle(e, fields, 'lb_', [], self.auth, lambda: self.db)[0]
        with patch.dict(pc.os.environ, {}, clear=True):
            self.assertEqual(run({'action': 'cloud-claim'}), 401)  # not configured on the server
        with patch.dict(pc.os.environ, {'LUCKY_CLOUD_WORKER_KEY': key}):
            for wrong in ({}, {'HTTP_X_LUCKY_CLOUD_KEY': 'x' * 40}, {'HTTP_X_LUCKY_CLOUD_KEY': key + 'x'}):
                self.assertEqual(run({'action': 'cloud-claim'}, wrong), 401)
            for bad in ({'action': 'cloud-claim', 'worker': 'a' * 64}, {'action': 'cloud-x'},
                        {'action': 'cloud-complete', 'jobId': JOB, 'result': dict(url='https://evil.com/', state='verified')},
                        {'action': 'cloud-complete', 'jobId': 'nope', 'result': dict(state='review')}):
                self.assertEqual(run(bad), 422)
            self.db.post.assert_not_called()
            self.assertEqual(run({'action': 'cloud-claim'}), 200)
            path, payload = self.db.post.call_args.args
            self.assertEqual(path, pc.CLOUD_RPC)
            self.assertEqual(payload['operation'], 'claim')
            self.assertNotIn(key, str(payload))
            self.assertEqual(run({'action': 'cloud-complete', 'jobId': JOB, 'result': dict(url=FORM, state='verified')}), 200)
            self.assertEqual(self.db.post.call_args.args[1]['job_id'], JOB)
            self.db.post.return_value = {'status': 409}
            self.assertEqual(run({'action': 'cloud-claim'}), 409)
        self.auth.assert_not_called()

    def test_attach_only_to_matching_visible_events(self):
        rows = [dict(id=k, source='프리티켓', state='open') for k in 'abcd']
        rows[1].update(directKind='saved',directUrl='private')
        rows[2]['closed']=True
        data = dict(events=rows, account='tester')
        self.db.post.return_value=dict(connected=False,lastSeen='2026-12-18',
            jobs=[dict(id=k,url=FORM if k!='d' else 'http://localhost/',state='verified') for k in 'abcde'])
        pc.attach(data,dict(self.env,HTTP_X_LUCKY_ACCOUNT='other'),'lb_',[],self.auth,lambda:self.db)
        self.db.post.assert_not_called()
        pc.attach(data,dict(HTTP_COOKIE=self.env['HTTP_COOKIE']),'lb_',[],self.auth,lambda:self.db)
        self.assertEqual(rows[0]['directUrl'], FORM)
        self.assertEqual(rows[0]['directKind'], 'pc')
        self.assertEqual(rows[1]['directUrl'], 'private')
        self.assertNotIn('directUrl',rows[2])
        self.assertNotIn('directUrl',rows[3])
        self.assertEqual([x['id'] for x in data['pcLinks']['jobs']], ['a'])

    def test_pc_failure_keeps_original_feed(self):
        data = dict(account='tester',events=[])
        self.db.post.side_effect=RemoteError(503)
        pc.attach(data,self.env,'lb_',[],self.auth,lambda:self.db)
        self.assertNotIn('pcLinks', data)
        self.assertEqual(self.call(dict(action='connect',worker='a'*64)), 503)
