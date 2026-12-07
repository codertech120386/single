import datetime as dt

import pytest

from taskboard.service import TaskService
from taskboard.store import Store

NOW = dt.datetime(2026, 12, 7, 9, 30, tzinfo=dt.UTC)


class Clock:
    """A clock a test moves by hand."""

    def __init__(self, now: dt.datetime = NOW):
        self.now = now

    def __call__(self) -> dt.datetime:
        return self.now

    def advance(self, **kw) -> None:
        self.now += dt.timedelta(**kw)


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def store():
    s = Store()
    yield s
    s.close()


@pytest.fixture
def service(store, clock):
    return TaskService(store, clock)
