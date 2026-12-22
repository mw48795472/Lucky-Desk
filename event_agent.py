"""Bounded, read-only analysis for Luck Bunny. No submission tools or navigation."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from datetime import date, datetime, timedelta
from functools import lru_cache
from hashlib import sha256
from http.client import HTTPException
import json
import os
import re
import threading
import time
from urllib.parse import unquote, urlsplit
import uuid

import agent_tools as ai
import destinations
from collect import HOUSE, SOURCES, TICKET, TicketDetails, now
import entry_directory
import entry_forms
import discovery
import llm
import mcp_agent
import post_search
import rag

SCHEMA = """
CREATE TABLE IF NOT EXISTS agent_results(
    event_id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS agent_state(
    id INTEGER PRIMARY KEY CHECK(id=1), enabled INTEGER DEFAULT 1,
    token TEXT DEFAULT '', lease TEXT DEFAULT '', stopping INTEGER DEFAULT 0,
    started TEXT DEFAULT '', finished TEXT DEFAULT '', current TEXT DEFAULT '',
    total INTEGER DEFAULT 0, done INTEGER DEFAULT 0, message TEXT DEFAULT '',
    revision INTEGER DEFAULT 0
);
INSERT OR IGNORE INTO agent_state(id) VALUES(1);
"""
LIMIT = 6
LINK_SOURCES = (TICKET, HOUSE)
CONFLICTS = ("multiple", "mismatch", "invalid")
LINK_MODES = ("links", "links_full", "web")
BULK = ("pending", "all", *LINK_MODES)
SEARCH_KINDS = ("webkr", "blog")
ERRORS = (ValueError, OSError, HTTPException, KeyError, TypeError, AttributeError, IndexError)
PUBLIC = ("host", "title", "platform", "end", "until", "steps", "winners", "prize", "method", "source")
# Only organizer-owned paths verified on prior notices. Anonymous /p/... links
# and reposts are still review candidates, never evidence of account ownership.
OFFICIAL = {
    "유진그룹": ["https://www.instagram.com/hi_eugene_/p/"],
    "KT": ["https://www.instagram.com/kt.corp/p/"],
    "광주도시관리공사": ["https://www.instagram.com/gumc_official/p/"],
    "함양군 (@hamyang_korea)": ["https://www.instagram.com/hamyang_korea/p/"],
    "이벤트월드": ["https://www.instagram.com/eventworld_official/p/"],
    "경상남도교육청": ["https://www.facebook.com/gneducation/posts/"],
}


def fingerprint(event):
    fields = [event.get(k) for k in PUBLIC]
    if event["source"] == HOUSE:
        fields.extend([event.get("details"), event.get("announcement")])
    # A new classifier, such as a custom model, analyzes notices again.
    return sha256(json.dumps([1, llm.classifier(), fields]).encode()).hexdigest()


def link_fingerprint(event):
    """Public controls may rotate without a title, deadline or event id change."""
    fields = [event.get(k) for k in ("url", "entryUrl", "entryUrls")]
    return sha256(json.dumps(fields).encode()).hexdigest()


def eligible(event):
    return (event["source"] in SOURCES and not event["closed"] and event["state"] == "open"
            and bool(event.get("end")))


def candidate_url(event, value):
    try:
        url = destinations.normalize(value)
    except ValueError:
        return ""
    # Manual overrides may contain a user's own prefilled answers. Automated
    # discovery must never persist or sync those query parameters.
    if urlsplit(url).hostname in destinations.FORM_DOMAINS:
        url = entry_forms.canonical_form(url)
    return url if url and destinations.compatible(event, url) else ""


def check_saved_candidates(event, result):
    """Apply current URL rules to old AI suggestions without shifting a recommendation."""
    links, selected, seen = [], 0, set()
    for index, item in enumerate(result.get("links", []), 1):
        url = candidate_url(event, item.get("url"))
        if not url or url in seen:
            continue
        seen.add(url)
        links.append(dict(item, url=url))
        if index == result.get("selected"):
            selected = len(links)
    if links != result.get("links", []):
        result.update(links=links, selected=selected)
        result.pop("candidateKey", None)
        if not links and result.get("search") == "found":
            result["search"] = "empty"


def attach(event, row):
    if event["closed"] or event["source"] not in SOURCES:
        return
    # A recorded entry can still use its verified links without joining the analysis queue.
    result = {}
    if event.get("end") and row["analysis"] and row["fingerprint"] == fingerprint(event):
        result = json.loads(row["analysis"])
        # Older records have no control digest. Preserve those until refreshed.
        source_key = result.pop("sourceKey", None)
        if source_key and source_key != link_fingerprint(event):
            result = {}
    if eligible(event):
        event["cues"] = ai.source_steps(event["steps"])
        if result:
            check_saved_candidates(event, result)
            event["analysis"] = result
    if event["source"] not in LINK_SOURCES or event.get("directUrl"):
        return
    if result.get("directory"):
        event["directory"] = result["directory"]
        destinations.attach(event, "")
    elif result.get("verified"):
        kind = "detail" if result.get("original") == "found" else "agent"
        if result.get("original") == "web":
            kind = "web"
        url = candidate_url(event, result["verified"])
        if url:
            event.update(directUrl=url, directKind=kind)
        else:
            result.update(verified="", original="intermediate")
    if event["state"] == "open" and not event.get("directUrl"):
        event["lookup"] = discovery.lookup(event)


def web_provider(naver_state):
    if os.getenv("LUCKY_OLLAMA_API_KEY"):
        return "ollama"
    return "naver" if naver_state == "ready" else "duck"


def settings(db):
    """Read on every batch so the web worker and scheduled task see the same configuration."""
    path = db.path.parent / "naver.json"
    try:
        cfg = json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else {}
        pair = (os.getenv("LUCKY_NAVER_ID") or cfg.get("client_id"),
                os.getenv("LUCKY_NAVER_SECRET") or cfg.get("client_secret"))
        if not any(pair):
            return None, {}, "missing"
        if not all(isinstance(s, str) and re.fullmatch(r"[!-~]{4,256}", s) for s in pair):
            raise ValueError
        trusted = cfg.get("official", {})
        if not isinstance(trusted, dict) or not all(
                isinstance(v, list) and all(isinstance(p, str) and p.startswith("https://")
                                           and p.endswith("/") for p in v) for v in trusted.values()):
            raise ValueError
        return pair, {**OFFICIAL, **trusted}, "ready"
    except ERRORS:
        return None, {}, "invalid"


def trusted_match(event, url, text, trusted):
    # Listing sites rewrite campaign titles, so an exact title rarely appears in the post.
    # The author, topic and deadline or winner count together identify the same event.
    if (post_search.PLATFORMS.get(event["platform"], "-") + ".com" in (urlsplit(url).hostname or "")
            and post_search.post_link(url) and post_search.matches(event, text, text)):
        return destinations.compatible(event, url)
    # Pin the organizer to an explicit account/domain prefix, never to a display name.
    if not any(url.startswith(p) and len(url) > len(p) for p in trusted.get(event["host"], [])):
        return False
    host = urlsplit(url).hostname
    platform = event["platform"]
    if platform in destinations.POST_DOMAINS:
        if not any(host == d or host.endswith("." + d) for d in destinations.POST_DOMAINS[platform]):
            return False
    elif platform not in ("웹사이트", "SNS"):
        return False
    title = rag.compact(subject(event))
    winners = event["winners"]
    return bool(len(title) >= 5 and title in rag.compact(text) and winners and destinations.compatible(event, url) and
                re.search(rf"(?<!\d){winners}\s*명", text.replace(",", "")) and
                deadline_matches(event["end"], text)
                and not re.search(r"당첨자\s*발표\s*(?:명단|결과)|모집\s*종료|당첨자\s*명단", text))


def deadline_matches(end, text):
    # Collect dates explicitly marked as closing dates, not publication or result dates.
    # A snippet describing two different deadlines needs manual review.
    dates = set()
    for match in re.finditer(r"(?<!\d)(20\d\d)[./년 -]+\s*(\d{1,2})[./월 -]+\s*(\d{1,2})(?!\d)", text):
        before, after = text[:match.start()], text[match.end():]
        if (re.search(r"(?:마감일?|~|∼|종료일?)\s*[:：]?\s*$", before)
                or re.match(r"[일.]?\s*(?:\([월화수목금토일]\)\s*)?(?:까지|마감|종료)", after)):
            dates.add("%04d-%02d-%02d" % tuple(map(int, match.groups())))
    return dates == {end}


def subject(event):
    # EventHouse titles contain only the first prize, details contain the campaign.
    return (event.get("details") if event["source"] == HOUSE else "") or event["title"]


def batch_search(creds):
    """Share raw hits only within this run. Ranking and trust are per event."""
    @lru_cache(maxsize=64)
    def fetch(query):
        # Only the two independent endpoints for one notice may overlap.
        # Keep web before blog for stable deduplication, even if blog finishes first.
        with ThreadPoolExecutor(max_workers=2) as pool:
            return tuple(pool.map(lambda kind: ai.naver_items(query, *creds, kind), SEARCH_KINDS))
    return fetch


def search(event, creds, trusted, batch=None):
    query = " ".join([ai.clean(event["host"], 56), ai.clean(subject(event), 70), "이벤트"])
    if event["platform"] in destinations.POST_DOMAINS:
        query += " " + event["platform"]
    hits = {}
    groups = batch(query) if batch else (ai.naver_items(query, *creds, kind) for kind in SEARCH_KINDS)
    for group in groups:
        for item in group:
            url = candidate_url(event, item.get("link"))
            if not url or url in hits:
                continue
            parts = urlsplit(url)
            title, desc = ai.clean(item.get("title", ""), 120), ai.clean(item.get("description", ""), 180)
            text = title + " " + desc
            verified = trusted_match(event, url, text, trusted)
            if not verified and rag.compact(event["host"]) not in rag.compact(text + str(item.get("bloggername", ""))):
                continue
            hits[url] = dict(url=url, title=title or parts.hostname, description=desc,
                             platform=parts.hostname, trusted=verified)
    campaign = rag.compact(subject(event))

    def rank(hit):
        text = hit["title"] + " " + hit["description"]
        response = destinations.requires_form(event) and hit["platform"] in destinations.FORM_DOMAINS
        return hit["trusted"], response, campaign in rag.compact(text), deadline_matches(event["end"], text)

    return sorted(hits.values(), key=rank, reverse=True)[:5]


def discover_cloud(event, config, model_ready, *, timeout=50):
    """Explicit personal PC request only. No SQLite, saved URLs, user notes or cached results."""
    import mcp_server
    import mcp_web
    import official_forms

    if not isinstance(event, dict):
        raise ValueError("event")
    notice = {key: event[key] if event.get(key) is not None else ""
              for key in (*PUBLIC, "id", "url", "details", "announcement")}
    if (event.get("state") != "open" or event.get("closed") is not False
            or event.get("directKind") == "saved" or notice["source"] not in LINK_SOURCES
            or any(not isinstance(v, str) or len(v) > 12000 for k, v in notice.items() if k != "winners")
            or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", notice["id"])
            or not notice["host"].strip() or not notice["title"].strip()):
        raise ValueError("ineligible public event")
    notice["winners"] = 0 if event.get("winners") is None else event["winners"]
    if type(notice["winners"]) is not int or notice["winners"] < 0:
        raise ValueError("winners")
    at = now()
    if date.fromisoformat(notice["end"]) < at.date():
        raise ValueError("expired")
    if notice["until"]:
        until = datetime.fromisoformat(notice["until"])
        if until.tzinfo is None or until <= at:
            raise ValueError("expired")
    start = notice["url"]
    if notice["source"] == HOUSE:
        if mcp_web.checked(start).hostname != mcp_web.HOUSE or urlsplit(start).fragment:
            raise ValueError("public event control")
    elif not re.fullmatch(r"https://freeticket\.co\.kr/deal/(?!ad-)[\w-]{1,400}/", unquote(start)):
        raise ValueError("public source")

    # Fresh, event-bound evidence takes priority over model selection. Never
    # reuse a directory object or a claimed match from the queued notice.
    hops, original, verified, provider = 0, "skip", "", "source"
    if notice["source"] == TICKET:
        try:
            original, verified = discovery.original(notice, TicketDetails())
        except mcp_web.NETWORK_ERRORS:
            original = "unavailable"
        if verified:
            verified = candidate_url(notice, verified)
            if not verified:
                original = "invalid"
    # Scoped surveys require a fresh publisher check as well as the directory.
    if not verified and original not in CONFLICTS and not (model_ready and official_forms.scope(notice)):
        try:
            match = entry_directory.Directory().find(notice)
            if match:
                verified = candidate_url(notice, match["url"])
                if verified:
                    original = provider = "directory"
        except ERRORS:
            # A missing public index does not authorize any new navigation.
            pass
    if model_ready and not verified and original not in CONFLICTS:
        client = mcp_server.BoundClient(notice, config)
        result = analyze(notice, config, True, timeout=timeout, web_client=client)
        result.pop("model_seconds", None)
        return result

    # Do not send a keyword search or follow an arbitrary landing page when
    # Ollama is unavailable. Stop on a login or any non-form destination.
    if not verified and notice["source"] == HOUSE:
        try:
            verified, hops, _ = mcp_web.walk(notice, start, mcp_web.Reader(), source_only=True)
            original = "web" if verified else "intermediate"
        except mcp_web.NETWORK_ERRORS:
            original = "unavailable"
    status = "links_only" if model_ready else "offline"
    return dict(checked=now().isoformat(timespec="seconds"), status=status, labels=[],
                original=original, verified=verified, search="skip", links=[], selected=0,
                directory=None, keywords=[], candidateKey="",
                web=dict(state="verified" if verified else "review" if model_ready else "offline",
                         hops=hops, provider=provider, calls=0, blocked=False))


def analyze(event, config, model_ready, timeout=50, *, details=None, directory=None, fast=False, batch=None,
            web_path=None, web_client=None):
    creds, trusted, config_state = config
    candidates, search_state, selected = [], "skip", 0
    source_state, verified, terms, keywords = "skip", "", [], []
    match = None
    previous = event.get("analysis", {})
    web, tool_seconds, calls = None, 0, 0
    if web_path or web_client is not None:
        def timed(fn, *args):
            nonlocal tool_seconds, calls
            started = time.monotonic()
            calls += 1
            try:
                return fn(*args)
            finally:
                tool_seconds += time.monotonic() - started

        try:
            with (nullcontext(web_client) if web_client is not None else mcp_agent.Client(web_path)) as client:
                web, candidates, verified = mcp_agent.discover(
                    client, dict(event, title=subject(event)), {**OFFICIAL, **trusted}, trusted_match, timed)
        except (mcp_agent.ModelTimeout, mcp_agent.ModelError) as exc:
            reason = "model_timeout" if isinstance(exc, mcp_agent.ModelTimeout) else "model_error"
            web = dict(provider=web_provider(config_state), state="error", hops=0, reason=reason)
        except ERRORS:
            web = dict(provider=web_provider(config_state), state="error", hops=0)
        web["calls"] = calls
        source_state = "web" if web.get("state") == "verified" else "found" if verified else web.get("original", "web")
        if source_state not in CONFLICTS and not verified:
            source_state = "web"
        search_state = ("skip" if verified else "found" if candidates else
                        "error" if web.get("blocked") or web["state"] in ("error", "restricted") else "empty")
        if not candidates:
            # Preserve review links on a transient failure only. An old selection
            # or candidate digest must never attach to newly checked evidence.
            retained = previous.get("links", []) if search_state == "error" else []
            return dict(checked=now().isoformat(timespec="seconds"), web=web,
                        original=source_state, verified=verified, directory=None,
                        status=previous.get("status", "links_only"), labels=previous.get("labels", []),
                        links=retained, selected=0, keywords=[], candidateKey="",
                        search=search_state, model_seconds=tool_seconds)
    elif event.get("directKind") in ("directory", "saved", "web"):
        # Only the conditions are being reanalyzed. Keep the matching public evidence
        # for the default link, never the user's override.
        if previous.get("verified"):
            source_state = previous.get("original", "skip")
            verified = previous["verified"]
            match = previous.get("directory")
            web = previous.get("web")
    elif event["source"] in LINK_SOURCES and (not event.get("directUrl")
                                              or event.get("directKind") in ("agent", "detail")):
        if event["source"] == TICKET:
            source_state, verified = discovery.original(event, details or TicketDetails())
            if verified and not candidate_url(event, verified):
                source_state, verified = "invalid", ""
        if (not verified and source_state not in CONFLICTS and directory
                and (event["source"] == HOUSE or event.get("until"))):
            try:
                match = directory.find(event)
                if match:
                    source_state, verified = "directory", match["url"]
            except ERRORS:
                source_state = "unavailable"
        if not verified:
            terms = discovery.options(event)
            search_state = config_state
        if not verified and creds:
            try:
                candidates = search(event, creds, trusted, batch)
                search_state = "found" if candidates else "empty"
            except ERRORS:
                search_state = "error"
    cues = ai.source_steps(event["steps"])
    labels, status, model_seconds = [], "offline", None
    # attach() only restores results matching this notice's fingerprint. Never
    # reuse a selected number if a fresh search changed order, evidence or trust.
    prior_ok = previous.get("status") in ("matched", "review")
    candidate_key = ""
    if candidates:
        inputs = [fingerprint(event), source_state, candidates, terms]
        candidate_key = sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()
    if fast and not candidates:
        # With no choices the model can only return candidate 0. Keep earlier
        # classification, or leave the notice pending for a full analysis.
        status = "links_only"
        if prior_ok:
            status, labels = previous["status"], previous["labels"]
            keywords = previous.get("keywords", [])
    elif fast and prior_ok and previous.get("candidateKey") == candidate_key:
        selected, labels = previous["selected"], previous["labels"]
        status, keywords = previous["status"], previous.get("keywords", [])
    elif model_ready:
        model_start = time.monotonic()
        try:
            selected, labels, keywords = ai.assess(dict(event, title=subject(event)), candidates, timeout=timeout, terms=terms)
            status = "matched" if cues == labels and cues and "기타" not in labels else "review"
        except ERRORS as exc:
            status = "error"
            if web is not None:
                web["reason"] = "model_timeout" if isinstance(exc, TimeoutError) else "model_error"
        finally:
            model_seconds = time.monotonic() - model_start
    matches = [i for i, c in enumerate(candidates, 1) if c["trusted"]]
    if selected and matches == [selected] and status == "matched" and source_state not in CONFLICTS:
        verified = candidates[selected-1]["url"]
    # Save the digest, never the candidate descriptions, credentials or model text.
    links = [dict(title=c["title"], url=c["url"]) for c in candidates]
    if web is not None and (web_path or web_client is not None):
        model_seconds = (model_seconds or 0) + tool_seconds
        web.update(calls=calls+1, state="verified" if verified else "review")
    return dict(checked=now().isoformat(timespec="seconds"), status=status, labels=labels,
                **({"web": web} if web else {}),
                search=search_state, links=links, selected=selected, verified=verified,
                original=source_state, directory=match, keywords=keywords if not verified else [],
                candidateKey=candidate_key, model_seconds=model_seconds)


def status(db, connection=None):
    with (nullcontext(connection) if connection is not None else db.connect()) as conn:
        state = dict(conn.execute("SELECT * FROM agent_state WHERE id=1").fetchone())
    at = now()
    state["running"] = bool(state.pop("token")) and state["lease"] > at.isoformat()
    state.pop("lease")
    processed = state.pop("processed_seconds")
    model = state.pop("model_seconds")
    item_started = state.pop("item_started")
    if state["mode"] in LINK_MODES:
        average = processed / state["done"] if state["done"] else None
        remaining = elapsed = None
        if state["running"] or state["finished"]:
            end = at if state["running"] else datetime.fromisoformat(state["finished"])
            elapsed = max(0, (end - datetime.fromisoformat(state["started"])).total_seconds())
        if state["running"] and not state["stopping"] and average is not None:
            # A slow current item cannot use up the time reserved for later items.
            spent = max(0, (at - datetime.fromisoformat(item_started)).total_seconds()) if item_started else 0
            remaining = max(0, average * (state["total"] - state["done"]) - min(average, spent))
        state.update(averageSeconds=average, remainingSeconds=remaining, elapsedSeconds=elapsed,
                     modelAverageSeconds=model / state["done"] if state["done"] else None)
    state.update(enabled=bool(state["enabled"]), naver=settings(db)[2], limit=LIMIT, model=llm.classifier())
    state["webProvider"] = web_provider(state["naver"])
    return state


def control(db, fields):
    with db.connect() as conn:
        if fields.get("action") == "stop":
            conn.execute("UPDATE agent_state SET stopping=1,revision=revision+1 WHERE token<>''")
        elif fields.get("action") == "auto" and type(fields.get("enabled")) is bool:
            conn.execute("UPDATE agent_state SET enabled=?,revision=revision+1", (fields["enabled"],))
        else:
            raise ValueError("에이전트 설정을 확인하세요.")


def needs_analysis(event):
    return not event.get("analysis") or event["analysis"]["status"] == "links_only"


def still_eligible(rows, event, mode):
    """Recheck immediately before lookup and again when committing the result."""
    return (bool(rows) and eligible(rows[0]) and fingerprint(rows[0]) == fingerprint(event)
            and link_fingerprint(rows[0]) == link_fingerprint(event)
            and (mode not in LINK_MODES or bool(rows[0].get("lookup"))))


def worklist(db, key, config, model_ready, mode=''):
    events = [e for e in db.events() if eligible(e)]
    if key:
        matches = [e for e in events if e["id"] == key]
        if not matches:
            raise ValueError("진행 중인 미응모 공지를 선택하세요.")
        return matches
    def priority(e):
        result = e.get("analysis")
        if needs_analysis(e):
            return 0
        if e.get("lookup") and "original" not in result:
            return 1
        if e.get("lookup") and result.get("original") == "unavailable" and result["checked"][:10] < now().date().isoformat():
            return 3
        if config[0] and result["search"] in ("missing", "invalid", "error"):
            return 1
        if model_ready and result["status"] in ("offline", "error"):
            return 2
        if result["search"] in ("empty", "found") and not e.get("directUrl") and config[0]:
            if result["checked"][:10] < now().date().isoformat():
                return 3
        return 4
    if mode == "all":
        todo = events
    elif mode == "pending":
        todo = [e for e in events if needs_analysis(e)]
    elif mode in LINK_MODES:
        todo = [e for e in events if e.get("lookup")]
    else:
        todo = [e for e in events if priority(e) < 4]
    todo.sort(key=lambda e: (priority(e), not e["saved"], not bool(e.get("lookup")),
                             e["end"], e["source"] != TICKET, not e["sns"],
                             e.get("analysis", {}).get("checked", ""), e["id"]))
    return todo if mode else todo[:LIMIT]


def run(db, key="", *, scheduled=False, background=False, budget=180, mode=""):
    """SQLite lease shared by the web server and Task Scheduler, without locking HTTP calls."""
    if not isinstance(key, str) or (mode != "" and (mode not in BULK or (key and mode != "web") or scheduled)):
        raise ValueError("분석 대상과 실행 방법을 확인하세요.")
    if key:
        rows = db.events(key)
        if not rows or not eligible(rows[0]):
            raise ValueError("진행 중인 미응모 공지를 선택하세요.")
        if mode == "web" and not rows[0].get("lookup"):
            raise ValueError("아직 응모 주소가 없는 공지를 선택하세요.")
    start = now()
    token = uuid.uuid4().hex
    with db.connect() as conn:
        acquired = conn.execute("""UPDATE agent_state SET token=?,lease=?,started=?,finished='',stopping=0,
            mode=?,processed_seconds=0,model_seconds=0,item_started='',total=0,done=0,current='',message='',revision=revision+1
            WHERE id=1 AND lease<=? AND (enabled=1 OR ?=0)""",
            (token, (start+timedelta(seconds=max(90,budget+90))).isoformat(),
             start.isoformat(timespec="milliseconds"), mode, start.isoformat(), int(scheduled))).rowcount
    if not acquired:
        if scheduled:
            return False
        raise ValueError("이미 진행 중인 분석이 있습니다.")

    def worker():
        message = "분석할 새 공지가 없습니다."
        deadline = None if mode else time.monotonic() + budget
        skipped = errors = calls = 0
        fast = mode == "links"
        try:
            config = settings(db)
            batch = batch_search(config[0]) if mode in ("links", "links_full") and config[0] else None
            # Without a search provider, fast mode only reads public source links.
            online = (not fast or batch is not None) and rag.ready()
            if mode == "web" and not online:
                message = f"Ollama 연결 대기 · {llm.classifier()}을 확인하세요."
                return
            todo = worklist(db, key, config, online, mode)
            details = TicketDetails()
            directory = entry_directory.Directory()
            with db.connect() as conn:
                conn.execute("UPDATE agent_state SET total=?,revision=revision+1 WHERE token=?", (len(todo), token))
            for event in todo:
                if deadline is not None and time.monotonic()+3 >= deadline:
                    message = "남은 공지는 다음 실행에서 처리합니다."
                    break
                # Renew a short lease per item. A long manual run survives page reloads,
                # and a crashed server cannot lock out the next scheduled task for hours.
                with db.connect() as conn:
                    at = now()
                    started = time.monotonic()
                    lease = (at+timedelta(seconds=270)).isoformat()
                    if not conn.execute("""UPDATE agent_state SET current=?,lease=?,item_started=?,revision=revision+1
                        WHERE token=? AND stopping=0""", (event["host"][:56], lease, at.isoformat(), token)).rowcount:
                        message = "사용자가 분석을 중지했습니다."
                        break
                current = db.events(event["id"])
                if not still_eligible(current, event, mode):
                    skipped += 1
                    with db.connect() as conn:
                        conn.execute("""UPDATE agent_state SET total=total-1,current='',item_started='',
                            revision=revision+1 WHERE token=?""", (token,))
                    continue
                event = current[0]
                timeout = 50 if deadline is None else min(50, max(2, int(deadline-time.monotonic())))
                result = analyze(event, config, online, timeout, details=details, directory=directory,
                                 fast=fast, batch=batch, **({"web_path": db.path} if mode == "web" else {}))
                # Timing belongs to this batch, never to a saved event or its next analysis.
                model_seconds = result.pop("model_seconds")
                with db.connect() as conn:
                    conn.execute("BEGIN IMMEDIATE")
                    if not conn.execute("SELECT 1 FROM agent_state WHERE token=? AND stopping=0", (token,)).fetchone():
                        message = "사용자가 분석을 중지했습니다."
                        break
                    rows = db.events(event["id"], connection=conn)
                    if not still_eligible(rows, event, mode):
                        skipped += 1
                        conn.execute("""UPDATE agent_state SET total=total-1,current='',item_started='',
                            revision=revision+1 WHERE token=?""", (token,))
                        continue
                    if event["source"] in LINK_SOURCES:
                        result["sourceKey"] = link_fingerprint(event)
                    conn.execute("INSERT OR REPLACE INTO agent_results VALUES(?,?,?)",
                                 (event["id"], fingerprint(event), json.dumps(result, ensure_ascii=False)))
                    conn.execute("""UPDATE agent_state SET done=done+1,current='',item_started='',
                        processed_seconds=processed_seconds+?,model_seconds=model_seconds+?,
                        revision=revision+1 WHERE token=?""", (time.monotonic() - started, model_seconds or 0, token))
                if mode == "web":
                    web = result["web"]
                    calls += web["calls"]
                    message = "MCP 웹 탐색 완료"
                    if web.get("blocked"):
                        message = "검색 제한 또는 연결 오류 · 검색 키와 한도를 확인하세요."
                        break
                    if web["state"] == "error" or result["status"] == "error":
                        message = "MCP 연결 또는 Ollama 도구 호출 실패"
                        break
                    continue
                calls += model_seconds is not None
                if fast:
                    message = "링크 확인 완료"
                else:
                    message = "분석 완료" if online else "Ollama 연결 대기 · 원문 단서만 정리했습니다."
                if result["search"] == "error":
                    config = (None, {}, "error")
                if config[2] == "error":
                    message = "네이버 검색에 실패했습니다. 키와 사용 한도를 확인하세요."
                if result["status"] == "error":
                    errors += 1
                    if not mode:
                        message = "모델 응답을 확인하지 못했습니다. 다시 분석할 수 있습니다."
                        break
                    if not rag.ready():
                        online = False
            if mode in LINK_MODES:
                message += f" · Ollama {calls}회"
            if errors and mode:
                message += f" · 모델 오류 {errors}건"
            if skipped:
                message += f" · 변경 또는 마감 {skipped}건 제외"
        except Exception:
            message = "분석을 끝내지 못했습니다. 수집과 응모 기록은 유지됩니다."
            if not background:
                raise
        finally:
            with db.connect() as conn:
                conn.execute("""UPDATE agent_state SET token='',lease='',current='',item_started='',stopping=0,
                    finished=?,message=?,revision=revision+1 WHERE token=?""",
                    (now().isoformat(timespec="milliseconds"), message, token))
    if background:
        threading.Thread(target=worker, daemon=True, name="lucky-agent").start()
    else:
        worker()
    return True
