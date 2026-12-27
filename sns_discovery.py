"""Find Instagram and Facebook event posts through the Naver Search API, and
suggest brand accounts from events already collected.

Meta sites are never fetched or scraped. Only search results that point at a
public post are kept, with the search snippet as the notice. The user opens
the post, checks the conditions and decides.
"""
from hashlib import sha256
import re

import agent_tools as ai
from collect import classify, clean, listing, near_date, now
import insta_notice
from post_search import LABEL, RESERVED, post_link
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


def deadline(text, today):
    """A closing date stated in the snippet, e.g. '~12/31' or '12월 31일까지'."""
    m = re.search(r"(?:~|∼|마감|기간)\s*[:：]?\s*((?:20\d\d\s*[.년/-]\s*)?\d{1,2}\s*[.월/-]\s*\d{1,2})", text) or \
        re.search(r"((?:20\d\d\s*[.년/-]\s*)?\d{1,2}\s*[.월/-]\s*\d{1,2})\s*일?\s*(?:\([월화수목금토일]\)\s*)?까지", text)
    return near_date(m[1], today) if m else ""


def discover(creds, search=ai.naver_items, today=None, known=frozenset()):
    """One collection run. Returns listing items for Desk.update_feed.

    Posts in ``known`` are already listed elsewhere and are left out.
    """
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
                if (not url or url in seen or not EVENT.search(text) or CLOSED.search(text)
                        or insta_notice.closed(text) or insta_notice.sale(text)
                        or insta_notice.post_key(url) in known):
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


def ask(events, watched, feeds, limit=3, instagram=None):
    """Instagram brands worth subscribing to: in two or more notices, one still open.

    Asked only when an Instagram token is there (a connection or a feed) and there is room.
    """
    if instagram is None:
        instagram = any(f.get("provider") == "instagram" for f in feeds)
    if not instagram or len(feeds) >= social.MAX_FEEDS:
        return []
    rows = [r for r in suggest(events, watched, limit=50)
            if r["provider"] == "instagram" and r["events"] >= 2 and r["open"]]
    return [dict(account=r["account"], events=r["events"], open=r["open"]) for r in rows[:limit]]


def follow(config_path, provider, account):
    """Subscribe to a suggested account using the token of an enabled feed of the same provider."""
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
    linked = provider == "instagram" and social.meta_base(config)
    if base is None and not linked:
        raise ValueError(f"runtime/social.json에 사용 중인 {LABEL[provider]} API 계정이 없어요. 관심 키워드로 추가해 주세요.")
    if any(f.get("provider") == provider and str(f.get("account", "")).lower() == account.lower() for f in feeds):
        raise ValueError("이미 구독 중인 계정이에요.")
    if len(feeds) >= social.MAX_FEEDS:
        raise ValueError(f"SNS 수집 계정은 최대 {social.MAX_FEEDS}개예요. 사용하지 않는 계정을 먼저 정리하세요.")
    # With a Facebook Login connection the feed keeps no token of its own and follows the connection.
    entry = {"provider": provider} if linked else {k: v for k, v in base.items()
                                                    if k in ("provider", "token", "ig_user_id")}
    entry.update(enabled=True, account=account)
    config["feeds"] = [*feeds, entry]
    social.configured_feeds(config)  # validate before writing
    social.write_settings(config_path, config)
    return social.PLATFORMS[provider][0] + " · " + account

