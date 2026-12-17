"""Loopback HTTP and local model tests using a temporary database."""
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from desk import Desk, enrich
from signin import configured
from collect import listing, SEOUL, TICKET
import rag
from server import Handler


class WebTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.db = Desk(Path(tmp.name) / "test.sqlite3")
        self.server.answers = rag.LocalAnswers()
        worker = threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True)
        worker.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(worker.join, 3)
        self.addCleanup(self.server.shutdown)
        self.event = {"title": "가을 설문", "host": "행복센터", "method": "설문",
                      "steps": "설문에 참여하세요.", "prize": "아메리카노"}
        self.key = self.call("save", self.event)["id"]
        self.query = {"question": "커피 이벤트 알려줘"}

    def test_survey(self):
        link = "https://form.naver.com/response/example1"
        fixture = {"status": "IN_PROGRESS", "title": "설문", "pages": [{"questions": [
            {"type": "LONG_TEXT", "title": "건의 사항", "options": {"required": True}},
            {"type": "CHOICE", "title": "선호", "items": [{"value": "봄"}, {"value": "여름"}]},
            {"type": "SHORT_TEXT", "title": "이름"}]}]}
        with patch("survey.read", return_value=json.dumps(fixture)) as read:
            self.call("survey", {"action": "read", "url": link}, {"Origin": "https://example.com"}, 403)
            read.assert_not_called()
            form = self.call("survey", {"action": "read", "url": link})
            self.assertEqual([q["kind"] for q in form["questions"]], ["text", "choice", "manual"])
            self.assertEqual(form["questions"][1]["options"], ["봄", "여름"])
        body = {"action": "draft", "question": "건의 사항", "notes": "휴관일 표시", "memo": "secret"}
        reply = {"message": {"content": "휴관일을 표시해 주세요."}}
        with patch("rag.ollama", return_value=reply) as model:
            self.call("survey", body, status=422)
            model.assert_not_called()
            draft = self.call("survey", dict(body, consent=True))
            self.assertEqual(draft["draft"], reply["message"]["content"])
            self.assertNotIn("secret", str(model.call_args))

    def call(self, path, fields=None, headers=None, status=200):
        connection = HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        try:
            payload = json.dumps(fields).encode() if fields is not None else None
            headers = {"Content-Type": "application/json", **(headers or {})}
            connection.request("POST" if payload else "GET", "/api/" + path, payload, headers)
            response = connection.getresponse()
            self.assertEqual(response.status, status)
            return json.loads(response.read())
        finally:
            connection.close()

    def test_bunny_icons_load_before_sign_in(self):
        self.server.login = configured({"login": dict(provider="naver", enabled=True, client_id="app",
                                                       client_secret="secret", owner_id="abc")}, self.server.server_port)
        for route, mime, marker in (("/", "text/html", b"Luck Bunny"),
                                    ("/luck-bunny.png", "image/png", b"\x89PNG"),
                                    ("/icon.svg", "image/svg+xml", b"Luck Bunny")):
            with self.subTest(route=route):
                connection = HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
                try:
                    connection.request("GET", route, headers={"Host": urlsplit(self.server.login.origin).netloc})
                    response = connection.getresponse()
                    self.assertEqual(response.status, 200)
                    self.assertEqual(response.headers.get_content_type(), mime)
                    self.assertIn(marker, response.read())
                finally:
                    connection.close()

    def test_private_records_and_origin(self):
        self.call("mark", {"id": self.key, "state": "entered", "memo": "개인용 메모"})
        self.assertEqual(self.call("search", {"question": "응모한 설문"})["ids"], [self.key])
        self.call("delete", {"id": self.key}, {"Origin": "https://example.org"}, 403)
        self.call("data", headers={"Host": "example.org"}, status=403)
        self.call("delete", {"id": self.key}, {"Content-Type": "text/plain"}, 403)
        self.assertEqual(self.call("data")["events"][0]["memo"], "개인용 메모")
        self.call("delete", {"id": self.key})
        self.assertEqual(self.call("data")["events"], [])

    def test_draw_counts_survive_refresh_but_not_a_changed_campaign(self):
        event = dict(listing(SEOUL, "8", "나들이 추첨", "2099-01-01", winners=20), source=SEOUL)
        self.server.db.update_feed(SEOUL, [event])
        key = self.call("data")["events"][0]["id"]
        counts = dict(id=key, end=event["end"], listed=20, drawWinners=15, applicants=200)
        self.call("draw", counts)
        self.call("mark", dict(id=key, state="entered", memo="추첨 전"))
        self.server.db.update_feed(SEOUL, [dict(event, details="수정된 공지")])
        row = self.call("data")["events"][0]
        self.assertEqual((row["winners"], row["drawWinners"], row["applicants"]), (20, 15, 200))
        self.server.db.update_feed(SEOUL, [dict(event, winners=25)])
        row = self.call("data")["events"][0]
        self.assertNotIn("applicants", row)
        self.assertEqual((row["state"], row["memo"]), ("entered", "추첨 전"))
        self.call("draw", counts, status=400)
        self.server.db.update_feed(SEOUL, [dict(event, end="2099-01-02")])
        self.assertNotIn("applicants", self.call("data")["events"][0])

    def test_draw_validate_and_clear(self):
        base = dict(id=self.key, end="", listed=0, drawWinners=1, applicants=20)
        self.call("draw", base, {"Origin": "https://example.org"}, status=403)
        for change in (dict(drawWinners=0), dict(drawWinners=True), dict(applicants=0),
                       dict(drawWinners=21), dict(applicants=2.5), dict(applicants=10**10),
                       dict(id="missing"), dict(end="2099-12-01")):
            self.call("draw", dict(base, **change), status=400)
        self.call("draw", base)
        self.assertEqual(self.call("data")["events"][0]["applicants"], 20)
        self.call("draw", dict(base, clear=True))
        self.assertNotIn("applicants", self.call("data")["events"][0])

    def test_notification_api(self):
        self.assertEqual(self.call("status")["unread"], 0)
        item = listing(SEOUL, "1", "첫 행사", "2099-12-01", link="/missions/1")
        self.server.db.update_feed(SEOUL, [dict(item, source=SEOUL)])
        alert = self.call("data")["events"][0]
        self.assertTrue(alert["unread"])
        self.call("read", {"through": True}, status=400)
        self.call("read", {"through": 1}, {"Origin": "https://example.org"}, 403)
        self.assertEqual(self.call("status")["unread"], 1)
        self.call("read", {"id": alert["id"]})
        self.assertEqual(self.call("status")["unread"], 0)
        self.call("read", {"through": alert["alert"]})
        self.assertEqual(self.call("data")["events"][0]["state"], "open")

    def test_agent_http_controls(self):
        state = self.call("agent")
        self.assertTrue(state["enabled"])
        self.assertNotIn("token", state)
        self.call("agent",{"action":"auto","enabled":False},{"Origin":"https://example.org"},403)
        self.call("agent",{"action":"auto","enabled":"false"},status=400)
        self.assertFalse(self.call("agent",{"action":"auto","enabled":False})["enabled"])
        self.call("agent",{"action":"run","id":self.key},status=400)
        self.assertFalse(self.call("data")["agent"]["enabled"])

    def test_dashboard_progress_and_rows_share_a_snapshot(self):
        # Simulate the batch committing its last result while the server formats
        # an earlier row. The response must not report completion prematurely.
        def finish_during_render(row, at):
            with self.server.db.connect() as conn:
                conn.execute("UPDATE events SET memo='updated' WHERE id=?", (self.key,))
                conn.execute("UPDATE agent_state SET done=1,total=1,revision=revision+1")
            return enrich(row, at)

        with patch("desk.enrich", side_effect=finish_during_render):
            first = self.call("data")
        last = self.call("data")
        for response in (first, last):
            self.assertEqual(response["status"]["agentRevision"], response["agent"]["revision"])
        self.assertEqual((first["events"][0]["memo"], first["agent"]["done"]), ("", 0))
        self.assertEqual((last["events"][0]["memo"], last["agent"]["done"]), ("updated", 1))

    def test_ticket_destination_api(self):
        item = listing(TICKET, "key", "퀴즈", "2099-12-01", link="/deal/123/")
        self.server.db.update_feed(TICKET, [dict(item,source=TICKET)])
        before = self.call("data")["events"][0]
        data = dict(id=before["id"], end=before["end"], url="https://www.instagram.com/p/abcdef?igsh=track")
        self.call("destination", data, {"Origin": "https://example.org"}, 403)
        self.call("destination", dict(data, id=self.key), status=400)
        for bad in [None, {}, "javascript:alert(0)", "http://example.org", "https://user@host.com/",
                    "https://127.0.0.1/", "https://a.localhost/a", "https://www.freeticket.co.kr/deal/a/",
                    "https://www.instagram.com/accounts/login/", "https://instagram.com/another/",
                    "https://www.google.com/search?q=example",
                    "https://facebook.com/messages/a", "https://example.com/?token=test"]:
            self.call("destination", dict(data, url=bad), status=400)
        self.call("destination", data)
        after = self.call("data")["events"][0]
        self.assertEqual(after.pop("directUrl"), "https://www.instagram.com/p/abcdef")
        self.assertEqual(after.pop("directKind"), "saved")
        self.assertNotIn("lookup", after)
        self.assertTrue(before["lookup"]["links"])
        self.assertEqual({k:v for k,v in before.items() if k != "lookup"}, after)
        self.call("destination", dict(data, url=""))
        self.assertEqual(before, self.call("data")["events"][0])

    def test_clip_preview_save_and_watch(self):
        post = dict(url="https://instagram.com/p/abcdef/?igsh=test", text="공개 이벤트\n댓글로 참여하세요.")
        draft = self.call("clip", post)
        self.assertEqual(draft["platform"], "인스타그램")
        self.assertEqual(draft["method"], "댓글")
        self.assertEqual(len(self.call("data")["events"]), 1)
        key = self.call("clip", dict(post, save=True))["id"]
        self.call("clip", dict(post, url="https://www.instagram.com/p/abcdef", save=True), status=400)
        self.call("clip", dict(post, save=True), headers={"Origin": "https://example.org"}, status=403)
        self.call("watch", {"terms":["경기도","커피","커피"]})
        self.call("watch", {"terms":["a"]*21}, status=400)
        result = self.call("data")
        self.assertEqual(result["watch"], ["경기도","커피"])
        self.assertEqual(result["events"][0]["id"], key)
        self.assertEqual(result["events"][0]["state"], "open")
        self.assertEqual(result["status"]["unread"], 0)

    def test_owner_login_protects_all_private_api_routes(self):
        login = configured({"login":dict(provider="naver", enabled=True, client_id="application",
                                         client_secret="secret", owner_id="abc")}, self.server.server_port)
        self.server.login = login
        self.call("data", status=401)
        self.call("mark", {"id":self.key, "state":"won"}, status=401)
        self.call("stop", {"app":"LuckyDesk"}, status=403)
        url, flow = login.start()
        state = parse_qs(urlsplit(url).query)["state"][0]
        callback = login.callback + "?code=sample&state=" + state
        with patch.object(login, "identity", return_value="abc"):
            _, session = login.finish(callback, {"Cookie":flow.split(";")[0]})
        headers = {"Cookie":session.split(";")[0]}
        result = self.call("data", headers=headers)
        self.assertEqual(result["login"],"네이버")
        self.assertNotIn("secret", str(result))
        self.call("logout",{},headers=headers)
        self.call("data",headers=headers,status=401)

    def test_model_cache_and_changes(self):
        self.call("mark", {"id": self.key, "memo": "개인용 메모"})
        with patch("rag.ready", return_value=True), patch("rag.ollama") as chat:
            chat.return_value = {"message": {"content": '{"source":1,"answer":"설문 참여 후 추첨합니다."}'}}
            first = self.call("answer", self.query)
            self.assertEqual(first["status"], "generated")
            self.assertEqual(first["refs"], [self.key])
            self.assertIn("[1]", first["answer"])
            model_input = chat.call_args.args[1]["messages"][-1]["content"]
            self.assertIn("아메리카노", model_input)
            self.assertNotIn("개인용 메모", model_input)
            self.assertEqual(self.call("answer", self.query)["status"], "cached")
            chat.assert_called_once()
            self.call("save", {**self.event, "id": self.key, "steps": "새 설문 링크에서 참여"})
            self.assertEqual(self.call("answer", self.query)["status"], "generated")
            self.assertEqual(chat.call_count, 2)

    def test_no_model_no_matches_and_busy(self):
        with patch("rag.ready", return_value=False) as ready:
            self.assertEqual(self.call("answer", {"question": "여행가방"})["status"], "empty")
            ready.assert_not_called()
            self.assertEqual(self.call("answer", self.query)["status"], "offline")
            with self.server.answers.lock:
                self.assertEqual(self.call("answer", self.query)["status"], "busy")
                self.assertEqual(self.call("search", self.query)["ids"], [self.key])
        with patch("rag.ready", return_value=True), patch("rag.ollama", side_effect=TimeoutError):
            self.assertEqual(self.call("answer", self.query)["status"], "failed")
        self.assertFalse(self.server.answers.lock.locked())

    def test_long_notice_and_invalid_questions(self):
        row = self.call("data")["events"][0]
        row["steps"] = ("기본 안내 " * 100) + "인증번호 입력 후 새 설문 제출"
        self.assertIn("인증번호", rag.passage(row, "인증번호는 어디에 입력해야 해?"))
        for question in ("", "  ", "한" * 301, 123):
            self.call("search", {"question": question}, status=400)
