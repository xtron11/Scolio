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


def test_coach_shell(client, coach_user, client_user, settings):
    settings.DEBUG = True  # без подключённого Диска в DEBUG — локальное хранилище
    for i in range(3):
        Homework.objects.create(client=client_user, date=f"2026-11-0{i + 1}", drive_file_id=str(i), duration_sec=60)
    Homework.objects.create(client=client_user, date="2026-11-05", drive_file_id="x", duration_sec=60, status="checked")
    client.force_login(coach_user)
    html = client.get(reverse("coach_today")).content.decode()
    for label in ("Расписание", "Создать запись", "Проверка ДЗ", "Клиенты и статистика", "Уведомления", "Настройки"):
        assert label in html
    assert ">Сегодня<" not in html  # пункт переименован в «Расписание»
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


def test_coach_menu_six_items_and_links(client, coach_user):
    client.force_login(coach_user)
    html = client.get(reverse("coach_today")).content.decode()
    nav = html[html.index('class="sidenav__nav"'):html.index("</nav>", html.index('class="sidenav__nav"'))]
    assert nav.count('class="sidenav__item"') == 6
    for name in ("coach_today", "coach_create_slots", "coach_review", "coach_clients",
                 "coach_notifications", "coach_settings_page"):
        assert f'href="{reverse(name)}"' in nav
    assert f'href="{reverse("coach_today")}" class="sidenav__item" aria-current="page"' in nav


def test_coach_phone_bars(client, coach_user, client_user):
    from notifications.models import Notification
    Notification.objects.create(user=coach_user, kind="hw_uploaded", text="загрузила ДЗ", actor="Айгерим Сапарова")
    Homework.objects.create(client=client_user, date="2026-11-01", drive_file_id="1", duration_sec=60)
    client.force_login(coach_user)
    html = client.get(reverse("coach_today")).content.decode()
    top = html[html.index('class="coach-topbar"'):]
    top = top[:top.index("</header>")]
    assert "инструктор" in top
    assert f'href="{reverse("coach_notifications")}"' in top and 'aria-label="Уведомления, 1 новых"' in top
    assert f'href="{reverse("coach_settings_page")}"' in top and 'aria-label="Настройки"' in top
    bar = html[html.index('class="tabbar coach-tabbar"'):]
    bar = bar[:bar.index("</nav>")]
    for label in ("Расписание", "Создать", "Проверка", "Клиенты"):
        assert label in bar
    for name in ("coach_today", "coach_create_slots", "coach_review", "coach_clients"):
        assert f'href="{reverse(name)}"' in bar
    assert 'class="badge tabbar__badge">1<' in bar  # одно ДЗ на проверке
