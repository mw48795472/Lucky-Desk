"""Offline tests for the practice project. No Ollama or organizer connection."""
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import agent


class AgentTest(unittest.TestCase):
    def setUp(self):
        self.event, self.candidates = agent.fixture()
        self.desk = agent.PracticeDesk()
        self.addCleanup(self.desk.db.close)

    def submit(self, index=2, **options):
        return self.desk.submit(self.event, self.candidates, index, ["간편응모"], **options)

    def test_demo_duplicate(self):
        self.assertEqual(self.submit(), "SIMULATED")
        self.assertEqual(self.submit(), "DUPLICATE")
        self.assertEqual(self.desk.calls, 1)

    def test_unknown_response_never_retried(self):
        self.assertEqual(self.submit(timeout=True), "UNKNOWN")
        self.assertEqual(self.submit(), "DUPLICATE")
        record = self.desk.db.execute("SELECT state, receipt FROM jobs").fetchone()
        self.assertEqual(record, ("UNKNOWN", ""))
        self.assertEqual(self.desk.calls, 1)

    def test_old_missing_and_ambiguous(self):
        for number in (1, 0, 3, -1, True):
            self.assertEqual(self.submit(number), "REVIEW")
        self.candidates.append(dict(self.candidates[1]))
        self.assertEqual(self.submit(), "REVIEW")
        self.assertEqual(self.desk.calls, 0)

    def test_reordered_candidates(self):
        self.candidates.reverse()
        self.assertEqual(self.submit(1), "SIMULATED")

    def test_untrusted_urls_and_real_events_cannot_be_submitted(self):
        self.candidates[1]["url"] = "https://real.example.org/"
        self.assertEqual(self.submit(), "REVIEW")
        self.candidates[1]["url"] = agent.DEMO_URL
        self.event["id"] = "another"
        self.assertEqual(self.submit(), "REVIEW")
        self.assertEqual(self.desk.calls, 0)

    def test_reject_unknown_model_fields(self):
        for choice in ({"candidate":2,"steps":["간편응모"],"url":"bad"},
                       {"candidate":3,"steps":["간편응모"]},
                       {"candidate":True,"steps":["간편응모"]},
                       {"candidate":1,"steps":["실행"]}, {"candidate":1,"steps":[]}):
            with self.assertRaises(ValueError):
                agent.validate(choice, 2)
        self.assertEqual(agent.validate({"candidate":0,"steps":["댓글"]},2), (0, ["댓글"]))

    def test_source_cues_are_independent_of_model(self):
        self.assertEqual(agent.source_steps("댓글로 응모 → DM으로 받은 설문 링크 접속 → 설문 제출"),
                         ["댓글", "DM", "설문"])
        self.assertEqual(agent.source_steps("스레드 팔로우 → 진짜 번호 찾기 → 참여 폼에 정답 번호 입력"),
                         ["팔로우", "퀴즈", "폼 제출"])
        self.assertEqual(agent.source_steps("자세한 내용은 주최사 공지 확인"), [])

    def test_only_public_fields_in_model_request(self):
        self.event.update(memo="private memo", token="private token",
                          steps="알림 https://example.org/secret 010-0000-0000")
        with patch("agent.http.client.HTTPConnection") as connection:
            client = connection.return_value
            response = client.getresponse.return_value
            response.status = 200
            response.read.return_value = json.dumps(dict(done=True, message={
                "content":json.dumps({"candidate":0, "steps":["기타"]})})).encode()
            self.assertEqual(agent.decide(self.event, self.candidates), (0, ["기타"]))
            connection.assert_called_once_with("127.0.0.1", 11434, timeout=120)
            sent = client.request.call_args.args[2].decode()
            for secret in ("private memo", "private token", "example.org", "010-0000", agent.DEMO_URL):
                self.assertNotIn(secret, sent)

    def test_search_only_returns_blog_links(self):
        with patch.dict("os.environ", {"LUCKY_NAVER_ID":"sample", "LUCKY_NAVER_SECRET":"fake"}), \
             patch("agent.http.client.HTTPSConnection") as connection:
            response = connection.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = json.dumps({"items":[
                {"link":"https://blog.naver.com/owner/123","title":"<b>행사</b>"},
                {"link":"https://blog.naver.com.example.org/fake"},
                {"link":"https://user@blog.naver.com/fake"}]}).encode()
            matches = agent.naver_candidates(self.event)
            self.assertEqual([item["title"] for item in matches], ["행사"])
            connection.assert_called_once_with("naverapihub.apigw.ntruss.com", timeout=10)
            self.assertTrue(connection.return_value.request.call_args.args[1].startswith("/search/v1/blog?"))

    def test_read_only(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(agent, "ROOT", Path(folder)):
            runtime = Path(folder) / "runtime"
            runtime.mkdir()
            path = runtime / "desk.sqlite3"
            db = sqlite3.connect(path)
            db.executescript("""CREATE TABLE events (id TEXT, info TEXT, state TEXT);
                CREATE TABLE entry_links(event_id TEXT, deadline TEXT, url TEXT);""")
            for n, state in enumerate(("open","entered")):
                item = dict(self.event, source="프리티켓")
                db.execute("INSERT INTO events VALUES(?,?,?)",(str(n), json.dumps(item), state))
            db.commit()
            db.close()
            before = path.read_bytes()
            with patch.object(sys,"path",[str(Path(__file__).resolve().parents[1]), *sys.path]):
                self.assertEqual([e["id"] for e in agent.read_local()], ["0"])
            self.assertEqual(path.read_bytes(),before)


if __name__ == "__main__":
    unittest.main()
