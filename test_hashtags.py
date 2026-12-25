"""Hashtag slots, seasonal tags and collection against a fake Graph API."""
from datetime import date, datetime, timedelta
from hashlib import sha256
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch
from urllib.parse import parse_qsl, urlsplit

from collect import KST
from desk import Desk
import hashtags as h
import seasons
import social

AT = datetime(2026, 12, 24, 10, 0, tzinfo=KST)
FEED = dict(provider="instagram", enabled=True, ig_user_id="55", account="mine", token="fake-token-123")
BRAND = """☕ 연말 감사 댓글 이벤트

기간: 12/24 ~ 12/31
발표: 1/5
경품: 메가커피 아메리카노

참여 방법
1. @megabrand 팔로우
2. 댓글로 친구 1명 태그

추첨 20명 #댓글이벤트 #이벤트"""
TEA = "🍵 새해 맞이 추첨 이벤트\n마감 1/3까지\n경품: 티 세트\n@teabrand 팔로우하고 댓글 남기기"


def post(code, caption, day="2026-12-24", comments=None):
    out = dict(id=str(int(sha256(code.encode()).hexdigest()[:10], 16)), caption=caption,
               permalink=f"https://www.instagram.com/p/{code}/", timestamp=day + "T01:00:00+0000")
    if comments is not None:
        out["comments_count"] = comments
    return out


def settings(**changes):
    return h.configured({"feeds": [FEED], "hashtags": dict(dict(enabled=True), **changes)})


def tag_id(tag):
    return str(int(sha256(tag.encode()).hexdigest()[:12], 16))


class FakeGraph:
    """Answers the four Graph API requests the collector makes."""

    def __init__(self, media, accounts=None, searched=None):
        self.media, self.accounts, self.searched, self.paths = media, accounts or {}, searched, []
        self.ids = {}

    def __call__(self, host, path, *, bearer="", **_):
        assert host == "graph.facebook.com" and bearer == "fake-token-123"
        assert "access_token" not in path
        self.paths.append(path)
        parts = urlsplit(path)
        query = dict(parse_qsl(parts.query))
        if parts.path.endswith("/recently_searched_hashtags"):
            if self.searched is None:
                raise ValueError("API 응답 400")
            # "live": the tags this fake account has queried, as Meta would list them.
            ids = list(self.ids) if self.searched == "live" else self.searched
            return {"data": [{"id": i} for i in ids]}
        if parts.path.endswith("/ig_hashtag_search"):
            assert query["user_id"] == "55"
            self.ids[tag_id(query["q"])] = query["q"]
            return {"data": [{"id": tag_id(query["q"])}]}
        found = re.fullmatch(r"/v\d+\.0/(\d+)/recent_media", parts.path)
        if found:
            assert query["user_id"] == "55" and query["limit"] == "50" and "username" not in query["fields"]
            return {"data": self.media.get(self.ids[found[1]], [])}
        account = re.search(r"username\(([^)]+)\)", query.get("fields", ""))
        if account and account[1] in self.accounts:
            return {"business_discovery": {"media": {"data": self.accounts[account[1]]}}}
        raise ValueError("API 응답 400")


class SeasonTests(unittest.TestCase):
    def tags(self, day, **kw):
        return [r["tag"] for r in seasons.pick(date.fromisoformat(day), **kw)]

    def test_picks_follow_the_calendar(self):
        self.assertEqual(self.tags("2026-12-24"), ["크리스마스이벤트", "연말이벤트", "새해이벤트", "겨울이벤트", "기대평이벤트"])
        self.assertEqual(self.tags("2027-02-03")[:3], ["설날이벤트", "발렌타인이벤트", "졸업이벤트"])
        self.assertEqual(self.tags("2028-01-10")[:2], ["새해이벤트", "설날이벤트"])  # 설날 2028 is January 27.
        self.assertEqual(self.tags("2027-04-28")[:3], ["어린이날이벤트", "어버이날이벤트", "가정의달이벤트"])
        self.assertEqual(self.tags("2027-09-05")[0], "추석이벤트")
        self.assertEqual(self.tags("2027-06-10"), list(seasons.CANDIDATES[:5]))  # Nothing on: year-round tags.

    def test_lunar_table_covers_the_coming_years(self):
        for year in range(2026, 2034):
            self.assertIn(year, seasons.SEOLLAL)
            self.assertIn(year, seasons.CHUSEOK)
        self.assertEqual(seasons.SEOLLAL[2027], "02-07")
        self.assertEqual(seasons.CHUSEOK[2028], "10-03")

    def test_notices_and_results_reorder(self):
        notices = [dict(title="새해 맞이 커피 이벤트"), dict(title="새해 선물"), dict(prize="신년 다이어리"),
                   dict(title="겨울 이벤트", closed=True)]
        rows = seasons.pick(date(2026, 12, 24), notices)
        self.assertEqual((rows[0]["tag"], rows[0]["hits"]), ("새해이벤트", 3))
        self.assertEqual(self.tags("2026-12-24", weak={"크리스마스이벤트"})[:3],
                         ["연말이벤트", "새해이벤트", "크리스마스이벤트"])
        self.assertNotIn("기대평이벤트", self.tags("2027-06-10", weak={"기대평이벤트"}))


class SlotTests(unittest.TestCase):
    def test_configured(self):
        self.assertIsNone(h.configured({"feeds": [FEED]}))
        s = settings(pinned=["#기대평이벤트", "댓글이벤트"])
        self.assertEqual((len(s["fixed"]), s["pinned"], s["base"]), (25, ["기대평이벤트"], ("55", "fake-token-123")))
        self.assertIsNone(h.configured({"feeds": [], "hashtags": {"enabled": True}})["base"])
        self.assertEqual(settings(fixed=["커피이벤트"])["fixed"], ["커피이벤트"])
        for bad in (dict(enabled="yes"), dict(pinned=["a"] * 6), dict(fixed=["커피 이벤트"]), dict(other=1)):
            with self.assertRaises(ValueError):
                h.configured({"feeds": [FEED], "hashtags": bad})

    def test_never_more_than_thirty_in_seven_days(self):
        s, state = settings(), h.load(Path("/nonexistent"))
        tags = h.plan(s, state, AT.date(), at=AT)
        self.assertEqual(len(tags), 30)
        self.assertEqual(tags[:25], s["fixed"])
        self.assertEqual(tags[25:], ["크리스마스이벤트", "연말이벤트", "새해이벤트", "겨울이벤트", "기대평이벤트"])
        state["foreign"] = 3
        self.assertEqual(len(h.plan(s, state, AT.date(), at=AT)), 27)

    def test_new_seasonal_tags_wait_for_a_free_slot(self):
        s, state = settings(), h.load(Path("/nonexistent"))
        start = datetime(2026, 12, 21, 9, 0, tzinfo=KST)
        for tag in h.plan(s, state, start.date(), at=start):
            state["used"][tag] = start.isoformat()
        monday = datetime(2026, 12, 28, 8, 0, tzinfo=KST)
        early = h.plan(s, state, monday.date(), at=monday)
        self.assertEqual(state["season"]["since"], "2026-12-28")
        self.assertIn("응원이벤트", state["season"]["tags"])
        self.assertNotIn("크리스마스이벤트", state["season"]["tags"])
        self.assertNotIn("응원이벤트", early)  # The old week's slots free at 9:00.
        self.assertEqual(len(early), 29)
        later = h.plan(s, state, monday.date(), at=monday + timedelta(hours=2))
        self.assertIn("응원이벤트", later)
        self.assertEqual(len(later), 30)

    def test_week_keeps_its_tags_until_monday_or_a_change(self):
        s, state = settings(), h.load(Path("/nonexistent"))
        first = h.season(s, state, AT.date(), at=AT)["tags"]
        notices = [dict(title="새해 이벤트")] * 5
        self.assertEqual(h.season(s, state, date(2026, 12, 27), notices, at=AT)["tags"], first)
        pinned = settings(pinned=["기대평이벤트"])
        self.assertEqual(h.season(pinned, state, AT.date(), at=AT)["tags"][0], "기대평이벤트")
        manual = settings(auto_season=False, pinned=["기대평이벤트"])
        self.assertEqual(h.season(manual, state, AT.date(), at=AT)["tags"], ["기대평이벤트"])

    def test_sync_with_the_account(self):
        state = h.load(Path("/nonexistent"))
        state["ids"] = {"댓글이벤트": "1", "이벤트": "2", "커피이벤트": "3"}
        state["used"] = {"댓글이벤트": (AT - timedelta(days=1)).isoformat(), "커피이벤트": (AT - timedelta(days=2)).isoformat()}
        with patch("social.request_json", return_value={"data": [{"id": "1"}, {"id": "2"}, {"id": "99"}]}):
            self.assertTrue(h.sync(state, ("55", "t"), AT))
        self.assertEqual(state["foreign"], 1)
        self.assertEqual(state["used"]["이벤트"], AT.isoformat(timespec="seconds"))
        self.assertNotIn("커피이벤트", state["used"])  # Meta says its 7 days are over.
        before = json.dumps(state)
        with patch("social.request_json", side_effect=ValueError("API 응답 400")):
            self.assertFalse(h.sync(state, ("55", "t"), AT))
        self.assertEqual(json.dumps(state), before)

    def test_weak_tags(self):
        state = h.load(Path("/nonexistent"))
        week = (AT - timedelta(days=7)).isoformat()
        state["stats"] = {"a": dict(since=week, posts=30, events=0), "b": dict(since=week, posts=30, events=1),
                          "c": dict(since=AT.isoformat(), posts=30, events=0), "d": dict(since=week, posts=3, events=0)}
        self.assertEqual(h.weak(state, AT), {"a"})

    def test_pages_follow_next_without_the_token_in_the_address(self):
        pages = [{"data": [post(f"P{i}", "x") for i in range(50)],
                  "paging": {"next": "https://graph.facebook.com/v27.0/7/recent_media?user_id=55&access_token=leak&after=QQ"}},
                 {"data": [post("Last", "x")], "paging": {}}]
        with patch("social.request_json", side_effect=pages) as request:
            self.assertEqual(len(h.recent("7", ("55", "fake-token-123"))), 51)
        second = request.call_args_list[1].args[1]
        self.assertIn("after=QQ", second)
        self.assertNotIn("leak", second)
        foreign = [{"data": [post(f"P{i}", "x") for i in range(50)], "paging": {"next": "https://evil.example/7/recent_media"}}]
        with patch("social.request_json", side_effect=foreign) as request:
            h.recent("7", ("55", "t"))
        self.assertEqual(request.call_count, 1)

    def test_organizer(self):
        self.assertEqual(h.organizer("@friend 태그 · @Brand.Kr 팔로우 필수"), "brand.kr")
        self.assertEqual(h.organizer("@shop 계정을 팔로우하고 @friend 태그"), "shop")
        self.assertEqual(h.organizer("문의 me@mail.com · @first 와 @second"), "first")
        self.assertEqual(h.organizer("멘션 없음"), "")


class CollectTests(unittest.TestCase):
    def graph(self):
        media = {
            "댓글이벤트": [post("MegaOrig1", BRAND, comments=240), post("Regram0001", "#리그램 @megabrand 님의 게시물\n" + BRAND),
                        post("Intl000001", "Giveaway! Follow @intl and comment to win"),
                        post("Recruit001", "체험단 모집 이벤트 10명 추첨 마감 12/30"),
                        post("Winners001", "[당첨자 발표] 축하드립니다 이벤트"),
                        post("OldEvent01", "댓글 이벤트 마감 12/20 추첨 3명", day="2026-12-18"),
                        post("Xmas1", "🎄 크리스마스 댓글 이벤트\n마감 12/28\n추첨 10명\n경품: 조각 케이크")],
            "이벤트": [post("MegaOrig1", BRAND, comments=240), post("Regram0002", "이벤트 참여합니다 @megabrand\n\n" + BRAND),
                    post("RegramTea01", "#리그램 @teabrand\n" + TEA), post("RegramGhost", "#리그램 @ghostbrand\n댓글 이벤트 마감 12/30 경품 커피"),
                    post("Sale000001", "공구 오픈 이벤트, 구매 링크는 프로필"),
                    post("Listed1", "@listedbrand 팔로우 추첨 이벤트 마감 12/30"),
                    post("Subscribed1", "@subbrand 팔로우 댓글 이벤트 마감 12/30")],
        }
        accounts = {"megabrand": [post("MegaOrig1", BRAND)], "teabrand": [post("TeaOrig1", TEA, day="2026-12-23")],
                    "ghostbrand": []}
        return FakeGraph(media, accounts, searched="live")

    def test_collects_merges_and_keeps_no_participant_posts(self):
        graph = self.graph()
        with TemporaryDirectory() as tmp, patch("social.request_json", side_effect=graph):
            path = Path(tmp) / "hashtags.json"
            items = h.collect(settings(), path, known={"Listed1"}, subscribed={"SubBrand"}, at=AT)
            state = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(items.skipped, dict(foreign=1, recruit=1, closed=1, past=1, sale=1, merged=2, regram=1))
        by = {insta_notice_key(i["url"]): i for i in items}
        self.assertEqual(set(by), {"MegaOrig1", "TeaOrig1", "Xmas1"})
        mega = by["MegaOrig1"]
        self.assertEqual((mega["end"], mega["announcement"], mega["winners"], mega["prize"]),
                         ("2026-12-31", "2027-01-05", 20, "메가커피 아메리카노"))
        self.assertEqual((mega["hostCheck"], mega["regrams"], mega["comments"], mega["host"]),
                         ("verified", 2, 240, "@megabrand"))
        self.assertEqual(mega["foundTags"], ["댓글이벤트", "이벤트"])
        self.assertEqual(mega["relatedLinks"], [["주최 계정", "https://www.instagram.com/megabrand/"]])
        self.assertEqual((by["TeaOrig1"]["hostCheck"], by["TeaOrig1"]["regrams"]), ("verified", 1))
        self.assertEqual((by["Xmas1"]["host"], by["Xmas1"]["hostCheck"]), ("인스타그램", ""))
        stored = json.dumps(list(items), ensure_ascii=False)
        for private in ("Regram0001", "Regram0002", "RegramTea01", "RegramGhost", "연말 감사", "참여합니다"):
            self.assertNotIn(private, stored)
        self.assertEqual(len(state["used"]), 30)
        self.assertEqual(state["stats"]["댓글이벤트"], dict(since=AT.isoformat(timespec="seconds"), posts=7, events=2))
        self.assertEqual(state["season"]["tags"][0], "크리스마스이벤트")
        self.assertEqual(state["missing"], {"ghostbrand": AT.isoformat(timespec="seconds")})

        # Next run: the same posts reuse what was read, are not verified again or counted twice.
        graph.paths.clear()
        later = AT + timedelta(hours=2)
        with TemporaryDirectory() as tmp2, patch("social.request_json", side_effect=graph):
            path = Path(tmp2) / "hashtags.json"
            path.write_text(json.dumps(state), encoding="utf-8")
            again = h.collect(settings(), path, known={"Listed1"}, subscribed={"subbrand"}, at=later,
                              previous={i["url"]: i for i in items})
            state = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual({insta_notice_key(i["url"]) for i in again}, {"MegaOrig1", "TeaOrig1", "Xmas1"})
        self.assertFalse([p for p in graph.paths if "business_discovery" in p])  # Found, or missing within 12 hours.
        self.assertFalse([p for p in graph.paths if "ig_hashtag_search" in p])
        self.assertEqual({i["url"]: i["hostCheck"] for i in again}, {i["url"]: i["hostCheck"] for i in items})
        self.assertEqual(state["stats"]["댓글이벤트"]["events"], 2)
        self.assertEqual(state["stats"]["댓글이벤트"]["posts"], 14)

    def test_fails_only_when_every_tag_fails(self):
        with TemporaryDirectory() as tmp, patch("social.request_json", side_effect=ValueError("API 응답 403")):
            with self.assertRaisesRegex(ValueError, "앱 심사"):
                h.collect(settings(), Path(tmp) / "hashtags.json", at=AT)
        with self.assertRaisesRegex(ValueError, "꺼져"):
            h.collect(settings(enabled=False), at=AT)

    def test_status_reads_no_network(self):
        with TemporaryDirectory() as tmp, patch("social.request_json", side_effect=AssertionError("network")):
            s = h.status(settings(pinned=["기대평이벤트"]), Path(tmp) / "hashtags.json", at=AT)
        self.assertEqual((s["enabled"], s["ready"], s["used"], s["limit"], s["next"]), (True, True, 0, 30, "2026-12-28"))
        self.assertEqual(len(s["fixed"]), 25)
        self.assertEqual([(r["tag"], r["pinned"]) for r in s["season"][:2]],
                         [("기대평이벤트", True), ("크리스마스이벤트", False)])
        self.assertEqual(h.status(None)["configured"], False)

    def test_update_writes_only_allowed_settings(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "social.json"
            path.write_text(json.dumps({"feeds": [FEED], "hashtags": {"enabled": False}}), encoding="utf-8")
            s = h.update(path, dict(enabled=True, pinned=["#기대평이벤트"]))
            self.assertEqual((s["enabled"], s["pinned"]), (True, ["기대평이벤트"]))
            saved = social.settings(path)
            self.assertEqual(saved["hashtags"], dict(enabled=True, pinned=["기대평이벤트"]))
            self.assertEqual(saved["feeds"][0]["token"], "fake-token-123")
            for bad in (dict(pinned=[f"t{i}" for i in range(6)]), dict(pinned=["커피 이벤트"]), dict(enabled="on")):
                with self.assertRaises(ValueError):
                    h.update(path, bad)


def insta_notice_key(url):
    import insta_notice
    return insta_notice.post_key(url)


class DeskTests(unittest.TestCase):
    def test_runs_only_when_on_scheduled_and_every_two_hours(self):
        config = {"feeds": [dict(FEED, account="subbrand")], "hashtags": {"enabled": True}}
        item = social.listing(h.HASHTAG_FEED, "1", "커피 이벤트 · 12/24 게시", "2026-12-31",
                              link="https://www.instagram.com/p/TagPost1")
        item.update(source=h.HASHTAG_FEED, platform="인스타그램", sns=True, host="@megabrand")
        with TemporaryDirectory() as tmp, patch("desk.download", return_value=[]), \
                patch("social.download_feed", return_value=social.Feed()) as feed, \
                patch("hashtags.collect", return_value=social.Feed([item])) as run:
            db = Desk(Path(tmp) / "test.sqlite3")
            self.assertNotIn(h.HASHTAG_FEED, [f["source"] for f in db.feeds()])
            db.social_feeds = social.configured_feeds(config)
            db.hashtags = h.configured(config)
            self.assertIn(h.HASHTAG_FEED, [f["source"] for f in db.feeds()])
            db.refresh()
            run.assert_not_called()
            db.refresh(scheduled=True)
            run.assert_called_once()
            self.assertEqual(run.call_args.args[1], Path(tmp) / "hashtags.json")
            self.assertEqual(run.call_args.kwargs["subscribed"], {"subbrand"})
            db.refresh(scheduled=True)
            self.assertEqual(run.call_count, 1)
            self.assertIn("https://www.instagram.com/p/TagPost1", [e["url"] for e in db.events()])
            # A subscribed account still reads a post the hashtags found first.
            with db.connect() as c:
                c.execute("UPDATE feeds SET attempted='2000-01-01T00:00:00+09:00'")
            db.refresh(scheduled=True)
            self.assertNotIn("TagPost1", feed.call_args.kwargs["known"])
            self.assertEqual(run.call_count, 2)


class ServerTests(unittest.TestCase):
    def test_status_and_settings(self):
        from server import Handler
        import rag
        with TemporaryDirectory() as tmp:
            config = Path(tmp) / "social.json"
            config.write_text(json.dumps({"feeds": [FEED], "hashtags": {"enabled": False}}), encoding="utf-8")
            server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            server.db = Desk(Path(tmp) / "test.sqlite3")
            server.answers = rag.LocalAnswers()
            worker = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
            worker.start()
            try:
                def call(fields):
                    connection = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
                    connection.request("POST", "/api/sns", json.dumps(fields).encode(), {"Content-Type": "application/json"})
                    response = connection.getresponse()
                    body = json.loads(response.read())
                    connection.close()
                    return response.status, body
                self.assertEqual(call({"action": "hashtags"})[1]["configured"], False)
                server.db.hashtags = h.configured(social.settings(config))
                with patch("social.CONFIG", config), patch("social.request_json", side_effect=AssertionError):
                    status, body = call({"action": "hashtagSettings", "enabled": True, "pinned": ["기대평이벤트"],
                                         "fixed": ["hack"]})
                self.assertEqual(status, 200)
                self.assertTrue(body["enabled"])
                self.assertEqual(body["season"][0]["tag"], "기대평이벤트")
                self.assertEqual(json.loads(config.read_text(encoding="utf-8"))["hashtags"],
                                 dict(enabled=True, pinned=["기대평이벤트"]))
                self.assertTrue(server.db.hashtags["enabled"])
            finally:
                server.shutdown()
                server.server_close()
                worker.join(3)


if __name__ == "__main__":
    unittest.main()
