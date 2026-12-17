"""Offline end-to-end MCP, desktop, and public-link checks."""
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch
from urllib.parse import quote

import collect
from desk import Desk
import event_agent as agent
import mcp_agent
import mcp_server
import mcp_web as web
import server
from test_entry_directory import EVENT, FORM, POST


class NavigationTests(TestCase):
    def test_redirect_refresh_and_explicit_form_stop_before_submission(self):
        reader = Mock()
        reader.get.side_effect = [(302, "https://bit.ly/city", ""),
                                  (200, "", '<meta http-equiv="Refresh" content="0; URL=https://city.kr/news/23">'),
                                  (200, "", f'<a href="https://city.kr/share">공유</a><a href="{FORM}">설문 참여</a>')]
        self.assertEqual(web.walk(EVENT, EVENT["url"], reader), (FORM, 3, False))
        self.assertEqual([call.args[0] for call in reader.get.call_args_list],
                         [EVENT["url"], "https://bit.ly/city", "https://city.kr/news/23"])

    def test_forms_and_post_never_requested(self):
        reader = Mock()
        wrapped = "https://l.instagram.com/?u=" + quote(FORM)
        self.assertEqual(web.walk(EVENT, wrapped, reader)[0], FORM)
        self.assertEqual(web.walk(EVENT, POST, reader)[0], "")
        event = dict(EVENT, platform="인스타그램", steps="댓글")
        self.assertEqual(web.walk(event, POST, reader)[0], POST)
        reader.get.assert_not_called()

    def test_no_loop_ambiguous_forms_or_executed_script(self):
        for status in [(302, EVENT["url"], ""),
                       (200, "", f'<a href="{FORM}">참여</a><a href="{FORM}2">응모</a>'),
                       (200, "", f'<script>location.href="{FORM}"</script>'), (403, "", "")]:
            reader = Mock()
            reader.get.return_value = status
            self.assertFalse(web.walk(EVENT, EVENT["url"], reader)[0])
            self.assertEqual(reader.get.call_count, 1)
        reader = Mock()
        reader.get.side_effect = [(302, "https://bit.ly/path"+str(i), "") for i in range(10)]
        self.assertFalse(web.walk(EVENT, EVENT["url"], reader)[0])
        self.assertEqual(reader.get.call_count, web.MAX_HOPS)

    def test_private_endpoints_and_credentials_rejected_on_every_hop(self):
        for value in ("https://127.0.0.1/path", "https://[::1]/", "http://example.org/",
                      "https://user:pw@example.org/path", "https://example.org:8888/path",
                      "https://www.eventhouse.kr/login/index.php", "https://example.org/%6Cogin",
                      "https://freeticket.co.kr/go/10", "https://example.org/path?token=x",
                      "https://example.org/api/participate", "https://example.org/submit"):
            reader = Mock()
            reader.get.return_value = (302, value, "")
            with self.subTest(value=value), self.assertRaises(ValueError):
                web.walk(EVENT, EVENT["url"], reader)
            self.assertEqual(reader.get.call_count, 1)
        for ip in ("127.0.0.1", "10.0.0.1", "169.254.169.254", "::1", "::ffff:127.0.0.1", "fc00::2"):
            with patch("socket.getaddrinfo", return_value=[(0, 0, 0, "", (a,443)) for a in ("8.8.8.8", ip)]), \
                    patch("socket.create_connection") as connect, self.assertRaises(ValueError):
                web.request("example.org", "/robots.txt", 200)
            connect.assert_not_called()

    def test_robots_block_halts_navigation(self):
        with patch("mcp_web.request", return_value=(200, "", "User-agent: *\nDisallow: /")) as request:
            with self.assertRaises(ValueError):
                web.Reader().get("https://city.kr/notice")
            request.assert_called_once_with("city.kr", "/robots.txt", 128_000)

    def test_search_and_challenge(self):
        html = f'<a href="//duckduckgo.com/l/?uddg={quote(FORM)}" class="result__a">공식 <b>이벤트</b></a>'
        self.assertEqual(mcp_server.duck_results(html), [dict(link=FORM, title="공식 이벤트")])
        with self.assertRaises(ValueError):
            mcp_server.duck_results('<form id="challenge-form">인증</form>')
        with patch.dict("os.environ", {"LUCKY_OLLAMA_API_KEY":"mock-key"}), \
                patch("mcp_server.build_opener") as opener:
            opener.return_value.open.return_value.__enter__.return_value.read.return_value = json.dumps(
                dict(results=[dict(title="공식", url=FORM)])).encode()
            self.assertEqual(agent.web_provider("ready"), "ollama")
            self.assertEqual(mcp_server.search("ollama", None, "공개 검색어")[0]["link"], FORM)
            req = opener.return_value.open.call_args.args[0]
            self.assertEqual(req.full_url, "https://ollama.com/api/web_search")
            self.assertNotIn(b"mock-key", req.data)


class IntegrationTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Desk(Path(tmp.name)/"test.sqlite3")
        self.db.update_feed(collect.HOUSE, [EVENT])
        self.key = self.db.events()[0]["id"]
        self.db.mark(dict(id=self.key, state="open", memo="PRIVATE_MEMO"))

    def test_real_stdio_and_session_scoping(self):
        with mcp_agent.Client(self.db.path) as client:
            self.assertEqual(set(client.tools), {"list_events", "web_search", "follow_link"})
            data = client.call("list_events", keyword="테스트")
            self.assertEqual(data["events"][0]["event_id"], self.key)
            self.assertNotIn("PRIVATE_MEMO", str(data))
            with self.assertRaises(ValueError):
                client.call("follow_link", ref=1, url=FORM)
            self.db.mark(dict(id=self.key, state="entered"))
            with self.assertRaises(ValueError):
                client.call("web_search", event_id=self.key, focus="form")
        self.assertIsNotNone(client.process.poll())

    def test_bad_request_and_uninitialized_tools(self):
        out = StringIO()
        mcp_server.serve(None, StringIO('{\n{"jsonrpc":"2.0","method":"tools/list","id":2}\n'), out)
        self.assertEqual([json.loads(s)["error"]["code"] for s in out.getvalue().splitlines()], [-32700, -32601])

    def test_freeticket_detail_takes_priority_without_provider(self):
        ticket = dict(EVENT, source=collect.TICKET, key="test", url="https://freeticket.co.kr/deal/test/")
        self.db.update_feed(collect.TICKET, [ticket])
        key = next(e["id"] for e in self.db.events() if e["source"] == collect.TICKET)
        with patch("collect.TicketDetails.lookup", return_value=("found", {FORM})), patch("mcp_server.search") as search:
            result = mcp_server.Session(self.db.path).start(key,"form")
        search.assert_not_called()
        self.assertEqual(result["direct"], FORM)

    def test_untrusted_model_calls_do_not_become_urls(self):
        tool = next(t for t in mcp_server.TOOLS if t["name"] == "follow_link")
        for fn in [dict(name="follow_link", arguments=args) for args in
                   ({"url":FORM}, {"ref":0}, {"ref":True}, {"ref":1,"url":FORM})] + [dict(name="other",arguments={"ref":1})]:
            with patch("agent_tools.chat", return_value=dict(tool_calls=[dict(function=fn)])), self.assertRaises(ValueError):
                mcp_agent.choose(tool, EVENT, [1], [dict(ref=1)])

    def mock_chat(self, body, timeout):
        self.assertNotIn("PRIVATE_MEMO", str(body))
        self.assertNotIn(FORM, str(body))
        if body.get("tools"):
            fn = body["tools"][0]["function"]
            self.assertNotIn("event_id", fn["parameters"]["properties"])
            args = {"focus":"form"} if fn["name"] == "web_search" else {"ref":1}
            return dict(tool_calls=[dict(function=dict(name=fn["name"], arguments=args))])
        return dict(content=json.dumps(dict(candidate=1,steps=["설문"])))

    def run_mock(self, response, key="", blocked=False):
        # Keep the actual subprocess, MCP dispatch, URL checks and SQLite writes.
        script = self.db.path.parent/"mock.py"
        script.write_text(f"""import sys
sys.path.insert(0,{str(mcp_agent.SERVER.parent)!r})
import mcp_web, mcp_server
def search(*args):
    if {blocked!r}: raise ValueError
    return [dict(title="테스트시청 설문",link={FORM!r})]
mcp_server.search=search
mcp_web.Reader.get=lambda self, url: {response!r}
mcp_server.serve(mcp_server.Session(mcp_server.Path(sys.argv[-1])),sys.stdin,sys.stdout)
""",encoding="utf8")
        with patch("mcp_agent.SERVER",script), patch("rag.ready",return_value=True), \
                patch("agent_tools.chat",side_effect=self.mock_chat):
            agent.run(self.db,key,mode="web")
        return self.db.events(self.key)[0]

    def test_verified_source_redirect_survives_read_and_manual_override(self):
        event = self.run_mock((302,FORM,""), self.key)
        self.assertEqual((event["directKind"],event["directUrl"]), ("web",FORM))
        self.assertEqual(event["analysis"]["web"]["hops"],1)
        self.assertEqual(agent.status(self.db)["done"],1)
        self.db.set_destination(dict(id=self.key, end=event["end"], url=FORM+"alt"))
        self.assertEqual(self.db.events()[0]["directKind"], "saved")
        with self.assertRaises(ValueError):
            agent.run(self.db,self.key,mode="web")

    def test_search_only_form_needs_review_and_no_background_web(self):
        event = self.run_mock((302,"/login/index.php",""))
        self.assertNotIn("directUrl",event)
        result = event["analysis"]
        self.assertEqual(result["web"]["state"],"review")
        self.assertEqual(result["links"][0]["url"], FORM)
        self.assertEqual(result["selected"],1)
        with self.assertRaises(ValueError):
            agent.run(self.db,mode="web",scheduled=True)

    def test_stop_batch_on_challenge_and_no_model(self):
        self.db.update_feed(collect.HOUSE,[EVENT,dict(EVENT,key="b")])
        self.run_mock((302,"/login/index.php",""),blocked=True)
        self.assertEqual(agent.status(self.db)["done"],1)
        self.assertIn("검색 제한",agent.status(self.db)["message"])
        with patch("rag.ready",return_value=False), patch("mcp_agent.Client") as client:
            agent.run(self.db,mode="web")
            client.assert_not_called()
        self.assertIn("Ollama 연결 대기",agent.status(self.db)["message"])

    def test_reuse_desktop_and_open_new_session(self):
        with patch("sys.argv",["server.py","--ollama"]), patch("rag.ollama",return_value={}), \
                patch("rag.ready",return_value=True), patch("subprocess.Popen") as process, \
                patch("server.ThreadingHTTPServer") as httpd, patch("server.Desk"), \
                patch("server.signin.configured", return_value=None), patch("webbrowser.open_new_tab") as tab:
            server.main()
            process.assert_not_called()
            tab.assert_called_once_with("http://127.0.0.1:8765/#agent/web")
            httpd.return_value.serve_forever.assert_called_once()
