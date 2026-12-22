"""Fixed public listings and permitted FreeTicket details only. Never visit entry targets."""
from datetime import date, datetime, timedelta, timezone
from html import unescape
from html.parser import HTMLParser
from http.client import HTTPException
import re
import time
from urllib.parse import quote, unquote, urljoin, urlsplit
from urllib.error import HTTPError
from urllib.request import build_opener, HTTPRedirectHandler, Request
from urllib.robotparser import RobotFileParser

import entry_forms

KST = timezone(timedelta(hours=9))
TICKET = "프리티켓"
HOUSE = "이벤트하우스"
DANAWA = "다나와 이벤트"
CULTURE = "문화포털"
SURVEY = "경기도 여론조사"
SEOUL = "내 손안에 서울"
FORM_FEED = "딸깍"
SOURCES = {
    TICKET: "https://freeticket.co.kr/",
    HOUSE: "https://www.eventhouse.kr/sites/",
    DANAWA: "https://event.danawa.com/event/lists/",
    CULTURE: "https://www.culture.go.kr/portal/cltBnf/cltInvEvt/list.do?menuNo=200106",
    SURVEY: "https://survey.gg.go.kr/app/index.do",
    SEOUL: "https://mediahub.seoul.go.kr/event/eventList.do",
    FORM_FEED: "https://ddalkak.work/",
}
# The Seoul website renders a separate public list fragment in its main page.
LISTINGS = {SEOUL: "https://mediahub.seoul.go.kr/event/eventListAjax.do"}
MANUAL = "직접 등록"
AGENT = "LuckyDesk/1.0"
MAX_PAGES = 10
PAGE_DELAY = 1
SITE_BUDGET = 45
METHODS = ("설문", "퀴즈", "댓글", "팔로우", "인증", "간편응모", "기타")


def now():
    return datetime.now(KST)


def public_link(url):
    try:
        parts = urlsplit(url)
        return (parts.scheme in ("http", "https") and bool(parts.hostname)
                and parts.username is None and not re.search(r"[\s\\\x00-\x1f]", url))
    except ValueError:
        return False


class SameSiteRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        dest = urlsplit(newurl)
        if dest.scheme == "http" and dest.path == "/404.html":
            # EventHouse advertises its missing robots file as an HTTP 404 page.
            # Follow the same host over TLS only.
            dest = dest._replace(scheme="https")
            newurl = dest.geturl()
        if dest.scheme != "https" or dest.netloc != urlsplit(req.full_url).netloc:
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch(url, *, detail=False):
    req = Request(url, headers={"User-Agent": AGENT, "Accept": "text/html, text/plain"})
    # The survey homepage can spend more than 15 seconds rendering the list.
    timeout = 45 if url == SOURCES[SURVEY] else 15
    handler = NoRedirect if detail else SameSiteRedirect
    with build_opener(handler).open(req, timeout=6 if detail else timeout) as response:
        data = response.read(2_000_001)
        if len(data) > 2_000_000:
            raise ValueError("목록 크기가 제한을 초과했습니다.")
        return data.decode("utf-8", "replace")


def robots(url, *, detail=False):
    policy = RobotFileParser()
    try:
        address = urljoin(url, "/robots.txt")
        rules = fetch(address, detail=True) if detail else fetch(address)
    except HTTPError as exc:
        if exc.code not in (404, 410):
            raise
        rules = ""
    policy.parse(rules.splitlines())
    return policy


class Listings(list):
    """Rows and progress for a single public listing, including partial results."""
    def __init__(self):
        super().__init__()
        self.pages = 0
        self.warning = ""
        self.rejected_links = {}


def next_listing(source, html, number):
    """Use only an advertised page number and a fixed public URL, never a scraped target."""
    if source == HOUSE and re.search(
            rf'href=["\']/sites/index\.php\?p=1&(?:amp;)?page={number}["\']', html):
        return SOURCES[source] + f"index.php?p=1&page={number}"
    if source == DANAWA and f'aria-label="페이지 {number}"' in html:
        return SOURCES[source] + f"?page={number}"
    if source == CULTURE and f"javascript:fnSearch({number})" in html:
        return SOURCES[source] + f"&pageIndex={number}"
    if source == SEOUL and f"goList({number})" in html:
        return LISTINGS[source] + f"?search_pageNo={number}"
    return None


def download(source, *, existing=()):
    if source == FORM_FEED:
        # This source publishes its index and its response addresses separately.
        import entry_directory
        return entry_directory.download_forms(existing)
    url = LISTINGS.get(source, SOURCES[source])
    policy = robots(url)
    today = now().date()
    deadline = time.monotonic() + SITE_BUDGET
    items = Listings()
    seen = set()
    for number in range(1, MAX_PAGES + 1):
        try:
            if not policy.can_fetch(AGENT, url):
                raise ValueError("사이트에서 자동 수집을 제한합니다.")
            if number > 1:
                if time.monotonic() + PAGE_DELAY >= deadline:
                    raise ValueError("목록 확인 시간이 초과됐습니다.")
                time.sleep(PAGE_DELAY)
            html = fetch(url)
            rows = parse(source, html, today)
        except (ValueError, OSError, HTTPException) as exc:
            if not items.pages:
                raise
            reason = str(exc) if isinstance(exc, ValueError) else "연결에 실패했습니다."
            items.warning = f"{items.pages}페이지까지 수집 · {number}페이지에서 중단됐습니다. {reason}"
            break
        items.pages += 1
        before = len(seen)
        for row in rows:
            if row["key"] in seen:
                continue
            seen.add(row["key"])
            if source == CULTURE and number > 1:
                # The application dialog opens on the listing containing this performance.
                row["url"] = url + "#" + row["url"].partition("#")[2]
            items.append(row)
        if len(seen) == before:
            break
        url = next_listing(source, html, number + 1)
        if not url:
            break
    return items


def clean(text):
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", text)).split())


def match(pattern, text):
    found = re.search(pattern, text, re.S)
    return clean(found[1]) if found else ""


def classify(method, body):
    for text in [method, body]:
        for label, words in (
            ("설문", "설문|조사 참여|투표|설문지"),
            ("퀴즈", "퀴즈|정답|맞히|맞추|퍼즐"),
            ("댓글", "댓글|덧글|한줄평|행시"),
            ("인증", "인증|사진|캡처|캡쳐|업로드|구매"),
            ("팔로우", "팔로|팔로잉|구독|친구 추가|좋아요"),
            ("간편응모", "버튼|즉석|클릭|응모하기")
        ):
            if re.search(words, text):
                return label
    return "간편응모" if "단순" in method else "기타"


def near_date(text, base):
    """Resolve month/day around a known event date, including December → January."""
    m = re.search(r"(?:(20\d\d)\s*[.년/-]\s*)?(\d{1,2})\s*[.월/-]\s*(\d{1,2})(?!\d)(?!\s*주)", text)
    if not m:
        return ""
    year, month, day = m.groups()
    candidates = []
    for y in ([int(year)] if year else range(base.year - 1, base.year + 2)):
        try:
            candidates.append(date(y, int(month), int(day)))
        except ValueError:
            pass
    return min(candidates, key=lambda d: abs(d - base)).isoformat() if candidates else ""


class Attributes(HTMLParser):
    def handle_starttag(self, tag, attrs):
        self.attrs = dict(attrs)


class EntryLinks(entry_forms.FormLinks):
    """Only explicit entry anchors, never announcement, advertising or share links."""
    def __init__(self):
        import destinations
        super().__init__(destinations._unwrap)

    def add_official(self, value):
        if not value or not value.startswith("https://"):
            return False
        try:
            value = self.unwrap(value)
        except ValueError:
            return False
        parts = urlsplit(value)
        if parts.hostname in ("freeticket.co.kr", "www.freeticket.co.kr"):
            return False
        if parts.hostname in (entry_forms.GOOGLE, entry_forms.NAVER, entry_forms.KAKAO):
            # An official link may have inherited a social share parameter.
            if re.fullmatch(r"(?:igsh|igshid|fbclid)=[\w-]+", parts.query):
                parts = parts._replace(query="")
            form = entry_forms.canonical_form(parts.geturl())
            if not form and (parts.query or parts.fragment):
                return False
            value = form or parts.geturl()
        self.links.add(value)
        return True

    def finish_control(self):
        label = re.sub(r"[\s↗→›]", "", "".join(self.label[2:]).strip() or self.label[1] or self.label[0])
        if label in ("공식페이지에서참여", "공식페이지에서참여하기", "공식페이지에서참가",
                     "공식페이지에서참가하기", "공식응모페이지", "응모하기",
                     "공식페이지로이동", "이벤트참여하기", "응모페이지바로가기",
                     "설문참여하기", "설문조사참여하기", "응모폼바로가기", "네이버폼바로가기", "구글폼바로가기"):
            for value in self.attributes:
                if self.add_official(value):
                    break
        super().finish_control()


def detail_links(page, slug, until):
    """Require the correct deal and exclusive deadline, ignoring neighboring promotions."""
    found = []
    for tag, content in re.findall(r"(<article\b[^>]*>)(.*?)</article>", page, re.S | re.I):
        parser = Attributes()
        parser.feed(tag)
        attrs = parser.attrs
        if "detail" not in (attrs.get("class") or "").split() or attrs.get("data-deal") != slug:
            continue
        if datetime.fromisoformat(attrs.get("data-ends", "")) != datetime.fromisoformat(until):
            return None
        links = EntryLinks()
        links.feed(content)
        links.add_official(attrs.get("data-official-url"))
        found.append(links.links)
    return found[0] if len(found) == 1 else None


class TicketDetails:
    """A single robots check per batch. Do not follow /go/, APIs or redirects."""
    def __init__(self):
        self.policy = None
        self.failed = False

    def lookup(self, event):
        url, until = event.get("url", ""), event.get("until")
        if event.get("source") != TICKET or not until:
            return "skip", set()
        match = re.fullmatch(r"https://freeticket\.co\.kr/deal/([a-zA-Z0-9%_-]{1,1200})/", url)
        slug = unquote(match[1]) if match else ""
        if not re.fullmatch(r"[\w-]+", slug) or self.failed:
            return "unavailable", set()
        try:
            if self.policy is None:
                self.policy = robots(SOURCES[TICKET], detail=True)
            if not self.policy.can_fetch(AGENT, url):
                return "blocked", set()
            links = detail_links(fetch(url, detail=True), slug, until)
            if links is None:
                return "mismatch", set()
            return ("found" if links else "empty"), links
        except HTTPError as exc:
            self.failed = self.policy is None or exc.code in (403, 429) or exc.code >= 500
        except (OSError, HTTPException, ValueError, TypeError):
            self.failed = True
        return "unavailable", set()


def tickets(html, today):
    for tag, content in re.findall(r'(<article\b[^>]*data-deal=[^>]+>)(.*?)</article>', html, re.S):
        parser = Attributes()
        parser.feed(tag)
        attr = parser.attrs
        if attr["data-deal"].startswith("ad-"):
            continue
        url = match(r'class="benefit"[^>]*>\s*<a href="(/deal/[^"]+)"', content)
        title = match(r'class="benefit"[^>]*>(.*?)</h3>', content)
        host = match(r'class="organizer"[^>]*>([^<]+)', content)
        if not url or not title or not host:
            continue
        facts = {clean(k): clean(v) for k, v in re.findall(r"<dt>(.*?)</dt>\s*<dd>(.*?)</dd>", content, re.S)}
        steps = match(r'class="row-steps"[^>]*>(.*?)</p>', content)
        announce = facts.get("당첨 발표", "")
        end = attr.get("data-ends")
        deadline = datetime.fromisoformat(end).astimezone(KST) if end else None
        # Midnight in this feed is the exclusive end of the preceding day.
        day = (deadline - timedelta(seconds=1)).date() if deadline else None
        sns = attr.get("data-method") == "sns"
        platform = next((x for x in ("인스타그램", "유튜브", "페이스북", "스레드", "카카오스토리", "블로그", "카카오톡")
                         if x in title + steps), "SNS" if sns else "웹사이트")
        links = EntryLinks()
        links.feed(content)
        links.add_official(attr.get("data-official-url"))
        yield dict(key=url, url=urljoin(SOURCES[TICKET], url), title=title, host=host,
                   entryUrl=next(iter(links.links)) if len(links.links) == 1 else "",
                   entryUrls=sorted(links.links) if len(links.links) > 1 else [],
                   prize=facts.get("경품", title), steps=steps, method=classify("", steps),
                   platform=platform, sns=sns, winners=int(attr.get("data-winners") or 0),
                   end=day.isoformat() if day else "", until=deadline.isoformat() if deadline else "",
                   announcement=near_date(announce, day or today), result=announce,
                   details="\n".join(f"{k} · {v}" for k, v in facts.items() if k not in ("경품", "당첨 발표")))


def house_day(row, node, label):
    """The schedule used numbered nodes until 2026-12-19, then labelled dates."""
    return (match(rf"eh-node-{node}\b.*?<strong>(.*?)</strong>", row)
            or match(rf"<span>\s*{label}\s*</span>\s*<strong>(.*?)</strong>", row))


def houses(html, today):
    import destinations
    for row in re.split(r"<div class=['\"]list_row\b", html)[1:]:
        ident = match(r"data-eh-inline-no=['\"](\d+)['\"]", row)
        if not ident:
            continue
        link = match(r'href=["\'](\./fgo\.php\?fnum=' + ident + r'-[a-zA-Z0-9]+(?:&amp;|&)go=2)["\']', row)
        host = match(r"eh-company-name-text['\"]>(.*?)</span>", row)
        name = match(r"data-eh-detail-subject=['\"](.*?)['\"]>", row)
        gifts = [clean(s) for s in re.findall(r"eh-gift-name['\"]>(.*?)</span>", row)]
        category = match(r"list_cates['\"]>(.*?)</div>", row)
        platform = match(r"eh-company-platform['\"]>(.*?)</span>", row)
        end = near_date(house_day(row, 1, "마감일"), today)
        if not all((link, host, end, name)):
            continue
        announce = house_day(row, 2, "발표일")
        count = match(r"title=['\"]당첨자수['\"]>(.*?)</sup>", row).replace(",", "")
        # Only this row's participation instructions. Following sections contain other events.
        method = re.search(r"<ol\b[^>]*\bclass=['\"]eh-method-steps['\"][^>]*>(.*?)</ol>", row, re.S)
        fragment = method[1] if method else ""
        steps = clean(fragment).replace("( Link )", "").replace("( Link)", "")
        forms = sorted(entry_forms.form_links(fragment, destinations._unwrap))
        yield dict(key=ident, url=urljoin(SOURCES[HOUSE], link), title=gifts[0] if gifts else name,
                   entryUrl=forms[0] if len(forms) == 1 else "", entryUrls=forms if len(forms) > 1 else [],
                   host=host, prize=" · ".join(gifts) or match(r"list_gift['\"]>(.*?)</div>", row),
                   details=name, steps=steps, method=classify(category, steps + " " + name),
                   platform=platform or "기타", sns=platform not in ("웹사이트", "홈페이지", "웹"),
                   winners=int(count) if count.isdigit() else 0, end=end, until="",
                   announcement=near_date(announce, date.fromisoformat(end)), result=announce)


def period_end(period, today):
    return near_date(period.split("~", 1)[1], today) if "~" in period else ""


def listing(source, key, title, end, *, link="", host="", method="", steps="", details="",
            prize="", winners=0, announcement=""):
    # Two portals open an application dialog from the listing itself.
    url = urljoin(SOURCES.get(source, ""), link) if link else SOURCES[source] + "#:~:text=" + quote(title, safe="")
    return dict(key=key, url=url, host=host or source, title=title, end=end, until="",
                method=method or classify("", title), platform="웹사이트", sns=False,
                steps=steps, details=details, prize=prize, winners=winners,
                announcement=announcement, result=announcement)


def danawa(html, today):
    for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", html, re.S):
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)
        if len(cells) != 6 or clean(cells[0]) != "진행중":
            continue
        _, host, kind, title, period, announce = map(clean, cells)
        link = match(r'href=["\'](/[a-zA-Z0-9_-]+/?)["\']', cells[3])
        title = title.removesuffix("(새 창)").strip()
        end = period_end(period, today)
        if link and title and end:
            yield listing(DANAWA, link.strip("/"), title, end, link=link, host=host,
                          method=classify(kind, title), details=kind,
                          announcement=near_date(announce, today))


def invitations(html, today):
    for row in re.split(r'class="strings__title"', html)[1:]:
        ident = match(r"fnGetAplyPage\('(\d+)'", row)
        title = match(r"^[^>]*>(.*?)</a>", row)
        facts = {clean(k): clean(v) for k, v in re.findall(r"<dt>(.*?)</dt>\s*<dd>(.*?)</dd>", row, re.S)}
        end = period_end(facts.get("이벤트 기간", ""), today)
        if ident and title and end:
            yield listing(CULTURE, ident, title, end, prize="공연 초대권",
                          steps="문화포털 로그인 → 목록에서 같은 공연의 ‘응모하기’ 선택",
                          details="\n".join(f"{k} · {v}" for k, v in facts.items() if k.startswith("공연")),
                          announcement=near_date(facts.get("당첨자 발표", ""), today))


def surveys(html, today):
    for row in html.split('class="onvy_tit"')[1:]:
        ident = match(r"f_qestnopen\('onvy',\s*\d+,\s*(\d+),\s*'ING'", row)
        title = match(r"^[^>]*>(.*?)</div>", row)
        end = period_end(match(r'class="period"[^>]*>(.*?)</div>', row), today)
        facts = {clean(k): clean(v) for k, v in re.findall(r"<th\b[^>]*>(.*?)</th>\s*<td\b[^>]*>(.*?)</td>", row, re.S)}
        benefit = facts.get("참여혜택", "")
        if ident and title and end and benefit:
            count = match(r"([\d,]+)\s*명", benefit).replace(",", "")
            yield listing(SURVEY, ident, title, end, method="설문", prize=benefit,
                          winners=int(count) if count.isdigit() else 0,
                          details=facts.get("조사대상", ""), steps="조사 대상 확인 → 해당 설문의 ‘참여하기’ 선택")


def seoul(html, today):
    for link, row in re.findall(r'<a href="(/missions/\d+)" class="goEventDetail">(.*?)</a>', html, re.S):
        title = match(r'class="tit\b[^"]*">(.*?)</p>', row)
        end = period_end(match(r'class="date">(.*?)</p>', row), today)
        if title and end and "진행중" in row:
            desc = match(r'alt="([^"]+)"', row)
            yield listing(SEOUL, link, title, end, link=link, details=desc,
                          method=classify(title, desc))


PARSERS = {TICKET: tickets, HOUSE: houses, DANAWA: danawa, CULTURE: invitations,
           SURVEY: surveys, SEOUL: seoul}


def empty_listing(source, html):
    """Distinguish a list containing only past events from an unknown page."""
    if source == SEOUL:
        return 'class="flag_md closed"' in html and 'class="flag_md event"' not in html
    if source == SURVEY:
        return 'class="onvy-end-period"' in html and 'class="onvy_tit"' not in html
    if source == CULTURE:
        return 'class="strings__title"' in html and 'strings__button--apply' not in html
    return source == DANAWA and '전체 이벤트 목록' in html and "진행중" not in html


def parse(source, html, today):
    if source == FORM_FEED:
        raise ValueError("딸깍은 공개 목록과 개별 페이지를 함께 확인해야 합니다.")
    items = list(PARSERS[source](html, today))
    if not items and not empty_listing(source, html):
        raise ValueError("공개 목록 형식이 달라졌거나 비어 있습니다.")
    for row in items:
        row["source"] = source
    return items
