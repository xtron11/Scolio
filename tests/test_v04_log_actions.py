"""V04: каждое действие инструктора (клиенты, ДЗ, Диск, Telegram, профиль, настройки) — строка «Вы …» в ленте."""
import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image

from accounts.models import ClientProfile, LessonType, User
from accounts.services import coach_settings
from bot import services as bot_services
from bot.models import TelegramLinkToken
from homework import oauth
from homework.models import DriveCredential, Homework
from notifications.models import Notification

HX = {"HTTP_HX_REQUEST": "true"}


@pytest.fixture(autouse=True)
def _media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


@pytest.fixture
def coach(client, coach_user):
    client.force_login(coach_user)
    return client


def actions(coach_user):
    rows = Notification.objects.filter(user=coach_user, kind=Notification.Kind.COACH_ACTION).order_by("pk")
    for n in rows:
        assert n.actor == "Вы" and n.read_at is not None
    return [n.text for n in rows]


def no_secret(coach_user, *secrets):
    for text in actions(coach_user):
        for s in secrets:
            assert s not in text


# ---------- клиенты ----------

def test_add_client(coach, coach_user):
    coach.post(reverse("coach_client_create"), {"last_name": "Алиева", "first_name": "Мадина",
                                                "phone": "+77015550001", "lesson_type": LessonType.INDIVIDUAL,
                                                "password": "Secret-pass-1"}, **HX)
    assert actions(coach_user) == ["добавили клиента Мадина Алиева (индивидуальные)"]
    no_secret(coach_user, "Secret-pass-1")


def test_add_client_group(coach, coach_user):
    coach.post(reverse("coach_client_create"), {"last_name": "Алиева", "first_name": "Мадина",
                                                "phone": "+77015550001", "lesson_type": LessonType.GROUP,
                                                "password": "Secret-pass-1"}, **HX)
    assert actions(coach_user) == ["добавили клиента Мадина Алиева (группа)"]


def test_add_client_invalid_logs_nothing(coach, coach_user):
    coach.post(reverse("coach_client_create"), {"last_name": "", "first_name": "", "phone": "1",
                                                "lesson_type": LessonType.GROUP, "password": "x"}, **HX)
    assert actions(coach_user) == []


def test_edit_client(coach, coach_user, client_user):
    coach.post(reverse("coach_client_edit", args=[client_user.pk]),
               {"last_name": "Сапарова", "first_name": "Айгерим", "phone": "+77011112233",
                "lesson_type": LessonType.GROUP})
    assert actions(coach_user) == ["изменили данные клиента Айгерим Сапарова",
                                   "перевели клиента Айгерим Сапарова в группу"]


def test_reset_client_password(coach, coach_user, client_user):
    resp = coach.post(reverse("coach_client_reset_password", args=[client_user.pk]), **HX)
    assert actions(coach_user) == ["сбросили пароль клиенту Айгерим Сапарова"]
    password = coach.get(resp["Location"]).context["credentials"].rsplit("Пароль: ", 1)[1]
    no_secret(coach_user, password)


def test_change_lesson_type_in_edit(coach, coach_user, client_user):
    url = reverse("coach_client_edit", args=[client_user.pk])
    data = {"last_name": "Сапарова", "first_name": "Айгерим", "phone": "+77011112233", "new_password": ""}
    coach.post(url, {**data, "lesson_type": LessonType.GROUP})
    coach.post(url, {**data, "lesson_type": LessonType.INDIVIDUAL})
    assert actions(coach_user) == ["изменили данные клиента Айгерим Сапарова",
                                   "перевели клиента Айгерим Сапарова в группу",
                                   "изменили данные клиента Айгерим Сапарова",
                                   "перевели клиента Айгерим Сапарова на индивидуальные"]


def test_new_password_in_edit(coach, coach_user, client_user):
    coach.post(reverse("coach_client_edit", args=[client_user.pk]),
               {"last_name": "Сапарова", "first_name": "Айгерим", "phone": "+77011112233",
                "lesson_type": LessonType.INDIVIDUAL, "new_password": "Secret-pass-2"})
    assert actions(coach_user) == ["изменили данные клиента Айгерим Сапарова",
                                   "сменили пароль клиенту Айгерим Сапарова"]
    no_secret(coach_user, "Secret-pass-2")


# ---------- проверка ДЗ ----------

def test_check_homework_without_and_with_note(coach, coach_user, make_client):
    a = make_client()
    b = make_client(phone="+77010000002", first_name="Дана", last_name="Касымова")
    hw1 = Homework.objects.create(client=a, date="2026-11-08", drive_file_id="f1")
    hw2 = Homework.objects.create(client=b, date="2026-11-08", drive_file_id="f2")
    coach.post(reverse("coach_review_check"), {"hw": hw1.pk, "note": "  "}, **HX)
    coach.post(reverse("coach_review_check"), {"hw": hw2.pk, "note": "Следи за дыханием"}, **HX)
    coach.post(reverse("coach_review_check"), {"hw": hw2.pk, "note": "ещё раз"}, **HX)  # уже проверено: правка заметки
    coach.post(reverse("coach_review_check"), {"hw": hw2.pk, "note": "ещё раз"}, **HX)  # та же заметка — не пишем
    assert actions(coach_user) == ["проверили ДЗ клиента Айгерим Сапарова",
                                   "проверили ДЗ клиента Дана Касымова и оставили заметку",
                                   "поправили заметку к ДЗ клиента Дана Касымова"]


def test_check_deleted_homework_logs_nothing(coach, coach_user):
    coach.post(reverse("coach_review_check"), {"hw": 9999}, **HX)
    assert actions(coach_user) == []


def test_review_check_updates_menu_badge(coach, make_client):
    a = make_client()
    hw = Homework.objects.create(client=a, date="2026-11-08", drive_file_id="f1")
    Homework.objects.create(client=a, date="2026-11-07", drive_file_id="f2")
    r = coach.post(reverse("coach_review_check"), {"hw": hw.pk})
    html = coach.get(r.url).content.decode()
    i = html.index('id="review-badge"')
    assert 'aria-label="Проверка ДЗ, 1 видео"' in html[i:i + 300] and 'aria-current="page"' in html[i:i + 300]
    assert ">1</span>" in html[i:i + 900]


# ---------- Диск ----------

def test_drive_connect_and_disconnect(coach, coach_user, settings, monkeypatch):
    settings.GOOGLE_CLIENT_ID = "id"
    settings.GOOGLE_CLIENT_SECRET = "secret"
    monkeypatch.setattr(oauth, "exchange_code", lambda code: "1//refresh-token-value")
    coach.get(reverse("drive_connect"))
    coach.get(reverse("drive_callback"), {"code": "4/abc", "state": coach.session["drive_oauth_state"]})
    assert DriveCredential.objects.exists()
    coach.post(reverse("drive_disconnect"))
    assert actions(coach_user) == ["подключили Google Диск", "отключили Google Диск"]
    no_secret(coach_user, "refresh-token-value", "4/abc")


def test_drive_callback_error_logs_nothing(coach, coach_user, settings):
    settings.GOOGLE_CLIENT_ID = "id"
    settings.GOOGLE_CLIENT_SECRET = "secret"
    coach.get(reverse("drive_connect"))
    coach.get(reverse("drive_callback"), {"error": "access_denied", "state": coach.session["drive_oauth_state"]})
    assert actions(coach_user) == []


# ---------- Telegram ----------

def test_telegram_link_and_unlink(coach, coach_user, settings):
    settings.TELEGRAM_BOT_TOKEN = "test-token"
    settings.TELEGRAM_BOT_USERNAME = "scolio_test_bot"
    bot_services.create_link(coach_user)
    token = TelegramLinkToken.objects.get(user=coach_user).token
    bot_services.consume_start(token, 4242)
    coach.post(reverse("telegram_unlink"))
    assert actions(coach_user) == ["подключили Telegram", "отключили Telegram"]
    no_secret(coach_user, token, "4242")


# ---------- профиль и настройки ----------

def test_profile_photo_password(coach, coach_user):
    coach.post(reverse("coach_profile_save"),
               {"last_name": "Иванова", "first_name": "Алия", "phone": "+77019998877"})
    buf = io.BytesIO()
    Image.new("RGB", (200, 200), (1, 2, 3)).save(buf, format="PNG")
    coach.post(reverse("coach_avatar"), {"avatar": SimpleUploadedFile("a.png", buf.getvalue(), "image/png")})
    coach.post(reverse("coach_avatar_delete"))
    coach.post(reverse("coach_password"), {"old_password": "coach-pass", "new_password1": "Brand-new-77",
                                           "new_password2": "Brand-new-77"})
    coach.post(reverse("coach_password"), {"old_password": "wrong", "new_password1": "Other-new-88",
                                           "new_password2": "Other-new-88"})
    assert actions(coach_user) == ["обновили профиль", "обновили фото", "удалили фото", "сменили пароль"]
    no_secret(coach_user, "coach-pass", "Brand-new-77", "Other-new-88", "wrong")


def test_profile_error_logs_nothing(coach, coach_user, make_client):
    make_client(phone="+77011112233")
    coach.post(reverse("coach_profile_save"),
               {"last_name": "Иванова", "first_name": "Алия", "phone": "+77011112233"})
    assert actions(coach_user) == []


def test_toggles_and_morning(coach, coach_user):
    url = reverse("coach_notify_settings")
    coach.post(url, {"field": "notify_client_booked"}, **HX)
    coach.post(url, {"field": "notify_client_booked"}, **HX)  # значение то же — не пишем
    coach.post(url, {"field": "notify_client_booked", "on": "1"}, **HX)
    coach.post(url, {"field": "notify_telegram"}, **HX)
    coach.post(url, {"morning_summary_at": "08:00"}, **HX)
    coach.post(url, {"morning_summary_at": "off"}, **HX)
    assert actions(coach_user) == [
        "выключили «Клиент записался»", "включили «Клиент записался»", "выключили «Дублировать в Telegram»",
        "утренняя сводка — в 08:00", "утренняя сводка — выключена",
    ]
    assert coach_settings(coach_user).morning_summary_at == "off"


# ---------- Telegram инструктора: привязка в CoachSettings ----------

def test_coach_telegram_link_writes_coach_settings(coach, coach_user, settings):
    settings.TELEGRAM_BOT_TOKEN = "test-token"
    settings.TELEGRAM_BOT_USERNAME = "scolio_test_bot"
    resp = coach.post(reverse("telegram_link"))
    assert resp.status_code == 302 and resp.url.startswith("https://t.me/scolio_test_bot?start=")
    token = TelegramLinkToken.objects.get(user=coach_user).token
    assert bot_services.consume_start(token, 4242) == bot_services.LINKED_TEXT
    assert coach_settings(coach_user).telegram_chat_id == 4242
    assert not ClientProfile.objects.filter(user=coach_user).exists()
    resp = coach.post(reverse("telegram_unlink"))
    assert resp.status_code == 302 and resp.url == reverse("coach_settings_page")
    assert coach_settings(coach_user).telegram_chat_id is None
    assert not ClientProfile.objects.filter(user=coach_user).exists()
    assert User.objects.filter(pk=coach_user.pk, role=User.Role.COACH).exists()


def test_coach_settings_shows_telegram_state(coach, coach_user, settings):
    settings.TELEGRAM_BOT_TOKEN = "test-token"
    settings.TELEGRAM_BOT_USERNAME = "scolio_test_bot"
    html = coach.get(reverse("coach_settings_page")).content.decode()
    assert ">Подключить<" in html
    cs = coach_settings(coach_user)
    cs.telegram_chat_id = 1
    cs.save()
    html = coach.get(reverse("coach_settings_page")).content.decode()
    assert ">Отключить<" in html and "Telegram подключён" in html
