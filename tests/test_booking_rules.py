"""Таск 03: правила записи в schedule.services (бриф: вместимость, одна запись в день, срок отмены, тип окна)."""
from datetime import date, time

import pytest

from accounts.models import LessonType
from core import timeutil
from notifications.models import Notification
from schedule import services
from schedule.models import Booking, Slot
from schedule.services import BookingError

MON = date(2026, 11, 9)   # понедельник — «сегодня» в тестах
THU = date(2026, 11, 12)
FRI = date(2026, 11, 13)


@pytest.fixture
def clock(monkeypatch):
    state = {"now": timeutil.local_dt(MON, time(10, 0))}
    monkeypatch.setattr(timeutil, "now_local", lambda: state["now"])

    def set_now(d, t):
        state["now"] = timeutil.local_dt(d, t)
    return set_now


@pytest.fixture(autouse=True)
def _clock(clock):
    return clock


def slot(d=THU, start=time(12), end=time(13), kind=LessonType.INDIVIDUAL):
    return Slot.objects.create(date=d, start_time=start, end_time=end, kind=kind,
                               capacity=2 if kind == LessonType.GROUP else 1)


@pytest.fixture
def ind(make_client):
    return make_client()


@pytest.fixture
def ind2(make_client):
    return make_client(phone="+77012223344", first_name="Дана", last_name="Ким")


@pytest.fixture
def grp(make_client):
    def _make(n):
        return make_client(phone=f"+7705000000{n}", first_name=f"Гр{n}", last_name="Группа",
                           lesson_type=LessonType.GROUP)
    return _make


# ---------- вместимость ----------

def test_individual_slot_holds_one(ind, ind2):
    s = slot()
    services.book(ind, s.pk)
    assert services.slot_state_for(ind2, s) == "full"
    with pytest.raises(BookingError) as e:
        services.book(ind2, s.pk)
    assert e.value.message == "Это время только что заняли — выберите другое"
    assert Booking.objects.filter(slot=s, status="active").count() == 1


def test_group_slot_holds_two_last_place_goes_once(grp):
    s = slot(kind=LessonType.GROUP)
    a, b, c = grp(1), grp(2), grp(3)
    services.book(a, s.pk)
    assert services.slot_state_for(b, s) == "free"  # одно место ещё есть, число мест не важно клиенту
    services.book(b, s.pk)
    assert services.slot_state_for(c, s) == "full"
    with pytest.raises(BookingError):
        services.book(c, s.pk)
    assert s.bookings.filter(status="active").count() == 2


def test_cancelled_bookings_free_the_place(ind, ind2):
    s = slot()
    b = services.book(ind, s.pk)
    services.cancel_by_client(ind, b.pk)
    assert services.slot_state_for(ind2, s) == "free"
    services.book(ind2, s.pk)


# ---------- одна запись в день ----------

def test_one_booking_per_day(ind):
    s12, s14 = slot(), slot(start=time(14), end=time(15))
    services.book(ind, s12.pk)
    assert services.slot_state_for(ind, s12) == "mine"
    assert services.slot_state_for(ind, s14) == "blocked"
    with pytest.raises(BookingError) as e:
        services.book(ind, s14.pk)
    assert e.value.message == "В этот день вы уже записаны на 12:00. На один день можно записаться только один раз."
    # другой день — можно
    services.book(ind, slot(d=FRI).pk)


# ---------- тип окна ----------

def test_foreign_kind_is_refused(ind):
    s = slot(kind=LessonType.GROUP)
    with pytest.raises(BookingError):
        services.book(ind, s.pk)
    assert not Booking.objects.exists()


# ---------- прошедшее время ----------

def test_started_slot_today_is_unavailable(ind, clock):
    clock(MON, time(12, 30))
    past, later = slot(d=MON, start=time(12), end=time(13)), slot(d=MON, start=time(14), end=time(15))
    assert services.slot_state_for(ind, past) == "blocked"
    assert services.slot_state_for(ind, later) == "free"
    with pytest.raises(BookingError):
        services.book(ind, past.pk)


# ---------- срок отмены ----------

def test_cancel_until_2359_day_before(ind, clock):
    b = services.book(ind, slot().pk)
    assert services.cancel_deadline(b) == timeutil.local_dt(date(2026, 11, 11), time(23, 59))
    clock(date(2026, 11, 11), time(23, 58))
    assert services.can_client_cancel(b) is True
    clock(THU, time(0, 1))
    assert services.can_client_cancel(b) is False
    with pytest.raises(BookingError) as e:
        services.cancel_by_client(ind, b.pk)
    assert e.value.message == "Тренировка сегодня — отменить уже нельзя"
    b.refresh_from_db()
    assert b.status == "active"


def test_cancel_before_deadline(ind, clock):
    b = services.book(ind, slot().pk)
    clock(date(2026, 11, 11), time(23, 59))
    services.cancel_by_client(ind, b.pk)
    b.refresh_from_db()
    assert b.status == Booking.Status.CANCELLED_BY_CLIENT


def test_cannot_cancel_someone_elses_booking(ind, ind2):
    b = services.book(ind, slot().pk)
    with pytest.raises(BookingError):
        services.cancel_by_client(ind2, b.pk)


# ---------- ДЗ в день тренировки ----------

def test_homework_required_rule(ind):
    assert services.homework_required(ind, date(2026, 11, 8)) is False  # до создания аккаунта
    assert services.homework_required(ind, MON) is True
    b = services.book(ind, slot().pk)
    assert services.active_booking_on(ind, THU) == b
    assert services.homework_required(ind, THU) is False
    services.coach_cancel(b.pk)
    assert services.homework_required(ind, THU) is True


# ---------- действия инструктора ----------

def _last(user):
    return Notification.objects.filter(user=user).first()


def test_coach_book_notifies(ind, ind2):
    s = slot(start=time(13), end=time(14))
    assert services.bookable_clients(s) == sorted([ind, ind2], key=lambda u: (u.last_name, u.first_name))
    b = services.coach_book(ind.pk, s.pk)
    assert b.status == "active"
    n = _last(ind)
    assert n.kind == "booked" and n.text == "Инструктор записал вас на чт, 12 ноября, 13:00"
    assert n.link == "/booking/"
    # записанный в этот день и чужой тип в список не попадают; полное окно — отказ
    assert services.bookable_clients(slot(start=time(15), end=time(16))) == [ind2]
    with pytest.raises(BookingError):
        services.coach_book(ind2.pk, s.pk)


def test_bookable_clients_by_kind(ind, grp):
    g = grp(1)
    assert services.bookable_clients(slot(kind=LessonType.GROUP)) == [g]
    with pytest.raises(BookingError):
        services.coach_book(ind.pk, slot(d=FRI, kind=LessonType.GROUP).pk)


def test_coach_move(ind, ind2):
    b = services.coach_book(ind.pk, slot(start=time(13), end=time(14)).pk)
    free_thu = slot(start=time(15), end=time(16))
    busy_thu = slot(start=time(16), end=time(17))
    services.coach_book(ind2.pk, busy_thu.pk)
    slot(start=time(17), end=time(18), kind=LessonType.GROUP)
    assert services.move_targets(b, THU) == [free_thu]

    fri = slot(d=FRI, start=time(12), end=time(13))
    moved = services.coach_move(b.pk, fri.pk)
    assert moved.slot == fri and moved.date == FRI and moved.status == "active"
    n = _last(ind)
    assert n.kind == "moved"
    assert n.text == "Тренировка перенесена: чт, 12 ноября, 13:00 → пт, 13 ноября, 12:00"
    assert n.link == "/booking/"


def test_coach_move_refuses_full_slot_and_busy_day(ind, ind2):
    b = services.coach_book(ind.pk, slot().pk)
    full = slot(start=time(14), end=time(15))
    services.coach_book(ind2.pk, full.pk)
    with pytest.raises(BookingError):
        services.coach_move(b.pk, full.pk)
    # на другой день действует «одна запись в день»
    other = services.coach_book(ind2.pk, slot(d=FRI).pk)
    assert services.move_targets(other, THU) == []
    with pytest.raises(BookingError):
        services.coach_move(other.pk, slot(d=THU, start=time(16), end=time(17)).pk)


def test_coach_cancel_and_restore(ind, ind2):
    s = slot()
    b = services.coach_book(ind.pk, s.pk)
    services.coach_cancel(b.pk)
    b.refresh_from_db()
    assert b.status == Booking.Status.CANCELLED_BY_COACH
    n = _last(ind)
    assert n.kind == "cancelled_by_coach"
    assert n.text == "Тренировка чт, 12 ноября, 12:00 отменена — пришлите ДЗ за этот день"
    assert n.link == "/homework/"

    restored = services.coach_restore(b.pk)
    assert restored.status == "active"
    assert Notification.objects.filter(user=ind).count() == 3

    # место заняли — вернуть нельзя
    services.coach_cancel(b.pk)
    services.coach_book(ind2.pk, s.pk)
    with pytest.raises(BookingError):
        services.coach_restore(b.pk)


def test_coach_restore_refused_when_client_booked_elsewhere_that_day(ind):
    b = services.coach_book(ind.pk, slot().pk)
    services.coach_cancel(b.pk)
    services.coach_book(ind.pk, slot(start=time(14), end=time(15)).pk)
    with pytest.raises(BookingError):
        services.coach_restore(b.pk)


def test_coach_remove(ind):
    b = services.coach_book(ind.pk, slot(start=time(13), end=time(14)).pk)
    services.coach_remove(b.pk)
    b.refresh_from_db()
    assert b.status == Booking.Status.REMOVED_BY_COACH
    n = _last(ind)
    assert n.kind == "removed" and n.text == "Вас убрали с тренировки чт, 12 ноября, 13:00"
    assert services.homework_required(ind, THU) is True


def test_toggle_attended(ind):
    b = services.coach_book(ind.pk, slot().pk)
    before = Notification.objects.count()
    assert services.toggle_attended(b.pk).attended is True
    assert services.toggle_attended(b.pk).attended is False
    assert Notification.objects.count() == before  # отметка прихода — без уведомления


# ---------- нарезка и создание окон ----------

def test_slice_interval_drops_short_tail():
    assert services.slice_interval(time(12), time(16), 90) == [(time(12), time(13, 30)), (time(13, 30), time(15))]
    assert services.slice_interval(time(9), time(12), 60) == [(time(9), time(10)), (time(10), time(11)), (time(11), time(12))]
    assert services.slice_interval(time(17), time(17, 30), 45) == []


def test_preview_marks_existing(db):
    slot(d=THU, start=time(13), end=time(14))
    items = services.preview_slots([THU, FRI], time(12), time(14), 60, LessonType.INDIVIDUAL)
    assert [(i["date"], i["start"], i["exists"]) for i in items] == [
        (THU, time(12), False), (THU, time(13), True), (FRI, time(12), False), (FRI, time(13), False)]
    assert all(i["kind"] == "individual" and i["end"].hour == i["start"].hour + 1 for i in items)


def test_create_slots_skips_existing_and_notifies_matching(ind, make_client, grp, clock):
    off = make_client(phone="+77013334455", first_name="Без", last_name="Оповещений", notify_new_slots=False)
    g = grp(1)
    slot(d=THU, start=time(13), end=time(14))
    items = services.preview_slots([THU, FRI], time(12), time(14), 60, LessonType.INDIVIDUAL)
    created = services.create_slots(items, notify_clients=True)
    assert created == 3
    assert Slot.objects.filter(date=FRI, start_time=time(12), capacity=1).exists()
    n = Notification.objects.get(user=ind)
    assert n.kind == "slots_opened" and n.text == "Открыта запись на 12, 13 ноября" and n.link == "/booking/"
    assert not Notification.objects.filter(user__in=[off, g]).exists()

    group_item = dict(items[0], date=FRI, start=time(15), end=time(16), kind=LessonType.GROUP, exists=False)
    assert services.create_slots([group_item], notify_clients=False) == 1
    assert Slot.objects.get(date=FRI, start_time=time(15)).capacity == 2
    assert not Notification.objects.filter(user=g).exists()


def test_create_slots_group_notifies_only_group(ind, grp):
    g = grp(1)
    items = services.preview_slots([FRI], time(12), time(13), 60, LessonType.GROUP)
    assert services.create_slots(items, notify_clients=True) == 1
    assert Notification.objects.get(user=g).text == "Открыта запись на 13 ноября"
    assert not Notification.objects.filter(user=ind).exists()

