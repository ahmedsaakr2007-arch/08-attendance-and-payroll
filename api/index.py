"""Vercel entry point: PayTime served as a website, one database per visitor.

The desktop build keeps its data in a file beside the program. On the web there
is no such thing as "beside the program": the function's disk is read-only
except /tmp, and every visitor must get their own data. So each browser gets a
signed cookie, and its first request copies a seeded template database to a file
of its own. Nothing one visitor does can reach another's rows.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import sys
import threading
import time
from urllib.parse import parse_qs

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE not in sys.path:
    sys.path.insert(0, BASE)

WEB_DIR = os.path.join(BASE, "web")
TMP = "/tmp"
COOKIE = "pt_v"
_SECRET = os.environ.get("SESSION_SECRET") or secrets.token_hex(32)
MAX_VISITORS = 60
IDLE_MINUTES = 60

WRITE_BURST = 30
WRITE_PER_MIN = 30
_buckets: dict[str, tuple[float, float]] = {}
_bucket_lock = threading.Lock()

_lock = threading.Lock()
_hubs: dict[str, object] = {}
_seen: dict[str, float] = {}
_template: dict[str, str] = {}

from data.database import Database  # noqa: E402
from data.retime import rebase as rebase_dates  # noqa: E402
from data.seed import seed  # noqa: E402
from logic.hub import PayTimeHub  # noqa: E402
from ui.api import build_routes  # noqa: E402


def _sign(vid: str) -> str:
    return hmac.new(_SECRET.encode("utf-8"), vid.encode("utf-8"), hashlib.sha256).hexdigest()[:32]


def _visitor(environ) -> tuple[str, bool]:
    raw = ""
    for part in (environ.get("HTTP_COOKIE") or "").split(";"):
        name, _, value = part.strip().partition("=")
        if name == COOKIE:
            raw = value.strip()
            break
    if raw and "." in raw:
        vid, _, sig = raw.rpartition(".")
        if vid and hmac.compare_digest(sig, _sign(vid)):
            return vid, False
    return secrets.token_hex(12), True


def _cookie_header(vid: str, secure: bool = True) -> str:
    flags = "; Secure" if secure else ""
    return f"{COOKIE}={vid}.{_sign(vid)}; Path=/; HttpOnly; SameSite=Lax; Max-Age=86400{flags}"


def _client_ip(environ) -> str:
    forwarded = (environ.get("HTTP_X_FORWARDED_FOR") or "").split(",")[0].strip()
    return forwarded or environ.get("REMOTE_ADDR") or "unknown"


def _allow_write(environ) -> bool:
    key = _client_ip(environ)
    now = time.time()
    with _bucket_lock:
        tokens, last = _buckets.get(key, (float(WRITE_BURST), now))
        tokens = min(float(WRITE_BURST), tokens + (now - last) * (WRITE_PER_MIN / 60.0))
        if tokens < 1:
            _buckets[key] = (tokens, now)
            return False
        _buckets[key] = (tokens - 1, now)
        if len(_buckets) > 5000:
            for k in [k for k, (t, _) in _buckets.items() if now - _ > 600]:
                _buckets.pop(k, None)
        return True


def _template_db() -> str:
    """One seeded database, built once per instance and copied per visitor."""
    with _lock:
        path = _template.get("path")
        if path and os.path.exists(path):
            return path
        path = os.path.join(TMP, "paytime-template.db")
        shipped = os.path.join(BASE, "data", "demo-template.db")
        if not os.path.exists(path):
            if os.path.exists(shipped):
                shutil.copyfile(shipped, path)
            else:
                seed(path)
        _template["path"] = path
        return path


def _forget(vid: str) -> None:
    """Drop a visitor's copy: close the connection and delete the file."""
    with _lock:
        hub = _hubs.pop(vid, None)
        _seen.pop(vid, None)
    if hub is not None:
        try:
            hub.db.close()
        except Exception:
            pass
    path = os.path.join(TMP, f"paytime-{vid}.db")
    try:
        os.remove(path)
    except OSError:
        pass


def _sweep(now: float) -> None:
    """Delete copies nobody has touched for a while, so an abandoned demo does
    not keep a database on the disk."""
    with _lock:
        stale = [vid for vid, at in _seen.items() if now - at > IDLE_MINUTES * 60]
        for vid in stale:
            _seen.pop(vid, None)
    for vid in stale:
        _forget(vid)


def _hub_for(vid: str):
    with _lock:
        hub = _hubs.get(vid)
        if hub is not None:
            return hub
    path = os.path.join(TMP, f"paytime-{vid}.db")
    if not os.path.exists(path):
        shutil.copyfile(_template_db(), path)
        # The template ships with the dates it was seeded on; move this copy onto today.
        rebase_dates(path)
    db = Database(path)
    db.connect()
    hub = PayTimeHub(db)
    with _lock:
        if len(_hubs) >= MAX_VISITORS:
            for old, old_hub in list(_hubs.items()):
                try:
                    old_hub.db.close()
                except Exception:
                    pass
                _hubs.pop(old, None)
                break
        _hubs[vid] = hub
    return hub


def _original_path(environ):
    params = parse_qs(environ.get("QUERY_STRING") or "", keep_blank_values=True)
    carried = params.pop("__p", None)
    environ["demo.params"] = params
    if carried:
        path = carried[0]
    else:
        path = (environ.get("HTTP_X_ORIGINAL_PATH") or environ.get("REQUEST_URI")
                or environ.get("PATH_INFO") or "/")
    path = path.split("?", 1)[0]
    return path if path.startswith("/") else "/" + path


def _send(start_response, status, payload, ctype):
    if isinstance(payload, str):
        payload = payload.encode("utf-8")
    start_response(status, [("Content-Type", ctype), ("Content-Length", str(len(payload))),
                            ("Cache-Control", "no-store"),
                            ("X-Content-Type-Options", "nosniff"),
                            ("X-Frame-Options", "DENY")])
    return [payload]


def _json_out(start_response, status, data):
    return _send(start_response, status, json.dumps(data, ensure_ascii=False),
                 "application/json; charset=utf-8")


_ASSET_RE = re.compile(r'(\b(?:src|href)=")([A-Za-z0-9_.\-]+\.(?:js|css))(")')


def _build_version() -> str:
    """A string that changes whenever any file in web/ changes.

    It goes onto the script and link tags in index.html, so a browser that cached
    app-core.js from a previous deploy asks for a different address after the next
    one and cannot be served the old bundle. Built from the files themselves rather
    than typed by hand, because a version nobody remembers to bump is the bug.
    """
    newest = 0.0
    try:
        for name in os.listdir(WEB_DIR):
            if name.endswith((".js", ".css", ".html")):
                newest = max(newest, os.path.getmtime(os.path.join(WEB_DIR, name)))
    except OSError:
        return "0"
    return str(int(newest))


def _versioned(html: str) -> str:
    version = _build_version()
    return _ASSET_RE.sub(lambda m: m.group(1) + m.group(2) + "?v=" + version + m.group(3), html)

def _static(start_response, path):
    rel = path.lstrip("/") or "index.html"
    full = os.path.normpath(os.path.join(WEB_DIR, rel))
    if not full.startswith(WEB_DIR) or not os.path.isfile(full):
        return None
    ctype = {".html": "text/html; charset=utf-8", ".js": "application/javascript; charset=utf-8",
             ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml",
             ".png": "image/png", ".json": "application/json; charset=utf-8"}.get(
        os.path.splitext(full)[1], "application/octet-stream")
    with open(full, "rb") as handle:
        body = handle.read()
    if full.endswith(".html"):
        body = _versioned(body.decode("utf-8")).encode("utf-8")
    return _send(start_response, "200 OK", body, ctype)


def application(environ, start_response):
    path = _original_path(environ)
    method = (environ.get("REQUEST_METHOD") or "GET").upper()
    visitor, is_new = _visitor(environ)
    if is_new:
        inner = start_response
        https = (environ.get("HTTPS") == "on"
                 or (environ.get("HTTP_X_FORWARDED_PROTO") or "").lower() == "https")

        def start_response(status, headers, exc_info=None):  # noqa: F811
            headers = list(headers) + [("Set-Cookie", _cookie_header(visitor, secure=https))]
            return inner(status, headers, exc_info)
    if path == "/api/__demo/end":
        _forget(visitor)
        payload = json.dumps({"ended": True}).encode("utf-8")
        start_response("200 OK", [
            ("Content-Type", "application/json; charset=utf-8"),
            ("Content-Length", str(len(payload))),
            ("Cache-Control", "no-store"),
            ("Set-Cookie", f"{COOKIE}=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax"),
        ])
        return [payload]
    if path.startswith("/api/"):
        if method == "POST" and not _allow_write(environ):
            return _json_out(start_response, "429 Too Many Requests",
                             {"error": "Too many changes in a short time. Wait a minute and try again."})
        now = time.time()
        with _lock:
            _seen[visitor] = now
        _sweep(now)
        try:
            routes = build_routes(_hub_for(visitor))
        except Exception as exc:  # a broken instance must answer, not hang
            return _json_out(start_response, "500 Internal Server Error", {"error": str(exc)})
        handler = routes.get(path)
        if handler is None:
            return _json_out(start_response, "404 Not Found", {"error": "Unknown action"})
        query = {k: v[0] for k, v in (environ.get("demo.params") or {}).items()}
        body = {}
        if method == "POST":
            try:
                size = int(environ.get("CONTENT_LENGTH") or 0)
            except ValueError:
                size = 0
            raw = environ["wsgi.input"].read(size) if size else b"{}"
            try:
                body = json.loads(raw or b"{}")
            except ValueError:
                body = {}
        try:
            result = handler(query, body)
            return _json_out(start_response, "200 OK", result)
        except Exception as exc:
            name = type(exc).__name__
            message = str(exc) or name
            return _json_out(start_response, "400 Bad Request" if name == "ValidationError" else "500 Internal Server Error",
                             {"error": message})
    served = _static(start_response, path)
    if served is not None:
        return served
    if path != "/" and not path.startswith("/api/"):
        return _static(start_response, "/index.html") or _send(start_response, "404 Not Found", "Not found", "text/plain")
    return _send(start_response, "404 Not Found", "Not found", "text/plain")
