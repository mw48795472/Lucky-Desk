"""Persistent event metadata and independent personal records."""
from contextlib import contextmanager
from datetime import datetime, date
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
import threading
import uuid
from urllib.parse import urlsplit

from collect import MANUAL, METHODS, SOURCES, download, now, public_link

STATES = ("open", "entered", "won", "lost")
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


def enrich(row, at):
    obj = json.loads(row["info"])
    obj.update(id=row["id"], saved=bool(row["saved"]), state=row["state"], memo=row["memo"],
               created=row["created"], applied=row["applied"])
    obj["days"] = (date.fromisoformat(obj["end"]) - at.date()).days if obj["end"] else None
    if obj["until"]:
        obj["closed"] = at >= datetime.fromisoformat(obj["until"])
    else:
        obj["closed"] = obj["days"] is not None and obj["days"] < 0
    # A shared key is only a warning, never a reason to merge separate entries.
    host = re.sub(r"\s|광역시|특별시|청$", "", obj["host"])
    obj["group"] = obj["id"]
    if obj["end"] and obj["winners"] and obj["source"] != MANUAL:
        obj["group"] = "|".join([host, obj["end"], str(obj["winners"]), obj["platform"]])
    return obj


class Desk:
    def __init__(self, path=DEFAULT_DB):
        self.path = path
        self.lock = threading.Lock()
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
            """)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def events(self):
        at = now()
        with self.connect() as db:
            return [enrich(row, at) for row in db.execute("SELECT * FROM events ORDER BY rowid DESC")]

    def feeds(self):
        with self.connect() as db:
            stats = {r["source"]: dict(r) for r in db.execute("SELECT * FROM feeds")}
        return [{**stats.get(k, {"source": k}), "url": u} for k, u in SOURCES.items()]

    def update_feed(self, source, items):
        stamp = now().isoformat(timespec="seconds")
        with self.connect() as db:
            for item in items:
                key = sha256((source + ":" + item["key"]).encode()).hexdigest()[:24]
                data = {k: v for k, v in item.items() if k != "key"}
                db.execute("""INSERT INTO events(id,info,created) VALUES (?,?,?)
                              ON CONFLICT(id) DO UPDATE SET info=excluded.info""", (key, encode(data), stamp))
            db.execute("INSERT OR REPLACE INTO feeds VALUES(?,?,?,'',?)", (source, stamp, len(items), stamp))

    def refresh(self, auto=False):
        if not self.lock.acquire(False):
            raise ValueError("이미 수집 중입니다. 잠시 후 다시 확인하세요.")
        try:
            for feed in self.feeds():
                last = feed.get("attempted")
                if last and (now() - datetime.fromisoformat(last)).total_seconds() < (21600 if auto else 60):
                    continue
                source = feed["source"]
                try:
                    self.update_feed(source, download(source))
                except (ValueError, OSError, SyntaxError) as e:
                    error = str(e) if isinstance(e, ValueError) else "연결에 실패했습니다. 잠시 후 다시 시도하세요."
                    with self.connect() as db:
                        db.execute("""INSERT INTO feeds(source,error,attempted) VALUES(?,?,?)
                            ON CONFLICT(source) DO UPDATE SET error=excluded.error, attempted=excluded.attempted""",
                                   (source, error, now().isoformat(timespec="seconds")))
        finally:
            self.lock.release()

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
