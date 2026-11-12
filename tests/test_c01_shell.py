"""C01: новая оболочка клиентки (шапка, меню из 5 пунктов, шрифты), Главная с карточкой дня, вход."""
import re
from datetime import date, time

import pytest
from django.template.loader import render_to_string
from django.urls import reverse

from accounts.models import LessonType
from core import timeutil
from homework.models import Homework
from notifications.models import Notification
from schedule.models import Booking, Slot

MON = date(2026, 11, 9)
HX = {"HTTP_HX_REQUEST": "true"}
CLIENT_PAGES = ["client_home", "client_booking", "client_homework", "client_notifications",
                "client_progress", "client_settings"]


@pytest.fixture
def clock(monkeypatch):
    state = {"now": timeutil.local_dt(MON, time(10, 20))}
    monkeypatch.setattr(timeutil, "now_local", lambda: state["now"])

    def set_now(t, d=MON):
        state["now"] = timeutil.local_dt(d, t)
    return set_now


@pytest.fixture
def me(clock, make_client):
    return make_client()  # часы уже подменены: date_joined = MON


@pytest.fixture
def logged(client, me):
    client.force_login(me)
    return client


def book(user, d=MON, start=time(12), end=time(13)):
    slot = Slot.objects.create(date=d, start_time=start, end_time=end, kind=LessonType.INDIVIDUAL, capacity=1)
    return Booking.objects.create(client=user, slot=slot, date=d)


def nav_of(html):
    start = html.index('class="ab-nav"')
    return html[start:html.index("</nav>", start)]


def topbar_of(html):
    start = html.index('class="ab-topbar')
    return html[start:html.index("</header>", start)]


def day_card(html):
    start = html.index('class="day-card')
    return html[start:html.index("</section>", start)]


def text(fragment):
    return " ".join(re.sub(r"<[^>]+>", " ", fragment).split())


# ---------- куда попадает клиентка ----------

def test_home_url():
    assert reverse("client_home") == "/home/"


def test_client_login_lands_on_home(client, me):
    resp = client.post(reverse("login"), {"phone": "87011112233", "password": "secret-pass"})
    assert resp.status_code == 302 and resp.url == reverse("client_home")
    assert client.get(reverse("home")).url == reverse("client_home")


def test_client_on_coach_page_goes_home(logged):
    assert logged.get(reverse("coach_today")).url == reverse("client_home")


def test_home_for_anonymous_and_coach(client, db, coach_user):
    assert client.get(reverse("client_home")).url.startswith(reverse("login"))
    client.force_login(coach_user)
    assert client.get(reverse("client_home")).url == reverse("coach_today")


# ---------- карточка дня ----------

def test_day_card_training_with_countdown(logged, me):
    book(me)  # 12:00, сейчас 10:20
    card = text(day_card(logged.get(reverse("client_home")).content.decode()))
    assert "Привет, Айгерим. Сегодня тренировка" in card
    assert "12:00" in card
    assert "Через 1 ч 40 мин. Домашку сегодня присылать не нужно." in card
    html = day_card(logged.get(reverse("client_home")).content.decode())
    assert f'href="{reverse("client_bookings")}"' in html and ">Мои записи<" in html
    assert f'href="{reverse("client_homework")}"' in html and ">Всё равно загрузить<" in html


def test_day_card_countdown_minutes_only(logged, me, clock):
    book(me)
    clock(time(11, 35))
    card = text(day_card(logged.get(reverse("client_home")).content.decode()))
    assert "Через 25 мин. Домашку сегодня присылать не нужно." in card


def test_day_card_training_started_has_no_countdown(logged, me, clock):
    book(me)
    clock(time(12, 10))
    card = text(day_card(logged.get(reverse("client_home")).content.decode()))
    assert "Привет, Айгерим. Сегодня тренировка" in card
    assert "Тренировка в 12:00." in card
    assert "Через" not in card


def test_day_card_homework_needed(logged):
    html = day_card(logged.get(reverse("client_home")).content.decode())
    card = text(html)
    # T01 (R08): доска AB-home-day
    assert "Привет, Айгерим. Сегодня без тренировки" in card
    assert "Загрузите видео за сегодня" in card
    assert "До 23:59 · длина до 5 минут" in card
    assert f'href="{reverse("client_homework")}"' in html and "</svg>Снять или выбрать видео</a>" in html
    assert "M16 10l6-3v10l-6-3" in html  # иконка камеры
    assert "Мои записи" not in card and "Сегодня домашка" not in card


@pytest.mark.parametrize("status, label", [(Homework.Status.PENDING, "На проверке"),
                                           (Homework.Status.CHECKED, "Проверено")])
def test_day_card_homework_done(logged, me, status, label):
    Homework.objects.create(client=me, date=MON, drive_file_id="f", duration_sec=60, status=status)
    card = text(day_card(logged.get(reverse("client_home")).content.decode()))
    assert "Привет, Айгерим. Домашка на сегодня сдана" in card
    assert label in card
    assert "Пришлите видео" not in card


# ---------- меню ----------

@pytest.mark.parametrize("name", CLIENT_PAGES)
def test_every_client_page_has_new_menu(logged, name):
    html = logged.get(reverse(name)).content.decode()
    nav = nav_of(html)
    assert nav.count("<a ") == 5
    expected = [("client_home", "Главная"), ("client_booking", "Запись"),
                ("client_homework", "Домашки — загрузить видео"), ("client_progress", "Прогресс"),
                ("client_notifications", "Уведомления")]
    for url_name, label in expected:
        assert re.search(rf'href="{reverse(url_name)}"[^>]*aria-label="{label}"', nav), label
    assert nav.count('aria-current="page"') == (0 if name == "client_settings" else 1)
    if name != "client_settings":
        assert re.search(rf'href="{reverse(name)}"[^>]*aria-current="page"', nav)
    assert "ab-nav__dot" not in nav
    assert "Unbounded" in html and "Golos+Text" in html
    assert 'class="shell-client' in html


def test_menu_order_and_central_button(logged):
    nav = nav_of(logged.get(reverse("client_home")).content.decode())
    hrefs = re.findall(r'href="([^"]+)"', nav)
    assert hrefs == [reverse(n) for n in ("client_home", "client_booking", "client_homework",
                                          "client_progress", "client_notifications")]
    assert re.search(rf'class="ab-nav__item ab-nav__item--main"[^>]*href="{reverse("client_homework")}"', nav)


def test_menu_unread_dot_and_label(logged, me):
    Notification.objects.create(user=me, kind="booked", text="a")
    Notification.objects.create(user=me, kind="moved", text="b")
    Notification.objects.create(user=me, kind="moved", text="c", read_at="2026-11-01T10:00+05:00")
    nav = nav_of(logged.get(reverse("client_home")).content.decode())
    assert 'aria-label="Уведомления, 2 новых"' in nav
    assert 'id="unread-badge"' in nav and nav.count("ab-nav__dot") == 1


def test_read_all_updates_menu_oob(logged, me):
    Notification.objects.create(user=me, kind="booked", text="a")
    html = logged.post(reverse("notifications_read_all"), **HX).content.decode()
    oob = html[html.index('id="unread-badge"') - 200:]
    oob = oob[:oob.index("</a>")]
    assert 'hx-swap-oob="true"' in oob
    assert 'aria-label="Уведомления"' in oob and "ab-nav__dot" not in oob
    assert 'aria-current="page"' in oob


# ---------- шапка ----------

@pytest.mark.parametrize("name", ["client_home", "client_booking", "client_homework", "client_progress",
                                  "client_notifications"])
def test_topbar_logo_and_settings(logged, name):
    top = topbar_of(logged.get(reverse(name)).content.decode())
    assert re.search(rf'href="{reverse("client_home")}"[^>]*class="ab-logo"', top) and "Scolio" in top
    assert re.search(rf'href="{reverse("client_settings")}"[^>]*aria-label="Настройки"', top)
    assert 'aria-current' not in top


def test_topbar_on_settings_closes_to_home(logged):
    top = topbar_of(logged.get(reverse("client_settings")).content.decode())
    assert re.search(rf'href="{reverse("client_home")}"[^>]*aria-label="Закрыть настройки"[^>]*aria-current="page"',
                     top)


def test_back_header_component():
    html = render_to_string("components/back_header.html",
                            {"href": "/home/", "label": "Назад на главную", "title": "Свободные окна"})
    assert 'class="ab-topbar ab-topbar--back"' in html
    assert re.search(r'href="/home/"[^>]*aria-label="Назад на главную"', html)
    assert re.search(r"<h1[^>]*>Свободные окна</h1>", html)


# ---------- инструктор и вход ----------

def test_coach_shell_has_no_client_classes(client, coach_user):
    client.force_login(coach_user)
    html = client.get(reverse("coach_today")).content.decode()
    assert "shell-client" not in html and '<body class="shell-coach"' in html
    # T03: своя мобильная оболочка по C1-today — меню инструктора, не клиентки
    assert 'href="/booking/"' not in html and 'aria-label="Домашки — загрузить видео"' not in html
    assert 'aria-label="Создать запись"' in html and "coach-tabbar" not in html


def test_login_page_by_board_login(client, db):
    """T01 (R06): доска LOGIN — зелёный блок «Scolio», поля, глаз у пароля, нижняя подпись."""
    html = client.get(reverse("login")).content.decode()
    assert 'class="page-auth"' in html and "Golos+Text" in html and "Unbounded" in html
    assert '<h1 class="login__name">Scolio</h1>' in html
    for t in ("Запись на тренировки и домашки — в одном месте", ">Телефон", ">Пароль", ">Войти</button>",
              "Аккаунт создаёт инструктор. Забыли пароль? Напишите инструктору — вам пришлют новый."):
        assert t in html, t
    for gone in ("Телефон и пароль от инструктора", "Регистрации нет", ">Вход<"):
        assert gone not in html, gone
    assert 'name="phone"' in html and 'name="password"' in html and 'autocomplete="current-password"' in html
    assert 'id="login-password"' in html
    assert 'aria-label="Показать пароль" aria-controls="login-password" data-pwd-eye' in html
    assert "js/accounts.js" in html  # глаз переключает type
    assert 'id="login-err"' not in html


def test_login_error_by_board_login_error(client, client_user):
    """T01 (R07): ошибка под паролем, рамка поля — через aria-invalid, телефон остаётся."""
    resp = client.post(reverse("login"), {"phone": "8 701 111 22 33", "password": "wrong"})
    html = resp.content.decode()
    err = 'id="login-err" role="alert">Неверный телефон или пароль. Проверьте номер и попробуйте ещё раз.</span>'
    assert err in html
    assert 'aria-invalid="true" aria-describedby="login-err"' in html
    assert html.index('name="password"') < html.index('id="login-err"') < html.index(">Войти</button>")
    assert 'value="8 701 111 22 33"' in html


# ---------- стили ----------

def _css():
    from pathlib import Path
    from django.conf import settings
    return (Path(settings.BASE_DIR) / "static" / "css" / "app.css").read_text(encoding="utf-8")


def test_ab_tokens_in_root():
    css = _css()
    root = css[css.index(":root {"):css.index("}", css.index(":root {"))]
    for token, value in (("--ab-ink", "#142420"), ("--ab-bg", "#F2F5F3"), ("--ab-green", "#127160"),
                         ("--ab-yellow", "#F2B441"), ("--ab-display", '"Unbounded"'), ("--ab-text", '"Golos Text"')):
        assert re.search(rf"{token}:\s*{re.escape(value)}", root), token


def test_c01_rules_only_under_client_or_auth():
    css = _css()
    section = css[css.index("/* === C01:"):]
    nxt = section.find("/* ===", 10)
    section = re.sub(r"/\*.*?\*/", "", section[:nxt] if nxt > 0 else section, flags=re.S)
    selectors = [s.strip() for block in re.findall(r"([^{}]+)\{", section) for s in block.split(",")]
    assert selectors
    bad = [s for s in selectors if not s.startswith((".shell-client", ".page-auth"))]
    assert bad == []
