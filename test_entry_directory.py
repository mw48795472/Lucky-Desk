"""Participation and batch tests. Network calls and model responses are simulated."""
from datetime import timedelta
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest
from unittest.mock import patch

import collect
from desk import Desk
import destinations
import entry_directory as directory
import event_agent as agent


EVENT = dict(collect.listing(collect.HOUSE, "a", "커피 교환권", "2099-05-28",
             link="./fgo.php?fnum=112-abc&go=2", host="테스트시청", prize="커피 교환권",
             winners=30, steps="만족도 설문 응답", announcement="2099-06-02"), source=collect.HOUSE)
ROW = dict(id="test-city", page=directory.ROOT + "events/test-city",
           host=dict(name="테스트시", verified=True), endsAt="2099-05-28", totalWinners=30,
           prizes=[dict(name="커피 교환권")], lastVerifiedAt="2099-05-03", channel="naver_form")
FORM = "https://form.naver.com/response/abcdefg"
POST = "https://www.instagram.com/city/p/abcde"
FB = "https://www.facebook.com/city/posts/1234"
RULES = "User-agent: *\nAllow: /"
PAGE = (f'<link rel="canonical" href="{ROW["page"]}">'
        '<dt>기간</dt><dd>2099.05.01 ~ 5.28</dd><dt>발표</dt><dd>2099.6.02</dd>'
        f'<dt>응모 주소</dt><dd><a href="{FORM}">열기</a></dd>'
        f'<dt>주최자 공지</dt><dd><a href="{POST}">보기</a></dd>')


def responses(page=PAGE):
    return [RULES, json.dumps({"events": [ROW]}), page]


class DirectoryTests(unittest.TestCase):
    def test_match_or_decline(self):
        def match(*rows):
            index = directory.index_rows(json.dumps({"events": rows}), "2099-05-02")
            return directory.candidate(EVENT, index)
        self.assertEqual(match(ROW), ROW)
        self.assertIsNone(match(ROW, ROW))
        for change in (dict(page=None), dict(page="https://example.org/events/test-city"),
                       dict(id=None), dict(prizes=None), dict(endsAt="2099-05-29"), dict(totalWinners=31),
                       dict(host=dict(name="테스트시", verified=False)), dict(prizes=[dict(name="영화 관람권")])):
            with self.subTest(change=change):
                self.assertIsNone(match(dict(ROW, **change)))

    def test_reward_equivalence_and_conflicts(self):
        cases = [
            ("네이버페이 포인트 5천원권", "네이버페이 5,000원권", True),
            ("다이소 모바일 상품권 1만 원", "다이소 금액권 10,000원권", True),
            ("지역 행복상품권 1만 5천원", "지역 행복상품권 15,000원권", True),
            ("투썸플레이스 커피 + 조각케이크", "투썸 커피 & 조각 케익", True),
            ("네이버페이 5천원권", "네이버페이 15,000원권", False),
            ("스타벅스 라떼", "스타벅스 아메리카노", False),
            ("치킨 + 콜라 1.25L", "피자 + 콜라 1.25L", False),
            ("커피 쿠폰 · 다이소 5천원권", "커피 쿠폰 · 다이소 1만원권", False),
            ("다이소 5천원권 · 올리브영 1만원권", "다이소 1만원권", False),
        ]
        for actual, listed, expected in cases:
            with self.subTest(actual=actual, listed=listed):
                event = dict(EVENT, prize=actual, title=actual)
                row = dict(ROW, prizes=[dict(name=listed)])
                index = directory.index_rows(json.dumps({"events": [row]}), "2099-05-02")
                self.assertEqual(bool(directory.candidate(event, index)), expected)

    def test_blog_post_is_distinct_from_proof_form(self):
        blog = "https://blog.naver.com/example_city/12345"
        event = dict(EVENT, platform="블로그", steps="이웃 추가 후 댓글 작성, 네이버폼에 캡처 제출")
        index = directory.index_rows(json.dumps({"events": [ROW]}), "2099-05-02")
        self.assertEqual(directory.candidate(event, index), ROW)
        found = directory.extract(ROW, PAGE.replace(POST, blog))
        result = directory.target(event, found)
        self.assertEqual((result["url"], result["notice"]), (FORM, blog))
        post_only = directory.target(dict(event, steps="이웃 추가 후 댓글 작성"), found)
        self.assertEqual((post_only["url"], post_only["form"]), (blog, FORM))
        self.assertIsNone(directory.target(event, directory.extract(ROW, PAGE)))
        self.assertIsNone(directory.target(dict(event, platform="인스타그램"), found))
        self.assertIsNone(directory.candidate(dict(event, steps="구글 폼 응모"), index))
        self.assertIsNone(directory.candidate(dict(event, steps="구글 설문지 작성"), index))
        self.assertIsNone(directory.candidate(dict(event, steps="DM으로 인증"), index))

    def test_government_surveys_are_limited_to_known_entry_pages(self):
        vote = "https://mvoting.seoul.go.kr/mvoting/voting/policyvote/selectPolicyvote.do?vote_no=111"
        poll = "https://www.epeople.go.kr/nep/thk/qstnr/selectQstnrThinkBoxDetailPage.npaid?ideaRegNo=1AE-2612-1234567"
        form = ("https://modu.go.kr/front/qustnrNew/qustnrNewFrontView.do?menu_id=421&qustnr_id="
                "0123456789abcdef0123456789abcdef&date_range=all")
        for channel, link in (("homepage", vote), ("other", poll), ("other", form)):
            row = dict(ROW, channel=channel, entryType="survey")
            html = PAGE.replace(FORM, link.replace("&", "&amp;"))
            self.assertEqual(directory.extract(row, html)["url"], link)
            for bad in (link.split("?")[0], link.replace(".go.kr", ".go.kr.example.org"),
                        link + "&redirect=abc", link + "&token=secret", "https://example.org/survey"):
                self.assertIsNone(directory.extract(row, PAGE.replace(FORM, bad)))
        row = dict(ROW, channel="other", entryType="survey")
        index = directory.index_rows(json.dumps({"events": [row]}), "2099-05-02")
        self.assertEqual(directory.candidate(EVENT, index), row)
        self.assertIsNone(directory.candidate(dict(EVENT, steps="퀴즈 정답 확인"), index))
        other_date = directory.extract(ROW, PAGE.replace("2099.6.02", "6월 3일"))
        self.assertIsNone(directory.target(EVENT, other_date))

    def test_proof_form_requires_channel_evidence_even_when_announcement_is_elsewhere(self):
        blog = "https://blog.naver.com/example_city/12345"
        page = PAGE.replace(POST, blog)
        event = dict(EVENT, platform="인스타그램", steps="댓글 작성 후 캡처 네이버폼 제출")
        self.assertIsNone(directory.target(event, directory.extract(ROW, page)))
        instructions = "<h2>응모 순서</h2><ol><li>인스타그램 댓글 작성</li><li>댓글 캡처 첨부 및 제출</li></ol>"
        result = directory.target(event, directory.extract(ROW, page + instructions))
        self.assertEqual((result["url"], result["notice"]), (FORM, ""))
        for channel in ["유튜브", "SNS", "인스타그램 또는 페이스북"]:
            other = page + instructions.replace("인스타그램", channel)
            self.assertIsNone(directory.target(event, directory.extract(ROW, other)))

    def test_directory_uses_only_validated_form_behind_share_link(self):
        row = dict(ROW, channel="google_form")
        response = "https://docs.google.com/forms/d/e/123456789abcde/viewform"
        link = "https://www.google.com/url?q=" + response + "%3Fusp%3Dsf_link"
        self.assertEqual(directory.extract(row, PAGE.replace(FORM, link))["url"], response)
        personal = response.replace("/forms/", "/forms/u/1/")
        self.assertEqual(directory.extract(row, PAGE.replace(FORM, personal))["url"], response)
        self.assertEqual(destinations.normalize(personal + "?entry.123=abc"), response + "?entry.123=abc")
        self.assertIsNone(directory.extract(ROW, PAGE.replace(FORM, link)))
        self.assertIsNone(directory.extract(row, PAGE.replace(FORM, link.replace("viewform", "edit"))))

    @patch("entry_directory.time.sleep")
    def test_intermediate_listing_does_not_hide_directory_match(self, _sleep):
        item = dict(EVENT, entryUrl="https://linktr.ee/city")
        with patch("collect.fetch", side_effect=responses()):
            directory.fill([item], {})
        self.assertEqual(item["directory"]["url"], FORM)

    def test_old_directory_pair_uses_form_as_primary_without_mutating_cache(self):
        old = dict(url=POST, form=FORM, notice="", announcement=EVENT["announcement"])
        item = dict(EVENT, id="legacy", closed=False, platform="인스타그램",
                    steps="댓글 작성 후 네이버폼에 캡처 제출", directory=old)
        destinations.attach(item, "")
        self.assertEqual(item["directUrl"], FORM)
        self.assertEqual(item["relatedLinks"], [("주최자 공지", POST)])
        self.assertEqual(old["url"], POST)

    def test_page_and_links_are_distinct(self):
        for page in (PAGE.replace("5.28", "5.27"), PAGE.replace("test-city", "different"),
                     PAGE + f'<dt>응모 주소</dt><dd><a href="{FORM}">열기</a></dd>',
                     PAGE.replace(FORM, "https://form.naver.com.example.com/response/abcdef"),
                     PAGE.replace(FORM, "https://form.naver.com/edit/abcdef")):
            self.assertIsNone(directory.extract(ROW, page))
        result = directory.extract(ROW, PAGE)
        self.assertIsNone(directory.target(dict(EVENT, announcement="2099-06-03"), result))
        self.assertEqual(directory.target(EVENT, result)["url"], FORM)
        for name, url in (("인스타그램", POST), ("페이스북", FB)):
            event = dict(EVENT, platform=name, steps="팔로우 후 게시물에 댓글")
            found = directory.target(event, directory.extract(ROW, PAGE.replace(POST, url)))
            self.assertEqual((found["url"], found["form"]), (url, FORM))
            other = POST if url == FB else FB
            for unrelated in (other, "https://www.facebook.com/city", "https://blog.naver.com/city/1234"):
                self.assertIsNone(directory.target(event, directory.extract(ROW, PAGE.replace(POST, unrelated))))

    @patch("entry_directory.time.sleep")
    def test_only_public_directory_requested_and_cache_scoped(self, _sleep):
        event = dict(EVENT)
        with patch("collect.fetch", side_effect=responses()) as fetch:
            directory.fill([event], {})
            self.assertEqual([call.args[0] for call in fetch.call_args_list],
                             [directory.ROOT + "robots.txt", directory.INDEX, ROW["page"]])
        self.assertEqual(event["directory"]["url"], FORM)
        previous = {event["url"]: event}
        with patch("collect.fetch", side_effect=responses()[:2]):
            current = dict(EVENT)
            changed = dict(EVENT, end="2099-05-29")
            directory.fill([current, changed], previous)
            self.assertEqual(current["directory"], event["directory"])
            self.assertNotIn("directory", changed)
        with patch("collect.fetch", side_effect=TimeoutError()), self.assertRaises(TimeoutError):
            current = dict(EVENT)
            directory.fill([current], previous)
        self.assertEqual(current["directory"], event["directory"])

    def test_reject_intermediary_and_profile(self):
        for url in (EVENT["url"], "https://www.suto.co.kr/events/1", ROW["page"],
                    "https://www.facebook.com/city", "https://search.naver.com/search.naver?query=x",
                    "https://example.org/redirect?id=1", "https://x.com/city",
                    "https://www.youtube.com/channel/city", "https://docs.google.com/forms/d/test/edit",
                    "https://form.naver.com/edit/12345"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                destinations.normalize(url)


class BulkTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Desk(Path(tmp.name) / "test.sqlite3")
        for name, path, value in (("model", "event_agent.rag.ready", True),
                                  ("config", "event_agent.settings", (None, {}, "missing")),
                                  ("assess", "agent_tools.assess", (0, ["설문"], [])),
                                  ("sleep", "entry_directory.time.sleep", None),
                                  ("fetch", "collect.fetch", None)):
            mock = patch(path, return_value=value)
            setattr(self, name, mock.start())
            self.addCleanup(mock.stop)
        self.fetch.side_effect = responses()
        self.db.update_feed(collect.HOUSE, [dict(EVENT, key=str(i)) for i in range(9)])
        self.key = self.db.events()[0]["id"]

    def test_pending_all_and_manual(self):
        agent.run(self.db, self.key)
        event = self.db.events(self.key)[0]
        self.assertEqual((event["directKind"], event["directUrl"]), ("directory", FORM))
        self.assertEqual(event["state"], "open")
        self.fetch.side_effect = responses()
        agent.run(self.db, mode="pending", budget=0)
        self.assertEqual(agent.status(self.db)["done"], 8)
        self.assertEqual(self.assess.call_count, 9)
        self.assertEqual(self.fetch.call_count, 6)
        agent.run(self.db, mode="pending")
        self.assertEqual(agent.status(self.db)["done"], 0)
        self.db.set_destination(dict(id=self.key, url=FB, end=EVENT["end"]))
        agent.run(self.db, mode="all")
        self.assertEqual(agent.status(self.db)["done"], 9)
        self.assertEqual(self.db.events(self.key)[0]["directUrl"], FB)
        self.assertEqual(self.fetch.call_count, 6)
        self.db.set_destination(dict(id=self.key, url="", end=EVENT["end"]))
        for item in self.db.events():
            self.assertEqual((item.get("directKind"), item.get("directUrl")), ("directory", FORM))
            self.assertEqual(item["relatedLinks"], [("주최자 공지", POST)])
            self.assertNotIn("lookup", item)
        self.assertTrue(all(e["unread"] and e["state"] == "open" for e in self.db.events()))

    def test_verified_post_survives_model_retry_and_entry_history(self):
        item = dict(EVENT, key="post", platform="인스타그램", steps="댓글 작성 후 캡처 제출")
        self.db.update_feed(collect.HOUSE, [item])
        key = self.db.events()[0]["id"]
        self.model.return_value = False
        agent.run(self.db, key)
        self.assertEqual(self.db.events(key)[0]["analysis"]["status"], "offline")
        self.model.return_value = True
        self.assess.return_value = (0, ["댓글", "인증"], [])
        agent.run(self.db, key)
        event = self.db.events(key)[0]
        self.assertEqual(event["analysis"]["status"], "matched")
        self.assertEqual(event.get("directUrl"), POST)
        self.assertEqual(self.fetch.call_count, 3)
        for state in ("entered", "won", "lost"):
            self.db.mark(dict(id=key, state=state, memo="기록 유지"))
            event = self.db.events(key)[0]
            self.assertFalse(agent.eligible(event))
            for field in ("lookup", "analysis", "cues"):
                self.assertNotIn(field, event)
            self.assertEqual(event.get("directUrl"), POST)
            self.assertEqual(event["relatedLinks"], [("응모 폼", FORM)])
        self.db.update_feed(collect.HOUSE, [dict(item, steps="설문 응답")])
        changed = self.db.events(key)[0]
        self.assertNotIn("directUrl", changed)
        self.assertNotIn("relatedLinks", changed)
        self.assertEqual(changed["memo"], "기록 유지")

    def test_links_only_and_scheduled_limit(self):
        self.db.set_destination(dict(id=self.key, url=POST, end=EVENT["end"]))
        agent.run(self.db, scheduled=True)
        self.assertEqual(agent.status(self.db)["done"], agent.LIMIT)
        self.fetch.side_effect = responses()
        agent.run(self.db, mode="links")
        self.assertEqual(agent.status(self.db)["done"], 2)
        self.assertEqual(self.assess.call_count, agent.LIMIT)
        self.assertNotIn("analysis", self.db.events(self.key)[0])
        for args in (dict(key=self.key, mode="all"), dict(mode="unsupported"), dict(mode="all", scheduled=True)):
            with self.assertRaises(ValueError):
                agent.run(self.db, **args)

    def test_fast_direct_links_leave_conditions_pending(self):
        agent.run(self.db, mode="links")
        self.assess.assert_not_called()
        self.model.assert_not_called()
        state = agent.status(self.db)
        self.assertEqual((state["done"], state["modelAverageSeconds"]), (9, 0))
        self.assertIn("Ollama 0회", state["message"])
        pending = agent.worklist(self.db, "", self.config.return_value, True, "pending")
        self.assertEqual(len(pending), 9)
        for event in pending:
            self.assertEqual(event["directUrl"], FORM)
            self.assertEqual(event["analysis"]["status"], "links_only")
        agent.run(self.db, mode="pending")
        self.assertEqual(self.assess.call_count, 9)
        for event in self.db.events():
            self.assertEqual(event["directUrl"], FORM)
            self.assertEqual(event["analysis"]["status"], "matched")

    def test_fast_empty_search_keeps_previous_classification_and_keywords(self):
        with patch("entry_directory.Directory.find", return_value=None):
            self.assess.return_value = (0, ["설문"], ["만족도"])
            agent.run(self.db, self.key)
            agent.run(self.db, mode="links")
        self.assess.assert_called_once()
        item = self.db.events(self.key)[0]
        self.assertEqual(item["analysis"]["status"], "matched")
        self.assertEqual(item["analysis"]["keywords"], ["만족도"])
        self.assertEqual(item["analysis"]["selected"], 0)
        self.assertTrue(item["lookup"]["ai"])
        self.assertEqual(len(agent.worklist(self.db, "", self.config.return_value, True, "pending")), 8)

    def test_link_batch_search_overlaps_endpoints_and_caches_only_this_run(self):
        self.config.return_value = (("client", "secret"), {}, "ready")
        both = Barrier(2, timeout=4)

        def search(query, client, secret, kind):
            both.wait()
            return [dict(link=FORM, title="테스트시청 " + kind)]

        with patch("entry_directory.Directory.find", return_value=None), \
                patch("agent_tools.naver_items", side_effect=search) as naver:
            agent.run(self.db, mode="links")
            self.assertEqual(naver.call_count, 2)
            self.assertEqual(self.assess.call_count, 9)
            self.assertEqual(self.db.events()[0]["analysis"]["links"][0]["title"], "테스트시청 webkr")
            agent.run(self.db, mode="links")
            self.assertEqual(naver.call_count, 4)
            self.assertEqual(self.assess.call_count, 9)
            agent.run(self.db, mode="links_full")
            self.assertEqual(naver.call_count, 6)
            self.assertEqual(self.assess.call_count, 18)

    def test_fast_search_failure_stops_provider_requests_and_keeps_progress(self):
        self.config.return_value = (("client", "secret"), {}, "ready")
        with patch("entry_directory.Directory.find", return_value=None), \
                patch("agent_tools.naver_items", side_effect=TimeoutError("secret")) as naver:
            agent.run(self.db, mode="links")
        self.assertLessEqual(naver.call_count, 2)
        self.assess.assert_not_called()
        state = agent.status(self.db)
        self.assertNotIn("secret", str(state))
        self.assertIn("네이버 검색에 실패", state["message"])
        self.assertEqual(state["done"], 9)
        self.assertTrue(all(e["analysis"]["search"] == "error" for e in self.db.events()))

    def test_fast_link_timing_counts_public_lookup_and_respects_stop(self):
        seconds = 0

        def lookup(event):
            nonlocal seconds
            if seconds:
                state = agent.status(self.db)
                self.assertEqual(state["averageSeconds"], 2)
                self.assertEqual(state["modelAverageSeconds"], 0)
                self.assertEqual(state["remainingSeconds"], 16)
                agent.control(self.db, {"action": "stop"})
            seconds += 2

        with patch("entry_directory.Directory.find", side_effect=lookup), patch("event_agent.time") as clock, \
                patch("event_agent.now", return_value=collect.now()):
            clock.monotonic.side_effect = lambda: seconds
            agent.run(self.db, mode="links")
        self.assertEqual(agent.status(self.db)["done"], 1)
        self.assertEqual(sum("analysis" in e for e in self.db.events()), 1)
        self.assess.assert_not_called()

    def test_link_timing_tracks_committed_results_and_survives_reload(self):
        start = collect.now().replace(microsecond=0)
        seconds = 0

        def assess(*args, **kwargs):
            nonlocal seconds
            seconds += 2
            state = agent.status(Desk(self.db.path))
            self.assertEqual(state["mode"], "links_full")
            self.assertNotIn("token", state)
            self.assertNotIn("item_started", state)
            if state["done"] == 0:
                self.assertEqual(state["elapsedSeconds"], 2)
                self.assertIsNone(state["averageSeconds"])
                self.assertIsNone(state["remainingSeconds"])
                seconds += 2
            elif state["done"] == 1:
                self.assertEqual(state["averageSeconds"], 4)
                self.assertEqual(state["remainingSeconds"], 30)
                seconds += 4
                self.assertEqual(agent.status(self.db)["remainingSeconds"], 28)
            elif state["done"] == 2:
                self.assertEqual(state["averageSeconds"], 5)
                self.assertEqual(state["remainingSeconds"], 33)
            elif state["done"] == 8:
                seconds += 6
                self.assertEqual(agent.status(self.db)["remainingSeconds"], 0)
            return 0, ["설문"], []

        self.assess.side_effect = assess
        with patch("event_agent.now", side_effect=lambda: start + timedelta(seconds=seconds)), \
                patch("event_agent.time") as clock:
            clock.monotonic.side_effect = lambda: seconds
            agent.run(self.db, mode="links_full")
        state = agent.status(self.db)
        self.assertFalse(state["running"])
        self.assertIsNone(state["remainingSeconds"])
        self.assertEqual(state["elapsedSeconds"], 30)
        self.assertAlmostEqual(state["averageSeconds"], 30/9)
        self.assertEqual(state["modelAverageSeconds"], state["averageSeconds"])
        self.assertNotIn("model_seconds", self.db.events()[0]["analysis"])
        agent.run(self.db, mode="links")  # All addresses are now known.
        empty = agent.status(self.db)
        self.assertEqual(empty["total"], 0)
        self.assertIsNone(empty["averageSeconds"])
        self.assertIsNone(empty["remainingSeconds"])
        agent.run(self.db, mode="pending")
        self.assertNotIn("averageSeconds", agent.status(self.db))

    def test_link_timing_splits_lookup_and_model_wait_including_timeouts(self):
        seconds = 0

        def lookup(event):
            nonlocal seconds
            seconds += 3

        def assess(*args, **kwargs):
            nonlocal seconds
            seconds += 5
            raise TimeoutError()

        self.assess.side_effect = assess
        with patch("entry_directory.Directory.find", side_effect=lookup), patch("event_agent.time") as clock:
            clock.monotonic.side_effect = lambda: seconds
            agent.run(self.db, mode="links_full")
            state = agent.status(self.db)
            self.assertEqual((state["averageSeconds"], state["modelAverageSeconds"]), (8, 5))
            self.model.return_value = False
            agent.run(self.db, mode="links_full")
            state = agent.status(self.db)
            self.assertEqual((state["averageSeconds"], state["modelAverageSeconds"]), (3, 0))

    def test_link_timing_excludes_changed_and_stopped_items(self):
        seconds = 0

        def assess(event, *args, **kwargs):
            nonlocal seconds
            seconds += 3 if self.assess.call_count == 1 else 20
            if self.assess.call_count == 2:
                self.db.mark(dict(id=event["id"], state="entered"))
            elif self.assess.call_count == 3:
                agent.control(self.db, {"action": "stop"})
                self.assertIsNone(agent.status(self.db)["remainingSeconds"])
            return 0, ["설문"], []

        self.assess.side_effect = assess
        with patch("event_agent.time") as clock:
            clock.monotonic.side_effect = lambda: seconds
            agent.run(self.db, mode="links_full")
        state = agent.status(self.db)
        self.assertEqual((state["done"], state["total"]), (1, 8))
        self.assertFalse(state["running"])
        self.assertEqual(state["averageSeconds"], 3)
        self.assertIsNone(state["remainingSeconds"])

    def test_successful_recheck_rejects_stale_agent_link_but_timeout_keeps_it(self):
        item = dict(EVENT, key="recheck")
        self.db.update_feed(collect.HOUSE, [item])
        key = self.db.events()[0]["id"]
        self.db.mark(dict(id=key, saved=True, memo="내 기록"))
        agent.run(self.db, key)

        def refresh():
            items = collect.Listings()
            items.append(dict(item))
            before = self.db.events(key)[0]
            try:
                directory.fill(items, {item["url"]: before})
            except TimeoutError:
                items.warning = "연결 실패"
            self.db.update_feed(collect.HOUSE, items)
            return self.db.events(key)[0]

        self.fetch.side_effect = TimeoutError()
        self.assertEqual(refresh()["directUrl"], FORM)
        changed = dict(ROW, prizes=[dict(name="다른 경품")])
        self.fetch.side_effect = [RULES, json.dumps({"events": [changed]})]
        after = refresh()
        self.assertNotIn("directUrl", after)
        self.assertNotIn("relatedLinks", after)
        self.assertIn("lookup", after)
        self.assertEqual(after["analysis"]["status"], "matched")
        self.assertTrue(after["saved"])
        self.assertEqual(after["memo"], "내 기록")

    def test_stop_preserves_completed_and_resume(self):
        def decide(*args, **kwargs):
            if self.assess.call_count == 3:
                agent.control(self.db, {"action": "stop"})
            return 0, ["설문"], []
        self.assess.side_effect = decide
        agent.run(self.db, mode="pending")
        self.assertEqual(agent.status(self.db)["done"], 2)
        self.assertFalse(agent.status(self.db)["running"])
        self.fetch.side_effect = responses()
        agent.run(self.db, mode="pending")
        self.assertEqual(agent.status(self.db)["done"], 7)

    def test_provider_failure_and_late_change(self):
        self.fetch.side_effect = TimeoutError()
        def decide(*args, **kwargs):
            if self.assess.call_count == 1:
                self.db.mark(dict(id=agent.worklist(self.db, "", self.config.return_value, True, "all")[-1]["id"],
                                  state="entered"))
                raise ValueError("model")
            return 0, ["설문"], []
        self.assess.side_effect = decide
        agent.run(self.db, mode="all")
        state = agent.status(self.db)
        self.assertEqual((state["done"], state["total"]), (8, 8))
        self.assertIn("모델 오류 1건", state["message"])
        self.assertEqual(self.fetch.call_count, 1)
        self.assertFalse(any(e.get("directUrl") for e in self.db.events()))
