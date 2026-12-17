"""Participation and batch tests. Network calls and model responses are simulated."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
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
        self.assertNotIn("analysis", self.db.events(self.key)[0])
        for args in (dict(key=self.key, mode="all"), dict(mode="unsupported"), dict(mode="all", scheduled=True)):
            with self.assertRaises(ValueError):
                agent.run(self.db, **args)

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
