"""Validation of what a client sends: every rule, and every problem reported at once."""

import datetime as dt

import pytest

from taskboard.models import MAX_NOTES, MAX_TAGS, MAX_TITLE, Task, ValidationError, normalize_tags, parse_due, validate_new, validate_patch


class TestValidateNew:
    def test_minimal_task_gets_defaults(self):
        assert validate_new({"title": "Write the report"}) == {
            "title": "Write the report",
            "priority": "normal",
            "notes": "",
            "tags": [],
            "due": None,
        }

    def test_title_is_trimmed(self):
        assert validate_new({"title": "  ship it  "})["title"] == "ship it"

    @pytest.mark.parametrize("title", [None, "", "   ", 42, ["a"]])
    def test_title_is_required(self, title):
        with pytest.raises(ValidationError) as e:
            validate_new({"title": title})
        assert e.value.errors == {"title": "is required"}

    def test_title_length_limit(self):
        validate_new({"title": "x" * MAX_TITLE})
        with pytest.raises(ValidationError) as e:
            validate_new({"title": "x" * (MAX_TITLE + 1)})
        assert "title" in e.value.errors

    @pytest.mark.parametrize("priority", ["low", "normal", "high", "urgent"])
    def test_known_priorities(self, priority):
        assert validate_new({"title": "t", "priority": priority})["priority"] == priority

    @pytest.mark.parametrize("priority", ["URGENT", "critical", "", None, 3])
    def test_unknown_priority(self, priority):
        with pytest.raises(ValidationError) as e:
            validate_new({"title": "t", "priority": priority})
        assert e.value.errors["priority"].startswith("one of low")

    def test_notes_limit(self):
        with pytest.raises(ValidationError) as e:
            validate_new({"title": "t", "notes": "n" * (MAX_NOTES + 1)})
        assert "notes" in e.value.errors

    def test_unknown_field_is_refused(self):
        with pytest.raises(ValidationError) as e:
            validate_new({"title": "t", "status": "done"})
        assert e.value.errors == {"body": "unknown field 'status'"}

    def test_every_problem_is_reported_at_once(self):
        with pytest.raises(ValidationError) as e:
            validate_new({"title": "", "priority": "nope", "due": "tomorrow", "tags": "a,b"})
        assert set(e.value.errors) == {"title", "priority", "due", "tags"}

    @pytest.mark.parametrize("body", [None, [], "title", 7])
    def test_body_must_be_an_object(self, body):
        with pytest.raises(ValidationError) as e:
            validate_new(body)
        assert e.value.errors == {"body": "must be a JSON object"}


class TestTags:
    def test_normalized_and_deduplicated_in_order(self):
        assert normalize_tags([" Backend", "api", "backend", "", "API "]) == ["backend", "api"]

    def test_none_is_no_tags(self):
        assert normalize_tags(None) == []

    @pytest.mark.parametrize("raw", ["a,b", [1, 2], {"a": 1}])
    def test_must_be_a_list_of_strings(self, raw):
        with pytest.raises(ValidationError):
            normalize_tags(raw)

    @pytest.mark.parametrize("tag", ["has space", "-leading", "x" * 25, "emoji🙂", "under_score"])
    def test_invalid_tag(self, tag):
        with pytest.raises(ValidationError) as e:
            normalize_tags([tag])
        assert "invalid tag" in e.value.errors["tags"]

    def test_tag_limit(self):
        normalize_tags([f"t{i}" for i in range(MAX_TAGS)])
        with pytest.raises(ValidationError) as e:
            normalize_tags([f"t{i}" for i in range(MAX_TAGS + 1)])
        assert e.value.errors == {"tags": f"at most {MAX_TAGS} tags"}


class TestDue:
    def test_iso_date(self):
        assert parse_due("2026-12-31") == dt.date(2026, 12, 31)

    @pytest.mark.parametrize("raw", [None, ""])
    def test_empty_is_none(self, raw):
        assert parse_due(raw) is None

    @pytest.mark.parametrize("raw", ["31/12/2026", "2026-02-30", "soon", 20261231])
    def test_not_a_date(self, raw):
        with pytest.raises(ValidationError) as e:
            parse_due(raw)
        assert e.value.errors == {"due": "must be a date like 2026-12-31"}


class TestValidatePatch:
    def test_subset_of_fields(self):
        assert validate_patch({"priority": "high"}) == {"priority": "high"}

    def test_clearing_the_due_date(self):
        assert validate_patch({"due": None}) == {"due": None}

    def test_empty_patch_is_refused(self):
        with pytest.raises(ValidationError) as e:
            validate_patch({})
        assert e.value.errors == {"body": "nothing to change"}

    @pytest.mark.parametrize("field", ["status", "id", "created_at"])
    def test_fixed_fields_cannot_change(self, field):
        with pytest.raises(ValidationError) as e:
            validate_patch({field: "x"})
        assert e.value.errors == {"body": f"cannot change {field!r}"}

    def test_title_cannot_be_emptied(self):
        with pytest.raises(ValidationError) as e:
            validate_patch({"title": " "})
        assert e.value.errors == {"title": "cannot be empty"}


class TestTask:
    def test_overdue_only_when_open_and_past_due(self):
        today = dt.date(2026, 12, 7)
        assert Task(1, "t", due=dt.date(2026, 12, 6)).is_overdue(today)
        assert not Task(1, "t", due=dt.date(2026, 12, 7)).is_overdue(today)
        assert not Task(1, "t").is_overdue(today)
        assert not Task(1, "t", status="done", due=dt.date(2026, 12, 1)).is_overdue(today)

    def test_to_dict_uses_iso_and_z(self):
        t = Task(3, "t", due=dt.date(2026, 12, 31), created_at=dt.datetime(2026, 12, 7, 9, 30, tzinfo=dt.UTC))
        d = t.to_dict(dt.date(2026, 12, 7))
        assert d["due"] == "2026-12-31"
        assert d["created_at"] == "2026-12-07T09:30:00Z"
        assert d["overdue"] is False
        assert "overdue" not in t.to_dict()
