"""Print why a Vercel CLI command failed, without quoting private source.

Usage: python tools/deploy_error.py <cli-output-file>

The workflow log is public. Once a build has started, the output can contain
source lines, so nothing is quoted. Before that, only the CLI's own error is.
"""
from pathlib import Path
import re
import sys

STARTED = re.compile(r'Inspect|Building|Production:|Preview:|Running "', re.I)
SECRET = re.compile(r'\b[\w-]{24,}\b')


def reason(text):
    text = re.sub(r'\x1b\[[0-9;?]*[A-Za-z]', '', text)
    if STARTED.search(text):
        return '빌드가 시작된 뒤 실패했습니다. Vercel 대시보드의 Build Logs를 확인하세요.'
    lines = []
    for line in text.splitlines():
        found = re.match(r'\s*(?:Error:\s*(.+)|"(?:reason|message)":\s*"(.*?)",?\s*$)', line)
        value = found and (found[1] or found[2])
        if value and value not in lines and 'feedback' not in value:
            lines.append(value)
    return SECRET.sub('***', ' / '.join(lines[:4]))[:400] or 'Vercel CLI가 이유를 알리지 않았습니다.'


if __name__ == '__main__':
    print(reason(Path(sys.argv[1]).read_text('utf8', 'replace')))
