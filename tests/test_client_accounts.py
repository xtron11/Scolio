"""Таск 02: создание клиента инструктором, текст доступа, wa-ссылка, правка, сброс пароля."""
from urllib.parse import parse_qs, urlparse

import pytest
from django.urls import reverse

from accounts import services
from accounts.models import ClientProfile, LessonType, User

AMBIGUOUS = set("0Ol1")


def test_generate_password_is_8_chars_without_lookalikes():
    seen = set()
    for _ in range(200):
        pwd = services.generate_password()
        assert len(pwd) == 8
        assert not (set(pwd) & AMBIGUOUS)
        seen.add(pwd)
    assert len(seen) > 190  # действительно случайный


@pytest.mark.django_db
def test_create_client_makes_user_with_profile():
    user = services.create_client("Дана", "Касымова", "8 705 456 88 13", LessonType.GROUP, "abcd2345")
    user.refresh_from_db()
    assert user.phone == "+77054568813"
    assert user.role == User.Role.CLIENT
    assert user.check_password("abcd2345")
    assert ClientProfile.objects.get(user=user).lesson_type == LessonType.GROUP


def test_credentials_text_and_whatsapp_link(settings):
    settings.SITE_URL = "https://scolio.example"
    user = User(first_name="Дана", last_name="Касымова", phone="+77054568813")
    text = services.credentials_text(user, "abcd2345")
    assert text == ("Здравствуйте, Дана! Вы добавлены в Scolio — здесь запись на тренировки и домашки.\n"
                    "Сайт: https://scolio.example\nЛогин: +7 705 456 88 13\nПароль: abcd2345")
    link = services.whatsapp_link(user.phone, text)
    parsed = urlparse(link)
    assert (parsed.scheme, parsed.netloc, parsed.path) == ("https", "wa.me", "/77054568813")
    assert parse_qs(parsed.query)["text"] == [text]
    assert " " not in link


@pytest.mark.django_db
def test_get_coach_returns_first_active_coach(coach_user, client_user):
    assert services.get_coach() == coach_user


# ---------- экран инструктора ----------

def _form(**over):
    data = {"last_name": "Касымова", "first_name": "Дана", "phone": "+7 705 456 88 13",
            "lesson_type": "group", "password": "abcd2345"}
    data.update(over)
    return data


def test_coach_creates_client_and_gets_wa_text(client, coach_user):
    client.force_login(coach_user)
    resp = client.post(reverse("coach_client_create"), _form())
    assert resp.status_code == 302
    html = client.get(resp["Location"]).content.decode()
    user = User.objects.get(phone="+77054568813")
    assert user.profile.lesson_type == "group" and user.check_password("abcd2345")
    assert "Дана добавлена" in html
    assert "https://wa.me/77054568813?text=" in html
    assert "Скопировать текст" in html and "abcd2345" in html


def test_taken_phone_error_at_field_and_input_kept(client, coach_user, client_user):
    client.force_login(coach_user)
    resp = client.post(reverse("coach_client_create"), _form(phone="8 701 111 22 33", first_name="Ольга"))
    html = resp.content.decode()
    assert "Этот телефон уже занят" in html
    assert 'value="Ольга"' in html and 'value="8 701 111 22 33"' in html
    assert User.objects.filter(role=User.Role.CLIENT).count() == 1


def test_client_cannot_create_clients(client, client_user):
    client.force_login(client_user)
    resp = client.post(reverse("coach_client_create"), _form())
    assert resp.status_code == 302
    assert not User.objects.filter(phone="+77054568813").exists()


def test_coach_clients_lists_clients_with_add_button(client, coach_user, client_user):
    client.force_login(coach_user)
    html = client.get(reverse("coach_clients")).content.decode()
    assert 'aria-label="Добавить клиента"' in html and reverse("coach_client_create") in html
    assert "Айгерим Сапарова" in html
    assert reverse("coach_client_card", args=[client_user.pk]) in html


def test_coach_edits_client(client, coach_user, client_user):
    client.force_login(coach_user)
    resp = client.post(reverse("coach_client_edit", args=[client_user.pk]),
                       {"last_name": "Бекова", "first_name": "Асель", "phone": "8 701 778 67 22", "lesson_type": "group"})
    assert resp.status_code == 302
    client_user.refresh_from_db()
    assert (client_user.last_name, client_user.first_name, client_user.phone) == ("Бекова", "Асель", "+77017786722")
    assert client_user.profile.lesson_type == "group"
    assert client_user.check_password("secret-pass")  # пароль не трогается


def test_edit_to_taken_phone_rejected(client, coach_user, client_user, make_client):
    other = make_client(phone="+77020000000")
    client.force_login(coach_user)
    resp = client.post(reverse("coach_client_edit", args=[other.pk]),
                       {"last_name": "X", "first_name": "Y", "phone": "+77011112233", "lesson_type": "group"})
    assert resp.status_code == 200
    assert "Этот телефон уже занят" in resp.content.decode()
    other.refresh_from_db()
    assert other.phone == "+77020000000"


def test_coach_cannot_edit_coach(client, coach_user):
    client.force_login(coach_user)
    assert client.get(reverse("coach_client_edit", args=[coach_user.pk])).status_code == 404


def test_reset_password_gives_new_password_and_wa_text(client, coach_user, client_user):
    client.force_login(coach_user)
    resp = client.post(reverse("coach_client_reset_password", args=[client_user.pk]))
    assert resp.status_code == 302
    page = client.get(resp["Location"])
    html = page.content.decode()
    client_user.refresh_from_db()
    assert not client_user.check_password("secret-pass")
    new = page.context["credentials"].rsplit("Пароль: ", 1)[1]
    assert len(new) == 8 and client_user.check_password(new)
    assert "https://wa.me/77011112233?text=" in html and new in html


def test_reset_password_is_post_only(client, coach_user, client_user):
    client.force_login(coach_user)
    assert client.get(reverse("coach_client_reset_password", args=[client_user.pk])).status_code == 405
