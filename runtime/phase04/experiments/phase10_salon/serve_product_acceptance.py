"""Opt-in, loopback-only transport for the Phase 10 browser acceptance exercise."""
from argparse import ArgumentParser
from contextlib import contextmanager
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path, PurePosixPath
import os
import secrets
import socket
from tempfile import TemporaryDirectory
from threading import Lock
from urllib.parse import parse_qs, urlsplit

from .product_acceptance import FixtureProduct
from .scheduling import Denied

ROOT = Path(__file__).resolve().parents[4] / "prototypes/phase03/reference-workspace/studio-workspace"
PREFIX = "/__abc_local/v1"
COOKIE = "ABC_TEST_JOURNEY"
COMPONENT = (
    '<link rel="stylesheet" href="/local-operations.css?rev=phase10accept1">\n'
    '<script src="/local-operations.js?rev=phase10accept1" defer></script>\n'
)
MAX_SESSIONS = 16
TYPES = {".html":"text/html; charset=utf-8",".js":"text/javascript; charset=utf-8",
         ".mjs":"text/javascript; charset=utf-8",".css":"text/css; charset=utf-8",".webp":"image/webp"}


def _unique(pairs):
    result = {}
    for key, val in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = val
    return result


class LocalFixtureServer(ThreadingHTTPServer):
    address_family = socket.AF_INET
    daemon_threads = True

    def __init__(self, port, work):
        if os.environ.get("ABC_ENV") != "LOCAL_INTEGRATION_ONLY":
            raise RuntimeError("LOCAL_INTEGRATION_ONLY_REQUIRED")
        self._work = work
        self._sessions = {}
        self._lock = Lock()
        super().__init__(("127.0.0.1", port), Handler)
        self.authority = f"127.0.0.1:{self.server_port}"
        self.origin = f"http://{self.authority}"

    def session(self, token, *, create=False):
        with self._lock:
            if token and token in self._sessions:
                return token, self._sessions[token], False
            if not create:
                raise Denied("FIXTURE_SESSION_REQUIRED")
            if len(self._sessions) >= MAX_SESSIONS:
                raise Denied("FIXTURE_SESSION_LIMIT")
            token = secrets.token_urlsafe(32)
            folder = self._work / str(len(self._sessions))
            folder.mkdir()
            self._sessions[token] = FixtureProduct(folder / "journey.sqlite")
            return token, self._sessions[token], True


class Handler(BaseHTTPRequestHandler):
    server_version = "ABC-Fixture"
    sys_version = ""

    def setup(self):
        self.request.settimeout(6)
        super().setup()

    def log_message(self, *_):
        return  # Never log cookie, query, or payload.

    def _write(self, status, data, mime, *, token=None):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        if token:
            self.send_header("Set-Cookie", f"{COOKIE}={token}; Path=/; HttpOnly; SameSite=Strict")
        self.end_headers()
        self.wfile.write(data)

    def _json(self, status, body):
        self._write(status, json.dumps(body, sort_keys=True, separators=(",", ":")).encode(),
                    "application/json; charset=utf-8")

    def _path(self, *, write=False):
        if (self.headers.get_all("Host") != [self.server.authority]
                or self.headers.get("Sec-Fetch-Site") == "cross-site"):
            raise PermissionError
        origins = self.headers.get_all("Origin")
        if (write or origins) and origins != [self.server.origin]:
            raise PermissionError
        target = urlsplit(self.path)
        if target.scheme or target.netloc or not self.path.startswith("/") or target.fragment:
            raise ValueError("invalid path")
        return target

    def _token(self):
        jar = SimpleCookie()
        try:
            jar.load(self.headers.get("Cookie", ""))
        except CookieError:
            return None
        return jar[COOKIE].value if COOKIE in jar else None

    def do_GET(self):
        try:
            target = self._path()
            if target.path.startswith(PREFIX + "/"):
                self._read_api(target)
            else:
                self._asset(target.path)
        except PermissionError:
            self._json(403, {"error":"FIXTURE_LOCAL_ORIGIN_REQUIRED"})
        except Denied as exc:
            code = str(exc)
            status = {"FIXTURE_SESSION_REQUIRED":401,"FIXTURE_SESSION_LIMIT":503}.get(code,422)
            self._json(status, {"error":code})
        except ValueError:
            self._json(400, {"error":"FIXTURE_REQUEST_INVALID"})

    def _read_api(self, target):
        if target.path == PREFIX + "/state" and not target.query:
            _, app, _ = self.server.session(self._token())
            self._json(200, app.state())
        elif target.path == PREFIX + "/studio":
            q = parse_qs(target.query, strict_parsing=True, max_num_fields=1)
            if set(q) != {"prefix"} or len(q["prefix"]) != 1:
                raise ValueError
            _, app, _ = self.server.session(self._token())
            self._json(200, app.search(q["prefix"][0]))
        else:
            self._json(404, {"error":"FIXTURE_ROUTE_NOT_FOUND"})

    def _asset(self, url):
        if url in {"/", "/index.html"}:
            template = (ROOT / "index.html").read_text(encoding="utf-8")
            if template.count("connect-src 'none'") != 1 or template.count('<script src="studio.js?') != 1:
                raise ValueError("static Studio contract changed")
            local = template.replace("connect-src 'none'", "connect-src 'self'", 1).replace(
                '<script src="studio.js?', COMPONENT + '<script src="studio.js?', 1
            )
            token, _, created = self.server.session(self._token(), create=True)
            self._write(200, local.encode(), TYPES[".html"], token=token if created else None)
            return
        parts = PurePosixPath(url.lstrip("/")).parts
        if ".." in parts or not parts:
            raise ValueError
        if url in {"/refinement/", "/recovery/"}:
            parts = (*parts, "index.html")
        path = ROOT.joinpath(*parts).resolve()
        if (not path.is_relative_to(ROOT.resolve()) or path.suffix not in TYPES or not path.is_file()):
            self._json(404, {"error":"FIXTURE_ROUTE_NOT_FOUND"})
            return
        self._write(200, path.read_bytes(), TYPES[path.suffix])

    def do_POST(self):
        try:
            target = self._path(write=True)
            if target.path != PREFIX + "/actions" or target.query:
                self._json(404, {"error":"FIXTURE_ROUTE_NOT_FOUND"})
                return
            if (self.headers.get_all("Content-Type") != ["application/json"]
                    or self.headers.get("Transfer-Encoding") is not None):
                self._json(415, {"error":"FIXTURE_JSON_REQUIRED"})
                return
            sizes = self.headers.get_all("Content-Length")
            if not sizes or len(sizes) != 1 or not sizes[0].isascii() or not sizes[0].isdecimal():
                raise ValueError()
            if len(sizes[0]) > 4 or not 1 <= int(sizes[0]) <= 512:
                self._json(413, {"error":"FIXTURE_REQUEST_TOO_LARGE"})
                return
            _, app, _ = self.server.session(self._token())
            body = json.loads(self.rfile.read(int(sizes[0])), object_pairs_hook=_unique)
            if type(body) is not dict or set(body) != {"action","revision"}:
                raise ValueError()
            self._json(200, app.act(body["action"], body["revision"]))
        except PermissionError:
            self._json(403, {"error":"FIXTURE_LOCAL_ORIGIN_REQUIRED"})
        except Denied as exc:
            code = str(exc)
            status = {"FIXTURE_SESSION_REQUIRED":401,"FIXTURE_STEP_NOT_CURRENT":409}.get(code,422)
            self._json(status, {"error":code})
        except (ValueError, UnicodeError):
            self._json(400, {"error":"FIXTURE_REQUEST_INVALID"})


@contextmanager
def fixture_server(port=0):
    with TemporaryDirectory(prefix="abc-product-acceptance-") as directory:
        with LocalFixtureServer(port, Path(directory)) as server:
            yield server


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--port", type=int, default=8765)
    args = cli.parse_args()
    with fixture_server(args.port) as server:
        print(f"Phase 10 synthetic only: {server.origin}/#home", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
