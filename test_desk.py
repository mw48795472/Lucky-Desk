"""Run with python -m unittest. No network, Ollama or live database needed."""
from datetime import date, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from collect import KST, HOUSE, TICKET, near_date, parse, download, SameSiteRedirect, SOURCES, Request
from collect import CULTURE, DANAWA, SURVEY, SEOUL, LISTINGS, next_listing
from desk import Desk, manual
import rag


DAY = date(2026, 12, 16)
STAMP = datetime(2026, 12, 16, 14, tzinfo=KST)
TICKET_HTML = """
<article data-deal="test" data-winners="100" data-method="nosns" data-ends="2026-12-17T00:00:00+09:00">
<p class="organizer">테스트기관<span>공식</span></p>
<h3 class="benefit"><a href="/deal/123/">아메리카노 기프티콘</a></h3>
<p class="row-steps">설문 제출</p>
<dt>참여 자격</dt><dd>누구나</dd>
<dt>당첨 발표</dt><dd>1월 3일 발표</dd>
<dt>난이도</dt><dd>약 3분</dd></article>
<article data-deal="ad-something"></article>"""
HOUSE_HTML = """
<div class='list_row eh-news-row' data-eh-inline-no='112'>
<div class='list_cates'>댓글</div><sup title='당첨자수'> 20</sup>
<a href="./fgo.php?fnum=112-abc&amp;go=2">응모</a>
<div data-eh-detail-subject='기념 행사'><span class='eh-company-name-text'>과학관</span>
<span class='eh-company-platform'>인스타그램</span>
<span class='eh-gift-name'>도서 상품권</span>
<div class='eh-node-1'><strong>12.17 (D-1)</strong></div>
<div class='eh-node-2'><strong>01.04</strong></div>
<ol class='eh-method-steps'><li>계정 팔로우</li><li>댓글 쓰기</li></ol></div></div>"""


class TestDesk(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Desk(Path(tmp.name) / "test.db")
        self.clock = patch("desk.now", return_value=STAMP)
        self.time = self.clock.start()
        self.addCleanup(self.clock.stop)
        self.ticket = parse(TICKET, TICKET_HTML, DAY)
        self.house = parse(HOUSE, HOUSE_HTML, DAY)
        self.db.update_feed(TICKET, self.ticket)
        self.db.update_feed(HOUSE, self.house)

    def search(self, q):
        return rag.retrieve(q, self.db.events(), DAY)

    def test_sources_and_year_rollover(self):
        self.assertEqual(len(self.db.events()), 2)
        self.assertEqual(self.ticket[0]["end"], "2026-12-16")
        self.assertEqual(self.ticket[0]["announcement"], "2027-01-03")
        self.assertEqual(self.house[0]["announcement"], "2027-01-04")
        self.assertEqual(self.house[0]["winners"], 20)
        self.assertTrue(self.house[0]["url"].endswith("112-abc&go=2"))
        self.assertEqual(near_date("12월 4주차", DAY), "")
        self.assertEqual(near_date("추후 공지", DAY), "")
        with self.assertRaises(ValueError):
            parse(HOUSE, "<html>로그인</html>", DAY)

    def test_exclusive_deadline(self):
        self.assertFalse(self.search("오늘 마감")[0]["closed"])
        self.time.return_value = datetime(2026, 12, 17, tzinfo=KST)
        self.assertEqual(self.search("커피"), [])
        self.assertEqual(len(self.search("종료된 이벤트")), 1)

    def test_only_explicit_entry_urls(self):
        post = "https://www.instagram.com/p/sample"
        def sync(extra, steps="인스타그램 댓글 작성"):
            html = TICKET_HTML.replace("설문 제출", steps).replace("</article>", extra + "</article>", 1)
            self.db.update_feed(TICKET, parse(TICKET, html, DAY))
            return self.search("커피")[0]
        ad = '<a href="https://example.org/post">공유</a>'
        official = f'<a href="{post}/?igsh=abc">공식 페이지에서 참여 <span>↗</span></a>'
        self.assertNotIn("directUrl", sync(ad + '<button data-go="123">공식 페이지에서 참여</button>'))
        self.assertNotIn("directUrl", sync(official + '<a href="https://example.org/other">응모하기</a>'))
        self.assertNotIn("directUrl", sync(official, "설문 제출"))
        self.assertNotIn("directUrl", sync(official + '<a href="https://example.org/other">응모하기</a>', "설문 제출"))
        form = "https://form.naver.com/response/abcd1234"
        response = f'<a href="{form}">네이버폼 바로가기</a>'
        for control in (f'<a href="{form}">공식 페이지에서 참가 <span>↗</span></a>',
                        f'<button data-go="{form}">공식페이지에서 참가하기</button>',
                        f'<a href="https://freeticket.co.kr/go/1" data-href="{form}">공식 페이지에서 참가</a>',
                        f'<a href="#" data-url="{form}" aria-label="공식 페이지에서 참여"></a>'):
            with patch("destinations.CHECKED", {(sync("", "설문 제출")["id"], "2026-12-16"): "https://example.org/old"}):
                item = sync(control, "설문 제출")
                self.assertEqual((item["directKind"], item["directUrl"]), ("listing", form))
        self.assertEqual(sync(official + response, "인스타그램 댓글 작성 후 네이버폼 인증")["directUrl"], form)
        self.assertNotIn("directUrl", sync(response + response.replace("abcd", "efgh"), "네이버폼 인증"))
        self.assertNotIn("directUrl", sync(official.replace("href", 'data-go-for="announce" href')))
        event = sync(ad + official)
        self.assertEqual(event["directUrl"], post)
        self.assertTrue(event["url"].endswith("/deal/123/"))
        entry = dict(id=event["id"], end=event["end"], url="https://facebook.com/brand/posts/123?fbclid=test")
        self.db.set_destination(entry)
        self.db = Desk(self.db.path)
        self.assertEqual(sync(official)["directUrl"], "https://facebook.com/brand/posts/123")
        self.db.set_destination(dict(entry, url=""))
        self.assertEqual(sync(official)["directUrl"],post)
        self.db.set_destination(entry)
        self.ticket[0].update(end="2026-12-17", until="")
        self.db.update_feed(TICKET, self.ticket)
        self.assertNotIn("directUrl", self.search("커피")[0])
        with self.assertRaises(ValueError):
            self.db.set_destination(entry)

    def test_checked_post_is_specific_to_one_deal(self):
        key = self.search("커피")[0]["id"]
        with patch("destinations.CHECKED", {(key, "2026-12-16"): "https://www.instagram.com/p/sample/"}):
            self.assertEqual(self.search("커피")[0]["directKind"], "checked")
            self.assertNotIn("directUrl", self.search("과학관")[0])
            self.time.return_value = datetime(2026, 12, 17, tzinfo=KST)
            self.assertNotIn("directUrl", self.search("종료된 이벤트")[0])

    def test_redirects_and_robots(self):
        request = Request(SOURCES[HOUSE])
        handler = SameSiteRedirect()
        for url in ("http://www.eventhouse.kr/", "https://example.com/"):
            self.assertIsNone(handler.redirect_request(request, None, 302, "", {}, url))
        self.assertIsNotNone(handler.redirect_request(request, None, 302, "", {}, SOURCES[HOUSE]+"rule"))
        missing = handler.redirect_request(request, None, 302, "", {}, "http://www.eventhouse.kr/404.html")
        self.assertEqual(missing.full_url, "https://www.eventhouse.kr/404.html")
        with patch("collect.fetch", return_value="User-agent: *\nDisallow: /sites/") as fetch:
            with self.assertRaises(ValueError):
                download(HOUSE)
            self.assertEqual(fetch.call_count, 1)

    def test_bounded_crawl_deduplicates_pinned_rows(self):
        pages = []
        for n in range(1, 12):
            link = f'<a href="/sites/index.php?p=1&amp;page={n+1}">다음</a>'
            pages.append(HOUSE_HTML + HOUSE_HTML.replace("112", str(200 + n)) + link)
        with patch("collect.fetch", side_effect=["", *pages]) as get, patch("collect.time.sleep"):
            items = download(HOUSE)
        self.assertEqual((items.pages, items.warning, len(items)), (10, "", 11))
        self.assertEqual(get.call_count, 11)  # robots.txt once
        self.assertEqual(get.call_args.args[0], SOURCES[HOUSE]+"index.php?p=1&page=10")
        self.assertEqual([r["key"] for r in items].count("112"), 1)

    def test_repeated_page_and_disallowed_continuation(self):
        first = HOUSE_HTML + '<a href="/sites/index.php?p=1&page=2">2</a>'
        second = first.replace("page=2", "page=3")
        with patch("collect.fetch", side_effect=["", first, second]), patch("collect.time.sleep"):
            items = download(HOUSE)
        self.assertEqual((items.pages, len(items)), (2, 1))
        with patch("collect.fetch", side_effect=["User-agent: *\nDisallow: /sites/index.php", first]):
            items = download(HOUSE)
        self.assertEqual((items.pages, len(items)), (1, 1))
        self.assertIn("제한", items.warning)
        self.assertIsNone(next_listing(HOUSE, '<a href="https://other.test/sites/index.php?p=1&page=2">', 2))
        self.assertIsNone(next_listing(TICKET, '<a href="/go/next?page=2">', 2))
        self.assertEqual(next_listing(DANAWA, '<button aria-label="페이지 2">', 2),
                         SOURCES[DANAWA] + "?page=2")
        self.assertEqual(next_listing(SEOUL, 'onClick="goList(2);"', 2),
                         LISTINGS[SEOUL] + "?search_pageNo=2")

    def test_culture_dialog_uses_actual_listing_page(self):
        row = """<a class="strings__title">공연</a><dt>이벤트 기간</dt><dd>2026.12.01 ~ 2027.01.01</dd>
                 <button onclick="fnGetAplyPage('123')">응모</button>"""
        first = row + '<a href="javascript:fnSearch(2)">2</a>'
        with patch("collect.fetch", side_effect=["", first, row.replace('123','124')]), patch("collect.time.sleep"):
            items = download(CULTURE)
        self.assertEqual(items.pages, 2)
        self.assertTrue(items[1]["url"].startswith(SOURCES[CULTURE]+"&pageIndex=2#:~:text="))

    def test_partial_pages_update_once_and_preserve_personal_state(self):
        key = self.search("과학관")[0]["id"]
        self.db.mark(dict(id=key, state="entered", saved=True, memo="유지"))
        latest = self.db.status()["latest"]
        first = HOUSE_HTML.replace("12.17 (D-1)", "01.17") + '<a href="/sites/index.php?p=1&page=2">2</a>'
        with patch("collect.fetch", side_effect=["", first, OSError()]), patch("collect.time.sleep"), \
                patch("collect.now", return_value=STAMP):
            items = download(HOUSE)
        self.time.return_value += timedelta(hours=1)
        with patch("desk.download", side_effect=lambda source, **kwargs: items if source == HOUSE else []):
            result = self.db.refresh(scheduled=True)
        self.assertEqual(result["partial"], [HOUSE])
        self.assertEqual((result["updated"][HOUSE], result["changes"][HOUSE]), (1, 0))
        feed = next(f for f in self.db.feeds() if f["source"] == HOUSE)
        self.assertEqual((feed["pages"], feed["updated"]), (1, 1))
        self.assertIn("2페이지", feed["error"])
        self.db.update_feed(HOUSE, list(items))
        feed = next(f for f in self.db.feeds() if f["source"] == HOUSE)
        self.assertEqual((feed["updated"], feed["error"]), (0, ""))
        self.assertEqual(self.db.status()["latest"], latest)
        event = self.search("과학관")[0]
        self.assertEqual((event["state"], event["saved"], event["memo"], event["end"]),
                         ("entered", True, "유지", "2027-01-17"))

    def test_deadline_year_and_rolling_window(self):
        for days in (90, 91):
            end = (DAY + timedelta(days=days)).isoformat()
            self.db.write_manual(dict(title=f"신년 {days}", method="기타", end=end))
        self.db.write_manual(dict(title="2027년 행사", method="기타"))
        for q in ["27년도 꺼는 없어?", "2027년 마감", "내년 마감"]:
            self.assertEqual([e["title"] for e in self.search(q)], ["신년 90", "신년 91"])
        self.assertEqual({e["source"] for e in self.search("2027년 발표")}, {TICKET, HOUSE})
        for q in ["향후 90일 이내 마감", "오늘부터 90일 안에 마감"]:
            self.assertEqual([e["days"] for e in self.search(q)], [0, 1, 90])

    def test_search_and_hard_constraints(self):
        for q in ["이번 주 마감하는 커피 쿠폰 이벤트 찾아줘", "100명 이상 뽑는 이벤트", "SNS 없이 참여",
                  "3분 이내 설문", "오늘 마감", "당첨 인원이 많은 이벤트", "테스트기관"]:
            self.assertEqual(self.search(q)[0]["source"], TICKET, q)
        self.assertEqual(self.search("인스타그램 댓글")[0]["source"], HOUSE)
        for q in ["없는브랜드", "내일 커피", "댓글 없이 상품권", "설문 101명 이상", "SNS 없이 댓글"]:
            self.assertEqual(self.search(q), [], q)

    def test_personal_state_survives_sync_and_restart(self):
        key = self.search("커피")[0]["id"]
        self.db.mark({"id": key, "state": "entered", "saved": True, "memo": "비공개"})
        self.ticket[0]["title"] = "새 커피"
        self.db.update_feed(TICKET, self.ticket)
        self.db = Desk(self.db.path)
        event = self.search("저장한 커피")[0]
        self.assertEqual(event["title"], "새 커피")
        self.assertEqual(event["memo"], "비공개")
        self.assertNotIn("비공개", rag.passage(event, "커피"))
        self.assertEqual(event["state"], "entered")
        self.db.mark({"id":key,"state":"won"})
        self.assertEqual(self.search("당첨된 이벤트")[0]["applied"], event["applied"])
        self.assertEqual(len(self.db.events()), 2)
        with self.assertRaises(ValueError):
            self.db.remove(key)

    def test_manual_records(self):
        fields = dict(title="한라산 전시회", method="기타", url="https://example.org/event", steps="전시관 관람")
        key = self.db.write_manual(fields)
        self.assertEqual(self.search("전시관")[0]["id"], key)
        with self.assertRaises(ValueError):
            self.db.write_manual(fields)
        self.db.write_manual(dict(fields, title="등산 행사", id=key))
        self.assertEqual(self.search("등산")[0]["id"], key)
        self.db.remove(key)
        self.assertEqual(len(self.db.events()), 2)
        for url in ["javascript:alert(1)", "data:,oops", "file:///test", "https://user@host", "http://a b"]:
            with self.assertRaises(ValueError):
                manual(dict(fields, url=url))

    def test_refresh_partial_failure(self):
        self.time.return_value = datetime(2026, 12, 17, tzinfo=KST)
        replies = [OSError("offline"), self.house] + [[] for _ in list(SOURCES)[2:]]
        with patch("desk.download", side_effect=replies) as get:
            result = self.db.refresh()
            self.db.refresh()
            self.assertEqual(get.call_count, len(SOURCES))
            self.assertEqual(result["failed"], [TICKET])
        self.assertTrue(self.db.feeds()[0]["error"])
        self.assertFalse(self.db.feeds()[1]["error"])
        self.assertEqual(len(self.db.events()), 2)

    def test_hourly_collection_and_lease(self):
        other = Desk(self.db.path)
        with self.db.collecting():
            with self.assertRaises(ValueError):
                other.refresh(scheduled=True)
        with patch("desk.download", return_value=[]) as get:
            other.refresh(scheduled=True)
            self.assertEqual(get.call_count, len(SOURCES)-2)
            self.assertTrue(self.db.status()["scheduled"])
            self.time.return_value += timedelta(minutes=59)
            self.db.refresh(auto=True)
            self.assertEqual(get.call_count, len(SOURCES)-2)
            self.time.return_value += timedelta(minutes=1)
            self.db.refresh(auto=True)
            self.assertEqual(get.call_count, 2*len(SOURCES)-2)

    def test_alerts_survive_restart_without_renotifying(self):
        self.assertEqual(self.db.status()["unread"], 2)
        latest = self.db.status()["latest"]
        self.db.read_one(self.db.events()[0]["id"])
        self.assertEqual(Desk(self.db.path).status()["unread"], 1)
        new = dict(self.house[0], key="new")
        expired = dict(self.house[0], key="past", end="2026-12-15")
        self.assertEqual(self.db.update_feed(HOUSE, [new, new, expired]), 1)
        self.db.read_alerts(latest)
        self.assertEqual(self.db.update_feed(HOUSE, [dict(self.house[0], title="변경")]), 0)
        self.assertEqual(self.db.status()["unread"], 1)
        self.assertEqual(sum(e["unread"] for e in self.db.events()), 1)
        self.db.write_manual({"title": "직접 등록", "method": "기타"})
        self.assertEqual(self.db.status()["latest"], latest+1)

    def test_no_notifications_for_existing_records_after_upgrade(self):
        with self.db.connect() as db:
            db.execute("DROP TABLE alerts")
            db.execute("DROP TABLE collector")
        upgraded = Desk(self.db.path)
        upgraded.update_feed(TICKET, self.ticket)
        self.assertFalse(upgraded.status()["unread"])
        self.assertEqual(len(upgraded.events()), 2)

    def test_more_sources(self):
        danawa = """<tr><td>진행중</td><td>제조사</td><td>퀴즈</td>
        <td><a href="/test_261216">제품 찾기<span> (새 창)</span></a></td>
        <td>2026.12.16<!-- -->~<!-- -->2026.12.22</td><td>2026.12.23</td></tr>"""
        item, = parse(DANAWA, danawa, DAY)
        self.assertEqual(item["end"], "2026-12-22")
        self.assertEqual(item["title"], "제품 찾기")
        self.assertEqual(item["announcement"], "2026-12-23")
        self.assertEqual(item["method"], "퀴즈")
        with self.assertRaises(ValueError):
            parse(DANAWA, danawa.replace("/test_261216", "//example.org"), DAY)
        concert = """<a class="strings__title">공연 &lt;겨울&gt;</a>
        <dt>이벤트 기간</dt><dd>2026-12-16~2027-01-03</dd>
        <dt>당첨자 발표</dt><dd>2027-01-04</dd>
        <button onclick="fnGetAplyPage('135', this);">응모하기</button>"""
        item, = parse(CULTURE, concert, DAY)
        self.assertEqual((item["key"], item["end"], item["title"]), ("135", "2027-01-03", "공연 <겨울>"))
        survey = """<div class="onvy_tit">패널 조사</div><div class="period">2026.12.10 ~ 2026.12.22</div>
        <th>참여혜택</th><td>1,000명 추첨</td><div onclick="f_qestnopen('onvy',0, 35, 'ING','')">참여하기</div>"""
        item, = parse(SURVEY, survey, DAY)
        self.assertEqual(item["winners"], 1000)
        self.assertEqual(item["method"], "설문")
        mission = """<a href="/missions/123" class="goEventDetail"><img alt="인증 행사">
        <p class="tit ellipsis_60">시민 참여</p><p class="date">2026.12.01. ~ 2026.12.31.</p>
        <span class="flag_md event">진행중</span></a>"""
        item, = parse(SEOUL, mission, DAY)
        self.assertEqual(item["url"], "https://mediahub.seoul.go.kr/missions/123")
        self.assertEqual(item["method"], "인증")
        self.assertEqual(parse(SEOUL, mission.replace("진행중","완료").replace("flag_md event","flag_md closed"), DAY), [])
        for source in SOURCES:
            with self.assertRaises(ValueError):
                parse(source, "<html>알 수 없는 페이지</html>", DAY)

    def test_generated_answer_citations(self):
        hits = self.search("설문")
        with patch("rag.ollama") as chat:
            self.assertEqual(rag.answer("질문", []), "")
            chat.assert_not_called()
            chat.return_value = {"message":{"content":'{"answer":"설문에 응답하세요.", "source":1}'}}
            self.assertIn("[1]", rag.answer("질문", hits))
            chat.return_value = {"message":{"content":'{"answer":"없는 자료입니다.", "source":2}'}}
            self.assertEqual(rag.answer("질문", hits), "")
