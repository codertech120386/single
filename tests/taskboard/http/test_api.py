"""The HTTP API, over a real server on a free port: routes, JSON, status codes, errors."""

import json
import threading
import urllib.error
import urllib.request

import pytest

from taskboard.api import MAX_BODY, serve
from taskboard.service import TaskService
from taskboard.store import Store


@pytest.fixture
def api(clock):
    srv = serve(TaskService(Store(), clock), host="127.0.0.1", port=0)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield Client(f"http://127.0.0.1:{srv.server_address[1]}")
    srv.shutdown()
    srv.server_close()


class Client:
    def __init__(self, base):
        self.base = base

    def call(self, method, path, body=None, content_type="application/json", raw=None):
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        req = urllib.request.Request(self.base + path, data=data, method=method)
        if data is not None:
            req.add_header("Content-Type", content_type)
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                text = r.read()
                return r.status, (json.loads(text) if text else None)
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"null")


def test_healthz(api):
    assert api.call("GET", "/healthz") == (200, {"ok": True, "version": "1.0.0"})


def test_create_then_read(api):
    status, t = api.call("POST", "/tasks", {"title": "Ship v2", "priority": "high", "tags": ["Release"]})
    assert status == 201 and t["id"] == 1 and t["tags"] == ["release"] and t["overdue"] is False
    assert api.call("GET", "/tasks/1") == (200, t)


def test_create_reports_every_field_error(api):
    status, body = api.call("POST", "/tasks", {"title": "", "priority": "p0"})
    assert status == 400 and set(body["fields"]) == {"title", "priority"}


def test_list_with_filters_and_pages(api):
    for i, p in enumerate(["low", "urgent", "high", "urgent"]):
        api.call("POST", "/tasks", {"title": f"t{i}", "priority": p})
    status, page = api.call("GET", "/tasks?priority=urgent&limit=1")
    assert status == 200 and page["total"] == 2 and [t["title"] for t in page["items"]] == ["t1"]


def test_bad_query_is_400(api):
    status, body = api.call("GET", "/tasks?limit=500")
    assert status == 400 and body["fields"] == {"limit": "between 1 and 100"}


def test_patch(api):
    api.call("POST", "/tasks", {"title": "t"})
    status, t = api.call("PATCH", "/tasks/1", {"notes": "more detail"})
    assert status == 200 and t["notes"] == "more detail"


def test_complete_and_reopen(api, clock):
    api.call("POST", "/tasks", {"title": "t"})
    status, t = api.call("POST", "/tasks/1/complete")
    assert status == 200 and t["status"] == "done" and t["completed_at"] == "2026-12-07T09:30:00Z"
    assert api.call("POST", "/tasks/1/complete")[0] == 409
    assert api.call("POST", "/tasks/1/reopen")[1]["status"] == "open"


def test_delete(api):
    api.call("POST", "/tasks", {"title": "t"})
    assert api.call("DELETE", "/tasks/1") == (204, None)
    assert api.call("GET", "/tasks/1") == (404, {"error": "no such task"})


def test_overdue_flag_follows_the_clock(api, clock):
    api.call("POST", "/tasks", {"title": "t", "due": "2026-12-08"})
    clock.advance(days=2)
    assert api.call("GET", "/tasks/1")[1]["overdue"] is True
    assert api.call("GET", "/stats")[1]["overdue"] == 1


@pytest.mark.parametrize(
    "method,path,status",
    [
        ("GET", "/nope", 404),
        ("GET", "/tasks/abc", 404),
        ("DELETE", "/tasks", 405),
        ("PUT", "/tasks/1", 405),
        ("POST", "/healthz", 405),
        ("GET", "/tasks/1/complete", 405),
    ],
)
def test_routing_errors(api, method, path, status):
    assert api.call(method, path)[0] == status


def test_json_is_required(api):
    status, body = api.call("POST", "/tasks", raw=b"title=x", content_type="application/x-www-form-urlencoded")
    assert status == 415 and "Content-Type" in body["error"]


def test_broken_json_is_400(api):
    assert api.call("POST", "/tasks", raw=b"{nope")[1] == {"error": "the body is not valid JSON"}


def test_oversized_body_is_413(api):
    assert api.call("POST", "/tasks", raw=b" " * (MAX_BODY + 1))[0] == 413


def test_requests_in_parallel(api):
    results = []

    def make(i):
        results.append(api.call("POST", "/tasks", {"title": f"t{i}"})[0])

    threads = [threading.Thread(target=make, args=(i,)) for i in range(20)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results.count(201) == 20
    assert api.call("GET", "/stats")[1]["open"] == 20
