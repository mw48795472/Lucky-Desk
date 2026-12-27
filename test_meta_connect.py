from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from datetime import date

from desk import Desk
import hashtags
import meta_connect
import sns_discovery
import social

APP = {"app_id": "1234567890", "app_secret": "0123456789abcdef0123456789abcdef"}
OLD_FEED = {"enabled": True, "provider": "instagram", "ig_user_id": "111", "account": "brand.one", "token": "OLDTOKEN123"}


class FakeGraph:
    """graph.facebook.com as Luck Bunny calls it: code, long-lived token, then the Pages."""

    def __init__(self, pages=None, fail="", port=8765):
        self.calls = []
        self.port = port
        self.fail = fail
        self.pages = pages if pages is not None else [
            {"name": "럭키 페이지", "instagram_business_account": {"id": "17841400000000001", "username": "lucky.bunny"}}]

    def __call__(self, host, path, *, bearer="", form=None, authorization=""):
        assert host == "graph.facebook.com" and form is None
        parts = urlsplit(path)
        query = {k: v[0] for k, v in parse_qs(parts.query).items()}
        self.calls.append((parts.path, query, bearer))
        if parts.path.endswith("/oauth/access_token"):
            if self.fail == "code" or query["client_secret"] != APP["app_secret"]:
                raise ValueError("API 응답 400 · 권한과 사용 한도를 확인하세요.")
            if query.get("grant_type") == "fb_exchange_token":
                assert query["fb_exchange_token"] == "SHORTTOKEN1"
                return {"access_token": "LONGTOKEN123", "token_type": "bearer", "expires_in": 5184000}
            assert query["code"] == "CODE" and query["redirect_uri"] == meta_connect.redirect(self.port)
            return {"access_token": "SHORTTOKEN1", "token_type": "bearer", "expires_in": 3600}
        if parts.path.endswith("/me/accounts"):
            assert bearer == "LONGTOKEN123"
            return {"data": self.pages}
        raise AssertionError(path)


def write(path, config):
    path.write_text(json.dumps(config), encoding="utf-8")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


class ConnectTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.config = Path(self.tmp.name) / "social.json"
        write(self.config, {"feeds": [OLD_FEED]})
        self.meta = meta_connect.Connect(self.config)

    def tearDown(self):
        self.tmp.cleanup()

    def begin(self, origin="http://127.0.0.1:8765"):
        url = self.meta.start(8765, origin)
        return parse_qs(urlsplit(url).query)["state"][0]

    def test_app_settings(self):
        with self.assertRaisesRegex(ValueError, "먼저"):
            self.meta.start(8765, "http://127.0.0.1:8765")
        with self.assertRaisesRegex(ValueError, "앱 시크릿"):
            self.meta.save_app({"appId": "1234567890", "appSecret": ""})
        with self.assertRaisesRegex(ValueError, "앱 ID"):
            self.meta.save_app({"appId": "abc", "appSecret": APP["app_secret"]})
        self.meta.save_app({"appId": " 1234567890 ", "appSecret": APP["app_secret"], "configId": ""})
        self.meta.save_app({"appId": "1234567890", "appSecret": "", "configId": "998877665"})  # empty keeps the secret
        self.assertEqual(read(self.config)["meta"], dict(APP, config_id="998877665"))
        status = self.meta.status(8765)
        self.assertTrue(status["app"])
        self.assertEqual(status["redirect"], "http://localhost:8765/oauth/meta/callback")
        self.assertNotIn(APP["app_secret"], json.dumps(status))

    def test_login_address(self):
        self.meta.save_app({"appId": APP["app_id"], "appSecret": APP["app_secret"]})
        url = urlsplit(self.meta.start(8765, "http://127.0.0.1:8765"))
        query = parse_qs(url.query)
        self.assertEqual(url.netloc + url.path, f"www.facebook.com/{social.GRAPH}/dialog/oauth")
        self.assertEqual(query["client_id"], [APP["app_id"]])
        self.assertEqual(query["redirect_uri"], ["http://localhost:8765/oauth/meta/callback"])
        self.assertIn("instagram_manage_insights", query["scope"][0])
        self.assertNotIn("app_secret", url.query)
        self.assertGreaterEqual(len(query["state"][0]), 40)
        self.meta.save_app({"appId": APP["app_id"], "appSecret": "", "configId": "998877665"})
        query = parse_qs(urlsplit(self.meta.start(8765, "http://127.0.0.1:8765")).query)
        self.assertEqual(query["config_id"], ["998877665"])
        self.assertNotIn("scope", query)

    def test_connect_one_account(self):
        write(self.config, {"feeds": [OLD_FEED], "meta": APP, "hashtags": {"enabled": True}})
        state = self.begin("http://localhost:8765")
        graph = FakeGraph()
        with patch("social.request_json", graph), patch("meta_connect.now", return_value=social.now().replace(
                year=2026, month=12, day=27)):
            back = self.meta.finish(f"{meta_connect.CALLBACK}?code=CODE&state={state}", 8765, "http://127.0.0.1:8765")
        self.assertEqual(back, "http://localhost:8765")
        self.assertEqual([c[0].rsplit("/", 1)[-1] for c in graph.calls], ["access_token", "access_token", "accounts"])
        saved = read(self.config)
        self.assertEqual(saved["meta"]["token"], "LONGTOKEN123")
        self.assertEqual(saved["meta"]["ig_user_id"], "17841400000000001")
        self.assertEqual(saved["meta"]["expires"], "2027-02-25")
        self.assertNotIn("token", saved["feeds"][0])  # The feed follows the connection now.
        feeds = social.configured_feeds(saved)
        self.assertEqual(feeds["인스타그램 · brand.one"][1]["token"], "LONGTOKEN123")
        self.assertEqual(hashtags.configured(saved)["base"], ("17841400000000001", "LONGTOKEN123"))
        status = self.meta.status(8765, today=date(2027, 2, 20))
        self.assertEqual(status["connected"]["username"], "lucky.bunny")
        self.assertEqual(status["connected"]["days"], 5)
        self.assertEqual(status["notice"], "@lucky.bunny 계정을 연결했어요.")
        self.assertEqual(self.meta.status(8765)["notice"], "")  # Shown once.
        self.assertNotIn("LONGTOKEN123", json.dumps(status))
        # The same return again is refused: a state is good once.
        with patch("social.request_json", side_effect=AssertionError):
            self.assertEqual(self.meta.finish(f"{meta_connect.CALLBACK}?code=CODE&state={state}", 8765,
                                              "http://127.0.0.1:8765"), "http://127.0.0.1:8765")
        self.assertIn("다시", self.meta.notice)

    def test_refused_returns(self):
        write(self.config, {"feeds": [OLD_FEED], "meta": APP})
        with patch("social.request_json", side_effect=AssertionError):
            self.meta.finish(f"{meta_connect.CALLBACK}?code=CODE&state=guess", 8765, "http://127.0.0.1:8765")
            self.assertIn("다른 곳", self.meta.notice)
            state = self.begin()
            self.meta.finish(f"{meta_connect.CALLBACK}?error=access_denied&error_reason=user_denied&state={state}",
                             8765, "")
            self.assertEqual(self.meta.notice, "Facebook 연결을 취소했어요.")
            state = self.begin()
            with patch("meta_connect.monotonic", return_value=10 ** 9):
                self.meta.finish(f"{meta_connect.CALLBACK}?code=CODE&state={state}", 8765, "")
            self.assertIn("시간", self.meta.notice)
        state = self.begin()
        with patch("social.request_json", FakeGraph(fail="code")):
            self.meta.finish(f"{meta_connect.CALLBACK}?code=CODE&state={state}", 8765, "")
        self.assertIn("앱 시크릿", self.meta.notice)
        state = self.begin()
        with patch("social.request_json", FakeGraph(pages=[{"name": "인스타 없는 페이지"}])):
            self.meta.finish(f"{meta_connect.CALLBACK}?code=CODE&state={state}", 8765, "")
        self.assertIn("찾지 못했어요", self.meta.notice)
        self.assertEqual(read(self.config)["feeds"][0]["token"], "OLDTOKEN123")  # Nothing changed.

    def test_pick_among_accounts_and_forget(self):
        write(self.config, {"feeds": [OLD_FEED], "meta": APP})
        pages = [{"name": "A", "instagram_business_account": {"id": "1001", "username": "first.shop"}},
                 {"name": "B", "instagram_business_account": {"id": "1002", "username": "second.shop"}},
                 {"name": "C", "instagram_business_account": {"id": "1002", "username": "second.shop"}},
                 {"name": "D", "instagram_business_account": {"id": "x", "username": "bad"}}]
        state = self.begin()
        with patch("social.request_json", FakeGraph(pages=pages)):
            self.meta.finish(f"{meta_connect.CALLBACK}?code=CODE&state={state}", 8765, "")
        status = self.meta.status(8765)
        self.assertEqual([a["username"] for a in status["choices"]], ["first.shop", "second.shop"])
        self.assertIsNone(status["connected"])
        self.assertNotIn("token", read(self.config)["meta"])  # Nothing saved until one is picked.
        with self.assertRaisesRegex(ValueError, "시간"):
            self.meta.pick("9999")
        self.meta.pick("1002")
        self.assertEqual(read(self.config)["meta"]["username"], "second.shop")
        self.assertEqual(self.meta.status(8765)["choices"], [])
        self.meta.forget()
        saved = read(self.config)
        self.assertEqual(saved["meta"], APP)  # The app stays, the token goes.
        self.assertEqual(social.configured_feeds(saved), {})  # Feeds wait for the next connection.
        self.assertIsNone(social.instagram_base(saved))

    def test_follow_and_ask_use_the_connection(self):
        write(self.config, {"feeds": [], "meta": dict(APP, ig_user_id="1001", username="lucky.bunny",
                                                      token="LONGTOKEN123")})
        name = sns_discovery.follow(self.config, "instagram", "brand.two")
        self.assertEqual(name, "인스타그램 · brand.two")
        saved = read(self.config)
        self.assertEqual(saved["feeds"], [{"provider": "instagram", "enabled": True, "account": "brand.two"}])
        self.assertEqual(social.configured_feeds(saved)[name][1]["ig_user_id"], "1001")
        events = [dict(steps="인스타 @brand.three 팔로우", closed=False), dict(steps="인스타 @brand.three 팔로우", closed=False)]
        self.assertEqual(sns_discovery.ask(events, [], [], instagram=False), [])
        self.assertEqual(sns_discovery.ask(events, [], [], instagram=True)[0]["account"], "brand.three")

    def test_feeds_without_connection_keep_old_rules(self):
        # No meta key: an Instagram feed without a token is still a mistake to report.
        with self.assertRaisesRegex(ValueError, "토큰"):
            social.configured_feeds({"feeds": [{"enabled": True, "provider": "instagram", "account": "a.b"}]})
        self.assertEqual(social.instagram_base({"feeds": [OLD_FEED]}), ("111", "OLDTOKEN123"))
        with self.assertRaises(ValueError):
            write(self.config, {"feeds": [], "meta": "x"})
            social.settings(self.config)


class ServerTests(unittest.TestCase):
    def test_button_round_trip(self):
        from server import Handler
        import rag
        with TemporaryDirectory() as tmp:
            config = Path(tmp) / "social.json"
            write(config, {"feeds": [OLD_FEED]})
            server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            server.db = Desk(Path(tmp) / "test.sqlite3")
            server.answers = rag.LocalAnswers()
            port = server.server_port
            worker = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
            worker.start()
            connect = meta_connect.Connect(config)

            def call(fields):
                connection = HTTPConnection("127.0.0.1", port, timeout=5)
                connection.request("POST", "/api/sns", json.dumps(fields).encode(), {"Content-Type": "application/json"})
                response = connection.getresponse()
                body = json.loads(response.read())
                connection.close()
                return response.status, body

            try:
                with patch("social.CONFIG", config), patch("meta_connect.CONNECT", connect):
                    status, body = call({"action": "metaApp", "appId": APP["app_id"], "appSecret": APP["app_secret"]})
                    self.assertEqual(status, 200)
                    self.assertTrue(body["app"])
                    self.assertNotIn(APP["app_secret"], json.dumps(body))
                    status, body = call({"action": "metaStart"})
                    state = parse_qs(urlsplit(body["url"]).query)["state"][0]
                    # Facebook sends the browser back across sites to localhost.
                    connection = HTTPConnection("127.0.0.1", port, timeout=5)
                    with patch("social.request_json", FakeGraph(port=port)):
                        connection.request("GET", f"{meta_connect.CALLBACK}?code=CODE&state={state}",
                                           headers={"Host": f"localhost:{port}", "Sec-Fetch-Site": "cross-site"})
                        response = connection.getresponse()
                        response.read()
                    connection.close()
                    self.assertEqual(response.status, 303)
                    self.assertEqual(response.getheader("Location"), f"http://127.0.0.1:{port}/#sns/setup")
                    self.assertEqual(read(config)["meta"]["username"], "lucky.bunny")
                    self.assertTrue(server.db.instagram)
                    self.assertEqual(server.db.social_feeds["인스타그램 · brand.one"][1]["token"], "LONGTOKEN123")
                    status, body = call({"action": "meta"})
                    self.assertEqual(body["connected"]["username"], "lucky.bunny")
                    self.assertNotIn("LONGTOKEN123", json.dumps(body))
                    status, body = call({"action": "suggest"})
                    self.assertEqual(body["follow"], ["instagram"])
                    status, body = call({"action": "metaForget"})
                    self.assertIsNone(body["connected"])
                    self.assertFalse(server.db.instagram)
                    # Other cross-site GETs stay refused.
                    connection = HTTPConnection("127.0.0.1", port, timeout=5)
                    connection.request("GET", "/api/data", headers={"Sec-Fetch-Site": "cross-site"})
                    self.assertEqual(connection.getresponse().status, 403)
                    connection.close()
            finally:
                server.shutdown()
                server.server_close()
                worker.join(3)


if __name__ == "__main__":
    unittest.main()
