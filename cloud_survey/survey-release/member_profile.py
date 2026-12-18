"""Private contact card. No profile fields are attached to the feed or AI requests."""
import re
import unicodedata

from cloud_store import RemoteError
from member_session import SessionError, session


RPC = '/rest/v1/rpc/lucky_profile'
MESSAGES = {
    401: '로그인 후 다시 시도해 주세요.',
    403: '현재 계정에서 내 정보를 확인할 수 없습니다.',
    409: '계정이 바뀌었거나 다른 기기에서 수정했어요. 내 정보를 다시 불러와 주세요.',
    422: '이름과 전화번호를 확인해 주세요.',
    503: '내 정보에 연결할 수 없어요. 잠시 후 다시 시도해 주세요.',
}


def contact(name, phone):
    if not isinstance(name, str) or not isinstance(phone, str) or len(name) > 160 or len(phone) > 24:
        raise ValueError
    name = unicodedata.normalize('NFC', name).strip(' ')
    if name and (len(name) > 40 or not any(c.isalpha() for c in name)
                 or any(unicodedata.category(c)[0] not in 'LM' and c not in " -'’·." for c in name)):
        raise ValueError
    if not re.fullmatch(r'[0-9 -]*', phone):
        raise ValueError
    digits = phone.replace(' ', '').replace('-', '')
    if phone.strip(' ') and not re.fullmatch(r'0[0-9]{8,10}', digits):
        raise ValueError
    return name, digits


def _error(code):
    if type(code) is not int or code not in MESSAGES:
        code = 503
    return code, {'error': MESSAGES[code]}


def handle(env, fields, prefix, headers, authenticate, db_client):
    try:
        remote, identity = session(env, prefix, headers, authenticate, db_client)
        if fields == {'action': 'load'}:
            payload = dict(identity, operation='load')
        elif (isinstance(fields, dict) and fields.get('action') == 'save'
              and set(fields) == {'action', 'rev', 'name', 'phone'}
              and type(fields['rev']) is int and 0 <= fields['rev'] < 2**53 - 1):
            try:
                name, phone = contact(fields['name'], fields['phone'])
            except ValueError:
                return _error(422)
            payload = dict(identity, operation='save', expected_rev=fields['rev'],
                           full_name=name, phone_number=phone)
        else:
            return _error(422)
        result = remote.post(RPC, payload)
        if not isinstance(result, dict):
            return _error(503)
        if 'status' in result:
            return _error(result['status'])
        rev = result.get('rev')
        if type(rev) is not int or not 0 <= rev < 2**53:
            return _error(503)
        name, phone = contact(result['name'], result['phone'])
        return 200, {'name': name, 'phone': phone, 'rev': rev}
    except SessionError as exc:
        return _error(exc.status)
    except RemoteError as exc:
        return _error(exc.code)
    except Exception:
        # RPC errors can contain the complete record. Never echo or log them.
        return _error(503)
