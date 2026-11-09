"""Таск 04: подключение Google Диска (OAuth) — сеть подменена."""
from urllib.parse import parse_qs, urlparse

import pytest
from django.contrib.messages import get_messages
from django.urls import reverse

from homework import crypto, oauth
from homework.models import DriveCredential, DriveFolder

REFRESH = "1//0e-refresh-token-from-google"


@pytest.fixture
def coach(client, coach_user):
    client.force_login(coach_user)
    return client


@pytest.fixture
def configured(settings):
    settings.GOOGLE_CLIENT_ID = "test-client-id.apps.googleusercontent.com"
    settings.GOOGLE_CLIENT_SECRET = "test-client-secret"
    settings.SITE_URL = "http://localhost:8000"


class FakeTokenResp:
    def __init__(self, status=200, data=None):
        self.status_code = status
        self._data = data or {}

    def json(self):
        return self._data


def msgs(resp):
    return [str(m) for m in get_messages(resp.wsgi_request)]


def test_connect_without_client_id_shows_message(coach, settings):
    settings.GOOGLE_CLIENT_ID = ""
    settings.DEBUG = True
    r = coach.get(reverse("drive_connect"))
    assert r.status_code == 302 and "google.com" not in r.url
    assert msgs(r) == ["Диск не настроен: заполните GOOGLE_CLIENT_ID и GOOGLE_CLIENT_SECRET в .env"]
    html = coach.get(reverse("coach_review")).content.decode()
    assert "Диск не настроен: заполните GOOGLE_CLIENT_ID и GOOGLE_CLIENT_SECRET в .env" in html


def test_connect_redirects_to_google_consent(coach, configured):
    r = coach.get(reverse("drive_connect"))
    url = urlparse(r.url)
    q = parse_qs(url.query)
    assert url.netloc == "accounts.google.com"
    assert q["scope"] == ["https://www.googleapis.com/auth/drive.file"]
    assert q["access_type"] == ["offline"] and q["prompt"] == ["consent"]
    assert q["redirect_uri"] == ["http://localhost:8000/drive/callback/"]
    assert q["state"] == [coach.session["drive_oauth_state"]]


def test_callback_stores_token_encrypted(coach, configured, monkeypatch):
    sent = {}

    def fake_post(url, data=None, timeout=None):
        sent.update(data)
        return FakeTokenResp(data={"refresh_token": REFRESH, "access_token": "a",
                                   "scope": "https://www.googleapis.com/auth/drive.file"})

    monkeypatch.setattr(oauth.requests, "post", fake_post)
    coach.get(reverse("drive_connect"))
    state = coach.session["drive_oauth_state"]
    r = coach.get(reverse("drive_callback"), {"code": "4/abc", "state": state})
    assert r.status_code == 302
    assert sent["code"] == "4/abc" and sent["grant_type"] == "authorization_code"
    cred = DriveCredential.objects.get()
    assert REFRESH not in cred.refresh_token_encrypted
    assert crypto.decrypt(cred.refresh_token_encrypted) == REFRESH
    assert "Google Диск подключён" in msgs(r)


def test_callback_access_denied_is_not_500(coach, configured):
    coach.get(reverse("drive_connect"))
    r = coach.get(reverse("drive_callback"), {"error": "access_denied", "state": coach.session["drive_oauth_state"]})
    assert r.status_code == 302
    assert msgs(r) == ["Google Диск не подключён: доступ не разрешён"]
    assert not DriveCredential.objects.exists()


def test_callback_with_wrong_state_or_failed_exchange(coach, configured, monkeypatch):
    coach.get(reverse("drive_connect"))
    r = coach.get(reverse("drive_callback"), {"code": "x", "state": "forged"})
    assert r.status_code == 302 and not DriveCredential.objects.exists()

    monkeypatch.setattr(oauth.requests, "post", lambda *a, **k: FakeTokenResp(status=400))
    coach.get(reverse("drive_connect"))
    r = coach.get(reverse("drive_callback"), {"code": "x", "state": coach.session["drive_oauth_state"]})
    assert r.status_code == 302 and not DriveCredential.objects.exists()
    assert msgs(r)


def test_disconnect_removes_token(coach, client_user):
    DriveCredential.objects.create(refresh_token_encrypted=crypto.encrypt(REFRESH), root_folder_id="f1")
    DriveFolder.objects.create(client=client_user, folder_id="f2")
    assert coach.get(reverse("drive_disconnect")).status_code == 405
    r = coach.post(reverse("drive_disconnect"))
    assert r.status_code == 302
    assert not DriveCredential.objects.exists() and not DriveFolder.objects.exists()


def test_client_cannot_connect(client, client_user, configured):
    client.force_login(client_user)
    r = client.get(reverse("drive_connect"))
    assert r.status_code == 302 and "google.com" not in r.url


# ---------- F1: возврат только на свой хост ----------

EVIL = "http://localhost:8000.evil.com/coach/review/"


def test_callback_does_not_return_to_foreign_host(coach, configured):
    coach.get(reverse("drive_connect"), HTTP_REFERER=EVIL)
    r = coach.get(reverse("drive_callback"), {"error": "access_denied", "state": coach.session["drive_oauth_state"]})
    assert r.url == reverse("coach_today")


def test_callback_returns_to_own_page(coach, configured):
    coach.get(reverse("drive_connect"), HTTP_REFERER="http://testserver/coach/review/")
    r = coach.get(reverse("drive_callback"), {"error": "access_denied", "state": coach.session["drive_oauth_state"]})
    assert r.url == "http://testserver/coach/review/"


def test_connect_not_configured_does_not_return_to_foreign_host(coach, settings):
    settings.GOOGLE_CLIENT_ID = ""
    r = coach.get(reverse("drive_connect"), HTTP_REFERER=EVIL)
    assert r.url == reverse("coach_today")


def test_disconnect_does_not_return_to_foreign_host(coach):
    r = coach.post(reverse("drive_disconnect"), HTTP_REFERER=EVIL)
    assert r.url == reverse("coach_today")
    r = coach.post(reverse("drive_disconnect"), HTTP_REFERER="/coach/review/")
    assert r.url == "/coach/review/"
