"""Connect the Instagram professional account Luck Bunny reads with, through Facebook Login on this PC.

Only the dashboard can start a connection, and each start is good for one return within 10 minutes.
The app secret and the long-lived user token stay in runtime/social.json: the browser never gets them.
"""
from datetime import date, timedelta
import re
from secrets import token_urlsafe
from threading import Lock
from time import monotonic
from urllib.parse import parse_qs, urlencode, urlsplit

from collect import now
import social

CALLBACK = "/oauth/meta/callback"
DIALOG = f"https://www.facebook.com/{social.GRAPH}/dialog/oauth"
# Business Discovery reads with instagram_basic, instagram_manage_insights and pages_read_engagement.
# pages_show_list and business_management find the Page, also one in a business portfolio, that carries
# the Instagram account.
SCOPES = ("instagram_basic", "instagram_manage_insights", "pages_show_list", "pages_read_engagement",
          "business_management")
WAIT = 600
APP_ID = re.compile(r"[0-9]{5,30}")
SECRET = re.compile(r"[0-9A-Za-z]{16,64}")
TOKEN = re.compile(r"[\x21-\x7e]{8,4096}")
USERNAME = re.compile(r"[A-Za-z0-9_.]{1,30}")
LINK = ("ig_user_id", "username", "page", "token", "expires", "connected")


def redirect(port):
    # Facebook Login lets an app in development mode return to http://localhost without HTTPS.
    return f"http://localhost:{port}{CALLBACK}"


def app(config):
    """The Meta app's settings when its ID and secret are there, else None."""
    m = config.get("meta") or {}
    if APP_ID.fullmatch(str(m.get("app_id", ""))) and SECRET.fullmatch(str(m.get("app_secret", ""))):
        return m
    return None


def _token(result):
    token = result.get("access_token")
    if not isinstance(token, str) or not TOKEN.fullmatch(token):
        raise ValueError("Facebook에서 토큰을 받지 못했어요.")
    return token


class Connect:
    def __init__(self, path=None):
        self._path = path
        self.lock = Lock()
        self.pending = {}  # state -> (deadline, the dashboard address to return to)
        self.choice = None  # (deadline, token, expires, accounts) while several accounts wait for a pick
        self.notice = ""

    @property
    def path(self):
        return self._path or social.CONFIG

    def save_app(self, fields):
        app_id, secret, config_id = fields.get("appId"), fields.get("appSecret", ""), fields.get("configId", "")
        if not all(isinstance(v, str) for v in (app_id, secret, config_id)):
            raise ValueError("잘못된 요청입니다.")
        app_id, secret, config_id = app_id.strip(), secret.strip(), config_id.strip()
        config = social.settings(self.path)
        m = dict(config.get("meta") or {})
        if not APP_ID.fullmatch(app_id):
            raise ValueError("앱 ID는 Meta 앱 대시보드의 숫자 ID를 넣어 주세요.")
        if not secret and m.get("app_id") == app_id and m.get("app_secret"):
            secret = m["app_secret"]  # Left empty: keep the saved one.
        if not SECRET.fullmatch(secret):
            raise ValueError("앱 시크릿은 앱 설정 > 기본의 '앱 시크릿 코드'를 넣어 주세요.")
        if config_id and not APP_ID.fullmatch(config_id):
            raise ValueError("로그인 구성 ID는 숫자로만 넣어 주세요.")
        if m.get("app_id") and m["app_id"] != app_id:
            for key in LINK:  # A token belongs to the app that issued it.
                m.pop(key, None)
        m.update(app_id=app_id, app_secret=secret)
        if config_id:
            m["config_id"] = config_id
        else:
            m.pop("config_id", None)
        config["meta"] = m
        social.write_settings(self.path, config)

    def start(self, port, origin):
        """The Facebook Login address for a button the dashboard pressed."""
        m = app(social.settings(self.path))
        if not m:
            raise ValueError("Meta 앱 ID와 앱 시크릿을 먼저 저장해 주세요.")
        state = token_urlsafe(32)
        with self.lock:
            self.pending = {k: v for k, v in self.pending.items() if v[0] > monotonic()}
            while len(self.pending) >= 8:
                self.pending.pop(next(iter(self.pending)))
            self.pending[state] = (monotonic() + WAIT, origin)
            self.notice = ""
        params = dict(client_id=m["app_id"], redirect_uri=redirect(port), state=state, response_type="code")
        if m.get("config_id"):
            params["config_id"] = m["config_id"]  # Facebook Login for Business: the configuration names the permissions.
        else:
            params["scope"] = ",".join(SCOPES)
        return DIALOG + "?" + urlencode(params)

    def finish(self, path, port, fallback):
        """Handle the return from Facebook and say where to go. Never raises: the dashboard shows the notice."""
        values = parse_qs(urlsplit(path).query, max_num_fields=10)
        state = values.get("state", [])
        with self.lock:
            pending = self.pending.pop(state[0], None) if len(state) == 1 else None
        if not pending or pending[0] <= monotonic():
            self.notice = "연결 시간이 지났거나 다른 곳에서 온 요청이에요. 연결 버튼을 다시 눌러 주세요."
            return fallback
        if "error" in values:
            self.notice = ("Facebook 연결을 취소했어요." if values["error"] == ["access_denied"]
                           else "Facebook에서 연결을 허용하지 않았어요. 앱 설정을 확인해 주세요.")
            return pending[1]
        code = values.get("code", [])
        if len(code) != 1 or not 1 <= len(code[0]) <= 2048:
            self.notice = "Facebook에서 연결 코드를 받지 못했어요. 다시 시도해 주세요."
            return pending[1]
        try:
            self.connect(code[0], port)
        except ValueError as error:
            self.notice = str(error)
        except Exception:
            self.notice = "Facebook 연결을 마치지 못했어요. 인터넷 연결과 앱 설정을 확인해 주세요."
        return pending[1]

    def connect(self, code, port):
        m = app(social.settings(self.path))
        if not m:
            raise ValueError("Meta 앱 ID와 앱 시크릿을 먼저 저장해 주세요.")
        keys = dict(client_id=m["app_id"], client_secret=m["app_secret"])
        try:
            short = _token(social.request_json("graph.facebook.com", f"/{social.GRAPH}/oauth/access_token?"
                                               + urlencode(dict(keys, redirect_uri=redirect(port), code=code))))
            result = social.request_json("graph.facebook.com", f"/{social.GRAPH}/oauth/access_token?"
                                         + urlencode(dict(keys, grant_type="fb_exchange_token", fb_exchange_token=short)))
            token = _token(result)
        except ValueError:
            raise ValueError("Facebook에서 토큰을 받지 못했어요. 앱 시크릿과 리디렉션 주소를 확인해 주세요.") from None
        seconds = result.get("expires_in")
        expires = ((now() + timedelta(seconds=seconds)).date().isoformat()
                   if type(seconds) is int and 0 < seconds < 10 ** 9 else "")
        accounts = self.accounts(token)
        if not accounts:
            raise ValueError("인스타그램 프로페셔널 계정이 연결된 페이스북 페이지를 찾지 못했어요. "
                             "페이지 설정에서 인스타그램 계정을 연결하고, 로그인할 때 그 페이지를 선택해 주세요.")
        if len(accounts) == 1:
            return self.save(token, expires, accounts[0])
        with self.lock:
            self.choice = (monotonic() + WAIT, token, expires, accounts)
        self.notice = "연결할 인스타그램 계정을 골라 주세요."

    def accounts(self, token):
        """Instagram professional accounts on the Pages the person granted."""
        path = f"/{social.GRAPH}/me/accounts?" + urlencode(
            {"fields": "name,instagram_business_account{id,username}", "limit": 100})
        try:
            rows = social.request_json("graph.facebook.com", path, bearer=token).get("data")
        except ValueError:
            raise ValueError("페이스북 페이지 목록을 읽지 못했어요. 로그인할 때 페이지 권한을 허용해 주세요.") from None
        found = {}
        for page in rows if isinstance(rows, list) else []:
            ig = page.get("instagram_business_account") if isinstance(page, dict) else None
            if (isinstance(ig, dict) and re.fullmatch(r"[0-9]{1,30}", str(ig.get("id", "")))
                    and USERNAME.fullmatch(str(ig.get("username", "")))):
                found.setdefault(str(ig["id"]), dict(id=str(ig["id"]), username=ig["username"],
                                                     page=str(page.get("name") or "")[:100]))
        return list(found.values())[:20]

    def save(self, token, expires, account):
        config = social.settings(self.path)
        m = dict(config.get("meta") or {})
        m.update(ig_user_id=account["id"], username=account["username"], page=account["page"], token=token,
                 expires=expires, connected=now().date().isoformat())
        config["meta"] = m
        # Instagram feeds keep no token of their own from now on and follow this connection.
        for f in config.get("feeds", []):
            if isinstance(f, dict) and f.get("provider") == "instagram":
                f.pop("token", None)
                f.pop("ig_user_id", None)
        social.configured_feeds(config)  # validate before writing
        social.write_settings(self.path, config)
        with self.lock:
            self.choice = None
        self.notice = f"@{account['username']} 계정을 연결했어요."

    def pick(self, ident):
        with self.lock:
            choice = self.choice if self.choice and self.choice[0] > monotonic() else None
        account = next((a for a in choice[3] if a["id"] == ident), None) if choice else None
        if not account:
            raise ValueError("고를 시간이 지났어요. Facebook 연결을 다시 눌러 주세요.")
        self.save(choice[1], choice[2], account)

    def forget(self):
        """Remove the token from this PC. The app's ID and secret stay for the next connection."""
        config = social.settings(self.path)
        m = dict(config.get("meta") or {})
        for key in LINK:
            m.pop(key, None)
        config["meta"] = m
        social.write_settings(self.path, config)
        with self.lock:
            self.choice = None
        self.notice = "연결을 끊고 이 PC에서 토큰을 지웠어요. Facebook 설정 > 비즈니스 통합에서 앱 권한도 지울 수 있어요."

    def status(self, port, today=None):
        """What the dashboard shows. Never the secret or the token."""
        config = social.settings(self.path)
        m = config.get("meta") or {}
        base = social.meta_base(config)
        with self.lock:
            choice = self.choice if self.choice and self.choice[0] > monotonic() else None
            notice, self.notice = self.notice, ""
        connected = None
        if base:
            left = None
            try:
                left = (date.fromisoformat(m["expires"]) - (today or now().date())).days if m.get("expires") else None
            except (TypeError, ValueError):
                pass
            connected = dict(username=str(m.get("username", "")), page=str(m.get("page", "")),
                             expires=str(m.get("expires", "")), days=left, since=str(m.get("connected", "")))
        feeds = [f for f in config.get("feeds", []) if isinstance(f, dict) and f.get("provider") == "instagram"]
        ready = app(config)
        return dict(app=bool(ready), appId=str(m.get("app_id", "")) if ready else "",
                    configId=str(m.get("config_id", "")) if ready else "", redirect=redirect(port), connected=connected,
                    manual=bool(not base and social.instagram_base(config)),
                    feeds=sum(f.get("enabled") is True for f in feeds),
                    choices=[dict(id=a["id"], username=a["username"], page=a["page"]) for a in choice[3]] if choice else [],
                    notice=notice)


CONNECT = Connect()
