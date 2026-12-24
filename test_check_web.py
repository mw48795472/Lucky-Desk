from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools import check_web as c


class CheckWebTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.deploy = Path(tmp.name)
        self.site = {'/': (200, b'home'), '/handoff': (200, b'page'),
                     '/api/cloud?op=data': (403, '{"error":"로그인"}'.encode())}
        for path, source in c.ASSETS.items():
            target = self.deploy / source
            target.parent.mkdir(exist_ok=True)
            target.write_bytes(path.encode())
            self.site['/' + path] = (200, path.encode())
        patcher = patch.object(c, 'fetch', lambda url, data=None: self.answer(url.removeprefix(c.SITE)))
        patcher.start()
        self.addCleanup(patcher.stop)

    def answer(self, path):
        value = self.site[path]
        if isinstance(value, Exception):
            raise value
        return value

    def test_healthy_site(self):
        self.assertEqual(c.problems(self.deploy, c.SITE), [])
        self.assertEqual(c.main([str(self.deploy)], tries=1), 0)

    def test_reports_each_failure(self):
        for path, value in (('/', (500, b'')), ('/handoff', OSError('down')),
                            ('/api/cloud?op=data', (500, b'{"error":"x"}')),
                            ('/api/cloud?op=data', (403, b'<html>')),
                            ('/api/cloud?op=data', (200, b'{"error":"x"}')),
                            ('/survey-platforms.js', (200, b'old file'))):
            with self.subTest(path=path, value=value), patch.dict(self.site, {path: value}):
                self.assertEqual(c.problems(self.deploy, c.SITE), [path.partition('?')[0]])
                self.assertEqual(c.main([str(self.deploy)], tries=2, pause=0), 1)


if __name__ == '__main__':
    unittest.main()
