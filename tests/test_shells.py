import json

import pytest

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
    assert 'class="ab-logo"' in html  # логотип-позвоночник
    assert f'href="{reverse("client_settings")}" class="ab-round" aria-label="Настройки"' in html
    for label in ("Главная", "Запись", "Домашки — загрузить видео", "Прогресс"):
        assert f'aria-label="{label}"' in html
    assert 'class="ab-nav__dot"' in html
    assert 'aria-label="Уведомления, 2 новых"' in html  # два непрочитанных
    assert "htmx.org@2.0" in html
    assert "hx-headers" in html and "X-CSRFToken" in html
    assert "app.css" in html and "app.js" in html


def test_client_shell_without_unread_has_no_badge(client, client_user):
    client.force_login(client_user)
    html = client.get(reverse("client_booking")).content.decode()
    assert "ab-nav__dot" not in html and 'aria-label="Уведомления"' in html


def _coach_nav(html):
    start = html.index('<nav class="ab-nav" aria-label="Разделы">')
    return html[start:html.index("</nav>", start)]


def test_coach_shell(client, coach_user, client_user):
    """T03 (R04): оболочка по C1-today — логотип и шестерёнка сверху, тёмное меню из 5 пунктов, жёлтый центр."""
    for i in range(3):
        Homework.objects.create(client=client_user, date=f"2026-11-0{i + 1}", drive_file_id=str(i), duration_sec=60)
    Homework.objects.create(client=client_user, date="2026-11-05", drive_file_id="x", duration_sec=60, status="checked")
    client.force_login(coach_user)
    html = client.get(reverse("coach_today")).content.decode()
    assert '<body class="shell-coach"' in html
    top = html[html.index('<header class="ab-topbar">'):]
    top = top[:top.index("</header>")]
    assert 'class="ab-logo"' in top and f'href="{reverse("coach_today")}"' in top
    assert f'href="{reverse("coach_settings_page")}" class="ab-round" aria-label="Настройки"' in top
    nav = _coach_nav(html)
    assert nav.count('class="ab-nav__item') == 5
    assert 'aria-label="Проверка ДЗ, 3 видео"' in nav  # проверенное ДЗ не считается
    assert '<span class="ab-nav__badge" aria-hidden="true">3</span>' in nav
    for gone in ("sidenav", "coach-topbar", "coach-tabbar", "coach-bell-badge", "drive-status", "Клиенты и статистика"):
        assert gone not in html, gone


def test_coach_menu_five_items_in_board_order(client, coach_user):
    client.force_login(coach_user)
    nav = _coach_nav(client.get(reverse("coach_today")).content.decode())
    hrefs = [reverse(n) for n in ("coach_today", "coach_clients", "coach_create_slots", "coach_review",
                                  "coach_notifications")]
    positions = [nav.index(f'href="{h}"') for h in hrefs]
    assert positions == sorted(positions)
    for label in ("Сегодня", "Клиенты", "Создать запись", "Проверка ДЗ", "Уведомления"):
        assert f'aria-label="{label}"' in nav, label
    assert f'class="ab-nav__item ab-nav__item--main" href="{reverse("coach_create_slots")}"' in nav
    assert f'href="{reverse("coach_today")}" aria-label="Сегодня" aria-current="page"' in nav
    assert nav.count('aria-current="page"') == 1


@pytest.mark.parametrize("name, label", [("coach_clients", "Клиенты"), ("coach_create_slots", "Создать запись"),
                                         ("coach_review", "Проверка ДЗ"), ("coach_notifications", "Уведомления")])
def test_coach_menu_marks_current_page(client, coach_user, name, label):
    client.force_login(coach_user)
    html = client.get(reverse(name)).content.decode()
    assert '<body class="shell-coach' in html
    nav = _coach_nav(html)
    assert nav.count('aria-current="page"') == 1
    i = nav.index(f'aria-label="{label}"')
    assert nav[i:i + len(label) + 40].count('aria-current="page"') == 1


def test_coach_unread_badge_in_menu(client, coach_user):
    Notification.objects.create(user=coach_user, kind="hw_uploaded", text="загрузила ДЗ", actor="Айгерим Сапарова")
    client.force_login(coach_user)
    nav = _coach_nav(client.get(reverse("coach_today")).content.decode())
    assert 'id="coach-unread-badge"' in nav and 'aria-label="Уведомления, 1 новых"' in nav
    assert '<span class="ab-nav__badge" aria-hidden="true">1</span>' in nav


def test_hx_toast_header_is_ascii_json():
    resp = hx_toast(HttpResponse(), "Готово — клиент получит уведомление")
    raw = resp.headers["HX-Trigger"]
    raw.encode("ascii")
    assert json.loads(raw) == {"toast": "Готово — клиент получит уведомление"}
