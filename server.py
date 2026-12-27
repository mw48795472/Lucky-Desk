"""Single user loopback web application. Start with python server.py --open."""
import argparse
from html import escape
from http.client import HTTPException, HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import threading
import time
import webbrowser
from urllib.parse import urlsplit

from collect import METHODS, now
from desk import Desk, encode
import llm
import rag
import signin
import social
import event_agent
import destinations
import survey
import auto_entry
import sns_discovery
import hashtags
import meta_connect

ROOT = Path(__file__).resolve().parent
TYPES = {"/": "text/html; charset=utf-8", "/app.js": "text/javascript; charset=utf-8",
         "/style.css": "text/css; charset=utf-8", "/icon.svg": "image/svg+xml",
         "/luck-bunny.png": "image/png",
         "/lucky.png": "image/png", "/usagi.png": "image/png",
         "/social.js": "text/javascript; charset=utf-8",
         "/insights.js": "text/javascript; charset=utf-8", "/insights.css": "text/css; charset=utf-8",
         "/survey.js": "text/javascript; charset=utf-8", "/entry.js": "text/javascript; charset=utf-8", "/results.js": "text/javascript; charset=utf-8", "/platforms.js": "text/javascript; charset=utf-8", "/survey.css": "text/css; charset=utf-8",
         "/agent.js": "text/javascript; charset=utf-8", "/agent.css": "text/css; charset=utf-8"}
HTML = "text/html; charset=utf-8"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def respond(self, content, status=200, mime="application/json; charset=utf-8", *, cookie=None, location=None):
        if not isinstance(content, bytes):
            content = encode(content).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        if cookie:
            self.send_header("Set-Cookie", cookie)
        if location:
            self.send_header("Location", location)
        self.send_header("Cache-Control", "private, max-age=86400" if mime == "image/png" else "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy", "default-src 'self'; object-src 'none'; base-uri 'none'; "
                         "form-action 'self'; frame-ancestors 'none'; img-src 'self' data:")
        self.end_headers()
        try:
            self.wfile.write(content)
        except (ConnectionResetError, BrokenPipeError, ConnectionAbortedError):
            pass

    def allowed(self):
        host = self.headers.get("Host")
        if host not in {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}:
            return False
        login = getattr(self.server, "login", None)
        if self.command == "GET" and (self.path == "/" or self.path.partition("?")[0] == meta_connect.CALLBACK or
                (login and self.path.partition("?")[0] == login.callback)):
            return True  # Facebook's return carries the state that only the dashboard could start.
        return (self.headers.get("Origin", "http://" + host) == "http://" + host
                and self.headers.get("Sec-Fetch-Site") in (None, "none", "same-origin"))

    def login_page(self, login, message=""):
        page = f"""<!doctype html><html lang="ko"><meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <title>Luck Bunny 로그인</title><link rel="icon" href="/icon.svg"><link rel="stylesheet" href="/style.css">
        <main class="signIn"><img src="/luck-bunny.png" alt="" width="48"><h1>Luck Bunny</h1>
        <p>{escape(message or "등록한 계정으로 로그인해 주세요.")}</p>
        <a class="primary" href="/oauth/start">{login.name} 로그인</a></main></html>"""
        return self.respond(page.encode(), mime=HTML)

    def do_GET(self):
        if not self.allowed():
            return self.respond({}, 403)
        login = getattr(self.server, "login", None)
        if self.path.partition("?")[0] == meta_connect.CALLBACK:
            port = self.server.server_port
            back = meta_connect.CONNECT.finish(self.path, port, login.origin if login else f"http://127.0.0.1:{port}")
            self.server.db.load_social()
            return self.respond(b"", 303, location=back + "/#sns/setup")
        if login:
            if self.headers["Host"] != urlsplit(login.origin).netloc:
                if self.path == "/":
                    return self.respond(b"", 303, location=login.origin + "/")
                return self.respond({}, 403)
            if self.path == "/oauth/start":
                location, cookie = login.start()
                return self.respond(b"", 303, cookie=cookie, location=location)
            if self.path.partition("?")[0] == login.callback:
                try:
                    ident, cookie = login.finish(self.path, self.headers)
                except Exception:
                    return self.login_page(login, "로그인을 완료하지 못했어요. 계정과 앱 설정을 확인하세요.")
                if ident:
                    return self.login_page(login, f"본인 ID {ident} 를 social.json의 owner_id에 지정하고 서버를 다시 시작하세요.")
                return self.respond(b"", 303, location="/", cookie=cookie)
            if self.path == "/" and not login.authorized(self.headers):
                return self.login_page(login)
            if self.path not in TYPES and self.path != "/api/health" and not login.authorized(self.headers):
                return self.respond({"error": "로그인이 필요합니다."}, 401)
        if self.path in TYPES:
            file = ROOT / "static" / ("index.html" if self.path == "/" else self.path[1:])
            return self.respond(file.read_bytes(), mime=TYPES[self.path])
        if self.path == "/api/health":
            return self.respond({"app": "LuckyDesk"})
        if self.path == "/api/status":
            return self.respond(self.server.db.status())
        if self.path == "/api/agent":
            return self.respond(event_agent.status(self.server.db))
        if self.path == "/api/data":
            db = self.server.db
            board, watch = db.dashboard(), db.watchlist()
            ask = sns_discovery.ask(board["events"], [*watch, *(n.split(" · ", 1)[-1] for n in db.social_feeds)],
                                    [pair[1] for pair in db.social_feeds.values()], instagram=db.instagram)
            return self.respond(dict(**board, feeds=db.feeds(), officialPages=destinations.PAGES,
                                     watch=watch, snsAsk=ask, socialFeeds=list(db.social_feeds),
                                     socialError=db.social_error, login=login.name if login else "",
                                     today=now().date().isoformat(), methods=METHODS,
                                     ai=llm.describe()))
        if self.path == "/connect":
            guide = escape((ROOT / "SOCIAL.md").read_text(encoding="utf-8"))
            page = ('<!doctype html><html lang="ko"><meta charset="utf-8">'
                    '<meta name="viewport" content="width=device-width,initial-scale=1">'
                    '<title>Luck Bunny · SNS 설정 안내</title><link rel="icon" href="/icon.svg"><link rel="stylesheet" href="/style.css">'
                    '<main class="guide"><a href="/#sns">← SNS 연결</a>')
            for line in guide.splitlines():
                if line.startswith("# "):
                    page += f"<h1>{line[2:]}</h1>"
                elif line.startswith("## "):
                    page += f"<h2>{line[3:]}</h2>"
                elif line.strip().startswith("https://"):
                    page += f'<a href="{line.strip()}" target="_blank" rel="noopener noreferrer">{line.strip()}</a>'
                elif line:
                    page += f"<p>{line}</p>"
            return self.respond((page + "</main></html>").encode(), mime=HTML)
        if self.path == "/api/model":
            return self.respond(dict(model=rag.MODEL, ready=rag.ready(), **llm.describe()))
        return self.respond({}, 404)

    def do_POST(self):
        if not self.allowed() or self.headers.get_content_type() != "application/json":
            return self.respond({}, 403)
        login = getattr(self.server, "login", None)
        if login:
            if self.path == "/api/stop":
                if self.headers.get("X-Lucky-Stop") != login.stop_key:
                    return self.respond({}, 403)
            elif self.headers["Host"] != urlsplit(login.origin).netloc or not login.authorized(self.headers):
                return self.respond({"error": "로그인이 필요합니다."}, 401)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 100000:
                return self.respond({}, 413)
            fields = json.loads(self.rfile.read(size))
            if not isinstance(fields, dict) or not isinstance(fields.get("id", ""), str):
                raise ValueError("잘못된 요청입니다.")
            db = self.server.db
            if self.path == "/api/survey":
                try:
                    return self.respond(survey.handle(fields))
                except survey.Problem as exc:
                    return self.respond({"error": str(exc)}, 422)
            if self.path == "/api/entry":
                try:
                    return self.respond(auto_entry.handle(db, fields))
                except auto_entry.Hold as exc:
                    return self.respond({"error": str(exc), "held": True}, 422)
            if self.path == "/api/sns":
                action = fields.get("action")
                if action == "suggest":
                    watched = [*db.watchlist(), *(n.split(" · ", 1)[-1] for n in db.social_feeds)]
                    follow = {f[1]["provider"] for f in db.social_feeds.values()} | ({"instagram"} if db.instagram else set())
                    return self.respond(dict(rows=sns_discovery.suggest(db.events(), watched), follow=sorted(follow)))
                if action == "follow":
                    name = sns_discovery.follow(social.CONFIG, fields.get("provider"), fields.get("account"))
                    db.load_social()
                    return self.respond(dict(feed=name))
                meta, port = meta_connect.CONNECT, self.server.server_port
                if action == "metaStart":
                    return self.respond(dict(url=meta.start(port, "http://" + self.headers["Host"])))
                if action in ("metaApp", "metaPick", "metaForget"):
                    if action == "metaApp":
                        meta.save_app(fields)
                    elif action == "metaPick":
                        meta.pick(fields.get("account"))
                    else:
                        meta.forget()
                    db.load_social()
                    action = "meta"
                if action == "meta":
                    return self.respond(meta.status(port))
                if action == "hashtagSettings":
                    db.hashtags = hashtags.update(social.CONFIG, {k: v for k, v in fields.items()
                                                                  if k in ("enabled", "auto", "pinned")})
                    action = "hashtags"
                if action == "hashtags":
                    return self.respond(hashtags.status(db.hashtags, db.hashtag_state, db.events()))
                raise ValueError("잘못된 요청입니다.")
            if self.path == "/api/agent":
                if fields.get("action") == "run":
                    event_agent.run(db, fields.get("id", ""), background=True, mode=fields.get("mode", ""))
                else:
                    event_agent.control(db, fields)
                return self.respond(event_agent.status(db))
            if self.path == "/api/logout" and login:
                return self.respond({"ok": True}, cookie=login.logout(self.headers))
            if self.path == "/api/clip":
                item = social.clip(fields)
                if fields.get("save") is True:
                    return self.respond({"id": db.write_manual(item)})
                return self.respond(item)
            if self.path == "/api/watch":
                db.set_watchlist(fields.get("terms"))
                return self.respond({"ok": True})
            if self.path == "/api/stop":
                if fields.get("app") != "LuckyDesk":
                    return self.respond({}, 403)
                if self.server.answers.lock.locked() or db.lock.locked() or event_agent.status(db)["running"]:
                    return self.respond({"error": "수집 또는 AI 요약이 끝나면 다시 종료하세요."}, 409)
                self.respond({"ok": True})
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return
            if self.path == "/api/refresh":
                return self.respond({"ok": True, **db.refresh(auto=fields.get("auto") is True)})
            elif self.path == "/api/read":
                if fields.get("id"):
                    db.read_one(fields["id"])
                else:
                    db.read_alerts(fields.get("through"))
            elif self.path == "/api/save":
                return self.respond({"id": db.write_manual(fields)})
            elif self.path == "/api/destination":
                db.set_destination(fields)
            elif self.path == "/api/mark":
                db.mark(fields)
            elif self.path == "/api/draw":
                db.save_draw(fields)
            elif self.path == "/api/delete":
                db.remove(fields.get("id"))
            elif self.path in ("/api/search", "/api/answer"):
                q = fields.get("question", "")
                if not isinstance(q, str) or not 1 <= len(q.strip()) <= 300:
                    raise ValueError("300자 이내의 질문을 입력하세요.")
                q = q.strip()
                matches = rag.retrieve(q, db.events())
                if self.path == "/api/search":
                    return self.respond(dict(ids=[e["id"] for e in matches]))
                return self.respond({**self.server.answers.generate(q, matches), "model": llm.describe()["label"]})
            else:
                return self.respond({}, 404)
            return self.respond({"ok": True})
        except ValueError as e:
            return self.respond({"error": str(e)}, 400)
        except Exception as e:
            print("Request failed:", type(e).__name__)
            return self.respond({"error": "처리하지 못했습니다. 잠시 후 다시 시도하세요."}, 500)


def connect_desktop():
    """Reuse the local API, starting the installed Windows desktop app only if absent."""
    try:
        rag.ollama("/api/tags")
    except (OSError, HTTPException, ValueError):
        root = os.getenv("LOCALAPPDATA")
        exe = Path(root, "Programs", "Ollama", "ollama app.exe") if root else None
        if not exe or not exe.is_absolute() or not exe.is_file():
            print("Ollama Desktop을 실행한 후 링크 찾기에서 연결을 다시 확인하세요.", flush=True)
            return
        subprocess.Popen([str(exe)], cwd=exe.parent)
        for _ in range(15):
            time.sleep(1)
            try:
                rag.ollama("/api/tags")
                break
            except (OSError, HTTPException, ValueError):
                continue
    if not rag.ready():
        print(f"로컬 모델을 확인하세요. ollama pull {rag.MODEL}", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--open", action="store_true", help="Open the dashboard in the browser")
    parser.add_argument("--ollama", action="store_true", help="Connect to Ollama Desktop and open link discovery")
    parser.add_argument("--stop", action="store_true", help="Stop the running Luck Bunny server")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    control = ROOT / "runtime" / f"stop-{args.port}.key"
    url = f"http://127.0.0.1:{args.port}/"
    if args.stop:
        conn = HTTPConnection("127.0.0.1", args.port, timeout=5)
        try:
            conn.request("GET", "/api/health")
            if json.loads(conn.getresponse().read(1024)).get("app") != "LuckyDesk":
                raise SystemExit("Luck Bunny is not running.")
            headers = {"Content-Type": "application/json"}
            if control.exists():
                headers["X-Lucky-Stop"] = control.read_text(encoding="ascii")
            conn.request("POST", "/api/stop", '{"app":"LuckyDesk"}', headers)
            result = json.loads(conn.getresponse().read(1024))
            if not result.get("ok"):
                raise SystemExit(result.get("error", "Could not stop Luck Bunny."))
        except (OSError, HTTPException, ValueError):
            raise SystemExit("Luck Bunny is not running.") from None
        finally:
            conn.close()
        return
    if args.ollama:
        connect_desktop()
        url += "#agent/web"
    try:
        server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    except OSError:
        conn = HTTPConnection("127.0.0.1", args.port, timeout=2)
        try:
            conn.request("GET", "/api/health")
            if json.loads(conn.getresponse().read(1024)).get("app") != "LuckyDesk":
                raise ValueError()
        except Exception:
            raise SystemExit("Port is in use. Try python server.py --open --port 8766") from None
        finally:
            conn.close()
        if args.ollama:
            webbrowser.open_new_tab(url)
        elif args.open:
            webbrowser.open(url)
        return
    server.db = Desk()
    server.login = signin.configured(social.settings(), args.port)
    if server.login:
        control.write_text(server.login.stop_key, encoding="ascii")
    server.answers = rag.LocalAnswers()
    print("Luck Bunny  " + url + "   |   Ctrl+C to stop", flush=True)
    if args.ollama:
        webbrowser.open_new_tab(url)
    elif args.open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        if server.login:
            control.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
