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


def _state(html, name):
    start = html.index(f'data-show="{name}"')
    return html[start:html.index('<div class="hw-upload__state"', start)]


def test_idle_today_card(page):
    """T01 (R09): доска AB-hw-empty."""
    html = page()
    assert 'data-hw-state="idle"' in html and 'data-state="idle"' in html and 'accept="video/*"' in html
    idle = _state(html, "idle")
    assert "Видео за сегодня ещё не загружено" in idle
    assert "До 23:59 · длина до 5 минут" in idle
    assert "</svg>Снять или выбрать видео</label>" in idle and "M16 10l6-3v10l-6-3" in idle  # камера
    for gone in ("Сегодня · понедельник, 9 ноября", "Можно снять сразу", ">Загрузить видео<"):
        assert gone not in html, gone
    assert "Видео длиннее 5 минут — обрежьте его и загрузите снова" in html  # запасной текст отказа сервера


def test_long_video_card_by_board(page):
    """T01 (R10): доска AB-hw-err-long — заголовок, «Это видео m:ss…» (m:ss подставляет homework.js)."""
    html = page()
    rejected = _state(html, "rejected")
    assert 'role="alert"' in rejected and "data-hw-reject-title" in rejected and "data-hw-reject" in rejected
    assert ">Выбрать другое видео</label>" in rejected
    assert '"long_title": "Видео длиннее 5 минут"' in html
    assert ('"long": "Это видео {duration}. Обрежьте его в галерее телефона или снимите заново'
            ' — и загрузите ещё раз."') in html


def test_network_card_by_board(page):
    """T01 (R11): доска AB-hw-err-net — «Нет интернета», прогресс на паузе, «Повторить сейчас» / «Отменить»."""
    html = page()
    error = _state(html, "error")
    assert 'role="alert"' in error and ">Нет интернета<" in error and "data-hw-error" in error
    assert 'role="progressbar"' in error and 'aria-label="Загрузка на паузе"' in error and "data-hw-pause-bar" in error
    assert "data-hw-retry>Повторить сейчас</button>" in error and "data-hw-cancel>Отменить</button>" in error
    assert ('"network": "Загружено {done} из {total} МБ. Не закрывайте приложение'
            ' — продолжим, как только появится сеть."') in html
    assert "Не удалось загрузить — проверьте интернет" not in html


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
    assert ">3:58<" in html and "На проверке" in html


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
    assert "<h2" in html and ">История<" in html
    assert "Воскресенье, 8 ноября" in html and ">4:12<" in html and ">Проверено<" in html
    assert "Четверг, 5 ноября" in html and ">Тренировка<" in html
    assert reverse("homework_video", args=[h.pk]) in html and 'aria-label="Смотреть видео"' in html
    assert "Заметка инструктора" in html
    assert 'data-t="95"' in html and ">1:35</button>" in html and "[1:35]" not in html  # отметка без скобок
    assert "<b>" not in html.split("Заметка инструктора")[1].split("</details>")[0]  # заметка экранирована
    assert html.index("Воскресенье, 8 ноября") < html.index("Четверг, 5 ноября")


def test_note_shows_coach_initials(page, me, coach_user):
    Homework.objects.create(client=me, date=date(2026, 11, 8), drive_file_id="f", storage="local",
                            duration_sec=60, status="checked", coach_note="Молодец")
    assert 'class="hw-note__avatar" aria-hidden="true">АИ<' in page()


def test_training_day_is_a_plain_row_without_player(page, me):
    book(me, date(2026, 11, 5))
    html = page()
    row = html[html.index('id="day-2026-11-05"'):]
    row = row[:row.index("</div>")]
    assert "Четверг, 5 ноября" in row and "Тренировка" in row and "<details" not in row and "<video" not in row


def test_pending_item_is_expandable_with_status_badge(page, me):
    h = Homework.objects.create(client=me, date=date(2026, 11, 8), drive_file_id="f", storage="local",
                                duration_sec=185, uploaded_at=datetime(2026, 11, 8, 20, 0, tzinfo=TZ))
    html = page()
    assert f'<details class="hw-item" id="hw-{h.pk}">' in html
    assert "hw-badge--wait" in html and ">На проверке<" in html and ">3:05<" in html


def test_upload_card_shows_progress_cancel_and_size_line(page):
    html = page()
    assert "Видео за сегодня" in html
    assert 'data-hw-percent' in html and 'role="progressbar"' in html and "data-hw-bar" in html
    assert "data-hw-meta" in html                      # «2:41 · 38 из 60 МБ» заполняет homework.js
    assert 'data-hw-cancel>Отменить</button>' in html  # прерывает загрузку и возвращает к выбору файла
    assert 'id="hw-upload"' in html and 'id="hw-file"' in html


def test_streak_and_waiting_tiles_are_gone(page, me):
    Homework.objects.create(client=me, date=date(2026, 11, 8), drive_file_id="f", storage="local", duration_sec=60)
    html = page()
    assert "подряд без пропусков" not in html and "ждут проверки" not in html
