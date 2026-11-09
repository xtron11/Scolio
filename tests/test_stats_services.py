"""Таск 05: stats.services — статусы дней, серия, «ДЗ X из Y», сводка, таблица клиентов, плитки «Сегодня»."""
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from accounts.models import LessonType
from core import timeutil
from homework.models import Homework
from schedule.models import Booking, Slot
from stats import services as stats

TZ = ZoneInfo("Asia/Almaty")
TODAY = date(2026, 11, 9)  # понедельник


def day(n):
    """n дней назад (0 — сегодня)."""
    return TODAY - timedelta(days=n)


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    monkeypatch.setattr(timeutil, "now_local", lambda: timeutil.local_dt(TODAY, time(14, 0)))


def joined(user, d):
    user.date_joined = datetime(d.year, d.month, d.day, 9, 0, tzinfo=TZ)
    user.save()
    return user


@pytest.fixture
def me(client_user):
    return joined(client_user, date(2026, 10, 1))


def hw(user, d):
    return Homework.objects.create(client=user, date=d, drive_file_id="f", duration_sec=30)


def train(user, d, status=Booking.Status.ACTIVE, kind=LessonType.INDIVIDUAL, start=time(12)):
    slot = Slot.objects.filter(date=d, start_time=start).first() or Slot.objects.create(
        date=d, start_time=start, end_time=time(start.hour + 1), kind=kind,
        capacity=2 if kind == LessonType.GROUP else 1)
    return Booking.objects.create(client=user, slot=slot, date=d, status=status)


# ---------- day_status ----------

def test_day_status_all_kinds(me):
    hw(me, day(1))
    train(me, day(2))
    assert stats.day_status(me, day(1)) == "hw_done"
    assert stats.day_status(me, day(2)) == "training"
    assert stats.day_status(me, day(3)) == "missed"
    assert stats.day_status(me, day(0)) == "today"
    assert stats.day_status(me, day(-1)) == "future"
    assert stats.day_status(me, date(2026, 9, 30)) == "none"


def test_training_and_homework_same_day_is_training(me):
    hw(me, day(1))
    train(me, day(1))
    assert stats.day_status(me, day(1)) == "training"


def test_training_cancelled_by_coach_is_not_training(me):
    train(me, day(1), status=Booking.Status.CANCELLED_BY_COACH)
    assert stats.day_status(me, day(1)) == "missed"
    hw(me, day(1))
    assert stats.day_status(me, day(1)) == "hw_done"


def test_attended_flag_does_not_matter_for_training(me):
    b = train(me, day(1))
    b.attended = True
    b.save()
    assert stats.day_status(me, day(1)) == "training"


def test_today_without_homework_is_not_missed(me):
    assert stats.day_status(me, TODAY) == "today"
    hw(me, TODAY)
    assert stats.day_status(me, TODAY) == "hw_done"


def test_statuses_covers_every_day_of_range(me):
    hw(me, day(1))
    result = stats.statuses(me, day(2), day(-1))
    assert list(result) == [day(2), day(1), day(0), day(-1)]
    assert list(result.values()) == ["missed", "hw_done", "today", "future"]


def test_days_before_account_creation_are_none(client_user):
    joined(client_user, day(2))
    assert stats.statuses(client_user, day(4), day(1)) == {
        day(4): "none", day(3): "none", day(2): "missed", day(1): "missed"}


# ---------- серия ----------

def test_streak_counts_back_from_yesterday(me):
    for n in (1, 2, 3):
        hw(me, day(n))
    train(me, day(4))
    assert stats.streak(me) == 4  # сегодня ещё не сдано — не обрывает серию


def test_streak_adds_today_when_done(me):
    hw(me, day(1))
    hw(me, TODAY)
    assert stats.streak(me) == 2


def test_streak_zero_after_missed_yesterday(me):
    hw(me, day(2))
    assert stats.streak(me) == 0


def test_streak_stops_at_account_creation(client_user):
    joined(client_user, day(2))
    hw(client_user, day(1))
    hw(client_user, day(2))
    assert stats.streak(client_user) == 2


def test_best_streak_is_longest_run_ever(me):
    for n in (10, 11, 12, 13, 14):
        hw(me, day(n))
    hw(me, day(1))
    assert stats.best_streak(me) == 5
    assert stats.streak(me) == 1


def test_best_streak_ignores_future_bookings(me):
    train(me, day(-1))
    train(me, day(-2))
    assert stats.best_streak(me) == 0


# ---------- ДЗ X из Y ----------

def test_hw_ratio_excludes_training_days(me):
    hw(me, day(1))
    train(me, day(2))
    # день 3 пропущен, день 4 — тренировка и ДЗ вместе (тренировка), день 5 — ДЗ
    train(me, day(4))
    hw(me, day(4))
    hw(me, day(5))
    assert stats.hw_ratio(me, day(5), day(1)) == (2, 3)


def test_hw_ratio_today_counts_only_when_done(me):
    hw(me, day(1))
    assert stats.hw_ratio(me, day(1), TODAY) == (1, 1)
    hw(me, TODAY)
    assert stats.hw_ratio(me, day(1), TODAY) == (2, 2)


def test_hw_ratio_starts_at_account_creation(client_user):
    joined(client_user, day(3))
    hw(client_user, day(1))
    assert stats.hw_ratio(client_user, day(29), TODAY) == (1, 3)


def test_hw_ratio_cancelled_training_day_needs_homework(me):
    train(me, day(1), status=Booking.Status.CANCELLED_BY_COACH)
    assert stats.hw_ratio(me, day(1), day(1)) == (0, 1)


def test_period_summary(me):
    hw(me, day(1))
    hw(me, day(2))
    train(me, day(3))
    summary = stats.period_summary(me, day(4), day(-2))
    assert summary == {"hw_done": 2, "training": 1, "missed": 1}


# ---------- таблица клиентов ----------

@pytest.fixture
def team(make_client):
    a = joined(make_client("+77010000001", first_name="Асель", last_name="Бекова",
                           lesson_type=LessonType.GROUP), date(2026, 10, 1))
    b = joined(make_client("+77010000002", first_name="Дана", last_name="Касымова"), date(2026, 10, 1))
    c = joined(make_client("+77010000003", first_name="Ержан", last_name="Тулегенов"), date(2026, 10, 1))
    for n in range(1, 8):  # Бекова сдала 7 дней подряд, считая от вчера
        hw(a, day(n))
    for n in (1, 2):       # Касымова — 2 из 6 за неделю
        hw(b, day(n))
    train(c, day(1))       # Тулегенов: только тренировка, ДЗ нет — 0 из 5
    return a, b, c


def names(rows):
    return [r["name"] for r in rows]


def test_table_row_numbers(team):
    rows = {r["name"]: r for r in stats.clients_table(7)}
    bek = rows["Бекова Асель"]
    assert (bek["hw_x"], bek["hw_y"], bek["streak"], bek["trainings"], bek["last_label"]) == (6, 6, 7, 0, "вчера")
    kas = rows["Касымова Дана"]
    assert (kas["hw_x"], kas["hw_y"], kas["low"], kas["streak"]) == (2, 6, True, 2)
    tul = rows["Тулегенов Ержан"]
    assert (tul["hw_x"], tul["hw_y"], tul["trainings"], tul["last_label"]) == (0, 5, 1, "—")


def test_table_default_sort_hw_descending(team):
    assert names(stats.clients_table(7)) == ["Бекова Асель", "Касымова Дана", "Тулегенов Ержан"]


def test_table_sort_by_every_column_and_reverse(team):
    assert names(stats.clients_table(7, sort="name", desc=False)) == [
        "Бекова Асель", "Касымова Дана", "Тулегенов Ержан"]
    assert names(stats.clients_table(7, sort="name", desc=True))[0] == "Тулегенов Ержан"
    assert names(stats.clients_table(7, sort="type", desc=True))[0] == "Касымова Дана"  # individual > group
    assert names(stats.clients_table(7, sort="streak", desc=True))[0] == "Бекова Асель"
    assert names(stats.clients_table(7, sort="trainings", desc=True))[0] == "Тулегенов Ержан"
    assert names(stats.clients_table(7, sort="last", desc=False))[0] == "Тулегенов Ержан"
    assert names(stats.clients_table(7, sort="hw", desc=False))[0] == "Тулегенов Ержан"


def test_table_filters(team):
    assert names(stats.clients_table(7, kind="group")) == ["Бекова Асель"]
    assert names(stats.clients_table(7, kind="individual", sort="name", desc=False)) == [
        "Касымова Дана", "Тулегенов Ержан"]
    assert names(stats.clients_table(7, laggards=True, sort="name", desc=False)) == [
        "Касымова Дана", "Тулегенов Ержан"]
    assert names(stats.clients_table(7, q="касым")) == ["Касымова Дана"]
    assert names(stats.clients_table(7, q="дана касымова")) == ["Касымова Дана"]
    assert names(stats.clients_table(7, q="8 701 000 00 03")) == ["Тулегенов Ержан"]
    assert stats.clients_table(7, q="нет такого") == []


def test_table_new_client_without_data_is_not_laggard(make_client):
    make_client()
    assert stats.clients_table(30, laggards=True) == []


def test_table_ignores_coach_and_inactive(team, coach_user, make_client):
    ghost = make_client("+77010000009", first_name="Тень", last_name="Яя")
    ghost.is_active = False
    ghost.save()
    assert len(stats.clients_table(30)) == 3


def test_last_hw_label_forms():
    assert stats.last_hw_label(None, TODAY) == "—"
    assert stats.last_hw_label(TODAY, TODAY) == "сегодня"
    assert stats.last_hw_label(day(1), TODAY) == "вчера"
    assert stats.last_hw_label(day(3), TODAY) == "3 дня назад"
    assert stats.last_hw_label(day(7), TODAY) == "7 дней назад"
    assert stats.last_hw_label(day(21), TODAY) == "21 день назад"


# ---------- плитки «Сегодня» ----------

def test_coach_today_kpis(team, coach_user):
    a, b, c = team
    train(c, TODAY, start=time(10))                 # у Тулегенова сегодня тренировка — ДЗ ему не нужно
    train(b, TODAY, start=time(11))
    Slot.objects.create(date=TODAY, start_time=time(15), end_time=time(16), kind=LessonType.INDIVIDUAL,
                        capacity=1)                  # свободное окно
    hw(a, TODAY)                                     # Бекова сдала сегодня
    kpis = stats.coach_today_kpis()
    assert kpis["trainings"] == 2 and kpis["clients"] == 2
    assert kpis["free_slots"] == 1
    assert kpis["pending"] == 10                     # 7 + 2 из фикстуры и сегодняшнее
    assert (kpis["hw_done"], kpis["hw_required"]) == (1, 1)  # ДЗ сегодня нужно только Бековой
    # за 7 дней: Бекова 7 из 7, Касымова 2 из 6 (сегодня тренировка), Тулегенов 0 из 5 → (1 + 1/3 + 0) / 3
    assert kpis["week_rate"] == 44


def test_coach_today_kpis_empty(db):
    assert stats.coach_today_kpis() == {
        "trainings": 0, "clients": 0, "free_slots": 0, "pending": 0, "hw_done": 0, "hw_required": 0,
        "week_rate": 0}
