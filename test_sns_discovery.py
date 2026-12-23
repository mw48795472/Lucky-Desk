import json
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from desk import Desk
import sns_discovery as s

TODAY = date(2026, 12, 22)


def hit(link, title="커피 이벤트", desc="팔로우하고 댓글 남기면 추첨 증정 ~12/31"):
    return dict(link=link, title=f"<b>{title}</b>", description=desc)


class SnsDiscoveryTests(unittest.TestCase):
    def test_post_links_only(self):
        ok = {
            "https://www.instagram.com/p/AbC123xyz/?igsh=x": "https://www.instagram.com/p/AbC123xyz",
            "https://instagram.com/brand/reel/AbC123xyz/": "https://www.instagram.com/brand/reel/AbC123xyz",
            "https://www.facebook.com/brand/posts/pfbid0abc12": "https://www.facebook.com/brand/posts/pfbid0abc12",
        }
        for raw, want in ok.items():
            self.assertEqual(s.post_link(raw), want)
        for bad in ["https://www.instagram.com/brand/", "https://www.instagram.com/explore/tags/이벤트/",
                    "https://www.facebook.com/login", "https://blog.naver.com/x/1",
                    "http://www.instagram.com/p/AbC123xyz/", "https://www.facebook.com/permalink.php?x=1"]:
            self.assertEqual(s.post_link(bad), "", bad)

    def test_deadline(self):
        self.assertEqual(s.deadline("기간 ~12/31 까지", TODAY), "2026-12-31")
        self.assertEqual(s.deadline("1월 5일까지 응모", TODAY), "2027-01-05")
        self.assertEqual(s.deadline("마감: 2026.12.20", TODAY), "2026-12-20")
        self.assertEqual(s.deadline("12월 이벤트", TODAY), "")

    def test_discover_filters_and_dedupes(self):
        calls = []

        def search(query, app_id, secret, kind):
            calls.append((query, kind))
            return [
                hit("https://www.instagram.com/p/Good12345/"),
                hit("https://www.instagram.com/p/Good12345/?utm_source=x"),
                hit("https://www.instagram.com/p/Old123456/", desc="댓글 이벤트 ~12/01"),
                hit("https://www.instagram.com/p/Done12345/", desc="이벤트 당첨자 발표 안내"),
                hit("https://www.instagram.com/p/Plain1234/", title="오늘의 커피", desc="맛있어요"),
                hit("https://www.instagram.com/brand/", desc="이벤트 진행 중"),
                hit("https://www.facebook.com/brand/posts/12345678", title="페북 경품", desc="퀴즈 정답 맞히면 경품"),
            ]

        items = s.discover(("id", "secret"), search=search, today=TODAY)
        self.assertEqual(len(calls), len(s.QUERIES) * len(s.KINDS))
        self.assertEqual([i["url"] for i in items], ["https://www.instagram.com/p/Good12345",
                                                     "https://www.facebook.com/brand/posts/12345678"])
        first, second = items
        self.assertEqual(first["source"], s.SNS_FEED)
        self.assertEqual(first["end"], "2026-12-31")
        self.assertEqual(first["platform"], "인스타그램")
        self.assertTrue(first["sns"])
        self.assertEqual(first["title"], "커피 이벤트")
        self.assertEqual(second["method"], "퀴즈")

        def broken(*_):
            raise ValueError("down")
        with self.assertRaisesRegex(ValueError, "naver.json"):
            s.discover(("id", "secret"), search=broken, today=TODAY)

    def test_suggest_accounts(self):
        events = [
            dict(host="커피사", closed=False, steps="인스타그램 @CoffeeBrand 팔로우",
                 url="https://www.instagram.com/coffeebrand/"),
            dict(host="커피사", closed=True, details="https://instagram.com/coffeebrand",
                 relatedLinks=[["페이스북", "https://www.facebook.com/coffeepage"]]),
            dict(host="다른", closed=False, url="https://www.instagram.com/p/AbC123xyz/",
                 steps="https://www.instagram.com/explore/ https://www.instagram.com/watched/"),
        ]
        rows = s.suggest(events, watched=["@watched"])
        self.assertEqual([(r["provider"], r["account"], r["events"], r["open"]) for r in rows],
                         [("instagram", "coffeebrand", 2, 1), ("facebook", "coffeepage", 1, 0)])
        self.assertEqual(rows[0]["hosts"], ["커피사"])
        self.assertEqual(rows[0]["url"], "https://www.instagram.com/coffeebrand/")

    def test_follow_reuses_an_enabled_token(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "social.json"
            with self.assertRaisesRegex(ValueError, "API 계정이 없어요"):
                path.write_text(json.dumps({"feeds": []}))
                s.follow(path, "instagram", "coffeebrand")
            base = dict(enabled=True, provider="instagram", ig_user_id="123", account="mine", token="t" * 20)
            path.write_text(json.dumps({"feeds": [base]}))
            self.assertEqual(s.follow(path, "instagram", "coffeebrand"), "인스타그램 · coffeebrand")
            feeds = json.loads(path.read_text())["feeds"]
            self.assertEqual(feeds[1], dict(provider="instagram", token="t" * 20, ig_user_id="123",
                                            enabled=True, account="coffeebrand"))
            with self.assertRaisesRegex(ValueError, "이미"):
                s.follow(path, "instagram", "CoffeeBrand")
            with self.assertRaisesRegex(ValueError, "숫자 ID"):
                s.follow(path, "facebook", "coffeepage")

    def test_desk_runs_it_only_with_a_search_key(self):
        with TemporaryDirectory() as tmp:
            db = Desk(Path(tmp) / "desk.db")
            self.assertNotIn(s.SNS_FEED, [f["source"] for f in db.feeds()])
            (Path(tmp) / "naver.json").write_text(json.dumps(dict(client_id="abcd", client_secret="efgh")))
            self.assertIn(s.SNS_FEED, [f["source"] for f in db.feeds()])
            item = s.listing(s.SNS_FEED, "k1", "인스타 이벤트", "2099-01-01", link="https://www.instagram.com/p/AbC123xyz")
            item.update(source=s.SNS_FEED, platform="인스타그램", sns=True, host="인스타그램")
            with patch("desk.download", return_value=[]), patch.object(s, "discover", return_value=[item]) as run:
                result = db.refresh()
            run.assert_called_once_with(("abcd", "efgh"), known=set())
            self.assertEqual(result["changes"][s.SNS_FEED], 1)
            self.assertIn("https://www.instagram.com/p/AbC123xyz", [e["url"] for e in db.events()])


if __name__ == "__main__":
    unittest.main()
