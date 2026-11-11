"""C03: тексты новых уведомлений клиентки (истории 21–22) — по макету 11; в Telegram уходит тот же текст."""
from datetime import date, time

import pytest

from accounts.models import LessonType
from bot import reminders, telegram
from core import timeutil
from homework import services as hw_services
from homework.models import Homework
from notifications.models import Notification
from schedule import services
from schedule.models import Booking, Slot

MON = date(2026, 11, 9)
WED = date(2026, 11, 11)
FRI = date(2026, 11, 13)
SAT = date(2026, 11, 14)


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    monkeypatch.setattr(timeutil, "now_local", lambda: timeutil.local_dt(MON, time(10, 0)))


@pytest.fixture
def telegram_log(monkeypatch):
    messages = []
    monkeypatch.setattr(telegram, "send_message", lambda chat_id, text: messages.append((chat_id, text)) or True)
    return messages


def slot(d, start, kind=LessonType.INDIVIDUAL):
    return Slot.objects.create(date=d, start_time=start, end_time=time(start.hour + 1), kind=kind, capacity=1)


def text_of(user, kind):
    return Notification.objects.get(user=user, kind=kind).text


def test_move_within_the_same_day_names_only_the_new_time(make_client):
    client = make_client()
    booking = Booking.objects.create(client=client, slot=slot(FRI, time(13)), date=FRI)
    services.coach_move(booking.pk, slot(FRI, time(15)).pk)
    n = Notification.objects.get(user=client, kind="moved")
    assert n.text == "Пятница, 13 ноября: теперь в 15:00 вместо 13:00."
    assert n.link == "/booking/mine/"


def test_move_to_another_day_names_both_days(make_client):
    client = make_client()
    booking = Booking.objects.create(client=client, slot=slot(WED, time(13)), date=WED)
    services.coach_move(booking.pk, slot(SAT, time(15)).pk)
    assert text_of(client, "moved") == "Теперь суббота, 14 ноября, в 15:00 вместо среда, 11 ноября, 13:00."


def test_new_windows_text_is_a_range_for_consecutive_days(make_client):
    client = make_client()
    windows = services.build_windows(time(12), time(13), 60, LessonType.INDIVIDUAL)
    services.create_windows([date(2026, 11, d) for d in (10, 11, 12, 13, 14, 15)], windows, notify_clients=True)
    n = Notification.objects.get(user=client, kind="slots_opened")
    assert n.text == "Открыта запись на 10–15 ноября." and n.link == "/booking/"


def test_new_windows_text_lists_days_that_are_not_consecutive(make_client):
    client = make_client()
    windows = services.build_windows(time(12), time(13), 60, LessonType.INDIVIDUAL)
    services.create_windows([date(2026, 11, 10), date(2026, 11, 12)], windows, notify_clients=True)
    assert text_of(client, "slots_opened") == "Открыта запись на 10, 12 ноября."


def test_homework_reminder_names_the_weekday(make_client, telegram_log):
    client = make_client(telegram_chat_id=77)
    client.date_joined = timeutil.local_dt(date(2026, 10, 1), time(9, 0))
    client.save()
    reminders.remind_all_now()
    n = Notification.objects.get(user=client, kind="hw_reminder")
    assert n.text == "Пришлите домашку за понедельник до 23:59."
    assert [t for _, t in telegram_log][0].startswith(n.text)  # в Telegram тот же текст (+ ссылка)


@pytest.mark.parametrize("d, word", [(date(2026, 11, 10), "вторник"), (date(2026, 11, 11), "среду"),
                                      (date(2026, 11, 13), "пятницу"), (date(2026, 11, 14), "субботу"),
                                      (date(2026, 11, 15), "воскресенье")])
def test_homework_reminder_weekday_is_accusative_without_preposition(d, word):
    assert reminders.hw_text(d) == f"Пришлите домашку за {word} до 23:59."


def test_checked_text_with_note_quotes_start_of_note(make_client, coach_user, telegram_log):
    client = make_client(telegram_chat_id=77)
    hw = Homework.objects.create(client=client, date=date(2026, 11, 7), drive_file_id="f", duration_sec=60)
    hw_services.check_homework(hw.pk, "Следи за дыханием на [0:35] подъёме. Здесь всё правильно, молодец!")
    n = Notification.objects.get(user=client, kind="hw_checked")
    assert n.text == "Алия: «Следи за дыханием на 0:35 подъёме. Здесь всё правильно, молодец!»"
    assert n.text in telegram_log[0][1]


def test_checked_text_without_note_names_the_date(make_client):
    client = make_client()
    hw = Homework.objects.create(client=client, date=date(2026, 11, 7), drive_file_id="f", duration_sec=60)
    hw_services.check_homework(hw.pk, "")
    assert text_of(client, "hw_checked") == "Домашка за 7 ноября проверена."


def test_booked_and_removed_link_to_my_bookings(make_client):
    client = make_client()
    s = slot(FRI, time(12))
    booking = services.coach_book(client.pk, s.pk)
    assert Notification.objects.get(user=client, kind="booked").link == "/booking/mine/"
    services.coach_remove(booking.pk)
    assert Notification.objects.get(user=client, kind="removed").link == "/booking/mine/"
