"""Loopback HTTP and local model tests using a temporary database."""
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from desk import Desk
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

    def test_private_records_and_origin(self):
        self.call("mark", {"id": self.key, "state": "entered", "memo": "개인용 메모"})
        self.assertEqual(self.call("search", {"question": "응모한 설문"})["ids"], [self.key])
        self.call("delete", {"id": self.key}, {"Origin": "https://example.org"}, 403)
        self.call("data", headers={"Host": "example.org"}, status=403)
        self.call("delete", {"id": self.key}, {"Content-Type": "text/plain"}, 403)
        self.assertEqual(self.call("data")["events"][0]["memo"], "개인용 메모")
        self.call("delete", {"id": self.key})
        self.assertEqual(self.call("data")["events"], [])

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
