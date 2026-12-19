"""PC dashboard and account record sync, with a fake account and no network."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import account_sync
from desk import Desk
from pc_worker import WorkerError


def info(title, url, end='2099-01-31'):
    return dict(title=title, url=url, end=end, until='', host='주최', source='프리티켓', prize='', steps='',
                method='단순 응모', details='', platform='웹', sns=False, winners=0, announcement='', result='')


class Account:
    """Answers data and mark like the account API, including revision conflicts."""

    def __init__(self, events):
        self.account = 'tester'
        self.version = 1
        self.events = {e['id']: e for e in events}
        self.marks = []
        self.conflicts = 0

    def request(self, op, fields=None):
        if op == 'data':
            return dict(account='tester', status=dict(version=self.version), events=list(self.events.values()))
        assert op == 'mark', op
        if self.conflicts:
            self.conflicts -= 1
            self.version += 1
            raise WorkerError('conflict', 409)
        if fields['version'] != self.version:
            raise WorkerError('stale', 409)
        self.marks.append(dict(fields))
        event = self.events[fields['id']]
        event.update(state=fields['state'], saved=fields['saved'], memo=fields['memo'])
        self.version += 1
        return dict(ok=True)


class AccountSyncTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.desk = Desk(Path(tmp.name) / 'desk.sqlite3')
        with self.desk.connect() as db:
            for key, title, url in [('a' * 24, '커피 이벤트', 'https://ex.com/a'),
                                    ('b' * 24, '도서 이벤트', 'https://ex.com/b/'),
                                    ('c' * 24, '꽃 이벤트', 'https://ex.com/c')]:
                db.execute('INSERT INTO events(id,info,created) VALUES(?,?,?)',
                           (key, json.dumps(info(title, url), ensure_ascii=False), '2099-01-01T00:00:00'))

    def local(self, key):
        with self.desk.connect() as db:
            row = db.execute('SELECT state, saved, memo FROM events WHERE id=?', (key,)).fetchone()
        return dict(state=row['state'], saved=bool(row['saved']), memo=row['memo'])

    def test_first_sync_merges_both_sides(self):
        self.desk.mark(dict(id='a' * 24, state='entered', memo='PC 메모'))
        cloud = Account([dict(info('커피 이벤트', 'https://ex.com/a'), id='a' * 24, state='open', saved=True, memo='앱 메모'),
                         # Different ids: paired by the public link, ignoring a trailing slash.
                         dict(info('도서 이벤트', 'https://ex.com/b'), id='cloud-b', state='won', saved=False, memo='')])
        self.assertEqual(account_sync.sync(self.desk, cloud), dict(pulled=2, pushed=1))
        merged = dict(state='entered', saved=True, memo='PC 메모\n앱 메모')
        self.assertEqual(self.local('a' * 24), merged)
        self.assertEqual(account_sync.record(cloud.events['a' * 24]), merged)
        self.assertEqual(self.local('b' * 24), dict(state='won', saved=False, memo=''))
        self.assertEqual(len(cloud.marks), 1)
        # A second run has nothing to do.
        self.assertEqual(account_sync.sync(self.desk, cloud), dict(pulled=0, pushed=0))

    def test_later_change_wins_even_when_it_undoes_a_step(self):
        cloud = Account([dict(info('커피 이벤트', 'https://ex.com/a'), id='a' * 24, state='entered', saved=True, memo='')])
        account_sync.sync(self.desk, cloud)
        self.assertEqual(self.local('a' * 24)['state'], 'entered')
        cloud.events['a' * 24].update(state='open')
        self.assertEqual(account_sync.sync(self.desk, cloud), dict(pulled=1, pushed=0))
        self.assertEqual(self.local('a' * 24)['state'], 'open')
        self.desk.mark(dict(id='a' * 24, saved=False))
        self.assertEqual(account_sync.sync(self.desk, cloud), dict(pulled=0, pushed=1))
        self.assertFalse(cloud.events['a' * 24]['saved'])

    def test_conflict_is_retried_once_and_unpaired_events_are_left_alone(self):
        self.desk.mark(dict(id='c' * 24, state='entered'))
        cloud = Account([dict(info('꽃 이벤트', 'https://other.example/c'), id='cloud-c', state='open', saved=False, memo=''),
                         dict(info('앱에만 있는 행사', 'https://ex.com/z'), id='z', state='won', saved=True, memo='')])
        cloud.conflicts = 1
        self.assertEqual(account_sync.sync(self.desk, cloud), dict(pulled=0, pushed=1))
        self.assertEqual(cloud.events['cloud-c']['state'], 'entered')
        self.assertEqual(cloud.events['z']['state'], 'won')
        self.assertEqual(self.local('b' * 24), dict(state='open', saved=False, memo=''))

    def test_ambiguous_title_is_not_paired(self):
        self.desk.mark(dict(id='c' * 24, state='entered'))
        twins = [dict(info('꽃 이벤트', f'https://other.example/{n}'), id=n, state='open', saved=False, memo='')
                 for n in ('x', 'y')]
        cloud = Account(twins)
        self.assertEqual(account_sync.sync(self.desk, cloud), dict(pulled=0, pushed=0))
        self.assertEqual(cloud.marks, [])

    def test_long_memos_are_cut_to_the_limit(self):
        self.desk.mark(dict(id='a' * 24, memo='가' * 1500))
        cloud = Account([dict(info('커피 이벤트', 'https://ex.com/a'), id='a' * 24, state='open', saved=False,
                               memo='나' * 1500)])
        account_sync.sync(self.desk, cloud)
        self.assertEqual(len(self.local('a' * 24)['memo']), account_sync.MEMO_LIMIT)


if __name__ == '__main__':
    unittest.main()
