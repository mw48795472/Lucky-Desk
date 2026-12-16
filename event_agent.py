"""Bounded, read-only analysis for Lucky Desk. No submission tools or navigation."""
from datetime import timedelta
from hashlib import sha256
from http.client import HTTPException
import json
import os
import re
import threading
import time
from urllib.parse import urlsplit
import uuid

import agent_tools as ai
import destinations
from collect import SOURCES, TICKET, TicketDetails, now
import discovery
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
    return sha256(json.dumps([1, ai.MODEL, fields]).encode()).hexdigest()


def eligible(event):
    return (event["source"] in SOURCES and not event["closed"] and event["state"] == "open"
            and bool(event.get("end")))


def attach(event, row):
    if not eligible(event):
        if (event["source"] == TICKET and event["state"] == "open"
                and not event["closed"] and not event.get("directUrl")):
            event["lookup"] = discovery.lookup(event)
        return
    event["cues"] = ai.source_steps(event["steps"])
    if row["analysis"] and row["fingerprint"] == fingerprint(event):
        event["analysis"] = json.loads(row["analysis"])
    if event["source"] != TICKET or event.get("directUrl"):
        return
    result = event.get("analysis", {})
    if result.get("verified"):
        kind = "detail" if result.get("original") == "found" else "agent"
        event.update(directUrl=result["verified"], directKind=kind)
    else:
        event["lookup"] = discovery.lookup(event)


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
    # Pin the organizer to an explicit account/domain prefix, never to a display name.
    if not any(url.startswith(p) and len(url) > len(p) for p in trusted.get(event["host"], [])):
        return False
    host = urlsplit(url).hostname
    expected = {"인스타그램": "instagram.com", "페이스북": "facebook.com", "블로그": "blog.naver.com",
                "유튜브": "youtube.com", "스레드": "threads.com", "X": "x.com"}
    platform = event["platform"]
    if platform in expected:
        domain = expected[platform]
        if host != domain and not host.endswith("." + domain):
            return False
    elif platform not in ("웹사이트", "SNS"):
        return False
    title = rag.compact(event["title"])
    winners = event["winners"]
    y, m, d = map(int, event["end"].split("-"))
    deadline = rf"(?<!\d){y}[./년 -]+\s*0?{m}[./월 -]+\s*0?{d}(?!\d)"
    return bool(len(title) >= 5 and title in rag.compact(text) and winners and
                re.search(rf"(?<!\d){winners}\s*명", text.replace(",", "")) and
                re.search(rf"(?:마감|까지|~|∼|종료)\s*[:：]?\s*{deadline}|{deadline}일?\s*(?:까지|마감|종료)", text)
                and not re.search(r"당첨자\s*발표\s*(?:명단|결과)|모집\s*종료|당첨자\s*명단", text))


def search(event, creds, trusted):
    query = " ".join([ai.clean(event["host"], 56), ai.clean(event["title"], 70), "이벤트"])
    if event["platform"] in ("인스타그램", "페이스북", "유튜브", "스레드", "X"):
        query += " " + event["platform"]
    hits = {}
    for kind in ("webkr", "blog"):
        for item in ai.naver_items(query, *creds, kind):
            try:
                url = destinations.normalize(item.get("link"))
            except ValueError:
                continue
            parts = urlsplit(url)
            if (not parts.path.strip("/") or re.search(r"(?i)/(?:redirect|out|go|l\.php)(?:/|$)", parts.path)
                    or parts.hostname in ("www.eventhouse.kr", "www.suto.co.kr")
                    or url in hits):
                continue
            title, desc = ai.clean(item.get("title", ""), 120), ai.clean(item.get("description", ""), 180)
            text = title + " " + desc
            verified = trusted_match(event, url, text, trusted)
            if not verified and rag.compact(event["host"]) not in rag.compact(text + str(item.get("bloggername", ""))):
                continue
            hits[url] = dict(url=url, title=title or parts.hostname, description=desc,
                             platform=parts.hostname, trusted=verified)
    return sorted(hits.values(), key=lambda x: not x["trusted"])[:5]


def analyze(event, config, model_ready, timeout=50, *, details=None):
    creds, trusted, config_state = config
    candidates, search_state, selected = [], "skip", 0
    source_state, verified, terms, keywords = "skip", "", [], []
    if event["source"] == TICKET and (not event.get("directUrl") or event.get("directKind") in ("agent", "detail")):
        source_state, verified = discovery.original(event, details or TicketDetails())
        if not verified:
            terms = discovery.options(event)
            search_state = config_state
        if not verified and creds:
            try:
                candidates = search(event, creds, trusted)
                search_state = "found" if candidates else "empty"
            except ERRORS:
                search_state = "error"
    cues = ai.source_steps(event["steps"])
    labels, status = [], "offline"
    if model_ready:
        try:
            selected, labels, keywords = ai.assess(event, candidates, timeout=timeout, terms=terms)
            status = "matched" if cues == labels and cues and "기타" not in labels else "review"
        except ERRORS:
            status = "error"
    matches = [i for i, c in enumerate(candidates, 1) if c["trusted"]]
    if selected and matches == [selected] and status == "matched" and source_state not in ("multiple", "mismatch", "invalid"):
        verified = candidates[selected-1]["url"]
    # Keep only the candidate title, URL and decision. No body, credentials or model text.
    links = [dict(title=c["title"], url=c["url"]) for c in candidates]
    return dict(checked=now().isoformat(timespec="seconds"), status=status, labels=labels,
                search=search_state, links=links, selected=selected, verified=verified,
                original=source_state, keywords=keywords if not verified else [])


def status(db):
    with db.connect() as conn:
        state = dict(conn.execute("SELECT * FROM agent_state WHERE id=1").fetchone())
    state["running"] = bool(state.pop("token")) and state["lease"] > now().isoformat()
    state.pop("lease")
    state.update(enabled=bool(state["enabled"]), naver=settings(db)[2], limit=LIMIT, model=ai.MODEL)
    return state


def control(db, fields):
    with db.connect() as conn:
        if fields.get("action") == "stop":
            conn.execute("UPDATE agent_state SET stopping=1,revision=revision+1 WHERE token<>''")
        elif fields.get("action") == "auto" and type(fields.get("enabled")) is bool:
            conn.execute("UPDATE agent_state SET enabled=?,revision=revision+1", (fields["enabled"],))
        else:
            raise ValueError("에이전트 설정을 확인하세요.")


def worklist(db, key, config, model_ready):
    events = [e for e in db.events() if eligible(e)]
    if key:
        matches = [e for e in events if e["id"] == key]
        if not matches:
            raise ValueError("진행 중인 미응모 공지를 선택하세요.")
        return matches
    def priority(e):
        result = e.get("analysis")
        if not result:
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
    todo = [e for e in events if priority(e) < 4]
    todo.sort(key=lambda e: (priority(e), not e["saved"], e["source"] != TICKET,
                             e["end"], not e["sns"], e.get("analysis", {}).get("checked", ""), e["id"]))
    return todo[:LIMIT]


def run(db, key="", *, scheduled=False, background=False, budget=180):
    """SQLite lease shared by the web server and Task Scheduler, without locking HTTP calls."""
    if not isinstance(key, str):
        raise ValueError("잘못된 공지입니다.")
    if key and not any(e["id"] == key and eligible(e) for e in db.events()):
        raise ValueError("진행 중인 미응모 공지를 선택하세요.")
    start = now()
    token = uuid.uuid4().hex
    with db.connect() as conn:
        acquired = conn.execute("""UPDATE agent_state SET token=?,lease=?,started=?,stopping=0,
            total=0,done=0,current='',message='',revision=revision+1
            WHERE id=1 AND lease<=? AND (enabled=1 OR ?=0)""",
            (token, (start+timedelta(seconds=max(90,budget+90))).isoformat(),
             start.isoformat(timespec="seconds"), start.isoformat(), int(scheduled))).rowcount
    if not acquired:
        if scheduled:
            return False
        raise ValueError("이미 진행 중인 분석이 있습니다.")

    def worker():
        message = "분석할 새 공지가 없습니다."
        deadline = time.monotonic() + budget
        try:
            config, online = settings(db), rag.ready()
            todo = worklist(db, key, config, online)
            details = TicketDetails()
            with db.connect() as conn:
                conn.execute("UPDATE agent_state SET total=? WHERE token=?", (len(todo), token))
            for event in todo:
                if time.monotonic()+3 >= deadline:
                    message = "남은 공지는 다음 실행에서 처리합니다."
                    break
                with db.connect() as conn:
                    if not conn.execute("""UPDATE agent_state SET current=?,revision=revision+1
                        WHERE token=? AND stopping=0""", (event["host"][:56], token)).rowcount:
                        message = "사용자가 분석을 중지했습니다."
                        break
                result = analyze(event, config, online, min(50, max(2, int(deadline-time.monotonic()))),
                                 details=details)
                with db.connect() as conn:
                    conn.execute("BEGIN IMMEDIATE")
                    if not conn.execute("SELECT 1 FROM agent_state WHERE token=? AND stopping=0", (token,)).fetchone():
                        message = "사용자가 분석을 중지했습니다."
                        break
                    row = conn.execute("SELECT info,state FROM events WHERE id=?", (event["id"],)).fetchone()
                    if not row or row["state"] != "open" or fingerprint(json.loads(row["info"])) != fingerprint(event):
                        continue
                    conn.execute("INSERT OR REPLACE INTO agent_results VALUES(?,?,?)",
                                 (event["id"], fingerprint(event), json.dumps(result, ensure_ascii=False)))
                    conn.execute("UPDATE agent_state SET done=done+1,revision=revision+1 WHERE token=?", (token,))
                message = "분석 완료" if online else "Ollama 연결 대기 · 원문 단서만 정리했습니다."
                if result["search"] == "error":
                    config = (None, {}, "error")
                if config[2] == "error":
                    message = "네이버 검색에 실패했습니다. 키와 사용 한도를 확인하세요."
                if result["status"] == "error":
                    message = "모델 응답을 확인하지 못했습니다. 다시 분석할 수 있습니다."
                    break
        except Exception:
            message = "분석을 끝내지 못했습니다. 수집과 응모 기록은 유지됩니다."
            if not background:
                raise
        finally:
            with db.connect() as conn:
                conn.execute("""UPDATE agent_state SET token='',lease='',current='',stopping=0,
                    finished=?,message=?,revision=revision+1 WHERE token=?""",
                    (now().isoformat(timespec="seconds"), message, token))
    if background:
        threading.Thread(target=worker, daemon=True, name="lucky-agent").start()
    else:
        worker()
    return True
