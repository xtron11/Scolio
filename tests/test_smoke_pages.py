"""C05 (R15): каждая страница обеих ролей открывается своей роли, аноним уходит на вход, чужая роль — на свою
главную, HTMX-фрагменты отдаются. Данные настоящие: окна, записи, ДЗ, уведомления. Без сети."""
from datetime import date, datetime, time
from pathlib import Path
from urllib.parse import quote
from zoneinfo import ZoneInfo

import pytest
from django.urls import reverse

from accounts.models import LessonType
from bot import telegram
from core import timeutil
from homework.models import Homework
from notifications import services as notif
from notifications.models import Notification
from schedule import services as booking_rules
from schedule.models import Booking, Slot

TZ = ZoneInfo("Asia/Almaty")
MON, TUE, THU, FRI = date(2026, 11, 9), date(2026, 11, 10), date(2026, 11, 12), date(2026, 11, 13)
SUN = date(2026, 11, 8)
HX = {"HTTP_HX_REQUEST": "true"}


@pytest.fixture(autouse=True)
def env(settings, tmp_path, monkeypatch):
    settings.DEBUG = True
    settings.MEDIA_ROOT = tmp_path
    monkeypatch.setattr(timeutil, "now_local", lambda: timeutil.local_dt(MON, time(10, 0)))
    monkeypatch.setattr(telegram, "send_message", lambda *a, **k: None)
    return tmp_path


def slot(d, start=12, kind=LessonType.INDIVIDUAL):
    return Slot.objects.create(date=d, start_time=time(start), end_time=time(start + 1), kind=kind,
                               capacity=2 if kind == LessonType.GROUP else 1)


@pytest.fixture
def data(env, client_user, coach_user):
    """Неделя с данными: свободные окна, будущая и прошлая запись, ДЗ на проверке и проверенное, уведомления."""
    me = client_user
    me.date_joined = datetime(2026, 10, 1, tzinfo=TZ)
    me.save()
    free = [slot(TUE, 12), slot(THU, 14), slot(FRI, 15)]
    future = booking_rules.book(me, slot(THU, 12).pk)
    past_slot = slot(MON, 9)  # окно 9:00 уже началось — «прошлая» запись (через сервис записаться нельзя)
    past = Booking.objects.create(client=me, slot=past_slot, date=MON)
    video = "homework/1/2026-11-08-a.mp4"
    (Path(env) / video).parent.mkdir(parents=True, exist_ok=True)
    (Path(env) / video).write_bytes(b"0123456789")
    checked = Homework.objects.create(client=me, date=SUN, drive_file_id=video, storage="local", duration_sec=90,
                                      status=Homework.Status.CHECKED, coach_note="Хорошо! На [0:35] держи таз.",
                                      checked_at=datetime(2026, 11, 8, 20, 0, tzinfo=TZ),
                                      uploaded_at=datetime(2026, 11, 8, 18, 0, tzinfo=TZ))
    pending = Homework.objects.create(client=me, date=date(2026, 11, 7), drive_file_id=video, storage="local",
                                      duration_sec=60, uploaded_at=datetime(2026, 11, 7, 18, 0, tzinfo=TZ))
    n = notif.notify(me, Notification.Kind.HW_CHECKED, "Алия проверила ДЗ", link=reverse("client_homework"))
    notif.notify_coach(Notification.Kind.HW_UPLOADED, me, "загрузила ДЗ", link=reverse("coach_review"))
    return {"me": me, "coach": coach_user, "free": free, "future": future, "past": past,
            "checked": checked, "pending": pending, "notification": n}


def client_pages(d):
    return [
        reverse("client_home"),
        reverse("client_booking"),
        reverse("client_booking") + f"?day={THU.isoformat()}",
        reverse("client_week"),
        reverse("client_bookings"),
        reverse("client_homework"),
        reverse("client_progress"),
        reverse("client_progress") + "?mode=range&from=2026-10&to=2026-11",
        reverse("client_notifications"),
        reverse("client_settings"),
        reverse("client_password"),
    ]


def coach_pages(d):
    return [
        reverse("coach_today"),
        reverse("coach_today") + f"?day={THU.isoformat()}",
        reverse("coach_create_slots"),
        reverse("coach_review"),
        reverse("coach_review") + f"?hw={d['pending'].pk}",
        reverse("coach_notifications"),
        reverse("coach_clients"),
        reverse("coach_client_edit", args=[d["me"].pk]),
        reverse("coach_client_card", args=[d["me"].pk]),
        reverse("coach_client_create"),
        reverse("coach_settings_page"),
    ]


def test_every_client_page_opens_for_client(client, data):
    client.force_login(data["me"])
    for url in client_pages(data):
        r = client.get(url)
        assert r.status_code == 200, url
        assert "<html" in r.content.decode() and 'class="shell-client' in r.content.decode(), url


def test_client_pages_show_real_data(client, data):
    client.force_login(data["me"])
    assert "Айгерим" in client.get(reverse("client_home")).content.decode()
    mine = client.get(reverse("client_bookings")).content.decode()
    assert f"cancel-{data['future'].pk}" in mine
    hw = client.get(reverse("client_homework")).content.decode()
    assert f"hw-{data['checked'].pk}" in hw and "0:35" in hw
    feed = client.get(reverse("client_notifications")).content.decode()
    assert "Алия проверила ДЗ" in feed
    board = client.get(reverse("client_booking"), {"day": TUE.isoformat()}).content.decode()
    assert f"book-{data['free'][0].pk}" in board


def test_every_coach_page_opens_for_coach(client, data):
    client.force_login(data["coach"])
    for url in coach_pages(data):
        r = client.get(url)
        assert r.status_code == 200, url
        assert "<html" in r.content.decode(), url
    assert "Сапарова" in client.get(reverse("coach_clients")).content.decode()
    assert "загрузила ДЗ" in client.get(reverse("coach_notifications")).content.decode()


def test_video_opens_for_owner_and_coach(client, data):
    url = reverse("homework_video", args=[data["checked"].pk])
    client.force_login(data["me"])
    r = client.get(url)
    assert r.status_code in (200, 206) and b"".join(r.streaming_content) == b"0123456789"
    client.force_login(data["coach"])
    assert client.get(url).status_code in (200, 206)


def test_login_page_and_root_redirects(client, data):
    assert client.get(reverse("login")).status_code == 200
    assert client.get(reverse("home")).url.startswith(reverse("login"))
    client.force_login(data["me"])
    assert client.get(reverse("home")).url == reverse("client_home")
    client.force_login(data["coach"])
    assert client.get(reverse("home")).url == reverse("coach_today")


def test_anonymous_goes_to_login_with_next(client, data):
    for url in client_pages(data) + coach_pages(data):
        r = client.get(url)
        assert r.status_code == 302, url
        assert r.url == f"{reverse('login')}?next={quote(url, safe='/')}", url


def test_coach_on_client_pages_goes_to_coach_home(client, data):
    client.force_login(data["coach"])
    for url in client_pages(data):
        r = client.get(url)
        assert r.status_code == 302 and r.url == reverse("coach_today"), url


def test_client_on_coach_pages_goes_to_client_home(client, data):
    client.force_login(data["me"])
    for url in coach_pages(data):
        r = client.get(url)
        assert r.status_code == 302 and r.url == reverse("client_home"), url


def test_client_htmx_fragments(client, data):
    client.force_login(data["me"])
    board = client.get(reverse("client_booking"), {"day": THU.isoformat()}, **HX)
    assert board.status_code == 200
    html = board.content.decode()
    assert 'id="booking-board"' in html and "<html" not in html
    progress = client.get(reverse("client_progress"), {"mode": "range", "from": "2026-10", "to": "2026-11"}, **HX)
    html = progress.content.decode()
    assert progress.status_code == 200 and 'id="progress-view"' in html and "<html" not in html
    feed = client.post(reverse("notifications_read_all"), **HX)
    html = feed.content.decode()
    assert feed.status_code == 200 and 'id="notif-list"' in html and "<html" not in html
    assert 'id="unread-badge"' in html and 'hx-swap-oob="true"' in html
    settings_row = client.post(reverse("client_notify_settings"), {"field": "notify_lesson_reminder", "on": "1"}, **HX)
    assert settings_row.status_code == 200 and "<html" not in settings_row.content.decode()


def test_coach_htmx_fragments(client, data):
    client.force_login(data["coach"])
    for url in [reverse("coach_today") + f"?day={THU.isoformat()}",
                reverse("coach_review") + f"?hw={data['pending'].pk}",
                reverse("coach_clients") + "?q=сап",
                reverse("coach_client_book", args=[data["me"].pk]),
                reverse("coach_slots_preview") + f"?sent=1&days={THU.isoformat()}&tpl=custom&start=12:00&end=14:00",
                reverse("coach_move_targets", args=[data["future"].pk]) + f"?day={FRI.isoformat()}",
                reverse("coach_notifications")]:
        r = client.get(url, **HX)
        assert r.status_code == 200, url
        assert "<html" not in r.content.decode(), url
    targets = client.get(reverse("coach_move_targets", args=[data["future"].pk]), {"day": FRI.isoformat()}, **HX)
    assert "15:00" in targets.content.decode()
