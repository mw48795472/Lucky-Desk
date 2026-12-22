"""Find the organizer's own Instagram or Facebook post for events listed without one.

Search APIs rarely return Instagram or Facebook pages, but other public pages about
the same event name the original post. Such a page is read only when its search text
already agrees on the organizer, deadline and number of winners, and only if its
robots.txt allows it. Instagram, Facebook and the listing sites are never opened.
Without a post, the organizer's account may be offered when independent sites agree
on it, always as an account and never as the event's post.

Events that ask people to add a KakaoTalk channel get that channel's own add page,
but only when the channel's name is exactly the name in the notice.
"""
import ipaddress
import json
import os
import re
import socket
import time
from collections import defaultdict
from datetime import date, timedelta
from http.client import HTTPException
from urllib.parse import urlsplit
from urllib.request import Request, build_opener

import collect
import social

LABEL = {"instagram": "인스타그램", "facebook": "페이스북"}
PLATFORMS = {name: provider for provider, name in LABEL.items()}
POST = {
    "instagram": re.compile(r"^/(?:[A-Za-z0-9_.]{1,30}/)?(?:p|reel)/[A-Za-z0-9_-]{5,40}$"),
    "facebook": re.compile(r"^/(?:[A-Za-z0-9.]{1,80}/(?:posts|videos)/[A-Za-z0-9_-]{5,80}|permalink\.php|share/p/[A-Za-z0-9]{5,40})$"),
}
ACCOUNT = {"instagram": re.compile(r"^/([A-Za-z0-9_.]{2,30})$"), "facebook": re.compile(r"^/([A-Za-z0-9.]{3,80})$")}
# Paths under instagram.com and facebook.com that are not accounts.
RESERVED = {"p", "reel", "reels", "explore", "stories", "accounts", "tv", "direct", "about", "legal",
            "developer", "web", "share", "sharer", "sharer.php", "permalink.php", "groups", "events",
            "watch", "pages", "profile.php", "login", "hashtag", "help", "policies", "privacy", "ads",
            "business", "gaming", "marketplace", "photo", "photo.php", "plugins", "dialog", "story.php"}
CLOSED = re.compile(r"당첨자\s*(?:발표|명단)|발표\s*명단|(?:이벤트|모집)\s*(?:종료|마감됨|마감되었)|종료된\s*이벤트")
OFFICIAL = re.compile(r"공식|official", re.I)
# Listing sites rewrite titles as "…하고 …받자 이벤트!!". These words never identify an event.
COMMON = set("이벤트 참여 응모 팔로우 좋아요 댓글 작성 게시물 공유 태그 친구 인스타 인스타그램 페이스북 공식 계정 "
             "프로필 링크 퀴즈 정답 설문 조사 만족도 받자 타자 노리자 즐기자 챙기자 받기 추첨 당첨 경품 상품권 "
             "커피 커피권 쿠폰 기프티콘 기프트카드 치킨 케이크 SNS 콘텐츠 올해 연말 12월 이상 접속 선택 "
             "확인 제출 구글폼 네이버폼 마음 드는 기억 남는 가장 나만 쓰고 풀고 찾고 맞히고 또는 이용 QR 영상 신규 통합회원".split())
ENDINGS = re.compile(r"(?:하고|맞히고|풀고|쓰고|찾고|으로|에서|에게|까지|로|고|에|을|를|은|는|이|가|의|과|와|도)$")
SEARCHES = 20   # API calls per source and collection run
BUDGET = 60     # seconds, inside the collector's own limit
PAGES = 3       # public pages read for one event
VERSION = 2     # results of an older method are searched again
TRIES = 3       # one search a day for an event that has no result yet
# Listing sites with their own link rules, and the platforms themselves.
UNREAD = ("instagram.com", "facebook.com", "eventhouse.kr", "freeticket.co.kr", "suto.co.kr")
LINK = re.compile(r"(?:https?://)?(?:www\.|m\.)?((?:instagram|facebook)\.com/[A-Za-z0-9_./-]+)")
HANDLE = re.compile(r"(?<![\w.])@([A-Za-z0-9_.]{3,30})")
CHANNELS = 5    # Kakao channel searches per source and collection run
KAKAO_VERSION = 1
KAKAO = re.compile(r"(?:카카오톡?|카톡)\s*(?:공식\s*)?(?:플러스\s*)?(?:채널|친구|플친)[을를]?\s*(?:친구\s*)?(?:추가|등록|맺기)"
                   r"|플친\s*(?:추가|맺기)")
KAKAO_PAGE = re.compile(r"https?://pf\.kakao\.com/(_[A-Za-z0-9]{3,20})(?:/friend)?/?")
IDENTITY = ("host", "title", "details", "end", "steps", "platform", "winners")
ERRORS = (OSError, HTTPException, ValueError, KeyError, TypeError)


def post_link(url):
    """Canonical public post URL on Instagram or Facebook, else ''."""
    provider, canonical = _link(url)
    if not provider:
        return ""
    parts = urlsplit(canonical)
    path = parts.path.rstrip("/")
    if not POST[provider].fullmatch(path):
        return ""
    if path == "/permalink.php":
        return canonical if re.fullmatch(r"story_fbid=\d{1,30}&id=\d{1,30}", parts.query) else ""
    return canonical.split("?")[0]


def account_link(url):
    """Canonical account home, else ''."""
    provider, canonical = _link(url)
    if not provider:
        return ""
    path = urlsplit(canonical).path.rstrip("/")
    found = ACCOUNT[provider].fullmatch(path)
    if not found or found[1].lower() in RESERVED or found[1].lower().endswith(".php"):
        return ""
    return f"https://www.{provider}.com{path}/"


def _link(url):
    try:
        provider, canonical = social.link_info(url)
    except ValueError:
        return "", ""
    return (provider, canonical) if provider in POST else ("", "")


def compact(text):
    return re.sub(r"[^a-z0-9가-힣]", "", str(text).lower())


def names(host):
    """Ways the organizer may be written. A short part such as '서울시' is not enough on its own."""
    plain = re.sub(r"\([^)]*\)|㈜|주식회사", " ", host)
    whole = compact(plain)
    found = {whole, re.sub(r"([시군구])청$", r"\1", whole)}
    found.update(compact(w) for w in plain.split() if len(compact(w)) >= 6)
    return {n for n in found if len(n) >= 2}


def author(title):
    """The account's display name, which both sites put at the start of a page title."""
    name = re.split(r"\s*(?:\(@|\bon (?:Instagram|Facebook)\b|님의|님이|[•|:\"“]|\s[-–—]\s)", title, maxsplit=1)[0]
    name = re.sub(r"공식|official|인스타그램|instagram|페이스북|facebook", "", name, flags=re.I)
    return re.sub(r"([시군구])청$", r"\1", compact(name))


def owned(event, title):
    return author(title) in names(event["host"])


def terms(event):
    """Topic words. The prize and the listing site's own wording cannot identify an event."""
    skip = {compact(w) for w in event["host"].split()} | {compact(w) for w in (event.get("prize") or "").split()}
    found = []
    # EventHouse keeps the campaign title in details. FreeTicket details are eligibility notes.
    campaign = event.get("details") or "" if event.get("source") == collect.HOUSE else ""
    for text in (campaign, event["title"], event.get("steps") or ""):
        for word in re.findall(r"[가-힣A-Za-z0-9]+", text):
            stem = ENDINGS.sub("", word) if len(word) > 2 else word
            if (len(stem) >= 2 and not stem.isdigit() and not re.fullmatch(r"\d+\S{0,2}", stem)
                    and word not in COMMON and stem not in COMMON
                    and not any(compact(stem) in s for s in skip) and stem not in found):
                found.append(stem)
    return found[:12]


def deadlines(text, base):
    """Dates written as a closing date. Posting and announcement dates do not count."""
    day = r"((?:20\d\d\s*[.년/-]\s*)?\d{1,2}\s*[.월/-]\s*\d{1,2})(?!\d)"
    tail = r"\s*[.일]?\s*(?:\([월화수목금토일]\)\s*)?"
    found = re.findall(r"(?:~|∼|마감일?\s*[:：]?)\s*" + day, text) + re.findall(day + tail + r"(?:까지|마감)", text)
    return {near for near in (collect.near_date(d, base) for d in found) if near}


def matches(event, title, text):
    """0 unless the author, topic and a dated or counted detail all agree with the listing."""
    if not owned(event, title) or CLOSED.search(text):
        return 0
    end = date.fromisoformat(event["end"])
    dates = deadlines(text, end)
    if dates and event["end"] not in dates:
        return 0
    # The same campaign often returns every year.
    years = {int(y) for y in re.findall(r"(?<!\d)(20[2-3]\d)\s*[년./-]", text)}
    if years and not years & {end.year, (end - timedelta(days=45)).year}:
        return 0
    flat = compact(text)
    topic = sum(compact(t) in flat for t in terms(event))
    winners = event.get("winners") or 0
    counted = bool(winners > 1 and re.search(rf"(?<!\d){winners}\s*명", text.replace(",", "")))
    if topic < 2 or not (dates or counted):
        return 0
    return topic + 3 * bool(dates) + 2 * counted


def described(event, title, text):
    """Does another site's page describe exactly this event? Both facts must agree."""
    flat, winners = compact(title), event.get("winners") or 0
    if not any(n in flat or n in compact(text) for n in names(event["host"]) if len(n) >= 3) or CLOSED.search(title):
        return False
    counted = winners and re.search(rf"(?<!\d){winners}\s*명", text.replace(",", ""))
    if not counted or deadlines(text, date.fromisoformat(event["end"])) != {event["end"]}:
        return False
    prize = [compact(w) for w in re.findall(r"[가-힣A-Za-z]{2,}", event.get("prize") or "") if w not in COMMON]
    flat = compact(text)
    return any(w in flat for w in prize) or sum(compact(t) in flat for t in terms(event)) >= 2


def unread(url):
    host = urlsplit(url).hostname or ""
    return any(host == d or host.endswith("." + d) for d in UNREAD)


def public_page(url):
    """Read one public page. No redirects, private addresses or pages closed to crawlers."""
    parts = urlsplit(url)
    host = parts.hostname or ""
    if (parts.scheme != "https" or parts.netloc.lower() != host or not re.fullmatch(r"(?:[a-z0-9-]+\.)+[a-z]{2,63}", host)
            or unread(url)):
        return ""
    if not all(ipaddress.ip_address(a[4][0]).is_global for a in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)):
        return ""
    if not collect.robots(url, detail=True).can_fetch(collect.AGENT, url):
        return ""
    return collect.fetch(url, detail=True)


def page_posts(html, wants):
    found = {post_link("https://www." + m) for m in LINK.findall(html)} - {""}
    return {url for url in found if _link(url)[0] == wants}


def accounts(event, hits, wants):
    """The account named by the most sites. One site, or a tie, proves nothing.

    A page titled after the organizer counts fully, one that only mentions it by half.
    """
    sites = defaultdict(dict)
    for hit in hits:
        title, text = str(hit.get("title", "")), str(hit.get("description", ""))[:20000]
        site = ".".join((urlsplit(str(hit.get("link", ""))).hostname or "").split(".")[-2:])
        known = [n for n in names(event["host"]) if len(n) >= 3]
        weight = 1 if any(n in compact(title) for n in known) else 0.5 if any(n in compact(text) for n in known) else 0
        if not weight:
            continue
        found = set()
        for link in LINK.findall(text):
            home = account_link("https://www." + link.rstrip("."))
            if home and _link(home)[0] == wants:
                found.add(home.lower())
        if wants == "instagram":
            found.update(f"https://www.instagram.com/{h.rstrip('.').lower()}/" for h in HANDLE.findall(text))
        # A page listing many accounts is a directory, not a statement about this organizer.
        if len(found) <= 3:
            for home in found:
                sites[home][site] = max(weight, sites[home].get(site, 0))
    votes = {home: sum(by.values()) for home, by in sites.items()}
    ranked = sorted(votes, key=votes.get, reverse=True)
    if not ranked or votes[ranked[0]] < 2 or (len(ranked) > 1 and votes[ranked[1]] == votes[ranked[0]]):
        return ""
    return ranked[0] if account_link(ranked[0]) else ""


def choose(event, hits, read=public_page):
    """Return (post, account). Two equally good answers are no answer."""
    wants = PLATFORMS[event["platform"]]
    own, reported, homes, pages = {}, set(), set(), 0
    for hit in hits:
        url, title = str(hit.get("link", "")), collect.clean(str(hit.get("title", "")))[:200]
        text = title + " " + collect.clean(str(hit.get("description", "")))[:3000]
        if _link(url)[0]:
            if _link(url)[0] != wants:
                continue
            post, home = post_link(url), account_link(url)
            score = matches(event, title, text) if post else 0
            if score:
                own[post] = max(score, own.get(post, 0))
            elif home and owned(event, title) and OFFICIAL.search(url + " " + text):
                homes.add(home)
        elif pages < PAGES and not unread(url) and described(event, title, text):
            pages += 1
            try:
                found = page_posts(read(url), wants)
            except ERRORS:
                continue
            # A page with several posts does not say which one belongs to this event.
            if len(found) == 1:
                reported |= found
    best = max(own.values(), default=0)
    top = [url for url, score in own.items() if score == best] or list(reported)
    home = homes.pop() if len(homes) == 1 else "" if homes else accounts(event, hits, wants)
    return top[0] if len(top) == 1 else "", home


def query(event):
    end = date.fromisoformat(event["end"])
    winners = f"{event['winners']}명 " if event.get("winners") else ""
    prize = " ".join((event.get("prize") or "").split("·")[0].split())[:24]
    return " ".join(filter(None, [host_name(event), *terms(event)[:2], prize, "이벤트",
                                  f"{winners}{end.month}월 {end.day}일 마감", event["platform"]]))


def host_name(event):
    return " ".join(re.sub(r"\([^)]*\)", " ", event["host"]).split())[:50]


def ollama_items(text, key, count=10):
    req = Request("https://ollama.com/api/web_search",
                  data=json.dumps(dict(query=text, max_results=count)).encode(),
                  headers={"Content-Type": "application/json", "Authorization": "Bearer " + key})
    with build_opener(collect.NoRedirect).open(req, timeout=10) as res:
        results = json.loads(res.read(1_000_000))["results"]
    return [dict(title=r.get("title", ""), link=r["url"], description=r.get("content", "")) for r in results[:count]]


def provider(naver=None):
    """The configured search API, or None. Never a search page meant for people."""
    key = os.getenv("LUCKY_OLLAMA_API_KEY")
    if key:
        return lambda text: ollama_items(text, key)
    if naver:
        import agent_tools
        return lambda text: agent_tools.naver_items(text, *naver, "webkr")
    return None


def wanted(event, today):
    return (event.get("platform") in PLATFORMS and (event.get("end") or "") >= today
            and not event.get("entryUrl") and not event.get("entryUrls") and not event.get("directory"))


def channel_name(event):
    """The channel the notice asks for, else None. It is often not the organizer's full name."""
    steps = event.get("steps") or ""
    asked = KAKAO.search(steps)
    if not asked:
        return None
    before = [w for w in re.findall(r"[가-힣A-Za-z0-9]+", steps[:asked.start()]) if w not in ("공식", "official")]
    word = before[-1] if before else ""
    if len(word) >= 3 and word not in COMMON and not re.search(r"(?:고|후|및|기|에서|으로)$", word):
        return word
    return host_name(event)


def kakao_name(text):
    return re.sub(r"([시군구])청$", r"\1", re.sub(r"공식$|^공식", "", compact(text)))


def channel(name, hits):
    """Add page of the one channel with exactly this name. '…고객센터' or '…햇살론' is another channel."""
    found = set()
    for hit in hits:
        page = KAKAO_PAGE.fullmatch(str(hit.get("link", "")).split("?")[0])
        title = re.search(r"카카오톡\s*채널\s*[-|]\s*(.+)", collect.clean(str(hit.get("title", ""))))
        if page and title and kakao_name(title[1]) == kakao_name(name):
            found.add(f"https://pf.kakao.com/{page[1]}/friend")
    return found.pop() if len(found) == 1 else ""


def fill(items, previous, search):
    """Attach results to a refreshed listing. Returns False when the search API failed."""
    channels = keep_channels(items, previous)
    return fill_posts(items, previous, search) and fill_channels(channels, previous, search)


def keep_channels(items, previous):
    """Carry stored channels over first, so a failed search never loses one."""
    today = collect.now().date().isoformat()
    todo = []
    for event in items:
        name = channel_name(event)
        if not name or (event.get("end") or "") < today:
            continue
        saved = previous.get(event["url"], {}).get("kakaoLink")
        if isinstance(saved, dict) and saved.get("name") == name and saved.get("v") == KAKAO_VERSION:
            event["kakaoLink"] = saved
            if saved.get("url") or saved.get("checked") == today or saved.get("tries", 0) >= TRIES:
                continue
        todo.append((name, event))
    return sorted(todo, key=lambda pair: pair[1]["end"])


def fill_channels(todo, previous, search):
    if search is None:
        return True
    today = collect.now().date().isoformat()
    known = {e["kakaoLink"]["name"]: e["kakaoLink"]["url"] for e in previous.values()
             if isinstance(e.get("kakaoLink"), dict) and e["kakaoLink"].get("url")
             and e["kakaoLink"].get("v") == KAKAO_VERSION}
    calls = 0
    for name, event in todo:
        if name not in known:
            if calls >= CHANNELS:
                continue
            calls += 1
            try:
                known[name] = channel(name, search(f"{name} 카카오톡 채널 pf.kakao.com"))
            except ERRORS:
                return False
        event["kakaoLink"] = dict(v=KAKAO_VERSION, name=name, url=known[name], checked=today,
                                  tries=event.get("kakaoLink", {}).get("tries", 0) + 1)
    return True


def attach_channel(event):
    """Offer the channel beside any entry link. Adding it is always the person's own tap."""
    found = event.get("kakaoLink")
    if not isinstance(found, dict) or found.get("name") != channel_name(event):
        return
    url = str(found.get("url") or "")
    if KAKAO_PAGE.fullmatch(url) and url.startswith("https://"):
        event["relatedLinks"] = [*(r for r in event.get("relatedLinks", []) if r[1] != url),
                                 (f"카카오톡 채널 추가 · {found['name']}", url)]


def fill_posts(items, previous, search):
    today = collect.now().date().isoformat()
    todo = []
    for event in items:
        if not wanted(event, today):
            continue
        old = previous.get(event["url"], {})
        saved = old.get("webLink")
        if isinstance(saved, dict) and all(old.get(k) == event.get(k) for k in IDENTITY):
            event["webLink"] = saved
            if saved.get("post") or (saved.get("v") == VERSION and (
                    saved.get("checked") == today or saved.get("tries", 0) >= TRIES)):
                continue
        if old.get("directUrl") and old.get("directKind") != "post":
            continue
        todo.append(event)
    if search is None:
        return True
    known = {(e["host"], e["platform"]): e["webLink"]["account"] for e in [*previous.values(), *items]
             if isinstance(e.get("webLink"), dict) and e["webLink"].get("account")}
    # New events first, then the ones that close soonest.
    todo.sort(key=lambda e: (e.get("webLink", {}).get("tries", 0), e["end"]))
    stop, calls = time.monotonic() + BUDGET, 0
    for event in todo:
        if calls >= SEARCHES or time.monotonic() >= stop:
            break
        who = event["host"], event["platform"]
        try:
            calls += 1
            post, account = choose(event, search(query(event)))
            account = account or known.get(who, "")
            if not post and not account and calls < SEARCHES:
                calls += 1
                account = choose(event, search(f"{host_name(event)} 공식 홈페이지 {event['platform']} 주소"))[1]
        except ERRORS:
            return False
        if account:
            known[who] = account
        event["webLink"] = dict(v=VERSION, post=post, account=account, checked=today,
                                tries=event.get("webLink", {}).get("tries", 0) + 1)
    return True


def needs_form(event):
    steps = re.sub(r"\s+", "", event.get("steps", ""))
    return bool(re.search(r"(?<!플랫)폼|설문(?:에|을)?(?:지|조사|참여|응답|작성|링크|제출|접속|투표|\d*문항)"
                          r"|만족도조사|조사링크", steps))


def attach(event):
    """Use a stored result. Saved, listed and cross-checked links always come first."""
    found = event.get("webLink")
    if not isinstance(found, dict) or event.get("platform") not in PLATFORMS or event.get("directUrl"):
        return
    name = event["platform"]
    wants = PLATFORMS[name]
    post, home = found.get("post") or "", found.get("account") or ""
    if post and post_link(post) == post and _link(post)[0] == wants:
        if needs_form(event):
            # The post explains how to enter, the form itself is still unknown.
            event["relatedLinks"] = [*(r for r in event.get("relatedLinks", []) if r[1] != post), ("주최사 게시물", post)]
        else:
            event.update(directUrl=post, directKind="post")
    elif home and account_link(home) == home and _link(home)[0] == wants and not event.get("channelPage"):
        event["channelPage"] = (f"주최사 {name} 계정", home)
