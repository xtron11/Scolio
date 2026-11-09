"""Таск 04: экран «Домашки» клиента — карточка «Сегодня» и история."""
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import pytest
from django.urls import reverse

from accounts.models import LessonType
from core import timeutil
from homework.models import Homework
from schedule.models import Booking, Slot

TZ = ZoneInfo("Asia/Almaty")
MON = date(2026, 11, 9)


@pytest.fixture(autouse=True)
def env(settings, monkeypatch):
    settings.DEBUG = True
    monkeypatch.setattr(timeutil, "now_local", lambda: timeutil.local_dt(MON, time(14, 5)))


@pytest.fixture
def me(client_user):
    client_user.date_joined = datetime(2026, 10, 1, tzinfo=TZ)
    client_user.save()
    return client_user


@pytest.fixture
def page(client, me):
    client.force_login(me)
    return lambda: client.get(reverse("client_homework")).content.decode()


def book(client, d, start=time(12)):
    slot = Slot.objects.create(date=d, start_time=start, end_time=time(start.hour + 1), kind=LessonType.INDIVIDUAL,
                               capacity=1)
    return Booking.objects.create(client=client, slot=slot, date=d)


def test_idle_today_card(page):
    html = page()
    assert "Сегодня · понедельник, 9 ноября" in html
    assert "Загрузить видео" in html and 'accept="video/*"' in html
    assert "Можно снять сразу или выбрать из галереи · до 5 минут" in html
    assert "Видео длиннее 5 минут — обрежьте его и загрузите снова" in html  # текст для JS-проверки длительности
    assert "Не удалось загрузить — проверьте интернет и попробуйте ещё раз" in html and "Повторить" in html


def test_training_day_shows_text_and_upload_anyway(page, me):
    book(me, MON)
    html = page()
    assert "Сегодня у вас тренировка в 12:00" in html
    assert "В день тренировки домашку присылать не нужно" in html
    assert "Всё равно загрузить видео" in html


def test_pending_today_shows_sent_and_replace(page, me):
    Homework.objects.create(client=me, date=MON, drive_file_id="f", storage="local", duration_sec=238,
                            uploaded_at=timeutil.local_dt(MON, time(13, 0)))
    html = page()
    assert "Отправлено! Инструктор скоро посмотрит" in html
    assert "Заменить видео" in html
    assert "3:58 · отправлено сегодня в 13:00" in html and "На проверке" in html


def test_checked_today_has_no_replace(page, me):
    Homework.objects.create(client=me, date=MON, drive_file_id="f", storage="local", status="checked",
                            checked_at=timeutil.local_dt(MON, time(14, 0)))
    html = page()
    assert "Заменить видео" not in html
    assert "ДЗ за сегодня проверено" in html


def test_history_statuses_player_and_clickable_stamps(page, me):
    h = Homework.objects.create(client=me, date=date(2026, 11, 8), drive_file_id="f", storage="local",
                                duration_sec=252, status="checked",
                                checked_at=datetime(2026, 11, 8, 21, 40, tzinfo=TZ),
                                coach_note="На [1:35] следи за тазом <b>")
    book(me, date(2026, 11, 5))
    html = page()
    assert "Вс, 8 ноября" in html and "4:12 · проверено вчера в 21:40" in html and "Проверено" in html
    assert "Чт, 5 ноября" in html and "Тренировка 12:00 · ДЗ не требовалось" in html
    assert ">Тренировка<" in html
    assert reverse("homework_video", args=[h.pk]) in html
    assert "Заметка инструктора" in html
    assert 'data-t="95"' in html and "[1:35]" in html
    assert "<b>" not in html.split("Заметка инструктора")[1].split("</details>")[0]  # заметка экранирована
    assert html.index("Вс, 8 ноября") < html.index("Чт, 5 ноября")
