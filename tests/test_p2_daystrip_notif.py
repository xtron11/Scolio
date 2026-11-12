"""P2: компактная шапка «Уведомлений» на телефоне. (Полоса дней «Расписания» ушла в T03 — неделя Пн–Вс, C1-today.)"""
import re
from datetime import date, time

import pytest
from django.urls import reverse

from core import timeutil
from notifications.models import Notification

from .test_css import CSS, RULES, _selectors

MON = date(2026, 11, 9)
HX = {"HTTP_HX_REQUEST": "true"}


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    monkeypatch.setattr(timeutil, "now_local", lambda: timeutil.local_dt(MON, time(10, 0)))


@pytest.fixture
def coach(client, coach_user):
    client.force_login(coach_user)
    return client


def _body(selector):
    return " ".join(body for head, body in RULES if selector in _selectors(head))


def test_coach_notifications_short_filter_labels(coach, coach_user):
    Notification.objects.create(user=coach_user, kind=Notification.Kind.CLIENT_BOOKED, text="записался", actor="Айгерим",
                                created_at=timeutil.local_dt(MON, time(9, 0)))
    html = coach.get(reverse("coach_notifications")).content.decode()
    assert '<span class="seg-label--long">Записи и отмены</span><span class="seg-label--short">Записи</span>' in html
    for label in ("Все", "Домашки", "Мои действия"):
        assert f">{label}<" in html
    assert "coach-notif__subtitle" in html and "coach-notif__head" in html
    assert "Новых: 1" in html and "Прочитать все" in html and "Очистить" in html


def test_coach_notifications_phone_css():
    assert "display: none" in _body(".seg-label--short")
    p2 = CSS[CSS.index("/* === P2: полоса дней и компактная шапка уведомлений === */"):]
    assert ".coach-notif__subtitle { display: none; }" in p2
    filters = re.search(r"\.coach-notif__filters \{([^}]*)\}", p2).group(1)
    assert "flex-wrap: nowrap" in filters and "overflow-x: auto" in filters and "scrollbar-width: none" in filters
