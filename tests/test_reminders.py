"""Таск 06: send_reminders — ДЗ в выбранное время и тренировка накануне; без дублей."""
from datetime import date, time

import pytest
from django.core.management import call_command

from accounts.models import LessonType
from bot import reminders, telegram
from core import timeutil
from homework.models import Homework
from notifications.models import Notification
from schedule.models import Booking, Slot

MON = date(2026, 11, 9)
TUE = date(2026, 11, 10)


@pytest.fixture
def clock(monkeypatch):
    state = {"now": timeutil.local_dt(MON, time(10, 0))}
    monkeypatch.setattr(timeutil, "now_local", lambda: state["now"])

    def set_now(d, t):
        state["now"] = timeutil.local_dt(d, t)
    return set_now


@pytest.fixture(autouse=True)
def sent(monkeypatch, clock):
    messages = []
    monkeypatch.setattr(telegram, "send_message", lambda chat_id, text: messages.append((chat_id, text)) or True)
    return messages


def kinds(user, kind):
    return Notification.objects.filter(user=user, kind=kind).count()


def make_booking(client, d, start=time(12)):
    slot = Slot.objects.create(date=d, start_time=start, end_time=time(start.hour + 1), kind=LessonType.INDIVIDUAL)
    return Booking.objects.create(client=client, slot=slot, date=d)


@pytest.fixture
def joined_long_ago(client_user):
    client_user.date_joined = timeutil.local_dt(date(2026, 10, 1), time(9, 0))
    client_user.save()
    return client_user


def test_hw_reminder_waits_for_chosen_time(joined_long_ago, clock):
    clock(MON, time(19, 59))
    assert reminders.run(timeutil.now_local()) == {"hw": 0, "lesson": 0, "morning": 0}
    clock(MON, time(20, 0))
    assert reminders.run(timeutil.now_local())["hw"] == 1
    note = Notification.objects.get(user=joined_long_ago, kind="hw_reminder")
    assert note.text == "Айгерим, напоминаю: пришлите видео домашки за сегодня до 23:59."
    assert note.link == "/homework/"


def test_hw_reminder_respects_chosen_hour(make_client, clock):
    user = make_client(remind_hw_at="21:00")
    user.date_joined = timeutil.local_dt(date(2026, 10, 1), time(9, 0))
    user.save()
    clock(MON, time(20, 30))
    assert reminders.run(timeutil.now_local())["hw"] == 0
    clock(MON, time(21, 5))
    assert reminders.run(timeutil.now_local())["hw"] == 1


def test_hw_reminder_off_never_sends(make_client, clock):
    user = make_client(remind_hw_at="off")
    user.date_joined = timeutil.local_dt(date(2026, 10, 1), time(9, 0))
    user.save()
    clock(MON, time(23, 0))
    assert reminders.run(timeutil.now_local())["hw"] == 0


def test_hw_reminder_once_per_day(joined_long_ago, clock):
    clock(MON, time(20, 0))
    reminders.run(timeutil.now_local())
    clock(MON, time(20, 5))
    assert reminders.run(timeutil.now_local())["hw"] == 0
    assert kinds(joined_long_ago, "hw_reminder") == 1
    clock(TUE, time(20, 0))
    assert reminders.run(timeutil.now_local())["hw"] == 1


def test_hw_reminder_skipped_when_submitted_or_not_needed(joined_long_ago, make_client, clock):
    Homework.objects.create(client=joined_long_ago, date=MON, drive_file_id="f", duration_sec=60)
    trainee = make_client(phone="+77010000009")
    trainee.date_joined = timeutil.local_dt(date(2026, 10, 1), time(9, 0))
    trainee.save()
    make_booking(trainee, MON)  # в день тренировки ДЗ не нужно
    clock(MON, time(20, 0))
    assert reminders.run(timeutil.now_local())["hw"] == 0


def test_cancelled_by_coach_client_gets_hw_reminder(joined_long_ago, clock):
    booking = make_booking(joined_long_ago, MON)
    Booking.objects.filter(pk=booking.pk).update(status=Booking.Status.CANCELLED_BY_COACH)
    clock(MON, time(20, 0))
    assert reminders.run(timeutil.now_local())["hw"] == 1


def test_remind_all_now_sends_to_each_and_blocks_auto(joined_long_ago, make_client, clock):
    other = make_client(phone="+77010000008")
    other.date_joined = timeutil.local_dt(date(2026, 10, 1), time(9, 0))
    other.save()
    clock(MON, time(11, 0))
    assert reminders.remind_all_now() == 2
    assert kinds(joined_long_ago, "hw_reminder") == 1 and kinds(other, "hw_reminder") == 1
    clock(MON, time(20, 0))
    assert reminders.run(timeutil.now_local())["hw"] == 0


def test_lesson_reminder_from_18_the_day_before_once(joined_long_ago, clock):
    booking = make_booking(joined_long_ago, TUE, start=time(12))
    clock(MON, time(17, 59))
    assert reminders.run(timeutil.now_local())["lesson"] == 0
    clock(MON, time(18, 0))
    assert reminders.run(timeutil.now_local())["lesson"] == 1
    note = Notification.objects.get(user=joined_long_ago, kind="lesson_reminder")
    assert note.text == "Завтра тренировка в 12:00"
    assert note.link == "/booking/mine/"
    booking.refresh_from_db()
    assert booking.reminder_sent_at is not None
    clock(MON, time(18, 5))
    assert reminders.run(timeutil.now_local())["lesson"] == 0
    assert kinds(joined_long_ago, "lesson_reminder") == 1


def test_lesson_reminder_off_or_not_tomorrow_or_cancelled(make_client, clock):
    off = make_client(phone="+77010000011", notify_lesson_reminder=False)
    far = make_client(phone="+77010000012")
    cancelled = make_client(phone="+77010000013")
    make_booking(off, TUE)
    make_booking(far, date(2026, 11, 11))
    b = make_booking(cancelled, TUE, start=time(14))
    Booking.objects.filter(pk=b.pk).update(status=Booking.Status.CANCELLED_BY_COACH)
    clock(MON, time(19, 0))
    assert reminders.run(timeutil.now_local())["lesson"] == 0


def test_reminder_is_duplicated_to_telegram(make_client, sent, clock):
    user = make_client(telegram_chat_id=321)
    make_booking(user, TUE)
    clock(MON, time(18, 0))
    reminders.run(timeutil.now_local())
    assert sent and sent[0][0] == 321 and "Завтра тренировка в 12:00" in sent[0][1]


def test_send_reminders_command_prints_counts(joined_long_ago, clock, capsys):
    clock(MON, time(20, 0))
    call_command("send_reminders")
    assert "ДЗ: 1, тренировки: 0" in capsys.readouterr().out


def test_remind_all_now_twice_does_not_duplicate(joined_long_ago, make_client, clock):
    other = make_client(phone="+77010000008")
    other.date_joined = timeutil.local_dt(date(2026, 10, 1), time(9, 0))
    other.save()
    clock(MON, time(20, 30))
    assert reminders.run(timeutil.now_local())["hw"] == 2  # авто уже напомнило обоим
    assert reminders.remind_all_now() == 0
    assert kinds(joined_long_ago, "hw_reminder") == 1 and kinds(other, "hw_reminder") == 1
