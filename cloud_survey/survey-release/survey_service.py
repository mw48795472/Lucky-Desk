"""Survey operations share the Luck Bunny cookie session and same-origin gate.

No endpoint submits a response or mutates a contest record. Only 'save' persists
answers. A prefilled URL is built from a checked, persisted revision only.
"""
import json
import re
from http.cookies import SimpleCookie

import accounts
from cloud_store import RemoteError
import survey_forms as forms

RPC = '/rest/v1/rpc/lucky_survey'
KEYS = {
    'load': set(),
    'save': {'rev', 'document'},
    'prepare': {'rev'},
    'read': {'url'},
    'draft': {'question', 'notes', 'context', 'consent'},
}
MESSAGES = {
    401: '로그인 후 다시 시도하세요.',
    403: '이 계정에서 사용할 수 없는 설문입니다.',
    404: '이벤트를 찾을 수 없습니다. 목록을 새로고침하세요.',
    409: '다른 기기에서 변경했거나 계정이 바뀌었어요. 작성 중인 답변을 복사한 뒤 저장본을 다시 불러오세요.',
    422: '설문 링크와 답변 길이를 확인하세요.',
    429: '요청 한도에 도달했습니다. 잠시 뒤 다시 시도하거나 직접 작성해 주세요.',
    503: '설문 서비스 연결이 지연되고 있습니다. 잠시 후 다시 시도하세요.',
}


class Rejected(Exception):
    def __init__(self, status):
        self.status = status if status in MESSAGES else 503


def string(value, limit, label, *, empty=False):
    if not isinstance(value, str) or len(value) > limit or re.search(
        r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ud800-\udfff]', value
    ):
        raise forms.Problem(f'{label} 입력은 {limit}자 이내로 작성하세요.')
    value = value.strip()
    if not value and not empty:
        raise forms.Problem(f'{label} 입력이 필요합니다.')
    return value


def document(value):
    if not isinstance(value, dict) or set(value) != {'url', 'answers'}:
        raise Rejected(422)
    link = string(value['url'], 2048, '설문 주소', empty=True)
    if link:
        link = forms.canonical(link)
        if not link.startswith(('https://docs.google.com/', 'https://form.naver.com/')):
            raise forms.Problem('문항을 불러와 설문 전체 주소를 확인한 다음 저장하세요.')
    answers = value['answers']
    if not isinstance(answers, list) or len(answers) > 12:
        raise forms.Problem('이벤트 하나에 답변을 최대 12개까지 저장할 수 있어요.')
    result = []
    used = set()
    for item in answers:
        if not isinstance(item, dict) or set(item) != {'question', 'answer', 'field'}:
            raise Rejected(422)
        field = string(item['field'], 20, '문항 번호', empty=True)
        if field and (not forms.FIELD.fullmatch(field) or not link.startswith('https://docs.google.com/')):
            raise Rejected(422)
        question = string(item['question'], 600, '문항')
        answer = string(item['answer'], 1000, '답변')
        if forms.sensitive(question) or forms.sensitive(answer):
            raise forms.Problem('개인정보나 동의 관련 문항은 원본에서 직접 작성하세요.')
        key = ('id', field) if field else ('manual', question)
        if key in used:
            raise forms.Problem('같은 문항의 답변을 하나만 남겨 주세요.')
        used.add(key)
        result.append(dict(question=question, answer=answer, field=field))
    cleaned = dict(url=link if result else '', answers=result)
    if len(json.dumps(cleaned, ensure_ascii=False, separators=(',', ':')).encode()) > 12288:
        raise forms.Problem('저장할 초안이 12KB를 넘습니다. 답변 수나 길이를 줄여 주세요.')
    return cleaned


def _run(env, fields, prefix, headers, authenticate, db_client):
    # Username and member-email accounts use an opaque cookie. The database
    # verifies its digest, expiry, server proof and actor together on each call.
    # The legacy owner email path needs the original JWT refresh logic instead.
    token = SimpleCookie(env.get('HTTP_COOKIE', '')).get(prefix + 'account')
    actor = env.get('HTTP_X_LUCKY_ACCOUNT', '')
    if token and token.value:
        if not accounts.valid_token(token.value):
            raise Rejected(401)
        if not re.fullmatch(r'[a-z0-9][a-z0-9_.-]{3,31}', actor):
            raise Rejected(409)
        sid, remote = accounts.digest(token.value), db_client()
    else:
        if actor != '@email':
            raise Rejected(401)
        remote, state = authenticate(env, 'status', {}, headers)
        if not state or state.get('access') != 'owner' or state.get('name'):
            raise Rejected(403)
        sid = None
    if not isinstance(fields, dict):
        raise Rejected(422)
    action = fields.get('action')
    if not isinstance(action, str) or action not in KEYS or set(fields) - KEYS[action] - {'id', 'action'}:
        raise Rejected(422)
    event = fields.get('id')
    if not isinstance(event, str) or not re.fullmatch(r'[A-Za-z0-9_.:-]{1,128}', event):
        raise Rejected(422)

    rev = None
    doc = None
    if action in ('save', 'prepare'):
        rev = fields.get('rev')
        if type(rev) is not int or not 0 <= rev < 2**53:
            raise Rejected(422)
    if action == 'save':
        doc = document(fields.get('document'))
    if action == 'read':
        url = forms.canonical(string(fields.get('url'), 2048, '설문 주소'))
    if action == 'draft':
        if fields.get('consent') is not True:
            raise forms.Problem('AI에 보낼 문항과 의견을 확인한 뒤 동의해 주세요.')
        prompt = dict(
            question=string(fields.get('question'), 600, '문항'),
            notes=string(fields.get('notes'), 500, '내 의견'),
            context=string(fields.get('context', ''), 350, '참고 내용', empty=True),
            consent=True,
        )
        if any(forms.sensitive(prompt[k]) for k in ('question', 'notes', 'context')):
            raise forms.Problem('개인정보나 동의 관련 문항은 원본에서 직접 작성하세요.')

    # Authorize the event, compare revisions and reserve any quota atomically
    # BEFORE making a public-form request or sending any prompt to AI Gateway.
    payload = dict(guard=accounts.mac('lucky.accounts.rpc.v1'), sid=sid,
                   actor=actor, event_id=event, operation=action,
                   expected_rev=rev, document=doc)
    result = remote.post(RPC, payload)
    if not isinstance(result, dict):
        raise Rejected(503)
    if 'status' in result:
        raise Rejected(result['status'])
    if action in ('draft', 'read'):
        if result.get('ok') is not True:
            raise Rejected(503)
        if action == 'draft':
            return forms.draft(prompt, env)
        return forms.scrape(url)
    if type(result.get('rev')) is not int or not isinstance(result.get('document'), dict):
        raise Rejected(503)
    if action == 'prepare':
        if result['rev'] != rev:
            raise Rejected(409)
        saved = document(result['document'])
        if not saved['answers']:
            raise forms.Problem('답변을 먼저 작성하고 저장하세요.')
        return forms.prepare(saved)
    return {'rev': result['rev'], 'document': result['document']}


def handle(env, fields, prefix, headers, authenticate, db_client):
    try:
        return 200, _run(env, fields, prefix, headers, authenticate, db_client)
    except forms.Problem as exc:
        return 422, {'error': str(exc)}
    except (Rejected, RemoteError) as exc:
        code = exc.status if isinstance(exc, Rejected) else exc.code
        if code not in MESSAGES:
            code = 503
        return code, {'error': MESSAGES[code]}
    except Exception as exc:
        # Do not log URLs, account identifiers, notes, raw exceptions or answers.
        print('Survey operation failed:', type(exc).__name__, flush=True)
        return 503, {'error': MESSAGES[503]}
