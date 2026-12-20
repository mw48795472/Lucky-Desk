"""Interactive, account-scoped PC worker for Luck Bunny link requests."""
import argparse
import getpass
import os
from http.client import HTTPException
from http.cookiejar import CookieJar
import json
from pathlib import Path
import re
import secrets
import subprocess
import sys
import time
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.request import build_opener, HTTPRedirectHandler, HTTPCookieProcessor, Request
import warnings

from pc_link_rules import allowed_destination


ORIGIN = 'https://lucky-desk.vercel.app'
POLL_SECONDS = 20
DEADLINE = 165  # Stay below the 3 minute heartbeat and 5 minute claim lease.
SYNC_SECONDS = 300


class WorkerError(Exception):
    """Only fixed messages and HTTP codes may be printed by this CLI."""

    def __init__(self, message, code=0):
        super().__init__(message)
        self.code = code


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _summary(analysis):
    web = analysis.get('web') or {}
    hops = web.get('hops', 0)
    provider = web.get('provider', 'source')
    result = dict(provider=provider if provider in ('duck', 'ollama', 'naver', 'source', 'directory') else 'source',
                  hops=hops if type(hops) is int and 0 <= hops <= 10 else 0)
    verified = analysis.get('verified')
    if allowed_destination(verified):
        return dict(result, state='verified', url=verified)
    if web.get('reason') in ('model_timeout', 'model_error'):
        return dict(state='error', provider=web['reason'], hops=0)
    if web.get('blocked'):
        return dict(state='error', provider='search_blocked', hops=0)
    if verified or analysis.get('links'):
        state = 'review'
    elif web.get('state') == 'error' or analysis.get('search') == 'error':
        state = 'error'
    elif analysis.get('status') == 'offline':
        state = 'offline'
    elif analysis.get('search') in ('missing', 'invalid'):
        state = 'missing'
    else:
        state = 'review'
    return dict(result, state=state)


def _explain(analysis):
    """Short reason codes for the shared worker's public log. No event text or links."""
    web = analysis.get('web') or {}
    code = lambda v: re.sub(r'[^a-z0-9_]', '', str(v).lower())[:24] if v not in (None, '') else '-'
    return ' '.join((f"original={code(analysis.get('original'))}", f"search={code(analysis.get('search'))}",
                     f"status={code(analysis.get('status'))}", f"web={code(web.get('state'))}",
                     f"reason={code(web.get('reason'))}", f"links={len(analysis.get('links') or [])}",
                     'blocked' if web.get('blocked') else ''))


def _discover(event, source_only, explain=False):
    import event_agent
    import rag
    config = event_agent.settings(SimpleNamespace(path=Path(__file__).resolve().parent / 'runtime' / 'desk.sqlite3'))
    if not explain:
        return _summary(event_agent.discover_cloud(event, config, not source_only and rag.ready()))
    try:
        analysis = event_agent.discover_cloud(event, config, not source_only and rag.ready())
    except Exception as exc:  # Report the kind of failure, never the notice.
        return dict(state='error', provider='source', hops=0, why='exception=' + type(exc).__name__)
    return dict(_summary(analysis), why=_explain(analysis).strip())


def _bounded(event, source_only, explain=False):
    # A fresh interpreter gets only the public notice, never account cookies,
    # credentials, or a database connection. Network/model time is bounded.
    command = [sys.executable, '-B', '-X', 'utf8', '-c',
               'import json, sys, pc_worker; print(json.dumps(pc_worker._discover(*json.load(sys.stdin))))']
    why = {'why': 'timeout'} if explain else {}
    try:
        out = subprocess.run(command, cwd=Path(__file__).resolve().parent, timeout=DEADLINE, check=True,
                             input=json.dumps([event, source_only, explain] if explain else [event, source_only]).encode(),
                             stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL)
        return json.loads(out.stdout)
    except subprocess.TimeoutExpired:
        return dict(state='error', provider='source' if source_only else 'model_timeout', hops=0, **why)
    except (subprocess.SubprocessError, OSError, ValueError):
        return dict(state='error', provider='source', hops=0, **({'why': 'worker_crash'} if explain else {}))


class Worker:
    def __init__(self, username, password, *, source_only=False):
        self._cookies = CookieJar()
        self._client = build_opener(NoRedirect(), HTTPCookieProcessor(self._cookies))
        self._key = secrets.token_hex(32)
        self._connected = False
        self.source_only = source_only
        self.account = None
        user = username.strip().lower()
        if not user or len(user) > 254 or not password:
            raise WorkerError('아이디 또는 이메일과 비밀번호를 확인하세요.')
        if '@' in user:
            self.request('password-login', dict(email=user, password=password))
        else:
            self.request('sign-in', dict(username=user, password=password))
        try:
            current = self.request('data').get('account')
            if not isinstance(current, str) or not (
                (not current and '@' in user) or
                (re.fullmatch(r'[a-z0-9][a-z0-9_.-]{3,31}', current) and ('@' in user or current == user))
            ):
                raise WorkerError('로그인 계정을 확인할 수 없습니다.')
            self.account = current or '@email'
        except BaseException:
            self.close()
            raise

    def request(self, op, fields=None):
        if self._client is None or op not in ('sign-in', 'password-login', 'logout', 'data', 'pc', 'mark'):
            raise WorkerError('사용할 수 없는 요청입니다.')
        headers = {'Origin': ORIGIN, 'Content-Type': 'application/json'}
        if self.account:
            headers['X-Lucky-Account'] = self.account
        request = Request(ORIGIN + '/api/cloud?op=' + op,
                          data=json.dumps(fields or {}, ensure_ascii=False).encode(), headers=headers)
        limit = 16_000_000 if op == 'data' else 256_000
        try:
            with self._client.open(request, timeout=30) as response:
                raw = response.read(limit + 1)
                if response.status != 200 or len(raw) > limit:
                    raise WorkerError('서버 응답을 확인할 수 없습니다.')
                data = json.loads(raw)
        except HTTPError as err:
            err.close()
            raise WorkerError({
                401: '로그인 정보 또는 세션을 확인하세요.',
                403: '이 계정에 작업 권한이 없습니다.',
                409: '계정, PC 또는 이벤트 상태가 바뀌었습니다. 다시 연결해 주세요.',
                429: '요청 한도에 도달했습니다. 잠시 후 다시 시도해 주세요.',
            }.get(err.code, '서버 요청에 실패했습니다.'), err.code) from None
        except (HTTPException, OSError, ValueError):
            raise WorkerError('네트워크와 서버 연결을 확인하세요.') from None
        if not isinstance(data, dict) or data.get('error'):
            raise WorkerError('서버 응답을 확인할 수 없습니다.')
        if op == 'data' and self.account and (data.get('account') or '@email') != self.account:
            raise WorkerError('로그인 계정이 바뀌었습니다.')
        return data

    def _pc(self, action, **fields):
        answer = self.request('pc', dict(action=action, worker=self._key, **fields))
        if answer.get('ok') is not True:
            raise WorkerError('PC 작업을 확인하지 못했습니다.')
        return answer

    def connect(self):
        answer = self._pc('connect')
        self._connected = True
        return answer

    def process_one(self):
        if not self._connected:
            raise WorkerError('PC를 먼저 연결하세요.')
        job = self._pc('claim')
        if set(job) == {'ok'}:
            return None
        event, job_id = job.get('event'), job.get('jobId')
        if (not isinstance(event, dict) or not isinstance(job_id, str)
                or not re.fullmatch(r'[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}', job_id)
                or not event.get('id') or event['id'] != job.get('id')):
            raise WorkerError('작업의 이벤트 정보를 확인하지 못했습니다.')
        result = _bounded(event, self.source_only)
        self._pc('complete', jobId=job_id, result=result)
        return {'id': event['id'], 'jobId': job_id, 'result': result}

    def close(self):
        if self._client is None:
            return
        try:
            if self._connected:
                try:
                    self._pc('disconnect')
                except WorkerError:
                    pass
            try:
                self.request('logout')
            except WorkerError:
                pass
        finally:
            self._cookies.clear()
            self._client = self._key = self.account = None
            self._connected = False


def sync_records(worker):
    """Sync entry records with the local dashboard and print one line."""
    import account_sync
    import desk
    if not desk.DEFAULT_DB.exists():
        print('PC 대시보드 기록이 없어 응모 기록 동기화를 건너뜁니다.')
        return
    try:
        counts = account_sync.sync(desk.Desk(), worker)
    except account_sync.SyncError as err:
        print(str(err))
        return
    except ValueError:
        print('PC 대시보드 기록을 저장하지 못했습니다.')
        return
    except WorkerError as err:
        print('응모 기록 동기화 실패 · ' + str(err))
        return
    print(f"응모 기록 동기화 완료 · PC에 반영 {counts['pulled']}건 · 웹·앱에 반영 {counts['pushed']}건")


class CloudWorker:
    """Shared worker for every account whose own PC is off. No account session."""

    def __init__(self, key):
        if not isinstance(key, str) or len(key) < 32:
            raise WorkerError('LUCKY_CLOUD_WORKER_KEY를 확인하세요.')
        self._key = key
        self._client = build_opener(NoRedirect())

    def request(self, fields):
        request = Request(ORIGIN + '/api/cloud?op=pc', data=json.dumps(fields, ensure_ascii=False).encode(),
                          headers={'Origin': ORIGIN, 'Content-Type': 'application/json',
                                   'X-Lucky-Cloud-Key': self._key})
        try:
            with self._client.open(request, timeout=30) as response:
                raw = response.read(256_001)
                if response.status != 200 or len(raw) > 256_000:
                    raise WorkerError('서버 응답을 확인할 수 없습니다.')
                data = json.loads(raw)
        except HTTPError as err:
            err.close()
            raise WorkerError({401: '클라우드 작업 키가 서버와 다릅니다.',
                               409: '작업 상태가 바뀌었습니다.'}.get(err.code, '서버 요청에 실패했습니다.'),
                              err.code) from None
        except (HTTPException, OSError, ValueError):
            raise WorkerError('네트워크와 서버 연결을 확인하세요.') from None
        if not isinstance(data, dict) or data.get('ok') is not True:
            raise WorkerError('서버 응답을 확인할 수 없습니다.')
        return data

    def process_one(self):
        job = self.request({'action': 'cloud-claim'})
        if set(job) == {'ok'}:
            return None
        event, job_id = job.get('event'), job.get('jobId')
        if (not isinstance(event, dict) or not isinstance(job_id, str)
                or not re.fullmatch(r'[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}', job_id)
                or not event.get('id') or event['id'] != job.get('id')):
            raise WorkerError('작업의 이벤트 정보를 확인하지 못했습니다.')
        result = _bounded(event, False, explain=True)
        why = result.pop('why', '')
        try:
            self.request({'action': 'cloud-complete', 'jobId': job_id, 'result': result})
        except WorkerError as err:
            if err.code != 409:  # The notice changed or the lease ran out: nothing to save.
                raise
        return dict(result, why=why, source=event.get('source', ''))


def run_cloud(minutes):
    """Process queued requests from all accounts until the time is up. Prints no event data."""
    started, done = time.monotonic(), 0
    try:
        worker = CloudWorker(os.environ.get('LUCKY_CLOUD_WORKER_KEY', ''))
        while time.monotonic() - started < minutes * 60:
            result = worker.process_one()
            if result:
                done += 1
                print('처리:', result['state'], result.get('provider', ''), result['source'], result['why'])
            else:
                time.sleep(POLL_SECONDS)
    except WorkerError as err:
        print(str(err))
        return 1
    print(f'완료: {done}건')
    return 0


def main():
    parser = argparse.ArgumentParser(description='Luck Bunny PC 응모 링크 작업')
    parser.add_argument('--once', action='store_true', help='대기 중인 작업을 최대 한 건 처리하고 종료')
    parser.add_argument('--source-only', action='store_true', help='외부 검색과 모델 없이 공지의 직접 연결만 확인')
    parser.add_argument('--sync-only', action='store_true', help='PC 대시보드와 웹·앱의 응모 기록만 한 번 동기화하고 종료')
    parser.add_argument('--no-sync', action='store_true', help='응모 기록 동기화 없이 링크 작업만 처리')
    parser.add_argument('--cloud-minutes', type=float, default=0,
                        help='공용 클라우드 작업기: LUCKY_CLOUD_WORKER_KEY로 지정한 시간 동안 모든 계정의 대기 요청 처리')
    args = parser.parse_args()
    if args.cloud_minutes > 0:
        return run_cloud(args.cloud_minutes)
    if args.sync_only:
        print('같은 계정의 웹·앱과 이 PC 대시보드의 응모 상태, 보관함, 메모를 맞춥니다.')
    else:
        print('같은 계정에서 요청한 공개 행사만 처리합니다. Ctrl+C로 연결을 종료하세요.')
    if not args.source_only and not args.sync_only:
        print('Ollama가 준비되면 공지의 공개 검색어를 검색 서비스에 전송할 수 있습니다.')
    worker = None
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', getpass.GetPassWarning)
            worker = Worker(input('아이디 또는 이메일 > '), getpass.getpass('비밀번호 > '), source_only=args.source_only)
        if not args.no_sync:
            sync_records(worker)
        if args.sync_only:
            return 0
        worker.connect()
        synced = time.monotonic()
        print('PC가 연결되었습니다. 웹이나 앱에서 목록을 새로고침하고 최종 링크 탐색을 요청하세요.')
        while True:
            job = worker.process_one()
            if job:
                problem = {'model_timeout': '탐색 시간이 초과됐습니다. Ollama에서 qwen3:4b를 먼저 실행하고 다시 요청하세요.',
                           'search_blocked': '웹 검색이 제한되었거나 검색 서비스가 응답하지 않습니다.',
                           'model_error': 'Ollama 응답을 확인하지 못했습니다. 모델과 실행 상태를 확인하세요.'}
                print(problem.get(job['result']['provider']) or {'verified': '응모 주소를 확인하고 동기화했습니다.', 'error': '공식 경로나 검색 서비스에 연결하지 못했습니다.',
                       'offline': '직접 주소를 확인하지 못했습니다. 전체 탐색에는 Ollama가 필요합니다.',
                       'review': '확인 가능한 최종 주소가 없습니다. 원문을 검토하세요.',
                       'missing': 'PC 검색 설정을 확인하세요.'}[job['result']['state']])
            if args.once:
                if not job:
                    print('대기 중인 작업이 없습니다.')
                return 0
            if not args.no_sync and time.monotonic() - synced >= SYNC_SECONDS:
                sync_records(worker)
                synced = time.monotonic()
            if not job:
                time.sleep(POLL_SECONDS)
    except (getpass.GetPassWarning, EOFError):
        print('비밀번호가 표시되지 않는 대화형 터미널에서 실행하세요.')
        return 1
    except WorkerError as err:
        print(str(err))
        return 1
    except KeyboardInterrupt:
        return 0
    finally:
        if worker:
            worker.close()


if __name__ == '__main__':
    sys.exit(main())
