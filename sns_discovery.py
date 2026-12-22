"""Find Instagram and Facebook event posts through the Naver Search API, and
suggest brand accounts from events already collected.

Meta sites are never fetched or scraped. Only search results that point at a
public post are kept, with the search snippet as the notice. The user opens
the post, checks the conditions and decides.
"""
from hashlib import sha256
import re
from urllib.parse import urlsplit

import agent_tools as ai
from collect import classify, clean, listing, near_date, now
import social

SNS_FEED = "SNS 발굴"
SEARCH_URL = "https://search.naver.com/"
# Short, generic phrases. A run sends len(QUERIES) * len(KINDS) requests.
QUERIES = (
    "인스타그램 이벤트 기대평 경품",
    "인스타그램 팔로우 이벤트 추첨",
    "인스타 댓글 이벤트 증정 마감",
    "페이스북 이벤트 댓글 경품 추첨",
)
KINDS = ("webkr", "blog")
EVENT = re.compile(r"이벤트|경품|응모|추첨|증정|giveaway", re.I)
CLOSED = re.compile(r"당첨자\s*발표|발표\s*명단|이벤트\s*(?:종료|마감됨)|종료된\s*이벤트")
POST = {
    "instagram": re.compile(r"^/(?:[A-Za-z0-9_.]{1,30}/)?(?:p|reel)/[A-Za-z0-9_-]{5,40}$"),
    "facebook": re.compile(r"^/(?:[A-Za-z0-9.]{1,80}/(?:posts|videos)/[A-Za-z0-9_-]{5,80}|permalink\.php|share/p/[A-Za-z0-9]{5,40})$"),
}
LABEL = {"instagram": "인스타그램", "facebook": "페이스북"}
# Paths under instagram.com and facebook.com that are not accounts.
RESERVED = {"p", "reel", "reels", "explore", "stories", "accounts", "tv", "direct", "about", "legal",
            "developer", "web", "share", "sharer", "sharer.php", "permalink.php", "groups", "events",
            "watch", "pages", "profile.php", "login", "hashtag", "help", "policies", "privacy", "ads",
            "business", "gaming", "marketplace", "photo", "photo.php", "plugins", "dialog", "story.php"}


def post_link(url):
    """Canonical public post URL on Instagram or Facebook, else ''."""
    try:
        provider, canonical = social.link_info(url)
    except ValueError:
        return ""
    if provider not in POST:
        return ""
    parts = urlsplit(canonical)
    path = parts.path.rstrip("/")
    if not POST[provider].fullmatch(path):
        return ""
    if path == "/permalink.php" and not re.fullmatch(r"story_fbid=\d{1,30}&id=\d{1,30}", parts.query):
        return ""
    return canonical.split("?")[0] if path != "/permalink.php" else canonical


def deadline(text, today):
    """A closing date stated in the snippet, e.g. '~12/31' or '12월 31일까지'."""
    m = re.search(r"(?:~|∼|마감|기간)\s*[:：]?\s*((?:20\d\d\s*[.년/-]\s*)?\d{1,2}\s*[.월/-]\s*\d{1,2})", text) or \
        re.search(r"((?:20\d\d\s*[.년/-]\s*)?\d{1,2}\s*[.월/-]\s*\d{1,2})\s*일?\s*(?:\([월화수목금토일]\)\s*)?까지", text)
    return near_date(m[1], today) if m else ""


def discover(creds, search=ai.naver_items, today=None):
    """One collection run. Returns listing items for Desk.update_feed."""
    today = today or now().date()
    items, seen, errors = [], set(), 0
    for query in QUERIES:
        for kind in KINDS:
            try:
                hits = search(query, *creds, kind)
            except (OSError, ValueError, KeyError, TypeError):
                errors += 1
                continue
            for hit in hits:
                url = post_link(str(hit.get("link", "")))
                title = clean(str(hit.get("title", "")))[:120]
                desc = clean(str(hit.get("description", "")))[:300]
                text = title + " " + desc
                if not url or url in seen or not EVENT.search(text) or CLOSED.search(text):
                    continue
                end = deadline(text, today)
                if end and end < today.isoformat():
                    continue
                seen.add(url)
                provider = "instagram" if "instagram.com" in url else "facebook"
                key = sha256(url.encode()).hexdigest()[:20]
                item = listing(SNS_FEED, key, title or LABEL[provider] + " 이벤트 후보", end, link=url,
                               method=classify("", text),
                               steps="검색 결과에서 찾은 SNS 게시물이에요. 원문에서 기간·조건·주최사를 확인하세요.",
                               details=desc)
                item.update(source=SNS_FEED, platform=LABEL[provider], sns=True, host=LABEL[provider])
                items.append(item)
    if errors == len(QUERIES) * len(KINDS):
        raise ValueError("네이버 검색 API에 연결하지 못했습니다. naver.json의 키와 한도를 확인하세요.")
    return items


def _accounts(text):
    """Instagram handles and Facebook page names linked or mentioned in text."""
    found = []
    for m in re.finditer(r"https?://(?:www\.|m\.)?(instagram|facebook)\.com/([A-Za-z0-9_.]{2,80})/?(?=[\s\"'<>)?#]|$)", text):
        name = m[2].lower()
        if name not in RESERVED and not name.endswith(".php"):
            found.append((m[1], name))
    for m in re.finditer(r"(?:인스타(?:그램)?|instagram)\s*[:：(]?\s*@([A-Za-z0-9_.]{2,30})", text, re.I):
        found.append(("instagram", m[1].lower().rstrip(".")))
    return found


def suggest(events, watched=(), limit=20):
    """Accounts seen across collected events, most frequent first."""
    skip = {w.lower().lstrip("@") for w in watched}
    counts = {}
    for e in events:
        text = " ".join(str(e.get(k) or "") for k in ("url", "directUrl", "steps", "details", "title"))
        text += " " + " ".join(str(link) for pair in e.get("relatedLinks") or [] for link in pair)
        for provider, name in set(_accounts(text)):
            if name in skip:
                continue
            entry = counts.setdefault((provider, name), dict(provider=provider, account=name, events=0, hosts=set(),
                                                             open=0))
            entry["events"] += 1
            entry["open"] += not e.get("closed")
            if e.get("host"):
                entry["hosts"].add(str(e["host"])[:40])
    rows = sorted(counts.values(), key=lambda r: (-r["events"], -r["open"], r["account"]))[:limit]
    return [dict(r, hosts=sorted(r["hosts"])[:3], label=LABEL[r["provider"]],
                 url=f"https://www.{r['provider']}.com/{r['account']}/") for r in rows]


def follow(config_path, provider, account):
    """Subscribe to a suggested account using the token of an enabled feed of the same provider."""
    import json
    if provider not in ("instagram", "facebook") or not isinstance(account, str):
        raise ValueError("계정을 확인하세요.")
    pattern = {"instagram": r"[A-Za-z0-9_.]{1,30}", "facebook": r"[0-9]{1,30}"}[provider]
    if not re.fullmatch(pattern, account):
        raise ValueError("페이스북 페이지는 숫자 ID로만 구독할 수 있어요. 관심 키워드로 추가해 주세요."
                         if provider == "facebook" else "인스타그램 계정명을 확인하세요.")
    config = social.settings(config_path)
    feeds = config.get("feeds", [])
    base = next((f for f in feeds if isinstance(f, dict) and f.get("enabled") is True
                 and f.get("provider") == provider), None)
    if base is None:
        raise ValueError(f"runtime/social.json에 사용 중인 {LABEL[provider]} API 계정이 없어요. 관심 키워드로 추가해 주세요.")
    if any(f.get("provider") == provider and str(f.get("account", "")).lower() == account.lower() for f in feeds):
        raise ValueError("이미 구독 중인 계정이에요.")
    if len(feeds) >= 10:
        raise ValueError("SNS 수집 계정은 최대 10개예요. 사용하지 않는 계정을 먼저 정리하세요.")
    entry = {k: v for k, v in base.items() if k in ("provider", "token", "ig_user_id")}
    entry.update(enabled=True, account=account)
    config["feeds"] = [*feeds, entry]
    social.configured_feeds(config)  # validate before writing
    config_path.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
    return social.PLATFORMS[provider][0] + " · " + account

