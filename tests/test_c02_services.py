"""C02: прошедшие записи клиентки и их исход (schedule.services)."""
from datetime import date, time

import pytest

from accounts.models import LessonType
from core import timeutil
from schedule import services
from schedule.models import Booking, Slot

MON = date(2026, 11, 9)


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    monkeypatch.setattr(timeutil, "now_local", lambda: timeutil.local_dt(MON, time(12, 30)))


def make(client, d, start, status=Booking.Status.ACTIVE, **extra):
    s = Slot.objects.create(date=d, start_time=start, end_time=time(start.hour + 1), kind=LessonType.INDIVIDUAL,
                            capacity=1)
    return Booking.objects.create(client=client, slot=s, date=d, status=status, **extra)


def test_past_bookings_lists_past_and_started_today_newest_first(client_user):
    old = make(client_user, date(2026, 11, 4), time(12))
    older = make(client_user, date(2026, 10, 30), time(14))
    started = make(client_user, MON, time(12))  # окно началось в 12:00, сейчас 12:30
    assert services.past_bookings(client_user) == [started, old, older]


def test_past_bookings_skips_future_and_not_started_and_other_clients(client_user, make_client):
    make(client_user, MON, time(15))  # сегодня, но ещё не началось
    make(client_user, date(2026, 11, 10), time(12))
    make(client_user, date(2026, 11, 11), time(12), status=Booking.Status.CANCELLED_BY_CLIENT)
    make(make_client(phone="+77012223344", first_name="Дана", last_name="Ким"), date(2026, 11, 4), time(12))
    assert services.past_bookings(client_user) == []


def test_past_bookings_keeps_cancelled_and_limits(client_user):
    cancelled = make(client_user, date(2026, 11, 4), time(12), status=Booking.Status.CANCELLED_BY_COACH)
    for i in range(1, 33):
        make(client_user, date(2026, 10, 1) + (date(2026, 10, 2) - date(2026, 10, 1)) * i, time(12))
    result = services.past_bookings(client_user)
    assert len(result) == 30 and result[0] == cancelled
    assert len(services.past_bookings(client_user, limit=2)) == 2


@pytest.mark.parametrize("status, expected", [
    (Booking.Status.ACTIVE, "attended"),
    (Booking.Status.CANCELLED_BY_CLIENT, "cancelled_by_client"),
    (Booking.Status.CANCELLED_BY_COACH, "cancelled_by_coach"),
    (Booking.Status.REMOVED_BY_COACH, "cancelled_by_coach"),
    (Booking.Status.NO_SHOW, "no_show"),
])
def test_booking_outcome(client_user, status, expected):
    assert services.booking_outcome(make(client_user, date(2026, 11, 4), time(12), status=status)) == expected
