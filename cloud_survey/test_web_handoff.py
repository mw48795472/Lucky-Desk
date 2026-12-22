"""Run with PYTHONPATH=survey-release. No live account or network."""
import hashlib
import importlib
import re
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


class RemoteError(Exception):
    def __init__(self, code):
        self.code = code


fake = SimpleNamespace(mac=digest, digest=digest, valid_token=lambda s: len(s) == 64)
with patch.dict(sys.modules, accounts=fake, cloud_store=SimpleNamespace(RemoteError=RemoteError)):
    sys.modules.pop('member_session', None)
    api = importlib.import_module('web_handoff')

GUARD = digest('lucky.accounts.rpc.v1')


class Handoff(unittest.TestCase):
    def setUp(self):
        self.env = dict(HTTP_X_LUCKY_ACCOUNT='member', HTTP_COOKIE='lb_account=' + 'c' * 64)
        self.remote = Mock()
        self.login = Mock()
        self.start = Mock(return_value=['lb_account=new; HttpOnly; Secure; SameSite=Lax'])

    def call(self, fields, env=None, start=True):
        return api.handle(self.env if env is None else env, fields, 'lb_', [], self.login, lambda: self.remote,
                          self.start if start else None)

    def test_issue_returns_a_code_and_stores_only_its_digest(self):
        self.remote.post.return_value = {'ok': True}
        status, body, cookies = self.call({'action': 'issue'})
        self.assertEqual((status, cookies), (200, []))
        self.assertTrue(re.fullmatch(r'[A-Za-z0-9_-]{43}', body['code']))
        self.assertEqual(body['expires'], 60)
        sent = self.remote.post.call_args.args[1]
        self.assertEqual(sent, dict(sid=digest('c' * 64), actor='member', guard=GUARD,
                                    operation='issue', code_digest=digest(body['code'])))
        self.assertNotIn(body['code'], str(sent))
        self.assertNotEqual(self.call({'action': 'issue'})[1]['code'], body['code'])

    def test_issue_needs_a_member_session(self):
        self.assertEqual(self.call({'action': 'issue'}, env={})[0], 401)
        self.assertEqual(self.call({'action': 'issue', 'extra': 1})[0], 422)
        self.remote.post.return_value = {'status': 429}
        self.assertEqual(self.call({'action': 'issue'})[0], 429)
        self.remote.post.side_effect = RemoteError(503)
        self.assertEqual(self.call({'action': 'issue'})[0], 503)

    def test_redeem_signs_in_through_the_private_login(self):
        code = 'A' * 43
        self.remote.post.return_value = {'account': 'member'}
        status, body, cookies = self.call({'action': 'redeem', 'code': code}, env={})
        self.assertEqual((status, body), (200, {'ok': True, 'account': 'member'}))
        self.assertEqual(cookies, self.start.return_value)
        self.start.assert_called_once_with('member')
        self.remote.post.assert_called_once_with(api.RPC, dict(
            sid=None, actor=None, guard=GUARD, operation='redeem', code_digest=digest(code)))
        self.login.assert_not_called()

    def test_redeem_rejects_bad_used_or_unwired_codes(self):
        for fields in [{'action': 'redeem'}, {'action': 'redeem', 'code': 'short'},
                       {'action': 'redeem', 'code': 'A' * 42 + '!'}, {'action': 'redeem', 'code': 1},
                       {'action': 'redeem', 'code': 'A' * 43, 'account': 'x'}]:
            self.assertEqual(self.call(fields)[0], 422, fields)
        self.remote.post.assert_not_called()
        self.remote.post.return_value = {'status': 401}
        status, body, cookies = self.call({'action': 'redeem', 'code': 'A' * 43})
        self.assertEqual((status, cookies), (401, []))
        self.assertIn('만료', body['error'])
        self.remote.post.return_value = {'account': 'Bad Name'}
        self.assertEqual(self.call({'action': 'redeem', 'code': 'A' * 43})[0], 503)
        self.remote.post.return_value = {'account': 'member'}
        self.start.return_value = []
        self.assertEqual(self.call({'action': 'redeem', 'code': 'A' * 43})[0], 401)
        self.assertEqual(self.call({'action': 'redeem', 'code': 'A' * 43}, start=False)[0], 503)


if __name__ == '__main__':
    unittest.main()
