"""T03 (R27.1, R28, R28.1): «Пришла?» только сегодня, «Отметить всех», отмена без ДЗ (hw_waived), неделя Пн–Вс."""
from datetime import date, time

import pytest

from accounts.models import LessonType
from bot import reminders
from core import timeutil
from notifications.models import Notification
from schedule import services
from schedule.models import Booking, Slot

MON = date(2026, 11, 9)
TUE = date(2026, 11, 10)
WED = date(2026, 11, 11)
SUN = date(2026, 11, 15)
IND, GRP = LessonType.INDIVIDUAL, LessonType.GROUP


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    monkeypatch.setattr(timeutil, "now_local", lambda: timeutil.local_dt(MON, time(10, 0)))


def slot(d=MON, start=time(12), kind=IND):
    return Slot.objects.create(date=d, start_time=start, end_time=time(start.hour + 1), kind=kind,
                               capacity=2 if kind == GRP else 1)


def book(client, s, **kw):
    return Booking.objects.create(client=client, slot=s, date=s.date, **kw)


@pytest.fixture
def old(make_client):
    def _make(**kw):
        user = make_client(**kw)
        user.date_joined = timeutil.local_dt(date(2026, 10, 1), time(9, 0))
        user.save()
        return user
    return _make


# ---------- «Пришла?» ----------

def test_toggle_attended_today_works(client_user):
    b = book(client_user, slot())
    assert services.toggle_attended(b.pk).attended is True
    assert services.toggle_attended(b.pk).attended is False


def test_toggle_attended_future_day_refused(client_user):
    b = book(client_user, slot(d=TUE))
    with pytest.raises(services.BookingError):
        services.toggle_attended(b.pk)
    b.refresh_from_db()
    assert b.attended is False


# ---------- «Отметить всех — пришли» ----------

def test_mark_all_attended_marks_only_active(make_client):
    a = make_client(phone="+77010000001", lesson_type=GRP)
    c = make_client(phone="+77010000002", lesson_type=GRP)
    g = slot(kind=GRP)
    ba = book(a, g)
    bc = book(c, g, status=Booking.Status.CANCELLED_BY_COACH)
    assert services.mark_all_attended(g.pk) == 1
    ba.refresh_from_db(), bc.refresh_from_db()
    assert ba.attended is True and bc.attended is False


def test_mark_all_attended_future_refused(client_user):
    s = slot(d=WED)
    b = book(client_user, s)
    with pytest.raises(services.BookingError):
        services.mark_all_attended(s.pk)
    b.refresh_from_db()
    assert b.attended is False


# ---------- отмена: «пришлёт домашку за этот день» ----------

def test_cancel_with_homework_keeps_old_text_and_requires_hw(old):
    user = old()
    b = book(user, slot())
    services.coach_cancel(b.pk)
    b.refresh_from_db()
    assert b.hw_waived is False
    assert services.homework_required(user, MON) is True
    text = Notification.objects.get(user=user, kind="cancelled_by_coach").text
    assert "пришлите ДЗ" in text


def test_cancel_without_homework_waives_day(old):
    user = old()
    b = book(user, slot(start=time(15)))
    services.coach_cancel(b.pk, hw_required=False)
    b.refresh_from_db()
    assert b.status == Booking.Status.CANCELLED_BY_COACH and b.hw_waived is True
    assert services.homework_required(user, MON) is False
    assert services.homework_required_ids([user], MON) == set()
    text = Notification.objects.get(user=user, kind="cancelled_by_coach").text
    assert text == "Инструктор отменил тренировку пн, 9 ноября, 15:00. Домашку за этот день присылать не нужно."


def test_waived_day_not_in_reminders(old):
    waived, other = old(phone="+77010000001"), old(phone="+77010000002", first_name="Дана")
    services.coach_cancel(book(waived, slot()).pk, hw_required=False)
    pending = [c.pk for c in reminders.hw_pending_clients(MON)]
    assert waived.pk not in pending and other.pk in pending


def test_waived_then_cancelled_again_with_hw_requires_hw(old):
    user = old()
    b = book(user, slot())
    services.coach_cancel(b.pk, hw_required=False)
    services.coach_restore(b.pk)
    services.coach_cancel(b.pk, hw_required=True)
    assert services.homework_required(user, MON) is True


# ---------- неделя Пн–Вс ----------

def test_week_days_seven_days_with_people(make_client):
    a, b = make_client(phone="+77010000001"), make_client(phone="+77010000002", lesson_type=GRP)
    book(a, slot())
    g = slot(start=time(13), kind=GRP)
    book(b, g)
    slot(d=WED)
    book(make_client(phone="+77010000003"), slot(d=WED, start=time(14)), status=Booking.Status.CANCELLED_BY_CLIENT)
    days = services.week_days(MON)
    assert [d["date"] for d in days] == [date(2026, 11, 9 + i) for i in range(7)]
    assert [d["label"] for d in days] == ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]
    assert [d["people"] for d in days] == [2, 0, 0, 0, 0, 0, 0]
    assert [d["has_slots"] for d in days] == [True, False, True, False, False, False, False]
    assert days[-1]["date"] == SUN
