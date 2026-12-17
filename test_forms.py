"""Offline checks for published response addresses and independent form listings."""
from datetime import datetime
from email.message import Message
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import collect
from desk import Desk
import destinations
import entry_directory as directory
import entry_forms as forms
from test_desk import HOUSE_HTML, TICKET_HTML

AT = datetime(2099, 5, 15, 11, tzinfo=collect.KST)
GOOGLE = "https://docs.google.com/forms/d/e/abc1234567890xyz/viewform"
NAVER = "https://form.naver.com/response/abc1234"
SHORT = "https://forms.gle/abcDEF123"
ROW = dict(id="safety-survey", page=directory.ROOT+"events/safety-survey",
           host=dict(name="안전재단", verified=True), title="안전재단 안전 설문",
           totalWinners=100, startsAt="2099-05-01", endsAt="2099-05-28", endsAtTime="17:00",
           prizes=[dict(name="커피 교환권")], channel="google_form", lastVerifiedAt="2099-05-14")


def page(row=ROW, url=GOOGLE):
    return (f'<link rel="canonical" href="{row["page"]}">'
            '<header><p>안전재단</p><h1>안전 설문</h1></header>'
            '<dt>기간</dt><dd>2099.05.01 ~ 5.28</dd><dt>발표</dt><dd>2099.6.02</dd>'
            f'<dt>응모 주소</dt><dd><a href="{url}">참여</a></dd>'
            f'<dt>주최자 공지</dt><dd><a href="{NAVER}">다른 공지</a></dd>'
            '<h2>응모 순서</h2><ol><li>설문에 응답하고 제출</li></ol>')


class FormTests(TestCase):
    def test_only_response_pages_and_no_prefilled_data(self):
        for link in (GOOGLE.replace("/forms/", "/forms/u/2/")+"?usp=sf_link", GOOGLE+"?embedded=true",
                     GOOGLE+"?usp=sharing&utm_source=example"):
            self.assertEqual(forms.canonical_form(link), GOOGLE)
        for link in (GOOGLE+"?entry.12=username", GOOGLE+"?token=secret", GOOGLE+"#personal",
                     GOOGLE.replace("viewform","edit"), GOOGLE.replace("viewform","formResponse"),
                     GOOGLE.replace("google.com","google.com.example.org"), NAVER+"?next=unsafe",
                     NAVER.replace("response","edit"), GOOGLE.replace("https:", "http:")):
            with self.subTest(link=link):
                self.assertFalse(forms.canonical_form(link))
        self.assertEqual(forms.canonical_form("https://bizformplus.kakao.com/?formId=MA-120"),
                         "https://bizformplus.kakao.com?formId=MA-120")

    def test_visible_response_only(self):
        for fragment in (f'<a href="{GOOGLE}">접수</a>', f'응모 주소 ({GOOGLE}).',
                         f'<iframe src="{GOOGLE}?embedded=true"></iframe>',
                         f'<button data-url="{GOOGLE}">바로 가기</button>'):
            with self.subTest(fragment=fragment):
                self.assertEqual(forms.form_links(fragment), {GOOGLE})
        self.assertEqual(forms.form_links(f'<script>{GOOGLE}</script><div hidden><a href="{GOOGLE}">폼</a></div>'
                                         f'<aside>{GOOGLE}</aside><a href="{NAVER}">당첨자 발표</a>'
                                         f'<a href="{NAVER}">공유</a><div class="ad">{GOOGLE}</div>'
                                         f'<a href="{GOOGLE}" data-share>공유</a>'), set())

    def test_ticket_control_filters_prefilled_answers_and_handles_wrapped_forms(self):
        private = GOOGLE + "?entry.1=private"
        fragment = (f'<article class="detail" data-deal="fest" data-ends="{AT.isoformat()}" '
                    f'data-official-url="{private}"><a href="{private}">공식 페이지에서 참가</a></article>')
        self.assertEqual(collect.detail_links(fragment, "fest", AT.isoformat()), set())
        wrapped = f"https://www.google.com/url?q={GOOGLE}"
        self.assertEqual(collect.detail_links(fragment.replace(private, wrapped), "fest", AT.isoformat()), {GOOGLE})

    def test_house_scopes_links_to_method_and_preserves_source(self):
        for url in (GOOGLE, NAVER):
            source = HOUSE_HTML.replace("댓글 쓰기", f'댓글 작성 후 폼 제출 (<a href="{url}">Link</a>)')
            source += f'<div class="eh-detail-recommend"><a href="{NAVER}">신청</a></div>'
            event, = collect.parse(collect.HOUSE, source, AT.date())
            self.assertEqual(event["entryUrl"], url)
            self.assertEqual(destinations.listing_target(event), url)
            self.assertIn("fgo.php", event["url"])
        event, = collect.parse(collect.HOUSE, HOUSE_HTML.replace("댓글 쓰기", f"설문 응답 {GOOGLE} {NAVER}"), AT.date())
        self.assertEqual(set(event["entryUrls"]), {GOOGLE, NAVER})
        self.assertFalse(destinations.listing_target(event))

    def test_ticket_embedded_form_and_announcement(self):
        fragment = (f'<a href="https://www.instagram.com/p/announcement">공식 페이지에서 참가</a>'
                    f'<iframe src="{GOOGLE}?embedded=true"></iframe>')
        event, = collect.parse(collect.TICKET, TICKET_HTML.replace("</article>", fragment+"</article>",1), AT.date())
        self.assertEqual(destinations.listing_target(event), GOOGLE)
        html = f'<article class="detail" data-deal="fest" data-ends="{AT.isoformat()}">{fragment}</article>'
        self.assertIn(GOOGLE, collect.detail_links(html, "fest", AT.isoformat()))
        self.assertIsNone(collect.detail_links(html, "other", AT.isoformat()))

    def test_short_link_reads_only_first_header_and_reuses_confirmation(self):
        def redirect(url):
            headers = Message()
            headers.add_header("Location", url)
            return collect.HTTPError(SHORT, 302, "Found", headers, None)
        with patch("entry_directory.build_opener") as opener:
            request = opener.return_value.open
            request.side_effect = redirect(GOOGLE+"?usp=sharing")
            with patch("collect.fetch",return_value="User-agent: *\nAllow: /"), patch("collect.now",return_value=AT):
                event = dict(url="https://example.org/source", steps="구글폼 응답", entryUrl=SHORT,
                             end="2099-05-28", host="안전재단", title="행사")
                first = event.copy()
                directory.expand_forms([first],{})
                self.assertEqual(first["entryUrl"], GOOGLE)
                again = event.copy()
                directory.expand_forms([again],{first["url"]: first})
                self.assertEqual(again, first)
            self.assertEqual(request.call_count,1)
            self.assertEqual(request.call_args.args[0].get_method(),"HEAD")
            self.assertEqual(request.call_args.args[0].full_url, SHORT)
            for target in ("https://bit.ly/other", "https://localhost/login", NAVER, GOOGLE+"?token=secret"):
                request.side_effect = redirect(target)
                self.assertFalse(directory.form_redirect(SHORT))
            request.reset_mock()
            self.assertFalse(directory.form_redirect("https://forms.gle.example.org/abcde"))
            request.assert_not_called()

    def test_public_source_requires_same_host_title_form_and_date(self):
        self.assertEqual(forms.confirmed_page(ROW,page())["entryUrl"],GOOGLE)
        for invalid in (page().replace("안전재단","다른재단"),page().replace("안전 설문","다른 행사"),
                        page().replace("5.28","5.29"),page().replace(ROW["page"],"https://other.org/"),
                        page(url=NAVER),page(url=GOOGLE.replace("viewform","edit")),
                        page()+f"<dt>응모 주소</dt><dd>{GOOGLE}</dd>",
                        page().replace(">참여</a>",f">참여</a><a href='{NAVER}'>참여</a>")):
            self.assertIsNone(forms.confirmed_page(ROW,invalid))
        for invalid in (dict(ROW,host=dict(name="안전재단",verified=False)),dict(ROW,id="another"),
                        dict(ROW,startsAt="2099-06-01"),dict(ROW,endsAt="2099-05-12")):
            self.assertFalse(forms.catalog([invalid],AT.date().isoformat()))


class FeedTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Desk(Path(temp.name)/"events.db")
        for target in ("collect.now","desk.now"):
            clock = patch(target,return_value=AT)
            clock.start()
            self.addCleanup(clock.stop)
        sleep = patch("entry_directory.time.sleep")
        sleep.start()
        self.addCleanup(sleep.stop)

    def load(self, rows, *pages, existing=None):
        responses = ["User-agent: *\nAllow: /", json.dumps(dict(events=rows)), *pages]
        with patch("collect.fetch",side_effect=responses) as fetch:
            data = collect.download(collect.FORM_FEED, existing=self.db.events() if existing is None else existing)
            self.assertEqual(fetch.call_count, len(responses))
            self.assertTrue(all(call.args[0].startswith(directory.ROOT) for call in fetch.call_args_list))
        self.db.update_feed(collect.FORM_FEED, data)
        return data

    def test_cache_recheck_and_manual_priority(self):
        self.load([ROW],page())
        event, = self.db.events()
        self.assertEqual((event["directUrl"],event["url"],event["directKind"]), (GOOGLE,ROW["page"],"catalog"))
        self.assertEqual(event["announcement"],"2099-06-02")
        self.assertIn("설문에 응답",event["steps"])
        self.load([dict(ROW, daysLeft=12)])
        self.assertEqual(self.db.status()["unread"],1)
        self.db.mark(dict(id=event["id"],state="open",memo="내 기록"))
        manual = dict(id=event["id"],end=event["end"],url=NAVER)
        self.db.set_destination(manual)
        changed = dict(ROW,lastVerifiedAt="2099-05-15")
        self.load([changed],page(url=GOOGLE.replace("xyz","new")))
        self.assertEqual(self.db.events()[0]["directUrl"],NAVER)
        self.db.set_destination(dict(manual,url=""))
        self.assertEqual(self.db.events()[0]["directUrl"],GOOGLE.replace("xyz","new"))
        self.load([ROW],TimeoutError())
        self.assertEqual(self.db.events()[0]["directUrl"],GOOGLE.replace("xyz","new"))
        self.load([ROW],page().replace("5.28","5.27"))
        self.assertNotIn("directUrl",self.db.events()[0])
        self.assertEqual(self.db.events()[0]["memo"],"내 기록")

    def test_skip_existing_events_duplicate_urls_and_expired_times(self):
        existing = [dict(source=collect.HOUSE,host="안전재단",end=ROW["endsAt"],winners=100)]
        self.assertFalse(self.load([ROW],existing=existing))
        self.assertFalse(self.load([dict(ROW,endsAt="2099-05-15",endsAtTime="10:30")]))
        another = dict(ROW,id="another",page=directory.ROOT+"events/another")
        self.assertEqual(len(self.load([ROW,another],page(another),page())),1)

    def test_limited_requests_progress_on_next_refresh(self):
        another = dict(ROW,id="another",page=directory.ROOT+"events/another")
        with patch("entry_directory.LIMIT",1):
            self.load([ROW,another],page(another))
            self.load([ROW,another],page(url=GOOGLE.replace("xyz","new")))
        self.assertEqual(len(self.db.events()),2)
