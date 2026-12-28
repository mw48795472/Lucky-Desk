"""Persistent event metadata and independent personal records."""
from contextlib import contextmanager, nullcontext
from datetime import datetime, date, timedelta
from hashlib import sha256
from http.client import HTTPException
import json
from pathlib import Path
import re
import sqlite3
import threading
import uuid
from urllib.parse import urlsplit
import social
import destinations
import entry_directory
import post_search
import event_agent
import sns_discovery
import insta_notice
import hashtags

from collect import FORM_FEED, HOUSE, MANUAL, METHODS, SOURCES, TICKET, Listings, download, now, public_link

STATES = ("open", "entered", "won", "lost")
# Subscribed SNS accounts read per scheduled run, the longest unread first.
SOCIAL_PER_RUN = 10
DEFAULT_DB = Path(__file__).resolve().parent / "runtime" / "desk.sqlite3"


def encode(obj):
    return json.dumps(obj, ensure_ascii=False)


def manual(fields):
    def field(key, size=200):
        value = fields.get(key, "")
        if not isinstance(value, str) or len(value) > size:
            raise ValueError("입력 항목의 형식이나 길이를 확인하세요.")
        return value.strip()

    title, url = field("title"), field("url", 2048)
    if not title or (url and not public_link(url)):
        raise ValueError("이름과 링크를 확인하세요. 링크는 http 또는 https로 시작해야 합니다.")
    end, announcement = field("end"), field("announcement")
    for d in [end, announcement]:
        if d:
            try:
                date.fromisoformat(d)
            except ValueError:
                raise ValueError("날짜를 확인하세요.") from None
    winners = str(fields.get("winners") or 0)
    if not winners.isdecimal() or len(winners) > 8 or field("method") not in METHODS:
        raise ValueError("당첨 인원과 참여 방식을 확인하세요.")
    return dict(source=MANUAL, title=title, host=field("host") or urlsplit(url).hostname or MANUAL,
                url=url, prize=field("prize", 500) or title, steps=field("steps", 12000),
                method=field("method"), details="", platform=field("platform") or MANUAL,
                sns=fields.get("sns") is True, winners=int(winners),
                end=end, until="", announcement=announcement, result=announcement)


def expired(obj, at):
    if obj["until"]:
        return at >= datetime.fromisoformat(obj["until"])
    return bool(obj["end"] and obj["end"] < at.date().isoformat())


def enrich(row, at):
    obj = json.loads(row["info"])
    if row["applicants"] is not None:
        obj.update(applicants=row["applicants"], drawWinners=row["draw_winners"])
    elif (obj.get("method") == "댓글" and type(obj.get("comments")) is int
          and type(obj.get("winners")) is int and 0 < obj["winners"] <= obj["comments"]):
        # A comment event: one comment is roughly one entry. Typed counts replace it.
        obj.update(applicants=obj["comments"], drawWinners=obj["winners"], applicantsEstimate="댓글 수")
    obj.update(id=row["id"], saved=bool(row["saved"]), state=row["state"], memo=row["memo"],
               created=row["created"], applied=row["applied"],
               alert=row["alert"], unread=bool(row["unread"]))
    obj["days"] = (date.fromisoformat(obj["end"]) - at.date()).days if obj["end"] else None
    obj["closed"] = expired(obj, at)
    destinations.attach(obj, row["destination"])
    event_agent.attach(obj, row)
    # A shared key is only a warning, never a reason to merge separate entries.
    host = re.sub(r"\s|광역시|특별시|청$", "", obj["host"])
    obj["group"] = obj["id"]
    if obj["end"] and obj["winners"] and obj["source"] != MANUAL:
        obj["group"] = "|".join([host, obj["end"], str(obj["winners"]), obj["platform"]])
    return obj


def posts_of(events):
    return {key for e in events for key in insta_notice.post_keys(e)}


def link_posts(events):
    """Events that point at the same Instagram post share one group, a listing's first."""
    owner, linked = {}, set()
    for e in sorted(events, key=lambda e: (e.get("sns") is True, e.get("created") or "")):
        keys = insta_notice.post_keys(e)
        group = next((owner[k] for k in keys if k in owner), None)
        if group is not None and group != e["group"]:
            e["group"] = group
            linked.add(group)
        for k in keys:
            owner.setdefault(k, e["group"])
    for e in events:
        if e["group"] in linked:
            e["samePost"] = True
    return events


class Desk:
    def __init__(self, path=DEFAULT_DB):
        self.path = path
        self.lock = threading.Lock()
        self.social_feeds = {}
        self.social_error = ""
        self.hashtags = None  # hashtags.configured(...): on or off, tags and the token it borrows
        self.hashtag_state = Path(path).parent / "hashtags.json"
        self.instagram = False  # An Instagram token is there: a Facebook Login connection or a feed's.
        if path == DEFAULT_DB:
            self.load_social()
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS events(
                id TEXT PRIMARY KEY, info TEXT NOT NULL, created TEXT NOT NULL,
                saved INTEGER DEFAULT 0, state TEXT DEFAULT 'open', memo TEXT DEFAULT '', applied TEXT DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS feeds(
                source TEXT PRIMARY KEY, fetched TEXT DEFAULT '', size INTEGER DEFAULT 0,
                error TEXT DEFAULT '', attempted TEXT DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS alerts(
                seq INTEGER PRIMARY KEY, event_id TEXT UNIQUE NOT NULL, unread INTEGER NOT NULL DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS collector(
                id INTEGER PRIMARY KEY CHECK(id=1), scheduled TEXT DEFAULT '', lease TEXT DEFAULT '',
                completed TEXT DEFAULT '', added INTEGER DEFAULT 0
            );
            INSERT OR IGNORE INTO collector(id) VALUES(1);
            CREATE TABLE IF NOT EXISTS watchlist(term TEXT PRIMARY KEY);
            CREATE TABLE IF NOT EXISTS entry_links(
                event_id TEXT PRIMARY KEY, deadline TEXT NOT NULL, url TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS draw_counts(
                event_id TEXT PRIMARY KEY, deadline TEXT NOT NULL, listed INTEGER NOT NULL,
                draw_winners INTEGER NOT NULL, applicants INTEGER NOT NULL,
                CHECK(draw_winners > 0 AND applicants >= draw_winners)
            );
            """)
            db.executescript(event_agent.SCHEMA)
            db.execute("BEGIN IMMEDIATE")
            columns = {row["name"] for row in db.execute("PRAGMA table_info(feeds)")}
            for name in ("pages", "updated"):
                if name not in columns:
                    db.execute(f"ALTER TABLE feeds ADD COLUMN {name} INTEGER DEFAULT 0")
            columns = {row["name"] for row in db.execute("PRAGMA table_info(agent_state)")}
            for name, spec in (("mode", "TEXT DEFAULT ''"), ("item_started", "TEXT DEFAULT ''"),
                               ("processed_seconds", "REAL DEFAULT 0"), ("model_seconds", "REAL DEFAULT 0")):
                if name not in columns:
                    db.execute(f"ALTER TABLE agent_state ADD COLUMN {name} {spec}")

    def load_social(self, path=None):
        """Feeds, hashtag settings and the Instagram connection, from runtime/social.json."""
        try:
            config = social.settings(path)
            self.social_feeds = social.configured_feeds(config)
            self.hashtags = hashtags.configured(config)
            self.instagram = social.instagram_base(config) is not None
            self.social_error = ""
        except ValueError as error:
            self.social_error = str(error)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def events(self, key=None, connection=None):
        at = now()
        return link_posts([enrich(row, at) for row in self._event_rows(key, connection)])

    def _event_rows(self, key=None, connection=None):
        with (nullcontext(connection) if connection is not None else self.connect()) as db:
            return db.execute("""
                SELECT events.*, alerts.seq AS alert, alerts.unread, links.url AS destination,
                       draws.applicants, draws.draw_winners, a.payload AS analysis, a.fingerprint FROM events
                LEFT JOIN draw_counts draws ON events.id=draws.event_id
                    AND draws.deadline=json_extract(events.info,'$.end')
                    AND draws.listed=json_extract(events.info,'$.winners')
                LEFT JOIN agent_results a ON events.id=a.event_id
                LEFT JOIN entry_links links ON links.event_id=events.id
                    AND links.deadline=json_extract(events.info,'$.end')
                LEFT JOIN alerts ON alerts.event_id=events.id """ +
                ("WHERE events.id=? " if key is not None else "") + "ORDER BY events.rowid DESC",
                (key,) if key is not None else ()).fetchall()

    def dashboard(self):
        # A fast batch can finish between reads. Capture the results and both
        # revisions together, then release the read lock before formatting rows.
        with self.connect() as conn:
            conn.execute("BEGIN")
            status = self.status(connection=conn)
            agent = event_agent.status(self, connection=conn)
            rows = self._event_rows(connection=conn)
        at = now()
        return dict(status=status, agent=agent, events=link_posts([enrich(row, at) for row in rows]))

    def save_draw(self, fields):
        """Keep the user's draw assumptions separate from the published listing."""
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            key = fields.get("id")
            row = db.execute("SELECT info FROM events WHERE id=?", (key,)).fetchone()
            if not row:
                raise ValueError("이벤트를 찾지 못했습니다.")
            event = json.loads(row["info"])
            if event["end"] != fields.get("end") or event["winners"] != fields.get("listed"):
                raise ValueError("공지 정보가 바뀌었습니다. 새로고침 후 다시 확인하세요.")
            if fields.get("clear") is True:
                db.execute("DELETE FROM draw_counts WHERE event_id=?", (key,))
                return
            winners, applicants = fields.get("drawWinners"), fields.get("applicants")
            if (type(winners) is not int or type(applicants) is not int or
                    not 1 <= winners <= applicants <= 999999999):
                raise ValueError("당첨 인원과 전체 응모자 수를 확인하세요.")
            db.execute("INSERT OR REPLACE INTO draw_counts VALUES(?,?,?,?,?)",
                       (key, event["end"], event["winners"], winners, applicants))

    def set_destination(self, fields):
        key = fields.get("id")
        value = fields.get("url")
        if not isinstance(key, str) or not isinstance(value, str):
            raise ValueError("이벤트와 링크를 확인하세요.")
        url = destinations.normalize(value.strip()) if value != "" else ""
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT info FROM events WHERE id=?", (key,)).fetchone()
            event = json.loads(row["info"]) if row else {}
            if (event.get("source") not in (TICKET, HOUSE, FORM_FEED) or event["end"] != fields.get("end")
                    or expired(event, now())):
                raise ValueError("진행 중인 공지와 마감일을 확인하세요.")
            if url:
                db.execute("INSERT OR REPLACE INTO entry_links VALUES(?,?,?)", (key, event["end"], url))
            else:
                db.execute("DELETE FROM entry_links WHERE event_id=?", (key,))

    def status(self, connection=None):
        with (nullcontext(connection) if connection is not None else self.connect()) as db:
            return dict(db.execute("""SELECT scheduled,completed,added,
                (SELECT revision FROM agent_state WHERE id=1) AS agentRevision,
                (SELECT count(*) FROM alerts WHERE unread=1) AS unread,
                (SELECT max(seq) FROM alerts) AS latest FROM collector""").fetchone())

    def read_alerts(self, through):
        if type(through) is not int or not 0 < through < 2**63:
            raise ValueError("알림 번호를 확인하세요.")
        with self.connect() as db:
            db.execute("UPDATE alerts SET unread=0 WHERE unread=1 AND seq<=?", (through,))

    def read_one(self, key):
        with self.connect() as db:
            db.execute("UPDATE alerts SET unread=0 WHERE event_id=?", (key,))

    def feeds(self):
        with self.connect() as db:
            stats = {r["source"]: dict(r) for r in db.execute("SELECT * FROM feeds")}
        urls = {**SOURCES, **{name: pair[0] for name, pair in self.social_feeds.items()}}
        # Search-based SNS discovery needs the same Naver Search API key as link discovery.
        if event_agent.settings(self)[2] == "ready":
            urls[sns_discovery.SNS_FEED] = sns_discovery.SEARCH_URL
        # Hashtag Search needs Meta App Review; it stays off until the user turns it on.
        if self.hashtags and self.hashtags["enabled"] and self.hashtags["base"]:
            urls[hashtags.HASHTAG_FEED] = hashtags.URL
        return [{**stats.get(k, {"source": k}), "url": u} for k, u in urls.items()]

    def watchlist(self):
        with self.connect() as db:
            return [r["term"] for r in db.execute("SELECT term FROM watchlist ORDER BY rowid")]

    def set_watchlist(self, terms):
        if (not isinstance(terms, list) or len(terms) > 20
                or any(not isinstance(t, str) or not 1 <= len(t.strip()) <= 50 for t in terms)):
            raise ValueError("관심 키워드는 한 개당 50자, 최대 20개까지 가능합니다.")
        with self.connect() as db:
            db.execute("DELETE FROM watchlist")
            db.executemany("INSERT OR IGNORE INTO watchlist VALUES(?)", [(t.strip(),) for t in terms])

    def update_feed(self, source, items):
        at = now()
        stamp = at.isoformat(timespec="seconds")
        added = updated = 0
        with self.connect() as db:
            for item in items:
                key = sha256((source + ":" + item["key"]).encode()).hexdigest()[:24]
                data = {k: v for k, v in item.items() if k != "key"}
                info = encode(data)
                insert = db.execute("INSERT OR IGNORE INTO events(id,info,created) VALUES (?,?,?)",
                                    (key, info, stamp))
                if not insert.rowcount:
                    changed = db.execute("UPDATE events SET info=? WHERE id=? AND info<>?",
                                         (info, key, info)).rowcount
                    # A rejected directory match can also be cached by an earlier AI run.
                    # Invalidate only that evidence, keeping the classification and personal records.
                    rejected = getattr(items, "rejected_links", {}).get(item["key"])
                    if rejected:
                        changed |= db.execute("""UPDATE agent_results SET payload=json_set(payload,
                            '$.verified', '', '$.directory', NULL, '$.original', 'mismatch')
                            WHERE event_id=? AND json_extract(payload, '$.directory.page')=?""",
                            (key, rejected)).rowcount
                    updated += changed
                elif not expired(data, at):
                    db.execute("INSERT INTO alerts(event_id) VALUES(?)", (key,))
                    added += 1
            db.execute("""INSERT OR REPLACE INTO feeds(source,fetched,size,error,attempted,pages,updated)
                          VALUES(?,?,?,?,?,?,?)""",
                       (source, stamp, len(items), getattr(items, "warning", ""), stamp,
                        getattr(items, "pages", 0), updated))
        return added

    @contextmanager
    def collecting(self):
        # The scheduled process and the web server use the same SQLite file.
        # Take a short lease without holding a write transaction over network I/O.
        if not self.lock.acquire(False):
            raise ValueError("이미 수집 중입니다. 잠시 후 다시 확인하세요.")
        try:
            at = now()
            lease = (at + timedelta(minutes=10)).isoformat()
            with self.connect() as db:
                if not db.execute("UPDATE collector SET lease=? WHERE lease<=?", (lease, at.isoformat())).rowcount:
                    raise ValueError("이미 수집 중입니다. 잠시 후 다시 확인하세요.")
            try:
                yield
            finally:
                with self.connect() as db:
                    db.execute("UPDATE collector SET lease='' WHERE lease=?", (lease,))
        finally:
            self.lock.release()

    def refresh(self, auto=False, scheduled=False):
        changes = {}
        failed = []
        with self.collecting():
            feeds = self.feeds()
            # Up to SOCIAL_PER_RUN subscribed accounts per run, in turns.
            turn = {f["source"] for f in sorted((f for f in feeds if f["source"] in self.social_feeds),
                                                key=lambda f: f.get("attempted") or "")[:SOCIAL_PER_RUN]}
            ask, saved = insta_notice.Asker(), None
            for feed in feeds:
                last = feed.get("attempted")
                if last and (now() - datetime.fromisoformat(last)).total_seconds() < (3600 if auto else 60):
                    continue
                source = feed["source"]
                social_feed = self.social_feeds.get(source)
                # A web refresh never triggers a paid or authenticated API request.
                if social_feed and (not scheduled or source not in turn or
                                    (last and (now() - datetime.fromisoformat(last)).total_seconds() < 3540)):
                    continue
                if source == hashtags.HASHTAG_FEED and (not scheduled or (
                        last and (now() - datetime.fromisoformat(last)).total_seconds() < hashtags.EVERY)):
                    continue
                if social_feed or source in (sns_discovery.SNS_FEED, hashtags.HASHTAG_FEED):
                    saved = self.events() if saved is None else saved
                try:
                    if source == FORM_FEED:
                        items = download(source, existing=self.events())
                    elif source == sns_discovery.SNS_FEED:
                        creds, _, state = event_agent.settings(self)
                        if state != "ready":
                            continue
                        items = sns_discovery.discover(creds, known=posts_of(e for e in saved if e["source"] != source))
                    elif social_feed:
                        # Posts a listing already names stay with that listing.
                        listed = posts_of(e for e in saved if e["source"] not in self.social_feeds
                                          and e["source"] not in (sns_discovery.SNS_FEED, hashtags.HASHTAG_FEED))
                        items = social.download_feed(source, social_feed[1], known=listed, ask=ask,
                                                     previous={e["url"]: e for e in saved if e["source"] == source})
                    elif source == hashtags.HASHTAG_FEED:
                        # Subscribed accounts and listings keep their own posts.
                        items = hashtags.collect(
                            self.hashtags, self.hashtag_state, ask=ask, notices=saved,
                            known=posts_of(e for e in saved if e["source"] != source),
                            previous={e["url"]: e for e in saved if e["source"] == source},
                            subscribed={pair[1]["account"] for pair in self.social_feeds.values()
                                        if pair[1]["provider"] == "instagram"})
                    else:
                        items = download(source)
                    if source in (TICKET, HOUSE) and isinstance(items, Listings) and items:
                        previous = {e["url"]: e for e in self.events() if e["source"] == source}
                        try:
                            entry_directory.fill(items, previous)
                        except (OSError, HTTPException, ValueError, KeyError, TypeError, AttributeError):
                            # The public listings are still useful if the optional link index is down.
                            note = "일부 응모 주소 대조에 실패했습니다. 다음 수집 때 다시 확인합니다."
                            items.warning = " ".join(filter(None, (items.warning, note)))
                        if not post_search.fill(items, previous, post_search.provider(event_agent.settings(self)[0])):
                            note = "주최사 게시물 검색에 실패했습니다. 검색 키와 한도를 확인하세요."
                            items.warning = " ".join(filter(None, (items.warning, note)))
                    changes[source] = self.update_feed(source, items)
                except (ValueError, OSError, SyntaxError, HTTPException) as e:
                    failed.append(source)
                    error = str(e) if isinstance(e, ValueError) else "연결에 실패했습니다. 잠시 후 다시 시도하세요."
                    with self.connect() as db:
                        db.execute("""INSERT INTO feeds(source,error,attempted) VALUES(?,?,?)
                            ON CONFLICT(source) DO UPDATE SET error=excluded.error, attempted=excluded.attempted""",
                                   (source, error, now().isoformat(timespec="seconds")))
            collected = [f for f in self.feeds() if f["source"] in changes]
            stamp = now().isoformat(timespec="seconds")
            with self.connect() as db:
                if changes or failed:
                    db.execute("UPDATE collector SET completed=?,added=?", (stamp, sum(changes.values())))
                if scheduled:
                    db.execute("UPDATE collector SET scheduled=?", (stamp,))
        return {"changes": changes, "failed": failed,
                "updated": {f["source"]: f["updated"] for f in collected},
                "partial": [f["source"] for f in collected if f["error"]]}

    def write_manual(self, fields):
        item = manual(fields)
        key = fields.get("id") or uuid.uuid4().hex
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if item["url"] and db.execute(
                "SELECT id FROM events WHERE json_extract(info,'$.url')=? AND id<>?", (item["url"], key)
            ).fetchone():
                raise ValueError("이미 등록된 링크입니다.")
            if fields.get("id"):
                self.require_manual(db, key)
                db.execute("UPDATE events SET info=? WHERE id=?", (encode(item), key))
            else:
                db.execute("INSERT INTO events(id,info,created) VALUES(?,?,?)",
                           (key, encode(item), now().isoformat(timespec="seconds")))
        return key

    @staticmethod
    def require_manual(db, key):
        row = db.execute("SELECT info FROM events WHERE id=?", (key,)).fetchone()
        if row is None or json.loads(row["info"])["source"] != MANUAL:
            raise ValueError("직접 등록한 이벤트만 수정하거나 삭제할 수 있습니다.")

    def remove(self, key):
        with self.connect() as db:
            self.require_manual(db, key)
            db.execute("DELETE FROM draw_counts WHERE event_id=?", (key,))
            db.execute("DELETE FROM events WHERE id=?", (key,))

    def mark(self, fields):
        key = fields.get("id")
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM events WHERE id=?", (key,)).fetchone()
            if row is None:
                raise ValueError("이벤트를 찾지 못했습니다.")
            state = fields.get("state", row["state"])
            saved = fields.get("saved", bool(row["saved"]))
            memo = fields.get("memo", row["memo"])
            if state not in STATES or type(saved) is not bool or not isinstance(memo, str) or len(memo) > 2000:
                raise ValueError("상태 또는 메모를 확인하세요.")
            applied = "" if state == "open" else row["applied"] or now().isoformat(timespec="seconds")
            db.execute("UPDATE events SET state=?,saved=?,memo=?,applied=? WHERE id=?",
                       (state, int(saved), memo, applied, key))
