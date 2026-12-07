"""The business rules: completing, reopening, editing a done task, overdue, stats, list filters."""

import pytest

from taskboard.models import ValidationError
from taskboard.service import Conflict
from taskboard.store import NotFound


def test_create_stamps_the_clock(service, clock):
    t = service.create({"title": "plan the sprint"})
    assert t.id == 1 and t.status == "open" and t.created_at == clock.now


def test_due_date_in_the_past_is_refused(service):
    with pytest.raises(ValidationError) as e:
        service.create({"title": "t", "due": "2026-12-06"})
    assert e.value.errors == {"due": "cannot be in the past"}


def test_due_today_is_allowed(service):
    assert service.create({"title": "t", "due": "2026-12-07"}).due.isoformat() == "2026-12-07"


def test_complete_records_when(service, clock):
    t = service.create({"title": "t"})
    clock.advance(hours=2)
    done = service.complete(t.id)
    assert done.status == "done" and done.completed_at == clock.now


def test_completing_twice_is_a_conflict(service):
    t = service.create({"title": "t"})
    service.complete(t.id)
    with pytest.raises(Conflict, match="already done"):
        service.complete(t.id)


def test_reopen_clears_completion(service):
    t = service.create({"title": "t"})
    service.complete(t.id)
    again = service.reopen(t.id)
    assert again.status == "open" and again.completed_at is None


def test_reopening_an_open_task_is_a_conflict(service):
    t = service.create({"title": "t"})
    with pytest.raises(Conflict, match="already open"):
        service.reopen(t.id)


def test_a_done_task_keeps_its_title(service):
    t = service.create({"title": "t"})
    service.complete(t.id)
    with pytest.raises(Conflict, match="reopen it first"):
        service.update(t.id, {"title": "renamed"})


def test_a_done_task_can_still_get_notes_and_tags(service):
    t = service.create({"title": "t"})
    service.complete(t.id)
    u = service.update(t.id, {"notes": "shipped in v2", "tags": ["release"]})
    assert u.notes == "shipped in v2" and u.tags == ["release"]


@pytest.mark.parametrize("action", ["get", "complete", "reopen", "delete"])
def test_missing_task(service, action):
    with pytest.raises(NotFound):
        getattr(service, action)(99)


def test_overdue_filter_lists_open_past_due_only(service, clock):
    late = service.create({"title": "late", "due": "2026-12-08"})
    service.create({"title": "later", "due": "2026-12-20"})
    done = service.create({"title": "done", "due": "2026-12-08"})
    service.complete(done.id)
    clock.advance(days=3)
    page = service.list({"overdue": "true"})
    assert [t.id for t in page.items] == [late.id]


@pytest.mark.parametrize(
    "query,field",
    [
        ({"status": "closed"}, "status"),
        ({"priority": "p1"}, "priority"),
        ({"limit": "0"}, "limit"),
        ({"limit": "101"}, "limit"),
        ({"limit": "ten"}, "limit"),
        ({"offset": "-1"}, "offset"),
        ({"overdue": "yes"}, "overdue"),
    ],
)
def test_bad_list_query(service, query, field):
    with pytest.raises(ValidationError) as e:
        service.list(query)
    assert field in e.value.errors


def test_tag_filter_ignores_case(service):
    service.create({"title": "a", "tags": ["backend"]})
    service.create({"title": "b", "tags": ["frontend"]})
    assert [t.title for t in service.list({"tag": "BackEnd"}).items] == ["a"]


def test_stats(service, clock):
    service.create({"title": "a", "priority": "urgent", "due": "2026-12-08"})
    service.create({"title": "b", "priority": "high"})
    c = service.create({"title": "c"})
    service.complete(c.id)
    clock.advance(days=2)
    assert service.stats() == {
        "open": 2,
        "done": 1,
        "overdue": 1,
        "open_by_priority": {"low": 0, "normal": 0, "high": 1, "urgent": 1},
        "completion_rate": 0.333,
    }


def test_stats_of_an_empty_board(service):
    assert service.stats()["completion_rate"] is None
