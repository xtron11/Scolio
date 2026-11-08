import json

from django.http import HttpResponse
from django.urls import reverse

from core.htmx import hx_toast
from homework.models import Homework
from notifications.models import Notification


def test_client_shell(client, client_user):
    Notification.objects.create(user=client_user, kind="booked", text="a")
    Notification.objects.create(user=client_user, kind="moved", text="b")
    Notification.objects.create(user=client_user, kind="moved", text="c", read_at="2026-11-01T10:00+05:00")
    client.force_login(client_user)
    html = client.get(reverse("client_booking")).content.decode()
    assert 'class="logo' in html  # логотип-позвоночник
    assert f'href="{reverse("client_settings")}"' in html and 'aria-label="Настройки"' in html
    for label in ("Запись", "Домашки", "Уведомления", "Прогресс"):
        assert label in html
    assert 'class="badge tabbar__badge"' in html
    assert '>2</span>' in html  # два непрочитанных
    assert "htmx.org@2.0" in html
    assert "hx-headers" in html and "X-CSRFToken" in html
    assert "app.css" in html and "app.js" in html


def test_client_shell_without_unread_has_no_badge(client, client_user):
    client.force_login(client_user)
    html = client.get(reverse("client_booking")).content.decode()
    assert "tabbar__badge" not in html


def test_coach_shell(client, coach_user, client_user, settings):
    settings.DEBUG = True  # без подключённого Диска в DEBUG — локальное хранилище
    for i in range(3):
        Homework.objects.create(client=client_user, date=f"2026-11-0{i + 1}", drive_file_id=str(i), duration_sec=60)
    Homework.objects.create(client=client_user, date="2026-11-05", drive_file_id="x", duration_sec=60, status="checked")
    client.force_login(coach_user)
    html = client.get(reverse("coach_today")).content.decode()
    for label in ("Сегодня", "Создать запись", "Проверка ДЗ", "Клиенты и статистика", "Выйти"):
        assert label in html
    assert 'class="badge sidenav__badge">3<' in html
    assert "drive-status" in html
    assert "Локальное хранилище (разработка)" in html


def test_hx_toast_header_is_ascii_json():
    resp = hx_toast(HttpResponse(), "Готово — клиент получит уведомление")
    raw = resp.headers["HX-Trigger"]
    raw.encode("ascii")
    assert json.loads(raw) == {"toast": "Готово — клиент получит уведомление"}


def test_coach_shell_drive_off_without_debug(client, coach_user, settings):
    settings.DEBUG = False
    client.force_login(coach_user)
    html = client.get(reverse("coach_today")).content.decode()
    assert "Google Диск не подключён" in html
