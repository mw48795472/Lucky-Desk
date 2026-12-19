"""Two-way sync of personal entry records between the PC dashboard and the account.

Only the entry state, the saved flag and the memo move. Event text, links, AI
results and anything else stay where they are. Events are paired by id, then
by their public link, then by title and deadline. Events that exist on one side
only are left alone.
"""
from datetime import datetime
import json

STATES = ('open', 'entered', 'won', 'lost')
# A later step of the entry wins a conflict: a result beats an entry, which beats nothing.
RANK = dict(open=0, entered=1, lost=2, won=3)
MEMO_LIMIT = 2000
SCHEMA = """
CREATE TABLE IF NOT EXISTS account_sync(
    account TEXT NOT NULL, event_id TEXT NOT NULL, cloud_id TEXT NOT NULL,
    state TEXT NOT NULL, saved INTEGER NOT NULL, memo TEXT NOT NULL, synced TEXT NOT NULL,
    PRIMARY KEY(account, event_id)
);
"""


class SyncError(Exception):
    """A fixed message for the CLI."""


def record(event):
    """The synced part of an event, normalised."""
    state = event.get('state')
    memo = event.get('memo')
    return dict(state=state if state in STATES else 'open',
                saved=event.get('saved') is True or event.get('saved') == 1,
                memo=memo if isinstance(memo, str) else '')


def blank(rec):
    return rec == dict(state='open', saved=False, memo='')


def _link(event):
    url = event.get('url')
    if not isinstance(url, str) or not url.startswith(('http://', 'https://')):
        return ''
    return url.split('#')[0].rstrip('/').lower()


def _title(event):
    title, end = event.get('title'), event.get('end')
    if not isinstance(title, str) or not title.strip() or not isinstance(end, str) or not end:
        return ''
    return ' '.join(title.split()) + '|' + end


def pair(local, cloud):
    """Yield (local, cloud) pairs. Each event is used at most once."""
    by_id = {e['id']: e for e in cloud if isinstance(e.get('id'), str)}
    by_link, by_title = {}, {}
    for e in cloud:
        for index, key in ((by_link, _link(e)), (by_title, _title(e))):
            if key:
                # A key shared by two account events is ambiguous: match neither.
                index[key] = None if key in index else e
    used = set()
    for e in local:
        match = by_id.get(e['id'])
        if match is None and _link(e):
            match = by_link.get(_link(e))
        if match is None and _title(e):
            match = by_title.get(_title(e))
        if match is not None and match['id'] not in used:
            used.add(match['id'])
            yield e, match


def _memo(local, cloud):
    if not local or local == cloud or local in cloud:
        return cloud
    if not cloud or cloud in local:
        return local
    return (local + '\n' + cloud)[:MEMO_LIMIT]


def merge(local, cloud, base=None):
    """Combine two records. A side that changed since the last sync wins over one that did not."""
    if base is not None:
        changed_local, changed_cloud = local != base, cloud != base
        if changed_local and not changed_cloud:
            return dict(local)
        if changed_cloud and not changed_local:
            return dict(cloud)
        if not changed_local:
            return dict(local)
    out = {}
    for key in ('state', 'saved', 'memo'):
        a, b = local[key], cloud[key]
        if base is not None and a == base[key]:
            out[key] = b
        elif base is not None and b == base[key]:
            out[key] = a
        elif key == 'state':
            out[key] = a if RANK[a] > RANK[b] else b
        elif key == 'saved':
            out[key] = a or b
        else:
            out[key] = _memo(a, b)
    return out


def _version(data):
    status = data.get('status')
    if not isinstance(status, dict) or 'version' not in status or not isinstance(data.get('events'), list):
        raise SyncError('계정의 응모 기록을 읽지 못했습니다.')
    return status['version']


def _remember(desk, account, event_id, cloud_id, rec, stamp):
    """Keep the agreed record as the base of the next sync. Untouched events need none."""
    with desk.connect() as db:
        db.executescript(SCHEMA)
        if blank(rec):
            db.execute('DELETE FROM account_sync WHERE account=? AND event_id=?', (account, event_id))
        else:
            db.execute('INSERT OR REPLACE INTO account_sync VALUES(?,?,?,?,?,?,?)',
                       (account, event_id, cloud_id, rec['state'], int(rec['saved']), rec['memo'], stamp))


def sync(desk, worker, *, at=None):
    """Sync once. Returns counts of records changed on each side."""
    stamp = (at or datetime.now()).isoformat(timespec='seconds')
    account = worker.account
    data = worker.request('data')
    version = _version(data)
    with desk.connect() as db:
        db.executescript(SCHEMA)
        local = []
        for row in db.execute('SELECT id, info, state, saved, memo FROM events'):
            info = json.loads(row['info'])
            local.append(dict(info, id=row['id'], state=row['state'], saved=bool(row['saved']), memo=row['memo']))
        bases = {row['event_id']: (row['cloud_id'], dict(state=row['state'], saved=bool(row['saved']), memo=row['memo']))
                 for row in db.execute('SELECT * FROM account_sync WHERE account=?', (account,))}
    pulled = pushed = 0
    for event, remote in list(pair(local, data['events'])):
        mine, theirs = record(event), record(remote)
        saved_base = bases.get(event['id'])
        base = saved_base[1] if saved_base and saved_base[0] == remote['id'] else None
        if mine == theirs:
            if base != mine:
                _remember(desk, account, event['id'], remote['id'], mine, stamp)
            continue
        target = merge(mine, theirs, base)
        if target != theirs:
            for attempt in range(2):
                try:
                    worker.request('mark', dict(id=remote['id'], version=version, **target))
                    break
                except Exception as err:  # pc_worker.WorkerError carries the HTTP code.
                    if getattr(err, 'code', 0) != 409 or attempt:
                        raise
                    data = worker.request('data')
                    version = _version(data)
                    fresh = next((e for e in data['events'] if e.get('id') == remote['id']), None)
                    if fresh is None:
                        target = None
                        break
                    theirs = record(fresh)
                    target = merge(mine, theirs, base)
                    if target == theirs:
                        break
            if target is None:
                continue
            if target != theirs:
                pushed += 1
                data = worker.request('data')
                version = _version(data)
        if target != mine:
            desk.mark(dict(id=event['id'], **target))
            pulled += 1
        _remember(desk, account, event['id'], remote['id'], target, stamp)
    return dict(pulled=pulled, pushed=pushed)
