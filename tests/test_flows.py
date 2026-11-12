"""C05 (R15.1): сквозные цепочки через HTTP-эндпоинты, как их проходят инструктор и клиентка.

История 29: инструктор открывает окна → клиентка записывается → отменяет и записывается снова → загружает видео
(локальное хранилище) → инструктор проверяет с заметкой → клиентка видит уведомление и заметку → прогресс
считает день. Плюс перенос и отмена инструктором доходят до «Моих записей» и уведомлений.
Время заморожено через timeutil.now_local, Telegram заглушён, сети нет."""
import json
import re
from datetime import date, datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from django.test import Client
from django.urls import reverse

from bot import telegram
from core import timeutil
from homework.models import Homework
from schedule.models import Booking, Slot

TZ = ZoneInfo("Asia/Almaty")
MON, THU, FRI = date(2026, 11, 9), date(2026, 11, 12), date(2026, 11, 13)
HX = {"HTTP_HX_REQUEST": "true"}
VIDEO = b"\x00\x00\x00\x18ftypmp42" + b"x" * 30  # 42 байта «видео»
NOTE = "Хорошо получается! На [0:35] следи, чтобы таз не уходил вправо."


@pytest.fixture
def clock(monkeypatch, settings, tmp_path):
    settings.DEBUG = True  # без Диска видео пишутся в MEDIA_ROOT (LocalStorage)
    settings.MEDIA_ROOT = tmp_path
    now = {"at": timeutil.local_dt(MON, time(10, 0))}
    monkeypatch.setattr(timeutil, "now_local", lambda: now["at"])
    sent = []
    monkeypatch.setattr(telegram, "send_message", lambda *a, **k: sent.append(a))
    return now


@pytest.fixture
def me(clock, client_user):
    client_user.date_joined = datetime(2026, 10, 1, tzinfo=TZ)
    client_user.save()
    return client_user


@pytest.fixture
def her(me):
    c = Client()
    c.force_login(me)
    return c


@pytest.fixture
def coach(clock, coach_user):
    c = Client()
    c.force_login(coach_user)
    return c


def toast(response):
    return json.loads(response["HX-Trigger"])["toast"]


def page(c, name, **params):
    r = c.get(reverse(name), params)
    assert r.status_code == 200, name
    return r.content.decode()


def hw_tile(html):
    """Плитка «ДЗ сдано» на Прогрессе: «1 из 9» → (1, 9)."""
    m = re.search(r'class="pr-tile__num">(\d+) из (\d+)</span><span class="pr-tile__label">ДЗ сдано', html)
    assert m, "нет плитки «ДЗ сдано»"
    return int(m[1]), int(m[2])


def open_windows(coach, d, starts, notify=True):
    data = {"sent": "1", "days": [d.isoformat()], "tpl": "custom", "start": "09:00", "end": "20:00",
            "duration": "60", "kind": "individual", "windows": "1",
            "win_start": [f"{h:02d}:00" for h in starts], "win_end": [f"{h + 1:02d}:00" for h in starts],
            "win_kind": ["individual"] * len(starts)}
    if notify:
        data["notify"] = "on"
    r = coach.post(reverse("coach_create_slots"), data, follow=True)
    assert r.status_code == 200
    return {s.start_time.hour: s for s in Slot.objects.filter(date=d)}


def upload_video(c, data=VIDEO, duration=95):
    start = c.post(reverse("homework_upload_start"),
                   {"size": len(data), "mime": "video/mp4", "duration": duration, "filename": "IMG_0001.MP4"})
    assert start.status_code == 200, start.content
    s = start.json()
    put = c.generic("PUT", s["upload_url"], data, content_type="video/mp4",
                    HTTP_CONTENT_RANGE=f"bytes 0-{len(data) - 1}/{len(data)}")
    assert put.status_code in (200, 201)
    finish = c.post(reverse("homework_upload_finish"), {"ticket": s["ticket"], "file_id": put.json()["id"]})
    assert finish.status_code == 200 and finish.json()["ok"] is True
    return finish


def test_story_29_windows_booking_homework_review_progress(her, coach, me, clock, settings):
    # 1. Инструктор открывает два окна в четверг с уведомлением.
    slots = open_windows(coach, THU, [12, 14])
    assert set(slots) == {12, 14}
    assert "Открыта запись на 12 ноября." in page(her, "client_notifications")

    # 2. Клиентка видит окна и записывается на 12:00.
    board = page(her, "client_booking", day=THU.isoformat())
    assert f'id="book-{slots[12].pk}"' in board and f'id="book-{slots[14].pk}"' in board
    r = her.post(reverse("client_book", args=[slots[12].pk]) + f"?day={THU.isoformat()}", **HX)
    assert toast(r) == "Вы записаны: Чт, 12 ноября, 12:00. Напомним накануне."
    first = Booking.objects.get(client=me, status=Booking.Status.ACTIVE)
    assert first.slot == slots[12]
    mine = page(her, "client_bookings")
    assert "12:00" in mine and "Четверг, 12 ноября" in mine and f'data-sheet-open="cancel-{first.pk}"' in mine
    assert "Сапарова" in page(coach, "coach_today", day=THU.isoformat())

    # 3. Отменяет и записывается снова — уже на 14:00.
    r = her.post(reverse("client_cancel", args=[first.pk]) + "?from=mine", **HX)
    assert toast(r) == "Запись на Чт, 12 ноября отменена"
    assert 'id="bookings-board"' in r.content.decode() and "Предстоящих записей нет" in r.content.decode()
    first.refresh_from_db()
    assert first.status == Booking.Status.CANCELLED_BY_CLIENT
    r = her.post(reverse("client_book", args=[slots[14].pk]) + f"?day={THU.isoformat()}", **HX)
    assert toast(r) == "Вы записаны: Чт, 12 ноября, 14:00. Напомним накануне."
    mine = page(her, "client_bookings")
    assert "14:00" in mine and "Предстоящих записей нет" not in mine
    feed = page(coach, "coach_notifications")
    assert "Айгерим записалась" in feed  # T08: заголовок-предложение с именем

    # 4. Сегодня (понедельник) тренировки нет — нужна домашка; клиентка загружает видео в локальное хранилище.
    home = page(her, "client_home")
    assert "Айгерим" in home
    before = hw_tile(page(her, "client_progress"))
    assert before[0] == 0
    upload_video(her)
    hw = Homework.objects.get(client=me, date=MON)
    assert hw.storage == "local" and hw.status == Homework.Status.PENDING
    assert (Path(settings.MEDIA_ROOT) / hw.drive_file_id).read_bytes() == VIDEO
    assert f'id="hw-{hw.pk}"' in page(her, "client_homework")

    # 5. Инструктор видит видео в очереди и проверяет с заметкой.
    clock["at"] = timeutil.local_dt(MON, time(15, 0))
    assert f"?hw={hw.pk}" in page(coach, "coach_review")
    video = coach.get(reverse("homework_video", args=[hw.pk]))
    assert b"".join(video.streaming_content) == VIDEO
    r = coach.post(reverse("coach_review_check"), {"hw": hw.pk, "note": NOTE}, **HX)
    assert toast(r) == "Проверено — клиент получит уведомление"
    hw.refresh_from_db()
    assert hw.status == Homework.Status.CHECKED and hw.coach_note == NOTE

    # 6. Клиентка видит уведомление и заметку (на Домашках и Главной).
    feed = page(her, "client_notifications")
    assert "Алия: «Хорошо получается! На 0:35 следи" in feed
    homework = page(her, "client_homework")
    assert "Хорошо получается!" in homework and 'data-t="35"' in homework
    home = page(her, "client_home")
    assert "Алия о видео за 9 ноября" in home and "Хорошо получается!" in home

    # 7. Прогресс засчитывает понедельник: плитка «ДЗ сдано» и день календаря.
    progress = page(her, "client_progress")
    assert 'aria-label="9 ноября, сегодня, ДЗ сдано"' in progress
    assert hw_tile(progress) == (1, before[1] + 1)  # сегодняшний день входит в счёт, когда ДЗ сдано


def test_progress_does_not_count_day_without_homework(her, me):
    progress = page(her, "client_progress")
    assert 'aria-label="9 ноября, сегодня"' in progress
    assert hw_tile(progress)[0] == 0


def test_coach_move_reaches_bookings_and_notifications(her, coach, me):
    slots = open_windows(coach, THU, [12], notify=False)
    slots.update(open_windows(coach, FRI, [15], notify=False))
    her.post(reverse("client_book", args=[slots[12].pk]), **HX)
    booking = Booking.objects.get(client=me)

    r = coach.post(reverse("coach_booking_action", args=[booking.pk, "move"]), {"slot": slots[15].pk}, **HX)
    assert r.status_code == 200
    booking.refresh_from_db()
    assert booking.slot == slots[15] and booking.date == FRI

    mine = page(her, "client_bookings")
    assert "Пятница, 13 ноября" in mine and "15:00" in mine and "Четверг, 12 ноября" not in mine
    feed = page(her, "client_notifications")
    assert "Теперь пятница, 13 ноября, в 15:00 вместо четверг, 12 ноября, 12:00." in feed
    assert reverse("client_bookings") in feed or "/open/" in feed


def test_coach_cancel_reaches_bookings_and_notifications(her, coach, me, clock):
    slots = open_windows(coach, THU, [12], notify=False)
    her.post(reverse("client_book", args=[slots[12].pk]), **HX)
    booking = Booking.objects.get(client=me)

    r = coach.post(reverse("coach_booking_action", args=[booking.pk, "cancel"]), **HX)
    assert r.status_code == 200
    booking.refresh_from_db()
    assert booking.status == Booking.Status.CANCELLED_BY_COACH

    mine = page(her, "client_bookings")
    assert "Предстоящих записей нет" in mine
    feed = page(her, "client_notifications")
    assert "отменена — пришлите ДЗ за этот день" in feed

    # Когда день прошёл — запись в «Прошедших» с пометкой, кто отменил.
    clock["at"] = timeutil.local_dt(FRI, time(10, 0))
    mine = page(her, "client_bookings")
    assert "Прошедшие" in mine and "Отменила Алия" in mine


def test_coach_remove_reaches_notifications(her, coach, me):
    slots = open_windows(coach, THU, [12], notify=False)
    her.post(reverse("client_book", args=[slots[12].pk]), **HX)
    booking = Booking.objects.get(client=me)
    coach.post(reverse("coach_booking_action", args=[booking.pk, "remove"]), **HX)
    assert "Предстоящих записей нет" in page(her, "client_bookings")
    assert "Вас убрали с тренировки" in page(her, "client_notifications")
