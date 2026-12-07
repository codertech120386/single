"""SQLite persistence for tasks."""

from __future__ import annotations

import datetime as dt
import json
import sqlite3
import threading
from dataclasses import dataclass

from .models import Task

SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    title        TEXT NOT NULL,
    notes        TEXT NOT NULL DEFAULT '',
    priority     TEXT NOT NULL DEFAULT 'normal',
    status       TEXT NOT NULL DEFAULT 'open',
    tags         TEXT NOT NULL DEFAULT '[]',
    due          TEXT,
    created_at   TEXT NOT NULL,
    completed_at TEXT
);
CREATE INDEX IF NOT EXISTS tasks_status ON tasks(status);
"""

_PRIORITY_RANK = "CASE priority WHEN 'urgent' THEN 0 WHEN 'high' THEN 1 WHEN 'normal' THEN 2 ELSE 3 END"


@dataclass
class Page:
    items: list[Task]
    total: int
    limit: int
    offset: int


class NotFound(Exception):
    pass


class Store:
    """A task store on one SQLite database. path=':memory:' is a private in-memory database."""

    def __init__(self, path: str = ":memory:"):
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._db.executescript(SCHEMA)

    def close(self) -> None:
        self._db.close()

    def add(self, fields: dict, now: dt.datetime) -> Task:
        with self._lock, self._db:
            cur = self._db.execute(
                "INSERT INTO tasks (title, notes, priority, tags, due, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (
                    fields["title"],
                    fields.get("notes", ""),
                    fields.get("priority", "normal"),
                    json.dumps(fields.get("tags", [])),
                    _date(fields.get("due")),
                    now.isoformat(),
                ),
            )
            tid = cur.lastrowid
        return self.get(tid)

    def get(self, tid: int) -> Task:
        with self._lock:
            row = self._db.execute("SELECT * FROM tasks WHERE id = ?", (tid,)).fetchone()
        if row is None:
            raise NotFound(tid)
        return _task(row)

    def update(self, tid: int, fields: dict) -> Task:
        if not fields:
            return self.get(tid)
        cols, vals = [], []
        for k, v in fields.items():
            cols.append(f"{k} = ?")
            if k == "tags":
                v = json.dumps(v)
            elif k == "due":
                v = _date(v)
            elif k == "completed_at":
                v = v.isoformat() if v else None
            vals.append(v)
        with self._lock, self._db:
            cur = self._db.execute(f"UPDATE tasks SET {', '.join(cols)} WHERE id = ?", (*vals, tid))
            if cur.rowcount == 0:
                raise NotFound(tid)
        return self.get(tid)

    def delete(self, tid: int) -> None:
        with self._lock, self._db:
            if self._db.execute("DELETE FROM tasks WHERE id = ?", (tid,)).rowcount == 0:
                raise NotFound(tid)

    def list(
        self,
        *,
        status: str | None = None,
        priority: str | None = None,
        tag: str | None = None,
        due_before: dt.date | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> Page:
        """Tasks matching every filter given, most urgent first, then soonest due, then oldest."""
        where, args = [], []
        if status:
            where.append("status = ?")
            args.append(status)
        if priority:
            where.append("priority = ?")
            args.append(priority)
        if tag:
            where.append("EXISTS (SELECT 1 FROM json_each(tasks.tags) WHERE json_each.value = ?)")
            args.append(tag)
        if due_before:
            where.append("due IS NOT NULL AND due < ?")
            args.append(due_before.isoformat())
        clause = ("WHERE " + " AND ".join(where)) if where else ""
        with self._lock:
            total = self._db.execute(f"SELECT COUNT(*) FROM tasks {clause}", args).fetchone()[0]
            rows = self._db.execute(
                f"SELECT * FROM tasks {clause} ORDER BY {_PRIORITY_RANK}, due IS NULL, due, id LIMIT ? OFFSET ?",
                (*args, limit, offset),
            ).fetchall()
        return Page([_task(r) for r in rows], total, limit, offset)

    def counts(self) -> dict[str, dict[str, int]]:
        with self._lock:
            by_status = dict(self._db.execute("SELECT status, COUNT(*) FROM tasks GROUP BY status").fetchall())
            by_priority = dict(self._db.execute("SELECT priority, COUNT(*) FROM tasks WHERE status = 'open' GROUP BY priority").fetchall())
        return {"status": by_status, "open_by_priority": by_priority}


def _date(d: dt.date | None) -> str | None:
    return d.isoformat() if d else None


def _task(row: sqlite3.Row) -> Task:
    return Task(
        id=row["id"],
        title=row["title"],
        notes=row["notes"],
        priority=row["priority"],
        status=row["status"],
        tags=json.loads(row["tags"]),
        due=dt.date.fromisoformat(row["due"]) if row["due"] else None,
        created_at=dt.datetime.fromisoformat(row["created_at"]),
        completed_at=dt.datetime.fromisoformat(row["completed_at"]) if row["completed_at"] else None,
    )
