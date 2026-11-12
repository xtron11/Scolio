"""C04: «Настройки» клиентки по макету v3, своё время напоминания, смена пароля, выход."""
import re
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from django.urls import reverse

from accounts.forms import ClientPasswordForm
from accounts.models import ClientProfile, User
from tests.test_f1_repair import telegram_buttons

NEW = "spina-2026"


@pytest.fixture
def logged(client, client_user):
    client.force_login(client_user)
    return client


def page(client, name="client_settings"):
    return client.get(reverse(name)).content.decode()


def form(user, old="secret-pass", new1=NEW, new2=None):
    return ClientPasswordForm(user, {"old_password": old, "new_password1": new1,
                                     "new_password2": new1 if new2 is None else new2})


# ---------- ClientPasswordForm ----------

@pytest.mark.parametrize("new1, field, text", [
    ("spina-1", "new_password1", "Не меньше 8 символов"),
    ("spina-dvadcat", "new_password1", "Нужна хотя бы одна цифра"),
])
def test_form_rules(client_user, new1, field, text):
    f = form(client_user, new1=new1)
    assert not f.is_valid()
    assert text in f.errors[field]


def test_form_short_without_digit_reports_both(client_user):
    f = form(client_user, new1="abc")
    assert not f.is_valid()
    assert f.errors["new_password1"] == ["Не меньше 8 символов", "Нужна хотя бы одна цифра"]


def test_form_mismatch_and_wrong_current(client_user):
    f = form(client_user, new2="spina-2027")
    assert not f.is_valid() and f.errors["new_password2"] == ["Пароли не совпадают"]
    f = form(client_user, old="wrong-pass")
    assert not f.is_valid() and f.errors["old_password"] == ["Неверный текущий пароль"]


def test_form_accepts_8_chars_with_digit(client_user):
    assert form(client_user, new1="abcdefg1").is_valid()


# ---------- страница «Сменить пароль» ----------

def test_password_page_texts(logged, coach_user):
    html = page(logged, "client_password")
    assert re.search(rf'href="{reverse("client_settings")}"[^>]*aria-label="Назад в настройки"', html)
    assert ">Сменить пароль</h1>" in html
    for text in ("Текущий пароль", "Новый пароль", "Повторите новый пароль", "Не меньше 8 символов",
                 "Есть цифра", "Сохранить пароль"):
        assert text in html, text
    assert 'aria-label="Показать пароль"' in html and "data-pwd-eye" in html
    assert 'data-pwd-rule="length"' in html and 'data-pwd-rule="digit"' in html
    assert "Пароли не совпадают" in html and "data-pwd-mismatch" in html  # живая ошибка, скрыта до ввода
    assert "Забыли текущий пароль? Напишите Алие — она сбросит его и пришлёт новый." in html
    assert re.search(rf'<form[^>]*method="post"[^>]*action="{reverse("client_password")}"', html)
    assert "csrfmiddlewaretoken" in html
    assert "js/accounts.js" in html


def test_password_hint_male_coach(logged, db):
    User.objects.create_user("+77015550000", "x-pass-1", first_name="Иван", last_name="Петров",
                             role=User.Role.COACH)
    html = page(logged, "client_password")
    assert "Напишите Ивану — он сбросит его и пришлёт новый." in html


def test_password_change_success_keeps_session(logged, client_user):
    resp = logged.post(reverse("client_password"), {
        "old_password": "secret-pass", "new_password1": NEW, "new_password2": NEW})
    assert resp.status_code == 302 and resp.url == reverse("client_settings")
    client_user.refresh_from_db()
    assert client_user.check_password(NEW)
    html = page(logged)  # сессия жива, тост из messages
    assert 'data-message="Пароль изменён"' in html
    assert NEW not in html


def test_password_change_errors_not_echo_passwords(logged, client_user):
    resp = logged.post(reverse("client_password"), {
        "old_password": "wrong-pass-9", "new_password1": "abc", "new_password2": "abd"})
    assert resp.status_code == 400
    html = resp.content.decode()
    assert "Неверный текущий пароль" in html and "Не меньше 8 символов" in html
    for secret in ("wrong-pass-9", 'value="abc"', 'value="abd"'):
        assert secret not in html
    client_user.refresh_from_db()
    assert client_user.check_password("secret-pass")


def test_password_page_only_for_client(client, coach_user, db):
    url = reverse("client_password")
    assert client.get(url).status_code == 302 and "login" in client.get(url).url
    client.force_login(coach_user)
    assert client.get(url).url == reverse("coach_today")


# ---------- «Настройки» ----------

def test_settings_by_mockup(logged, client_user, coach_user):
    client_user.date_joined = datetime(2026, 9, 2, 10, 0, tzinfo=ZoneInfo("Asia/Almaty"))
    client_user.save()
    html = page(logged)
    assert 'aria-label="Назад"' not in html  # старая шапка «‹ Назад» убрана
    assert html.count(">Настройки</h1>") == 1
    assert 'aria-label="Сменить фото"' in html and ">АС<" in html
    for text in ("Айгерим Сапарова", "+7 701 111 22 33", "В Scolio с 2 сентября", ">Уведомления</h2>",
                 "Дублировать в Telegram", "Не подключён", "Напоминать о тренировке накануне",
                 "Сообщать о новых окнах", "Напоминать о домашке", "Сменить пароль", "Написать инструктору",
                 "Алия, WhatsApp", "Выйти из аккаунта"):
        assert text in html, text
    order = [html.index(t) for t in ("Дублировать в Telegram", "Напоминать о тренировке накануне",
                                     "Сообщать о новых окнах", "Напоминать о домашке", "Сменить пароль",
                                     "Написать инструктору", "Выйти из аккаунта")]
    assert order == sorted(order)
    assert re.search(rf'href="{reverse("client_password")}"[^>]*>\s*Сменить пароль', html)
    assert re.search(r'href="https://wa\.me/77019998877"[^>]*target="_blank"[^>]*rel="noopener"', html)
    assert re.search(r'data-sheet-open="logout-sheet"[^>]*>\s*Выйти из аккаунта', html)


def test_remind_row_order_with_custom(logged):
    html = page(logged)
    times = html[html.index('id="remind-times"'):]
    times = times[:times.index("</form>")]
    labels = re.findall(r">\s*(19:00|20:00|21:00|Своё|Выкл\.)\s*<", times)
    assert labels == ["19:00", "20:00", "21:00", "Своё", "Выкл."]
    assert re.search(r'data-clock-open[^>]*>\s*Своё', times) or re.search(r'<button[^>]*data-clock-open', times)


def test_custom_reply_keeps_custom_button(logged):
    resp = logged.post(reverse("client_notify_settings"), {"remind_custom": "17:00"}, HTTP_HX_REQUEST="true")
    html = resp.content.decode()
    assert "data-clock-open" in html and "Своё" in html


def test_clock_dialog_client_texts(logged):
    html = page(logged)
    dialog = html[html.index('id="clock-dialog"'):]
    assert re.search(r'clock__title">\s*Напоминать о домашке в', dialog)
    assert 'aria-label="Ввести время с клавиатуры"' in dialog
    assert re.search(r'type="submit"[^>]*>\s*Сохранить\s*<', dialog) and ">Отмена<" in dialog
    assert 'name="remind_custom"' in dialog and 'hx-target="#remind-times"' in dialog


def test_clock_dialog_coach_same_as_client(client, coach_user):
    # T08: «Своё» у инструктора — тот же циферблат, что у клиентки (CS-settings, «Своё» с циферблатом)
    client.force_login(coach_user)
    html = page(client, "coach_settings_page")
    dialog = html[html.index('id="clock-dialog"'):]
    assert re.search(r'clock__title">\s*Утренняя сводка в', dialog)
    assert 'aria-label="Ввести время с клавиатуры"' in dialog and re.search(r'type="submit"[^>]*>\s*Сохранить\s*<', dialog)


def test_telegram_row_states(logged, client_user, settings):
    settings.TELEGRAM_BOT_TOKEN, settings.TELEGRAM_BOT_USERNAME = "t", "scolio_test_bot"
    html = page(logged)
    assert re.search(rf'action="{reverse("telegram_link")}"[\s\S]*?>\s*Подключить\s*<', html)
    ClientProfile.objects.filter(user=client_user).update(telegram_chat_id=7)
    html = page(logged)
    assert "Подключён" in html and "Не подключён" not in html
    assert re.search(rf'action="{reverse("telegram_unlink")}"[\s\S]*?>\s*Отключить\s*<', html)
    assert 'value="notify_telegram"' in html  # переключатель дубля — только при подключённом боте
    for b in telegram_buttons(html, "Отключить"):  # кнопка — своя форма, не внутри формы переключателя
        assert b["forms"] == [reverse("telegram_unlink")] and not b["formaction"]
    ClientProfile.objects.filter(user=client_user).update(telegram_chat_id=None)
    for b in telegram_buttons(page(logged), "Подключить"):
        assert b["forms"] == [reverse("telegram_link")] and not b["formaction"]


def test_toggle_reply_keeps_new_titles(logged):
    resp = logged.post(reverse("client_notify_settings"), {"field": "notify_new_slots", "on": "1"},
                       HTTP_HX_REQUEST="true")
    assert "Сообщать о новых окнах" in resp.content.decode()


def test_logout_sheet(logged):
    html = page(logged)
    sheet = html[html.index('id="logout-sheet"'):]
    assert "Выйти из аккаунта?" in sheet
    assert ("Записи, домашки и прогресс сохранятся. Чтобы вернуться, войдите по номеру +7 701 111 22 33 "
            "и паролю.") in sheet
    assert re.search(rf'<form method="post" action="{reverse("logout")}">[\s\S]*?csrfmiddlewaretoken'
                     r'[\s\S]*?type="submit"[^>]*>\s*Выйти\s*<', sheet)
    assert re.search(r'data-sheet-close[^>]*>\s*Остаться\s*<', sheet)


def test_c04_css_only_under_client():
    from pathlib import Path
    from django.conf import settings
    css = (Path(settings.BASE_DIR) / "static" / "css" / "app.css").read_text(encoding="utf-8")
    section = css[css.index("/* === C04:"):]
    nxt = section.find("/* ===", 10)
    section = re.sub(r"/\*.*?\*/", "", section[:nxt] if nxt > 0 else section, flags=re.S)
    selectors = [s.strip() for block in re.findall(r"([^{}]+)\{", section) for s in block.split(",")]
    assert selectors and all(s.startswith(".shell-client") for s in selectors), selectors
