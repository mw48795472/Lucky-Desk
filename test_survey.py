import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
import survey as s


class SurveyTests(unittest.TestCase):
    def test_google(self):
        rows = [
            [1, "의견", None, 1, [[1, None, 1]]],
            [2, "선호", None, 2, [[2, [["가"], ["나"]], 0]]],
            [4, "다음", None, 8],
            [3, "전화번호", None, 0, [[3, None, 1]]],
        ]
        data = [None, [None, rows, None, None, None, None, None, None, "설문제목"]]
        title, items = s.google("var FB_PUBLIC_LOAD_DATA_ = " + json.dumps(data) + ";")
        self.assertEqual(title, "설문제목")
        self.assertTrue(items[0]["required"])
        self.assertEqual(items[1]["options"], ["가", "나"])
        self.assertEqual(items[2]["page"], 2)
        self.assertEqual([i["kind"] for i in items], ["text", "choice", "manual"])

    def test_restricted(self):
        for obj in [
            {"restricted": True},
            {"status": "CLOSED"},
            {"options": {"allowAnonymous": False}},
        ]:
            with self.assertRaises(s.Problem):
                s.naver(obj)
        with self.assertRaisesRegex(s.Problem, "로그인"):
            s.google("https://accounts.google.com")

    def test_redirect(self):
        url = "https://forms.gle/abc123"
        with patch.object(
            s,
            "read",
            side_effect=HTTPError(
                url, 302, "Redirect", {"Location": "https://example.org"}, None
            ),
        ) as read:
            with self.assertRaises(s.Problem):
                s.scrape(url)
            read.assert_called_once()
        self.assertEqual(s.canonical(url + "?entry.1=secret"), url)

    def test_local_korean_drafting(self):
        body = dict(question="개선할 점", notes="야간 안내", consent=True)
        mixed = {"message": {"content": "야간 안내가 key입니다."}}
        normal = {"message": {"content": "밤에도 안내를 받을 수 있으면 좋겠습니다."}}
        with patch.object(s.rag, "ollama", side_effect=[mixed, normal]) as model:
            self.assertEqual(s.draft(body)["draft"], normal["message"]["content"])
            self.assertEqual(model.call_count, 2)
        with patch.object(s.rag, "ollama", return_value=mixed) as model:
            with self.assertRaisesRegex(s.Problem, "한국어"):
                s.draft(body)
            self.assertEqual(model.call_count, 2)

    def test_privacy(self):
        with patch.object(s.rag, "ollama") as read:
            for extra in [
                dict(consent=False),
                dict(notes="test@example.org"),
                dict(question="Full Name"),
                dict(context="010 0000 0000"),
                dict(notes=""),
            ]:
                body = dict(question="건의 사항", notes="달력 개선", consent=True)
                with self.assertRaises(s.Problem):
                    s.draft({**body, **extra})
            read.assert_not_called()


if __name__ == "__main__":
    unittest.main()
