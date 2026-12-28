"""Build a survey overlay from the unbuilt Luck Bunny account web source.

Usage: python3 apply.py path/to/private-source path/to/new-overlay
The output is a patch directory, not a standalone server. It never includes
account secrets, the private cloud handler, migrations or test fixtures.
"""
import argparse
from hashlib import sha256
import io
import json
from pathlib import Path
import zipfile


def package_assist(directory):
    """Package only the extension runtime, with identical bytes on each build."""
    content = io.BytesIO()
    with zipfile.ZipFile(content, 'w') as bundle:
        for name in ('manifest.json', 'background.js', 'bridge.js', 'target.js', 'fill.js'):
            entry = zipfile.ZipInfo(name)
            entry.create_system = 0  # same bytes on Windows and Linux
            bundle.writestr(entry, (directory / name).read_bytes())
    return content.getvalue()


def assemble(source, output):
    root = Path(__file__).resolve().parent
    changes = json.loads((root / 'web-edits.json').read_text())
    if set(changes) != {'prepare_auth.py', 'build.mjs', 'static/index.html', 'static/app.js',
                       'web/gate.html', 'web/cloud.js', 'vercel.json'}:
        raise ValueError('Unexpected input paths')
    files = {}
    for path, changeset in changes.items():
        original = (source / path).read_bytes()
        if sha256(original).hexdigest() != changeset['before']:
            raise ValueError(f'Check for upstream changes before applying {path}')
        lines = original.decode('utf8').splitlines(keepends=True)
        for start, end, content in reversed(changeset['edits']):
            lines[start:end] = content
        data = ''.join(lines).encode('utf8')
        if sha256(data).hexdigest() != changeset['after']:
            raise ValueError(f'Inconsistent output for {path}')
        files[path] = data
    for path in ('pc_link_service.py', 'web/pc-links.js', 'web/pc-links.css', 'event_analysis.py', 'web/proof-events.js', 'web/proof.js', 'web/proof.css',
                 'comment_ai.py', 'comment_analysis.py', 'comment_service.py', 'web/comment.js', 'web/comment.css',
                 'member_session.py', 'member_profile.py', 'web/profile.js', 'web/profile.css',
                 'web_handoff.py', 'handoff_login.py', 'web/handoff.js', 'web/handoff.html',
                 'survey_forms.py', 'survey_service.py', 'static/survey.css', 'static/survey.js',
                 'static/survey-platforms.css', 'static/survey-platforms.js'):
        files[path] = (root / 'survey-release' / path).read_bytes()
    files['survey_korean.py'] = (root.parent / 'survey_korean.py').read_bytes()
    files['pc_link_rules.py'] = (root.parent / 'pc_link_rules.py').read_bytes()
    files['post_search.py'] = (root.parent / 'post_search.py').read_bytes()
    files['alert_rules.py'] = (root.parent / 'alert_rules.py').read_bytes()
    files['public/luck-bunny-naver.zip'] = package_assist(root.parent / 'naver_assist')
    output.mkdir(exist_ok=False)
    for path, data in files.items():
        target = output / path
        target.parent.mkdir(exist_ok=True)
        target.write_bytes(data)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    assemble(args.source, args.output)
