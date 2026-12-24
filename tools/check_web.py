"""Check the live web app after a deployment.

Usage: python tools/check_web.py <deploy-folder> [--site https://lucky-desk.vercel.app]

Confirms that the pages open, that the Python handler answers a request without
a login by refusing it, and that the public files are the ones just deployed.
Prints file names and statuses only, never page contents.
"""
import argparse
import json
from pathlib import Path
import sys
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

SITE = 'https://lucky-desk.vercel.app'
# Public path -> file in the deploy folder.
ASSETS = {'app.js': 'static/app.js', 'survey.js': 'static/survey.js',
          'survey-platforms.js': 'static/survey-platforms.js',
          'survey-platforms.css': 'static/survey-platforms.css',
          'luck-bunny-naver.zip': 'public/luck-bunny-naver.zip'}


def fetch(url, data=None):
    headers = {'User-Agent': 'luck-bunny-deploy-check', 'Cache-Control': 'no-cache'}
    if data is not None:
        headers['Content-Type'] = 'application/json'
    try:
        with urlopen(Request(url, data=data, headers=headers), timeout=20) as response:
            return response.status, response.read(5_000_000)
    except HTTPError as err:
        with err:
            return err.code, err.read(100_000)


def refused(status, body):
    """The handler ran and refused a request that has no login."""
    try:
        return status in (401, 403) and isinstance(json.loads(body)['error'], str)
    except (ValueError, KeyError, TypeError):
        return False


def problems(deploy, site):
    found = []

    def check(name, test):
        try:
            if not test():
                found.append(name)
        except OSError:
            found.append(name)

    for path in ('/', '/handoff'):
        check(path, lambda: fetch(site + path)[0] == 200)
    check('/api/cloud', lambda: refused(*fetch(site + '/api/cloud?op=data', b'{}')))
    for path, source in ASSETS.items():
        check('/' + path, lambda: fetch(f'{site}/{path}') == (200, (deploy / source).read_bytes()))
    return found


def main(argv=None, tries=5, pause=8):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('deploy', type=Path)
    parser.add_argument('--site', default=SITE)
    args = parser.parse_args(argv)
    for attempt in range(tries):
        if attempt:
            time.sleep(pause)
        found = problems(args.deploy, args.site)
        if not found:
            print('배포 확인 완료: 화면, 서버 응답, 배포한 파일이 모두 정상입니다.')
            return 0
    print('배포 확인 실패: ' + ', '.join(found))
    return 1


if __name__ == '__main__':
    sys.exit(main())
