"""Public-list adapters. Only two fixed hosts are fetched, never an event's target URL."""
from datetime import date, datetime, timedelta, timezone
from html import unescape
from html.parser import HTMLParser
import re
from urllib.parse import urljoin, urlsplit
from urllib.error import HTTPError
from urllib.request import build_opener, HTTPRedirectHandler, Request
from urllib.robotparser import RobotFileParser

KST = timezone(timedelta(hours=9))
TICKET = "프리티켓"
HOUSE = "이벤트하우스"
SOURCES = {TICKET: "https://freeticket.co.kr/", HOUSE: "https://www.eventhouse.kr/sites/"}
MANUAL = "직접 등록"
AGENT = "LuckyDesk/1.0"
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


def fetch(url):
    req = Request(url, headers={"User-Agent": AGENT, "Accept": "text/html, text/plain"})
    with build_opener(SameSiteRedirect).open(req, timeout=15) as response:
        data = response.read(2_000_001)
        if len(data) > 2_000_000:
            raise ValueError("목록 크기가 제한을 초과했습니다.")
        return data.decode("utf-8", "replace")


def download(source):
    url = SOURCES[source]
    policy = RobotFileParser()
    try:
        rules = fetch(urljoin(url, "/robots.txt"))
    except HTTPError as exc:
        if exc.code not in (404, 410):
            raise
        rules = ""
    policy.parse(rules.splitlines())
    if not policy.can_fetch(AGENT, url):
        raise ValueError("사이트에서 자동 수집을 제한합니다.")
    return parse(source, fetch(url), now().date())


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
        yield dict(key=url, url=urljoin(SOURCES[TICKET], url), title=title, host=host,
                   prize=facts.get("경품", title), steps=steps, method=classify("", steps),
                   platform=platform, sns=sns, winners=int(attr.get("data-winners") or 0),
                   end=day.isoformat() if day else "", until=deadline.isoformat() if deadline else "",
                   announcement=near_date(announce, day or today), result=announce,
                   details="\n".join(f"{k} · {v}" for k, v in facts.items() if k not in ("경품", "당첨 발표")))


def houses(html, today):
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
        end = near_date(match(r"eh-node-1.*?<strong>(.*?)</strong>", row), today)
        if not all((link, host, end, name)):
            continue
        announce = match(r"eh-node-2.*?<strong>(.*?)</strong>", row)
        count = match(r"title=['\"]당첨자수['\"]>(.*?)</sup>", row).replace(",", "")
        steps = match(r"eh-method-steps['\"]>(.*?)</ol>", row).replace("( Link )", "").replace("( Link)", "")
        yield dict(key=ident, url=urljoin(SOURCES[HOUSE], link), title=gifts[0] if gifts else name,
                   host=host, prize=" · ".join(gifts) or match(r"list_gift['\"]>(.*?)</div>", row),
                   details=name, steps=steps, method=classify(category, steps + " " + name),
                   platform=platform or "기타", sns=platform not in ("웹사이트", "홈페이지", "웹"),
                   winners=int(count) if count.isdigit() else 0, end=end, until="",
                   announcement=near_date(announce, date.fromisoformat(end)), result=announce)


def parse(source, html, today):
    items = list((tickets if source == TICKET else houses)(html, today))
    if not items:
        raise ValueError("공개 목록 형식이 달라졌거나 비어 있습니다.")
    for row in items:
        row["source"] = source
    return items
