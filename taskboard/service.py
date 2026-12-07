"""The business rules, over a store and a clock."""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable

from .models import PRIORITIES, STATUSES, Task, ValidationError, validate_new, validate_patch
from .store import Page, Store


class Conflict(Exception):
    """The request is valid but the task's state does not allow it."""


def utc_now() -> dt.datetime:
    return dt.datetime.now(dt.UTC).replace(microsecond=0)


class TaskService:
    def __init__(self, store: Store, clock: Callable[[], dt.datetime] = utc_now):
        self.store = store
        self.clock = clock

    def today(self) -> dt.date:
        return self.clock().date()

    def create(self, body) -> Task:
        fields = validate_new(body)
        if fields["due"] is not None and fields["due"] < self.today():
            raise ValidationError({"due": "cannot be in the past"})
        return self.store.add(fields, self.clock())

    def get(self, tid: int) -> Task:
        return self.store.get(tid)

    def update(self, tid: int, body) -> Task:
        task = self.store.get(tid)
        fields = validate_patch(body)
        if task.status == "done" and set(fields) - {"notes", "tags"}:
            raise Conflict("a done task's title, priority and due date are fixed: reopen it first")
        return self.store.update(tid, fields)

    def complete(self, tid: int) -> Task:
        task = self.store.get(tid)
        if task.status == "done":
            raise Conflict("this task is already done")
        return self.store.update(tid, {"status": "done", "completed_at": self.clock()})

    def reopen(self, tid: int) -> Task:
        task = self.store.get(tid)
        if task.status == "open":
            raise Conflict("this task is already open")
        return self.store.update(tid, {"status": "open", "completed_at": None})

    def delete(self, tid: int) -> None:
        self.store.delete(tid)

    def list(self, query: dict[str, str]) -> Page:
        errors: dict[str, str] = {}
        status = query.get("status") or None
        if status and status not in STATUSES:
            errors["status"] = f"one of {', '.join(STATUSES)}"
        priority = query.get("priority") or None
        if priority and priority not in PRIORITIES:
            errors["priority"] = f"one of {', '.join(PRIORITIES)}"
        limit = _int(query.get("limit"), 20, 1, 100, "limit", errors)
        offset = _int(query.get("offset"), 0, 0, 1_000_000, "offset", errors)
        overdue = query.get("overdue")
        if overdue not in (None, "", "true", "false"):
            errors["overdue"] = "true or false"
        if errors:
            raise ValidationError(errors)
        if overdue == "true":
            status = "open"
        return self.store.list(
            status=status,
            priority=priority,
            tag=(query.get("tag") or "").lower() or None,
            due_before=self.today() if overdue == "true" else None,
            limit=limit,
            offset=offset,
        )

    def stats(self) -> dict:
        c = self.store.counts()
        overdue = self.store.list(status="open", due_before=self.today(), limit=1).total
        opened, done = c["status"].get("open", 0), c["status"].get("done", 0)
        return {
            "open": opened,
            "done": done,
            "overdue": overdue,
            "open_by_priority": {p: c["open_by_priority"].get(p, 0) for p in PRIORITIES},
            "completion_rate": round(done / (opened + done), 3) if opened + done else None,
        }


def _int(raw, default: int, lo: int, hi: int, name: str, errors: dict) -> int:
    if raw in (None, ""):
        return default
    try:
        v = int(raw)
    except ValueError:
        errors[name] = "must be a whole number"
        return default
    if not lo <= v <= hi:
        errors[name] = f"between {lo} and {hi}"
    return v
