"""Таск 04: DriveStorage с подменённым HTTP-слоем (homework.storage.make_session). Сеть не используется."""
from datetime import date, time

import pytest
from django.core.cache import cache
from django.urls import reverse

from core import timeutil
from homework import crypto, storage
from homework.models import DriveCredential, DriveFolder, Homework

MON = date(2026, 11, 9)
UPLOAD_LOCATION = "https://www.googleapis.com/upload/drive/v3/files?uploadType=resumable&upload_id=XYZ"


class FakeResp:
    def __init__(self, status=200, json=None, headers=None, body=b""):
        self.status_code = status
        self._json = json or {}
        self.headers = headers or {}
        self.body = body
        self.closed = False

    def json(self):
        return self._json

    def iter_content(self, chunk_size=1):
        yield self.body

    def close(self):
        self.closed = True


class FakeSession:
    """Отвечает как Drive v3 на нужные запросы и записывает их."""

    def __init__(self):
        self.calls = []
        self.folders = 0
        self.quota_calls = 0

    def request(self, method, url, **kw):
        self.calls.append((method, url, kw))
        if method == "GET" and url.startswith(storage.DRIVE_FILES) and kw.get("params", {}).get("q"):
            return FakeResp(json={"files": []})
        if method == "POST" and url.startswith(storage.DRIVE_FILES + "?"):
            self.folders += 1
            return FakeResp(json={"id": f"folder{self.folders}"})
        if method == "POST" and url == storage.DRIVE_UPLOAD:
            return FakeResp(headers={"Location": UPLOAD_LOCATION})
        if method == "GET" and url == storage.DRIVE_ABOUT:
            self.quota_calls += 1
            return FakeResp(json={"storageQuota": {"limit": str(15 * 1024 ** 3), "usage": str(int(3.2 * 1024 ** 3))}})
        if method == "GET" and url.endswith("?fields=id,parents"):
            file_id = url.split("/files/")[1].split("?")[0]
            return FakeResp(json={"id": file_id, "parents": ["folder2"]})
        if method == "GET" and url.endswith("?alt=media"):
            return FakeResp(status=206, body=b"2345",
                            headers={"Content-Type": "video/mp4", "Content-Length": "4",
                                     "Content-Range": "bytes 2-5/10"})
        if method == "DELETE":
            return FakeResp(status=204)
        raise AssertionError(f"неожиданный запрос {method} {url}")


@pytest.fixture
def fake(db, monkeypatch, settings):
    settings.CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
    cache.clear()
    session = FakeSession()
    monkeypatch.setattr(storage, "make_session", lambda credential: session)
    monkeypatch.setattr(timeutil, "now_local", lambda: timeutil.local_dt(MON, time(14, 5)))
    DriveCredential.objects.create(refresh_token_encrypted=crypto.encrypt("1//refresh"))
    return session


@pytest.fixture
def logged(client, client_user):
    client.force_login(client_user)
    return client


def test_get_storage_prefers_drive(fake, settings):
    settings.DEBUG = True
    assert isinstance(storage.get_storage(), storage.DriveStorage)


def test_start_upload_creates_folders_once_and_resumable_session(fake, client_user, settings):
    s = storage.get_storage()
    result = s.start_upload(client_user, MON, "IMG_7.MOV", 1000, "video/quicktime")
    assert result == {"upload_url": UPLOAD_LOCATION, "method": "PUT"}

    folder_posts = [c for c in fake.calls if c[0] == "POST" and c[1].startswith(storage.DRIVE_FILES + "?")]
    assert folder_posts[0][2]["json"] == {"name": "Scolio", "mimeType": storage.FOLDER_MIME}
    assert folder_posts[1][2]["json"] == {"name": "Сапарова Айгерим", "mimeType": storage.FOLDER_MIME,
                                          "parents": ["folder1"]}
    upload = [c for c in fake.calls if c[1] == storage.DRIVE_UPLOAD][0][2]
    assert upload["json"] == {"name": "2026-11-09.mov", "parents": ["folder2"], "mimeType": "video/quicktime"}
    assert upload["headers"]["X-Upload-Content-Type"] == "video/quicktime"
    assert upload["headers"]["X-Upload-Content-Length"] == "1000"
    assert upload["headers"]["Origin"] == settings.SITE_URL

    assert DriveCredential.objects.get().root_folder_id == "folder1"
    assert DriveFolder.objects.get(client=client_user).folder_id == "folder2"

    fake.calls.clear()
    storage.get_storage().start_upload(client_user, MON, "a.mp4", 10, "video/mp4")
    assert not [c for c in fake.calls if c[0] == "POST" and c[1] != storage.DRIVE_UPLOAD]  # папки из кэша БД
    # файлы не расшариваются: ни одного запроса к permissions
    assert not [c for c in fake.calls if "permissions" in c[1]]


def test_upload_flow_through_views_with_drive(fake, logged, client_user):
    s = logged.post(reverse("homework_upload_start"),
                    {"size": 1000, "mime": "video/mp4", "duration": 200, "filename": "v.mp4"}).json()
    assert s["upload_url"] == UPLOAD_LOCATION and s["same_origin"] is False
    r = logged.post(reverse("homework_upload_finish"), {"ticket": s["ticket"], "file_id": "1AbCdEfGhIjK"})
    assert r.status_code == 200
    hw = Homework.objects.get(client=client_user)
    assert hw.storage == "drive" and hw.drive_file_id == "1AbCdEfGhIjK" and hw.duration_sec == 200


def test_finish_rejects_file_outside_client_folder(fake, logged, client_user, monkeypatch):
    s = logged.post(reverse("homework_upload_start"),
                    {"size": 1000, "mime": "video/mp4", "duration": 200, "filename": "v.mp4"}).json()
    DriveFolder.objects.filter(client=client_user).update(folder_id="other-folder")
    r = logged.post(reverse("homework_upload_finish"), {"ticket": s["ticket"], "file_id": "1AbCdEfGhIjK"})
    assert r.status_code == 400
    assert not Homework.objects.exists()


def test_open_range_passes_range_header_through(fake, logged, client_user):
    hw = Homework.objects.create(client=client_user, date=MON, drive_file_id="1FileId", duration_sec=10,
                                 storage="drive")
    r = logged.get(reverse("homework_video", args=[hw.pk]), HTTP_RANGE="bytes=2-5")
    assert r.status_code == 206
    assert r["Content-Range"] == "bytes 2-5/10"
    assert b"".join(r.streaming_content) == b"2345"
    method, url, kw = [c for c in fake.calls if c[1].endswith("?alt=media")][0]
    assert url == f"{storage.DRIVE_FILES}/1FileId?alt=media"
    assert kw["headers"] == {"Range": "bytes=2-5"} and kw["stream"] is True


def test_quota_cached_for_ten_minutes(fake):
    status = storage.drive_status()
    assert status["mode"] == "drive"
    assert status["total"] == 15 * 1024 ** 3 and status["used"] == int(3.2 * 1024 ** 3)
    storage.drive_status()
    assert fake.quota_calls == 1
    assert storage.QUOTA_TTL == 600


def test_coach_settings_show_drive_usage(fake, client, coach_user):
    """T03: бокового меню со статусом Диска больше нет — заполненность видна в «Настройках»."""
    client.force_login(coach_user)
    html = client.get(reverse("coach_settings_page")).content.decode()
    assert "Подключён" in html
    assert "Занято 3,2 из 15 ГБ" in html
    assert 'style="width: 21%"' in html


def test_replace_deletes_old_drive_file(fake, client_user, django_capture_on_commit_callbacks):
    from homework import services
    services.save_homework(client_user, MON, "1OldFile", 100, "drive")
    with django_capture_on_commit_callbacks(execute=True):  # V03: старый файл удаляется после commit
        services.save_homework(client_user, MON, "1NewFile", 120, "drive")
    assert ("DELETE", f"{storage.DRIVE_FILES}/1OldFile") in [(c[0], c[1]) for c in fake.calls]
    assert Homework.objects.get().drive_file_id == "1NewFile"


# ---------- F1: один файл — одно ДЗ ----------

def _finish(logged, file_id):
    s = logged.post(reverse("homework_upload_start"),
                    {"size": 1000, "mime": "video/mp4", "duration": 200, "filename": "v.mp4"}).json()
    return logged.post(reverse("homework_upload_finish"), {"ticket": s["ticket"], "file_id": file_id})


def test_finish_rejects_file_already_used_for_other_date(fake, logged, client_user):
    old = Homework.objects.create(client=client_user, date=date(2026, 11, 8), drive_file_id="1AbCdEfGhIjK",
                                  duration_sec=10, storage="drive")
    r = _finish(logged, "1AbCdEfGhIjK")
    assert r.status_code == 400 and r.json()["error"] == storage.UPLOAD_LOST
    assert list(Homework.objects.all()) == [old]
    assert not [c for c in fake.calls if c[0] == "DELETE"]


def test_finish_rejects_file_of_other_client(fake, logged, client_user, make_client):
    other = make_client(phone="+77015556677")
    Homework.objects.create(client=other, date=MON, drive_file_id="1AbCdEfGhIjK", duration_sec=10, storage="drive")
    r = _finish(logged, "1AbCdEfGhIjK")
    assert r.status_code == 400 and r.json()["error"] == storage.UPLOAD_LOST
    assert not Homework.objects.filter(client=client_user).exists()


def test_same_file_for_same_day_is_still_accepted(fake, logged, client_user):
    assert _finish(logged, "1AbCdEfGhIjK").status_code == 200
    assert _finish(logged, "1AbCdEfGhIjK").status_code == 200
    assert Homework.objects.get().drive_file_id == "1AbCdEfGhIjK"
