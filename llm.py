"""The one place that calls a language model.

Cloudflare Workers AI is used when configured (cloud_ai.py); otherwise, or when
that call fails, the local Ollama. Local calls take turns across threads and
processes, because the dashboard and the hourly task share one GPU.
"""
from contextlib import contextmanager
import http.client
import json
import os
from pathlib import Path
import re
import threading
import time

import cloud_ai

MODEL = "qwen3:4b"
HOST, PORT = "127.0.0.1", 11434
LOCK = Path(__file__).resolve().parent / "runtime" / "ollama.lock"
# Which local model classifies notices: written by custom_model.py use.
SETTINGS = Path(__file__).resolve().parent / "runtime" / "model.json"
NAME = re.compile(r"[a-z0-9][\w.\-]{0,63}(?::[\w.\-]{1,64})?", re.I)
RETRY_SECONDS = 5  # Do not start a local retry with less time than this.
ERRORS = (ValueError, OSError, http.client.HTTPException, KeyError, TypeError, AttributeError)
_thread = threading.Lock()
_fell_back = False  # The latest Cloudflare call in this process failed over.
_chosen = (None, MODEL)  # (settings file stamp, classifier) so each event avoids a read.

try:
    import msvcrt

    def _try_lock(handle):
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)

    def _unlock(handle):
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
except ImportError:
    import fcntl

    def _try_lock(handle):
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def _unlock(handle):
        fcntl.flock(handle, fcntl.LOCK_UN)


def _open_lock():
    try:
        LOCK.parent.mkdir(exist_ok=True)
        return LOCK.open("a+b")
    except OSError:
        return None  # Read-only folder: threads still take turns.


@contextmanager
def _turn(timeout):
    """Yield the seconds left for the call. The system frees the file lock if a process dies."""
    started = time.monotonic()
    if not _thread.acquire(timeout=timeout):
        raise TimeoutError("다른 AI 작업이 끝나지 않았습니다.")
    try:
        handle, waited = _open_lock(), time.monotonic() - started > .1
        try:
            while handle:
                try:
                    _try_lock(handle)
                    break
                except OSError:
                    waited = True
                    if time.monotonic() - started >= timeout:
                        raise TimeoutError("다른 AI 작업이 끝나지 않았습니다.") from None
                    time.sleep(.2)
            try:
                yield max(1, timeout - (time.monotonic() - started)) if waited else timeout
            finally:
                if handle:
                    _unlock(handle)
        finally:
            if handle:
                handle.close()
    finally:
        _thread.release()


def request(path, data=None, timeout=2):
    """One raw request to the local Ollama API."""
    conn = http.client.HTTPConnection(HOST, PORT, timeout=timeout)
    try:
        conn.request("POST" if data else "GET", path,
                     json.dumps(data, ensure_ascii=False).encode() if data else None,
                     {"Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError(f"Ollama HTTP {response.status}. ollama list로 모델 이름을 확인하세요.")
        return json.loads(response.read(1_000_000))
    finally:
        conn.close()


def classifier():
    """The local model that classifies notices: a custom one built by custom_model.py, else MODEL."""
    global _chosen
    try:
        stat = os.stat(SETTINGS)
        stamp = (stat.st_mtime_ns, stat.st_size)
    except OSError:
        return MODEL
    if stamp != _chosen[0]:
        try:
            name = json.loads(SETTINGS.read_text(encoding="utf-8")).get("classifier")
        except (OSError, ValueError, AttributeError):
            name = None
        _chosen = (stamp, name if isinstance(name, str) and NAME.fullmatch(name) else MODEL)
    return _chosen[1]


def _local(body, timeout):
    with _turn(timeout) as left:
        return request("/api/chat", body, left)


def chat(body, timeout=120, *, local=False):
    """Run an Ollama /api/chat body and return an Ollama-style result.

    ``timeout`` covers waiting for a turn and any retry. If the local retry fails
    too, the Cloudflare error is raised, since that is the configured service.
    Another model than MODEL, such as a custom one, exists only on this PC, and
    ``local`` keeps a comparison on this PC too.
    """
    global _fell_back
    if local or body.get("model", MODEL) != MODEL or not cloud_ai.configured():
        return _local(body, timeout)
    started = time.monotonic()
    try:
        result = dict(message=cloud_ai.chat(body, timeout), done=True)
        _fell_back = False
        return result
    except ERRORS as exc:
        left = timeout - (time.monotonic() - started)
        if left < RETRY_SECONDS:
            raise
        try:
            result = _local(body, left)
        except ERRORS:
            raise exc from None
        print(f"Workers AI failed ({type(exc).__name__}); used local {MODEL}.", flush=True)
        _fell_back = True
        return result


def models():
    """Names of the installed local models, also without the default :latest tag."""
    names = set()
    for item in request("/api/tags")["models"]:
        name = item.get("name", "")
        names.add(name)
        if name.endswith(":latest"):
            names.add(name[:-len(":latest")])
    return names


def installed(name=MODEL):
    try:
        return name in models()
    except ERRORS:
        return False


def ready():
    return cloud_ai.configured() or installed()


def describe():
    """What the dashboard shows. No network request, account or token."""
    found = cloud_ai.settings()
    custom = classifier()
    extra = f" · 조건 분류 {custom} (이 PC)" if custom != MODEL else ""
    if not found:
        return dict(backend="local", label=f"{MODEL} · 이 PC{extra}")
    name = found[2].rsplit("/", 1)[-1]
    if _fell_back:
        return dict(backend="fallback", label=f"{MODEL} · 이 PC (Cloudflare 실패로 전환){extra}")
    return dict(backend="cloud", label=f"{name} · Cloudflare{extra}")
