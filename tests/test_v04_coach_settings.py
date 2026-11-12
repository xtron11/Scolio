"""V04: «Настройки» инструктора — профиль, телефон-логин, фото, пароль, переключатели, утренняя сводка."""
import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image

from accounts.models import CoachSettings, User
from accounts.services import coach_settings
from bot import telegram
from notifications.models import Notification
from notifications.services import notify_coach

HX = {"HTTP_HX_REQUEST": "true"}


@pytest.fixture(autouse=True)
def _media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


@pytest.fixture
def coach(client, coach_user):
    client.force_login(coach_user)
    return client


def _image():
    buf = io.BytesIO()
    Image.new("RGB", (300, 300), (30, 120, 90)).save(buf, format="PNG")
    return SimpleUploadedFile("me.png", buf.getvalue(), content_type="image/png")


def _profile(coach, **data):
    payload = {"last_name": "Иванова", "first_name": "Алия", "phone": "+77019998877", **data}
    return coach.post(reverse("coach_profile_save"), payload)


# ---------- страница ----------

def test_settings_page_has_profile_notifications_drive(coach, coach_user):
    # T08: профиль и пароль — отдельные экраны (test_t08_coach_notif_settings); здесь — подписи с доски CS-settings
    html = coach.get(reverse("coach_settings_page")).content.decode()
    for text in ("Профиль", "Уведомления", "Дублировать в Telegram", "Все уведомления придут и в бот",
                 "Клиент записался", "Сразу, как только кто-то занял окно",
                 "Клиент отменил запись", "Чтобы успеть предложить время другому",
                 "Клиент загрузил ДЗ", "По каждому видео (иначе — только в сводке)",
                 "Утренняя сводка в", "Кто сегодня придёт",
                 ">08:00<", ">09:00<", ">10:00<", ">Выкл.<", "Google Диск", "Сменить пароль", "Выйти из аккаунта"):
        assert text in html, text
    assert f'action="{reverse("coach_notify_settings")}"' in html


# ---------- экран профиля ----------

def test_profile_edit_screen_fields(coach, coach_user):
    html = coach.get(reverse("coach_profile_edit")).content.decode()
    for text in ("Профиль", "Загрузить фото", "Фото видят клиенты в своих настройках", "Фамилия", "Имя",
                 "Телефон", "Сохранить", "Отмена"):
        assert text in html, text
    assert 'value="Иванова"' in html and 'value="Алия"' in html


# ---------- профиль ----------

def test_profile_save_changes_names_and_phone_login(coach, coach_user, client):
    resp = _profile(coach, last_name="Петрова", first_name="Дина", phone="8 701 555 44 33")
    assert resp.status_code == 302 and resp.url == reverse("coach_settings_page")
    coach_user.refresh_from_db()
    assert (coach_user.last_name, coach_user.first_name, coach_user.phone) == ("Петрова", "Дина", "+77015554433")
    # сессия осталась
    assert coach.get(reverse("coach_settings_page")).status_code == 200
    # вход по новому телефону — да, по старому — нет
    client.logout()
    assert not client.login(username="+77019998877", password="coach-pass")
    assert client.login(username="+77015554433", password="coach-pass")


def test_profile_phone_taken(coach, coach_user, make_client):
    make_client(phone="+77011112233")
    resp = _profile(coach, phone="+7 701 111 22 33")
    assert resp.status_code == 400 and "Этот номер уже занят" in resp.content.decode()
    coach_user.refresh_from_db()
    assert coach_user.phone == "+77019998877"


def test_profile_bad_phone_shows_field_error(coach, coach_user):
    resp = _profile(coach, phone="12")
    assert "Введите номер в формате +7 7XX XXX XX XX" in resp.content.decode()
    coach_user.refresh_from_db()
    assert coach_user.phone == "+77019998877"


def test_profile_empty_name_is_error(coach, coach_user):
    resp = _profile(coach, first_name="  ")
    assert resp.status_code == 400 and "kc-field__error" in resp.content.decode()
    coach_user.refresh_from_db()
    assert coach_user.first_name == "Алия"


# ---------- пароль ----------

def test_password_wrong_current_is_field_error(coach, coach_user):
    resp = coach.post(reverse("coach_password"),
                      {"old_password": "nope", "new_password1": "Brand-new-77", "new_password2": "Brand-new-77"})
    assert resp.status_code == 400 and "Неверный текущий пароль" in resp.content.decode()
    coach_user.refresh_from_db()
    assert coach_user.check_password("coach-pass")


def test_password_change_keeps_session(coach, coach_user):
    resp = coach.post(reverse("coach_password"), {"old_password": "coach-pass", "new_password1": "Brand-new-77",
                                                  "new_password2": "Brand-new-77"})
    assert resp.status_code == 302
    coach_user.refresh_from_db()
    assert coach_user.check_password("Brand-new-77")
    assert coach.get(reverse("coach_settings_page")).status_code == 200


# ---------- фото ----------

def test_coach_photo_visible_to_client(coach, coach_user, client_user, client):
    resp = coach.post(reverse("coach_avatar"), {"avatar": _image()})
    assert resp.status_code == 302 and resp.url == reverse("coach_profile_edit")
    coach_user.refresh_from_db()
    assert coach_user.avatar
    client.force_login(client_user)
    html = client.get(reverse("client_settings")).content.decode()
    assert coach_user.avatar.url in html and 'aria-label="Фото инструктора"' in html


def test_coach_photo_delete(coach, coach_user):
    coach.post(reverse("coach_avatar"), {"avatar": _image()})
    resp = coach.post(reverse("coach_avatar_delete"))
    assert resp.status_code == 302
    coach_user.refresh_from_db()
    assert not coach_user.avatar


def test_coach_photo_bad_file(coach, coach_user):
    bad = SimpleUploadedFile("x.png", b"not an image", content_type="image/png")
    resp = coach.post(reverse("coach_avatar"), {"avatar": bad})
    assert resp.status_code == 400 and "Нужна фотография JPG или PNG до 10 МБ" in resp.content.decode()
    assert "По этому номеру вы входите в Scolio" in resp.content.decode()  # ошибка — на экране профиля


# ---------- переключатели и сводка ----------

@pytest.mark.parametrize("field", ["notify_telegram", "notify_client_booked", "notify_client_cancelled",
                                   "notify_hw_uploaded"])
def test_toggle_assigns_visible_value(coach, coach_user, field):
    url = reverse("coach_notify_settings")
    coach.post(url, {"field": field}, **HX)  # нет on — выключен
    coach.post(url, {"field": field}, **HX)  # повтор не переворачивает
    assert getattr(coach_settings(coach_user), field) is False
    resp = coach.post(url, {"field": field, "on": "1"}, **HX)
    assert getattr(coach_settings(coach_user), field) is True
    assert 'name="on"' in resp.content.decode() and "checked" in resp.content.decode()


def test_kind_switch_controls_telegram(coach, coach_user, client_user, monkeypatch):
    sent = []
    monkeypatch.setattr(telegram, "send_message", lambda chat_id, text: sent.append(text) or True)
    cs = coach_settings(coach_user)
    cs.telegram_chat_id = 555
    cs.save()
    coach.post(reverse("coach_notify_settings"), {"field": "notify_client_booked"}, **HX)
    notify_coach(Notification.Kind.CLIENT_BOOKED, client_user, "записалась на 12:00")
    assert sent == []
    coach.post(reverse("coach_notify_settings"), {"field": "notify_client_booked", "on": "1"}, **HX)
    notify_coach(Notification.Kind.CLIENT_BOOKED, client_user, "записалась на 12:00")
    assert len(sent) == 1
    coach.post(reverse("coach_notify_settings"), {"field": "notify_telegram"}, **HX)
    notify_coach(Notification.Kind.CLIENT_BOOKED, client_user, "записалась на 12:00")
    assert len(sent) == 1


@pytest.mark.parametrize("value", ["08:00", "10:00", "off"])
def test_morning_time_saved(coach, coach_user, value):
    resp = coach.post(reverse("coach_notify_settings"), {"morning_summary_at": value}, **HX)
    assert resp.status_code == 200
    assert coach_settings(coach_user).morning_summary_at == value
    assert 'aria-pressed="true"' in resp.content.decode()


def test_morning_time_unknown_rejected(coach, coach_user):
    resp = coach.post(reverse("coach_notify_settings"), {"morning_summary_at": "07:00"}, **HX)
    assert resp.status_code == 400
    assert coach_settings(coach_user).morning_summary_at == "09:00"


# ---------- доступ ----------

@pytest.mark.parametrize("name", ["coach_settings_page", "coach_profile_save", "coach_avatar",
                                  "coach_avatar_delete", "coach_password", "coach_notify_settings"])
def test_client_cannot_open_coach_settings_urls(client, client_user, name):
    client.force_login(client_user)
    url = reverse(name)
    assert url.startswith("/coach/settings/")
    for resp in (client.get(url), client.post(url, {"field": "notify_telegram", "first_name": "X"})):
        assert resp.status_code == 302 and resp.url == reverse("client_home")
    assert not CoachSettings.objects.exists()
    assert User.objects.get(pk=client_user.pk).first_name == "Айгерим"
