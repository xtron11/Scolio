"""V04: утренняя сводка инструктора — текст, раз в день после выбранного времени, «Выкл.» — ничего."""
from datetime import date, time

import pytest
from django.core.management import call_command

from accounts.models import LessonType
from accounts.services import coach_settings
from bot import reminders, telegram
from core import timeutil
from homework.models import Homework
from notifications.models import Notification
from schedule.models import Booking, Slot

MON = date(2026, 11, 9)
TUE = date(2026, 11, 10)


@pytest.fixture
def clock(monkeypatch):
    state = {"now": timeutil.local_dt(MON, time(8, 0))}
    monkeypatch.setattr(timeutil, "now_local", lambda: state["now"])

    def set_now(d, t):
        state["now"] = timeutil.local_dt(d, t)
    return set_now


@pytest.fixture(autouse=True)
def sent(monkeypatch, clock):
    messages = []
    monkeypatch.setattr(telegram, "send_message", lambda chat_id, text: messages.append((chat_id, text)) or True)
    return messages


def summaries(user):
    return list(Notification.objects.filter(user=user, kind=Notification.Kind.MORNING_SUMMARY))


def slot(d, start, kind=LessonType.INDIVIDUAL):
    return Slot.objects.create(date=d, start_time=start, end_time=time(start.hour + 1), kind=kind,
                               capacity=2 if kind == LessonType.GROUP else 1)


@pytest.fixture
def day(make_client):
    """Понедельник: 12:00 Айгерим Сапарова; 13:00 группа Дана Касымова и Мария Лим; отменённая и завтрашняя — не в счёт."""
    a = make_client()
    d = make_client(phone="+77010000002", first_name="Дана", last_name="Касымова", lesson_type=LessonType.GROUP)
    m = make_client(phone="+77010000003", first_name="Мария", last_name="Лим", lesson_type=LessonType.GROUP)
    x = make_client(phone="+77010000004", first_name="Тимур", last_name="Нургалиев")
    Booking.objects.create(client=a, slot=slot(MON, time(12)), date=MON)
    group = slot(MON, time(13), LessonType.GROUP)
    Booking.objects.create(client=d, slot=group, date=MON)
    Booking.objects.create(client=m, slot=group, date=MON)
    Booking.objects.create(client=x, slot=slot(MON, time(15)), date=MON, status=Booking.Status.CANCELLED_BY_CLIENT)
    Booking.objects.create(client=x, slot=slot(TUE, time(12)), date=TUE)
    for i, c in enumerate((a, d)):
        Homework.objects.create(client=c, date=date(2026, 11, 7 + i), drive_file_id=f"f{i}")
    Homework.objects.create(client=m, date=date(2026, 11, 6), drive_file_id="f9", status=Homework.Status.CHECKED)
    return a


def test_morning_text_lists_trainings_and_queue(day):
    # 3 человека: 12:00 (одна), 13:00 (две в группе); сданные/чужие дни и отменённые записи не считаются
    assert reminders.morning_text(MON) == "Сегодня придут 3 человека: 12:00, 13:00 (группа)."


def test_morning_text_pluralization_and_single(db, make_client):
    from schedule.models import Slot
    one = make_client(phone="+77010001001", first_name="Ая", last_name="Ли")
    s = Slot.objects.create(date=TUE, start_time=time(9), end_time=time(10))
    Booking.objects.create(client=one, slot=s, date=TUE)
    assert reminders.morning_text(TUE) == "Сегодня придёт 1 человек: 09:00."
    for i in range(4):
        c = make_client(phone=f"+7701000200{i}", first_name="Б", last_name=f"Ф{i}")
        sl = Slot.objects.create(date=TUE, start_time=time(11 + i), end_time=time(12 + i))
        Booking.objects.create(client=c, slot=sl, date=TUE)
    assert reminders.morning_text(TUE) == "Сегодня придут 5 человек: 09:00, 11:00, 12:00, 13:00, 14:00."


def test_morning_text_without_trainings(db, make_client):
    c = make_client()
    Homework.objects.create(client=c, date=date(2026, 11, 8), drive_file_id="f")
    assert reminders.morning_text(TUE) == "Сегодня тренировок нет."


def test_morning_summary_at_default_9_once_per_day(day, coach_user, clock, sent):
    clock(MON, time(8, 55))
    assert reminders.run(timeutil.now_local())["morning"] == 0
    clock(MON, time(9, 0))
    assert reminders.run(timeutil.now_local())["morning"] == 1
    clock(MON, time(9, 5))
    assert reminders.run(timeutil.now_local())["morning"] == 0
    clock(MON, time(13, 0))
    reminders.run(timeutil.now_local())
    [s] = summaries(coach_user)
    assert s.text.startswith("Сегодня придут 3 человека") and s.read_at is None
    assert sent == []  # Telegram не подключён
    clock(TUE, time(9, 0))
    assert reminders.run(timeutil.now_local())["morning"] == 1
    assert len(summaries(coach_user)) == 2


def test_morning_summary_off_never(day, coach_user, clock):
    cs = coach_settings(coach_user)
    cs.morning_summary_at = "off"
    cs.save()
    for t in (time(8, 0), time(9, 0), time(12, 0), time(23, 55)):
        clock(MON, t)
        assert reminders.run(timeutil.now_local())["morning"] == 0
    assert summaries(coach_user) == []


def test_morning_summary_chosen_time_and_telegram(day, coach_user, clock, sent):
    cs = coach_settings(coach_user)
    cs.morning_summary_at = "10:00"
    cs.telegram_chat_id = 777
    cs.save()
    clock(MON, time(9, 30))
    assert reminders.run(timeutil.now_local())["morning"] == 0
    clock(MON, time(10, 5))
    assert reminders.run(timeutil.now_local())["morning"] == 1
    assert len(sent) == 1 and sent[0][0] == 777 and "Сегодня придут 3 человека" in sent[0][1]


def test_morning_summary_without_coach(day, clock):
    clock(MON, time(9, 0))
    assert reminders.run(timeutil.now_local())["morning"] == 0


def test_send_reminders_prints_morning(day, coach_user, clock, capsys):
    clock(MON, time(9, 0))
    call_command("send_reminders")
    assert "сводка: 1" in capsys.readouterr().out
