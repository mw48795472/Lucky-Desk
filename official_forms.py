"""Corroborate an organizer's own survey notice against a separate public index.

A search result is only a discovery hint. Never fetch the response form, accept
a caller-supplied directory match, or infer trust from a shared blog domain.
"""
from datetime import date
from html.parser import HTMLParser
import re
from urllib.parse import urlsplit

import agent_tools
import collect
import destinations
import entry_directory as ed
import entry_forms
from pc_link_rules import allowed_destination


# Each organization needs a reviewed publication host and its own channel pins.
_LIBRARY = "www.nl.go.kr"
_BOARD = "/NL/contents/N50601000000.do"
_PUBLISHERS = {
    "국립중앙도서관": (_LIBRARY, {}),
    "인천항만공사": ("incheonport.tistory.com", {
        "인스타그램": "https://www.instagram.com/incheon_port_authority/",
    }),
}
_TOPIC = re.compile(r"(?<![가-힣a-z0-9])(?:([가-힣a-z]{2,16})(?:[와과]|·|\s+및)\s*)?"
                    r"([가-힣a-z]{2,16})\s*(만족도|선호도|인지도|이용실태)\s*조사", re.I)


def _topic(event):
    text = event.get("details") or event.get("title")
    match = _TOPIC.search(text) if isinstance(text, str) else None
    if not match:
        return ""
    prefix = f"{match[1]} 및 " if match[1] else ""
    return f"{prefix}{match[2]} {match[3]} 조사"


def scope(event):
    """Return a fixed publication host only for supported survey campaigns."""
    if not isinstance(event, dict) or event.get("source") != collect.HOUSE:
        return ""
    host = event.get("host")
    if not isinstance(host, str) or host not in _PUBLISHERS:
        return ""
    domain, channels = _PUBLISHERS[host]
    platform, steps = event.get("platform"), event.get("steps")
    if (not isinstance(steps, str) or not isinstance(platform, str)
            or not destinations.requires_form(event) or not _topic(event)):
        return ""
    if domain == _LIBRARY:
        # The listing may have been seen on Instagram while participation
        # takes place entirely in a survey. Never infer an SNS action here.
        if (platform not in ("웹사이트", "SNS", "인스타그램")
                or set(agent_tools.source_steps(steps)) - {"설문", "폼 제출"}
                or re.search(r"인스타그램|페이스북|SNS|구독|태그", steps)):
            return ""
    elif platform not in ("웹사이트", "SNS", *channels) or (platform in channels and platform not in steps):
        return ""
    return domain


def search_query(event, focus):
    domain = scope(event)
    suffix = {"form": "", "campaign": "이벤트", "post": "댓글"}.get(focus)
    end = event.get("end") if domain else None
    if suffix is None or not isinstance(end, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", end):
        return ""
    if domain == _LIBRARY:
        return f"{end[:4]}년도 {_topic(event)}"
    return f"site:{domain} {event['host']} {end[:4]} {_topic(event)} {suffix}".strip()


def allowed_page(event, url):
    domain = scope(event)
    if domain == _LIBRARY and isinstance(url, str):
        return bool(re.fullmatch(re.escape("https://" + _LIBRARY + _BOARD)
                                 + r"\?schM=view&id=[1-9][0-9]{0,14}&schBcid=normal0202", url))
    return bool(domain and isinstance(url, str)
                and re.fullmatch(r"https://" + re.escape(domain) + r"/[1-9][0-9]{0,14}/?", url))


class _Board(HTMLParser):
    """Extract title links from a public issuer index without executing page actions."""
    def __init__(self, event, domain):
        super().__init__()
        self.topic = ed.compact(_topic(event))
        self.domain = domain
        self.hits = {}
        self.link, self.caption, self.in_title = "", [], False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "a":
            self.link, self.caption, self.in_title = "", [], False
            path = a.get("href") or ""
            if self.domain == _LIBRARY:
                row = re.fullmatch(r"fn_goViewBoard\('([1-9][0-9]{0,14})'\)", a.get("onclick") or "")
                if row and path == "#none":
                    self.link = f"https://{_LIBRARY}{_BOARD}?schM=view&id={row[1]}&schBcid=normal0202"
            elif re.fullmatch(r"/[1-9][0-9]{0,14}/?", path):
                self.link = "https://" + self.domain + path
        if self.link and tag in ("span", "strong") and "title" in (a.get("class") or "").split():
            self.in_title = True

    def handle_data(self, text):
        if self.in_title:
            self.caption.append(text)

    def handle_endtag(self, tag):
        if tag in ("span", "strong", "a"):
            self.in_title = False
        if tag == "a" and self.link:
            title = " ".join("".join(self.caption).split())
            if self.topic in ed.compact(title):
                self.hits[self.link] = title
            self.link = ""


def board_search(event):
    """Search one public board when web search has no usable official notice."""
    domain = scope(event)
    if not domain:
        return []
    url = "https://" + domain + (_BOARD if domain == _LIBRARY else "/")
    if not collect.robots(url, detail=True).can_fetch(collect.AGENT, url):
        return []
    board = _Board(event, domain)
    board.feed(collect.fetch(url, detail=True))
    board.close()
    return [dict(link=link, title=title) for link, title in board.hits.items() if allowed_page(event, link)]


def _short_allowed(url):
    if urlsplit(url).hostname != "forms.gle" or not entry_forms.SHORT.fullmatch(url):
        return False
    try:
        return collect.robots(url, detail=True).can_fetch(collect.AGENT, url)
    except collect.HTTPError as exc:
        # The Google short-link service treats /robots.txt as an invalid link.
        # Only its specific missing-resource response permits one HEAD request.
        with exc:
            if exc.code != 400 or exc.url != "https://forms.gle/robots.txt":
                return False
            body = exc.read(16001)
            return (len(body) <= 16000 and body.startswith(b"<!doctype html><head><title>Invalid Dynamic Link</title>")
                    and b"Requested URL must be a parseable URI" in body)


class _Notice(entry_forms.FormLinks):
    """Only article content supplies instructions and links, never related posts or comments."""
    def __init__(self, library):
        super().__init__(destinations._unwrap)
        self.library, self.in_title = library, False
        self.marker = "board_contents" if library else "contents_style"
        self.canonical, self.titles, self.text = [], [], []
        self.profiles = set()
        self.depth = self.count = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if self.library and tag == "input" and a.get("name") == "scrapPath":
            # The government board stores its own permalink with the board
            # code first. Only the numeric article identity may vary.
            identity = re.fullmatch(re.escape(_BOARD) + r"\?schM=view&schBcid=normal0202&id=([0-9]+)&?",
                                    a.get("value") or "")
            if identity:
                self.canonical.append(f"https://{_LIBRARY}{_BOARD}?schM=view&id={identity[1]}&schBcid=normal0202")
        if self.library and tag == "title":
            self.in_title = True
        if not self.library and tag == "link" and a.get("rel") == "canonical":
            self.canonical.append((a.get("href") or "").rstrip("/"))
        if not self.library and tag == "meta" and a.get("property") == "og:title":
            self.titles.append(a.get("content") or "")
        if tag == "a" and "인스타그램" in (a.get("title") or ""):
            self.profiles.add(a.get("href"))
        if tag == "div":
            if self.marker in (a.get("class") or "").split():
                self.count += 1
                self.depth += 1
            elif self.depth:
                self.depth += 1
        if self.depth:
            super().handle_starttag(tag, attrs)

    def handle_data(self, data):
        if self.in_title:
            self.titles.append(data)
        if self.depth and not self.hidden:
            self.text.append(data)
            super().handle_data(data)

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        if self.depth:
            super().handle_endtag(tag)
            if tag == "div":
                self.depth -= 1


def _dates(text):
    periods = re.findall(
        r"기간\s*[:：📅]?\s*(\d{4})[.-](\d{1,2})[.-](\d{1,2})\.?\s*(?:\([월화수목금토일]\))?"
        r"\s*[~∼]\s*(?:(\d{4})[.-])?(\d{1,2})[.-](\d{1,2})(?!\d)", text)
    announcements = re.findall(r"발표\s*[:：]\s*(\d{4})[.-](\d{1,2})[.-](\d{1,2})(?!\d)", text)
    if len(periods) != 1 or len(announcements) != 1:
        return None
    y, m, d, year, month, day = periods[0]
    try:
        return (date(int(y), int(m), int(d)), date(int(year or y), int(month), int(day)),
                date(*map(int, announcements[0])))
    except ValueError:
        return None


def _steps_match(event, article, instructions):
    # A general SNS instruction may include a specific channel only if the
    # publication explicitly links the organizer's pinned account.
    channel = event["platform"]
    profile = _PUBLISHERS[event["host"]][1].get(channel)
    if profile and (profile not in article.profiles or not re.search(r"SNS|"+channel, instructions, re.I)):
        return False
    if any(name != channel and name in instructions for name in destinations.POST_DOMAINS if len(name) > 1):
        return False
    cues = set(agent_tools.source_steps(event["steps"]))
    actions = set(agent_tools.source_steps(instructions))
    return (bool(cues & {"설문", "폼 제출"}) and "제출" in instructions
            and cues <= {"설문", "폼 제출", "댓글", "팔로우", "좋아요", "공유", "인증"}
            and (cues - {"폼 제출"}) <= actions
            and actions - {"설문", "폼 제출"} <= cues)


def verify(event, url):
    """Verify fresh publication + independent catalog. Network errors are caller-visible."""
    if not allowed_page(event, url):
        return ""
    today = collect.now().date()
    if (event.get("closed") or event.get("state", "open") != "open"
            or type(event.get("winners")) is not int or event["winners"] < 1
            or any(not isinstance(event.get(k), str) or not event[k]
                   for k in ("prize", "end", "announcement")) or event["end"] < today.isoformat()):
        return ""
    if not collect.robots(url, detail=True).can_fetch(collect.AGENT, url):
        return ""
    article = _Notice(scope(event) == _LIBRARY)
    article.feed(collect.fetch(url, detail=True))
    article.close()
    if (article.depth or article.count != 1 or article.canonical != [url.rstrip("/")]
            or len(article.titles) != 1 or len(article.links) != 1):
        return ""
    text = " ".join(" ".join(article.text).split())
    topic = ed.compact(_topic(event))
    if (event["host"] not in article.titles[0] or (not article.library and event["host"] not in text)
            or any(topic not in ed.compact(value) for value in (article.titles[0], text))):
        return ""
    dates = _dates(text)
    if (not dates or not dates[0] <= today <= dates[1] <= dates[2]
            or dates[1].isoformat() != event["end"] or dates[2].isoformat() != event["announcement"]):
        return ""
    prizes = re.findall(r"(?:경품|상품)\s*[:：]\s*([^()]{1,120})\s*\(([\d,]+)\s*명\)", text)
    if (len(prizes) != 1 or prizes[0][1].replace(",", "") != str(event["winners"])
            or ed.prize_key(prizes[0][0]) != ed.prize_key(event["prize"])):
        return ""
    parts = re.split(r"참여\s*방법", text)
    if len(parts) != 2 or not _steps_match(event, article, parts[1]):
        return ""
    found = article.links.pop()
    if entry_forms.SHORT.fullmatch(found):
        if not _short_allowed(found):
            return ""
        found = ed.form_redirect(found)
    found = entry_forms.canonical_form(found)
    if not allowed_destination(found) or not destinations.compatible(event, found):
        return ""

    # Use the lower-level directory checks: the notice is a survey with an
    # SNS step, so a blog post alone cannot establish the submission channel.
    directory = ed.Directory()
    directory.policy = collect.robots(ed.INDEX, detail=True)
    row = ed.candidate(event, ed.index_rows(directory.read(ed.INDEX), today.isoformat()))
    if (not row or row.get("entryType") != "survey" or row.get("startsAt") != dates[0].isoformat()
            or row["host"]["name"] != event["host"] or not isinstance(row.get("title"), str)
            or topic not in ed.compact(row["title"])
            or entry_forms.PROVIDERS.get(row["channel"]) != urlsplit(found).hostname):
        return ""
    detail = ed.extract(row, directory.read(row["page"]))
    if not detail or detail["url"] != found or detail["announcement"] != event["announcement"]:
        return ""
    return found
