"""Integration checks for scheduled analysis. All provider calls use test doubles."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import event_agent as agent
from collect import TICKET, listing
from desk import Desk


class NaverHubTests(unittest.TestCase):
    def test_hub_requests(self):
        with patch("agent_tools.http.client.HTTPSConnection") as connect:
            client = connect.return_value
            response = client.getresponse.return_value
            response.status = 200
            response.read.return_value = b'{"items":[{"title":"event"}]}'
            for kind in ("webkr", "blog"):
                with self.subTest(kind=kind):
                    items = agent.ai.naver_items("축제 & 경품", "mock-id", "mock-secret", kind)
                    self.assertEqual(items, [{"title": "event"}])
                    connect.assert_called_with("naverapihub.apigw.ntruss.com", timeout=10)
                    method, target = client.request.call_args.args
                    self.assertEqual(method, "GET")
                    self.assertEqual(urlsplit(target).path, f"/search/v1/{kind}")
                    self.assertEqual(parse_qs(urlsplit(target).query),
                                     {"query": ["축제 & 경품"], "display": ["5"], "format": ["json"]})
                    self.assertEqual(client.request.call_args.kwargs["headers"],
                                     {"X-NCP-APIGW-API-KEY-ID": "mock-id", "X-NCP-APIGW-API-KEY": "mock-secret"})
            self.assertEqual(client.close.call_count, 2)

    def test_hub_auth_failure_does_not_forward_keys(self):
        with patch("agent_tools.http.client.HTTPSConnection") as connect:
            client = connect.return_value
            client.getresponse.return_value.status = 403
            with self.assertRaisesRegex(ValueError, "HTTP 403") as caught:
                agent.ai.naver_items("행사", "mock-id", "mock-secret", "webkr")
            self.assertNotIn("mock-secret", str(caught.exception))
            connect.assert_called_once_with("naverapihub.apigw.ntruss.com", timeout=10)
            client.request.assert_called_once()
            client.close.assert_called_once()


class AgentTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Desk(Path(tmp.name) / "test.db")
        self.row = dict(listing(TICKET, "a", "꽃축제 문화상품권", "2099-05-28", host="축제재단",
                                steps="인스타그램 팔로우 → 게시물 댓글 남기기",
                                winners=30, link="/deal/a/"),
                        source=TICKET, platform="인스타그램", sns=True)
        self.db.update_feed(TICKET, [self.row])
        self.key = self.db.events()[0]["id"]
        self.url = "https://www.instagram.com/festival/p/abc123"
        self.prefix = "https://www.instagram.com/festival/p/"
        self.text = "축제재단 꽃축제 문화상품권 30명 마감 2099.05.28"
        self.hit = {"title":self.text, "link":self.url, "description":"인스타그램 댓글"}
        for name, target, value in [
            ("model","event_agent.rag.ready",True),
            ("decide","event_agent.ai.assess",(1, ["팔로우","댓글"], [])),
            ("search","event_agent.ai.naver_items",[self.hit]),
        ]:
            hook = patch(target, return_value=value)
            setattr(self, name, hook.start())
            self.addCleanup(hook.stop)
        clean_env = patch.dict("os.environ", {"LUCKY_NAVER_ID":"", "LUCKY_NAVER_SECRET":""})
        clean_env.start()
        self.addCleanup(clean_env.stop)

    def config(self, official=True):
        path = self.db.path.parent / "naver.json"
        path.write_text(json.dumps(dict(client_id="mock-app-id", client_secret="mock-api-secret",
            official={"축제재단":[self.prefix]} if official else {})), encoding="utf8")

    def test_automatic_link_and_override(self):
        self.config()
        self.db.mark(dict(id=self.key, state="open", memo="내 메모", saved=True))
        agent.run(self.db, scheduled=True)
        event = self.db.events()[0]
        self.assertEqual(event["directKind"], "agent")
        self.assertEqual(event["directUrl"], self.url)
        self.assertEqual(event["analysis"]["status"], "matched")
        self.assertEqual(event["memo"], "내 메모")
        self.assertTrue(event["saved"] and event["unread"])
        self.assertEqual(event["state"], "open")
        self.assertNotIn("mock-api-secret", str((event, agent.status(self.db))))
        self.assertEqual(self.search.call_count, 2)
        agent.run(Desk(self.db.path), scheduled=True)
        self.assertEqual(self.decide.call_count, 1)
        self.db.set_destination(dict(id=self.key, end=event["end"], url="https://example.org/form"))
        self.assertEqual(self.db.events()[0]["directKind"],"saved")
        self.db.update_feed(TICKET,[dict(self.row, end="2099-05-29")])
        changed = self.db.events()[0]
        self.assertNotIn("directUrl", changed)
        self.assertNotIn("analysis", changed)

    def test_verified_link_in_entry_history_is_read_only(self):
        self.config()
        agent.run(self.db, self.key)
        self.db.mark(dict(id=self.key, state="entered"))
        agent.run(self.db, mode="all")
        event = self.db.events()[0]
        self.assertEqual((event.get("directKind"), event.get("directUrl")), ("agent", self.url))
        self.assertNotIn("analysis", event)
        self.assertNotIn("lookup", event)
        self.decide.assert_called_once()
        self.assertEqual(self.search.call_count, 2)
        with patch("desk.now", return_value=agent.now().replace(year=2100, month=1, day=1)):
            self.assertNotIn("directUrl", self.db.events()[0])

    def test_fast_batch_rechecks_trust_and_only_reuses_unchanged_candidates(self):
        self.config(official=False)
        agent.run(self.db, mode="links")
        first = self.db.events()[0]
        self.assertNotIn("directUrl", first)
        self.assertEqual(first["analysis"]["selected"], 1)
        agent.run(Desk(self.db.path), mode="links")
        self.assertEqual(self.search.call_count, 4)
        self.decide.assert_called_once()
        self.assertIn("Ollama 0회", agent.status(self.db)["message"])
        self.search.return_value = [dict(self.hit, description="새 공지 설명")]
        agent.run(self.db, mode="links")
        self.assertEqual(self.decide.call_count, 2)
        self.assertNotIn("새 공지 설명", str(self.db.events()[0]["analysis"]))
        self.config(official=True)
        agent.run(self.db, mode="links")
        self.assertEqual(self.decide.call_count, 3)
        self.assertEqual(self.db.events()[0]["directUrl"], self.url)
        self.assertIn("Ollama 1회", agent.status(self.db)["message"])

    def test_fast_batch_retries_model_errors_and_drops_missing_candidates(self):
        self.config(official=False)
        self.decide.side_effect = [TimeoutError(), (1, ["팔로우", "댓글"], [])]
        agent.run(self.db, mode="links")
        self.assertEqual(self.db.events()[0]["analysis"]["status"], "error")
        agent.run(self.db, mode="links")
        self.assertEqual(self.db.events()[0]["analysis"]["selected"], 1)
        self.search.return_value = []
        agent.run(self.db, mode="links")
        event = self.db.events()[0]
        self.assertEqual(self.decide.call_count, 2)
        self.assertEqual(event["analysis"]["selected"], 0)
        self.assertEqual(event["analysis"]["links"], [])
        self.assertNotIn("directUrl", event)

    def test_fast_batch_rechecks_manual_link_before_saving(self):
        self.config()
        saved = "https://example.org/form"

        def save(*args, **kwargs):
            self.db.set_destination(dict(id=self.key, end=self.row["end"], url=saved))
            return 1, ["팔로우", "댓글"], []

        self.decide.side_effect = save
        agent.run(self.db, mode="links")
        self.assertEqual(agent.status(self.db)["done"], 0)
        self.assertEqual(self.db.events()[0]["directUrl"], saved)
        self.assertNotIn("analysis", self.db.events()[0])

    def test_no_keys_then_configured(self):
        self.decide.return_value = (0, ["공유"], [])
        agent.run(self.db)
        self.search.assert_not_called()
        event = self.db.events()[0]
        self.assertEqual(event["cues"],["팔로우","댓글"])
        self.assertEqual(event["analysis"]["status"],"review")
        self.assertEqual(event["analysis"]["search"], "missing")
        self.config(official=False)
        agent.run(self.db)
        event = self.db.events()[0]
        self.assertEqual(len(event["analysis"]["links"]),1)
        self.assertNotIn("directUrl",event)

    def test_insufficient_or_conflicting_evidence(self):
        self.config()
        for hit in [dict(self.hit, title=self.text.replace("30명","130명")),
                    dict(self.hit, title=self.text.replace("05.28","05.27")),
                    dict(self.hit, link="https://www.instagram.com/festival_fake/p/abc123"),
                    dict(self.hit, title=self.text+" 당첨자 명단"),
                    dict(self.hit, link="javascript:alert(1)")]:
            self.search.return_value=[hit]
            agent.run(self.db,self.key)
            self.assertNotIn("directUrl",self.db.events()[0])
        self.search.return_value=[self.hit,dict(self.hit,link=self.prefix+"def456")]
        agent.run(self.db,self.key)
        self.assertNotIn("directUrl",self.db.events()[0])

    def test_conflicting_deadlines_and_search_ranking(self):
        self.config()
        self.search.return_value = [dict(self.hit, description="마감일 2099.05.30")]
        agent.run(self.db, self.key)
        self.assertNotIn("directUrl", self.db.events()[0])
        self.search.return_value = [dict(self.hit, title="축제재단 꽃축제 문화상품권 30명 2099. 5. 28.(목)까지")]
        agent.run(self.db, self.key)
        self.assertEqual(self.db.events()[0]["directUrl"], self.url)
        others = [dict(title="축제재단 다른 행사", link=f"https://example.org/news/{i}") for i in range(5)]
        self.search.side_effect = [others, [self.hit]]
        candidates = agent.search(self.row, ("mock-id", "mock-secret"), {})
        self.assertEqual(len(candidates), 5)
        self.assertEqual(candidates[0]["url"], self.url)
        self.assertFalse(candidates[0]["trusted"])

    def test_final_response_ranked_and_middle_sites_removed_before_model(self):
        event = dict(self.row, platform="블로그", steps="블로그에서 안내 확인 후 네이버폼 설문 작성")
        form = "https://form.naver.com/response/123456ab"
        self.search.return_value = [dict(self.hit, link=url) for url in (
            "https://www.suto.co.kr/events/1", "https://linktr.ee/campaign", "https://blog.naver.com/city/12345",
            "https://naver.me/xyzt", "https://www.google.com/url?q=" + form, form)]
        hits = agent.search(event, ("id", "secret"), {})
        self.assertEqual([h["url"] for h in hits], [form])
        self.assertFalse(hits[0]["trusted"])

    def test_cached_intermediary_never_inherits_or_transfers_ai_selection(self):
        self.config(official=False)
        agent.run(self.db, self.key)
        event = self.db.events()[0]
        result = event["analysis"]
        short = "https://bit.ly/unknown"
        result["links"].insert(0, {"title": "경유", "url": short})
        result.update(verified=short, selected=1)
        for selected, expected in ((1, 0), (2, 1)):
            result["selected"] = selected
            with self.db.connect() as conn:
                conn.execute("UPDATE agent_results SET payload=?", (json.dumps(result),))
            current = self.db.events()[0]
            self.assertNotIn("directUrl", current)
            self.assertIn("lookup", current)
            self.assertNotIn(short, str(current["analysis"]))
            self.assertNotIn("candidateKey", current["analysis"])
            self.assertEqual(current["analysis"]["selected"], expected)
            self.assertEqual(current["analysis"]["links"][0]["url"], self.url)

    def test_manual_items_and_closed_entries_never_sent(self):
        self.db.mark(dict(id=self.key,state="entered"))
        self.db.write_manual(dict(title="개인 공지", method="댓글", end="2099-05-28"))
        self.db.update_feed(TICKET,[dict(self.row,key="old",end="2000-05-28")])
        agent.run(self.db)
        self.decide.assert_not_called()
        self.search.assert_not_called()
        with self.assertRaises(ValueError):
            agent.run(self.db,self.key)

    def test_reschedule_offline_error_and_stop(self):
        self.model.return_value=False
        agent.run(self.db)
        self.assertEqual(self.db.events()[0]["analysis"]["status"],"offline")
        self.model.return_value=True
        self.decide.side_effect=ValueError("model")
        agent.run(self.db)
        self.assertEqual(self.db.events()[0]["analysis"]["status"],"error")
        def cancel(*args, **kwargs):
            with self.assertRaises(ValueError):
                agent.run(Desk(self.db.path))
            agent.control(self.db, {"action":"stop"})
            return 0, ["댓글"], []
        self.decide.side_effect=cancel
        agent.run(self.db,self.key)
        self.assertFalse(agent.status(self.db)["running"])
        self.assertEqual(agent.status(self.db)["done"],0)
        agent.control(self.db,{"action":"auto","enabled":False})
        self.assertFalse(agent.run(self.db,scheduled=True))

    def test_provider_error_does_not_interrupt_local_work(self):
        self.config()
        self.search.side_effect=OSError("mock-api-secret")
        self.decide.return_value=(0,["팔로우","댓글"],[])
        self.db.update_feed(TICKET,[dict(self.row,key=str(i)) for i in range(8)])
        agent.run(self.db,scheduled=True)
        self.assertEqual(self.search.call_count,1)
        self.assertEqual(self.decide.call_count,agent.LIMIT)
        self.assertNotIn("mock-api-secret",str(agent.status(self.db)))
        self.assertEqual(agent.status(self.db)["done"],agent.LIMIT)

    def test_changed_while_running(self):
        def update(*args, **kwargs):
            self.db.update_feed(TICKET,[dict(self.row,steps="새로운 참여 조건")])
            return 0, ["댓글"], []
        self.decide.side_effect=update
        agent.run(self.db,self.key)
        self.assertNotIn("analysis",self.db.events()[0])
