"""Bring a downloaded copy of the live web source up to GitHub main.

Usage: python tools/update_web.py <live-source> <deploy-folder> [--ref origin/main] [--check]

<live-source> comes from `node tools/vercel-source.mjs lucky-desk <folder>` and is
never modified. <deploy-folder> must not exist; it becomes a copy of the live
source with the Luck Bunny files from git <ref> (blob contents, no CRLF changes).

Each file is classified before anything is written:
  same     the live file already equals <ref>
  update   the live file equals a committed version (line endings aside), so it is replaced
  new      the file is not deployed yet
  kept     the live file is the pinned hand-made deploy in tools/web
  unknown  the live file matches no committed version: stop, nothing is written
Files edited in place (cloud_survey/web-edits.json) use their recorded before/after hashes.
"""
import argparse
from hashlib import sha256
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parent.parent
RELEASE = 'cloud_survey/survey-release/'
# Deployed path -> repository path. Mirrors cloud_survey/apply.py.
MODULES = ['pc_link_service.py', 'web/pc-links.js', 'web/pc-links.css', 'event_analysis.py',
           'web/proof-events.js', 'web/proof.js', 'web/proof.css', 'comment_ai.py', 'comment_analysis.py',
           'comment_service.py', 'web/comment.js', 'web/comment.css', 'member_session.py', 'member_profile.py',
           'web/profile.js', 'web/profile.css', 'web_handoff.py', 'handoff_login.py',
           'web/handoff.js', 'web/handoff.html',
           'survey_forms.py', 'survey_service.py', 'static/survey.css', 'static/survey.js',
           'static/survey-platforms.css', 'static/survey-platforms.js']
FILES = {**{p: RELEASE + p for p in MODULES},
         'survey_korean.py': 'survey_korean.py', 'pc_link_rules.py': 'pc_link_rules.py',
         'post_search.py': 'post_search.py', 'alert_rules.py': 'alert_rules.py'}
# Hand-made deploys that intentionally differ from the module above.
PINNED = {'web/pc-links.js': 'tools/web/pc-links.js'}
ASSIST = ('manifest.json', 'background.js', 'bridge.js', 'target.js', 'fill.js')


def git(*args):
    return subprocess.run(['git', '-C', str(ROOT), *args], check=True, capture_output=True).stdout


def blob(ref, path):
    return git('show', f'{ref}:{path}')


def unix(data):
    """A copy made from a Windows checkout differs from git in line endings only."""
    return data.replace(b'\r\n', b'\n')


def history(path):
    """sha256 of every committed version of a repository file."""
    seen = set()
    for commit in git('log', '--format=%H', '--', path).decode().split():
        try:
            seen.add(sha256(blob(commit, path)).hexdigest())
        except subprocess.CalledProcessError:
            pass  # deleted in that commit
    return seen


def assist_zip(ref):
    """Same bytes as cloud_survey/apply.py package_assist, from git blobs."""
    content = io.BytesIO()
    with zipfile.ZipFile(content, 'w') as bundle:
        for name in ASSIST:
            entry = zipfile.ZipInfo(name)
            entry.create_system = 0  # same bytes on Windows and Linux
            bundle.writestr(entry, blob(ref, 'naver_assist/' + name))
    return content.getvalue()


def edited(ref, path, live):
    """Apply recorded in-place edits, or report why not.

    An entry is one change, or a list of changes in order. A list lets every
    version deployed along the way move up to the newest one.
    """
    changes = json.loads(blob(ref, 'cloud_survey/web-edits.json'))[path]
    if isinstance(changes, dict):
        changes = [changes]
    if live is None:
        return 'unknown', None
    digest = sha256(live).hexdigest()
    if digest == changes[-1]['after']:
        return 'same', live
    start = next((n for n, change in enumerate(changes) if change['before'] == digest), None)
    if start is None:
        return 'unknown', None
    data = live
    for change in changes[start:]:
        if sha256(data).hexdigest() != change['before']:
            return 'unknown', None
        lines = data.decode('utf8').splitlines(keepends=True)
        for first, last, content in reversed(change['edits']):
            lines[first:last] = content
        data = ''.join(lines).encode('utf8')
        if sha256(data).hexdigest() != change['after']:
            return 'unknown', None
    return 'update', data


def plan(live_dir, ref):
    rows = []
    for target, source in FILES.items():
        path = live_dir / target
        live = path.read_bytes() if path.is_file() else None
        want = blob(ref, source)
        if live == want:
            rows.append((target, 'same', None))
        elif target in PINNED and live == blob(ref, PINNED[target]):
            rows.append((target, 'kept', None))
        elif live is None:
            rows.append((target, 'new', want))
        elif {sha256(live).hexdigest(), sha256(unix(live)).hexdigest()} & history(source):
            rows.append((target, 'update', want))
        else:
            rows.append((target, 'unknown', None))
    for target in json.loads(blob(ref, 'cloud_survey/web-edits.json')):
        path = live_dir / target
        state, data = edited(ref, target, path.read_bytes() if path.is_file() else None)
        rows.append((target, state, data if state == 'update' else None))
    zip_target = live_dir / 'public/luck-bunny-naver.zip'
    want = assist_zip(ref)
    live = zip_target.read_bytes() if zip_target.is_file() else None
    rows.append(('public/luck-bunny-naver.zip', 'same' if live == want else ('new' if live is None else 'update'),
                 None if live == want else want))
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('live', type=Path)
    parser.add_argument('deploy', type=Path)
    parser.add_argument('--ref', default='origin/main')
    parser.add_argument('--check', action='store_true', help='only print the plan')
    args = parser.parse_args(argv)
    if not args.live.is_dir():
        print(f'원본 폴더가 없습니다: {args.live}')
        return 2
    if args.deploy.exists() and not args.check:
        print(f'배포 폴더가 이미 있습니다: {args.deploy}')
        return 2
    rows = plan(args.live, args.ref)
    labels = {'same': '그대로', 'update': '업데이트', 'new': '추가', 'kept': '유지(수동 배포본)',
              'unknown': '알 수 없는 버전'}
    for target, state, _ in rows:
        print(f'  {labels[state]:<12} {target}')
    unknown = [t for t, s, _ in rows if s == 'unknown']
    if unknown:
        print()
        for target in unknown:
            path = args.live / target
            data = path.read_bytes() if path.is_file() else b''
            print(f'  {target}: {len(data)}바이트, CRLF {data.count(bytes([13, 10]))}줄, '
                  f'sha256 {sha256(data).hexdigest()[:12]}, LF 기준 {sha256(unix(data)).hexdigest()[:12]}')
        print('\n예상과 다른 파일이 있어 중단합니다. 아무것도 바꾸지 않았어요. 이 화면을 Claude에게 보여 주세요.')
        return 1
    changes = [(t, d) for t, s, d in rows if d is not None]
    print(f'\n바뀌는 파일 {len(changes)}개')
    if args.check:
        return 0
    shutil.copytree(args.live, args.deploy)
    for target, data in changes:
        path = args.deploy / target
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    print(f'배포 폴더 준비 완료: {args.deploy}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
