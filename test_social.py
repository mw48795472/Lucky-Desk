import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from desk import Desk
import signin
import social


class SocialTests(unittest.TestCase):
    def test_link_normalization(self):
        for host, platform in [("www.instagram.com/p/abcd","인스타그램"), ("www.facebook.com/test/posts/12","페이스북"),
                               ("twitter.com/hello/status/3","X"), ("blog.naver.com/myblog/12","네이버"),
                               ("pf.kakao.com/_abc/3","카카오톡")]:
            item = social.clip({"url":"https://"+host+"?utm_source=a","text":"경품 행사"})
            self.assertNotIn("utm_",item["url"])
            self.assertEqual(item["platform"],platform)
        for url in ["https://facebook.com.evil.example/1","http://127.0.0.1:8765/","file:///test",
                    "https://x.com/messages/123","https://x.com/abc?access_token=j","https://x.com:4321/a",
                    "https://www.instagram.com/accounts/login/","https://mail.naver.com/inbox"]:
            with self.assertRaises(ValueError):
                social.clip({"url":url})

    def test_default_is_off(self):
        config = social.settings(Path(__file__).with_name("social.example.json"))
        self.assertFalse(social.configured_feeds(config))
        self.assertIsNone(signin.configured(config, 8765))
        with self.assertRaises(ValueError):
            signin.configured({"login":{"enabled":True}},8765)
        with self.assertRaises(ValueError):
            social.configured_feeds({"feeds":[dict(provider="x", enabled=True, account="12", token="fake-token")]})

    def test_collectors_are_scheduled_only(self):
        feeds = [dict(provider="x", enabled=True, account="123", token="fake-token", allow_paid=True),
                 dict(provider="instagram", enabled=True, ig_user_id="55", account="user", token="fake-token"),
                 dict(provider="facebook", enabled=True, account="444", token="fake-token")]
        replies = [{"data":[{"id":"100","text":"이벤트 경품 드려요"},{"id":"101","text":"일상"}]},
                   {"business_discovery":{"media":{"data":[{"id":"45","permalink":"https://www.instagram.com/p/xyz",
                                                             "caption":"응모 이벤트"}]}}},
                   {"data":[{"id":"444_999","message":"댓글 이벤트","permalink_url":"https://facebook.com/a/posts/999"}]}]
        with TemporaryDirectory() as tmp, patch("desk.download",return_value=[]), patch("social.request_json",side_effect=replies) as request:
            db=Desk(Path(tmp)/"test.sqlite3")
            db.social_feeds = social.configured_feeds({"feeds":feeds})
            db.refresh()
            request.assert_not_called()
            result = db.refresh(scheduled=True)
            self.assertEqual(result["failed"],[])
            self.assertEqual(db.status()["unread"],3)
            self.assertNotIn("fake-token",str(db.events())+str(db.feeds()))
            self.assertNotIn("경품 드려요", str(db.events()))
            db.refresh(scheduled=True)
            self.assertEqual(request.call_count,3)

    def test_oauth_profiles_and_state(self):
        for p in signin.PROVIDERS:
            login = signin.configured({"login":dict(provider=p,enabled=True,client_id="test",client_secret="sample")},8765)
            link, flow = login.start()
            args = parse_qs(urlsplit(link).query)
            self.assertEqual("code_challenge" in args, p=="x")
            callback = login.callback+"?code=example&state="+args["state"][0]
            headers={"Cookie":flow.split(";")[0]}
            with self.assertRaises(ValueError):
                login.finish(callback,{})
            result = {"id":"my-id"}
            if p in ("naver","x"):
                result = {"response" if p=="naver" else "data":result}
            with patch("signin.request_json",side_effect=[{"access_token":"fake"},result]):
                self.assertEqual(login.finish(callback,headers),("my-id",None))
            self.assertFalse(login.sessions)
            with self.assertRaises(ValueError):
                login.finish(callback,headers)
            login.cfg["owner_id"]="different"
            link, flow = login.start()
            callback=login.callback+"?code=example&state="+parse_qs(urlsplit(link).query)["state"][0]
            with patch.object(login,"identity",return_value="my-id"), self.assertRaises(ValueError):
                login.finish(callback,{"Cookie":flow.split(";")[0]})
            self.assertFalse(login.sessions)
