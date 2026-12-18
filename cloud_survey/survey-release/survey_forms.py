"""Read public surveys, draft with explicit consent, and prepare review links.

No form submissions. Only the fixed AI endpoint can receive a POST or a token.
"""
import json
import os
import re
import time
import unicodedata
from collections import Counter
from decimal import Decimal
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.parse import urlencode, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

import survey_korean

MODEL = 'nvidia/nemotron-3.5-lightning-free'
GATEWAY = 'https://ai-gateway.vercel.sh/v1/'
NAVER_API = 'https://survey-api.naver.com/api/form/surveys/'
LOCKED = '로그인 또는 접근 권한이 필요한 설문입니다. 원본에서 서술형 문항만 복사해 주세요.'
MISSING = '공개 문항을 읽지 못했습니다. 원본에서 서술형 문항을 복사해 주세요.'
BAD_URL = '구글폼 또는 네이버폼 응답 링크를 입력하세요. 다른 설문은 문항을 직접 입력할 수 있어요.'
MAX_URL = 7500  # encoded prefill URL, including the form path and query
ROUTES = {
    'docs.google.com': r'/forms/d/(?:e/)?[\w-]{12,180}/viewform',
    'form.naver.com': r'/response/[\w-]{5,100}',
    'forms.gle': r'/[\w-]{5,100}',
    'naver.me': r'/[\w-]{5,100}',
}
SHORT = {'forms.gle': 'docs.google.com', 'naver.me': 'form.naver.com'}
FIELD = re.compile(r'[1-9][0-9]{0,9}')
PRIVATE = re.compile(
    r'개인정보|동의|성명|성함|이름|연락처|전화|휴대폰|핸드폰|휴대번호|생년|생일|거주지|우편번호|'
    r'이메일|메일주소|계좌|아이디|인증번호|비밀번호|비번|성별|연령|주민번호|주민등록|'
    r'경품수령|수령인|주소|나이|배송지|학번|닉네임|계정|본인확인|본인인증|여권|카드번호|'
    r'카카오톡|카톡|인스타그램아이디|소속|직장명|학교명|차량번호|개인식별|서명|집전화|'
    r'email|password|phone|fullname|firstname|lastname|yourname|username|nickname|^name$|'
    r'consent|address|mobile|birth|gender|^age$|postcode|zipcode|passport|accountnumber|'
    r'creditcard|socialsecurity|personalinfo|userid|contactnumber|아이피주소|^id$|^연락$'
)
PII = re.compile(
    r'@|:\s*/\s*/|www\.|(?:[a-z0-9-]+\.)+(?:com|net|org|kr|me|io|app|co|gle|info|ly|link)\b|'
    r'(?:\d[\W_]*){8}|(?:010|011|016|017|018|019)[\W_*xX\d]{7,}|'
    r'[가-힣]+(?:대로|로|길)\s*\d+(?:번길|번지|\s|$)|\d+동\s*\d+호|'
    r'\b(?:name|age|tel|dob|ssn|id|otp)\b|(?:메일을|메신저\s*ID)', re.I
)


class Problem(ValueError):
    """A safe, user-facing validation error."""


def sensitive(text):
    if (not isinstance(text, str) or len(text) > 2000 or
            re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ud800-\udfff]', text)):
        return True
    text = unicodedata.normalize('NFKC', text).casefold()
    text = ''.join(c for c in text if unicodedata.category(c) != 'Cf')
    compact = re.sub(r'[\W_]+', '', text)
    return bool(PRIVATE.search(compact) or PII.search(text))


def canonical(url):
    if (not isinstance(url, str) or len(url) > 2048 or
            re.search(r'[\x00-\x1f\x7f\\]', url)):
        raise Problem(BAD_URL)
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        raise Problem(BAD_URL) from None
    host = parts.netloc.lower()
    if host == 'accounts.google.com':
        raise Problem(LOCKED)
    if parts.scheme != 'https' or host not in ROUTES:
        raise Problem(BAD_URL)
    path = parts.path.removesuffix('/')
    if host == 'docs.google.com':
        path = re.sub(r'^/forms/u/[0-9]+/', '/forms/', path)
    if not re.fullmatch(ROUTES[host], path, re.ASCII):
        raise Problem(BAD_URL)
    # Never propagate query strings, old prefilled answers, fragments or tracking.
    return 'https://' + host + path


class StopRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def read(url, timeout=8, payload=None, token=None, limit=2_500_000):
    headers = {'Accept': 'application/json, text/html', 'User-Agent': 'LuckBunny/1.0'}
    if token is not None or payload is not None:
        if url != GATEWAY + 'chat/completions' or not token or not payload:
            raise Problem(MISSING)
        headers.update(Authorization='Bearer ' + token, **{'Content-Type': 'application/json'})
    elif url != GATEWAY + 'models' and not re.fullmatch(
            re.escape(NAVER_API) + r'[\w-]{5,100}/access', url, re.ASCII):
        if url != canonical(url) or url.startswith('https://form.naver.com/'):
            raise Problem(BAD_URL)
    deadline = time.monotonic() + timeout
    req = Request(url, data=payload, headers=headers)
    with build_opener(StopRedirect).open(req, timeout=timeout) as response:
        if response.status != 200:
            raise Problem(MISSING)
        blob = bytearray()
        while len(blob) <= limit:
            block = response.read1(min(65536, limit + 1 - len(blob)))
            if time.monotonic() > deadline:
                raise TimeoutError()
            if not block:
                return blob.decode('utf-8')
            blob.extend(block)
    raise Problem('응답이 너무 큽니다. 문항을 직접 입력해 주세요.')


def _question(title, kind, required, options, page, field='', description=''):
    title = title.strip() if isinstance(title, str) else ''
    if (not title or len(title) > 600 or sensitive(title) or
            (description and sensitive(description))):
        kind = 'manual'
    return dict(title=title[:600] or '문항은 원본에서 확인하세요', kind=kind,
                required=bool(required), page=page, field=field if kind == 'text' else '',
                options=[x[:160] for x in options if isinstance(x, str) and x][:60]
                if kind == 'choice' else [])


def naver(obj):
    if obj.get('restricted') or (obj.get('options') or {}).get('allowAnonymous') is False:
        raise Problem(LOCKED)
    if obj.get('status') != 'IN_PROGRESS':
        raise Problem('응답을 받고 있지 않은 설문입니다.')
    rows = []
    for page, group in enumerate(obj.get('pages') or [], 1):
        for q in group.get('questions') or []:
            kind = {'LONG_TEXT': 'text', 'SHORT_TEXT': 'text', 'CHOICE': 'choice',
                    'MULTI_CHOICE': 'choice'}.get(q.get('type'), 'manual')
            row = _question(q.get('title'), kind, (q.get('options') or {}).get('required'),
                            [i.get('value') for i in q.get('items') or []], page,
                            description=q.get('description'))
            # Keep provider IDs separate from Google's saved entry fields.
            # The response-page helper receives fresh metadata at review time.
            ident = str(q.get('id', ''))
            if FIELD.fullmatch(ident):
                row['qid'] = ident
            if row['kind'] == 'text':
                row['type'] = q['type']
            rows.append(row)
    return obj.get('title'), rows


def google(html):
    marker = re.search(r'\bFB_PUBLIC_LOAD_DATA_\s*=\s*', html)
    if not marker:
        raise Problem(LOCKED if 'accounts.google.com' in html else MISSING)
    data = json.JSONDecoder().raw_decode(html, marker.end())[0][1]
    page = 1
    rows = []
    ids = Counter()
    for q in data[1] or []:
        code = q[3]
        if code == 8:
            page += 1
        if code in (6, 8, 11, 12):
            continue
        kind = 'text' if code in (0, 1) else 'choice' if code in (2, 3, 4) else 'manual'
        fields = q[4] if len(q) > 4 and q[4] else []
        ids.update(str(f[0]) for f in fields if f)
        row = fields[0] if fields else []
        field = str(row[0]) if len(fields) == 1 and row else ''
        # Validation metadata can designate an email, a number or another
        # constrained value even when the title itself only says "입력".
        if kind == 'text' and len(row) > 4 and row[4]:
            kind = 'manual'
        if not FIELD.fullmatch(field) or type(code) is not int:
            field = ''
        options = [v[0] for v in (row[1] or []) if v] if len(row) > 1 and kind == 'choice' else []
        rows.append(_question(q[1], kind, len(row) > 2 and row[2], options, page, field, q[2]))
    for row in rows:
        if ids[row['field']] != 1:
            row['field'] = ''
    return data[8], rows


def _fetch(url):
    deadline = time.monotonic() + 19
    visited = set()
    while len(visited) < 4 and url not in visited:
        visited.add(url)
        left = deadline - time.monotonic()
        if left <= 0:
            break
        host = urlsplit(url).netloc
        is_naver = host == 'form.naver.com'
        endpoint = NAVER_API + url.rsplit('/', 1)[1] + '/access' if is_naver else url
        try:
            raw = read(endpoint, timeout=min(8, left))
        except HTTPError as exc:
            exc.close()
            if exc.code in (401, 403):
                raise Problem(LOCKED) from None
            location = exc.headers.get('Location')
            if is_naver or exc.code not in (301, 302, 303, 307, 308) or not location:
                raise Problem(MISSING) from None
            next_url = canonical(urljoin(url, location))
            if urlsplit(next_url).netloc not in (host, SHORT.get(host)):
                raise Problem(BAD_URL)
            url = next_url
            continue
        if host in SHORT:
            break
        title, rows = naver(json.loads(raw)) if is_naver else google(raw)
        if not rows:
            break
        if len(rows) > 150:
            raise Problem('문항이 150개를 넘습니다. 필요한 문항을 직접 입력하세요.')
        return dict(url=url, title=title[:160] if isinstance(title, str) and title else '설문',
                    questions=rows)
    raise Problem(MISSING)


def scrape(url):
    try:
        return _fetch(canonical(url))
    except Problem:
        raise
    except (OSError, HTTPException, ValueError, LookupError, TypeError, AttributeError, RecursionError):
        raise Problem(MISSING) from None


def _naver_matches(rows, answers):
    """Match older title-only drafts too. A duplicate anywhere is ambiguous."""
    titles = Counter(' '.join(r['title'].split()) for r in rows)
    ids = Counter(r.get('qid') for r in rows)
    texts = {r['title']: r for r in rows if r.get('kind') == 'text'}
    keys = Counter(a.get('question') for a in answers if isinstance(a.get('question'), str))
    matches = []
    for index, answer in enumerate(answers):
        title = answer.get('question')
        text = answer.get('answer')
        if (not isinstance(title, str) or keys[title] != 1 or
                titles[' '.join(title.split())] != 1 or answer.get('field') != '' or
                not isinstance(text, str) or not text.strip() or len(text) > 1000 or
                sensitive(title) or sensitive(text)):
            continue
        row = texts.get(title)
        if not row or row.get('type') not in ('SHORT_TEXT', 'LONG_TEXT'):
            continue
        qid = row.get('qid', '')
        if not FIELD.fullmatch(qid) or ids[qid] != 1:
            continue
        if row['type'] == 'SHORT_TEXT' and len(text.splitlines()) > 1:
            continue
        matches.append(dict(index=index, question=title, page=row['page'],
                            type=row['type'], qid=qid))
    return matches


def prepare(document):
    """Use a saved document only. No answer is ever sent during verification."""
    answers = document.get('answers', [])
    if not isinstance(answers, list) or len(answers) > 12 or any(not isinstance(a, dict) for a in answers):
        raise Problem('저장한 답변을 확인해 주세요.')
    url = canonical(document['url']) if document.get('url') else ''
    host = urlsplit(url).netloc
    result = dict(mode='manual', filled=0, unfilled=len(answers), url='' if host in SHORT else url)
    if not url:
        return result
    try:
        form = scrape(url)
    except Problem:
        return result
    resolved = canonical(form['url'])
    if host not in SHORT and resolved != url:
        return result
    result['url'] = resolved
    if urlsplit(resolved).netloc == 'form.naver.com':
        # Never place Naver answers in a URL, send them to the access endpoint
        # or claim that any field has been filled before rendering the page.
        matches = _naver_matches(form['questions'], answers)
        if matches:
            result.update(mode='naver', matches=matches)
        return result
    if urlsplit(resolved).netloc != 'docs.google.com':
        return result

    # Neither client-supplied IDs nor an old list of titles is authoritative.
    # Reject ambiguous fields rather than guessing or sending duplicate keys.
    ids = Counter(a.get('field') for a in answers if isinstance(a.get('field'), str))
    questions = {q['field']: q['title'] for q in form['questions']
                 if q.get('kind') == 'text' and q.get('field')}
    prefill = resolved + '?usp=pp_url'
    for row in answers:
        field, title, text = (row.get(k) for k in ('field', 'question', 'answer'))
        if (not isinstance(field, str) or not FIELD.fullmatch(field) or ids[field] != 1
                or not isinstance(title, str) or not title or questions.get(field) != title
                or not isinstance(text, str) or not text.strip() or len(text) > 1000
                or sensitive(title) or sensitive(text)):
            continue
        pair = '&' + urlencode({'entry.' + field: text})
        if len(prefill) + len(pair) <= MAX_URL:
            prefill += pair
            result['filled'] += 1
            result['unfilled'] -= 1
    if result['filled']:
        result.update(url=prefill, mode='prefill')
    return result


def draft(body, env):
    if body.get('consent') is not True:
        raise Problem('AI에 보낼 내용을 확인하고 전송에 동의해 주세요.')
    fields = {}
    for key, cap in (('question', 600), ('notes', 500), ('context', 350)):
        value = body.get(key, '')
        if not isinstance(value, str) or len(value) > cap or (key != 'context' and not value.strip()):
            raise Problem('문항과 내 의견을 길이에 맞게 작성하세요.')
        if sensitive(value):
            raise Problem('개인정보·동의 관련 내용이나 링크를 제외하고 작성하세요.')
        fields[key] = value.strip()

    # Never accept a credential, model ID or forwarding destination from the client.
    token = os.environ.get('AI_GATEWAY_API_KEY')
    if not token:
        # Vercel rotates the function's OIDC proof per request. The local
        # development environment uses a different, environment-based source.
        token = (env.get('HTTP_X_VERCEL_OIDC_TOKEN') if os.environ.get('VERCEL') == '1'
                 else os.environ.get('VERCEL_OIDC_TOKEN'))
    if not token:
        raise Problem('AI 연결이 준비되지 않았습니다. 직접 작성해 주세요.')
    try:
        catalog = json.loads(read(GATEWAY + 'models', timeout=6, limit=6_000_000),
                             parse_float=Decimal)['data']
        matching = [m for m in catalog if m.get('id') == MODEL]
        if len(matching) != 1 or any(
                Decimal(str(matching[0]['pricing'][key])) != 0 for key in ('input', 'output')):
            raise Problem('무료 모델을 이용할 수 없어 생성을 중단했습니다.')
        # Share a single time budget between generation and at most one rewrite.
        # Never send rejected output back to the model, even for correction.
        deadline = time.monotonic() + 53
        for extra in ('', survey_korean.RETRY):
            remaining = deadline - time.monotonic()
            if remaining < 8:
                break
            request = dict(model=MODEL, max_tokens=3400, temperature=0.3, stream=False, messages=[
                dict(role='system', content=survey_korean.SYSTEM + extra),
                dict(role='user', content=json.dumps(fields, ensure_ascii=False))])
            response = json.loads(read(GATEWAY + 'chat/completions', timeout=remaining,
                                       payload=json.dumps(request).encode(), token=token, limit=256_000))
            item = response['choices'][0]
            raw = item['message']['content']
            if item.get('finish_reason') != 'stop' or not isinstance(raw, str) or len(raw) > 500:
                raise Problem('초안이 완성되지 않았습니다. 의견을 조금 더 구체적으로 적어 주세요.')
            output = survey_korean.clean(raw)
            if not output or sensitive(output) or re.search(r'</?think\b', output, re.I):
                raise Problem('초안이 완성되지 않았습니다. 의견을 조금 더 구체적으로 적어 주세요.')
            if survey_korean.acceptable(output):
                return {'draft': output}
        raise Problem(survey_korean.QUALITY_ERROR)
    except Problem:
        raise
    except Exception:
        raise Problem('무료 AI 모델에 연결하지 못했습니다. 잠시 후 다시 시도하세요.') from None
