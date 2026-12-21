import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qsl, urlsplit

import auto_entry as a

URL = "https://docs.google.com/forms/d/e/1FAIpQLSabcdefghijkl/viewform"


def page(rows, email=1):
    data = [None, [None, rows, None, None, None, None, None, None, "경품 응모",
                   None, [None, None, None, None, None, None, email]]]
    return ('<input type="hidden" name="fbzx" value="-123">'
            "<script>var FB_PUBLIC_LOAD_DATA_ = " + json.dumps(data) + ";</script>")


ROWS = [
    [1, "성함", None, 0, [[101, None, 1]]],
    [2, "연락처", None, 0, [[102, None, 1]]],
    [3, "기대평", None, 1, [[103, None, 1]]],
    [9, "다음", None, 8],
    [4, "개인정보 수집 및 이용", None, 2, [[104, [["동의합니다"], ["동의하지 않습니다"]], 1]]],
    [5, "관심 상품", None, 4, [[105, [["커피"], ["케이크"]], 0]]],
    [6, "방문일", None, 9, [[106, None, 0]]],
]
EVENT = dict(id="e1", title="커피 이벤트", closed=False, state="open", directUrl=URL, url="", steps="", details="")


class AutoEntryTests(unittest.TestCase):
    def setUp(self):
        tmp = Path(tempfile.mkdtemp())
        self.patches = [patch.object(a, "RUNTIME", tmp), patch.object(a, "PROFILE", tmp / "p.json"),
                        patch.object(a, "LOG", tmp / "log.jsonl")]
        for p in self.patches:
            p.start()
        a.save_profile(dict(name="홍길동", phone="010-1234-5678", email="me@example.com"))

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def plan(self, rows=ROWS, email=1):
        return a.plan(EVENT, fetch=lambda url, data=None: (url, page(rows, email)))

    def test_plan_maps_profile_and_kinds(self):
        p = self.plan()
        kinds = {q["title"]: (q["kind"], q["value"]) for q in p["questions"]}
        self.assertEqual(kinds["성함"], ("text", "홍길동"))
        self.assertEqual(kinds["연락처"], ("text", "010-1234-5678"))
        self.assertEqual(kinds["기대평"], ("text", ""))
        self.assertEqual(kinds["개인정보 수집 및 이용"][0], "consent")
        self.assertEqual(kinds["관심 상품"][0], "multi")
        self.assertEqual(kinds["방문일"][0], "unsupported")
        self.assertFalse(p["autoSubmit"])

    def test_prefill_needs_consent_tick(self):
        p = self.plan()
        answers = {"1": "홍길동", "2": "010", "3": "좋아요", "5": ["커피", "케이크"]}
        r = a.prefill(p, answers)
        q = parse_qsl(urlsplit(r["url"]).query)
        self.assertIn(("entry.105", "커피"), q)
        self.assertIn(("entry.105", "케이크"), q)
        self.assertNotIn("entry.104", dict(q))
        self.assertEqual(r["missing"], ["개인정보 수집 및 이용"])
        q = dict(parse_qsl(urlsplit(a.prefill(p, answers, consent=True)["url"]).query))
        self.assertEqual(q["entry.104"], "동의합니다")
        with self.assertRaises(ValueError):
            a.prefill(p, {"5": ["없는 선택지"]})

    def test_holds(self):
        for event, reason in [(dict(EVENT, closed=True), "마감"), (dict(EVENT, state="entered"), "이미"),
                              (dict(EVENT, directUrl="https://www.suto.co.kr/x"), "이용규칙"),
                              (dict(EVENT, directUrl="", steps=URL + " " + URL.replace("abc", "xyz")), "여러"),
                              (dict(EVENT, directUrl="https://form.naver.com/response/abcdef"), "읽지 못")]:
            with self.assertRaisesRegex(a.Hold, reason):
                a.plan(event, fetch=lambda url, data=None: (url, page(ROWS)))
        with self.assertRaisesRegex(a.Hold, "로그인"):
            a.plan(EVENT, fetch=lambda url, data=None: ("https://accounts.google.com/x", ""))
        with self.assertRaisesRegex(a.Hold, "로그인"):
            self.plan(email=2)

    def test_submit_is_opt_in_and_spaced(self):
        p = self.plan()
        answers = {"1": "홍길동", "2": "010", "3": "좋아요"}
        with self.assertRaisesRegex(a.Hold, "바로 제출"):
            a.submit(p, answers, consent=True)
        a.save_profile(dict(name="홍길동", autoSubmit=True))
        with self.assertRaisesRegex(a.Hold, "필수"):
            a.submit(p, answers, fetch=lambda *x: (None, ""))
        sent, waits = [], []
        def fetch(url, data=None):
            sent.append((url, dict(parse_qsl(data.decode()))))
            return url, "<p>응답이 기록되었습니다.</p>"
        a._last[0] = float("-inf")
        with patch.object(a.time, "monotonic", return_value=5.0):
            self.assertTrue(a.submit(p, answers, consent=True, fetch=fetch, sleep=waits.append))
        self.assertEqual(waits, [])
        self.assertTrue(sent[0][0].endswith("/formResponse"))
        self.assertEqual(sent[0][1]["entry.104"], "동의합니다")
        self.assertEqual(sent[0][1]["pageHistory"], "0,1")
        with patch.object(a.time, "monotonic", return_value=10.0):
            a.submit(p, answers, consent=True, fetch=fetch, sleep=waits.append)
        self.assertEqual(waits, [a.GAP - 5.0])
        with self.assertRaisesRegex(a.Hold, "완료되지"):
            a.submit(p, answers, consent=True, fetch=lambda *x: (None, page(ROWS)), sleep=lambda s: None)
        p["captcha"] = True
        with self.assertRaisesRegex(a.Hold, "CAPTCHA"):
            a.submit(p, answers, consent=True, fetch=fetch)

    def test_log_has_no_personal_details(self):
        class DB:
            marked = []
            def events(self):
                return [EVENT]
            def mark(self, fields):
                self.marked.append(fields)
        db = DB()
        with patch.object(a, "_fetch", lambda url, data=None: (url, page(ROWS))):
            r = a.handle(db, dict(action="prefill", id="e1", answers={"1": "홍길동"}))
        self.assertIn("entry.101", r["url"])
        a.handle(db, dict(action="done", id="e1", url=URL))
        self.assertEqual(db.marked, [dict(id="e1", state="entered")])
        text = a.LOG.read_text(encoding="utf-8")
        self.assertNotIn("홍길동", text)
        self.assertNotIn("010", text)
        self.assertEqual([r["result"] for r in a.history()], ["submitted", "opened"])

    def test_naver_plan_and_payload(self):
        url = "https://form.naver.com/response/AbCdEf123"
        data = dict(status="IN_PROGRESS", title="네이버 응모", pages=[
            dict(questions=[dict(id=30, title="이름", type="SHORT_TEXT", options=dict(required=True)),
                            dict(id=31, title="메뉴", type="CHOICE")]),
            dict(questions=[dict(id=32, title="기대평", type="LONG_TEXT")])])
        seen = []
        def fetch(target, data_=None):
            seen.append(target)
            return target, json.dumps(data)
        p = a.plan(dict(EVENT, directUrl=url), fetch=fetch)
        self.assertEqual(seen, ["https://survey-api.naver.com/api/form/surveys/AbCdEf123/access"])
        self.assertTrue(p["naver"])
        self.assertFalse(p["autoSubmit"])
        self.assertEqual([(q["kind"], q["value"]) for q in p["questions"]],
                         [("text", "홍길동"), ("unsupported", ""), ("text", "")])
        payload = a.naver_payload(p, {"30": "홍길동", "32": "기대돼요", "": "x"})
        self.assertEqual(payload["personal"], True)
        self.assertEqual([(r["qid"], r["page"], r["type"]) for r in payload["rows"]],
                         [("30", 1, "SHORT_TEXT"), ("32", 2, "LONG_TEXT")])
        with self.assertRaises(a.Hold):
            a.naver_payload(p, {})
        with self.assertRaisesRegex(a.Hold, "로그인"):
            a.parse_naver(dict(status="IN_PROGRESS", restricted=True))
        a.save_profile(dict(name="홍길동", autoSubmit=True))
        with patch.object(a, "_fetch", fetch):
            class DB:
                def events(self):
                    return [dict(EVENT, directUrl=url)]
            for action in ("prefill", "submit"):
                with self.assertRaisesRegex(a.Hold, "직접 제출"):
                    a.handle(DB(), dict(action=action, id="e1", answers={}))
            r = a.handle(DB(), dict(action="naver", id="e1", answers={"30": "홍길동"}))
        self.assertEqual(r["rows"][0]["answer"], "홍길동")
        self.assertNotIn("홍길동", a.LOG.read_text(encoding="utf-8"))

    def test_profile_validation(self):
        with self.assertRaises(ValueError):
            a.save_profile(dict(phone="call me"))
        with self.assertRaises(ValueError):
            a.save_profile(dict(email="nope"))
        self.assertEqual(a.profile_key("휴대폰 번호"), "phone")
        self.assertEqual(a.profile_key("인스타그램 아이디"), "instagram")
        self.assertEqual(a.profile_key("배송지 주소"), "address")


if __name__ == "__main__":
    unittest.main()
