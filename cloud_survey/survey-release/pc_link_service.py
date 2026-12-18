"""Private, separately authenticated PC queue. Never modify shared owner jobs."""
import hashlib
import re

from cloud_store import RemoteError
from member_session import SessionError, session
from pc_link_rules import allowed_destination


RPC = '/rest/v1/rpc/lucky_pc_links'
MESSAGES = {
    401: '로그인 후 다시 시도해 주세요.',
    403: '이 계정의 PC 작업을 확인할 수 없습니다.',
    409: 'PC 연결이나 행사 정보가 바뀌었습니다. 새로고침 후 다시 시도하세요.',
    422: '현재 탐색 가능한 행사와 주소를 확인하세요.',
    429: 'PC 작업 요청 한도에 도달했습니다. 잠시 후 다시 시도하세요.',
    503: 'PC 작업 서버에 연결할 수 없습니다.',
}
STATES = ('verified', 'review', 'missing', 'error', 'offline')
WORKER = ('connect', 'disconnect', 'claim', 'complete')


def error(status):
    if type(status) is not int or status not in MESSAGES:
        status = 503
    return status, {'error': MESSAGES[status]}


def valid_result(result):
    if not isinstance(result, dict) or result.keys() - {'state', 'url', 'provider', 'hops'}:
        return False
    state = result.get('state')
    provider, hops = result.get('provider', 'source'), result.get('hops', 0)
    if (state not in STATES or not isinstance(provider, str)
            or not re.fullmatch(r'[a-z0-9_-]{1,32}', provider) or type(hops) is not int or not 0 <= hops <= 10):
        return False
    return allowed_destination(result.get('url')) if state == 'verified' else 'url' not in result


def arguments(fields):
    if not isinstance(fields, dict):
        return None
    op = fields.get('action')
    if op == 'queue':
        key = fields.get('id')
        if (set(fields) == {'action', 'id'} and isinstance(key, str)
                and re.fullmatch(r'[A-Za-z0-9_.:-]{1,128}', key)):
            return dict(operation=op, event_id=key)
        return None
    worker = fields.get('worker')
    if op not in WORKER or not isinstance(worker, str) or not re.fullmatch('[0-9a-f]{64}', worker):
        return None
    args = dict(operation=op, worker_key=hashlib.sha256(worker.encode('ascii')).hexdigest())
    if op == 'complete':
        job = fields.get('jobId')
        if (set(fields) != {'action', 'worker', 'jobId', 'result'} or not isinstance(job, str)
                or not re.fullmatch(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}', job)
                or not valid_result(fields.get('result'))):
            return None
        args.update(job_id=job, result=fields['result'])
    elif set(fields) != {'action', 'worker'}:
        return None
    return args


def handle(env, fields, prefix, headers, authenticate, db_client):
    try:
        db, identity = session(env, prefix, headers, authenticate, db_client)
        args = arguments(fields)
        if not args:
            return error(422)
        response = db.post(RPC, {**identity, **args})
        if not isinstance(response, dict) or response.get('ok') is not True:
            return error(response.get('status') if isinstance(response, dict) else 503)
        return 200, response
    except SessionError as exc:
        return error(exc.status)
    except RemoteError as exc:
        return error(exc.code)
    except Exception:
        return error(503)


def attach(data, env, prefix, headers, authenticate, db_client):
    """Enrich an authenticated snapshot only. A PC outage must not block normal login."""
    if not isinstance(data, dict) or not isinstance(data.get('events'), list) or 'account' not in data:
        return
    actor = data.get('account') or '@email'
    if env.get('HTTP_X_LUCKY_ACCOUNT', actor) != actor:
        return
    try:
        db, identity = session(dict(env, HTTP_X_LUCKY_ACCOUNT=actor), prefix, headers, authenticate, db_client)
        status = db.post(RPC, dict(identity, operation='list'))
        if not isinstance(status, dict) or not isinstance(status.get('jobs'), list):
            return
        if not (status.get('lastSeen') or status['jobs'] or status.get('connected')):
            return
        events = {e['id']: e for e in data['events'] if isinstance(e, dict) and 'id' in e}
        jobs, updates = [], []
        for item in status['jobs']:
            event = events.get(item['id'])
            if not event or event.get('closed') or event.get('source') not in ('프리티켓', '이벤트하우스'):
                continue
            url = item.get('url')
            if url and not allowed_destination(url):
                continue
            if event.get('directKind') == 'saved':
                continue
            jobs.append(item)
            if url:
                updates.append((event, url))
        data['pcLinks'] = dict(connected=status.get('connected') is True,
                               lastSeen=status.get('lastSeen'), jobs=jobs)
        for event, url in updates:
            event.update(directUrl=url, directKind='pc')
    except Exception:
        # Never return database errors or degrade unrelated account features.
        return
