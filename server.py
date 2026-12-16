"""Single user loopback web application. Start with python server.py --open."""
import argparse
from http.client import HTTPException, HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
import webbrowser

from collect import METHODS, now
from desk import Desk, encode
import rag

ROOT = Path(__file__).resolve().parent
TYPES = {"/": "text/html; charset=utf-8", "/app.js": "text/javascript; charset=utf-8",
         "/style.css": "text/css; charset=utf-8", "/lucky.png": "image/png", "/icon.svg": "image/svg+xml"}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def respond(self, content, status=200, mime="application/json; charset=utf-8"):
        if not isinstance(content, bytes):
            content = encode(content).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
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
        if self.command == "GET" and self.path == "/":
            return True
        return (self.headers.get("Origin", "http://" + host) == "http://" + host
                and self.headers.get("Sec-Fetch-Site") in (None, "none", "same-origin"))

    def do_GET(self):
        if not self.allowed():
            return self.respond({}, 403)
        if self.path in TYPES:
            file = ROOT / "static" / ("index.html" if self.path == "/" else self.path[1:])
            return self.respond(file.read_bytes(), mime=TYPES[self.path])
        if self.path == "/api/health":
            return self.respond({"app": "LuckyDesk"})
        if self.path == "/api/data":
            return self.respond(dict(events=self.server.db.events(), feeds=self.server.db.feeds(),
                                     today=now().date().isoformat(), methods=METHODS))
        if self.path == "/api/model":
            return self.respond(dict(model=rag.MODEL, ready=rag.ready()))
        return self.respond({}, 404)

    def do_POST(self):
        if not self.allowed() or self.headers.get_content_type() != "application/json":
            return self.respond({}, 403)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 100000:
                return self.respond({}, 413)
            fields = json.loads(self.rfile.read(size))
            if not isinstance(fields, dict) or not isinstance(fields.get("id", ""), str):
                raise ValueError("잘못된 요청입니다.")
            db = self.server.db
            if self.path == "/api/stop":
                if fields.get("app") != "LuckyDesk":
                    return self.respond({}, 403)
                if self.server.answers.lock.locked() or db.lock.locked():
                    return self.respond({"error": "수집 또는 AI 요약이 끝나면 다시 종료하세요."}, 409)
                self.respond({"ok": True})
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return
            if self.path == "/api/refresh":
                db.refresh(auto=fields.get("auto") is True)
            elif self.path == "/api/save":
                return self.respond({"id": db.write_manual(fields)})
            elif self.path == "/api/mark":
                db.mark(fields)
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
                return self.respond(self.server.answers.generate(q, matches))
            else:
                return self.respond({}, 404)
            return self.respond({"ok": True})
        except ValueError as e:
            return self.respond({"error": str(e)}, 400)
        except Exception as e:
            print("Request failed:", type(e).__name__)
            return self.respond({"error": "처리하지 못했습니다. 잠시 후 다시 시도하세요."}, 500)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--open", action="store_true", help="Open the dashboard in the browser")
    parser.add_argument("--stop", action="store_true", help="Stop the running LuckyDesk server")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    url = f"http://127.0.0.1:{args.port}/"
    if args.stop:
        conn = HTTPConnection("127.0.0.1", args.port, timeout=5)
        try:
            conn.request("GET", "/api/health")
            if json.loads(conn.getresponse().read(1024)).get("app") != "LuckyDesk":
                raise SystemExit("LuckyDesk is not running.")
            conn.request("POST", "/api/stop", '{"app":"LuckyDesk"}', {"Content-Type": "application/json"})
            result = json.loads(conn.getresponse().read(1024))
            if not result.get("ok"):
                raise SystemExit(result.get("error", "Could not stop LuckyDesk."))
        except (OSError, HTTPException, ValueError):
            raise SystemExit("LuckyDesk is not running.") from None
        finally:
            conn.close()
        return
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
        if args.open:
            webbrowser.open(url)
        return
    server.db = Desk()
    server.answers = rag.LocalAnswers()
    print("LuckyDesk  " + url + "   |   Ctrl+C to stop", flush=True)
    if args.open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
