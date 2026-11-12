"""T03 (R28.1): день, отменённый инструктором со снятой галочкой «пришлёт домашку» (hw_waived), — не пропуск в статистике."""
from datetime import date, time

import pytest

from accounts.models import LessonType
from core import timeutil
from homework.models import Homework
from schedule.models import Booking, Slot
from stats import services as stats

D1, D2, D3, D4 = date(2026, 11, 6), date(2026, 11, 7), date(2026, 11, 8), date(2026, 11, 9)  # D4 — сегодня


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    monkeypatch.setattr(timeutil, "now_local", lambda: timeutil.local_dt(D4, time(20, 0)))


@pytest.fixture
def user(make_client):
    u = make_client()
    u.date_joined = timeutil.local_dt(D1, time(9, 0))
    u.save()
    return u


def cancelled(user, d, waived):
    s = Slot.objects.create(date=d, start_time=time(12), end_time=time(13), kind=LessonType.INDIVIDUAL, capacity=1)
    return Booking.objects.create(client=user, slot=s, date=d, status=Booking.Status.CANCELLED_BY_COACH,
                                  hw_waived=waived)


def hw(user, d):
    Homework.objects.create(client=user, date=d, drive_file_id=f"f-{d}", duration_sec=60)


def test_waived_day_is_not_missed_and_keeps_streak(user):
    hw(user, D1), hw(user, D3), hw(user, D4)
    cancelled(user, D2, waived=True)
    assert stats.day_status(user, D2) != stats.MISSED
    assert stats.streak(user) == 3  # D1, D3, D4 — отменённый без ДЗ D2 серию не рвёт
    assert stats.best_streak(user) == 3
    assert stats.hw_ratio(user, D1, D4) == (3, 3)  # D2 не входит в «из Y»


def test_cancelled_with_homework_required_is_still_missed(user):
    hw(user, D1), hw(user, D3), hw(user, D4)
    cancelled(user, D2, waived=False)
    assert stats.day_status(user, D2) == stats.MISSED
    assert stats.streak(user) == 2
    assert stats.hw_ratio(user, D1, D4) == (3, 4)
