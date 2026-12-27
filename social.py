"""User-selected SNS links and opt-in, read-only provider feeds."""
from http.client import HTTPSConnection
import json
import os
from pathlib import Path
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from datetime import date
from collections import Counter

from collect import classify, listing, now, public_link
import insta_notice

CONFIG = Path(__file__).resolve().parent / "runtime" / "social.json"
GRAPH = "v27.0"
MAX_FEEDS = 30  # Read in turns: a scheduled run reads at most desk.SOCIAL_PER_RUN of them.
# Fields read again from an unchanged caption instead of parsing it twice.
KEPT = ("end", "announcement", "winners", "prize", "method", "steps", "actions", "filled", "title")
PLATFORMS = {
    "instagram": ("인스타그램", ("instagram.com",)),
    "facebook": ("페이스북", ("facebook.com", "fb.watch", "fb.me")),
    "x": ("X", ("x.com", "twitter.com")),
    "naver": ("네이버", ("naver.com", "naver.me")),
    "kakao": ("카카오톡", ("kakao.com", "kakao.link", "kakaotalk.com")),
}


def link_info(value):
    if not isinstance(value, str) or not 1 <= len(value) <= 2048 or not public_link(value):
        raise ValueError("공개 게시물의 https 링크를 입력하세요.")
    parts = urlsplit(value)
    host = parts.hostname
    provider = next((p for p, (_, domains) in PLATFORMS.items()
                     if any(host == d or host.endswith("." + d) for d in domains)), None)
    bad = ("accounts.", "nid.", "mail.", "auth.", "kauth.", "oauth.", "talk.")
    if (not provider or parts.scheme != "https" or parts.netloc.lower() != host
            or host.startswith(bad) or not parts.path.strip("/")
            or re.search(r"(?i)/(?:i/flow|oauth|login|accounts|direct|messages|settings|chats?)(?:[./]|$)", parts.path)):
        raise ValueError("로그인·메시지 주소 대신 지원하는 SNS의 공개 게시물 주소를 사용하세요.")
    query = []
    for key, val in parse_qsl(parts.query):
        k = key.lower()
        if re.search("token|password|secret|session|^code$|^state$|^auth", k):
            raise ValueError("인증 정보가 포함된 링크는 사용할 수 없습니다.")
        if k.startswith("utm_") or k in ("igsh", "igshid", "fbclid", "mibextid", "ref_src", "ref_url"):
            continue
        if provider == "x" and k in ("s", "t"):
            continue
        query.append((key, val))
    if provider == "x":
        host = "x.com"
    if provider == "instagram":
        host = "www.instagram.com"
    url = urlunsplit(("https", host, parts.path.rstrip("/"), urlencode(query), ""))
    if len(url) > 2048:
        raise ValueError("링크가 너무 깁니다.")
    return provider, url


def clip(fields):
    """Never fetch a URL pasted by the user or received from the extension."""
    provider, url = link_info(fields.get("url"))
    label = PLATFORMS[provider][0]
    text = fields.get("text", "")
    title = fields.get("title", "")
    if not isinstance(text, str) or not isinstance(title, str) or len(text) > 12000:
        raise ValueError("선택한 글을 12,000자 이내로 줄여 주세요.")
    text = text.strip()
    title = (text.splitlines()[0] if text else title).strip()
    if not title:
        title = label + " 이벤트 · " + urlsplit(url).path.split("/")[-1][:40]
    return dict(title=title[:200], url=url, steps=text, platform=label, sns=True,
                host=urlsplit(url).hostname, method=classify("", title + " " + text))


def request_json(host, path, *, bearer="", form=None, authorization=""):
    """Fixed API hosts only. Never forward authorization headers across redirects."""
    headers = {"Accept": "application/json", "User-Agent": "LuckyDesk/1.0"}
    if bearer:
        headers["Authorization"] = "Bearer " + bearer
    if authorization:
        headers["Authorization"] = authorization
    if form:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    conn = HTTPSConnection(host, timeout=12)
    try:
        conn.request("POST" if form else "GET", path, urlencode(form) if form else None, headers)
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError(f"API 응답 {response.status} · 권한과 사용 한도를 확인하세요.")
        raw = response.read(1_000_001)
        if len(raw) > 1_000_000:
            raise ValueError("API 응답이 너무 큽니다.")
        result = json.loads(raw)
        if not isinstance(result, dict) or "error" in result or "errors" in result:
            raise ValueError("API 설정과 계정 권한을 확인하세요.")
        return result
    finally:
        conn.close()


def settings(path=None):
    path = path or CONFIG
    if not path.exists():
        return {}
    try:
        config = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(config, dict) or set(config) - {"login", "feeds", "hashtags", "meta"}:
            raise ValueError
        if not isinstance(config.get("feeds", []), list) or len(config.get("feeds", [])) > MAX_FEEDS:
            raise ValueError
        if not isinstance(config.get("login", {}), dict) or not isinstance(config.get("meta", {}), dict):
            raise ValueError
        return config
    except (OSError, ValueError):
        raise ValueError("runtime/social.json 설정을 확인하세요.") from None


def write_settings(path, config):
    """Replace runtime/social.json in one step, so a crash never leaves half a file with tokens."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temp, path)


def meta_base(config):
    """The Instagram account connected with Facebook Login, as (ig_user_id, token), or None."""
    m = config.get("meta") or {}
    ig, token = str(m.get("ig_user_id", "")), m.get("token")
    if re.fullmatch(r"[0-9]{1,30}", ig) and isinstance(token, str) and re.fullmatch(r"[\x21-\x7e]{8,4096}", token):
        return ig, token
    return None


def instagram_base(config):
    """The account whose token Business Discovery and hashtag search use: the connection, else a feed's."""
    base = meta_base(config)
    if base:
        return base
    f = next((f for f in config.get("feeds", []) if isinstance(f, dict) and f.get("enabled") is True
              and f.get("provider") == "instagram" and f.get("token") and f.get("ig_user_id")), None)
    return (str(f["ig_user_id"]), f["token"]) if f else None


def configured_feeds(config):
    feeds = {}
    for f in config.get("feeds", []):
        if not isinstance(f, dict) or type(f.get("enabled")) is not bool:
            raise ValueError("SNS 수집 설정의 enabled를 확인하세요.")
        if not f["enabled"]:
            continue
        if f.get("provider") == "instagram" and not f.get("token") and not f.get("ig_user_id"):
            base = meta_base(config)  # Follows the account connected with Facebook Login.
            if base:
                f = {**f, "ig_user_id": base[0], "token": base[1]}
            elif "meta" in config:
                continue  # Disconnected: waits for the next connection instead of failing every feed.
        p, account, token = f.get("provider"), f.get("account"), f.get("token")
        patterns = {"facebook": r"[0-9]{1,30}", "instagram": r"[A-Za-z0-9_.]{1,30}", "x": r"[0-9]{1,30}"}
        if (not isinstance(p, str) or p not in patterns or not isinstance(account, str)
                or not re.fullmatch(patterns[p], account) or not isinstance(token, str)
                or not re.fullmatch(r"[\x21-\x7e]{8,4096}", token)):
            raise ValueError("SNS 수집 계정과 액세스 토큰을 확인하세요.")
        if p == "instagram" and not re.fullmatch(r"[0-9]{1,30}", str(f.get("ig_user_id", ""))):
            raise ValueError("Instagram 프로페셔널 계정 ID가 필요합니다.")
        if p == "x" and f.get("allow_paid") is not True:
            raise ValueError("X 수집은 유료 사용 동의가 필요합니다.")
        url = {"instagram": "https://www.instagram.com/", "facebook": "https://www.facebook.com/",
               "x": "https://x.com/i/user/"}[p] + account
        name = PLATFORMS[p][0] + " · " + account
        if name in feeds:
            raise ValueError("중복된 SNS 수집 계정입니다.")
        feeds[name] = (url, f)
    return feeds


def get_posts(f):
    p, account = f["provider"], f["account"]
    if p == "x":
        path = f"/2/users/{account}/tweets?max_results=10&exclude=retweets,replies&tweet.fields=created_at"
        result = request_json("api.x.com", path, bearer=f["token"])
        if result.get("meta", {}).get("result_count") == 0:
            return []
    elif p == "instagram":
        fields = ("business_discovery.username(" + account + ")"
                  "{media.limit(10){id,caption,permalink,timestamp,comments_count}}")
        path = f"/{GRAPH}/{f['ig_user_id']}?" + urlencode({"fields": fields})
        result = request_json("graph.facebook.com", path, bearer=f["token"])["business_discovery"]["media"]
    else:
        path = f"/{GRAPH}/{account}/posts?fields=id,message,permalink_url,created_time&limit=10"
        result = request_json("graph.facebook.com", path, bearer=f["token"])
    return result["data"]


def _posted(post, today):
    try:
        return date.fromisoformat((post.get("timestamp") or post.get("created_time") or post.get("created_at") or "")[:10])
    except ValueError:
        return today


def download_feed(name, f, previous=None, known=frozenset(), ask=None, today=None):
    """Keep a link and the conditions read from the caption. Do not archive third-party posts.

    ``previous`` maps a link to the event already saved from it, so an unchanged
    caption is not read again. A post in ``known`` is already listed by another
    source and is left to it. ``ask`` may read a caption the rules cannot date.
    """
    p = f["provider"]
    today = today or now().date()
    items, skipped = [], Counter()
    try:
        posts = get_posts(f)
        if not isinstance(posts, list):
            raise ValueError
        for post in posts[:10]:
            body = post.get("caption") or post.get("message") or post.get("text") or ""
            if not isinstance(body, str) or not insta_notice.EVENT.search(body):
                continue
            ident = str(post["id"])
            if not re.fullmatch(r"[0-9_]{1,80}", ident):
                continue
            link = {"x": f"https://x.com/i/status/{ident}", "instagram": post.get("permalink"),
                    "facebook": post.get("permalink_url")}[p]
            provider, url = link_info(link)
            if provider != p:
                continue
            if insta_notice.post_key(url) in known:
                skipped["merged"] += 1
                continue
            posted = _posted(post, today)
            key = insta_notice.digest(body)
            old = (previous or {}).get(url)
            if old and old.get("captionKey") == key:
                fields = {k: old[k] for k in KEPT if k in old}
            else:
                kind, fields = insta_notice.read(body, posted)
                if kind != "event":
                    skipped[kind] += 1
                    continue
                fields = insta_notice.fill(fields, body, posted, ask)
                label = (fields["prize"] + " 이벤트" if fields["prize"]
                         else "이벤트" if fields["method"] == "기타" else fields["method"] + " 이벤트")
                # The account is the event's host and source; the title says what it is.
                fields.update(steps=insta_notice.steps(fields), title=f"{label} · {posted.month}/{posted.day} 게시")
            if fields.get("end") and fields["end"] < today.isoformat():
                skipped["past"] += 1
                continue
            item = listing(name, ident, fields["title"], fields.get("end", ""), link=url, steps=fields["steps"],
                           method=fields["method"], prize=fields.get("prize", ""),
                           winners=fields.get("winners", 0), announcement=fields.get("announcement", ""))
            item.update(source=name, platform=PLATFORMS[p][0], sns=True, captionKey=key,
                        actions=fields.get("actions", []), filled=fields.get("filled", ""))
            comments = post.get("comments_count")
            if type(comments) is int and comments >= 0:
                item["comments"] = comments
            items.append(item)
    except (TypeError, KeyError, AttributeError, ValueError):
        raise ValueError("SNS 응답을 확인할 수 없습니다. 계정, API 권한과 한도를 확인하세요.") from None
    items = Feed(items)
    items.skipped = dict(skipped)  # merged, closed, sale, past
    return items


class Feed(list):
    """Collected items, with how many posts were left out and why."""
