"""Run with PYTHONPATH=survey-release. No live account or network."""
import hashlib
import importlib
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
    api = importlib.import_module('member_profile')


class Profile(unittest.TestCase):
    def setUp(self):
        self.env = dict(HTTP_X_LUCKY_ACCOUNT='member', HTTP_COOKIE='lb_account='+'c'*64)
        self.remote = Mock()
        self.login = Mock()
        self.response = dict(rev=1, name='봄토끼', phone='01000000000')
        self.remote.post.return_value = self.response
        self.save = dict(action='save', rev=0, name=' 봄토끼 ', phone='010-0000-0000')

    def request(self, **fields):
        return api.handle(self.env, fields, 'lb_', [], self.login, lambda: self.remote)

    def test_first_save_and_load(self):
        self.assertEqual(self.request(**self.save), (200, self.response))
        identity = dict(sid=digest('c'*64), actor='member', guard=digest('lucky.accounts.rpc.v1'))
        self.remote.post.assert_called_once_with(api.RPC, dict(
            identity, operation='save', full_name='봄토끼', phone_number='01000000000', expected_rev=0))
        self.remote.post.return_value = dict(self.response, private='unexpected metadata')
        self.assertEqual(self.request(action='load'), (200, self.response))
        self.remote.post.assert_called_with(api.RPC, dict(identity, operation='load'))
        self.login.assert_not_called()

    def test_partial_and_removed(self):
        for pair in [('', ''), ("O'Neil", ''), ('', '02-000-0000'), ('김 민수', '031 000 0000')]:
            self.assertEqual(self.request(**dict(self.save, name=pair[0], phone=pair[1]))[0], 200)
        self.assertEqual(self.remote.post.call_args.args[1]['phone_number'], '0310000000')

    def test_reject_unsafe_or_implicit_updates(self):
        for changes in [dict(rev=False), dict(rev=-1), dict(rev=2**53), dict(action='load'),
                        dict(actor='other'), dict(name='X\n'), dict(name='가'*41), dict(name='<!--'),
                        dict(name='12'), dict(name=['x']), dict(name='\u200d'), dict(phone=True),
                        dict(phone='010-123'), dict(phone='-'), dict(phone='0100000000x'),
                        dict(phone='011111111111'),dict(phone='0101234\n1234')]:
            self.assertEqual(self.request(**dict(self.save, **changes))[0], 422, changes)
        self.assertEqual(self.request(action='save', name='', rev=1)[0], 422)
        self.assertEqual(self.request(action='load', id='somebody')[0], 422)
        self.remote.post.assert_not_called()

    def test_session_and_owner(self):
        self.env['HTTP_COOKIE'] = ''
        self.assertEqual(self.request(action='load')[0], 401)
        self.env['HTTP_X_LUCKY_ACCOUNT'] = '@email'
        self.login.return_value = self.remote, {'access':'member'}
        self.assertEqual(self.request(action='load')[0], 403)
        self.remote.post.assert_not_called()
        self.login.return_value = self.remote, {'access':'owner'}
        self.assertEqual(self.request(action='load'), (200, self.response))
        self.assertIsNone(self.remote.post.call_args.args[1]['sid'])

    def test_conflict_and_remote_errors_do_not_echo_contacts(self):
        for response, code in [(dict(status=409),409), (dict(status=401),401), (None,503),
                               (dict(status=500),503), (dict(rev=True),503)]:
            self.remote.post.return_value=response
            self.assertEqual(self.request(**self.save)[0], code)
        for exc in [RuntimeError('봄토끼'), RemoteError(503)]:
            self.remote.post.side_effect = exc
            code, body = self.request(**self.save)
            self.assertEqual(code, 503)
            self.assertNotIn('봄토끼', str(body))


if __name__ == '__main__':
    unittest.main()
