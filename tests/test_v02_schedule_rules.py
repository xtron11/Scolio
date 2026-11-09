"""V02: правила расписания и окон в schedule.services — автоприход, «Не пришёл», запрет прошедших окон,
полоса дней, любая длительность, правка и пересечение окон, удаление окна."""
from datetime import date, time

import pytest

from accounts.models import LessonType
from core import timeutil
from notifications.models import Notification
from schedule import services
from schedule.models import Booking, Slot
from schedule.services import BookingError, Window

SUN = date(2026, 11, 8)
MON = date(2026, 11, 9)   # «сегодня»
WED = date(2026, 11, 11)
THU = date(2026, 11, 12)
FRI = date(2026, 11, 13)
PAST = "Это время уже прошло — выберите другое"
IND, GRP = LessonType.INDIVIDUAL, LessonType.GROUP


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    state = {"now": timeutil.local_dt(MON, time(10, 0))}
    monkeypatch.setattr(timeutil, "now_local", lambda: state["now"])

    def set_now(t, d=MON):
        state["now"] = timeutil.local_dt(d, t)
    return set_now


def slot(d=MON, start=time(12), end=time(13), kind=IND):
    return Slot.objects.create(date=d, start_time=start, end_time=end, kind=kind,
                               capacity=2 if kind == GRP else 1)


def book(client, s, status=Booking.Status.ACTIVE):
    return Booking.objects.create(client=client, slot=s, date=s.date, status=status)


@pytest.fixture
def ind(make_client):
    return make_client()


@pytest.fixture
def ind2(make_client):
    return make_client(phone="+77012223344", first_name="Тимур", last_name="Нургалиев")


# ---------- посещаемость ----------

def test_attendance_becomes_auto_after_start(ind, clock):
    b = book(ind, slot(start=time(12)))
    clock(time(11, 59))
    assert services.attendance(b) == "waiting"
    b.attended = True
    assert services.attendance(b) == "marked"
    clock(time(12, 1))
    assert services.attendance(b) == "auto"
    assert services.attendance(b, now=timeutil.local_dt(MON, time(11, 0))) == "marked"
    b.status = Booking.Status.NO_SHOW
    assert services.attendance(b) == "no_show"
    b.status = Booking.Status.CANCELLED_BY_COACH
    assert services.attendance(b) == "cancelled"


def test_slot_started_is_public(db, clock):
    s = slot(start=time(12))
    assert services.slot_started(s, timeutil.local_dt(MON, time(12))) is True
    assert services.slot_started(s) is False


def test_mark_no_show_only_after_start_then_restore(ind, clock):
    b = book(ind, slot(start=time(12)))
    with pytest.raises(BookingError):
        services.mark_no_show(b.pk)
    clock(time(12, 5))
    marked = services.mark_no_show(b.pk)
    assert marked.status == Booking.Status.NO_SHOW
    n = Notification.objects.get(user=ind)
    assert n.kind == Notification.Kind.NO_SHOW
    assert n.text == "Вы не пришли на тренировку пн, 9 ноября, 12:00 — пришлите ДЗ за этот день"
    assert n.link == "/homework/"
    assert services.homework_required(ind, MON) is True
    with pytest.raises(BookingError):
        services.mark_no_show(b.pk)  # уже не активна
    assert services.coach_restore(b.pk).status == Booking.Status.ACTIVE
    assert services.homework_required(ind, MON) is False


# ---------- прошедшие окна для инструктора ----------

def test_coach_book_and_move_refuse_started_slot(ind, ind2, clock):
    early, later = slot(start=time(9), end=time(10)), slot(start=time(15), end=time(16))
    with pytest.raises(BookingError) as e:
        services.coach_book(ind.pk, early.pk)
    assert e.value.message == PAST
    b = services.coach_book(ind.pk, later.pk)
    with pytest.raises(BookingError) as e:
        services.coach_move(b.pk, early.pk)
    assert e.value.message == PAST
    assert early not in services.move_targets(b, MON)
    assert services.move_targets(b, MON) == []


# ---------- полоса дней и строки дня ----------

def test_schedule_days_today_and_future_days_with_slots(ind, ind2):
    slot(d=SUN)                                   # прошлое — не показываем
    book(ind, slot(d=WED, start=time(12)))
    book(ind2, slot(d=WED, start=time(13)), status=Booking.Status.CANCELLED_BY_CLIENT)
    book(ind2, slot(d=FRI))
    slot(d=FRI, start=time(14), end=time(15))
    days = services.schedule_days(MON)
    assert [(d["date"], d["label"], d["people"]) for d in days] == [
        (MON, "Сегодня", 0), (WED, "Ср 11", 1), (FRI, "Пт 13", 1)]


def test_day_rows_have_attendance_and_no_candidates_for_started(ind, make_client, clock):
    make_client(phone="+77019990000", first_name="Свободный", last_name="Клиент")
    started = slot(start=time(9), end=time(10))
    b = book(ind, started)
    slot(start=time(15), end=time(16))
    rows = services.day_rows(MON, timeutil.now_local())
    assert [r["start"] for r in rows] == ["09:00", "15:00"]
    assert rows[0]["people"][0]["attendance"] == "auto" and rows[0]["people"][0]["booking"] == b
    assert rows[0]["can_add"] is False and rows[0]["candidates"] == []
    assert rows[1]["can_add"] is True and rows[1]["candidates"]


# ---------- окна ----------

def test_parse_duration():
    assert services.parse_duration("105") == 105
    assert services.parse_duration(15) == 15 and services.parse_duration("240") == 240
    for bad in ("14", "241", "abc", None, ""):
        with pytest.raises(ValueError):
            services.parse_duration(bad)


def test_build_windows_any_duration():
    assert services.build_windows(time(12), time(16), 105, IND) == [
        Window(time(12), time(13, 45), IND), Window(time(13, 45), time(15, 30), IND)]
    assert services.build_windows(time(17), time(17, 30), 45, GRP) == []


def test_window_conflicts(db):
    slot(d=THU, start=time(12), end=time(13))
    windows = [
        Window(time(13), time(14), IND),         # 0 — касается существующего, не пересекается
        Window(time(13, 30), time(14, 30), IND),  # 1 — пересекается с новым 0
        Window(time(12, 45), time(13), IND),     # 2 — пересекается с существующим 12:00–13:00
        Window(time(16), time(15), IND),         # 3 — конец раньше начала
        Window(time(17), time(17, 10), IND),     # 4 — короче 15 минут
    ]
    conflicts = services.window_conflicts(THU, windows)
    assert 0 in conflicts and conflicts[0] == "Пересекается с 13:30–14:30"
    assert conflicts[1] == "Пересекается с 13:00–14:00"
    assert conflicts[2] == "Пересекается с 12:00–13:00"
    assert conflicts[3] == "Конец должен быть позже начала"
    assert conflicts[4] == "Окно короче 15 минут"
    assert services.window_conflicts(THU, [Window(time(13), time(14), IND)]) == {}


def test_create_windows_keeps_edited_times_and_notifies(ind, make_client):
    g = make_client(phone="+77050000001", first_name="Гр", last_name="Группа", lesson_type=GRP)
    windows = [Window(time(12), time(13, 45), IND), Window(time(14), time(15, 30), GRP)]
    assert services.create_windows([SUN, THU, FRI], windows, notify_clients=True) == 4
    assert list(Slot.objects.filter(date=THU).values_list("start_time", "end_time", "kind", "capacity")) == [
        (time(12), time(13, 45), IND, 1), (time(14), time(15, 30), GRP, 2)]
    assert not Slot.objects.filter(date=SUN).exists()
    assert Notification.objects.get(user=ind).text == "Открыта запись на 12, 13 ноября"
    assert Notification.objects.get(user=g).kind == "slots_opened"


def test_create_windows_refuses_conflicts(db):
    slot(d=FRI, start=time(12), end=time(13))
    with pytest.raises(BookingError):
        services.create_windows([THU, FRI], [Window(time(12, 30), time(13, 30), IND)], notify_clients=False)
    with pytest.raises(BookingError):
        services.create_windows([THU], [Window(time(12), time(13), IND), Window(time(12, 30), time(14), IND)],
                                notify_clients=False)
    assert Slot.objects.count() == 1


def test_existing_slots(ind, ind2, clock):
    free = slot(d=THU, start=time(12))
    booked = slot(d=THU, start=time(14), end=time(15), kind=GRP)
    book(ind, booked)
    book(ind2, booked, status=Booking.Status.CANCELLED_BY_CLIENT)
    today = slot(d=MON, start=time(11), end=time(12))
    result = services.existing_slots([MON, THU, FRI])
    assert [r["slot"] for r in result[THU]] == [free, booked]
    assert result[THU][0]["people"] == [] and result[THU][1]["people"] == [ind]
    assert result[MON][0]["slot"] == today and result[MON][0]["started"] is False
    assert FRI not in result or result[FRI] == []
    clock(time(11, 30))
    assert services.existing_slots([MON])[MON][0]["started"] is True


def test_delete_slot_free_booked_and_started(ind, ind2, clock):
    free = slot(d=THU, start=time(12))
    assert services.delete_slot(free.pk) == []
    assert not Slot.objects.filter(pk=free.pk).exists()

    booked = slot(d=FRI, start=time(16), end=time(17), kind=GRP)
    book(ind, booked)
    book(ind2, booked)
    assert sorted(u.pk for u in services.delete_slot(booked.pk)) == sorted([ind.pk, ind2.pk])
    assert not Slot.objects.filter(pk=booked.pk).exists() and not Booking.objects.exists()
    for u in (ind, ind2):
        n = Notification.objects.get(user=u)
        assert n.kind == "cancelled_by_coach" and n.link == "/homework/"
        assert n.text == "Тренировка пт, 13 ноября, 16:00 отменена — пришлите ДЗ за этот день"
    assert services.homework_required(ind, FRI) is True

    running = slot(d=MON, start=time(9), end=time(10))
    with pytest.raises(BookingError) as e:
        services.delete_slot(running.pk)
    assert e.value.message == "Окно уже началось — удалить нельзя"
    assert Slot.objects.filter(pk=running.pk).exists()
