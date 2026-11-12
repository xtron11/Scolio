"""T04: перенос на другой день, запись на окно, подписи кандидатов, «Все записи» (сервисы и грамматика)."""
from datetime import date, time
from types import SimpleNamespace

import pytest

from accounts.models import LessonType
from core import timeutil
from core.grammar import accusative_name
from homework.models import Homework
from schedule import services
from schedule.models import Booking, Slot

MON = date(2026, 11, 9)
TUE = date(2026, 11, 10)
WED = date(2026, 11, 11)
THU = date(2026, 11, 12)
FRI = date(2026, 11, 13)
IND, GRP = LessonType.INDIVIDUAL, LessonType.GROUP


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    monkeypatch.setattr(timeutil, "now_local", lambda: timeutil.local_dt(MON, time(13, 30)))


def slot(d=MON, start=time(12), kind=IND):
    return Slot.objects.create(date=d, start_time=start, end_time=time(start.hour + 1), kind=kind,
                               capacity=2 if kind == GRP else 1)


def book(client, s, **kw):
    return Booking.objects.create(client=client, slot=s, date=s.date, **kw)


def old(user):
    user.date_joined = timeutil.local_dt(date(2026, 10, 1), time(9, 0))
    user.save()
    return user


# ---------- accusative_name ----------

@pytest.mark.parametrize("name, last, expected", [
    ("Тимур", "Нургалиев", "Тимура"), ("Ержан", "Тулегенов", "Ержана"), ("Асель", "Нурова", "Асель"),
    ("Алия", "Иванова", "Алию"), ("Мария", "Лим", "Марию"), ("Ольга", "Петрова", "Ольгу"),
    ("Сергей", "Ким", "Сергея"), ("Любовь", "Иванова", "Любовь"), ("Игорь", "Ли", "Игоря"),
])
def test_accusative_name_by_gender_of_user(name, last, expected):
    assert accusative_name(SimpleNamespace(first_name=name, last_name=last)) == expected


def test_accusative_name_string_defaults_to_male_and_keeps_unknown():
    assert accusative_name("Арман") == "Армана"
    assert accusative_name("Арман", female=True) == "Арман"
    assert accusative_name("") == "" and accusative_name("Али") == "Али"


# ---------- move_days ----------

def test_move_days_lists_days_with_slots_and_zero_for_unsuitable(client_user):
    mine = book(client_user, slot(kind=GRP, start=time(13)))  # группа сегодня
    slot(d=TUE, start=time(10))                     # только индивидуальное — подходящих нет
    slot(d=WED, start=time(13), kind=GRP)           # подходит
    slot(d=THU, start=time(12), kind=GRP)
    slot(d=THU, start=time(13), kind=GRP)
    mine = Booking.objects.select_related("slot", "client").get(pk=mine.pk)
    days = services.move_days(mine)
    assert days == [{"date": TUE, "slots_count": 0}, {"date": WED, "slots_count": 1},
                    {"date": THU, "slots_count": 2}]


def test_move_days_skips_full_slots_and_days_client_is_busy(make_client, client_user):
    grp_user = make_client(phone="+77010000011", lesson_type=GRP)
    mine = book(grp_user, slot(kind=GRP))
    full = slot(d=TUE, kind=GRP)
    book(make_client(phone="+77010000012", lesson_type=GRP), full)
    book(make_client(phone="+77010000013", lesson_type=GRP), full)
    busy_day = slot(d=WED, kind=GRP)
    book(grp_user, slot(d=WED, start=time(15), kind=GRP))  # у неё уже есть запись в среду
    mine = Booking.objects.select_related("slot").get(pk=mine.pk)
    counts = {d["date"]: d["slots_count"] for d in services.move_days(mine)}
    assert counts == {TUE: 0, WED: 0} and busy_day.date == WED


def test_move_days_respects_limit_and_starts_tomorrow(client_user):
    mine = book(client_user, slot())
    slot(d=MON, start=time(16))  # сегодня — не «другой день»
    for i in range(10, 20):
        slot(d=date(2026, 11, i), start=time(14))
    mine = Booking.objects.select_related("slot").get(pk=mine.pk)
    days = services.move_days(mine, limit=4)
    assert [d["date"] for d in days] == [date(2026, 11, i) for i in (10, 11, 12, 13)]


# ---------- bookable_slots_for ----------

def test_bookable_slots_for_matches_kind_free_place_and_not_started(make_client, client_user):
    started = slot(start=time(13))                      # началось в 13:00, сейчас 13:30
    ok = slot(start=time(15))
    slot(start=time(16), kind=GRP)                      # другой тип
    full = slot(start=time(17))
    book(make_client(phone="+77010000021"), full)
    assert services.bookable_slots_for(client_user, MON) == [ok] and started.pk != ok.pk


def test_bookable_slots_for_empty_if_client_booked_that_day_or_past(client_user):
    book(client_user, slot(start=time(15)))
    slot(start=time(16))
    assert services.bookable_slots_for(client_user, MON) == []
    assert services.bookable_slots_for(client_user, date(2026, 11, 8)) == []


# ---------- candidate_label ----------

def test_candidate_label_upcoming_booking_wins(client_user):
    old(client_user)
    book(client_user, slot(d=WED))
    assert services.candidate_label(client_user, MON) == "записан на ср, 11 ноября"


def test_candidate_label_days_without_homework(client_user):
    old(client_user)
    for d in (date(2026, 11, 3), date(2026, 11, 6)):
        Homework.objects.create(client=client_user, date=d, drive_file_id=f"f{d.day}", duration_sec=60)
    # пропущены 7, 8 и 9 — нет: 9 — сегодня; считаем до вчера: 8 и 7 → «2 дня»
    assert services.candidate_label(client_user, MON) == "2 дня без ДЗ"


def test_candidate_label_last_training(client_user):
    old(client_user)
    Homework.objects.create(client=client_user, date=date(2026, 11, 8), drive_file_id="f", duration_sec=60)
    book(client_user, slot(d=date(2026, 11, 6)))
    assert services.candidate_label(client_user, MON) == "последняя тренировка — пт, 6 ноября"


def test_candidate_label_new_client_and_gender(make_client):
    fresh = old(make_client(phone="+77010000031", first_name="Асель", last_name="Нурова"))
    Homework.objects.create(client=fresh, date=date(2026, 11, 8), drive_file_id="f", duration_sec=60)
    assert services.candidate_label(fresh, MON) == "ещё не занималась"


# ---------- week_days(detail=True) ----------

def test_week_days_default_has_no_slots_key(client_user):
    slot(d=TUE)
    assert all("slots" not in d for d in services.week_days(MON))


def test_week_days_detail_lists_slots_people_and_ended(make_client, client_user):
    ended = slot(start=time(12))                         # окончилось в 13:00 (сейчас 13:30)
    book(client_user, ended)
    grp = slot(d=TUE, start=time(13), kind=GRP)
    book(make_client(phone="+77010000041", lesson_type=GRP), grp)
    week = services.week_days(MON, detail=True)
    mon, tue, wed = week[0], week[1], week[2]
    assert [s["slot"].pk for s in mon["slots"]] == [ended.pk] and mon["slots"][0]["ended"] is True
    assert [p.pk for p in mon["slots"][0]["people"]] == [client_user.pk]
    assert tue["slots"][0]["active_count"] == 1 and tue["slots"][0]["free"] == 1 and tue["slots"][0]["ended"] is False
    assert wed["slots"] == [] and mon["people"] == 1 and mon["has_slots"] is True
