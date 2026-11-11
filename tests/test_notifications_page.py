"""Таск 02: вкладка «Уведомления» — список, относительное время, открытие, «Прочитать все», чужое недоступно."""
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from django.urls import reverse

from core import timeutil
from notifications.display import relative_time
from notifications.models import Notification

ALMATY = ZoneInfo("Asia/Almaty")
NOW = datetime(2026, 11, 9, 15, 0, tzinfo=ALMATY)


def at(*args):
    return datetime(*args, tzinfo=ALMATY)


@pytest.fixture(autouse=True)
def _frozen(monkeypatch):
    monkeypatch.setattr(timeutil, "now_local", lambda: NOW)


@pytest.mark.parametrize("dt, expected", [
    (at(2026, 11, 9, 14, 5), "сегодня, 14:05"),
    (at(2026, 11, 8, 21, 40), "вчера, 21:40"),
    (at(2026, 11, 7, 9, 0), "7 ноября"),
    (at(2025, 12, 31, 9, 0), "31 декабря 2025"),
])
def test_relative_time(dt, expected):
    assert relative_time(dt, NOW) == expected


def _n(user, kind="booked", text="Инструктор записал вас на чт, 12 ноября, 13:00", link="/booking/", **kw):
    return Notification.objects.create(user=user, kind=kind, text=text, link=link,
                                       created_at=kw.pop("created_at", at(2026, 11, 9, 14, 5)), **kw)


@pytest.fixture
def logged(client, client_user):
    client.force_login(client_user)
    return client


def test_empty_state(logged):
    html = logged.get(reverse("client_notifications")).content.decode()
    assert "Пока уведомлений нет" in html


def test_list_shows_kinds_unread_and_actions(logged, client_user, make_client):
    other = make_client(phone="+77020000000")
    _n(client_user)
    _n(client_user, kind="hw_checked", text="ДЗ за 8 ноября проверено: хорошо", link="/homework/",
       created_at=at(2026, 11, 8, 21, 40), read_at=at(2026, 11, 8, 22, 0))
    _n(other, text="чужое уведомление")
    html = logged.get(reverse("client_notifications")).content.decode()
    assert "Инструктор записал вас на чт, 12 ноября, 13:00" in html
    assert "чужое уведомление" not in html
    assert ">Сегодня<" in html and ">Вчера<" in html
    assert ">14:05<" in html and ">21:40<" in html
    assert "Новых: 1" in html and "Прочитать все" in html
    assert html.count("notif--unread") == 1
    assert "notif__icon--booked" in html and "notif__icon--hw_checked" in html
    assert "Инструктор записал вас" in html and "Домашка проверена" in html
    assert ">Мои записи<" in html and ">Открыть видео<" in html


def test_all_eight_kinds_render(logged, client_user):
    for kind in Notification.Kind.values:
        _n(client_user, kind=kind, text=f"текст {kind}")
    html = logged.get(reverse("client_notifications")).content.decode()
    for kind in Notification.Kind.values:
        assert f"notif__icon--{kind}" in html


def test_client_titles_and_actions_by_kind(logged, client_user):
    expected = {
        "hw_checked": ("Домашка проверена", "Открыть видео"),
        "moved": ("Тренировка перенесена", "Мои записи"),
        "slots_opened": ("Новые окна на неделю", "Записаться"),
        "hw_reminder": ("Напоминание", "Загрузить видео"),
    }
    for kind in expected:
        _n(client_user, kind=kind, text=f"текст {kind}")
    html = logged.get(reverse("client_notifications")).content.decode()
    for title, action in expected.values():
        assert f">{title}<" in html and f">{action}<" in html


def test_groups_by_day_newest_first(logged, client_user):
    _n(client_user, text="сегодня-1", created_at=at(2026, 11, 9, 9, 12))
    _n(client_user, text="вчера-1", created_at=at(2026, 11, 8, 18, 5))
    _n(client_user, text="давно-1", created_at=at(2026, 11, 7, 10, 0))
    _n(client_user, text="давно-2", created_at=at(2025, 12, 31, 10, 0))
    html = logged.get(reverse("client_notifications")).content.decode()
    order = [html.index(x) for x in (">Сегодня<", "сегодня-1", ">Вчера<", "вчера-1", ">7 ноября<", "давно-1",
                                      ">31 декабря 2025<", "давно-2")]
    assert order == sorted(order)
    assert html.count("notif-group__title") == 4


def test_client_groups_helper():
    from notifications.display import client_groups, client_items

    class N:  # минимум полей, которые читает client_items
        def __init__(self, kind, created_at, read_at=None):
            self.kind, self.created_at, self.read_at = kind, created_at, read_at

        def get_kind_display(self):
            return self.kind

    items = client_items([N("moved", at(2026, 11, 9, 8, 40)), N("moved", at(2026, 11, 8, 23, 59)),
                          N("moved", at(2026, 11, 8, 0, 1)), N("moved", at(2026, 11, 7, 12, 0))], NOW)
    groups = client_groups(items, NOW)
    assert [(t, [i["time"] for i in g]) for t, g in groups] == [
        ("Сегодня", ["08:40"]), ("Вчера", ["23:59", "00:01"]), ("7 ноября", ["12:00"])]


def test_open_marks_read_and_redirects(logged, client_user):
    n = _n(client_user)
    _n(client_user)
    resp = logged.get(reverse("notification_open", args=[n.pk]))
    assert resp.status_code == 302 and resp.url == "/booking/"
    n.refresh_from_db()
    assert n.read_at == NOW
    html = logged.get(reverse("client_notifications")).content.decode()
    assert 'aria-label="Уведомления, 1 новых"' in html  # счётчик в меню уменьшился


def test_open_foreign_notification_is_404(logged, make_client):
    other = make_client(phone="+77020000000")
    n = _n(other)
    assert logged.get(reverse("notification_open", args=[n.pk])).status_code == 404
    n.refresh_from_db()
    assert n.read_at is None


def test_open_external_link_does_not_redirect_outside(logged, client_user):
    n = _n(client_user, link="https://evil.example/x")
    resp = logged.get(reverse("notification_open", args=[n.pk]))
    assert resp.url == reverse("client_notifications")


def test_read_all_marks_only_own(logged, client_user, make_client):
    other = make_client(phone="+77020000000")
    _n(client_user), _n(client_user)
    foreign = _n(other)
    resp = logged.post(reverse("notifications_read_all"))
    assert resp.status_code == 302
    assert not Notification.objects.filter(user=client_user, read_at__isnull=True).exists()
    foreign.refresh_from_db()
    assert foreign.read_at is None
    html = logged.get(reverse("client_notifications")).content.decode()
    assert "Всё прочитано" in html and "ab-nav__dot" not in html


def test_read_all_htmx_updates_badge_oob(logged, client_user):
    _n(client_user)
    resp = logged.post(reverse("notifications_read_all"), HTTP_HX_REQUEST="true")
    html = resp.content.decode()
    assert 'id="unread-badge"' in html and 'hx-swap-oob="true"' in html
    assert "Всё прочитано" in html


def test_read_all_is_post_only(logged):
    assert logged.get(reverse("notifications_read_all")).status_code == 405
