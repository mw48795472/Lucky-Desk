import json
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from desk import Desk, link_posts
import insta_notice as n
import sns_discovery
import social

POSTED = date(2026, 12, 1)
CAPTION = """☕ 겨울 신메뉴 출시 기념 댓글 이벤트 ☕

📅 기간: 12/1(월) ~ 12/15(일)
📢 당첨자 발표: 12/20(토) 개별 DM
🎁 경품: 스타벅스 아메리카노 T 기프티콘

✔ 참여 방법
1. @brand 팔로우
2. 게시물 좋아요
3. 친구 2명 태그하고 댓글 남기기
4. 스토리에 공유하면 당첨 확률 UP!

추첨을 통해 30명에게 드립니다.
#이벤트 #댓글이벤트"""


def feed(account="brand"):
    return dict(provider="instagram", enabled=True, ig_user_id="55", account=account, token="fake-token")


def media(*posts):
    return {"business_discovery": {"media": {"data": list(posts)}}}


def post(code, caption, comments=None, day="2026-12-01"):
    out = dict(id=str(abs(hash(code)) % 10**12), caption=caption, permalink=f"https://www.instagram.com/p/{code}/",
               timestamp=day + "T09:00:00+0000")
    if comments is not None:
        out["comments_count"] = comments
    return out


class ReadTests(unittest.TestCase):
    def test_reads_the_conditions(self):
        kind, f = n.read(CAPTION, POSTED)
        self.assertEqual(kind, "event")
        self.assertEqual((f["end"], f["announcement"], f["winners"]), ("2026-12-15", "2026-12-20", 30))
        self.assertEqual(f["prize"], "스타벅스 아메리카노 T 기프티콘")
        self.assertEqual(f["actions"], ["팔로우", "좋아요", "댓글", "친구 태그 2명", "스토리 공유"])
        self.assertEqual(f["method"], "댓글")
        self.assertEqual(n.steps(f).splitlines()[0], "참여 방법: 팔로우 · 좋아요 · 댓글 · 친구 태그 2명 · 스토리 공유")

    def test_winners(self):
        self.assertEqual(n.read("1등 1명 아이패드\n2등(5명) 에어팟\n3등 30명 커피 이벤트", POSTED)[1]["winners"], 36)
        self.assertEqual(n.read("총 100명에게 드립니다 이벤트\n추첨 10명은 커피", POSTED)[1]["winners"], 100)
        self.assertEqual(n.read("친구 3명 태그 시 추첨 이벤트", POSTED)[1]["winners"], 0)
        self.assertEqual(n.read("팔로워 1만명 기념! 추첨 5명 이벤트", POSTED)[1]["winners"], 5)

    def test_dates(self):
        def when(text):
            f = n.read(text + "\n댓글 이벤트", POSTED)[1]
            return f["end"], f["announcement"]
        self.assertEqual(when("1월 5일까지 응모"), ("2027-01-05", ""))
        self.assertEqual(when("📅 12/3 - 12/9"), ("2026-12-09", ""))
        self.assertEqual(when("기간 12/1~12/10 / 발표 12/14"), ("2026-12-10", "2026-12-14"))
        self.assertEqual(when("마감 2026.12.20 23:59"), ("2026-12-20", ""))
        self.assertEqual(when("기간 중 5.5만원 상당 경품"), ("", ""))
        self.assertEqual(when("마감 9/1"), ("", ""))  # Long before the post: not this event's.
        self.assertEqual(when("마감 12/20\n발표 12/10"), ("2026-12-20", ""))

    def test_closed_sale_and_plain_posts(self):
        self.assertEqual(n.read("[당첨자 발표]\n@abc @def 축하드려요 이벤트", POSTED)[0], "closed")
        self.assertEqual(n.read("이벤트가 종료되었습니다. 감사합니다", POSTED)[0], "closed")
        self.assertEqual(n.read("당첨자 발표 12/20 · 추첨 이벤트", POSTED)[0], "event")
        self.assertEqual(n.read("당첨자 발표는 DM으로 개별 연락드려요. 추첨 이벤트", POSTED)[0], "event")
        self.assertEqual(n.read("공구 오픈! 구매 링크는 프로필. 사은품 증정 이벤트", POSTED)[0], "sale")
        self.assertEqual(n.read("#광고 신제품 출시 이벤트 할인", POSTED)[0], "sale")
        self.assertEqual(n.read("공구 오픈 기념 댓글 이벤트, 추첨 3명", POSTED)[0], "event")
        self.assertEqual(n.read("오늘의 커피", POSTED)[0], "none")

    def test_post_keys(self):
        self.assertEqual(n.post_key("https://www.instagram.com/brand/p/AbC123xyz/?igsh=x"), "AbC123xyz")
        self.assertEqual(n.post_key("https://www.instagram.com/reel/XyZ98765/"), "XyZ98765")
        self.assertEqual(n.post_key("https://www.instagram.com/brand/"), "")
        event = dict(url="https://freeticket.co.kr/1", directUrl="https://www.instagram.com/p/AAAAA1/",
                     relatedLinks=[["주최사 게시물", "https://www.instagram.com/p/BBBBB2"], ["홈", "https://x.com"]])
        self.assertEqual(n.post_keys(event), {"AAAAA1", "BBBBB2"})


class ModelTests(unittest.TestCase):
    caption = "커피 이벤트\n추첨 7명 · 메가커피 아메리카노\n12.15 자정 종료 예정\n12.18 결과 안내"

    def test_keeps_only_what_the_caption_shows(self):
        reply = dict(end="2026-12-15", announcement="2026-12-18", winners=7, prize="메가커피 아메리카노")
        self.assertEqual(n.checked(reply, self.caption, POSTED), reply)
        invented = dict(end="2026-12-24", announcement="2026-12-10", winners=70, prize="아이패드")
        self.assertEqual(n.checked(invented, self.caption, POSTED), {})
        self.assertEqual(n.checked(dict(end="nonsense", winners="7"), self.caption, POSTED), {})

    def test_asker_budget_and_failures(self):
        calls = []

        def chat(body, timeout, local):
            calls.append((body["model"], local))
            self.assertIn(self.caption, body["messages"][1]["content"])
            return {"message": {"content": json.dumps(dict(end="2026-12-15", announcement="", winners=0, prize=""))}}

        ask = n.Asker(limit=1, chat=chat, ready=True)
        self.assertEqual(ask(self.caption, POSTED), {"end": "2026-12-15"})
        self.assertEqual(ask(self.caption, POSTED), {})
        self.assertEqual(len(calls), 1)
        self.assertTrue(calls[0][1])
        self.assertEqual(n.Asker(chat=chat, ready=False)(self.caption, POSTED), {})

        def broken(*_, **__):
            raise OSError("ollama is off")
        self.assertEqual(n.Asker(chat=broken, ready=True)(self.caption, POSTED), {})

    def test_fill_only_without_an_end(self):
        fields = n.read(self.caption, POSTED)[1]
        self.assertEqual(fields["end"], "")
        filled = n.fill(fields, self.caption, POSTED, lambda *_: {"end": "2026-12-15", "winners": 9})
        self.assertEqual((filled["end"], filled["winners"], filled["filled"]), ("2026-12-15", 7, "AI"))
        self.assertIn("AI", n.steps(filled))
        dated = dict(fields, end="2026-12-20")
        self.assertIs(n.fill(dated, self.caption, POSTED, lambda *_: self.fail("asked")), dated)
        self.assertEqual(n.fill(fields, self.caption, POSTED, None), fields)


class FeedTests(unittest.TestCase):
    def test_feed_reads_filters_and_reuses(self):
        replies = media(post("Open11", CAPTION, comments=412), post("Done22", "당첨을 축하드립니다! 이벤트 종료"),
                        post("Sale33", "공구 오픈 이벤트, 구매 링크는 프로필"), post("Old44", "마감 11/20 댓글 이벤트", day="2026-11-10"),
                        post("Known55", CAPTION), post("Plain66", "오늘의 커피"))
        with patch("social.request_json", return_value=replies):
            items = social.download_feed("인스타그램 · brand", feed(), known={"Known55"}, today=POSTED)
        self.assertEqual(items.skipped, {"closed": 1, "sale": 1, "past": 1, "merged": 1})
        [item] = items
        self.assertEqual(item["url"], "https://www.instagram.com/p/Open11")
        self.assertEqual((item["end"], item["announcement"], item["winners"], item["comments"]),
                         ("2026-12-15", "2026-12-20", 30, 412))
        self.assertEqual(item["title"], "스타벅스 아메리카노 T 기프티콘 이벤트 · 12/1 게시")
        self.assertNotIn("겨울 신메뉴", json.dumps(item, ensure_ascii=False))

        # An unchanged caption is not read again, and only the comment count moves.
        again = media(post("Open11", CAPTION, comments=500))
        with patch("social.request_json", return_value=again), patch("insta_notice.read") as read:
            [later] = social.download_feed("인스타그램 · brand", feed(), previous={item["url"]: item}, today=POSTED)
        read.assert_not_called()
        self.assertEqual({k: v for k, v in later.items() if k != "comments"},
                         {k: v for k, v in item.items() if k != "comments"})
        self.assertEqual(later["comments"], 500)

    def test_turns_estimates_and_same_posts(self):
        feeds = [feed(f"brand{i}") for i in range(12)]
        with TemporaryDirectory() as tmp, patch("desk.download", return_value=[]), \
                patch("social.request_json", return_value=media(post("Open11", "댓글 이벤트\n추첨 30명", comments=412))) as request:
            db = Desk(Path(tmp) / "test.sqlite3")
            db.social_feeds = social.configured_feeds({"feeds": feeds})
            db.refresh(scheduled=True)
            self.assertEqual(request.call_count, 10)
            db.refresh(scheduled=True)
            self.assertEqual(request.call_count, 12)
            db.refresh(scheduled=True)
            self.assertEqual(request.call_count, 12)
            events = db.events()
            self.assertEqual(len(events), 12)
            first = events[0]
            self.assertEqual((first["applicants"], first["drawWinners"], first["applicantsEstimate"]), (412, 30, "댓글 수"))
            # Twelve accounts sharing one post are one event.
            self.assertEqual(len({e["group"] for e in events}), 1)
            self.assertTrue(all(e["samePost"] for e in events))
            # A typed count replaces the estimate.
            db.save_draw(dict(id=first["id"], end=first["end"], listed=first["winners"], drawWinners=30, applicants=900))
            typed = db.events(first["id"])[0]
            self.assertEqual((typed["applicants"], typed.get("applicantsEstimate")), (900, None))

    def test_listing_owns_its_instagram_post(self):
        listing = dict(id="a", group="host|2026-12-15|30|웹사이트", sns=False, created="2026-12-01",
                       url="https://freeticket.co.kr/1", directUrl="https://www.instagram.com/p/Open11/")
        sns = dict(id="b", group="b", sns=True, created="2026-11-30", url="https://www.instagram.com/p/Open11")
        other = dict(id="c", group="c", sns=True, created="2026-11-30", url="https://www.instagram.com/p/Other9")
        link_posts([sns, other, listing])
        self.assertEqual(sns["group"], listing["group"])
        self.assertTrue(sns["samePost"] and listing["samePost"])
        self.assertEqual(other["group"], "c")
        self.assertNotIn("samePost", other)


class AskTests(unittest.TestCase):
    events = [dict(closed=False, steps="인스타그램 @CoffeeBrand 팔로우"),
              dict(closed=True, details="https://instagram.com/coffeebrand"),
              dict(closed=False, steps="인스타그램 @once 팔로우"),
              dict(closed=True, steps="인스타그램 @gone 팔로우"), dict(closed=True, steps="인스타그램 @gone 댓글")]

    def test_asks_about_repeat_brands_with_a_token(self):
        self.assertEqual(sns_discovery.ask(self.events, [], [feed()]),
                         [dict(account="coffeebrand", events=2, open=1)])
        self.assertEqual(sns_discovery.ask(self.events, ["@coffeebrand"], [feed()]), [])
        self.assertEqual(sns_discovery.ask(self.events, [], []), [])
        self.assertEqual(sns_discovery.ask(self.events, [], [feed()] * social.MAX_FEEDS), [])


if __name__ == "__main__":
    unittest.main()
