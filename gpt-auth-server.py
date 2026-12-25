#!/usr/bin/env python3
"""Local server on 127.0.0.1: gpty bookmarklet + save creds without file://."""
from __future__ import annotations

import json
import os
import secrets
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse

_CONFIG_DIR = Path(__file__).resolve().parent
if str(_CONFIG_DIR) not in sys.path:
    sys.path.insert(0, str(_CONFIG_DIR))
from parse_capture import import_capture  # noqa: E402

PORT = int(os.environ.get("GPT_AUTH_PORT", "8765"))
BIND = os.environ.get("GPT_AUTH_BIND", "127.0.0.1")
CONFIG = Path(os.path.expanduser("~/.config/gpt-cli"))
WWW = CONFIG / "www"
TOKEN_FILE = CONFIG / ".auth-server-token"
CREDS = Path(os.path.expanduser(os.environ.get("CHATGPT_CREDENTIALS", "~/.chatgpt/creds.json")))


def load_bookmarklet_href() -> str:
    bm_js = WWW / "cp-tokens.js"
    if bm_js.is_file():
        js = bm_js.read_text(encoding="utf-8").strip()
        return "javascript:" + quote(js, safe="(),:;{}[]!*'\"@#$&=+~`-_.?/</>")

    bm = Path.home() / ".chatgpt" / "bookmarklet.html"
    if not bm.is_file():
        return ""
    text = bm.read_text(encoding="utf-8", errors="replace")
    marker = 'href="javascript:'
    i = text.find(marker)
    if i < 0:
        return ""
    j = text.find('">', i + len('href="'))
    if j < 0:
        return ""
    return patch_bookmarklet(text[i + len('href="'):j])


def patch_bookmarklet(href: str) -> str:
    """English alert + accept www.chatgpt.com (upstream bookmarklet only chatgpt.com)."""
    if not href.startswith("javascript:"):
        return href
    js = unquote(href[len("javascript:") :])
    js = js.replace(
        "location.origin !== 'https://chatgpt.com'",
        "!['https://chatgpt.com','https://www.chatgpt.com'].includes(location.origin)",
    )
    js = js.replace(
        "alert('Open https://chatgpt.com first.');",
        "alert('Open https://chatgpt.com in a ChatGPT tab and click the gpty tokens bookmark THERE. "
        "Do not click the orange button on localhost — drag it to bookmarks only.');",
    )
    return "javascript:" + quote(js, safe="(),:;{}[]!*'\"@#$&=+~`-_.?/")


def token() -> str:
    TOKEN_FILE.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    if TOKEN_FILE.is_file():
        t = TOKEN_FILE.read_text(encoding="utf-8").strip()
        if len(t) >= 32:
            return t
    t = secrets.token_urlsafe(32)
    TOKEN_FILE.write_text(t, encoding="utf-8")
    os.chmod(TOKEN_FILE, 0o600)
    return t


def validate_creds(data: object) -> dict:
    if not isinstance(data, dict):
        raise ValueError("JSON must be an object")
    if not data.get("auth") or not data.get("cookie"):
        raise ValueError("Missing auth or cookie — paste the full Cookie header from DevTools")
    return data


class Handler(BaseHTTPRequestHandler):
    server_version = "gpt-auth/1"

    def log_message(self, fmt: str, *args) -> None:
        if args and args[0].startswith("POST /api/creds"):
            sys.stderr.write("POST /api/creds …\n")
            return
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def _ok(self, body: bytes, ctype: str = "application/json") -> None:
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _err(self, code: int, msg: str) -> None:
        body = json.dumps({"error": msg}, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _check_token(self) -> bool:
        got = self.headers.get("X-GPT-Auth-Token", "")
        q = parse_qs(urlparse(self.path).query).get("token", [""])[0]
        if got and secrets.compare_digest(got, token()):
            return True
        if q and secrets.compare_digest(q, token()):
            return True
        return False

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path in ("/health", "/healthz"):
            self._ok(b'{"ok":true}')
            return
        if path not in ("/", "/index.html"):
            self.send_error(404)
            return
        page = (WWW / "index.html").read_text(encoding="utf-8")
        page = page.replace("{{BOOKMARKLET_HREF}}", load_bookmarklet_href())
        page = page.replace("{{AUTH_TOKEN}}", token())
        self._ok(page.encode("utf-8"), "text/html; charset=utf-8")

    def do_POST(self) -> None:
        if urlparse(self.path).path != "/api/creds":
            self.send_error(404)
            return
        if not self._check_token():
            self._err(403, "invalid token — open the URL printed by gpt-auth")
            return
        n = int(self.headers.get("Content-Length", "0"))
        if n > 512_000:
            self._err(413, "payload too large")
            return
        raw = self.rfile.read(n)
        try:
            body = json.loads(raw.decode("utf-8"))
            if isinstance(body, dict) and body.get("curl"):
                data = validate_creds(import_capture(body["curl"]))
            elif isinstance(body, dict) and body.get("headers"):
                data = validate_creds(import_capture(body["headers"]))
            else:
                data = validate_creds(body)
        except (json.JSONDecodeError, UnicodeError) as e:
            self._err(400, f"invalid JSON/cURL: {e}")
            return
        except ValueError as e:
            self._err(400, str(e))
            return
        CREDS.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        tmp = CREDS.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        os.chmod(tmp, 0o600)
        tmp.replace(CREDS)
        self._ok(json.dumps({"ok": True, "path": str(CREDS)}).encode("utf-8"))


def main() -> int:
    WWW.mkdir(parents=True, exist_ok=True)
    tok = token()
    httpd = ThreadingHTTPServer((BIND, PORT), Handler)
    url = f"http://{BIND}:{PORT}/?token={tok}"
    print(url, flush=True)
    print(f"Token header: X-GPT-Auth-Token: {tok}", flush=True)
    print("Ctrl+C to stop. Localhost only.", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())