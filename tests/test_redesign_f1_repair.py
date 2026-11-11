"""Ремонт ветки клиентского редизайна: срок отмены из одного места, тёмный первый билет «Всей недели», чистка CSS."""
import re
from datetime import date, time
from pathlib import Path

import pytest
from django.urls import reverse

from accounts.models import LessonType
from core import timeutil
from schedule import services
from schedule.models import Slot

MON = date(2026, 11, 9)
TUE, WED, FRI = date(2026, 11, 10), date(2026, 11, 11), date(2026, 11, 13)
CSS = Path(__file__).resolve().parent.parent / "static" / "css" / "app.css"


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    monkeypatch.setattr(timeutil, "now_local", lambda: timeutil.local_dt(MON, time(10, 0)))


def slot(d, start=12):
    return Slot.objects.create(date=d, start_time=time(start), end_time=time(start + 1),
                               kind=LessonType.INDIVIDUAL, capacity=1)


@pytest.fixture
def me(make_client):
    return make_client()


@pytest.fixture
def logged(client, me):
    client.force_login(me)
    return client


def page(c, name, **params):
    return c.get(reverse(name), params).content.decode()


# ---------- срок отмены ----------

def test_cancel_deadline_for_date_is_2359_day_before():
    assert services.cancel_deadline_for(WED) == timeutil.local_dt(TUE, time(23, 59))
    assert services.cancel_deadline_for(date(2026, 12, 1)) == timeutil.local_dt(date(2026, 11, 30), time(23, 59))


def test_cancel_deadline_of_booking_matches_date_variant(me):
    b = services.book(me, slot(FRI).pk)
    assert services.cancel_deadline(b) == services.cancel_deadline_for(FRI)


def test_all_three_captions_take_deadline_from_service(logged, me, monkeypatch):
    """Подменили срок в сервисе — поменялись плашка выбора, шторка записи и карточка записи."""
    monkeypatch.setattr(services, "cancel_deadline_for",
                        lambda d: timeutil.local_dt(date(2026, 11, 7), time(18, 30)))
    slot(TUE, 12)
    services.book(me, slot(FRI, 15).pk)
    week = page(logged, "client_week")
    assert 'data-pick-sub="60 мин · отмена до 18:30 7 ноября"' in week
    assert "Отменить можно до 18:30 в субботу, 7 ноября." in week
    assert "отменить можно до 18:30 7 ноября" in page(logged, "client_bookings")
    assert "23:59" not in week


# ---------- «Вся неделя»: первый билет тёмный ----------

def test_week_first_ticket_is_dark_even_if_today_empty(logged):
    first = slot(TUE, 12)
    slot(TUE, 15), slot(WED, 13)
    html = page(logged, "client_week")
    assert html.count("ticket--dark") == 1
    dark = re.search(r'<button[^>]*ticket--dark[^>]*>', html).group(0)
    assert f'data-pick-slot="{first.pk}"' in dark


def test_week_without_windows_has_no_dark_ticket(logged):
    assert "ticket--dark" not in page(logged, "client_week")


# ---------- CSS: осиротевшие правила удалены ----------

@pytest.mark.parametrize("selector", [r"\.notice\b", r"\.status--plain\b", r"\.auth__card \.logo__name\b"])
def test_orphan_css_rules_removed(selector):
    assert not re.search(selector, CSS.read_text(encoding="utf-8"))
