"""SQLite persistence, on a real database file: what goes in comes out, filters, order, pages."""

import datetime as dt

import pytest

from taskboard.store import NotFound, Store

NOW = dt.datetime(2026, 12, 7, 9, 30, tzinfo=dt.UTC)


@pytest.fixture
def db(tmp_path):
    s = Store(str(tmp_path / "tasks.db"))
    yield s
    s.close()


def add(db, title, **kw):
    return db.add({"title": title, **kw}, NOW)


def test_round_trip_keeps_every_field(db):
    t = add(db, "write docs", notes="the API", priority="high", tags=["docs", "api"], due=dt.date(2026, 12, 31))
    got = db.get(t.id)
    assert (got.title, got.notes, got.priority, got.tags, got.due) == (
        "write docs",
        "the API",
        "high",
        ["docs", "api"],
        dt.date(2026, 12, 31),
    )
    assert got.created_at == NOW and got.status == "open" and got.completed_at is None


def test_data_survives_reopening_the_database(tmp_path):
    path = str(tmp_path / "persist.db")
    s = Store(path)
    add(s, "keep me")
    s.close()
    s2 = Store(path)
    assert [t.title for t in s2.list().items] == ["keep me"]
    s2.close()


def test_ids_are_not_reused_after_delete(db):
    a = add(db, "a")
    db.delete(a.id)
    assert add(db, "b").id == a.id + 1


def test_update_changes_only_what_is_given(db):
    t = add(db, "t", notes="keep", tags=["x"])
    u = db.update(t.id, {"priority": "urgent", "due": dt.date(2027, 1, 1)})
    assert (u.priority, u.due, u.notes, u.tags) == ("urgent", dt.date(2027, 1, 1), "keep", ["x"])


def test_update_with_nothing_is_a_read(db):
    t = add(db, "t")
    assert db.update(t.id, {}).title == "t"


@pytest.mark.parametrize("op", ["get", "delete"])
def test_missing(db, op):
    with pytest.raises(NotFound):
        getattr(db, op)(42)


def test_update_missing(db):
    with pytest.raises(NotFound):
        db.update(42, {"title": "x"})


def test_order_is_urgency_then_due_then_age(db):
    add(db, "normal-no-due")
    add(db, "high-late", priority="high", due=dt.date(2026, 12, 20))
    add(db, "high-soon", priority="high", due=dt.date(2026, 12, 10))
    add(db, "urgent", priority="urgent")
    add(db, "low", priority="low")
    assert [t.title for t in db.list().items] == ["urgent", "high-soon", "high-late", "normal-no-due", "low"]


def test_filters_combine(db):
    add(db, "a", priority="high", tags=["api"])
    add(db, "b", priority="high", tags=["ui"])
    add(db, "c", priority="low", tags=["api"])
    assert [t.title for t in db.list(priority="high", tag="api").items] == ["a"]


def test_tag_filter_matches_whole_tags(db):
    add(db, "a", tags=["api-v2"])
    add(db, "b", tags=["api"])
    assert [t.title for t in db.list(tag="api").items] == ["b"]


def test_due_before(db):
    add(db, "past", due=dt.date(2026, 12, 1))
    add(db, "future", due=dt.date(2027, 1, 1))
    add(db, "none")
    assert [t.title for t in db.list(due_before=dt.date(2026, 12, 7)).items] == ["past"]


def test_pages(db):
    for i in range(7):
        add(db, f"t{i}")
    first, last = db.list(limit=3), db.list(limit=3, offset=6)
    assert first.total == 7 and len(first.items) == 3 and [t.title for t in last.items] == ["t6"]


def test_counts(db):
    add(db, "a", priority="urgent")
    b = add(db, "b")
    db.update(b.id, {"status": "done", "completed_at": NOW})
    assert db.counts() == {"status": {"open": 1, "done": 1}, "open_by_priority": {"urgent": 1}}
