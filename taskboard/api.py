"""The HTTP surface: routing, JSON in and out, status codes."""

from __future__ import annotations

import http.server
import json
import re
from urllib.parse import parse_qsl, urlsplit

from . import __version__
from .models import ValidationError
from .service import Conflict, TaskService
from .store import NotFound

MAX_BODY = 64 * 1024
_TASK = re.compile(r"^/tasks/(\d+)$")
_ACTION = re.compile(r"^/tasks/(\d+)/(complete|reopen)$")


class ApiError(Exception):
    def __init__(self, status: int, message: str, fields: dict | None = None):
        super().__init__(message)
        self.status, self.message, self.fields = status, message, fields


def make_handler(service: TaskService):
    class Handler(http.server.BaseHTTPRequestHandler):
        server_version = f"taskboard/{__version__}"

        def log_message(self, fmt, *args):  # quiet: tests read their own output
            pass

        def do_GET(self):
            self._dispatch("GET")

        def do_POST(self):
            self._dispatch("POST")

        def do_PATCH(self):
            self._dispatch("PATCH")

        def do_DELETE(self):
            self._dispatch("DELETE")

        def do_PUT(self):  # not offered (PATCH edits); answered as JSON, not the stdlib's HTML 501
            self._dispatch("PUT")

        def _dispatch(self, method: str) -> None:
            url = urlsplit(self.path)
            try:
                status, body = route(service, method, url.path, dict(parse_qsl(url.query)), self._body)
            except ApiError as e:
                status, body = e.status, {"error": e.message, **({"fields": e.fields} if e.fields else {})}
            except ValidationError as e:
                status, body = 400, {"error": "invalid request", "fields": e.errors}
            except NotFound:
                status, body = 404, {"error": "no such task"}
            except Conflict as e:
                status, body = 409, {"error": str(e)}
            self._send(status, body)

        def _body(self):
            if self.headers.get("Content-Type", "").split(";")[0].strip() != "application/json":
                raise ApiError(415, "send JSON (Content-Type: application/json)")
            n = int(self.headers.get("Content-Length") or 0)
            if n > MAX_BODY:
                raise ApiError(413, f"the body is over {MAX_BODY} bytes")
            try:
                return json.loads(self.rfile.read(n) or b"null")
            except json.JSONDecodeError:
                raise ApiError(400, "the body is not valid JSON") from None

        def _send(self, status: int, body) -> None:
            data = b"" if body is None else json.dumps(body).encode()
            self.send_response(status)
            if body is not None:
                self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    return Handler


def route(service: TaskService, method: str, path: str, query: dict, body):
    """Answers one request: (status, JSON body or None). body is called only when the route reads one."""
    today = service.today()
    if path == "/healthz":
        _allow(method, "GET")
        return 200, {"ok": True, "version": __version__}
    if path == "/stats":
        _allow(method, "GET")
        return 200, service.stats()
    if path == "/tasks":
        _allow(method, "GET", "POST")
        if method == "GET":
            page = service.list(query)
            return 200, {
                "items": [t.to_dict(today) for t in page.items],
                "total": page.total,
                "limit": page.limit,
                "offset": page.offset,
            }
        return 201, service.create(body()).to_dict(today)
    m = _TASK.match(path)
    if m:
        tid = int(m.group(1))
        _allow(method, "GET", "PATCH", "DELETE")
        if method == "GET":
            return 200, service.get(tid).to_dict(today)
        if method == "PATCH":
            return 200, service.update(tid, body()).to_dict(today)
        service.delete(tid)
        return 204, None
    m = _ACTION.match(path)
    if m:
        _allow(method, "POST")
        tid, action = int(m.group(1)), m.group(2)
        task = service.complete(tid) if action == "complete" else service.reopen(tid)
        return 200, task.to_dict(today)
    raise ApiError(404, "no such route")


def _allow(method: str, *allowed: str) -> None:
    if method not in allowed:
        raise ApiError(405, f"use {' or '.join(allowed)}")


def serve(service: TaskService, host: str = "0.0.0.0", port: int = 8080) -> http.server.ThreadingHTTPServer:
    return http.server.ThreadingHTTPServer((host, port), make_handler(service))
