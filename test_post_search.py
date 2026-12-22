"""Run with python -m unittest. No network, search key or live database needed."""
from datetime import date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import collect
from collect import HOUSE, KST, Listings
from desk import Desk
import event_agent
import post_search

DAY = date(2026, 12, 22)
STAMP = datetime(2026, 12, 22, 15, tzinfo=KST)
POST = "https://www.instagram.com/p/DhAbCdEf123"
HOME = "https://www.instagram.com/koroad_official/"
# The page format since 2026-12-19.
ROW = """<div class='list_row eh-news-row' data-eh-inline-no='323701'>
<div class='list_cates'>댓글/단문 </div><sup title='당첨자수'> 40</sup>
<a href="./fgo.php?fnum=323701-abc&amp;go=2">응모</a>
<div data-eh-detail-subject='잘 지킨 교통안전 수칙 자랑하고 상품권 받자 이벤트!!'>
<span class='eh-company-name-text'>한국도로교통공단 </span><span class='eh-company-platform'>인스타그램</span>
<span class='eh-gift-name'>온누리 모바일 상품권</span>
<div class="eh-cat-slim-dates"><div><span>시작일</span><strong>12/22</strong></div>
<div><span>마감일</span><strong>12/27</strong></div><div><span>발표일</span><strong>01/03</strong></div></div>
<ol class='eh-method-steps'><li>인스타 팔로우</li><li>교통안전 수칙 댓글 작성</li></ol></div></div>"""


def hit(link=POST, title='한국도로교통공단 on Instagram: "교통안전 수칙 자랑 이벤트"',
        description="올해 잘 지킨 교통안전 수칙을 자랑해 주세요. 기간 ~12/27, 40명 추첨"):
    return dict(link=link, title=title, description=description)


ACCOUNT = hit(HOME, "한국도로교통공단 (@koroad_official) • Instagram photos and videos",
              "한국도로교통공단 공식 인스타그램 입니다 다함께 #교통안전")


class TestPostSearch(unittest.TestCase):
    def setUp(self):
        for name in ("desk.now", "collect.now", "event_agent.now"):
            clock = patch(name, return_value=STAMP)
            clock.start()
            self.addCleanup(clock.stop)
        self.event = collect.parse(HOUSE, ROW, DAY)[0]

    def choose(self, *hits, **changes):
        return post_search.choose(dict(self.event, **changes), hits)

    def test_new_schedule_format(self):
        self.assertEqual((self.event["end"], self.event["announcement"]), ("2026-12-27", "2027-01-03"))
        self.assertEqual(self.event["winners"], 40)

    def test_matching_post_beats_account(self):
        self.assertEqual(self.choose(ACCOUNT, hit()), (POST, HOME))
        self.assertEqual(self.choose(hit(POST + "/?igsh=abc"))[0], POST)

    def test_account_is_never_a_post(self):
        self.assertEqual(self.choose(ACCOUNT), ("", HOME))
        # Same name twice, or no sign of an official account: offer nothing.
        fake = dict(ACCOUNT, link="https://www.instagram.com/koroad_officiai/")
        self.assertEqual(self.choose(ACCOUNT, fake), ("", ""))
        self.assertEqual(self.choose(hit("https://www.instagram.com/koroad/", "한국도로교통공단 (@koroad)", "교통")), ("", ""))
        self.assertEqual(self.choose(dict(ACCOUNT, title="도로교통 소식 (@koroad_official)")), ("", ""))

    def test_reject_wrong_posts(self):
        wrong = {
            "reposted by another account": hit(title="이벤트모음 on Instagram: 한국도로교통공단 교통안전 수칙 이벤트"),
            "other deadline": hit(description="교통안전 수칙 자랑 이벤트 ~12/20, 40명 추첨"),
            "last year": hit(description="2025년 교통안전 수칙 자랑 이벤트 40명 추첨"),
            "winners notice": hit(description="교통안전 수칙 자랑 이벤트 당첨자 발표 40명"),
            "no deadline or count": hit(description="교통안전 수칙 자랑 이벤트에 참여해 주세요"),
            "other topic": hit(title="한국도로교통공단 on Instagram", description="신호등 이름 짓기 ~12/27 40명"),
            "other platform": hit("https://www.facebook.com/koroad/posts/123456789"),
            "search page": hit("https://www.instagram.com/explore/tags/event/"),
            "lookalike domain": hit("https://www.instagram.com.example.org/p/DhAbCdEf123"),
        }
        for name, item in wrong.items():
            with self.subTest(name):
                self.assertEqual(self.choose(item), ("", ""))

    def test_two_equal_posts_need_review(self):
        self.assertEqual(self.choose(hit(), hit("https://www.instagram.com/p/Other12345"))[0], "")

    def test_city_hall_and_generic_names(self):
        event = dict(self.event, host="포천시")
        self.assertTrue(post_search.owned(event, "포천시청 (@pocheon) • Instagram"))
        self.assertFalse(post_search.owned(event, "포천시 맛집 (@food) • Instagram"))
        self.assertFalse(post_search.owned(dict(event, host="서울시 청년성장특별시"), "서울시 (@seoul) • Instagram"))

    def test_fill_limits_and_retries(self):
        calls = []
        def search(text):
            calls.append(text)
            return [ACCOUNT]
        items = [dict(self.event, url=f"{self.event['url']}{i}") for i in range(12)]
        self.assertTrue(post_search.fill(items, {}, search))
        self.assertEqual(len(calls), post_search.SEARCHES)
        self.assertNotIn("http", calls[0])
        self.assertIn("한국도로교통공단 인스타그램", calls[0])
        # The next run handles the remaining two only, and keeps earlier results.
        previous = {e["url"]: e for e in items}
        again = [{k: v for k, v in e.items() if k != "webLink"} for e in items]
        calls.clear()
        post_search.fill(again, previous, search)
        self.assertEqual(len(calls), 2)
        self.assertTrue(all(e["webLink"]["account"] == HOME for e in again))
        # A new day retries, but not forever. A changed event starts over.
        for tries, title, expected in ((1, None, 1), (3, None, 0), (3, "바뀐 행사", 1)):
            old = dict(self.event, webLink=dict(post="", account=HOME, checked="2026-12-21", tries=tries))
            calls.clear()
            post_search.fill([dict(self.event, **({"details": title} if title else {}))], {old["url"]: old}, search)
            self.assertEqual(len(calls), expected)

    def test_skip_events_with_a_link(self):
        for extra in (dict(entryUrl="https://form.naver.com/response/abc"), dict(end="2026-12-21"),
                      dict(platform="웹사이트"), dict(directory={"url": "x"})):
            item = dict(self.event, **extra)
            post_search.fill([item], {}, lambda text: self.fail("searched"))
            self.assertNotIn("webLink", item)

    def test_no_key_keeps_results(self):
        old = dict(self.event, webLink=dict(post=POST, account="", checked="2026-12-20", tries=1))
        item = dict(self.event)
        self.assertTrue(post_search.fill([item], {old["url"]: old}, None))
        self.assertEqual(item["webLink"]["post"], POST)
        with patch.dict("os.environ", {"LUCKY_OLLAMA_API_KEY": ""}):
            self.assertIsNone(post_search.provider(None))

    def test_dashboard(self):
        with TemporaryDirectory() as tmp:
            db = Desk(Path(tmp) / "test.db")
            def refresh(hits, **changes):
                item = dict(self.event, **changes)
                rows = Listings()
                rows.append(item)
                search = (lambda text: hits) if isinstance(hits, list) else hits
                with patch("desk.download", side_effect=lambda s, **k: rows if s == HOUSE else Listings()), \
                        patch("entry_directory.fill"), patch("post_search.provider", return_value=search), \
                        db.connect() as conn:
                    conn.executescript("DELETE FROM alerts; DELETE FROM events")
                    conn.execute("UPDATE feeds SET attempted=''")
                    conn.commit()
                    db.refresh()
                return db.events()[0]
            event = refresh([hit(), ACCOUNT])
            self.assertEqual((event["directUrl"], event["directKind"]), (POST, "post"))
            self.assertNotIn("channelPage", event)
            event = refresh([ACCOUNT])
            self.assertFalse(event.get("directUrl"))
            self.assertEqual(list(event["channelPage"]), ["주최사 인스타그램 계정", HOME])
            # A form still has to be submitted, so the post is only a related link.
            event = refresh([hit()], steps="인스타 팔로우 교통안전 수칙 구글폼 작성 및 제출")
            self.assertFalse(event.get("directUrl"))
            self.assertEqual([list(r) for r in event["relatedLinks"]], [["주최사 게시물", POST]])
            def broken(text):
                raise OSError
            refresh(broken)
            feed = next(f for f in db.feeds() if f["source"] == HOUSE)
            self.assertIn("검색에 실패", feed["error"])
            self.assertEqual(feed["size"], 1)

    def test_tampered_result_is_ignored(self):
        for found in ("x", dict(post="https://evil.example/p/abcdef"), dict(account="https://www.instagram.com/p/abcdef/"),
                      dict(post="https://www.facebook.com/a/posts/12345")):
            event = dict(self.event, webLink=found)
            post_search.attach(event)
            self.assertFalse(event.get("directUrl") or event.get("channelPage"))

    def test_link_button_uses_same_evidence(self):
        text = hit()["title"] + " " + hit()["description"]
        self.assertTrue(event_agent.trusted_match(self.event, POST, text, {}))
        self.assertFalse(event_agent.trusted_match(self.event, POST, text.replace("12/27", "12/20"), {}))
        self.assertFalse(event_agent.trusted_match(self.event, HOME, text, {}))


if __name__ == "__main__":
    unittest.main()
