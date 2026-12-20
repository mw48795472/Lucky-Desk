"""Offline end-to-end MCP, desktop, and public-link checks."""
from hashlib import sha256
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
from test_entry_directory import EVENT, FORM, PAGE, POST, ROW


class NavigationTests(TestCase):
    def test_reader_charges_network_work_without_inference_delays(self):
        reader = web.Reader()
        with patch.object(reader, "_get", return_value=None) as get, \
                patch("mcp_web.time.monotonic", side_effect=[0, 5, 150, 210]):
            reader.get(EVENT["url"])
            reader.get(EVENT["url"])
            with self.assertRaises(TimeoutError):
                reader.get(EVENT["url"])
            self.assertEqual(get.call_count, 2)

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

    def test_only_exact_house_tls_missing_page_can_be_a_soft_404(self):
        redirect = (302, "http://www.eventhouse.kr/404.html", "")
        body = "<html><strong>죄송합니다! 원하는 파일을 찾을 수 없습니다.</strong></html>".ljust(595)
        allowed = (200, "", body)
        self.enterContext(patch.object(web, "HOUSE_MISSING_SHA256", sha256(body.encode()).hexdigest()))
        with patch.object(web, "request", side_effect=[redirect, allowed, (302, FORM, "")]) as request:
            self.assertEqual(web.Reader().get(EVENT["url"]), (302, FORM, ""))
            self.assertEqual(request.call_args_list[1].args, (web.HOUSE, "/404.html", 4096))
        for injected in ("User-agent: *", "Disallow: /", "challenge", "X"):
            altered = body[:-len(injected)] + injected
            with self.subTest(injected=injected), patch.object(web, "request", side_effect=[
                    redirect, (200, "", altered)]) as request, self.assertRaises(ValueError):
                web.Reader().get(EVENT["url"])
            self.assertEqual(request.call_count, 2)
        for url, first in (("https://city.kr/notice", redirect),
                           (EVENT["url"], (302, "http://www.eventhouse.kr/404.html?other", "")),
                           (EVENT["url"], allowed)):
            with patch.object(web, "request", return_value=first) as request, self.assertRaises(ValueError):
                web.Reader().get(url)
            request.assert_called_once()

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
        with patch.dict("os.environ", {"LUCKY_TAVILY_API_KEY": "tvly-mock", "LUCKY_OLLAMA_API_KEY": "mock-key"}), \
                patch("mcp_server.build_opener") as opener:
            opener.return_value.open.return_value.__enter__.return_value.read.return_value = json.dumps(
                dict(query="q", results=[dict(title="공식", url=FORM, content="응모", score=0.9)])).encode()
            self.assertEqual(agent.web_provider("ready"), "tavily")
            self.assertEqual(mcp_server.search("tavily", None, "공개 검색어"),
                             [dict(title="공식", link=FORM, description="응모")])
            req = opener.return_value.open.call_args.args[0]
            self.assertEqual(req.full_url, "https://api.tavily.com/search")
            self.assertEqual(req.get_header("Authorization"), "Bearer tvly-mock")
            self.assertNotIn(b"tvly-mock", req.data)
            self.assertEqual(json.loads(req.data)["query"], "공개 검색어")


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
                mcp_agent.choose(tool, EVENT, [1], [dict(ref=1, title="공지")])

    def test_constrained_output_rejects_invalid_choices(self):
        tool = next(t for t in mcp_server.TOOLS if t["name"] == "follow_link")
        for raw in ('{"ref":0}', '{"ref":true}', '{"ref":"1"}', '{"ref":1,"extra":0}',
                    '{"ref":1,"ref":1}', '[]', 'null', '{}', 'not json'):
            with self.subTest(raw=raw), patch("agent_tools.chat", return_value=dict(content=raw)), \
                    self.assertRaises(mcp_agent.ModelError):
                mcp_agent.choose(tool, EVENT, [1], [dict(ref=1, title="공지")])

    def mock_chat(self, body, timeout):
        self.assertNotIn("PRIVATE_MEMO", str(body))
        self.assertNotIn(FORM, str(body))
        self.assertNotIn("tools", body)
        props = body["format"]["properties"]
        if "focus" in props or "ref" in props:
            self.assertNotIn("event_id", props)
            self.assertFalse(body["format"]["additionalProperties"])
            self.assertEqual(body["options"]["num_predict"], 32)
            self.assertLessEqual(timeout, 120)
            args = {"focus":"form"} if "focus" in props else {"ref":1}
            return dict(content=json.dumps(args))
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

    def test_rotated_source_control_invalidates_only_automatic_links(self):
        event = self.run_mock((302, FORM, ""), self.key)
        self.assertEqual(event["directUrl"], FORM)
        self.db.update_feed(collect.HOUSE, [dict(EVENT, url=EVENT["url"].replace("-abc", "-new"))])
        fresh = self.db.events(self.key)[0]
        self.assertNotIn("directUrl", fresh)
        self.assertNotIn("analysis", fresh)
        self.assertFalse(agent.still_eligible([fresh], event, "web"))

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


class CloudDiscoveryTests(TestCase):
    def setUp(self):
        self.event = dict(EVENT, id="evt-123", state="open", closed=False,
                          memo="NEVER_SEND", directUrl="https://never.example/path",
                          analysis={"verified":"https://never.example/old"})
        self.config = None, {}, "missing"
        self.reader = self.enterContext(patch.object(web.Reader, "get"))
        self.search = self.enterContext(patch.object(mcp_server, "search", return_value=[]))
        self.chat = self.enterContext(patch.object(agent.ai, "chat"))
        self.enterContext(patch.object(collect, "robots"))
        self.enterContext(patch("entry_directory.time.sleep"))
        self.fetch = self.enterContext(patch.object(collect, "fetch", return_value='{"events":[{}]}'))
        self.enterContext(patch("sqlite3.connect", side_effect=AssertionError("cloud opened SQLite")))
        self.enterContext(patch("socket.getaddrinfo", side_effect=AssertionError("unexpected network")))

    def test_offline_source_redirect_accepts_public_forms_only(self):
        google = "https://docs.google.com/forms/d/e/abcdefghijkl/viewform"
        for form, short in [(google, "https://forms.gle/abcdefg"), (FORM, "https://naver.me/abcdefg")]:
            self.reader.reset_mock()
            self.reader.side_effect = [(302, short, ""), (301, form+"?utm_source=track", "")]
            result = agent.discover_cloud(self.event, self.config, False)
            self.assertEqual((result["verified"], result["status"]), (form, "offline"))
            self.assertEqual(result["web"]["hops"], 2)
            self.assertEqual([call.args[0] for call in self.reader.call_args_list], [EVENT["url"], short])
            self.assertNotIn("NEVER_SEND", str(result))
        for url in ("https://other.example/path", google+"?entry.23=hidden", FORM+"?token=hidden",
                    "https://127.0.0.1/", "https://naver.me/path/to/raw"):
            self.reader.reset_mock()
            self.reader.side_effect = [(302, url, "")]
            self.assertFalse(agent.discover_cloud(self.event, self.config, False)["verified"])
            self.reader.assert_called_once_with(EVENT["url"])
        self.search.assert_not_called()
        self.chat.assert_not_called()

    def test_cloud_network_requires_live_public_bound_event(self):
        for override in (dict(closed=True), dict(state="entered"), dict(end="2000-02-01"),
                         dict(source="직접 등록"), dict(directKind="saved"), dict(id=[]),
                         dict(url="https://other.example/path"), dict(url="https://www.eventhouse.kr/login")):
            with self.subTest(override=override), self.assertRaises(ValueError):
                agent.discover_cloud(dict(self.event, **override), self.config, True)
        self.reader.assert_not_called()
        self.search.assert_not_called()
        self.chat.assert_not_called()

    def test_nullable_optional_notice_fields(self):
        self.reader.return_value = (302, FORM, "")
        event = dict(self.event, details=None, announcement=None, until=None, winners=None, prize=None)
        self.assertEqual(agent.discover_cloud(event, self.config, False)["verified"], FORM)
        for key in ("title", "host", "id", "end", "url", "closed", "state"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                agent.discover_cloud(dict(event, **{key: None}), self.config, False)
        self.reader.assert_called_once_with(EVENT["url"])

    def test_bound_tools_never_load_or_forward_private_snapshot(self):
        self.reader.return_value = (302, FORM, "")
        self.chat.side_effect = [
            dict(content=json.dumps({"focus":"form"})),
            dict(content=json.dumps(dict(candidate=1,steps=["설문"])))]
        result = agent.discover_cloud(self.event, self.config, True)
        self.assertEqual((result["status"], result["verified"]), ("matched", FORM))
        for private in ("evt-123", "NEVER_SEND", "never.example"):
            self.assertNotIn(private, str(self.chat.call_args_list)+str(self.search.call_args_list)+str(result))
        bound = mcp_server.BoundClient(self.event, self.config)
        with self.assertRaises(ValueError):
            bound.call("list_events", keyword="")
        with self.assertRaises(ValueError):
            bound.call("web_search", event_id="another", focus="form")

    def test_model_and_search_failures_are_distinct(self):
        from pc_worker import _summary
        for error, reason in [(TimeoutError(), "model_timeout"), (ValueError(), "model_error")]:
            self.chat.side_effect = error
            result = _summary(agent.discover_cloud(self.event, self.config, True))
            self.assertEqual(result, dict(state="error", provider=reason, hops=0))
        self.search.assert_not_called()
        self.chat.side_effect = None
        self.chat.return_value = dict(content='{"focus":"form"}')
        self.search.side_effect = ValueError("challenge")
        self.reader.side_effect = ValueError("restricted")
        result = _summary(agent.discover_cloud(self.event, self.config, True))
        self.assertEqual(result, dict(state="error", provider="search_blocked", hops=0))

    def test_model_timeout_during_final_assessment_does_not_suggest_review(self):
        from pc_worker import _summary
        self.reader.return_value = (302, FORM, "")
        self.chat.side_effect = [dict(content='{"focus":"form"}'), TimeoutError()]
        result = _summary(agent.discover_cloud(self.event, self.config, True))
        self.assertEqual(result, dict(state="error", provider="model_timeout", hops=0))

    def test_scoped_search_binds_only_selected_official_article(self):
        from pc_worker import _summary
        page = "https://incheonport.tistory.com/12345"
        event = dict(self.event, host="인천항만공사", details="인천항 SNS 만족도 조사",
                     platform="인스타그램", steps="인스타그램 설문 제출", winners=100)
        self.search.return_value = [
            dict(link=page+".bad", title="reject"), dict(link=FORM, title="ignore"),
            dict(link="https://incheonport.tistory.com.attacker.test/126", title="reject"),
            dict(link=page, title="공식 설문")]
        self.chat.side_effect = [dict(content='{"focus":"form"}'), dict(content='{"ref":1}')]
        with patch("entry_directory.Directory.find", side_effect=AssertionError("skipped official check")), \
                patch("official_forms.verify", return_value=FORM) as verify:
            result = _summary(agent.discover_cloud(event, self.config, True))
        self.assertEqual(result, dict(state="verified", provider="duck", hops=2, url=FORM))
        self.assertTrue(self.search.call_args.args[-1].startswith("site:incheonport.tistory.com "))
        self.assertEqual(verify.call_args.args[1], page)
        self.assertEqual(self.chat.call_count, 2)
        self.assertNotIn("attacker", str(self.chat.call_args_list))
        self.reader.assert_not_called()

    def test_ticket_source_does_not_follow_saved_or_stale_links(self):
        ticket = dict(self.event, source=collect.TICKET, url="https://freeticket.co.kr/deal/sample/")
        with patch.object(collect.TicketDetails, "lookup", return_value=("found", {FORM})):
            for online in (False, True):
                result = agent.discover_cloud(ticket, self.config, online)
                self.assertEqual(result["verified"], FORM)
                self.assertEqual(result["web"]["provider"], "source")
        with patch.object(collect.TicketDetails, "lookup", return_value=("found", {FORM, FORM+"other"})):
            for online in (False, True):
                result = agent.discover_cloud(ticket, self.config, online)
                self.assertFalse(result["verified"])
                self.assertEqual(result["original"], "multiple")
        self.fetch.assert_not_called()
        self.chat.assert_not_called()
        self.search.assert_not_called()
        self.reader.assert_not_called()

    def test_fresh_directory_precedes_login_and_model_in_both_modes(self):
        event = dict(self.event, directory=dict(page=ROW["page"], verified=ROW["lastVerifiedAt"],
                                                url=FORM+"forged"))
        index = json.dumps({"events": [ROW]})
        self.fetch.side_effect = [index, PAGE, index, PAGE.replace(FORM, FORM+"fresh")]
        for online, target in ((False, FORM), (True, FORM+"fresh")):
            result = agent.discover_cloud(event, self.config, online)
            self.assertEqual((result["verified"], result["web"]["provider"]), (target, "directory"))
        self.assertEqual([call.args[0] for call in self.fetch.call_args_list],
                         [agent.entry_directory.INDEX, ROW["page"]] * 2)
        self.chat.assert_not_called()
        self.search.assert_not_called()
        self.reader.assert_not_called()

    def test_directory_conflict_never_opens_eventhouse_login(self):
        self.reader.return_value = (302, "/login/index.php", "")
        self.fetch.side_effect = [json.dumps({"events": [ROW]}), PAGE.replace("~ 5.28", "~ 5.29")]
        result = agent.discover_cloud(self.event, self.config, False)
        self.assertFalse(result["verified"])
        self.reader.assert_called_once_with(EVENT["url"])
        self.search.assert_not_called()
        self.chat.assert_not_called()

    def test_embedded_and_labelled_forms_are_extracted_without_fetching_them(self):
        google = "https://docs.google.com/forms/u/2/d/e/abcdefghijkl/viewform"
        final = google.replace("u/2/", "")
        for markup in (f'<iframe src="{google}?embedded=true"></iframe>',
                       f'<button data-url="{google}">설문 참여</button>',
                       f'응모 양식 {google}'):
            self.reader.reset_mock()
            self.reader.return_value = (200, "", f'<a href="/notice">이벤트</a>{markup}')
            self.assertEqual(web.walk(EVENT, EVENT["url"], web.Reader()), (final, 1, False))
            self.reader.assert_called_once_with(EVENT["url"])
        for bad in (f'<iframe src="{google}"></iframe><a href="{FORM}">응모</a>',
                    f'<a href="{google}?entry.23=hidden">참여</a>',
                    f'<a href="{FORM}" hidden>응모</a>'):
            self.reader.return_value = (200, "", bad)
            self.assertFalse(web.walk(EVENT, EVENT["url"], web.Reader())[0])

    def test_rerun_cannot_reuse_stale_selection_or_digest(self):
        old = dict(links=[dict(url=FORM, title='후보')], selected=1, status="review", labels=["설문"],
                   candidateKey="old", search="found", keywords=["old"])
        client = mcp_server.BoundClient(self.event, self.config)
        for state, retained, search in (("error", old["links"], "error"), ("ok", [], "empty")):
            with patch.object(mcp_agent, "discover", return_value=({"state":state}, [], "")):
                result = agent.analyze(dict(self.event, analysis=old), self.config, True, web_client=client)
            self.assertEqual((result["links"], result["selected"], result["search"]), (retained, 0, search))
            self.assertFalse(result["candidateKey"])
            self.assertFalse(result["verified"])
