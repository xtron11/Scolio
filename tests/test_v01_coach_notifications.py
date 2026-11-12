"""V01: экран «Уведомления» инструктора — фильтры, группы по дням, «Прочитать все», доступ."""
from datetime import date, time, timedelta

import pytest
from django.urls import reverse

from core import timeutil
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


def test_empty_state(coach):
    html = coach.get(reverse("coach_notifications")).content.decode()
    assert "Уведомления" in html
    assert "Записи и отмены клиентов, загруженные ДЗ и все ваши изменения" in html
    assert "Пока уведомлений нет" in html


def test_rows_groups_and_actions(coach, coach_user):
    make(coach_user, K.HW_UPLOADED, "загрузил ДЗ (3:12)", "Тимур Нургалиев", link="/coach/review/?hw=1")
    make(coach_user, K.CLIENT_BOOKED, "записался на чт, 12 ноября, 13:00–14:00", "Тимур Нургалиев",
         t=time(13, 5), link="/coach/?day=2026-11-12")
    make(coach_user, K.CLIENT_CANCELLED, "отменила запись на ср, 11 ноября, 14:00", "Мария Лим",
         d=MON - timedelta(days=1), t=time(22, 15), link="/coach/?day=2026-11-11")
    make(coach_user, K.COACH_ACTION, "создали 4 окна", "Вы", d=date(2026, 11, 6), t=time(9, 30), read=True)
    html = coach.get(reverse("coach_notifications")).content.decode()
    assert "<b>Тимур Нургалиев</b> загрузил ДЗ (3:12)" in html
    assert "13:08 · домашка" in html and "13:05 · запись" in html
    assert "22:15 · отмена" in html and "09:30 · ваше действие" in html
    assert "Проверить" in html and "Расписание" in html
    assert html.index("Сегодня") < html.index("Вчера, 8 ноября") < html.index("6 ноября")
    assert "Новых: 3" in html
    assert "Прочитать все" in html
    for label in ("Все", "Записи и отмены", "Домашки", "Мои действия"):
        assert f">{label}<" in html


def test_filters_pick_kinds(coach, coach_user):
    make(coach_user, K.HW_UPLOADED, "загрузила ДЗ (4:44)", "Ольга Петрова")
    make(coach_user, K.CLIENT_BOOKED, "записалась на …", "Жанар Омарова")
    make(coach_user, K.CLIENT_CANCELLED, "отменила запись на …", "Мария Лим")
    make(coach_user, K.COACH_ACTION, "удалили окно 16:00", "Вы", read=True)
    url = reverse("coach_notifications")
    hw = coach.get(url, {"f": "homework"}).content.decode()
    assert "Ольга Петрова" in hw and "Жанар Омарова" not in hw and "удалили окно" not in hw
    bookings = coach.get(url, {"f": "bookings"}).content.decode()
    assert "Жанар Омарова" in bookings and "Мария Лим" in bookings and "Ольга Петрова" not in bookings
    mine = coach.get(url, {"f": "mine"}).content.decode()
    assert "удалили окно" in mine and "Мария Лим" not in mine
    everything = coach.get(url, {"f": "bogus"}).content.decode()
    assert all(x in everything for x in ("Ольга Петрова", "Жанар Омарова", "Мария Лим", "удалили окно"))


def test_filter_empty_section(coach, coach_user):
    make(coach_user, K.HW_UPLOADED, "загрузила ДЗ (4:44)", "Ольга Петрова")
    html = coach.get(reverse("coach_notifications"), {"f": "mine"}).content.decode()
    assert "В этом разделе пока пусто" in html


def test_htmx_filter_returns_feed_only(coach, coach_user):
    make(coach_user, K.HW_UPLOADED, "загрузила ДЗ (4:44)", "Ольга Петрова")
    resp = coach.get(reverse("coach_notifications"), {"f": "homework"}, HTTP_HX_REQUEST="true")
    html = resp.content.decode()
    assert resp.status_code == 200 and "Ольга Петрова" in html
    assert "sidenav" not in html


def test_only_own_notifications(coach, coach_user, client_user):
    make(client_user, K.BOOKED, "Инструктор записал вас")
    html = coach.get(reverse("coach_notifications")).content.decode()
    assert "Инструктор записал вас" not in html


def test_read_all_zeroes_menu_counter(coach, coach_user, client_user):
    make(coach_user, K.HW_UPLOADED, "загрузила ДЗ", "Ольга Петрова")
    make(coach_user, K.CLIENT_BOOKED, "записалась", "Жанар Омарова")
    other = make(client_user, K.BOOKED, "клиентское")
    html = coach.get(reverse("coach_today")).content.decode()
    assert 'id="coach-unread-badge"' in html and ">2</span>" in html
    resp = coach.post(reverse("coach_notifications_read_all"), HTTP_HX_REQUEST="true")
    body = resp.content.decode()
    assert resp.status_code == 200
    assert 'id="coach-unread-badge"' in body and 'hx-swap-oob="true"' in body
    assert not Notification.objects.filter(user=coach_user, read_at__isnull=True).exists()
    other.refresh_from_db()
    assert other.read_at is None
    html = coach.get(reverse("coach_today")).content.decode()
    assert 'aria-label="Уведомления"' in html and "ab-nav__badge" not in html


def test_read_all_without_htmx_redirects(coach, coach_user):
    make(coach_user, K.HW_UPLOADED, "загрузила ДЗ", "Ольга Петрова")
    resp = coach.post(reverse("coach_notifications_read_all"))
    assert resp.status_code == 302 and resp.url == reverse("coach_notifications")


def test_shared_read_all_url_works_for_coach(coach, coach_user):
    make(coach_user, K.HW_UPLOADED, "загрузила ДЗ", "Ольга Петрова")
    resp = coach.post(reverse("notifications_read_all"))
    assert resp.status_code == 302 and resp.url == reverse("coach_notifications")
    assert not Notification.objects.filter(user=coach_user, read_at__isnull=True).exists()


def test_open_marks_read_and_redirects_for_coach(coach, coach_user):
    n = make(coach_user, K.HW_UPLOADED, "загрузила ДЗ", "Ольга Петрова", link="/coach/review/?hw=5")
    resp = coach.get(reverse("notification_open", args=[n.pk]))
    assert resp.status_code == 302 and resp.url == "/coach/review/?hw=5"
    n.refresh_from_db()
    assert n.read_at is not None


def test_open_without_link_goes_to_coach_feed(coach, coach_user):
    n = make(coach_user, K.COACH_ACTION, "создали окна", "Вы", read=True)
    resp = coach.get(reverse("notification_open", args=[n.pk]))
    assert resp.url == reverse("coach_notifications")


def test_coach_opens_foreign_notification_404(coach, client_user):
    n = make(client_user, K.BOOKED, "клиентское")
    assert coach.get(reverse("notification_open", args=[n.pk])).status_code == 404


def test_client_cannot_open_coach_feed(client, client_user):
    client.force_login(client_user)
    resp = client.get(reverse("coach_notifications"))
    assert resp.status_code == 302 and resp.url == reverse("client_home")
    resp = client.post(reverse("coach_notifications_read_all"))
    assert resp.status_code == 302 and resp.url == reverse("client_home")


def test_anonymous_redirected_to_login(client):
    resp = client.get(reverse("coach_notifications"))
    assert resp.status_code == 302 and reverse("login") in resp.url
