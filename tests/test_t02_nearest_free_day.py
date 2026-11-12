"""T02: services.nearest_free_day — ближайший день со свободным окном типа клиента в горизонте записи."""
from datetime import date, time

import pytest

from accounts.models import LessonType
from core import timeutil
from schedule import services
from schedule.models import Slot

MON = date(2026, 11, 9)


@pytest.fixture(autouse=True)
def _clock(monkeypatch):
    now = timeutil.local_dt(MON, time(10, 0))
    monkeypatch.setattr(timeutil, "now_local", lambda: now)


def slot(d, kind=LessonType.INDIVIDUAL, start=time(12)):
    return Slot.objects.create(date=d, start_time=start, end_time=time(start.hour + 1), kind=kind,
                               capacity=2 if kind == LessonType.GROUP else 1)


@pytest.fixture
def me(make_client):
    return make_client()


def test_returns_first_day_after_with_free_slot(me):
    slot(date(2026, 11, 10))
    slot(date(2026, 11, 11))
    slot(date(2026, 11, 13))
    assert services.nearest_free_day(me, date(2026, 11, 10)) == date(2026, 11, 11)
    assert services.nearest_free_day(me, date(2026, 11, 11)) == date(2026, 11, 13)


def test_after_day_itself_is_not_counted(me):
    slot(date(2026, 11, 10))
    assert services.nearest_free_day(me, date(2026, 11, 10)) is None


def test_other_lesson_type_is_ignored(me):
    slot(date(2026, 11, 11), kind=LessonType.GROUP)
    slot(date(2026, 11, 12))
    assert services.nearest_free_day(me, date(2026, 11, 10)) == date(2026, 11, 12)


def test_full_and_blocked_days_are_skipped(me, make_client):
    other = make_client(phone="+77012223344", first_name="Дана", last_name="Ким")
    taken = slot(date(2026, 11, 11))
    services.book(other, taken.pk)  # окно занято
    mine_day = slot(date(2026, 11, 12))
    extra = slot(date(2026, 11, 12), start=time(15))
    services.book(me, mine_day.pk)  # на этот день у неё уже запись — второе окно blocked
    slot(date(2026, 11, 13))
    assert extra.pk
    assert services.nearest_free_day(me, date(2026, 11, 10)) == date(2026, 11, 13)


def test_started_window_today_is_not_free(me):
    slot(MON, start=time(9))
    assert services.nearest_free_day(me, date(2026, 11, 8)) is None


def test_horizon_is_four_weeks_from_monday(me):
    slot(date(2026, 12, 7))  # понедельник пятой недели — за горизонтом
    assert services.nearest_free_day(me, MON) is None
    slot(date(2026, 12, 6))  # воскресенье 4-й недели — последний день горизонта
    assert services.nearest_free_day(me, MON) == date(2026, 12, 6)
