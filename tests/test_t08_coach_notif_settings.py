"""T08: уведомления инструктора по CN-notifications, настройки по CS-settings, профиль, пароль, выход."""
import re
from datetime import date, time

import pytest
from django.test import Client
from django.urls import reverse

from accounts.services import coach_settings
from core import timeutil
from notifications import display
from notifications.models import Notification

K = Notification.Kind
MON = date(2026, 11, 9)


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    monkeypatch.setattr(timeutil, "now_local", lambda: timeutil.local_dt(MON, time(14, 0)))


@pytest.fixture
def coach(client, coach_user):
    client.force_login(coach_user)
    return client


def make(user, kind, text, actor="", d=MON, t=time(13, 8), link="", read=False):
    at = timeutil.local_dt(d, t)
    return Notification.objects.create(user=user, kind=kind, text=text, actor=actor, link=link,
                                       created_at=at, read_at=at if read else None)


# ---------- coach_row: строка ленты по доске CN-notifications ----------

def test_row_hw_day_is_relative_to_display_day(coach_user, monkeypatch):
    """Текст хранит абсолютный день; «сегодня»/«вчера» считается при показе, а не при создании."""
    n = make(coach_user, K.HW_UPLOADED, "загрузил ДЗ за 12 ноября (3:12)", "Тимур Нургалиев", d=date(2026, 11, 12))
    for shown, line in ((date(2026, 11, 12), "Видео за сегодня, 3:12."), (date(2026, 11, 13), "Видео за вчера, 3:12."),
                        (date(2026, 11, 16), "Видео за четверг, 3:12."), (date(2026, 11, 25), "Видео за 12 ноября, 3:12.")):
        monkeypatch.setattr(timeutil, "now_local", lambda shown=shown: timeutil.local_dt(shown, time(15, 0)))
        row = display.coach_row(n)
        assert row["title"] == "Тимур загрузил домашку" and row["text"] == line
    r = make(coach_user, K.HW_UPLOADED, "заменил видео ДЗ за 12 ноября (3:12)", "Тимур Нургалиев", d=date(2026, 11, 12))
    monkeypatch.setattr(timeutil, "now_local", lambda: timeutil.local_dt(date(2026, 11, 12), time(15, 0)))
    assert display.coach_row(r)["title"] == "Тимур заменил видео"
    assert display.coach_row(r)["text"] == "Видео за сегодня, 3:12."


def test_row_hw_uploaded(coach_user):
    n = make(coach_user, K.HW_UPLOADED, "загрузил ДЗ (3:12)", "Тимур Нургалиев", link="/coach/review/?hw=1")
    row = display.coach_row(n)
    assert row["title"] == "Тимур загрузил домашку"
    assert row["text"] == "Видео, 3:12."
    assert row["action_label"] == "Проверить"
    assert row["action_url"] == reverse("notification_open", args=[n.pk])
    assert row["time"] == "13:08" and row["icon"] == "video" and row["tone"] == "hw"


def test_row_booked_and_cancelled(coach_user):
    booked = display.coach_row(make(coach_user, K.CLIENT_BOOKED, "записалась на ср, 11 ноября, 13:00–14:00",
                                    "Ольга Петрова", link="/coach/?day=2026-11-11"))
    assert booked["title"] == "Ольга записалась" and booked["text"] == "Ср, 11 ноября, 13:00–14:00."
    assert booked["action_label"] == "Открыть день" and booked["icon"] == "calendar"
    cancelled = display.coach_row(make(coach_user, K.CLIENT_CANCELLED, "отменила запись на чт, 12 ноября, 12:00",
                                       "Карина Бек", link="/coach/?day=2026-11-12"))
    assert cancelled["title"] == "Карина отменила запись"
    assert cancelled["text"] == "Чт, 12 ноября, 12:00 — окно снова свободно."
    assert cancelled["icon"] == "cancel"


def test_row_summary_and_own_action_have_no_stray_action(coach_user):
    summary = display.coach_row(make(coach_user, K.MORNING_SUMMARY, "Сегодня 2 тренировки: 12:00 Имя · ДЗ ждут проверки: 7",
                                     link="/coach/?day=2026-11-09"))
    assert summary["title"] == "Утренняя сводка" and summary["text"].startswith("Сегодня 2 тренировки")
    assert summary["action_label"] == "Расписание" and summary["icon"] == "sun"
    mine = display.coach_row(make(coach_user, K.COACH_ACTION, "создали 4 окна", "Вы", link="/coach/", read=True))
    assert mine["title"] == "Вы создали 4 окна" and mine["text"] == ""
    assert mine["action_label"] == "" and mine["action_url"] == ""


def test_row_unknown_text_falls_back_to_sentence(coach_user):
    row = display.coach_row(make(coach_user, K.HW_UPLOADED, "что-то новенькое", "Тимур Нургалиев"))
    assert row["title"] == "Тимур что-то новенькое"


# ---------- лента ----------

def test_feed_markup_and_my_actions_link(coach, coach_user):
    make(coach_user, K.HW_UPLOADED, "загрузил ДЗ (3:12)", "Тимур Нургалиев", link="/coach/review/?hw=1")
    make(coach_user, K.COACH_ACTION, "создали окно", "Вы", read=True)
    html = coach.get(reverse("coach_notifications")).content.decode()
    assert "Тимур загрузил домашку" in html and "Видео, 3:12." in html and ">Проверить<" in html
    assert "Прочитать все" in html
    assert f'href="{reverse("coach_notifications")}?f=mine"' in html and "Мои действия" in html
    assert "Вы создали окно" not in html  # свои действия — только в «Мои действия»
    assert "coach-notif__filters" not in html and "segmented" not in html


def test_my_actions_feed_has_own_style_and_clear(coach, coach_user):
    make(coach_user, K.HW_UPLOADED, "загрузил ДЗ (3:12)", "Тимур Нургалиев")
    make(coach_user, K.COACH_ACTION, "создали окно", "Вы", read=True)
    html = coach.get(reverse("coach_notifications"), {"f": "mine"}).content.decode()
    assert "Вы создали окно" in html and "Тимур" not in html
    assert "Очистить" in html and 'id="notif-clear-sheet"' in html and 'id="coach-notif"' in html
    resp = coach.post(reverse("coach_notifications_clear") + "?f=mine")
    assert resp.status_code == 302
    hw = Notification.objects.get(kind=K.HW_UPLOADED)
    assert hw.cleared_at is None
    assert Notification.objects.get(kind=K.COACH_ACTION).cleared_at is not None


def test_unread_rows_marked_and_old_rows_not_rewritten(coach, coach_user):
    n = make(coach_user, K.HW_UPLOADED, "загрузил ДЗ (3:12)", "Тимур Нургалиев")
    html = coach.get(reverse("coach_notifications")).content.decode()
    assert "cn-row--unread" in html
    n.refresh_from_db()
    assert n.text == "загрузил ДЗ (3:12)" and n.actor == "Тимур Нургалиев"


# ---------- настройки ----------

def test_settings_page_cs_settings(coach, coach_user, monkeypatch):
    from homework import storage
    monkeypatch.setattr(storage, "drive_status",
                        lambda: {"mode": "drive", "used": 3 * 1024 ** 3, "total": 15 * 1024 ** 3, "configured": True})
    html = coach.get(reverse("coach_settings_page")).content.decode()
    for text in ("Профиль", "Иванова Алия", "+7 701 999 88 77", "В Scolio с", "Изменить",
                 "Дублировать в Telegram", "Клиент записался", "Клиент отменил запись", "Клиент загрузил ДЗ",
                 "Утренняя сводка в", "Кто сегодня придёт", ">08:00<", ">09:00<", ">10:00<", "Своё", ">Выкл.<",
                 "Google Диск", "Занято 3 из 15 ГБ", "Отключить", "Сменить пароль", "Выйти из аккаунта"):
        assert text in html, text
    assert f'href="{reverse("coach_profile_edit")}"' in html and f'href="{reverse("coach_password")}"' in html
    assert 'role="progressbar"' in html and "data-clock-open" in html
    assert ">Пароль<" not in html and "Текущий" not in html  # форм пароля и профиля на экране больше нет


def test_settings_telegram_button_in_toggle_row(coach, coach_user, settings):
    settings.TELEGRAM_BOT_TOKEN = "t"
    settings.TELEGRAM_BOT_USERNAME = "bot"
    html = coach.get(reverse("coach_settings_page")).content.decode()
    assert f'action="{reverse("telegram_link")}"' in html and ">Подключить<" in html
    cs = coach_settings(coach_user)
    cs.telegram_chat_id = 555
    cs.save()
    html = coach.get(reverse("coach_settings_page")).content.decode()
    assert f'action="{reverse("telegram_unlink")}"' in html and ">Отключить<" in html


def test_logout_sheet_has_phone(coach):
    html = coach.get(reverse("coach_settings_page")).content.decode()
    assert 'id="logout-sheet"' in html and "Выйти из аккаунта?" in html
    assert "Клиенты, расписание и домашки сохранятся. Чтобы вернуться, войдите по номеру +7 701 999 88 77 и паролю." in html
    assert f'action="{reverse("logout")}"' in html and ">Остаться<" in html


# ---------- профиль ----------

def test_profile_edit_screen_and_save(coach, coach_user):
    html = coach.get(reverse("coach_profile_edit")).content.decode()
    for text in ("Профиль", "Загрузить фото", "Фото видят клиенты в своих настройках", "Фамилия", "Имя",
                 "Телефон", "По этому номеру вы входите в Scolio", "Сохранить", "Отмена"):
        assert text in html, text
    assert 'value="Иванова"' in html and 'value="Алия"' in html
    resp = coach.post(reverse("coach_profile_save"),
                      {"last_name": "Петрова", "first_name": "Дина", "phone": "8 701 555 44 33"})
    assert resp.status_code == 302 and resp.url == reverse("coach_settings_page")
    coach_user.refresh_from_db()
    assert (coach_user.last_name, coach_user.phone) == ("Петрова", "+77015554433")


def test_profile_save_error_rerenders_edit_screen(coach, coach_user):
    resp = coach.post(reverse("coach_profile_save"), {"last_name": "Петрова", "first_name": "Дина", "phone": "12"})
    assert resp.status_code == 400
    html = resp.content.decode()
    assert "Введите номер в формате +7 7XX XXX XX XX" in html and "По этому номеру вы входите в Scolio" in html
    coach_user.refresh_from_db()
    assert coach_user.last_name == "Иванова"


# ---------- пароль (риск) ----------

def pw(old="coach-pass", new="spina-2026", repeat=None):
    return {"old_password": old, "new_password1": new, "new_password2": new if repeat is None else repeat}


def test_password_screen_cs_password(coach):
    html = coach.get(reverse("coach_password")).content.decode()
    for text in ("Сменить пароль", "Текущий пароль", "Новый пароль", "Повторите новый пароль",
                 "Не меньше 8 символов", "Есть цифра", "Сохранить пароль", "Пароли не совпадают"):
        assert text in html, text
    assert "data-pwd-eye" in html and "data-pwd-form" in html and "csrfmiddlewaretoken" in html


def test_password_change_keeps_session_and_logs_without_secret(coach, coach_user):
    resp = coach.post(reverse("coach_password"), pw())
    assert resp.status_code == 302 and resp.url == reverse("coach_settings_page")
    coach_user.refresh_from_db()
    assert coach_user.check_password("spina-2026")
    assert coach.get(reverse("coach_settings_page")).status_code == 200  # сессия жива
    texts = list(Notification.objects.filter(kind=K.COACH_ACTION).values_list("text", flat=True))
    assert texts == ["сменили пароль"]
    assert all("spina" not in t and "coach-pass" not in t for t in texts)


@pytest.mark.parametrize("data,message", [
    (pw(old="wrong-pass1"), "Неверный текущий пароль"),
    (pw(new="short1"), "Не меньше 8 символов"),
    (pw(new="longpassword"), "Нужна хотя бы одна цифра"),
    (pw(repeat="spina-2025"), "Пароли не совпадают"),
])
def test_password_rules_same_as_client(coach, coach_user, data, message):
    resp = coach.post(reverse("coach_password"), data)
    html = resp.content.decode()
    assert resp.status_code == 400 and message in html
    coach_user.refresh_from_db()
    assert coach_user.check_password("coach-pass")
    assert not Notification.objects.filter(kind=K.COACH_ACTION).exists()
    for secret in (data["old_password"], data["new_password1"], data["new_password2"]):
        assert not re.search(r'value="%s"' % re.escape(secret), html)  # пароли в ответ не возвращаются


def test_password_requires_csrf_and_post(coach_user):
    strict = Client(enforce_csrf_checks=True)
    strict.force_login(coach_user)
    assert strict.post(reverse("coach_password"), pw()).status_code == 403
    coach_user.refresh_from_db()
    assert coach_user.check_password("coach-pass")
    plain = Client()
    plain.force_login(coach_user)
    assert plain.put(reverse("coach_password"), pw()).status_code == 405


def test_client_cannot_change_coach_password(client, client_user):
    client.force_login(client_user)
    resp = client.post(reverse("coach_password"), pw(old="secret-pass"))
    assert resp.status_code == 302 and resp.url == reverse("client_home")
    client_user.refresh_from_db()
    assert client_user.check_password("secret-pass")


# ---------- CSS ----------

def test_t08_css_only_under_shell_coach_and_old_feed_removed():
    from .test_css import CSS

    section = re.sub(r"/\*.*?\*/", "", CSS[CSS.index("/* === T08:"):], flags=re.S)
    selectors = [h.strip() for h in re.findall(r"^([^{}/@][^{}]*)\{", section, re.M) if h.strip()]
    assert selectors and all(sel.strip().startswith(".shell-coach") for part in selectors for sel in part.split(","))
    for gone in (".feed-row", ".coach-notif", ".notif-day", ".coach-settings__", ".coach-password", ".seg-label"):
        assert gone not in CSS, gone
