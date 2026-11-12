"""Таск 04: «Проверка ДЗ» — очередь, «Проверено» → checked + notify(hw_checked), следующее видео, счётчик."""
import json
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import pytest
from django.urls import reverse

from core import timeutil
from homework import services
from homework.models import Homework
from notifications.models import Notification

TZ = ZoneInfo("Asia/Almaty")
MON = date(2026, 11, 9)
HX = {"HTTP_HX_REQUEST": "true"}


@pytest.fixture(autouse=True)
def clock(monkeypatch, settings):
    settings.DEBUG = True
    monkeypatch.setattr(timeutil, "now_local", lambda: timeutil.local_dt(MON, time(15, 0)))


def hw(client, d, uploaded, duration=192):
    return Homework.objects.create(client=client, date=d, drive_file_id=f"homework/x/{d}.mp4", storage="local",
                                   duration_sec=duration, uploaded_at=uploaded)


@pytest.fixture
def three(make_client):
    a = make_client(phone="+77010000001", first_name="Тимур", last_name="Нургалиев")
    b = make_client(phone="+77010000002", first_name="Ольга", last_name="Петрова")
    c = make_client(phone="+77010000003", first_name="Асель", last_name="Бекова")
    h_new = hw(a, MON, datetime(2026, 11, 9, 14, 5, tzinfo=TZ))
    h_mid = hw(b, MON, datetime(2026, 11, 9, 9, 30, tzinfo=TZ))
    h_old = hw(c, date(2026, 11, 8), datetime(2026, 11, 8, 22, 15, tzinfo=TZ))
    return h_old, h_mid, h_new


@pytest.fixture
def coach(client, coach_user):
    client.force_login(coach_user)
    return client


def test_pending_queue_oldest_first(three):
    assert list(services.pending_queue()) == list(three)


def test_check_homework_marks_and_notifies_with_note_start(three, coach_user):
    h = three[0]
    note = "Хорошо получается! На [1:35] следи, чтобы таз не уходил вправо, и выдыхай на усилии. Плечи держи ровно."
    services.check_homework(h.pk, note)
    h.refresh_from_db()
    assert h.status == Homework.Status.CHECKED and h.coach_note == note
    assert h.checked_at == timeutil.local_dt(MON, time(15, 0))
    n = Notification.objects.get(user=h.client)
    assert n.kind == "hw_checked"
    assert n.text.startswith("Алия: «Хорошо получается! На 1:35 следи")
    assert n.text.endswith("…»") and len(n.text) < len(note)
    assert n.link.startswith(reverse("client_homework"))


def test_check_notification_without_coach_account_uses_generic_name(three):
    services.check_homework(three[0].pk, "Молодец")
    assert Notification.objects.get(user=three[0].client).text == "Инструктор: «Молодец»"


def test_check_without_note_and_no_double_notify(three):
    services.check_homework(three[1].pk, "")
    services.check_homework(three[1].pk, "ещё раз")
    assert list(Notification.objects.values_list("text", flat=True)) == ["Домашка за 9 ноября проверена."]


def test_review_page_queue_and_player(coach, three):
    html = coach.get(reverse("coach_review")).content.decode()
    assert "Ждут проверки: 3" in html
    # старые сверху: Бекова (8 ноября) → Петрова → Нургалиев
    assert html.index("Асель Бекова") < html.index("Ольга Петрова") < html.index("Тимур Нургалиев")
    assert "3:12 · сегодня, 14:05" in html and "вчера, 22:15" in html
    assert reverse("homework_video", args=[three[0].pk]) in html  # выбран самый старый
    for text in ("+ Отметка", "Всё правильно, молодец!", "Следи за дыханием", "Заметки для клиента", "Проверено",
                 "Клиент получит уведомление вместе с заметками"):
        assert text in html
    assert 'aria-label="Проверка ДЗ, 3 видео" aria-current="page"' in html
    assert '<span class="ab-nav__badge" aria-hidden="true">3</span>' in html

    html = coach.get(reverse("coach_review") + f"?hw={three[2].pk}").content.decode()
    assert reverse("homework_video", args=[three[2].pk]) in html


def test_check_via_htmx_opens_next_with_toast_and_badge(coach, three):
    r = coach.post(reverse("coach_review_check"), {"hw": three[0].pk, "note": "Отлично"}, **HX)
    assert r.status_code == 200
    assert json.loads(r["HX-Trigger"]) == {"toast": "Проверено — клиент получит уведомление"}
    html = r.content.decode()
    assert reverse("homework_video", args=[three[1].pk]) in html
    assert "Ждут проверки: 2" in html
    assert 'id="review-badge"' in html and 'hx-swap-oob="true"' in html and ">2<" in html
    assert r["HX-Push-Url"].endswith(f"?hw={three[1].pk}")


def test_empty_queue(coach, three):
    for h in three:
        services.check_homework(h.pk, "")
    html = coach.get(reverse("coach_review")).content.decode()
    assert "Все домашки проверены" in html
    assert 'aria-label="Проверка ДЗ" aria-current="page"' in html and "ab-nav__badge" not in html


def test_check_without_htmx_redirects_to_next(coach, three):
    r = coach.post(reverse("coach_review_check"), {"hw": three[0].pk, "note": ""})
    assert r.status_code == 302 and r.url.endswith(f"?hw={three[1].pk}")


def test_client_cannot_check(client, three):
    client.force_login(three[0].client)
    client.post(reverse("coach_review_check"), {"hw": three[0].pk, "note": ""})
    three[0].refresh_from_db()
    assert three[0].status == Homework.Status.PENDING
