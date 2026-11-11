import pytest
from django.urls import NoReverseMatch, reverse


@pytest.mark.parametrize("typed", ["8 701 111 22 33", "+7(701)111-22-33", "77011112233"])
def test_client_logs_in_with_any_phone_format(client, client_user, typed):
    resp = client.post(reverse("login"), {"phone": typed, "password": "secret-pass"})
    assert resp.status_code == 302
    assert resp.url == reverse("client_home")


def test_coach_logs_in_to_today(client, coach_user):
    resp = client.post(reverse("login"), {"phone": "8 701 999 88 77", "password": "coach-pass"})
    assert resp.status_code == 302
    assert resp.url == reverse("coach_today")


def test_wrong_password_message_and_phone_kept(client, client_user):
    resp = client.post(reverse("login"), {"phone": "8 701 111 22 33", "password": "wrong"})
    assert resp.status_code == 200
    html = resp.content.decode()
    assert "Неверный телефон или пароль" in html
    assert 'value="8 701 111 22 33"' in html
    assert "_auth_user_id" not in client.session


def test_bad_phone_format_message(client, db):
    resp = client.post(reverse("login"), {"phone": "abc", "password": "x"})
    assert "Введите номер в формате +7 7XX XXX XX XX" in resp.content.decode()


def test_home_redirects_by_role(client, client_user, coach_user):
    assert client.get(reverse("home")).url.startswith(reverse("login"))
    client.force_login(client_user)
    assert client.get(reverse("home")).url == reverse("client_home")
    client.force_login(coach_user)
    assert client.get(reverse("home")).url == reverse("coach_today")


def test_logout_is_post_only(client, client_user):
    client.force_login(client_user)
    assert client.get(reverse("logout")).status_code == 405
    assert "_auth_user_id" in client.session
    resp = client.post(reverse("logout"))
    assert resp.status_code == 302 and resp.url == reverse("login")
    assert "_auth_user_id" not in client.session


CLIENT_PAGES = ["client_home", "client_booking", "client_homework", "client_notifications", "client_progress", "client_settings"]
COACH_PAGES = ["coach_today", "coach_create_slots", "coach_review", "coach_clients"]


@pytest.mark.parametrize("name", CLIENT_PAGES + COACH_PAGES)
def test_anonymous_goes_to_login(client, db, name):
    resp = client.get(reverse(name))
    assert resp.status_code == 302
    assert resp.url.startswith(reverse("login"))


@pytest.mark.parametrize("name", COACH_PAGES)
def test_client_cannot_open_coach_pages(client, client_user, name):
    client.force_login(client_user)
    resp = client.get(reverse(name))
    assert resp.status_code == 302
    assert resp.url == reverse("client_home")


@pytest.mark.parametrize("name", CLIENT_PAGES)
def test_coach_cannot_open_client_pages(client, coach_user, name):
    client.force_login(coach_user)
    resp = client.get(reverse(name))
    assert resp.status_code == 302
    assert resp.url == reverse("coach_today")


def test_each_role_opens_own_pages(client, client_user, coach_user):
    client.force_login(client_user)
    for name in CLIENT_PAGES:
        assert client.get(reverse(name)).status_code == 200, name
    client.force_login(coach_user)
    for name in COACH_PAGES:
        assert client.get(reverse(name)).status_code == 200, name


def test_no_registration(client, db):
    for name in ("register", "signup"):
        with pytest.raises(NoReverseMatch):
            reverse(name)
    assert client.get("/register/").status_code == 404
    assert client.get("/signup/").status_code == 404


def test_admin_closed_for_clients(client, client_user):
    client.force_login(client_user)
    resp = client.get("/admin/")
    assert resp.status_code == 302 and "login" in resp.url


def test_login_returns_to_next(client, client_user):
    resp = client.post(reverse("login") + "?next=/homework/", {"phone": "87011112233", "password": "secret-pass"})
    assert resp.url == "/homework/"
    client.logout()
    resp = client.post(reverse("login") + "?next=https://evil.example/", {"phone": "87011112233", "password": "secret-pass"})
    assert resp.url == reverse("client_home")
