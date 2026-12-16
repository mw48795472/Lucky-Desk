"""Optional single-owner sign-in for the loopback server. No provider tokens on disk."""
from base64 import b64encode, urlsafe_b64encode
from hashlib import sha256
from http.cookies import SimpleCookie
import re
from secrets import compare_digest, token_urlsafe
from threading import Lock
from time import monotonic
from urllib.parse import parse_qs, urlencode, urlsplit

from social import GRAPH, PLATFORMS, request_json


PROVIDERS = {
    "naver": ("https://nid.naver.com/oauth2.0/authorize", "nid.naver.com", "/oauth2.0/token",
              "openapi.naver.com", "/v1/nid/me"),
    "kakao": ("https://kauth.kakao.com/oauth/authorize", "kauth.kakao.com", "/oauth/token",
              "kapi.kakao.com", "/v2/user/me"),
    "facebook": (f"https://www.facebook.com/{GRAPH}/dialog/oauth", "graph.facebook.com",
                 f"/{GRAPH}/oauth/access_token", "graph.facebook.com", f"/{GRAPH}/me?fields=id"),
    "x": ("https://x.com/i/oauth2/authorize", "api.x.com", "/2/oauth2/token", "api.x.com", "/2/users/me"),
}


def cookie(headers, name):
    try:
        values = SimpleCookie(headers.get("Cookie", ""))
        return values[name].value if name in values else ""
    except (ValueError, KeyError):
        return ""


def set_cookie(name, value, seconds):
    return f"{name}={value}; Path=/; HttpOnly; SameSite=Lax; Max-Age={seconds}"


def configured(config, port):
    cfg = config.get("login", {})
    if not cfg or cfg.get("enabled") is False:
        return None
    if (cfg.get("enabled") is not True or cfg.get("provider") not in tuple(PROVIDERS)
            or not all(isinstance(cfg.get(k), str) and cfg[k].strip() for k in ("client_id", "client_secret"))
            or not isinstance(cfg.get("owner_id", ""), str)):
        raise ValueError("로그인 설정을 확인하세요. 잘못된 설정으로 서버를 열 수 없습니다.")
    return Login(cfg, port)


class Login:
    def __init__(self, cfg, port):
        self.cfg = cfg
        self.provider = cfg["provider"]
        self.name = "카카오" if self.provider == "kakao" else PLATFORMS[self.provider][0]
        self.origin = f"http://127.0.0.1:{port}"
        self.callback = "/oauth/callback/" + self.provider
        self.pending = {}
        self.sessions = {}
        self.lock = Lock()
        self.stop_key = token_urlsafe(32)

    def start(self):
        browser, state, verifier = [token_urlsafe(32) for _ in range(3)]
        params = dict(client_id=self.cfg["client_id"], redirect_uri=self.origin + self.callback,
                      response_type="code", state=state)
        if self.provider == "x":
            challenge = urlsafe_b64encode(sha256(verifier.encode()).digest()).decode().rstrip("=")
            params.update(scope="tweet.read users.read", code_challenge=challenge, code_challenge_method="S256")
        with self.lock:
            self.pending = {k: v for k, v in self.pending.items() if v[0] > monotonic()}
            if len(self.pending) >= 32:
                self.pending.pop(next(iter(self.pending)))
            self.pending[browser] = (monotonic() + 300, state, verifier)
        return PROVIDERS[self.provider][0] + "?" + urlencode(params), set_cookie("ld_flow", browser, 300)

    def identity(self, code, state, verifier):
        _, host, path, profile_host, profile_path = PROVIDERS[self.provider]
        client, secret = self.cfg["client_id"], self.cfg["client_secret"]
        form = dict(code=code, client_id=client, redirect_uri=self.origin + self.callback,
                    grant_type="authorization_code")
        auth = ""
        if self.provider == "x":
            auth = "Basic " + b64encode(f"{client}:{secret}".encode()).decode()
            form["code_verifier"] = verifier
        else:
            form["client_secret"] = secret
        if self.provider == "naver":
            form["state"] = state
        token = request_json(host, path, form=form, authorization=auth)["access_token"]
        if not isinstance(token, str) or not token:
            raise ValueError
        profile = request_json(profile_host, profile_path, bearer=token)
        if self.provider == "naver":
            profile = profile["response"]
        if self.provider == "x":
            profile = profile["data"]
        owner = profile["id"]
        if type(owner) not in (int, str) or not re.fullmatch(r"[A-Za-z0-9_+=/-]{1,255}", str(owner)):
            raise ValueError
        return str(owner)

    def finish(self, path, headers):
        parts = urlsplit(path)
        values = parse_qs(parts.query, max_num_fields=10)
        with self.lock:
            pending = self.pending.pop(cookie(headers, "ld_flow"), None)
        if (parts.path != self.callback or not pending or pending[0] <= monotonic()
                or values.get("state") != [pending[1]] or len(values.get("code", [])) != 1 or "error" in values):
            raise ValueError
        ident = self.identity(values["code"][0], pending[1], pending[2])
        owner = self.cfg.get("owner_id")
        if not owner:
            return ident, None  # Enrollment never grants access, even on the first login.
        if not compare_digest(ident, owner):
            raise ValueError
        session = token_urlsafe(32)
        with self.lock:
            self.sessions = {k: v for k, v in self.sessions.items() if v > monotonic()}
            self.sessions[session] = monotonic() + 28800
        return None, set_cookie("ld_session", session, 28800)

    def authorized(self, headers):
        with self.lock:
            return self.sessions.get(cookie(headers, "ld_session"), 0) > monotonic()

    def logout(self, headers):
        with self.lock:
            self.sessions.pop(cookie(headers, "ld_session"), None)
        return set_cookie("ld_session", "", 0)
