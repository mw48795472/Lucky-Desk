import csv
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import agent_tools as ai
import custom_model as cm
import event_agent
import llm

NOTICES = [
    # id, steps, saved status, saved labels
    ("a", "인스타 팔로우 → 댓글 작성", "matched", ["팔로우", "댓글"]),
    ("b", "게시물 좋아요 → 친구 태그 댓글", "matched", ["좋아요", "댓글"]),
    ("c", "설문 참여 후 구글폼 제출", "review", ["설문"]),
    ("d", "유튜브 구독하고 캡처 인증 010-1234-5678 https://x.example/form", "matched", ["팔로우", "인증"]),
    ("e", "퀴즈 정답을 DM으로 보내기", "", []),
    ("f", "이벤트 페이지에서 응모하기", "", []),
]


def make_db(path):
    db = sqlite3.connect(path)
    db.executescript("""
        CREATE TABLE events(id TEXT PRIMARY KEY, info TEXT NOT NULL, created TEXT NOT NULL,
            saved INTEGER DEFAULT 0, state TEXT DEFAULT 'open', memo TEXT DEFAULT '', applied TEXT DEFAULT '');
        CREATE TABLE agent_results(event_id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, payload TEXT NOT NULL);
    """)
    for key, steps, status, labels in NOTICES:
        info = dict(host=f"주최 {key}", title=f"행사 {key}", steps=steps, source="x", memo="개인 메모")
        db.execute("INSERT INTO events(id, info, created, memo) VALUES(?,?,?,?)",
                   (key, json.dumps(info, ensure_ascii=False), "2026-12-01", "개인 메모"))
        if status:
            db.execute("INSERT INTO agent_results VALUES(?,?,?)",
                       (key, "x", json.dumps(dict(status=status, labels=labels), ensure_ascii=False)))
    db.commit()
    db.close()


class CustomModelTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = self.root / "desk.sqlite3"
        self.work = self.root / "model"
        make_db(self.db)
        for p in (patch.object(llm, "SETTINGS", self.root / "model.json"),
                  patch.object(llm, "LOCK", self.root / "ollama.lock"),
                  patch.object(llm.cloud_ai, "settings", return_value=None)):
            p.start()
            self.addCleanup(p.stop)

    def check(self, rows):
        """Mark review rows as checked with the given answers."""
        path = cm.paths(self.work)["review"]
        with open(path, encoding="utf-8-sig", newline="") as f:
            table = list(csv.DictReader(f))
        for row in table:
            if row["번호"] in rows:
                row["정답"], row["확인"] = rows[row["번호"]], "O"
        cm.write_review(path, table)

    def test_notices_keep_public_fields_only(self):
        found = {n["id"]: n for n in cm.notices(self.db)}
        self.assertEqual(set(found), {"a", "b", "c", "d", "e", "f"})
        text = json.dumps(found["d"], ensure_ascii=False)
        for private in ("개인 메모", "010-1234-5678", "x.example", "source"):
            self.assertNotIn(private, text)
        self.assertEqual(found["c"]["status"], "review")
        self.assertEqual([i["id"] for i in cm.silver(cm.notices(self.db))], ["d", "b", "a"])

    def test_review_lists_disagreements_first_and_imports_checked_rows(self):
        found = cm.notices(self.db)
        rows = cm.review_rows(found, {})
        self.assertEqual(rows[0]["번호"], "c")  # The AI and the rules disagree.
        self.assertEqual(rows[0]["규칙 단서"], "설문 → 폼 제출")
        self.assertEqual(rows[0]["AI 결과"], "설문")
        self.assertEqual(rows[0]["정답"], "설문 → 폼 제출")
        self.assertEqual(rows[1]["번호"], "f")  # The rules found nothing.
        cm.write_review(cm.paths(self.work)["review"], rows)
        self.check({"c": "설문, 폼 제출", "f": "간편응모", "e": "퀴즈 → 전화"})
        added, problems = cm.import_review(self.work, self.db)
        self.assertEqual(added, 2)
        self.assertEqual(len(problems), 1)
        self.assertIn("전화", problems[0])
        checked = cm.read_checked(cm.paths(self.work)["checked"])
        self.assertEqual(checked["c"]["labels"], ["설문", "폼 제출"])
        self.assertEqual(checked["f"]["source"], "checked")
        self.assertEqual(cm.unconfirmed(self.work), len(rows) - 3)
        self.assertNotIn("c", [r["번호"] for r in cm.review_rows(found, checked)])

    def test_review_saved_by_excel_in_korean_encoding(self):
        path = cm.paths(self.work)["review"]
        path.parent.mkdir(parents=True)
        with open(path, "w", encoding="cp949", newline="") as f:
            writer = csv.DictWriter(f, cm.COLUMNS)
            writer.writeheader()
            writer.writerow({"번호": "e", "정답": "퀴즈 → DM", "확인": "O"})
        self.assertEqual(cm.import_review(self.work, self.db), (1, []))

    def test_examples_cover_labels_and_prefer_checked_answers_the_rules_miss(self):
        found = cm.notices(self.db)
        checked = [dict(id="c", event=found[3]["event"], labels=["설문"], source="checked")]
        chosen = cm.pick(checked, cm.silver(found), count=3)
        self.assertEqual(chosen[0]["id"], "c")
        self.assertEqual(len({i["id"] for i in chosen}), 3)
        small = cm.pick(checked, cm.silver(found), budget=400)
        self.assertLessEqual(sum(len(cm.example_prompt(i)) + len(cm.example_answer(i)) for i in small), 400)
        self.assertLess(len(small), 3)

    def test_build_creates_the_model_from_qwen3_with_examples(self):
        calls = []
        with patch.object(llm, "request", side_effect=lambda path, body=None, timeout=2:
                          calls.append((path, body)) or {"status": "success"}):
            examples = cm.build(self.work, self.db)
        self.assertEqual(len(examples), 3)  # Only three analyses agreed with the rules.
        path, body = calls[0]
        self.assertEqual(path, "/api/create")
        self.assertEqual((body["model"], body["from"], body["system"]), (cm.NAME, llm.MODEL, ai.SYSTEM))
        self.assertEqual([m["role"] for m in body["messages"]], ["user", "assistant"] * 3)
        self.assertEqual(json.loads(body["messages"][1]["content"])["candidate"], 0)
        self.assertEqual(body["parameters"]["num_ctx"], ai.CONTEXT + ai.EXAMPLE_CONTEXT)
        text = cm.paths(self.work)["modelfile"].read_text(encoding="utf-8")
        self.assertIn("FROM qwen3:4b", text)
        self.assertEqual(text.count("MESSAGE user"), 3)
        ids = json.loads(cm.paths(self.work)["examples"].read_text(encoding="utf-8"))["ids"]
        self.assertEqual(sorted(ids), ["a", "b", "d"])

    def test_build_explains_an_old_ollama(self):
        with patch.object(llm, "request", side_effect=ValueError("Ollama HTTP 400.")):
            with self.assertRaisesRegex(ValueError, "ollama create luckbunny-steps -f"):
                cm.build(self.work, self.db)

    def test_compare_scores_on_checked_answers_not_used_as_examples(self):
        found = cm.notices(self.db)
        checked = {f"k{i}": dict(id=f"k{i}", event=dict(steps="팔로우 후 댓글"), labels=["팔로우", "댓글"],
                                 source="checked") for i in range(12)}
        cm.write_checked(cm.paths(self.work)["checked"], checked)
        cm.paths(self.work)["examples"].write_text(json.dumps(dict(ids=["k0", "k1"])), encoding="utf-8")

        def assess(event, candidates, model, *, timeout, local):
            self.assertTrue(local)
            self.assertEqual(candidates, [])
            if model == llm.MODEL:
                return 0, ["팔로우"], []
            return 0, ["팔로우", "댓글"], []
        with patch.object(ai, "assess", side_effect=assess):
            scores, checked_only = cm.compare(self.work, self.db, found=found)
        self.assertTrue(checked_only)
        self.assertEqual(scores["규칙"]["total"], 10)
        self.assertEqual(scores["규칙"]["right"], 10)
        self.assertEqual(scores[llm.MODEL]["right"], 0)
        self.assertEqual(scores[cm.NAME]["right"], 10)
        self.assertEqual(scores[llm.MODEL]["labels"]["댓글"], (0, 0, 10))
        self.assertTrue(cm.better(scores))
        report = cm.paths(self.work)["report"].read_text(encoding="utf-8")
        self.assertIn(f"| {cm.NAME} | 10/10 (100%)", report)
        self.assertNotIn("알 수 없어요", report)

    def test_compare_warns_without_enough_checked_answers(self):
        with patch.object(ai, "assess", return_value=(0, ["팔로우"], [])):
            scores, checked_only = cm.compare(self.work, self.db)
        self.assertFalse(checked_only)
        self.assertEqual(scores["규칙"]["total"], 3)
        self.assertIn("알 수 없어요", cm.paths(self.work)["report"].read_text(encoding="utf-8"))

    def test_errors_count_against_a_model(self):
        items = [dict(id="x", event=dict(steps="댓글"), labels=["댓글"])]
        with patch.object(ai, "assess", side_effect=TimeoutError):
            result = cm.score(items, cm.run(items, cm.NAME))
        self.assertEqual((result["right"], result["errors"]), (0, 1))

    def test_use_switches_the_agent_classifier_and_back(self):
        with patch.object(llm, "request", return_value={"models": [{"name": "luckbunny-steps:latest"}]}):
            self.assertEqual(cm.use(cm.NAME), cm.NAME)
            with self.assertRaisesRegex(ValueError, "없어요"):
                cm.use("other-model")
        self.assertEqual(llm.classifier(), cm.NAME)
        self.assertIn("조건 분류 luckbunny-steps", llm.describe()["label"])
        event = dict(source="x", steps="댓글", title="t")
        custom = event_agent.fingerprint(event)
        self.assertEqual(cm.use("base"), llm.MODEL)
        self.assertEqual(llm.classifier(), llm.MODEL)
        self.assertNotEqual(event_agent.fingerprint(event), custom)
        llm.SETTINGS.write_text('{"classifier": "bad name; rm"}', encoding="utf-8")
        self.assertEqual(llm.classifier(), llm.MODEL)

    def test_the_chosen_classifier_runs_locally_with_room_for_examples(self):
        llm.SETTINGS.write_text(json.dumps({"classifier": cm.NAME}), encoding="utf-8")
        sent = []
        reply = dict(message=dict(content='{"candidate": 0, "steps": ["댓글"]}'), done=True)
        cloud = ("a" * 32, "secret-token-value-123", "@cf/meta/llama-test")
        with patch.object(llm.cloud_ai, "settings", return_value=cloud), \
                patch.object(llm.cloud_ai, "chat") as remote, \
                patch.object(llm, "request", side_effect=lambda path, body=None, timeout=2:
                             sent.append(body) or reply):
            self.assertEqual(ai.assess(dict(steps="댓글"), [])[1], ["댓글"])
        remote.assert_not_called()
        self.assertEqual(sent[0]["model"], cm.NAME)
        self.assertEqual(sent[0]["options"]["num_ctx"], ai.CONTEXT + ai.EXAMPLE_CONTEXT)

    def test_wizard_stops_before_comparing_with_nothing_left_to_compare(self):
        with patch.object(llm, "request", side_effect=lambda path, body=None, timeout=2:
                          {"status": "success"} if path == "/api/create" else {"models": [{"name": "qwen3:4b"}]}), \
                patch("builtins.print"):
            self.assertEqual(cm.wizard(self.work, self.db, ask=lambda _: "n"), 0)
        self.assertEqual(llm.classifier(), llm.MODEL)

    def test_wizard_builds_compares_and_asks_before_switching(self):
        checked = {f"k{i}": dict(id=f"k{i}", event=dict(steps="팔로우 후 댓글"), labels=["팔로우", "댓글"],
                                 source="checked") for i in range(16)}
        cm.write_checked(cm.paths(self.work)["checked"], checked)
        answers = iter(["y", "y"])
        names = {"models": [{"name": "qwen3:4b"}, {"name": "luckbunny-steps:latest"}]}

        def request(path, body=None, timeout=2):
            return {"status": "success"} if path == "/api/create" else names
        with patch.object(llm, "request", side_effect=request), \
                patch.object(ai, "assess", return_value=(0, ["팔로우", "댓글"], [])), \
                patch("builtins.print"):
            self.assertEqual(cm.wizard(self.work, self.db, ask=lambda _: next(answers)), 0)
        self.assertTrue(cm.paths(self.work)["review"].exists())
        self.assertEqual(llm.classifier(), cm.NAME)


if __name__ == "__main__":
    unittest.main()
