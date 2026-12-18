"""Offline service contracts. Test with PYTHONPATH=survey-release python3 -B test_survey_v1_service.py."""
import hashlib
import importlib
from pathlib import Path
import json
import secrets
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch, Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
class RemoteError(Exception):
    def __init__(self, status):
        self.code = status

def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()

fake = SimpleNamespace(mac=sha, digest=sha, valid_token=lambda s: len(s) == 64)
with patch.dict(sys.modules, accounts=fake, cloud_store=SimpleNamespace(RemoteError=RemoteError)):
    api = importlib.import_module('survey_service')

LINK = 'https://docs.google.com/forms/d/e/abcde0123456789/viewform'
ANSWER = {'question':'전시에서 바라는 점은?', 'answer':'안내를 늘려 주세요.', 'field':'42'}
DOC = dict(url=LINK, answers=[ANSWER])
EMPTY = dict(url='', answers=[])

class Survey(unittest.TestCase):
    def setUp(self):
        self.token = secrets.token_hex(32)
        self.env = dict(HTTP_COOKIE='__Host-test-account=' + self.token, HTTP_X_LUCKY_ACCOUNT='tester')
        self.db, self.login = Mock(), Mock()
        self.db.post.return_value = dict(rev=0, document=EMPTY)
        self.login.return_value = self.db, dict(access='owner')

    def call(self, action, status=200, **fields):
        payload=dict(action=action, id='test123', **fields)
        code, data = api.handle(self.env, payload, '__Host-test-', [], self.login, lambda:self.db)
        self.assertEqual(code,status)
        if status!=200:
            self.assertEqual(set(data), {'error'})
        return data

    def test_cookie_and_header_binding(self):
        self.call('load')
        self.db.post.assert_called_once_with('/rest/v1/rpc/lucky_survey',dict(
            operation='load', actor='tester', event_id='test123', expected_rev=None,
            guard=sha('lucky.accounts.rpc.v1'), sid=sha(self.token), document=None))
        self.login.assert_not_called()
        self.env.pop('HTTP_X_LUCKY_ACCOUNT')
        self.call('load',409)
        self.env.clear()
        self.call('load',401)
        self.env.update(HTTP_X_LUCKY_ACCOUNT='@email')
        self.call('load')
        self.assertIsNone(self.db.post.call_args.args[1]['sid'])
        self.assertEqual(self.login.call_args.args[1],'status')
        self.login.return_value=self.db,dict(access='member')
        self.call('load',403)
        self.login.side_effect=RemoteError(401)
        self.call('load',401)

    def test_store_only_answers(self):
        self.db.post.return_value=dict(rev=1,document=DOC)
        query=LINK+'?entry.42=old&tracking=foo#anchor'
        obj=self.call('save',rev=0,document=dict(DOC,url=query))
        self.assertEqual(obj,dict(rev=1,document=DOC))
        self.assertEqual(self.db.post.call_args.args[1]['document'],DOC)
        self.db.post.return_value=dict(rev=2,document=EMPTY)
        self.call('save',rev=1,document=dict(DOC,answers=[]))
        self.assertEqual(self.db.post.call_args.args[1]['document'],EMPTY)

    def test_bad_input_never_stored(self):
        for doc in ([],{},dict(DOC,notes='x'),dict(DOC,url='https://forms.gle/abcabcabc'),
                    dict(DOC,url=''),dict(DOC,answers=[ANSWER,ANSWER]),
                    dict(DOC,answers=[dict(ANSWER,field=str(x),answer='가'*1000) for x in range(1,6)]),
                    dict(DOC,answers=[dict(ANSWER,question='개인정보 동의')]),
                    dict(DOC,answers=[dict(ANSWER,answer='test@example.test')]),
                    dict(DOC,answers=[dict(ANSWER,answer='주소 010-1234-5678')]),
                    dict(DOC,answers=[dict(ANSWER,field='1&entry.2')]),
                    dict(DOC,answers=[dict(ANSWER,notes='x')]),
                    dict(DOC,answers=[dict(ANSWER,answer=' \u0000 ')])):
            self.call('save',422,rev=0,document=doc)
        for rev in (-1,'0',True,None,2**53):
            self.call('save',422,rev=rev,document=DOC)
        self.call('load',422,actor='other')
        self.call('submit',422)
        self.call('prepare',422,rev=1,document=DOC)
        self.db.post.assert_not_called()

    def test_only_checked_revision_can_prefill(self):
        with patch.object(api.forms,'scrape',return_value=dict(
             url=LINK,questions=[dict(field='42',kind='text',title=ANSWER['question'])])) as scrape:
            self.db.post.return_value=dict(status=409)
            self.call('prepare',409,rev=1)
            self.db.post.return_value=dict(rev=2,document=DOC)
            self.call('prepare',409,rev=1)
            scrape.assert_not_called()
            result=self.call('prepare',rev=2)
            self.assertEqual(result['filled'],1)
            self.assertTrue(result['url'].startswith(LINK+'?usp=pp_url&entry.42='))
            scrape.assert_called_once_with(LINK)

    def test_quota_and_consent_before_egress(self):
        prompt=dict(question='건의할 점',notes='날짜별 보기',context='전시회',consent=True)
        with patch.object(api.forms,'draft',return_value={'draft':'날짜별로 보고 싶어요.'}) as draft, \
             patch.object(api.forms,'scrape',return_value={}) as scrape:
            self.call('draft',422,**dict(prompt,consent=False))
            self.call('draft',422,**dict(prompt,notes='user@example.net'))
            self.call('read',422,url='https://invalid.example/')
            self.db.post.assert_not_called()
            for status in [401,403,429]:
                self.db.post.return_value=dict(status=status)
                self.call('draft',status,**prompt)
                self.call('read',status,url=LINK)
            draft.assert_not_called()
            scrape.assert_not_called()
            self.db.post.return_value=dict(ok=True)
            self.call('draft',**prompt)
            draft.assert_called_once_with(prompt,self.env)
            self.assertIsNone(self.db.post.call_args.args[1]['document'])
            self.call('read',url=LINK+'?tracking=old')
            scrape.assert_called_once_with(LINK)

    def test_remote_failure_does_not_leak_data(self):
        self.db.post.side_effect=RuntimeError('private text')
        error=self.call('load',503)
        self.assertNotIn('private text',json.dumps(error))
        self.db.post.side_effect=RemoteError(429)
        self.call('load',429)

if __name__=='__main__':
    unittest.main()
