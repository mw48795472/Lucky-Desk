"""Find the organizer's own Instagram or Facebook post for events listed without one.

Only a search API is called, with public listing fields. The posts, accounts and
redirect links themselves are never opened. A post is linked only when the search
result names the organizer as its author and repeats this event's topic together
with its deadline or number of winners. Otherwise the organizer's official account
may be offered, always as an account and never as the event's post.
"""
import json
import os
import re
import time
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
SEARCHES = 10   # per source and collection run
BUDGET = 30     # seconds, inside the collector's own limit
TRIES = 3       # one search a day for an event that has no result yet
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
    for text in (event.get("details") or "", event["title"], event.get("steps") or ""):
        if text == event.get("prize"):
            continue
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


def choose(event, hits):
    """Return (post, account). Two equally good answers are no answer."""
    provider = PLATFORMS[event["platform"]]
    posts, accounts = {}, set()
    for hit in hits:
        url, title = str(hit.get("link", "")), collect.clean(str(hit.get("title", "")))[:200]
        text = title + " " + collect.clean(str(hit.get("description", "")))[:3000]
        if _link(url)[0] != provider:
            continue
        post = post_link(url)
        if post:
            score = matches(event, title, text)
            if score:
                posts[post] = max(score, posts.get(post, 0))
            continue
        home = account_link(url)
        if home and owned(event, title) and OFFICIAL.search(url + " " + text):
            accounts.add(home)
    best = max(posts.values(), default=0)
    top = [url for url, score in posts.items() if score == best]
    return top[0] if len(top) == 1 else "", accounts.pop() if len(accounts) == 1 else ""


def query(event):
    end = date.fromisoformat(event["end"])
    host = " ".join(re.sub(r"\([^)]*\)", " ", event["host"]).split())[:50]
    return " ".join([host, event["platform"], *terms(event)[:3], f"{end.year}년 {end.month}월 이벤트"])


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


def fill(items, previous, search):
    """Attach results to a refreshed listing. Returns False when the search API failed."""
    today = collect.now().date().isoformat()
    todo = []
    for event in items:
        if not wanted(event, today):
            continue
        old = previous.get(event["url"], {})
        saved = old.get("webLink")
        if isinstance(saved, dict) and all(old.get(k) == event.get(k) for k in IDENTITY):
            event["webLink"] = saved
            if saved.get("post") or saved.get("checked") == today or saved.get("tries", 0) >= TRIES:
                continue
        if old.get("directUrl") and old.get("directKind") != "post":
            continue
        todo.append(event)
    if search is None:
        return True
    # New events first, then the ones that close soonest.
    todo.sort(key=lambda e: (e.get("webLink", {}).get("tries", 0), e["end"]))
    stop = time.monotonic() + BUDGET
    for event in todo[:SEARCHES]:
        if time.monotonic() >= stop:
            break
        try:
            post, account = choose(event, search(query(event)))
        except ERRORS:
            return False
        old = event.get("webLink", {})
        event["webLink"] = dict(post=post, account=account or old.get("account", ""), checked=today,
                                tries=old.get("tries", 0) + 1)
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
