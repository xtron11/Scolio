"""Таск 04: загрузка ДЗ в локальное хранилище (DEBUG без Диска) и просмотр видео с Range."""
import json
from datetime import date, datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from django.urls import reverse

from core import timeutil
from homework.models import Homework

MON = date(2026, 11, 9)
VIDEO = b"0123456789ABCDEFGHIJ"  # 20 байт «видео»


@pytest.fixture(autouse=True)
def env(settings, tmp_path, monkeypatch):
    settings.DEBUG = True
    settings.MEDIA_ROOT = tmp_path
    monkeypatch.setattr(timeutil, "now_local", lambda: timeutil.local_dt(MON, time(14, 5)))
    return tmp_path


@pytest.fixture
def me(client_user):
    client_user.date_joined = datetime(2026, 10, 1, tzinfo=ZoneInfo("Asia/Almaty"))
    client_user.save()
    return client_user


@pytest.fixture
def logged(client, me):
    client.force_login(me)
    return client


def start(c, size=len(VIDEO), duration=125, mime="video/mp4", filename="IMG_0001.MP4"):
    return c.post(reverse("homework_upload_start"),
                  {"size": size, "mime": mime, "duration": duration, "filename": filename})


def put_chunk(c, url, data, first, total):
    return c.generic("PUT", url, data, content_type="video/mp4",
                     HTTP_CONTENT_RANGE=f"bytes {first}-{first + len(data) - 1}/{total}")


def upload(c, data=VIDEO, duration=125, filename="IMG_0001.MP4"):
    s = start(c, size=len(data), duration=duration, filename=filename).json()
    half = len(data) // 2
    r1 = put_chunk(c, s["upload_url"], data[:half], 0, len(data))
    r2 = put_chunk(c, s["upload_url"], data[half:], half, len(data))
    finish = c.post(reverse("homework_upload_finish"), {"ticket": s["ticket"], "file_id": r2.json()["id"]})
    return s, r1, r2, finish


def test_full_local_upload_saves_file_and_homework(logged, me, env):
    s, r1, r2, finish = upload(logged)
    assert s["method"] == "PUT"
    assert s["upload_url"].startswith("/homework/upload/local/")
    assert r1.status_code == 308
    assert r2.status_code in (200, 201)
    assert finish.status_code == 200 and finish.json()["ok"] is True
    hw = Homework.objects.get(client=me, date=MON)
    assert hw.storage == "local" and hw.duration_sec == 125 and hw.status == "pending"
    path = Path(env) / hw.drive_file_id
    assert path.parts[-3] == "homework" and path.suffix == ".mp4"
    assert path.read_bytes() == VIDEO


def test_server_rejects_long_video_and_huge_file(logged):
    r = start(logged, duration=301)
    assert r.status_code == 400
    assert r.json()["error"] == "Видео длиннее 5 минут — обрежьте его и загрузите снова"
    r = start(logged, size=1024 ** 3 + 1)
    assert r.status_code == 400 and "1 ГБ" in r.json()["error"]
    assert start(logged, duration=300).status_code == 200


def test_finish_rejects_long_duration_even_with_forged_ticket(logged, me):
    s = start(logged).json()
    r = logged.post(reverse("homework_upload_finish"), {"ticket": s["ticket"] + "x", "file_id": "whatever"})
    assert r.status_code == 400
    assert not Homework.objects.filter(client=me).exists()


def test_upload_unavailable_without_drive_and_debug_off(logged, settings):
    settings.DEBUG = False
    r = start(logged)
    assert r.status_code == 503
    assert r.json()["error"] == "Загрузка временно недоступна: инструктор не подключил Google Диск"
    html = logged.get(reverse("client_homework")).content.decode()
    assert "Загрузка временно недоступна: инструктор не подключил Google Диск" in html


def test_local_put_of_other_client_is_refused(logged, make_client, client):
    s = start(logged).json()
    other = make_client(phone="+77015556677")
    from django.test import Client
    c2 = Client()
    c2.force_login(other)
    r = put_chunk(c2, s["upload_url"], VIDEO, 0, len(VIDEO))
    assert r.status_code == 404


def test_replace_pending_video_deletes_old_file(logged, me, env, django_capture_on_commit_callbacks):
    upload(logged)
    old = Path(env) / Homework.objects.get(client=me).drive_file_id
    with django_capture_on_commit_callbacks(execute=True):  # V03: старый файл удаляется после commit
        upload(logged, data=b"new-video-bytes", duration=90)
    hw = Homework.objects.get(client=me)
    assert hw.duration_sec == 90
    assert (Path(env) / hw.drive_file_id).read_bytes() == b"new-video-bytes"
    assert not old.exists()


def test_checked_homework_cannot_be_replaced(logged, me):
    upload(logged)
    Homework.objects.filter(client=me).update(status="checked")
    r = start(logged)
    assert r.status_code == 400
    assert "проверено" in r.json()["error"]


# ---------- просмотр ----------

def test_video_range_returns_206_with_content_range(logged, me, client, coach_user, make_client):
    upload(logged)
    hw = Homework.objects.get(client=me)
    url = reverse("homework_video", args=[hw.pk])

    r = logged.get(url, HTTP_RANGE="bytes=2-5")
    assert r.status_code == 206
    assert r["Content-Range"] == f"bytes 2-5/{len(VIDEO)}"
    assert b"".join(r.streaming_content) == VIDEO[2:6]

    r = logged.get(url, HTTP_RANGE="bytes=15-")
    assert r.status_code == 206 and b"".join(r.streaming_content) == VIDEO[15:]

    r = logged.get(url)
    assert r.status_code == 200 and b"".join(r.streaming_content) == VIDEO
    assert r["Accept-Ranges"] == "bytes" and r["Content-Type"] == "video/mp4"

    r = logged.get(url, HTTP_RANGE="bytes=100-")
    assert r.status_code == 416


def test_video_access_owner_or_coach_only(logged, me, make_client, coach_user):
    from django.test import Client
    upload(logged)
    url = reverse("homework_video", args=[Homework.objects.get(client=me).pk])
    stranger = Client()
    stranger.force_login(make_client(phone="+77015556677"))
    assert stranger.get(url).status_code == 404
    coach = Client()
    coach.force_login(coach_user)
    assert coach.get(url).status_code == 200
    assert Client().get(url).status_code in (302, 404)


# ---------- T01 (R11): докачка после обрыва — запрос «сколько дошло» по протоколу resumable ----------

def status_query(c, url, total):
    return c.generic("PUT", url, b"", content_type="video/mp4", HTTP_CONTENT_RANGE=f"bytes */{total}")


def test_status_query_reports_received_bytes_then_upload_resumes_from_there(logged, me, env):
    s = start(logged).json()
    url, total = s["upload_url"], len(VIDEO)
    r = status_query(logged, url, total)
    assert r.status_code == 308 and "Range" not in r  # ещё ничего не дошло
    put_chunk(logged, url, VIDEO[:7], 0, total)
    r = status_query(logged, url, total)
    assert r.status_code == 308 and r["Range"] == "bytes=0-6"
    r = put_chunk(logged, url, VIDEO[7:], 7, total)  # продолжаем с 8-го байта, не с нуля
    assert r.status_code == 201
    finish = logged.post(reverse("homework_upload_finish"), {"ticket": s["ticket"], "file_id": r.json()["id"]})
    assert finish.status_code == 200
    assert (Path(env) / Homework.objects.get(client=me).drive_file_id).read_bytes() == VIDEO


def test_status_query_after_last_chunk_returns_file_id(logged):
    s = start(logged).json()
    done = put_chunk(logged, s["upload_url"], VIDEO, 0, len(VIDEO))
    r = status_query(logged, s["upload_url"], len(VIDEO))
    assert r.status_code == 201 and r.json()["id"] == done.json()["id"]


def test_status_query_of_expired_session_is_404(logged):
    s = start(logged).json()
    assert status_query(logged, s["upload_url"] + "x", len(VIDEO)).status_code == 404
    assert status_query(logged, s["upload_url"], len(VIDEO) + 1).status_code == 400
