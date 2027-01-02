"""The small web server this app runs on. Plain Python, nothing to install.

Safe by default:
- it only listens on this computer (127.0.0.1) unless you start it with --lan
- with --lan every request needs the key printed at startup, so other people on your network can't use it
- requests that arrive under a strange host name are refused (stops DNS rebinding from web pages)
- actions need a header a web page on another site can't send (stops cross-site clicks)
- the page itself may only talk to this server: the browser enforces that with the Content-Security-Policy below
"""
import hmac
import ipaddress
import json
import os
import re
import secrets
import socket
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import Problem

CSP = ("default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; connect-src 'self'; "
       "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
MIME = {".js": "text/javascript", ".css": "text/css", ".html": "text/html; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png"}
BIGGEST = 16_000_000                                         # bytes. A 3,000 page book is about 6 MB of text; this only stops a runaway sender
COOKIE = "spark_cortex_key"                                  # browsers share cookies between ports, so every Spark app needs its own name


class Request:
    def __init__(self, handler, path, query, body):
        self.handler, self.path, self.query, self.body = handler, path, query, body

    def arg(self, name, default=None):
        return self.query.get(name, [default])[0]


class App:
    """Routes: app.route("GET", "/api/x", fn). fn(request) returns a dict or a list, sent as JSON."""

    def __init__(self, name, web_dir):
        self.name, self.web = name, Path(web_dir).resolve()
        self.routes = {}
        self.key = None
        self.hosts = {"localhost"}

    def route(self, method, path, fn):
        self.routes[(method, path)] = fn

    def host_ok(self, host):
        m = re.fullmatch(r"(\[[0-9a-fA-F:.]+\]|[\w.-]+)(?::\d{1,5})?", host or "")
        if not m:
            return False
        name = m.group(1).strip("[]").lower()
        if name in self.hosts:
            return True
        try:
            ipaddress.ip_address(name)
            return True
        except ValueError:
            return False

    def file_for(self, path):
        try:
            f = (self.web / (path.lstrip("/") or "index.html")).resolve()
            return f if f.is_relative_to(self.web) and f.is_file() else None
        except (OSError, ValueError):                        # a name no file can have: too long, or with a zero byte in it
            return None


def make_handler(app):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = app.name
        sys_version = ""
        timeout = 60                                         # seconds a line may sit there unused. A browser simply opens another one

        def log_message(self, *a):
            pass

        def send(self, code, body, mime, extra=()):
            self.send_response(code)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.common(extra)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def common(self, extra=()):
            self.send_header("Content-Security-Policy", CSP)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Cache-Control", "no-store")
            for k, v in extra:
                self.send_header(k, v)

        def fail(self, code, text):
            self.close_connection = True
            self.send(code, json.dumps({"error": text}).encode(), "application/json")

        def allowed(self, query):
            """False: an answer was already sent."""
            if not app.host_ok(self.headers.get("Host")):
                self.fail(403, "unknown host name; add it with --host-name")
                return False
            if app.key is None:
                return True
            cookie = dict(p.strip().split("=", 1) for p in (self.headers.get("Cookie") or "").split(";") if "=" in p).get(COOKIE, "")
            if hmac.compare_digest(cookie.encode(), app.key.encode()):
                return True
            if hmac.compare_digest((query.get("k", [""])[0]).encode(), app.key.encode()):
                self.send(303, b"", "text/plain", [("Location", "./"), ("Set-Cookie", "%s=%s; HttpOnly; SameSite=Strict; Path=/; Max-Age=31536000" % (COOKIE, app.key))])
                return False
            self.fail(401, "open the full address printed when the app started (it carries the key)")
            return False

        def run(self, method):
            try:
                u = urllib.parse.urlsplit(self.path)
            except ValueError:
                return self.fail(400, "bad address")
            path, query = urllib.parse.unquote(u.path), urllib.parse.parse_qs(u.query)
            if not self.allowed(query):
                return
            body = None
            if method == "POST":
                if self.headers.get("X-Spark") != "1":
                    return self.fail(403, "missing X-Spark header")
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                except ValueError:
                    return self.fail(400, "bad length")
                if not 0 <= n <= BIGGEST:
                    return self.fail(413, "too big")
                try:
                    body = json.loads(self.rfile.read(n) or b"{}")
                    json.dumps(body, ensure_ascii=False).encode()          # half an emoji can't be saved or sent back, so it stops here
                except (ValueError, RecursionError):
                    return self.fail(400, "not JSON")
                if not isinstance(body, dict):
                    return self.fail(400, "expected a JSON object")
            fn = app.routes.get((method, path))
            if fn:
                try:
                    out = fn(Request(self, path, query, body))
                except Problem as e:
                    return self.fail(e.code, str(e))
                except Exception as e:  # a bug must show up as an error on the page, not as a hung request
                    print("Error in %s: %r" % (path, e), file=sys.stderr, flush=True)
                    return self.fail(500, "%s: %s" % (type(e).__name__, e))
                return self.send(200, json.dumps(out).encode(), "application/json")
            if method != "GET":
                return self.fail(404, "not found")
            f = app.file_for(path)
            if not f:
                return self.fail(404, "not found")
            self.send(200, f.read_bytes(), MIME.get(f.suffix, "application/octet-stream"))

        def safely(self, method):
            try:
                self.run(method)
            except OSError:                                  # the browser went away, or said nothing for too long
                self.close_connection = True

        def do_GET(self):
            self.safely("GET")

        do_HEAD = do_GET

        def do_POST(self):
            self.safely("POST")

    return Handler


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = sys.platform != "win32"             # on Windows this would let two programs share a port
    request_queue_size = 128

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], OSError):       # a cut line is everyday business, not worth a page of text
            super().handle_error(request, client_address)


def add_arguments(p, port):
    p.add_argument("--port", type=int, default=port)
    p.add_argument("--lan", action="store_true", help="let other devices on your home network open it (with a key)")
    p.add_argument("--host-name", action="append", default=[], help="an extra name this server answers to, e.g. box.local")
    return p


def lan_address():
    """This computer's address on the home network. Nothing is sent: a UDP 'connect' only picks the network card."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def taken(port):
    """Is somebody already answering there? Asked first, because macOS and Windows sometimes let two programs share one port."""
    try:
        socket.create_connection(("127.0.0.1", port), timeout=0.5).close()
        return True
    except (OSError, OverflowError):
        return False


def kept_key(f):
    """The key in this file, made once and readable only by you. An empty or cut-off file (a full disk, a crash) gets a new key, because an
    empty key would let everybody in."""
    f = Path(f)
    key = f.read_text(errors="replace").strip() if f.exists() else ""
    if len(key) < 16:
        key, new = secrets.token_urlsafe(18), f.with_name(f.name + ".new")
        f.parent.mkdir(parents=True, exist_ok=True)
        with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as fh:
            fh.write(key)
        os.replace(new, f)
    return key


def start(app, args, data_dir):
    app.hosts.update(h.lower() for h in args.host_name)
    other = args.port + 10000 if args.port < 55536 else args.port - 10000
    words = "".join(w + " " for w, on in (("--dense-demo" if args.dense_demo else "--demo", args.demo), ("--lan", args.lan)) if on)     # the hint keeps what you typed
    if args.port and taken(args.port):
        raise SystemExit("Port %d is already in use, maybe by another copy of %s. Try: python3 -m spark_cortex %s--port %d" % (args.port, app.name, words, other))
    if args.lan:
        app.key = kept_key(Path(data_dir) / "key")
    try:
        srv = Server(("0.0.0.0" if args.lan else "127.0.0.1", args.port), make_handler(app))
    except (OSError, OverflowError) as e:
        raise SystemExit("Can't use port %d (%s). Try: python3 -m spark_cortex --port %d" % (args.port, getattr(e, "strerror", None) or e, 18338)) from None
    port = srv.server_address[1]
    if args.lan:
        print("%s is on your home network. Open this once on each device:\n  http://%s:%d/?k=%s" % (app.name, lan_address(), port, app.key), flush=True)
    else:
        print("%s is running. Open http://localhost:%d" % (app.name, port), flush=True)
    return srv


def serve(srv):
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
