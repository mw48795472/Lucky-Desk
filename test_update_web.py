import io
import json
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zipfile

from tools import update_web as u


def h(data):
    return sha256(data).hexdigest()


class UpdateWebTests(unittest.TestCase):
    def setUp(self):
        before = b'line1\nline2\n'
        after = b'line1\nnew\nline2\n'
        self.repo = {
            'cloud_survey/web-edits.json': json.dumps({'vercel.json': {
                'before': h(before), 'after': h(after), 'edits': [[1, 1, ['new\n']]]}}).encode(),
            'tools/web/pc-links.js': b'pinned helper',
            **{f'naver_assist/{n}': n.encode() for n in u.ASSIST},
        }
        for target, source in u.FILES.items():
            self.repo[source] = b'current ' + target.encode()
        self.old = {source: b'old ' + target.encode() for target, source in u.FILES.items()}
        self.before, self.after = before, after
        patches = [patch.object(u, 'blob', lambda ref, path: self.repo[path]),
                   patch.object(u, 'history', lambda path: {h(self.old[path]), h(self.repo[path])})]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.live, self.deploy = Path(tmp.name) / 'live', Path(tmp.name) / 'deploy'
        self.live.mkdir()

    def write(self, path, data):
        target = self.live / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    def test_plan_classifies_and_copies(self):
        self.write('survey_forms.py', self.old[u.FILES['survey_forms.py']])
        self.write('survey_service.py', self.repo[u.FILES['survey_service.py']])
        self.write('web/pc-links.js', b'pinned helper')
        self.write('vercel.json', self.before)
        self.write('api/cloud.py', b'private handler')
        states = {t: s for t, s, _ in u.plan(self.live, 'origin/main')}
        self.assertEqual(states['survey_forms.py'], 'update')
        self.assertEqual(states['survey_service.py'], 'same')
        self.assertEqual(states['web/pc-links.js'], 'kept')
        self.assertEqual(states['web_handoff.py'], 'new')
        self.assertEqual(states['vercel.json'], 'update')
        self.assertEqual(states['public/luck-bunny-naver.zip'], 'new')
        self.assertEqual(u.main([str(self.live), str(self.deploy)]), 0)
        self.assertEqual((self.deploy / 'survey_forms.py').read_bytes(), self.repo[u.FILES['survey_forms.py']])
        self.assertEqual((self.deploy / 'web/pc-links.js').read_bytes(), b'pinned helper')
        self.assertEqual((self.deploy / 'vercel.json').read_bytes(), self.after)
        self.assertEqual((self.deploy / 'api/cloud.py').read_bytes(), b'private handler')
        with zipfile.ZipFile(io.BytesIO((self.deploy / 'public/luck-bunny-naver.zip').read_bytes())) as z:
            self.assertEqual(z.namelist(), list(u.ASSIST))
        # The live download is never modified.
        self.assertEqual((self.live / 'survey_forms.py').read_bytes(), self.old[u.FILES['survey_forms.py']])

    def test_unknown_versions_stop_before_writing(self):
        self.write('vercel.json', self.after)
        self.write('survey_forms.py', b'edited by hand')
        self.assertEqual(u.main([str(self.live), str(self.deploy)]), 1)
        self.assertFalse(self.deploy.exists())
        self.write('survey_forms.py', self.old[u.FILES['survey_forms.py']])
        self.write('vercel.json', b'changed upstream')
        self.assertEqual(u.main([str(self.live), str(self.deploy)]), 1)
        self.assertFalse(self.deploy.exists())

    def test_edits_in_steps_upgrade_every_recorded_version(self):
        newest = b'line1\nnew\nline2\nmore\n'
        first = json.loads(self.repo['cloud_survey/web-edits.json'])['vercel.json']
        second = {'before': h(self.after), 'after': h(newest), 'edits': [[3, 3, ['more\n']]]}
        self.repo['cloud_survey/web-edits.json'] = json.dumps({'vercel.json': [first, second]}).encode()
        for live in (self.before, self.after):
            self.assertEqual(u.edited('x', 'vercel.json', live), ('update', newest))
        self.assertEqual(u.edited('x', 'vercel.json', newest), ('same', newest))
        self.assertEqual(u.edited('x', 'vercel.json', b'other'), ('unknown', None))
        # A gap between two steps is refused.
        second['before'] = h(b'gap')
        self.repo['cloud_survey/web-edits.json'] = json.dumps({'vercel.json': [first, second]}).encode()
        self.assertEqual(u.edited('x', 'vercel.json', self.before), ('unknown', None))

    def test_windows_line_endings_are_a_known_version(self):
        source = u.FILES['post_search.py']
        for committed in (b'old\nversion\n', b'current\nversion\n'):
            self.repo[source], self.old[source] = b'current\nversion\n', b'old\nversion\n'
            self.write('post_search.py', committed.replace(b'\n', b'\r\n'))
            rows = {t: (s, d) for t, s, d in u.plan(self.live, 'x')}
            self.assertEqual(rows['post_search.py'], ('update', self.repo[source]))
        self.write('post_search.py', b'other\r\nversion\r\n')
        self.assertEqual({t: s for t, s, _ in u.plan(self.live, 'x')}['post_search.py'], 'unknown')

    def test_check_only_and_existing_folder(self):
        self.write('vercel.json', self.after)
        self.assertEqual(u.main([str(self.live), str(self.deploy), '--check']), 0)
        self.assertFalse(self.deploy.exists())
        self.deploy.mkdir()
        self.assertEqual(u.main([str(self.live), str(self.deploy)]), 2)

    def test_zip_matches_apply_packaging(self):
        from cloud_survey.apply import package_assist
        with TemporaryDirectory() as tmp:
            for n in u.ASSIST:
                (Path(tmp) / n).write_bytes(n.encode())
            self.assertEqual(u.assist_zip('x'), package_assist(Path(tmp)))


if __name__ == '__main__':
    unittest.main()
