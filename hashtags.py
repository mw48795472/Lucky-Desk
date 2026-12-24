"""Instagram hashtag collection through the official Hashtag Search API.

Needs Meta App Review for the Instagram Public Content Access feature and the
instagram_basic permission. It reuses the professional account and token of an
enabled Instagram feed in runtime/social.json.

An account may query 30 unique hashtags in a rolling 7 days. A hashtag takes a
slot from its first query until 7 days later; querying it again meanwhile is
free. Fixed tags keep their slots, the seasonal ones change each Monday, and a
new tag waits until a slot is free. recent_media returns only the last 24 hours
and never the poster's username, so the organizer is read from @mentions.

Captions are not stored, and neither are participants' posts: posts that only
regram an event are counted, not linked.
"""
from collections import Counter
from datetime import datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.parse import parse_qsl, urlencode, urlsplit

from collect import listing, now
import insta_notice
import seasons
import social

HASHTAG_FEED = "인스타 해시태그"
URL = "https://www.instagram.com/"
STATE = Path(__file__).resolve().parent / "runtime" / "hashtags.json"
LIMIT = 30
SEASONAL = 5
WINDOW = timedelta(days=7)
EVERY = 7140  # Seconds between runs: recent_media covers a day, so every two hours is plenty.
PAGES = 2
VERIFY_PER_RUN = 5
FIELDS = "id,caption,comments_count,like_count,media_type,permalink,timestamp"
FIXED = (
    "이벤트", "이벤트진행중", "인스타이벤트", "sns이벤트",
    "댓글이벤트", "팔로우이벤트", "좋아요이벤트", "친구태그이벤트", "인증이벤트",
    "퀴즈이벤트", "설문이벤트", "공유이벤트", "스토리이벤트", "추첨이벤트",
    "상품권이벤트", "커피이벤트", "기프티콘이벤트", "선물이벤트", "경품이벤트", "치킨이벤트", "스타벅스이벤트",
    "공공기관이벤트", "오픈이벤트", "출시이벤트", "기념이벤트",
)
NAME = re.compile(r"[0-9A-Za-z가-힣_]{1,40}")
RECRUIT = re.compile(r"체험단|서포터즈|기자단|인플루언서\s*모집|협찬|원고료|제품을?\s*제공\s*받|유료\s*광고")
REGRAM = re.compile(r"regram|repost|regrann|리그램|님의\s*게시물|이벤트\s*참여\s*(?:합니다|해요|완료|했어요|중)"
                    r"|참여\s*(?:합니다|완료|했어요)|#이벤트참여", re.I)
MENTION = re.compile(r"(?<![\w.@])@([A-Za-z0-9_](?:[A-Za-z0-9_.]{0,28}[A-Za-z0-9_])?)")
KOREAN = re.compile(r"[가-힣]")


def tag_name(value):
    tag = value.strip().lstrip("#").lower() if isinstance(value, str) else ""
    if not NAME.fullmatch(tag):
        raise ValueError("해시태그는 # 없이 한글·영문·숫자·_ 40자 이내로 적어 주세요.")
    return tag


def configured(config):
    """Hashtag settings, with the Instagram account that lends its token, or None."""
    h = config.get("hashtags")
    if h is None:
        return None
    if (not isinstance(h, dict) or set(h) - {"enabled", "auto_season", "pinned", "fixed"}
            or type(h.get("enabled", False)) is not bool or type(h.get("auto_season", True)) is not bool
            or not isinstance(h.get("pinned", []), list) or len(h.get("pinned", [])) > SEASONAL
            or not isinstance(h.get("fixed", []), list) or len(h.get("fixed", [])) > LIMIT):
        raise ValueError("runtime/social.json의 hashtags 설정을 확인하세요.")
    fixed = list(dict.fromkeys(tag_name(t) for t in h.get("fixed") or FIXED))
    pinned = [t for t in dict.fromkeys(tag_name(t) for t in h.get("pinned", [])) if t not in fixed]
    base = next((f for f in config.get("feeds", []) if isinstance(f, dict) and f.get("enabled") is True
                 and f.get("provider") == "instagram"), None)
    return dict(enabled=h.get("enabled", False), auto=h.get("auto_season", True), pinned=pinned, fixed=fixed,
                base=(str(base["ig_user_id"]), base["token"]) if base else None)


def update(config_path, fields):
    """Change what the dashboard may change: on or off, automatic seasons and pins."""
    config = social.settings(config_path)
    h = dict(config.get("hashtags") or {})
    for key, name in (("enabled", "enabled"), ("auto", "auto_season")):
        if key in fields:
            if type(fields[key]) is not bool:
                raise ValueError("잘못된 요청입니다.")
            h[name] = fields[key]
    if "pinned" in fields:
        if not isinstance(fields["pinned"], list):
            raise ValueError("잘못된 요청입니다.")
        h["pinned"] = list(dict.fromkeys(tag_name(t) for t in fields["pinned"]))
        if len(h["pinned"]) > SEASONAL:
            raise ValueError(f"계절 자리에 고정할 수 있는 태그는 {SEASONAL}개까지예요.")
    config["hashtags"] = h
    settings = configured(config)  # validate before writing
    config_path.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
    return settings


def load(path=STATE):
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(state, dict):
            raise ValueError
    except (OSError, ValueError):
        state = {}
    for key in ("ids", "used", "season", "stats", "missing"):
        if not isinstance(state.get(key), dict):
            state[key] = {}
    if type(state.get("foreign")) is not int:
        state["foreign"] = 0
    return state


def save(state, path=STATE):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    temp.replace(path)


def occupied(state, at):
    """Our tags still inside their 7 days, with when each slot frees."""
    busy = {}
    for tag, first in state["used"].items():
        try:
            ends = datetime.fromisoformat(first) + WINDOW
        except (TypeError, ValueError):
            continue
        if ends > at:
            busy[tag] = ends
    return busy


def weak(state, at):
    """Tags that ran a full week, saw posts and found no event."""
    out = set()
    for tag, s in state["stats"].items():
        try:
            ran = at - datetime.fromisoformat(s["since"])
        except (TypeError, ValueError, KeyError):
            continue
        if ran >= timedelta(days=6) and s.get("posts", 0) >= 20 and not s.get("events"):
            out.add(tag)
    return out


def season(settings, state, today, notices=(), at=None):
    """This week's seasonal tags. Recomputed each Monday or when the settings change."""
    at = at or now()
    key = sha256(json.dumps([settings["auto"], settings["pinned"], settings["fixed"]]).encode()).hexdigest()[:12]
    current = state["season"]
    if current.get("key") == key and current.get("next", "") > today.isoformat() and current.get("tags"):
        return current
    rows = [dict(tag=t, peak="", hits=0, pinned=True) for t in settings["pinned"]]
    if settings["auto"]:
        rows += seasons.pick(today, notices, weak(state, at), skip=[*settings["fixed"], *settings["pinned"]],
                             count=SEASONAL - len(rows))
    state["season"] = dict(key=key, since=today.isoformat(),
                           next=(seasons.monday(today) + timedelta(days=7)).isoformat(),
                           tags=[r["tag"] for r in rows[:SEASONAL]], info=rows[:SEASONAL])
    return state["season"]


def plan(settings, state, today, notices=(), at=None):
    """Tags to query now: fixed first, then seasonal, never past 30 slots in 7 days."""
    at = at or now()
    wanted = list(dict.fromkeys([*settings["fixed"], *season(settings, state, today, notices, at)["tags"]]))
    busy = occupied(state, at)
    free = LIMIT - len(busy) - state["foreign"]
    tags = []
    for tag in wanted:
        if tag in busy:
            tags.append(tag)
        elif free > 0:
            tags.append(tag)
            free -= 1
    return tags


def _get(path, base):
    return social.request_json("graph.facebook.com", path, bearer=base[1])


def sync(state, base, at):
    """Count slots this account used elsewhere, from recently_searched_hashtags."""
    try:
        result = _get(f"/{social.GRAPH}/{base[0]}/recently_searched_hashtags?limit={LIMIT}", base)
        ids = {str(row["id"]) for row in result["data"]}
    except (ValueError, KeyError, TypeError, OSError):
        return False
    ours = {ident: tag for tag, ident in state["ids"].items()}
    state["foreign"] = len([i for i in ids if i not in ours])
    busy = occupied(state, at)
    for ident in ids:
        tag = ours.get(ident)
        if tag and tag not in busy:  # We lost its start: count from now, which frees it later, not sooner.
            state["used"][tag] = at.isoformat(timespec="seconds")
    for tag in list(busy):
        if state["ids"].get(tag) not in ids:
            del state["used"][tag]
    return True


def hashtag_id(tag, state, base):
    if tag not in state["ids"]:
        result = _get(f"/{social.GRAPH}/ig_hashtag_search?" + urlencode({"user_id": base[0], "q": tag}), base)
        ident = str(result["data"][0]["id"])
        if not re.fullmatch(r"[0-9]{1,30}", ident):
            raise ValueError("해시태그 ID를 확인할 수 없습니다.")
        state["ids"][tag] = ident
    return state["ids"][tag]


def recent(ident, base, pages=PAGES):
    """Up to ``pages`` pages of 50 posts from the last 24 hours."""
    path = f"/{social.GRAPH}/{ident}/recent_media?" + urlencode(
        {"user_id": base[0], "fields": FIELDS, "limit": 50})
    posts = []
    for _ in range(pages):
        result = _get(path, base)
        data = result.get("data")
        if not isinstance(data, list):
            raise ValueError("해시태그 응답을 확인할 수 없습니다.")
        posts += data
        nxt = urlsplit(str((result.get("paging") or {}).get("next") or ""))
        if (len(data) < 50 or nxt.scheme != "https" or nxt.hostname != "graph.facebook.com"
                or not nxt.path.endswith(f"/{ident}/recent_media")):
            break
        # Follow the next page with the token in the header, never in the address.
        path = nxt.path + "?" + urlencode([(k, v) for k, v in parse_qsl(nxt.query) if k != "access_token"])
    return posts


def organizer(caption):
    """The account the event is about: the one to follow, else the first mentioned."""
    names = [m[1].lower() for m in MENTION.finditer(caption)]
    for m in MENTION.finditer(caption):
        if re.match(r"\s*(?:님|계정)?\s*(?:을|를)?\s*(?:팔로우|팔로잉|follow)", caption[m.end():m.end() + 12], re.I):
            return m[1].lower()
    return names[0] if names else ""


def _url(post):
    try:
        provider, url = social.link_info(post.get("permalink"))
    except ValueError:
        return ""
    return url if provider == "instagram" and insta_notice.post_key(url) else ""


def _read(post, today, previous):
    caption = post.get("caption")
    url = _url(post)
    if not isinstance(caption, str) or not url or not insta_notice.EVENT.search(caption):
        return "none", None
    posted = social._posted(post, today)
    key = insta_notice.digest(caption)
    old = (previous or {}).get(url)
    if old and old.get("captionKey") == key:
        return "event", dict(url=url, caption=caption, posted=posted, key=key, old=old,
                             fields={k: old[k] for k in social.KEPT if k in old})
    kind, fields = insta_notice.read(caption, posted)
    return kind, dict(url=url, caption=caption, posted=posted, key=key, old=None, fields=fields)


def collect(settings, state_path=STATE, known=frozenset(), previous=None, notices=(), subscribed=frozenset(),
            ask=None, at=None, today=None):
    """One run. Returns listing items for Desk.update_feed, with ``skipped`` reasons."""
    if not settings or not settings["enabled"] or not settings["base"]:
        raise ValueError("해시태그 수집이 꺼져 있거나 인스타그램 API 계정이 없어요.")
    base = settings["base"]
    at = at or now()
    today = today or at.date()
    state = load(state_path)
    sync(state, base, at)
    tags = plan(settings, state, today, notices, at)
    busy = occupied(state, at)
    seen, errors = {}, 0
    for tag in tags:
        try:
            ident = hashtag_id(tag, state, base)
            if tag not in busy:
                state["used"][tag] = at.isoformat(timespec="seconds")
                state["stats"][tag] = dict(since=state["used"][tag], posts=0, events=0)
            posts = recent(ident, base)
        except (ValueError, KeyError, TypeError, IndexError, OSError):
            errors += 1
            continue
        stats = state["stats"].setdefault(tag, dict(since=at.isoformat(timespec="seconds"), posts=0, events=0))
        stats["posts"] += len(posts)
        for post in posts:
            if isinstance(post, dict):
                seen.setdefault(insta_notice.post_key(str(post.get("permalink") or "")), (post, set()))[1].add(tag)
    seen.pop("", None)
    if tags and errors == len(tags):
        save(state, state_path)
        raise ValueError("인스타그램 해시태그 API에 연결하지 못했어요. 앱 심사 승인과 토큰 권한을 확인하세요.")

    skipped, groups = Counter(), {}
    subscribed = {s.lower() for s in subscribed}
    for key, (post, found) in seen.items():
        caption = post.get("caption")
        if not isinstance(caption, str) or not insta_notice.EVENT.search(caption):
            continue
        if not KOREAN.search(caption):
            skipped["foreign"] += 1
            continue
        if RECRUIT.search(caption):
            skipped["recruit"] += 1
            continue
        host = organizer(caption)
        if key in known or (host and host in subscribed):
            skipped["merged"] += 1
            continue
        kind, read = _read(post, today, previous)
        if kind != "event":
            if kind != "none":
                skipped[kind] += 1
            continue
        fields = read["fields"]
        if fields.get("end") and fields["end"] < today.isoformat():
            skipped["past"] += 1
            continue
        read.update(post=post, regram=bool(REGRAM.search(caption)), host=host)
        group = groups.setdefault((host or key, fields.get("end", ""), fields.get("prize", "")[:20]),
                                  dict(posts=[], tags=set(), host=host))
        group["posts"].append(read)
        group["tags"] |= found

    # Events already found on their organizer's own account, by organizer, end and prize.
    verified = {}
    for e in (previous or {}).values():
        if e.get("hostCheck") == "verified" and str(e.get("host", "")).startswith("@"):
            verified[(e["host"][1:], e.get("end", ""), str(e.get("prize", ""))[:20])] = e
    items, budget = [], VERIFY_PER_RUN
    for gkey, group in groups.items():
        host, posts = group["host"], group["posts"]
        originals = sorted((p for p in posts if not p["regram"]), key=lambda p: (p["posted"], p["url"]))
        rep = originals[0] if originals else None
        if rep is None and gkey in verified:  # Only regrams this time: keep the organizer's post found before.
            old = verified[gkey]
            rep = dict(url=old["url"], caption="", posted=None, key=old.get("captionKey", ""), old=old, regram=False,
                       fields={k: old[k] for k in social.KEPT if k in old}, post={"comments_count": old.get("comments")})
        check = "verified" if rep and rep["old"] and rep["old"].get("hostCheck") == "verified" else ""
        if host and not check and budget > 0 and state["missing"].get(host, "") < (at - timedelta(hours=12)).isoformat():
            budget -= 1
            found = verify(host, posts, base, today)
            if found:
                rep, check = found
            else:  # Not on that account now: ask again in half a day, not every run.
                state["missing"][host] = at.isoformat(timespec="seconds")
        regrams = len(posts) - (1 if rep in posts else 0)
        if rep is None:
            skipped["regram"] += len(posts)  # Only participants' posts: nothing to link.
            continue
        if insta_notice.post_key(rep["url"]) in known:  # The organizer's post is listed already.
            skipped["merged"] += 1
            continue
        fields = rep["fields"]
        if not rep["old"]:
            fields = insta_notice.fill(fields, rep["caption"], rep["posted"], ask)
            label = (fields["prize"] + " 이벤트" if fields["prize"]
                     else "이벤트" if fields["method"] == "기타" else fields["method"] + " 이벤트")
            fields.update(steps=insta_notice.steps(fields),
                          title=f"{label} · {rep['posted'].month}/{rep['posted'].day} 게시")
        # One event per organizer, end and prize, even when a later run finds the organizer's own post.
        ident = sha256("|".join(gkey).encode()).hexdigest()[:20]
        item = listing(HASHTAG_FEED, ident, fields["title"], fields.get("end", ""), link=rep["url"],
                       steps=fields["steps"], method=fields["method"], prize=fields.get("prize", ""),
                       winners=fields.get("winners", 0), announcement=fields.get("announcement", ""))
        item.update(source=HASHTAG_FEED, platform="인스타그램", sns=True, host="@" + host if host else "인스타그램",
                    captionKey=rep["key"], actions=fields.get("actions", []), filled=fields.get("filled", ""),
                    foundTags=sorted(group["tags"])[:3], hostCheck=check or ("guess" if host else ""),
                    regrams=regrams)
        if host:
            item["relatedLinks"] = [["주최 계정", f"https://www.instagram.com/{host}/"]]
        comments = rep["post"].get("comments_count")
        if type(comments) is int and comments >= 0:
            item["comments"] = comments
        items.append(item)
        if not (previous or {}).get(rep["url"]):  # Count each event once, when it is new.
            for tag in group["tags"]:
                if tag in state["stats"]:
                    state["stats"][tag]["events"] += 1
    day = (at - timedelta(days=1)).isoformat()
    state["missing"] = {k: v for k, v in state["missing"].items() if v >= day}
    save(state, state_path)
    items = social.Feed(items)
    items.skipped = dict(skipped)  # foreign, recruit, merged, closed, sale, past, regram
    return items


def verify(host, posts, base, today):
    """Look for the event among the organizer's own recent posts (Business Discovery).

    Returns the organizer's post and "verified", or None when it is not there.
    """
    try:
        media = social.get_posts(dict(provider="instagram", account=host, ig_user_id=base[0], token=base[1]))
    except (ValueError, KeyError, TypeError, OSError):
        return None
    if not isinstance(media, list):
        return None
    mine = {insta_notice.post_key(str(m.get("permalink") or "")): m for m in media if isinstance(m, dict)}
    for p in posts:
        if insta_notice.post_key(p["url"]) in mine and not p["regram"]:
            return p, "verified"
    want = posts[0]["fields"]
    for m in media:
        kind, read = _read(m, today, None) if isinstance(m, dict) else ("none", None)
        if (kind == "event" and read["fields"].get("end") == want.get("end")
                and read["fields"].get("prize", "")[:20] == want.get("prize", "")[:20]):
            read.update(post=m, regram=False, host=host)
            return read, "verified"
    return None


def status(settings, state_path=STATE, notices=(), at=None):
    """What the dashboard shows. No network request."""
    at = at or now()
    if not settings:
        return dict(configured=False, limit=LIMIT, fixedDefault=list(FIXED))
    state = load(state_path)
    current = season(settings, state, at.date(), notices, at)
    busy = occupied(state, at)
    low = weak(state, at)

    def row(tag):
        s = state["stats"].get(tag, {})
        return dict(tag=tag, posts=s.get("posts", 0), events=s.get("events", 0), weak=tag in low,
                    frees=busy[tag].isoformat(timespec="minutes") if tag in busy else "")
    return dict(configured=True, enabled=settings["enabled"], ready=bool(settings["base"]), auto=settings["auto"],
                limit=LIMIT, used=len(busy), foreign=state["foreign"], next=current["next"],
                fixed=[row(t) for t in settings["fixed"]],
                season=[dict(row(r["tag"]), peak=r.get("peak", ""), hits=r.get("hits", 0),
                             pinned=bool(r.get("pinned"))) for r in current["info"]])
