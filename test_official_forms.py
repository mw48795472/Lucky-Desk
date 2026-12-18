"""Offline, synthetic publication/catalog checks. Never request a response form."""
from datetime import datetime
import json
from unittest import TestCase
from unittest.mock import call, patch
from urllib.parse import quote

import collect
import entry_directory as ed
import mcp_server
import official_forms as forms


EVENT = dict(source=collect.HOUSE, host="인천항만공사", title="커피 세트",
             details="인천항 SNS 만족도 조사하고 커피 받기", platform="인스타그램",
             steps="인스타그램 팔로우 설문 제출 참여 완료 댓글", prize="투썸플레이스 커피 세트",
             winners=17, end="2099-05-28", announcement="2099-06-02")
ARTICLE = "https://incheonport.tistory.com/1234"
SHORT = "https://forms.gle/example1234"
FORM = "https://docs.google.com/forms/d/e/test_form_only_123/viewform"
OTHER = FORM.replace("123", "999")
ROW = dict(id="sample", page=ed.ROOT + "events/sample", title="인천항만공사 SNS 만족도 조사",
           host=dict(name=EVENT["host"], verified=True), startsAt="2099-05-01", endsAt=EVENT["end"],
           totalWinners=17, prizes=[dict(name="투썸 커피 세트")], entryType="survey", channel="google_form")
PAGE = f'''<link rel="canonical" href="{ARTICLE}"><meta property="og:title" content="{ROW['title']}">
<a href="https://www.instagram.com/incheon_port_authority/" title="인스타그램 바로가기"></a>
<div class="contents_style"><p>{ROW['title']}</p>
이벤트 기간: 2099.05.01.(월) ~ 05.28.(화) 당첨자 발표: 2099.06.02.
상품: 투썸 커피 세트 (17명)
참여 방법 SNS 채널 팔로우, 설문 제출 후 댓글 작성
<a href="{SHORT}">설문하기</a></div>
<aside>다른 응모 링크 <a href="{OTHER}">참여</a></aside>'''
DETAIL = f'''<link rel="canonical" href="{ROW['page']}">
<dt>기간</dt><dd>2099.05.01 ~ 5.28</dd><dt>발표</dt><dd>2099.6.02</dd>
<dt>응모 주소</dt><dd><a href="{FORM}">응모하기</a></dd>'''


class OfficialFormsTests(TestCase):
    def setUp(self):
        self.enterContext(patch("socket.getaddrinfo", side_effect=AssertionError("unexpected network")))
        self.enterContext(patch("collect.now", return_value=datetime(2099, 5, 20)))
        self.fetch = self.enterContext(patch("collect.fetch"))
        self.robots = self.enterContext(patch("collect.robots"))
        self.head = self.enterContext(patch("entry_directory.form_redirect", return_value=FORM))

    def verify(self, article=PAGE, rows=(ROW,), detail=DETAIL, event=EVENT):
        self.fetch.side_effect = [article, json.dumps({"events": rows}), detail]
        return forms.verify(event, ARTICLE)

    def test_search_unavailable_uses_only_pinned_public_titles(self):
        event = dict(EVENT, id="board", url="https://www.eventhouse.kr/go/10/")
        self.fetch.return_value = """
          <a href="https://other.example/123"><span class="title">SNS 만족도 조사</span></a>
          <a href="/123"><span class="title">다른 행사</span>SNS 만족도 조사</a>
          <a href="/1234"><span class="title">인천항만공사 SNS 만족도 조사</span></a>"""
        with patch("mcp_server.search", side_effect=ValueError("challenge")) as provider:
            result = mcp_server.Session(None).search_event(event, "form", (None, {}, "missing"))
        provider.assert_called_once()
        self.fetch.assert_called_once_with("https://incheonport.tistory.com/", detail=True)
        self.assertEqual(result["provider"], "source")
        self.assertEqual([h["title"] for h in result["hits"]], ["인천항만공사 SNS 만족도 조사"])
        self.robots.return_value.can_fetch.return_value = False
        self.assertEqual(forms.board_search(event), [])

    def test_board_uses_only_known_numeric_public_actions(self):
        event = dict(EVENT, host="국립중앙도서관", details="우리책과 독서방 만족도 조사", steps="설문 작성 후 제출")
        self.fetch.return_value = """
            <a href="#none" onclick="fn_goViewBoard('17')"><strong class="title">우리책 및 독서방 만족도 조사</strong></a>
            <a href="#none" onclick="fn_goViewBoard('18');other()"><strong class="title">우리책 및 독서방 만족도 조사</strong></a>"""
        self.assertEqual([h["link"] for h in forms.board_search(event)],
                         ["https://www.nl.go.kr/NL/contents/N50601000000.do?schM=view&id=17&schBcid=normal0202"])

    def test_only_known_missing_shortener_policy_can_proceed(self):
        from io import BytesIO
        missing = b"<!doctype html><head><title>Invalid Dynamic Link</title> Requested URL must be a parseable URI"
        for code, body, ok in [(400, missing, True), (400, b"challenge", False), (403, missing, False),
                               (429, missing, False), (500, missing, False)]:
            self.robots.side_effect = collect.HTTPError("https://forms.gle/robots.txt", code, "", {}, BytesIO(body))
            self.assertEqual(forms._short_allowed(SHORT), ok)
        self.assertFalse(forms._short_allowed("https://forms.gle.other.test/example1234"))

    def test_scoped_query_and_pinned_origin(self):
        query = "site:incheonport.tistory.com 인천항만공사 2099 SNS 만족도 조사"
        for focus, suffix in (("form", ""), ("campaign", " 이벤트"), ("post", " 댓글")):
            self.assertEqual(forms.search_query(EVENT, focus), query+suffix)
        for change in (dict(host="인천항"), dict(source=collect.TICKET), dict(platform="페이스북"),
                       dict(steps="팔로우 댓글"), dict(details="응모")):
            self.assertEqual(forms.scope(dict(EVENT, **change)), "")
        self.assertFalse(forms.search_query(EVENT, "site:elsewhere"))
        self.assertTrue(forms.allowed_page(EVENT, ARTICLE+"/"))
        for page in [ARTICLE+"?url=x", ARTICLE+"#a", ARTICLE+"/../2", ARTICLE.replace("https", "http"),
                     ARTICLE.replace(".com", ".com.example"), ARTICLE.replace("incheonport", "other"),
                     ARTICLE.replace(".com", ".com@other.example"), "http://127.0.0.1/1234", None]:
            with self.subTest(page=page):
                self.assertEqual(forms.verify(EVENT, page), "")
        self.robots.assert_not_called()
        self.fetch.assert_not_called()

    def test_fresh_notice_and_index_agree_even_with_untrusted_cached_fields(self):
        event = dict(EVENT, directory={"url": OTHER}, directUrl=OTHER, analysis={"verified": OTHER})
        self.assertEqual(self.verify(event=event), FORM)
        self.assertEqual(self.fetch.call_args_list, [call(path, detail=True) for path in (ARTICLE, ed.INDEX, ROW["page"])])
        self.head.assert_called_once_with(SHORT)
        # A new campaign must use its own subject and independently derived form.
        event = dict(EVENT, details="항만 선호도 조사")
        self.assertEqual(self.verify(PAGE.replace("SNS 만족도", "항만 선호도").replace(SHORT, OTHER),
                                     (dict(ROW, title="인천항만공사 항만 선호도 조사"),),
                                     DETAIL.replace(FORM, OTHER), event), OTHER)
        self.head.assert_called_once_with(SHORT)

    def test_conflicting_content_or_channel_is_not_evidence(self):
        for old, new in [(ARTICLE, ARTICLE+"9"), ("인천항만공사", "다른기관"), ("SNS 만족도", "항만 선호도"),
                         ("05.28", "05.27"), ("06.02", "06.03"), ("(17명)", "(117명)"),
                         ("투썸", "다른카페"), ("팔로우", "구매"), ("댓글", "공유"),
                         ("incheon_port_authority", "another_account"), ("SNS 채널", "페이스북 채널"),
                         ("</div>", f'<a href="{OTHER}">응모</a></div>'),
                         (SHORT, "https://naver.me/example"), (SHORT, FORM+"?entry.13=sample"),
                         ("contents_style", "related")]:
            with self.subTest(old=old):
                self.assertEqual(self.verify(PAGE.replace(old, new)), "")
        self.head.assert_not_called()

    def test_library_board_pin_article_identity_and_form_only_steps(self):
        event = dict(EVENT, host="국립중앙도서관", details="우리책과 독서방 만족도 조사 이벤트",
                     steps="구글폼 만족도 조사 접속 설문 작성 후 제출")
        row = dict(ROW, host=dict(name=event["host"], verified=True), title="2099년도 우리책 및 독서방 만족도 조사")
        url = "https://www.nl.go.kr/NL/contents/N50601000000.do?schM=view&id=901&schBcid=normal0202"
        html = f'''<title>국립중앙도서관 공지공고 우리책 및 독서방 만족도 조사</title>
        <input name="scrapPath" value="/NL/contents/N50601000000.do?schM=view&schBcid=normal0202&id=901&">
        <div class="board_contents"><div><h1>우리책 및 독서방 만족도 조사</h1>
        <p>참여 방법</p><p>설문 작성 후 제출</p>
        <p>참여 기간</p><p>📅2099.05.01.(월)~2099.05.28.(화)</p>
        <a href="{SHORT}">설문 참여</a>
        <p>경품 : 투썸 커피 세트 (17명)</p>
        <p>당첨자 발표 : 2099.06.02.</p></div></div>'''
        self.assertEqual(forms.search_query(event, "form"), "2099년도 우리책 및 독서방 만족도 조사")
        markup = f'<a class="result__a" href="//duckduckgo.com/l/?uddg={quote(url, safe="")}&amp;rut=x">공지</a>'
        self.assertTrue(forms.allowed_page(event, mcp_server.duck_results(markup)[0]["link"]))
        for invalid in (url+"&other=1", url+"#x", url.replace("901", "abc"), url.replace("view", "edit"),
                        url.replace("normal0202", "normal0203"), url.replace("www.", ""), ARTICLE):
            self.assertEqual(forms.verify(event, invalid), "")
        self.assertFalse(forms.scope(dict(event, steps="구글폼 작성 후 인스타그램 댓글")))
        self.fetch.assert_not_called()
        self.fetch.side_effect = [html, json.dumps({"events": [row]}), DETAIL]
        self.assertEqual(forms.verify(event, url), FORM)
        for old, new in (("id=901", "id=902"), ("국립중앙도서관", "다른 기관"),
                         ("우리책", "다른책"), ("설문 작성", "팔로우"), ("board_contents", "related")):
            with self.subTest(old=old):
                self.fetch.side_effect = [html.replace(old, new)]
                self.assertEqual(forms.verify(event, url), "")

    def test_directory_conflicts_and_ambiguity(self):
        for change in (dict(title="다른 조사"), dict(startsAt="2099-05-02"), dict(endsAt="2099-05-27"),
                       dict(host=dict(name=EVENT["host"], verified=False)), dict(totalWinners=71),
                       dict(prizes=[dict(name="다른 상품")]), dict(entryType="quiz"), dict(channel="naver_form"),
                       dict(page="https://other.example/events/sample")):
            with self.subTest(change=change):
                self.assertEqual(self.verify(rows=(dict(ROW, **change),)), "")
        self.assertEqual(self.verify(rows=(ROW, ROW)), "")
        for detail in (DETAIL.replace(FORM, OTHER), DETAIL.replace("6.02", "6.03"), DETAIL.replace("5.28", "5.29")):
            self.assertEqual(self.verify(detail=detail), "")

    def test_short_link_crawl_policy_checked_before_head(self):
        self.robots.return_value.can_fetch.side_effect = [True, False]
        self.assertEqual(self.verify(), "")
        self.head.assert_not_called()

    def test_expired_restricted_or_failed_fetch(self):
        self.assertEqual(self.verify(event=dict(EVENT, end="2099-05-10")), "")
        self.robots.return_value.can_fetch.return_value = False
        self.assertEqual(self.verify(), "")
        self.fetch.assert_not_called()
        self.robots.return_value.can_fetch.return_value = True
        self.fetch.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            forms.verify(EVENT, ARTICLE)
        self.head.return_value = ""
        self.assertEqual(self.verify(), "")
