"""P2: полоса дней в «Расписании» (стрелки, без ползунка) и компактная шапка «Уведомлений» на телефоне."""
import re
from datetime import date, time
from pathlib import Path

import pytest
from django.urls import reverse

from accounts.models import LessonType
from core import timeutil
from notifications.models import Notification
from schedule.models import Slot

from .test_css import CSS, RULES, _selectors

MON = date(2026, 11, 9)
HX = {"HTTP_HX_REQUEST": "true"}
JS = (Path(__file__).resolve().parent.parent / "static" / "js" / "today.js").read_text(encoding="utf-8")


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    monkeypatch.setattr(timeutil, "now_local", lambda: timeutil.local_dt(MON, time(10, 0)))


@pytest.fixture
def coach(client, coach_user):
    client.force_login(coach_user)
    return client


def _body(selector):
    return " ".join(body for head, body in RULES if selector in _selectors(head))


def _schedule_html(coach, **params):
    for i in range(10):
        d = date(2026, 11, 9 + i)
        Slot.objects.create(date=d, start_time=time(12), end_time=time(13), kind=LessonType.INDIVIDUAL, capacity=1)
    return coach.get(reverse("coach_today"), params).content.decode()


def test_day_strip_has_arrows_and_js_hooks(coach):
    html = _schedule_html(coach)
    assert "data-day-scroller" in html and "data-day-track" in html
    prev = re.search(r'<button[^>]*aria-label="Предыдущие дни"[^>]*>', html)
    nxt = re.search(r'<button[^>]*aria-label="Следующие дни"[^>]*>', html)
    assert prev and nxt
    # без JS стрелок не видно — полоса просто прокручивается
    assert " hidden" in prev.group(0) and " hidden" in nxt.group(0)
    assert html.index("Предыдущие дни") < html.index('class="day-tabs"') < html.index("Следующие дни")


def test_day_strip_survives_htmx_day_switch(coach):
    html = coach.get(reverse("coach_today"), {"day": "2026-11-13"}, **HX).content.decode()
    assert "data-day-scroller" in html and 'aria-label="Следующие дни"' in html


def test_day_strip_scrollbar_hidden_and_arrows_tap_size():
    track = _body(".day-scroller .day-tabs")
    assert "overflow-x: auto" in _body(".day-tabs")
    assert "scrollbar-width: none" in track
    assert "display: none" in _body(".day-scroller .day-tabs::-webkit-scrollbar")
    assert "min-height: var(--tap)" in _body(".day-scroller__arrow")
    assert "width: var(--tap)" in _body(".day-scroller__arrow")


def test_today_js_centers_selected_day_and_respects_reduced_motion():
    assert 'aria-current="date"' in JS
    assert "prefers-reduced-motion" in JS
    assert "htmx:load" in JS
    assert "disabled" in JS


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
