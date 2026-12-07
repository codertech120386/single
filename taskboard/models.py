"""What a task is, and the validation of what a client sends."""

from __future__ import annotations

import datetime as dt
import os
import re
from dataclasses import dataclass, field

PRIORITIES = ("low", "normal", "high", "urgent")
STATUSES = ("open", "done")
MAX_TITLE = 120
MAX_NOTES = 2000
MAX_TAGS = 5
_TAG = re.compile(r"^[a-z0-9][a-z0-9-]{0,23}$")


class ValidationError(Exception):
    """A client sent something invalid. errors maps a field to what is wrong with it."""

    def __init__(self, errors: dict[str, str]):
        super().__init__("; ".join(f"{k}: {v}" for k, v in sorted(errors.items())))
        self.errors = errors


@dataclass
class Task:
    id: int
    title: str
    notes: str = ""
    priority: str = "normal"
    status: str = "open"
    tags: list[str] = field(default_factory=list)
    due: dt.date | None = None
    created_at: dt.datetime | None = None
    completed_at: dt.datetime | None = None

    def is_overdue(self, today: dt.date) -> bool:
        return self.status == "open" and self.due is not None and self.due <= today

    def to_dict(self, today: dt.date | None = None) -> dict:
        d = {
            "id": self.id,
            "title": self.title,
            "notes": self.notes,
            "priority": self.priority,
            "status": self.status,
            "tags": list(self.tags),
            "due": self.due.isoformat() if self.due else None,
            "created_at": _iso(self.created_at),
            "completed_at": _iso(self.completed_at),
        }
        if today is not None:
            d["overdue"] = self.is_overdue(today)
        return d


def _iso(t: dt.datetime | None) -> str | None:
    return t.isoformat().replace("+00:00", "Z") if t else None


def normalize_tags(raw) -> list[str]:
    """Lower-cases, trims and de-duplicates tags, keeping their order."""
    if raw is None:
        return []
    if not isinstance(raw, list) or not all(isinstance(t, str) for t in raw):
        raise ValidationError({"tags": "must be a list of strings"})
    out: list[str] = []
    for t in raw:
        t = t.strip().lower()
        if t and t not in out:
            out.append(t)
    bad = [t for t in out if not _TAG.match(t)]
    if bad:
        raise ValidationError({"tags": f"invalid tag {bad[0]!r}: letters, digits and dashes, up to 24"})
    if len(out) > MAX_TAGS:
        raise ValidationError({"tags": f"at most {MAX_TAGS} tags"})
    return out


def parse_due(raw) -> dt.date | None:
    if raw is None or raw == "":
        return None
    if not isinstance(raw, str):
        raise ValidationError({"due": "must be a date like 2026-12-31"})
    try:
        return dt.date.fromisoformat(raw)
    except ValueError:
        raise ValidationError({"due": "must be a date like 2026-12-31"}) from None


def validate_new(body) -> dict:
    """Checks a create request. Returns the clean fields, or raises ValidationError with every problem."""
    if not isinstance(body, dict):
        raise ValidationError({"body": "must be a JSON object"})
    errors: dict[str, str] = {}
    clean: dict = {}
    unknown = sorted(set(body) - {"title", "notes", "priority", "tags", "due"})
    if unknown:
        errors["body"] = f"unknown field {unknown[0]!r}"
    title = body.get("title")
    if not isinstance(title, str) or not title.strip():
        errors["title"] = "is required"
    elif len(title.strip()) > MAX_TITLE:
        errors["title"] = f"at most {MAX_TITLE} characters"
    else:
        clean["title"] = title.strip()
    _check_optional(body, clean, errors)
    if errors:
        raise ValidationError(errors)
    clean.setdefault("priority", "normal")
    clean.setdefault("notes", "")
    clean.setdefault("tags", [])
    clean.setdefault("due", None)
    return clean


def validate_patch(body) -> dict:
    """Checks an update request: any subset of the editable fields, at least one."""
    if not isinstance(body, dict):
        raise ValidationError({"body": "must be a JSON object"})
    errors: dict[str, str] = {}
    clean: dict = {}
    unknown = sorted(set(body) - {"title", "notes", "priority", "tags", "due"})
    if unknown:
        errors["body"] = f"cannot change {unknown[0]!r}"
    if not body:
        errors["body"] = "nothing to change"
    if "title" in body:
        title = body["title"]
        if not isinstance(title, str) or not title.strip():
            errors["title"] = "cannot be empty"
        elif len(title.strip()) > MAX_TITLE:
            errors["title"] = f"at most {MAX_TITLE} characters"
        else:
            clean["title"] = title.strip()
    _check_optional(body, clean, errors)
    if errors:
        raise ValidationError(errors)
    return clean


def _check_optional(body: dict, clean: dict, errors: dict) -> None:
    if "notes" in body:
        notes = body["notes"]
        if not isinstance(notes, str):
            errors["notes"] = "must be text"
        elif len(notes) > MAX_NOTES:
            errors["notes"] = f"at most {MAX_NOTES} characters"
        else:
            clean["notes"] = notes
    if "priority" in body:
        if body["priority"] not in PRIORITIES:
            errors["priority"] = f"one of {', '.join(PRIORITIES)}"
        else:
            clean["priority"] = body["priority"]
    if "tags" in body:
        try:
            clean["tags"] = normalize_tags(body["tags"])
        except ValidationError as e:
            errors.update(e.errors)
    if "due" in body:
        try:
            clean["due"] = parse_due(body["due"])
        except ValidationError as e:
            errors.update(e.errors)
