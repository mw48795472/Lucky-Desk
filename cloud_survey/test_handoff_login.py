"""Run with PYTHONPATH=survey-release. No live account or network."""
import hashlib
import importlib
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


class RemoteError(Exception):
    def __init__(self, code):
        self.code = code


fake = SimpleNamespace(mac=digest, digest=digest, valid_token=lambda s: len(s) == 64, SESSION_SECONDS=100,
                       call=lambda db, op, **fields: db.account(op, fields))
with patch.dict(sys.modules, accounts=fake, cloud_store=SimpleNamespace(RemoteError=RemoteError)):
    for name in ('member_session', 'web_handoff', 'handoff_login'):
        sys.modules.pop(name, None)
    api = importlib.import_module('handoff_login')

CODE = 'A' * 43


class Database:
    def __init__(self):
        self.calls, self.fail = [], {}
        self.salt, self.code = 'a' * 32, {'account': 'member'}

    def account(self, op, fields):
        self.calls.append((op, fields))
        if op in self.fail:
            raise RemoteError(self.fail[op])
        return {'salt': self.salt, 'verifier': 'v'} if op == 'begin-login' and self.salt else {}

    def post(self, path, body):
        self.calls.append((body['operation'], body))
        return self.code


def cookie(name, value, age):
    return 'Set-Cookie', f'lb_{name}={value}; Max-Age={age}'


class HandoffLogin(unittest.TestCase):
    def setUp(self):
        self.db, self.headers = Database(), []

    def call(self, fields, env=None):
        return api.handle(env or {'HTTP_X_VERCEL_FORWARDED_FOR': '192.0.2.1'}, fields, 'lb_', self.headers,
                          None, lambda: self.db, cookie)

    def redeem(self):
        return self.call({'action': 'redeem', 'code': CODE})

    def test_redeem_opens_a_session_like_a_password_login(self):
        self.assertEqual(self.redeem(), (200, {'ok': True, 'account': 'member'}))
        self.assertEqual([op for op, _ in self.db.calls], ['throttle', 'redeem', 'begin-login', 'login'])
        self.assertEqual(self.db.calls[0][1], dict(client=digest('client:login:192.0.2.1'), action='login'))
        self.assertTrue(all(name == 'Set-Cookie' for name, _ in self.headers))
        account, *cleared = [value for _, value in self.headers]
        token = account.split('=')[1].split(';')[0]
        self.assertRegex(token, '^[a-f0-9]{64}$')
        self.assertEqual(cleared, ['lb_access=; Max-Age=0', 'lb_refresh=; Max-Age=0'])
        # The database gets digests only, and the salt that was just read.
        self.assertEqual(self.db.calls[-1][1], dict(username='member', session=digest(token), salt=self.db.salt))
        self.assertNotIn(token, str(self.db.calls))
        self.assertNotIn(CODE, str(self.db.calls))

    def test_refusals_set_no_cookie(self):
        self.db.code = {'status': 401}
        self.assertEqual(self.redeem()[0], 401)
        self.assertNotIn('begin-login', dict(self.db.calls))
        self.db.code, self.db.salt = {'account': 'member'}, ''
        self.assertEqual(self.redeem()[0], 401)
        self.db.salt = 'b' * 32
        for op, code in [('begin-login', 429), ('login', 403)]:
            self.db.fail = {op: code}
            self.assertEqual(self.redeem()[0], code)
        self.assertEqual(self.headers, [])

    def test_client_limit_stops_before_the_code_is_used(self):
        self.db.fail = {'throttle': 429}
        with self.assertRaises(RemoteError):
            self.redeem()
        self.assertEqual([op for op, _ in self.db.calls], ['throttle'])

    def test_issue_does_not_sign_in(self):
        env = dict(HTTP_X_LUCKY_ACCOUNT='member', HTTP_COOKIE='lb_account=' + 'c' * 64)
        self.db.code = {'ok': True}
        self.assertEqual(self.call({'action': 'issue'}, env)[0], 200)
        self.assertEqual([op for op, _ in self.db.calls], ['issue'])
        self.assertEqual(self.headers, [])


if __name__ == '__main__':
    unittest.main()
