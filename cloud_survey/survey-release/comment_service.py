"""Authenticated comment preparation. No social credentials or publication calls."""
import re
from urllib.parse import urlsplit

import comment_ai
import comment_analysis
from cloud_store import RemoteError
from member_session import session, SessionError
from survey_forms import Problem, sensitive

RPC = '/rest/v1/rpc/lucky_comment'
DRAFT = {'topic', 'notes', 'tone', 'interests', 'emoji', 'consent'}
KEYS = {
    'load': {'id'}, 'save': {'id', 'document', 'rev'},
    'prefs': set(), 'savePrefs': {'preferences', 'rev'},
    'analyze': {'id', 'source', 'url'}, 'draft': DRAFT | {'id'},
}
MESSAGES = {
    401: '로그인한 뒤 다시 시도하세요.',
    403: '이 계정에서 사용할 수 없는 이벤트입니다.',
    409: '다른 기기에서 변경했거나 계정이 바뀌었어요. 편집 내용을 복사한 뒤 다시 불러오세요.',
    422: '입력 내용과 이벤트를 확인해 주세요.',
    429: 'AI 초안 사용 한도에 도달했어요. 나중에 다시 시도하거나 직접 작성하세요.',
    503: '댓글 도우미에 연결할 수 없어요. 잠시 후 다시 시도해 주세요.',
}


def failure(code):
    if type(code) is not int or code not in MESSAGES:
        code = 503
    return code, {'error': MESSAGES[code]}


def string(value, limit):
    if not isinstance(value, str) or len(value) > limit or re.search(
            r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ud800-\udfff]', value):
        raise Problem(f'입력 내용을 확인하고 {limit}자 이내로 작성하세요.')
    return value.strip()


def handle_name(value, optional=False):
    name = string(value, 31).lower()
    if not name and optional:
        return ''
    name = name.removeprefix('@')
    if not re.fullmatch(r'[a-z0-9_][a-z0-9_.]{0,29}', name) or name.endswith('.') or '..' in name:
        raise Problem('인스타그램 아이디는 영문, 숫자, 밑줄과 마침표를 사용해 30자 이내로 입력하세요.')
    return name


def facebook(value):
    address = string(value, 300)
    if not address:
        return ''
    if re.fullmatch(r'https://(?:(?:www|m)\.)?facebook\.com/(?:[A-Za-z0-9.]+/?|profile\.php\?id=[0-9]{1,30})', address):
        parts = urlsplit(address)
        slug = parts.path.strip('/').lower()
        if (slug == 'profile.php' and parts.query) or (
                re.fullmatch(r'[a-z0-9][a-z0-9.]{0,99}', slug) and not slug.endswith('.php')
                and slug not in {'login', 'logout', 'share', 'sharer', 'watch', 'groups', 'reel', 'reels',
                                 'dialog', 'help', 'settings', 'marketplace', 'events', 'pages'}):
            return 'https://www.facebook.com/' + slug + ('?' + parts.query if parts.query else '')
    raise Problem('페이스북 프로필의 전체 주소를 확인하세요.')


def preferences(value):
    if not isinstance(value, dict) or set(value) != {
            'instagram', 'facebook', 'friends', 'tone', 'interests', 'emoji'}:
        raise Problem(MESSAGES[422])
    friends = value['friends']
    if not isinstance(friends, list) or len(friends) > 10:
        raise Problem('친구 아이디는 10명까지 등록할 수 있어요.')
    handles = [handle_name(v) for v in friends]
    if len(handles) != len(set(handles)):
        raise Problem('중복된 친구 아이디를 지워 주세요.')
    tone = value['tone']
    if not isinstance(tone, str) or tone not in comment_ai.TONES or type(value['emoji']) is not bool:
        raise Problem('댓글 말투와 이모티콘 설정을 확인해 주세요.')
    interests = string(value['interests'], 150)
    if interests and (sensitive(interests) or '#' in interests):
        raise Problem('관심사에는 개인정보, 아이디, 해시태그나 링크를 적지 마세요.')
    return dict(instagram=handle_name(value['instagram'], True), facebook=facebook(value['facebook']),
                friends=handles, tone=tone, interests=interests, emoji=value['emoji'])


def document(value):
    if not isinstance(value, dict) or set(value) != {'url', 'text', 'checked'}:
        raise Problem(MESSAGES[422])
    checked = value['checked']
    if (not isinstance(checked, list) or len(checked) > len(comment_analysis.TASK_LABELS)
            or any(not isinstance(t, str) or t not in comment_analysis.TASK_LABELS for t in checked)
            or len(checked) != len(set(checked))):
        raise Problem('참여 조건을 다시 확인하세요.')
    return dict(url=comment_analysis.canonical(string(value['url'], 2048)),
                text=string(value['text'], 1000), checked=checked)


def _run(remote, identity, fields, env):
    if not isinstance(fields, dict):
        return failure(422)
    action = fields.get('action')
    if not isinstance(action, str) or action not in KEYS or set(fields) != KEYS[action] | {'action'}:
        return failure(422)
    event = fields.get('id')
    if 'id' in fields and (not isinstance(event, str) or not re.fullmatch(r'[A-Za-z0-9_.:-]{1,128}', event)):
        return failure(422)
    if 'rev' in fields and (type(fields['rev']) is not int or not 0 <= fields['rev'] < 2**53 - 1):
        return failure(422)
    prefs = action in ('prefs', 'savePrefs')
    key, clean = ('preferences', preferences) if prefs else ('document', document)
    if action == 'draft':
        prompt = {k: fields[k] for k in DRAFT}
        comment_ai.validate(prompt)
        # Reuse the survey authorizer and the existing per-account AI quota.
        # Neither the prompt nor contact data is sent to the database here.
        result = remote.post('/rest/v1/rpc/lucky_survey', dict(
            identity, event_id=event, operation='draft', expected_rev=None, document=None))
        if result == {'ok': True}:
            return 200, comment_ai.draft(prompt, env)
        return failure(result.get('status') if isinstance(result, dict) else 503)

    result = remote.post(RPC, dict(identity, event_id=event, operation=action,
                                   expected_rev=fields.get('rev'),
                                   document=clean(fields[key]) if key in fields else None))
    if not isinstance(result, dict) or 'status' in result:
        return failure(result.get('status') if isinstance(result, dict) else 503)
    if action == 'analyze':
        if result != {'ok': True}:
            return failure(503)
        return 200, comment_analysis.analyze(string(fields['source'], 4000), string(fields['url'], 2048))
    if type(result.get('rev')) is not int or not 0 <= result['rev'] < 2**53:
        return failure(503)
    return 200, {'rev': result['rev'], key: clean(result['document'])}


def handle(env, fields, prefix, headers, authenticate, db_client):
    try:
        remote, identity = session(env, prefix, headers, authenticate, db_client)
        return _run(remote, identity, fields, env)
    except Problem as exc:
        return 422, {'error': str(exc)}
    except SessionError as exc:
        return failure(exc.status)
    except RemoteError as exc:
        return failure(exc.code)
    except Exception:
        # RPC and model errors may contain private data.
        return failure(503)
