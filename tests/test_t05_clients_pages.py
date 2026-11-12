"""T05: экраны клиентов инструктора — плитки (K3-grid), карточка (K-profile), правка (K-edit),
добавление (K-add → K-added), «Записать» (K-book). Пароли — только POST, не в адресе и не в ленте, показ один раз."""
from datetime import date, datetime, time, timedelta
from urllib.parse import unquote
from zoneinfo import ZoneInfo

import pytest
from django.urls import NoReverseMatch, reverse

from accounts.models import LessonType, User
from core import timeutil
from homework.models import Homework
from notifications.models import Notification
from schedule.models import Booking, Slot

TZ = ZoneInfo("Asia/Almaty")
TODAY = date(2026, 11, 9)  # понедельник
HX = {"HTTP_HX_REQUEST": "true"}


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    monkeypatch.setattr(timeutil, "now_local", lambda: timeutil.local_dt(TODAY, time(10, 0)))


def joined(user, d):
    user.date_joined = datetime(d.year, d.month, d.day, 9, 0, tzinfo=TZ)
    user.save()
    return user


def hw(user, d, sec=30):
    return Homework.objects.create(client=user, date=d, drive_file_id="f", duration_sec=sec)


@pytest.fixture
def coach(client, coach_user):
    client.force_login(coach_user)
    return client


@pytest.fixture
def team(make_client):
    a = joined(make_client("+77010000001", first_name="Асель", last_name="Бекова",
                           lesson_type=LessonType.GROUP), date(2026, 9, 2))
    b = joined(make_client("+77010000002", first_name="Ержан", last_name="Тулегенов"), date(2026, 9, 2))
    for n in range(1, 8):
        hw(a, TODAY - timedelta(days=n))
    return a, b


def actions(coach_user):
    return [n.text for n in Notification.objects.filter(user=coach_user, kind=Notification.Kind.COACH_ACTION)
            .order_by("pk")]


def all_texts():
    return " ".join(Notification.objects.values_list("text", flat=True)) + " ".join(
        Notification.objects.values_list("link", flat=True))


# ---------- «Клиенты» плитками ----------

def test_clients_grid_by_board(coach, team):
    a, b = team
    html = coach.get(reverse("coach_clients")).content.decode()
    for text in ("Клиенты", "Сначала отстающие", "По имени", "Группа", "Индивид.", "ДЗ сдано за неделю",
                 'aria-label="Поиск"', 'aria-label="Добавить клиента"'):
        assert text in html, text
    assert reverse("coach_client_create") in html
    assert reverse("coach_client_card", args=[a.pk]) in html and reverse("coach_client_card", args=[b.pk]) in html
    assert "6 из 6" in html and "0 из 6" in html
    assert html.index("Ержан Тулегенов") < html.index("Асель Бекова")  # сначала отстающие
    assert html.count("kc-tile--low") == 1
    assert html.count('class="kc-sq kc-sq--') == 14
    assert "ДЗ за 30 дней" not in html and "Только отстающие" not in html


def test_clients_grid_order_kind_and_search(coach, team):
    by_name = coach.get(reverse("coach_clients"), {"order": "name"}).content.decode()
    assert by_name.index("Асель Бекова") < by_name.index("Ержан Тулегенов")
    assert 'aria-pressed="true"' in by_name
    group = coach.get(reverse("coach_clients"), {"kind": "group"}).content.decode()
    assert "Асель Бекова" in group and "Ержан Тулегенов" not in group
    found = coach.get(reverse("coach_clients"), {"q": "тулег"}, **HX).content.decode()
    assert "Ержан Тулегенов" in found and "Асель Бекова" not in found and "<html" not in found


def test_statistics_table_routes_are_gone():
    for name in ("coach_clients_table", "coach_client_toggle_type"):
        with pytest.raises(NoReverseMatch):
            reverse(name, args=[1]) if name.endswith("type") else reverse(name)


def test_clients_pages_are_coach_only(client, client_user):
    client.force_login(client_user)
    for url in (reverse("coach_clients"), reverse("coach_client_card", args=[client_user.pk]),
                reverse("coach_client_create"), reverse("coach_client_book", args=[client_user.pk]),
                reverse("coach_client_added", args=[client_user.pk])):
        assert client.get(url).status_code == 302, url


# ---------- карточка ----------

def test_card_by_board(coach, team):
    a, b = team
    pending = hw(b, date(2026, 11, 8), sec=185)
    html = coach.get(reverse("coach_client_card", args=[b.pk])).content.decode()
    for text in ("Ержан Тулегенов", "+7 701 000 00 02 · с 2 сентября", "Записать", "WhatsApp", "ДЗ сдано",
                 "день подряд", "Ноябрь", "Предыдущий месяц", "Следующий месяц", "тренировка", "пропуск",
                 "записан", "Последние домашки", "Вс, 8 ноября · 3:05", "Проверить",
                 "Пн, 9 ноября — ДЗ ещё не сдано"):
        assert text in html, text
    assert "https://wa.me/77010000002" in html
    assert reverse("coach_client_book", args=[b.pk]) in html
    assert reverse("coach_client_edit", args=[b.pk]) in html
    assert f"{reverse('coach_review')}?hw={pending.pk}" in html
    assert html.count('class="kc-cal__day') == 30


def test_card_month_navigation_and_limits(coach, team):
    b = team[1]
    url = reverse("coach_client_card", args=[b.pk])
    html = coach.get(url, {"month": "2026-10"}).content.decode()
    assert "Октябрь" in html and "?month=2026-09" in html and "?month=2026-11" in html
    early = coach.get(url, {"month": "2020-01"}).content.decode()  # раньше аккаунта — первый месяц
    assert "Сентябрь" in early and "?month=2026-08" not in early
    assert "Ноябрь" in coach.get(url, {"month": "мусор"}).content.decode()


def test_card_404_for_coach_and_unknown(coach, coach_user):
    assert coach.get(reverse("coach_client_card", args=[coach_user.pk])).status_code == 404
    assert coach.get(reverse("coach_client_card", args=[99999])).status_code == 404


# ---------- правка (K-edit) ----------

def edit(coach, user, **over):
    data = {"last_name": user.last_name, "first_name": user.first_name, "phone": user.phone,
            "lesson_type": user.profile.lesson_type, "new_password": ""}
    data.update(over)
    return coach.post(reverse("coach_client_edit", args=[user.pk]), data)


def test_edit_screen_by_board(coach, client_user):
    html = coach.get(reverse("coach_client_edit", args=[client_user.pk])).content.decode()
    for text in ("Данные клиента", "Фамилия", "Имя", "Телефон (логин)", "Тип занятий", "Индивидуальные",
                 "Группа (до 2)", "Клиент видит и бронирует только окна своего типа", "Новый пароль",
                 "Сгенерировать", "Оставьте пустым, если пароль менять не нужно.", "Сохранить",
                 "Айгерим получит уведомление, если сменится тип занятий"):
        assert text in html, text
    assert reverse("coach_client_card", args=[client_user.pk]) in html
    assert "secret-pass" not in html


def test_edit_without_password_keeps_it_and_returns_to_card(coach, coach_user, client_user):
    resp = edit(coach, client_user, last_name="Бекова", phone="8 701 778 67 22")
    assert resp.status_code == 302 and resp["Location"] == reverse("coach_client_card", args=[client_user.pk])
    client_user.refresh_from_db()
    assert (client_user.last_name, client_user.phone) == ("Бекова", "+77017786722")
    assert client_user.check_password("secret-pass")
    assert not Notification.objects.filter(user=client_user).exists()  # тип не менялся — клиенту тихо
    assert actions(coach_user) == ["изменили данные клиента Айгерим Бекова"]


def test_edit_type_change_notifies_client_and_logs(coach, coach_user, client_user):
    edit(coach, client_user, lesson_type=LessonType.GROUP)
    client_user.profile.refresh_from_db()
    assert client_user.profile.lesson_type == LessonType.GROUP
    note = Notification.objects.get(user=client_user)
    assert "групп" in note.text
    assert actions(coach_user) == ["изменили данные клиента Айгерим Сапарова",
                                   "перевели клиента Айгерим Сапарова в группу"]


def test_edit_new_password_shows_access_text_once(coach, coach_user, client_user):
    resp = edit(coach, client_user, new_password="ruma-7342")
    added = reverse("coach_client_added", args=[client_user.pk])
    assert resp.status_code == 302 and resp["Location"] == added
    client_user.refresh_from_db()
    assert client_user.check_password("ruma-7342")
    page = coach.get(added)
    html = page.content.decode()
    assert "ruma-7342" in html and "Ваш новый пароль в Scolio." in html
    assert "Отправить в WhatsApp" in unquote(html) and "https://wa.me/77011112233?text=" in html
    assert "Скопировать текст" in html and "Открыть карточку Айгерим" in html
    assert page["Cache-Control"].startswith("no-store") or "no-store" in page["Cache-Control"]
    again = coach.get(added)  # повторно по ссылке пароль не показывается
    assert again.status_code == 302 and again["Location"] == reverse("coach_client_card", args=[client_user.pk])
    assert actions(coach_user) == ["изменили данные клиента Айгерим Сапарова", "сменили пароль клиенту Айгерим Сапарова"]
    assert "ruma-7342" not in all_texts()


def test_edit_short_password_rejected(coach, client_user):
    resp = edit(coach, client_user, new_password="ab1")
    assert resp.status_code == 200
    assert "Не меньше 6 символов" in resp.content.decode()
    client_user.refresh_from_db()
    assert client_user.check_password("secret-pass")


def test_edit_taken_phone_rejected(coach, client_user, make_client):
    other = make_client(phone="+77020000000", first_name="Ольга")
    resp = edit(coach, other, phone="+77011112233", new_password="ruma-7342")
    assert resp.status_code == 200 and "Этот телефон уже занят" in resp.content.decode()
    other.refresh_from_db()
    assert other.phone == "+77020000000" and other.check_password("secret-pass")


def test_edit_coach_is_404(coach, coach_user):
    assert coach.get(reverse("coach_client_edit", args=[coach_user.pk])).status_code == 404


# ---------- добавление (K-add → K-added) ----------

def new_client(**over):
    data = {"last_name": "Бекова", "first_name": "Асель", "phone": "+7 701 000 00 17",
            "lesson_type": "group", "password": "luna4827"}
    data.update(over)
    return data


def test_add_screen_by_board(coach):
    html = coach.get(reverse("coach_client_create")).content.decode()
    for text in ("Новый клиент", "Фамилия", "Имя", "Телефон — он же логин", "Тип занятий", "Индивидуальные",
                 "Группа (до 2)", "Пароль", "Сгенерировать", "Клиент сможет сменить его в своих настройках",
                 "Создать клиента", 'aria-label="Назад к клиентам"'):
        assert text in html, text
    assert "readonly" in html


def test_add_creates_client_and_shows_message_once(coach, coach_user, settings):
    settings.SITE_URL = "https://scolio.example"
    resp = coach.post(reverse("coach_client_create"), new_client())
    user = User.objects.get(phone="+77010000017")
    added = reverse("coach_client_added", args=[user.pk])
    assert resp.status_code == 302 and resp["Location"] == added
    assert user.profile.lesson_type == "group" and user.check_password("luna4827")
    html = coach.get(added).content.decode()
    assert "Асель добавлена" in html
    assert "Отправьте ей логин и пароль — вот готовое сообщение." in html
    assert "Вы добавлены в Scolio — здесь запись на тренировки и домашки." in html
    assert "Сайт: https://scolio.example" in html and "Логин: +7 701 000 00 17" in html and "Пароль: luna4827" in html
    assert "https://wa.me/77010000017?text=" in html and "Скопировать текст" in html
    assert "Открыть карточку Асель" in html and reverse("coach_client_card", args=[user.pk]) in html
    assert coach.get(added).status_code == 302
    assert actions(coach_user) == ["добавили клиента Асель Бекова (группа)"]
    assert "luna4827" not in all_texts()


def test_added_for_man_and_other_client_gets_no_password(coach, client_user):
    coach.post(reverse("coach_client_create"), new_client(last_name="Тулегенов", first_name="Ержан",
                                                          lesson_type="individual"))
    user = User.objects.get(phone="+77010000017")
    # пароль, ожидающий показа, не уходит на экран другого клиента
    assert coach.get(reverse("coach_client_added", args=[client_user.pk])).status_code == 302
    html = coach.get(reverse("coach_client_added", args=[user.pk])).content.decode()
    assert "Ержан добавлен" in html and "Отправьте ему логин и пароль" in html and "luna4827" in html


def test_add_errors_in_russian_and_input_kept(coach, client_user):
    resp = coach.post(reverse("coach_client_create"), new_client(phone="8 701 111 22 33", first_name="Ольга"))
    html = resp.content.decode()
    assert resp.status_code == 200 and "Этот телефон уже занят" in html
    assert 'value="Ольга"' in html and 'value="8 701 111 22 33"' in html
    resp = coach.post(reverse("coach_client_create"), new_client(first_name="", phone="12"))
    html = resp.content.decode()
    assert "Обязательное поле." in html and "Введите номер в формате +7 7XX XXX XX XX" in html
    assert User.objects.filter(role=User.Role.CLIENT).count() == 1


def test_password_never_in_redirect_url(coach, client_user):
    resp = coach.post(reverse("coach_client_create"), new_client())
    assert "luna4827" not in resp["Location"]
    resp = edit(coach, client_user, new_password="ruma-7342")
    assert "ruma-7342" not in resp["Location"]


def test_reset_password_route_kept_post_only(coach, coach_user, client_user):
    assert coach.get(reverse("coach_client_reset_password", args=[client_user.pk])).status_code == 405
    resp = coach.post(reverse("coach_client_reset_password", args=[client_user.pk]))
    assert resp.status_code == 302 and resp["Location"] == reverse("coach_client_added", args=[client_user.pk])
    client_user.refresh_from_db()
    assert not client_user.check_password("secret-pass")
    html = coach.get(resp["Location"]).content.decode()
    assert "Ваш новый пароль в Scolio." in html
    assert actions(coach_user) == ["сбросили пароль клиенту Айгерим Сапарова"]


# ---------- «Записать» из карточки (K-book) ----------

@pytest.fixture
def week(db):
    def slot(d, h, kind=LessonType.INDIVIDUAL):
        return Slot.objects.create(date=d, start_time=time(h), end_time=time(h + 1), kind=kind,
                                   capacity=2 if kind == LessonType.GROUP else 1)
    return {
        "today": slot(TODAY, 15),
        "wed12": slot(date(2026, 11, 11), 12), "wed15": slot(date(2026, 11, 11), 15),
        "wed_group": slot(date(2026, 11, 11), 13, LessonType.GROUP),
        "tue_group": slot(date(2026, 11, 10), 13, LessonType.GROUP),
    }


def test_book_sheet_by_board(coach, client_user, week):
    Booking.objects.create(client=client_user, slot=week["today"], date=TODAY)
    html = coach.get(reverse("coach_client_book", args=[client_user.pk]), **HX).content.decode()
    assert "<html" not in html
    for text in ("Записать Айгерим", "Индивидуальные · ближайшая запись — сегодня, 15:00", "День",
                 "только индивидуальные окна", "Время", "12:00", "свободно", "Записать на ср 11, 12:00",
                 "Айгерим получит уведомление о записи"):
        assert text in html, text
    assert "13:00" not in html  # окна другого типа не предлагаются
    other = coach.get(reverse("coach_client_book", args=[client_user.pk]),
                      {"day": "2026-11-11", "slot": week["wed15"].pk}, **HX).content.decode()
    assert "Записать на ср 11, 15:00" in other


def test_book_from_card_books_and_logs(coach, coach_user, client_user, week):
    resp = coach.post(reverse("coach_client_book", args=[client_user.pk]), {"slot": week["wed12"].pk})
    assert resp.status_code == 302 and resp["Location"] == reverse("coach_client_card", args=[client_user.pk])
    booking = Booking.objects.get(client=client_user, slot=week["wed12"])
    assert booking.status == Booking.Status.ACTIVE
    assert Notification.objects.filter(user=client_user, kind=Notification.Kind.BOOKED).exists()
    assert actions(coach_user) == ["записали клиента Айгерим Сапарова на ср, 11 ноября, 12:00"]


def test_book_wrong_type_rejected(coach, coach_user, client_user, week):
    resp = coach.post(reverse("coach_client_book", args=[client_user.pk]), {"slot": week["wed_group"].pk}, **HX)
    assert resp.status_code == 200 and "У клиента другой тип занятий" in resp.content.decode()
    assert not Booking.objects.filter(client=client_user).exists()
    assert actions(coach_user) == []


def test_book_page_without_htmx_opens_card_with_sheet(coach, client_user, week):
    html = coach.get(reverse("coach_client_book", args=[client_user.pk])).content.decode()
    assert "<html" in html and "Записать Айгерим" in html and "data-autoopen" in html


# ---------- стили ----------

def test_t05_rules_only_under_shell_coach_and_table_css_gone():
    import re
    from pathlib import Path

    css = (Path(__file__).resolve().parent.parent / "static" / "css" / "app.css").read_text(encoding="utf-8")
    section = css[css.index("/* === T05: клиенты инструктора"):]
    section = re.sub(r"/\*.*?\*/", "", section, flags=re.S)
    selectors = [s.strip() for block in re.findall(r"([^{}]+)\{", section) for s in block.split(",")]
    assert selectors and [s for s in selectors if not s.startswith(".shell-coach")] == []
    for orphan in (r"\.clients-table\b", r"\.clients-filters\b", r"\.hw-meter\b", r"\.credentials\b", r"\.chip--toggle\b"):
        assert not re.search(orphan, css), orphan
    assert not (Path(__file__).resolve().parent.parent / "static" / "js" / "stats.js").exists()
