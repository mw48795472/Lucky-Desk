"""Offline checks for public event discovery and user-initiated search links."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, quote, urlsplit

import agent_tools as ai
import collect
import destinations
import discovery
import event_agent
from desk import Desk

URL = "https://freeticket.co.kr/deal/%EC%B6%95%EC%A0%9C-2099/"
UNTIL = "2099-05-29T00:00:00+09:00"
RULES = "User-agent: *\nAllow: /\nDisallow: /go/\nDisallow: /api/"
POST = "https://www.instagram.com/p/flower"
ACTION = f'<a href="{POST}/?igsh=abc">공식 페이지에서 참여 <span>↗</span></a>'
EVENT = dict(collect.listing(collect.TICKET, "key", "꽃축제 커피 경품", "2099-05-28",
                            host="축제재단", steps="꽃길 퀴즈 정답 입력 → 댓글", link=URL),
             source=collect.TICKET, until=UNTIL, platform="인스타그램", sns=True)


def page(body):
    return (f'<article class="deal detail" data-deal="축제-2099" data-ends="{UNTIL}">{body}</article>'
            '<article class="deal deal-row"><a href="https://ads.example.com/next">응모하기</a></article>')


class DiscoveryTests(unittest.TestCase):
    def test_extract_explicit_targets_without_visiting_redirects(self):
        form = "https://form.naver.com/response/ABC_123"
        wrapped = "https://l.instagram.com/?u=" + quote(form, safe="")
        with patch("collect.fetch", side_effect=AssertionError("unexpected visit")):
            for prefix in ("https://www.google.com/url?url=", "https://www.google.co.kr/url?q=",
                           "https://www.youtube.com/redirect?q=", "https://l.facebook.com/l.php?u="):
                self.assertEqual(destinations.normalize(prefix + quote(wrapped, safe="")), form)
            self.assertEqual(destinations.normalize("https://youtu.be/123456789_A?si=tracking"),
                             "https://www.youtube.com/watch?v=123456789_A")
            self.assertEqual(destinations.normalize("https://blog.naver.com/PostView.naver?blogId=city&logNo=12345"),
                             "https://blog.naver.com/city/12345")
        with patch("collect.fetch", side_effect=[RULES, page(ACTION.replace(POST, wrapped))]) as fetch:
            event = dict(EVENT, steps="프로필 링크에서 네이버 폼 응모")
            self.assertEqual(discovery.original(event, collect.TicketDetails()), ("found", form))
            self.assertEqual(fetch.call_count, 2)

    def test_intermediaries_and_ambiguous_wrappers_are_not_destinations(self):
        wrapped = "https://l.facebook.com/l.php?u="
        for url in ("https://linktr.ee/city", "https://link.inpock.co.kr/city", "https://bit.ly/abcdef",
                    "https://naver.me/abcde", "https://litt.ly/city", "https://blog.naver.com/city",
                    "https://blog.naver.com/PostList.naver?blogId=city", "https://threads.net/@city",
                    "https://pf.kakao.com/_city", "https://site.org/%72edirect?to=123",
                    "https://site.org/click?returnUrl=https%3A%2F%2Fexample.org", "https://forms.gle/unresolved",
                    "https://www.google.com/url?url=https://bit.ly/abc", wrapped + "javascript:alert(1)",
                    "https://form.naver.com.example.org/response/123456", "https://docs.google.com.example.org/form",
                    wrapped + quote(POST) + "&u=" + quote(POST), wrapped + "https://127.0.0.1/form",
                    wrapped + quote(POST + "?token=secret"), "https://l.facebook.com.evil.org/l.php?u=x"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                destinations.normalize(url)

    def test_intermediate_only_detail_still_tries_verified_directory(self):
        event = dict(EVENT, steps="인스타그램 프로필 링크의 구글폼에 응답")
        form = "https://docs.google.com/forms/d/e/abc123456789012345/viewform"
        for url in (POST, "https://linktr.ee/city", "https://www.instagram.com/city"):
            with patch("collect.fetch", side_effect=[RULES, page(ACTION.replace(POST, url))]), \
                    patch("entry_directory.Directory.find", return_value=dict(url=form)) as find:
                result = event_agent.analyze(event, (None, {}, "missing"), False,
                                             directory=event_agent.entry_directory.Directory())
                self.assertEqual((result["original"], result["verified"]), ("directory", form))
                find.assert_called_once()

    def test_survey_steps_distinguish_announcements_from_responses(self):
        google = "https://docs.google.com/forms/d/e/123456789abcde/viewform"
        naver = "https://form.naver.com/response/ABC_123"
        for steps in ("설문 접속 후 제출", "설문 13문항 응답", "프로필에서 설문에 참여", "구글 설문지 작성"):
            event = dict(EVENT, steps=steps)
            self.assertEqual(destinations.choose_entry(event, [POST, google]), ("found", google))
        self.assertEqual(destinations.choose_entry(dict(EVENT, steps="구글 설문지 작성"), [naver]), ("mismatch", ""))
        self.assertEqual(destinations.choose_entry(dict(EVENT, steps="플랫폼 소개 글에 댓글"), [POST]),
                         ("found", POST))

    def test_only_matched_official_entry(self):
        state = collect.TicketDetails()
        decoration = ('<button data-go="133">공식 페이지에서 참여</button>'
                      '<a href="https://calendar.google.com/event">구글</a>'
                      '<a data-go-for="announce" href="https://example.com/">응모하기</a>'
                      '<button data-share="/deal/123/" data-url="https://example.org/">공유</button>')
        with patch("collect.fetch", side_effect=[RULES, page(decoration), page(decoration + ACTION),
                 page(ACTION + '<a href="https://example.com/2">응모하기</a>'),
                 page('<button data-url="https://example.org/real">응모하기</button>')]) as fetch:
            self.assertEqual(discovery.original(EVENT, state), ("empty", ""))
            self.assertEqual(discovery.original(EVENT, state), ("found", POST))
            self.assertEqual(discovery.original(EVENT, state), ("multiple", ""))
            self.assertEqual(discovery.original(EVENT, state), ("found", "https://example.org/real"))
            self.assertEqual([c.args[0] for c in fetch.call_args_list],
                             ["https://freeticket.co.kr/robots.txt"] + [URL]*4)

    def test_wrong_deal_deadline_and_unsafe_target(self):
        for html in (page(ACTION).replace("축제-2099", "other"), page(ACTION).replace("05-29", "05-30"),
                     page(ACTION.replace(POST, "https://freeticket.co.kr/go/123")),
                     page(ACTION.replace(POST, "https://example.com/login")),
                     page(ACTION.replace(POST, "https://example.com/redirect"))):
            with self.subTest(html=html), patch("collect.fetch", side_effect=[RULES, html]):
                self.assertFalse(discovery.original(EVENT, collect.TicketDetails())[1])

    def test_post_channel_conflict_is_not_overridden_by_fallback(self):
        for wrong in ("https://www.facebook.com/festival/posts/12345",
                      "https://form.naver.com/response/abcdefg"):
            with self.subTest(url=wrong), patch("collect.fetch", side_effect=[RULES, page(ACTION.replace(POST, wrong))]), \
                    patch("entry_directory.Directory") as directory:
                result = event_agent.analyze(EVENT, (None, {}, "missing"), False, directory=directory())
                self.assertEqual(result["original"], "mismatch")
                self.assertFalse(result["verified"])
                directory.return_value.find.assert_not_called()
        survey = dict(EVENT, platform="웹사이트", steps="구글 폼에 설문 제출")
        with patch("collect.fetch", side_effect=[RULES, page(ACTION.replace(POST, "https://form.naver.com/response/abc"))]):
            self.assertEqual(discovery.original(survey, collect.TicketDetails()), ("mismatch", ""))

    def test_eventhouse_query_prefers_campaign_over_prize_and_generic_steps(self):
        event = dict(EVENT, source=collect.HOUSE, platform="블로그", prize="커피 쿠폰",
                     details="겨울 독서 챌린지 참여하고 커피 쿠폰 받자 이벤트!!", steps="친구 태그하기 → 폼제출")
        result = discovery.lookup(event)
        self.assertEqual(result["phrase"], "축제재단 겨울 독서 챌린지 2099년 5월 이벤트")
        self.assertEqual(result["links"][0][0], "블로그")
        self.assertIn("site:blog.naver.com", parse_qs(urlsplit(result["links"][0][1]).query)["q"][0])

    def test_disallowed_or_nonpublic_deal(self):
        with patch("collect.fetch", return_value="User-agent: *\nDisallow: /deal/") as fetch:
            state = collect.TicketDetails()
            for url in ("https://example.org/deal/123/", "https://freeticket.co.kr/go/123",
                        URL+"?token=value", "https://freeticket.co.kr/deal/%2e%2e%2fapi/"):
                self.assertFalse(discovery.original(dict(EVENT, url=url), state)[1])
            fetch.assert_not_called()
            self.assertEqual(discovery.original(EVENT, state), ("blocked", ""))
            fetch.assert_called_once()
        self.assertIsNone(collect.NoRedirect().redirect_request(None, None, 302, "", {}, URL))

    def test_local_keywords_only(self):
        with patch("agent_tools.http.client.HTTPConnection") as http:
            client = http.return_value
            reply = client.getresponse.return_value
            reply.status = 200
            event = dict(EVENT, memo="private-note")
            choices = discovery.options(event)
            for terms, expected in [(["꽃길","꽃길","퀴즈"], ["꽃길","퀴즈"]),
                                    (["invented"], []), (["site:example.org"], [])]:
                data = dict(candidate=0, steps=["퀴즈"], keywords=terms)
                reply.read.return_value = json.dumps(dict(done=True, message=dict(content=json.dumps(data)))).encode()
                self.assertEqual(ai.assess(event, [], terms=choices)[2], expected)
                body = json.loads(client.request.call_args.args[2])
                self.assertNotIn("private-note", str(body))
                self.assertNotIn("freeticket.co.kr", str(body))
                self.assertEqual(body["format"]["properties"]["keywords"]["items"]["enum"], choices)
            http.assert_called_with("127.0.0.1", 11434, timeout=120)

    def test_undated_notice_has_only_manual_search(self):
        event = dict(EVENT, end="", until="", state="open", closed=False)
        event_agent.attach(event, {})
        self.assertNotIn("cues", event)
        self.assertEqual(event["lookup"]["phrase"], "축제재단 꽃길 퀴즈 이벤트")
        self.assertFalse(event_agent.eligible(event))

    def test_search_prefers_quiz_to_prize(self):
        event = dict(EVENT, host="충청남도", title="투썸 티라미수·메가커피 라떼 (페이스북)",
                     steps="충청남도 페이스북 채널 팔로우 → 그림 속 진짜 청이·나미 번호 찾기 → 게시물 속 참여 폼에 정답 번호 입력")
        self.assertEqual(discovery.options(event), ["청이","나미"])

    def test_manual_google_links(self):
        event = dict(EVENT, analysis={"keywords":["꽃길"]}, memo="secret", details="private",
                     title="경품 https://example.org/site 010-1234-1234", platform="X")
        view = discovery.lookup(event)
        self.assertTrue(view["ai"])
        self.assertEqual(view["phrase"], "축제재단 꽃길 2099년 5월 이벤트")
        for label, url in view["links"]:
            parts = urlsplit(url)
            self.assertEqual((parts.scheme,parts.netloc,parts.path), ("https","www.google.com","/search"))
            params = parse_qs(parts.query)
            self.assertEqual(list(params), ["q"])
            for hidden in ("example.org", "secret", "private", "1234", "%EC"):
                self.assertNotIn(hidden, params["q"][0])
            if label in discovery.CHANNELS:
                self.assertIn("site:"+discovery.CHANNELS[label], params["q"][0])
        self.assertEqual([label for label, _ in view["links"]], ["X", "인스타그램", "페이스북", "공식 홈페이지"])

    def test_offline_source_priority_and_saved_override(self):
        with TemporaryDirectory() as root, patch("collect.fetch", side_effect=[RULES,page(ACTION)]) as fetch, \
                patch("event_agent.rag.ready", return_value=False), patch("agent_tools.naver_items") as naver:
            db = Desk(Path(root)/"test.db")
            db.update_feed(collect.TICKET,[EVENT])
            record = db.events()[0]
            self.assertFalse(record["lookup"]["ai"])
            event_agent.run(db, scheduled=True)
            updated = db.events()[0]
            self.assertEqual((updated["directKind"], updated["directUrl"]), ("detail", POST))
            self.assertNotIn("lookup", updated)
            db.set_destination(dict(id=record["id"], end=EVENT["end"], url="https://example.org/chosen"))
            event_agent.run(db, record["id"])
            self.assertEqual(db.events()[0]["directKind"],"saved")
            db.set_destination(dict(id=record["id"], end=EVENT["end"], url=""))
            restored = db.events()[0]
            self.assertEqual((restored.get("directKind"), restored.get("directUrl")), ("detail", POST))
            self.assertEqual(fetch.call_count, 2)
            naver.assert_not_called()

    def test_network_error_keeps_local_search(self):
        with patch("collect.fetch", side_effect=TimeoutError()), patch("agent_tools.naver_items") as naver:
            result=event_agent.analyze(EVENT, (None, {}, "missing"), False)
            self.assertEqual(result["original"], "unavailable")
            self.assertFalse(result["verified"])
            self.assertFalse(discovery.lookup(dict(EVENT,analysis=result))["ai"])
            naver.assert_not_called()
