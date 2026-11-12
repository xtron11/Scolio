"""T02: шторка «Выбрать период» на Прогрессе (AB-period): данные границ, подсказка, старых <select> нет."""
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import pytest
from django.urls import reverse

from core import timeutil

TZ = ZoneInfo("Asia/Almaty")
TODAY = date(2026, 11, 9)


@pytest.fixture(autouse=True)
def _clock(monkeypatch):
    monkeypatch.setattr(timeutil, "now_local", lambda: timeutil.local_dt(TODAY, time(14, 0)))


def progress_html(client, user, joined, **params):
    user.date_joined = datetime(joined.year, joined.month, joined.day, 9, 0, tzinfo=TZ)
    user.save()
    client.force_login(user)
    return client.get(reverse("client_progress"), params).content.decode()


def test_sheet_has_bounds_from_registration_and_hint(client, make_client):
    html = progress_html(client, make_client(), date(2026, 9, 3))
    assert 'id="period-sheet"' in html and 'id="per-title"' in html and ">Выбрать период</h2>" in html
    assert 'data-first="2026-09"' in html and 'data-last="2026-11"' in html
    assert "Выберите первый и последний месяц. Данные есть с сентября — с них вы в Scolio." in html
    assert 'aria-label="Прошлый год"' in html and 'aria-label="Следующий год"' in html
    assert 'aria-label="Месяцы"' in html and "js/period.js" in html


def test_sheet_limits_window_to_twelve_months(client, make_client):
    html = progress_html(client, make_client(), date(2024, 1, 5))
    assert 'data-first="2025-12"' in html and 'data-last="2026-11"' in html
    assert "с них вы в Scolio" not in html


def test_old_selects_are_gone_and_tab_opens_sheet(client, make_client):
    html = progress_html(client, make_client(), date(2026, 8, 1), mode="range", **{"from": "2026-08", "to": "2026-10"})
    assert "<select" not in html and "С месяца" not in html
    assert 'data-sheet-open="period-sheet"' in html
    assert 'data-from="2026-08" data-to="2026-10"' in html
    assert "Итого за август — октябрь" in html
