"""Open the web app signed in from the Android app with a one-time code.

issue  (app, member session):  POST /api/cloud?op=web-handoff {"action":"issue"}
redeem (browser, no session):   POST /api/cloud?op=web-handoff {"action":"redeem","code":"..."}

The code travels in the URL fragment of /handoff, so it never reaches server
logs or a Referer. Only its digest is stored; it expires in 60 seconds and
works once. On a successful redeem the private handler signs the browser in
with its existing login code through ``start_session(username)``.
"""
import hashlib
import re
import secrets

import accounts
from cloud_store import RemoteError
from member_session import SessionError, session

RPC = '/rest/v1/rpc/lucky_web_handoff'
TTL = 60
CODE = re.compile(r'[A-Za-z0-9_-]{43}')
MESSAGES = {
    401: '연결 코드가 만료됐거나 이미 사용됐어요. 앱에서 다시 열어 주세요.',
    403: '이 계정은 웹에서 직접 로그인해 주세요.',
    422: '잘못된 요청입니다.',
    429: '잠시 후 다시 시도해 주세요.',
    503: '웹 연결을 처리할 수 없어요. 잠시 후 다시 시도해 주세요.',
}


def _error(code):
    if type(code) is not int or code not in MESSAGES:
        code = 503
    return code, {'error': MESSAGES[code]}


def _digest(code):
    return hashlib.sha256(code.encode()).hexdigest()


def issue(env, fields, prefix, headers, authenticate, db_client):
    """The app asks for a code with its member session cookie."""
    if fields != {'action': 'issue'}:
        return _error(422)
    try:
        remote, identity = session(env, prefix, headers, authenticate, db_client)
        if identity['sid'] is None:
            return _error(403)
        code = secrets.token_urlsafe(32)
        result = remote.post(RPC, dict(identity, operation='issue', code_digest=_digest(code)))
        if not isinstance(result, dict) or result.get('ok') is not True:
            return _error(result.get('status') if isinstance(result, dict) else 503)
        return 200, {'code': code, 'expires': TTL}
    except SessionError as exc:
        return _error(exc.status)
    except RemoteError as exc:
        return _error(exc.code)
    except Exception:
        return _error(503)


def redeem(fields, db_client, start_session):
    """The /handoff page posts the code. Returns (status, body, set_cookie_headers)."""
    if (not isinstance(fields, dict) or set(fields) != {'action', 'code'} or fields['action'] != 'redeem'
            or not isinstance(fields['code'], str) or not CODE.fullmatch(fields['code'])):
        return (*_error(422), [])
    try:
        result = db_client().post(RPC, dict(sid=None, actor=None, guard=accounts.mac('lucky.accounts.rpc.v1'),
                                            operation='redeem', code_digest=_digest(fields['code'])))
        if not isinstance(result, dict) or 'status' in result:
            return (*_error(result.get('status') if isinstance(result, dict) else 503), [])
        name = result.get('account')
        if not isinstance(name, str) or not re.fullmatch(r'[a-z0-9][a-z0-9_.-]{3,31}', name):
            return (*_error(503), [])
        # The private login code checks suspension and creates the session cookie.
        cookies = start_session(name)
        if not cookies:
            return (*_error(401), [])
        # The web client keeps the account name for X-Lucky-Account, as after a normal login.
        return 200, {'ok': True, 'account': name}, list(cookies)
    except RemoteError as exc:
        return (*_error(exc.code), [])
    except Exception:
        return (*_error(503), [])


def handle(env, fields, prefix, headers, authenticate, db_client, start_session=None):
    """Dispatch both actions. Without start_session a redeem is refused."""
    if isinstance(fields, dict) and fields.get('action') == 'redeem':
        if start_session is None:
            return (*_error(503), [])
        return redeem(fields, db_client, start_session)
    return (*issue(env, fields, prefix, headers, authenticate, db_client), [])
