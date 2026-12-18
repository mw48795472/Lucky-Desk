"""Offline contract between both editors, the session adapter and private RPCs."""
import hashlib
import importlib
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import Mock, patch


class RemoteError(Exception):
    def __init__(self, code):
        self.code = code


def sha(value):
    return hashlib.sha256(value.encode()).hexdigest()


with patch.dict(sys.modules, accounts=SimpleNamespace(mac=sha, digest=sha, valid_token=lambda v:len(v)==64),
                cloud_store=SimpleNamespace(RemoteError=RemoteError)):
    api = importlib.import_module('comment_service')


PREF = dict(instagram='bunny', facebook='https://www.facebook.com/profile.php?id=12345',
            tone='간결하게', interests='여행', friends=['spring'], emoji=True)
DOC = dict(url='https://www.instagram.com/p/Example044', text='봄꽃을 보러 가고 싶어요!', checked=['follow'])
AI = dict(topic='봄나들이', notes='한강의 벚꽃이 기대돼요', interests='산책', tone='다정하게',
          emoji=False, consent=True)


class Comments(unittest.TestCase):
    def setUp(self):
        self.env = dict(HTTP_COOKIE='lb_account=' + 'b'*64, HTTP_X_LUCKY_ACCOUNT='tester')
        self.db = Mock()
        self.db.post.return_value = {'ok':True}
        self.auth = Mock()

    def send(self, action, **kw):
        if action not in ('prefs', 'savePrefs'):
            kw.setdefault('id', 'item-1')
        return api.handle(self.env, dict(action=action, **kw), 'lb_', [], self.auth, lambda:self.db)

    def test_session_and_actor_required(self):
        self.env['HTTP_X_LUCKY_ACCOUNT'] = ''
        self.assertEqual(self.send('prefs')[0], 409)
        self.env['HTTP_COOKIE'] = ''
        self.assertEqual(self.send('load')[0], 401)
        self.db.post.assert_not_called()

    def test_settings_roundtrip_and_isolation(self):
        self.db.post.return_value = dict(rev=1,document=PREF)
        self.assertEqual(self.send('prefs'),(200,dict(rev=1,preferences=PREF)))
        self.assertIsNone(self.db.post.call_args.args[1]['event_id'])
        self.send('savePrefs',rev=0,preferences=dict(PREF,instagram='@Bunny',friends=['@SPRING']))
        self.assertEqual(self.db.post.call_args.args[1]['document'],PREF)
        for changes in [dict(name='김토끼'),dict(instagram='url/name'),dict(tone=None),dict(emoji='true'),
                        dict(facebook='https://www.facebook.com.evil.test/member'),
                        dict(friends=['one','@ONE']),dict(interests='010-0000-0000')]:
            self.assertEqual(self.send('savePrefs',rev=1,preferences=dict(PREF,**changes))[0],422)

    def test_draft_and_checklist(self):
        self.db.post.return_value = dict(rev=3,document=DOC)
        self.assertEqual(self.send('load'),(200,dict(rev=3,document=DOC)))
        status, data = self.send('save',rev=2,document=dict(DOC,url=DOC['url']+'/?igsh=secret'))
        self.assertEqual((status,data),(200,dict(rev=3,document=DOC)))
        self.assertEqual(self.db.post.call_args.args[1]['document'],DOC)
        for changes in [dict(checked=['follow','follow']),dict(checked=['missing']),dict(checked=[1]),
                        dict(text='a'*1001),dict(post=True),dict(url='https://instagram.com/other')]:
            self.assertEqual(self.send('save',rev=2,document=dict(DOC,**changes))[0],422)
        self.db.post.return_value = {'status':409}
        self.assertEqual(self.send('save',rev=1,document=DOC)[0],409)
        self.assertEqual(self.send('save',rev=True,document=DOC)[0],422)

    def test_analyze_without_saving_caption(self):
        code, result = self.send('analyze',source='팔로우하고 친구 두 명 태그 후 기대평을 남겨 주세요.',url=DOC['url'])
        self.assertEqual((code,result['mentions'],result['kind']),(200,2,'기대평'))
        self.assertIsNone(self.db.post.call_args.args[1]['document'])
        self.assertNotIn('태그',str(self.db.post.call_args))

    def test_quota_and_data_minimization(self):
        with patch.object(api.comment_ai,'draft',return_value={'drafts':['가','나','다']}) as model:
            for change in [dict(consent=False),dict(friends=['friend']),dict(notes='@friend'),
                           dict(id=''),dict(account='other'),dict(id=None)]:
                self.assertEqual(self.send('draft',**dict(AI,**change))[0],422)
            self.db.post.assert_not_called()
            for code in (401,422,429):
                self.db.post.return_value = {'status':code}
                self.assertEqual(self.send('draft',**AI)[0],code)
            model.assert_not_called()
            self.db.post.return_value = {'ok':True}
            self.assertEqual(self.send('draft',**AI)[0],200)
            model.assert_called_once_with(AI,self.env)
            rpc,payload=self.db.post.call_args.args
            self.assertTrue(rpc.endswith('lucky_survey'))
            self.assertEqual(payload['operation'],'draft')
            self.assertIsNone(payload['document'])
            self.assertNotIn('한강',str(payload))

    def test_fail_closed(self):
        self.db.post.side_effect=RuntimeError('secret')
        self.assertNotIn('secret',str(self.send('load')))
        self.assertEqual(self.send('publish',url=DOC['url'])[0],422)


if __name__ == '__main__':
    unittest.main()
