"""V03: своё время напоминания о ДЗ (до 3 вариантов, FIFO), переключатели без инверсии, карточка инструктора."""
import json
import re
from datetime import date, time

import pytest
from django.urls import reverse

from accounts import services
from accounts.models import ClientProfile
from bot import reminders, telegram
from core import timeutil

HX = {"HTTP_HX_REQUEST": "true"}


@pytest.fixture
def logged(client, client_user):
    client.force_login(client_user)
    return client


def profile(user):
    return ClientProfile.objects.get(user=user)


def toast(resp):
    return json.loads(resp["HX-Trigger"])["toast"]


# ---------- сервис ----------

def test_default_options_and_fifo_replacement(client_user):
    p = profile(client_user)
    assert p.remind_options == ["19:00", "20:00", "21:00"]
    assert services.add_remind_time(p, "17:00") == ("17:00", "19:00")
    p = profile(client_user)
    assert p.remind_options == ["20:00", "21:00", "17:00"] and p.remind_hw_at == "17:00"
    # четвёртое время снова вытесняет самое старое (по порядку добавления, не по часам)
    assert services.add_remind_time(p, "07:30") == ("07:30", "20:00")
    p = profile(client_user)
    assert p.remind_options == ["21:00", "17:00", "07:30"] and p.remind_hw_at == "07:30"


def test_existing_time_is_only_selected(client_user):
    p = profile(client_user)
    assert services.add_remind_time(p, "20:00") == ("20:00", None)
    p = profile(client_user)
    assert p.remind_options == ["19:00", "20:00", "21:00"] and p.remind_hw_at == "20:00"


@pytest.mark.parametrize("bad", ["17:03", "24:00", "23:60", "-1:00", "1700", "", "ab:cd", "17:00:00"])
def test_bad_time_rejected(client_user, bad):
    p = profile(client_user)
    with pytest.raises(ValueError):
        services.add_remind_time(p, bad)
    p = profile(client_user)
    assert p.remind_options == ["19:00", "20:00", "21:00"] and p.remind_hw_at == "20:00"


def test_bounds_are_accepted(client_user):
    p = profile(client_user)
    services.add_remind_time(p, "00:00")
    services.add_remind_time(p, "23:55")
    assert profile(client_user).remind_options == ["21:00", "00:00", "23:55"]


def test_set_remind_time_only_from_options_or_off(client_user):
    p = profile(client_user)
    services.set_remind_time(p, "off")
    assert profile(client_user).remind_hw_at == "off"
    services.set_remind_time(p, "21:00")
    assert profile(client_user).remind_hw_at == "21:00"
    with pytest.raises(ValueError):
        services.set_remind_time(p, "17:00")
    assert profile(client_user).remind_hw_at == "21:00"


# ---------- экран и вьюха ----------

def test_settings_show_sorted_options_off_and_custom_button(logged, client_user):
    p = profile(client_user)
    services.add_remind_time(p, "17:00")
    html = logged.get(reverse("client_settings")).content.decode()
    i17, i20, i21, ioff = (html.index(f'value="{v}"') for v in ("17:00", "20:00", "21:00", "off"))
    assert i17 < i20 < i21 < ioff  # кнопки отсортированы по времени, «Выкл.» последней
    assert 'value="19:00"' not in html
    assert re.search(r'data-clock-open[^>]*>Своё<', html)  # C04: «Своё» — в ряду вариантов, перед «Выкл.»
    assert html.index(">Своё<") < ioff
    assert 'role="dialog"' in html and "Напоминать о домашке в" in html
    assert 'type="time"' in html and 'step="300"' in html and "Добавить" in html  # <noscript>-запасной путь


def test_custom_time_via_htmx_replaces_oldest_with_toast(logged, client_user):
    resp = logged.post(reverse("client_notify_settings"), {"remind_custom": "17:00"}, **HX)
    assert resp.status_code == 200
    assert toast(resp) == "Добавлено 17:00 вместо 19:00"
    html = resp.content.decode()
    assert 'value="17:00"' in html and 'value="19:00"' not in html
    assert re.search(r'value="17:00"[^>]*aria-pressed="true"', html)
    p = profile(client_user)
    assert p.remind_hw_at == "17:00" and p.remind_options == ["20:00", "21:00", "17:00"]


def test_custom_existing_time_toast(logged, client_user):
    resp = logged.post(reverse("client_notify_settings"), {"remind_custom": "20:00"}, **HX)
    assert resp.status_code == 200 and toast(resp) == "Напоминание в 20:00"
    assert profile(client_user).remind_options == ["19:00", "20:00", "21:00"]


def test_custom_bad_time_400_with_clear_toast(logged, client_user):
    resp = logged.post(reverse("client_notify_settings"), {"remind_custom": "17:03"}, **HX)
    assert resp.status_code == 400
    assert "5 минут" in toast(resp)
    assert profile(client_user).remind_options == ["19:00", "20:00", "21:00"]


def test_noscript_custom_time_redirects_back(logged, client_user):
    resp = logged.post(reverse("client_notify_settings"), {"remind_custom": "17:05"})
    assert resp.status_code == 302 and resp.url == reverse("client_settings")
    assert profile(client_user).remind_hw_at == "17:05"


def test_pick_option_and_reject_unknown(logged, client_user):
    resp = logged.post(reverse("client_notify_settings"), {"remind_hw_at": "21:00"}, **HX)
    assert resp.status_code == 200 and profile(client_user).remind_hw_at == "21:00"
    resp = logged.post(reverse("client_notify_settings"), {"remind_hw_at": "17:00"}, **HX)
    assert resp.status_code == 400 and toast(resp)
    assert profile(client_user).remind_hw_at == "21:00"


# ---------- G02: переключатель присваивает, а не переворачивает ----------

@pytest.mark.parametrize("field", ["notify_telegram", "notify_lesson_reminder", "notify_new_slots"])
def test_toggle_assigns_value_two_tabs_agree(logged, client_user, field):
    url = reverse("client_notify_settings")
    # «вкладка 1» выключает, «вкладка 2» со старым экраном тоже шлёт «выключено» — значение не переворачивается
    for _ in range(2):
        assert logged.post(url, {"field": field}, **HX).status_code == 200
        assert getattr(profile(client_user), field) is False
    for _ in range(2):
        resp = logged.post(url, {"field": field, "on": "1"}, **HX)
        assert getattr(profile(client_user), field) is True
    html = resp.content.decode()
    assert 'name="on" value="1"' in html and "checked" in html


# ---------- карточка инструктора ----------

def test_coach_card_photo_name_and_whatsapp_only(logged, coach_user):
    html = logged.get(reverse("client_settings")).content.decode()
    assert "Написать инструктору" in html and "Алия, WhatsApp" in html
    assert "Позвонить" not in html and "tel:" not in html
    assert html.count("wa.me") == 1  # P1: «Написать в WhatsApp» вернули
    assert "Если нужно изменить данные" not in html


def test_coach_card_shows_photo(logged, coach_user, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    coach_user.avatar = "avatars/coach.jpg"
    coach_user.save()
    html = logged.get(reverse("client_settings")).content.decode()
    assert "/media/avatars/coach.jpg" in html


# ---------- напоминание в своё время ----------

def test_reminder_at_custom_1705(make_client, monkeypatch):
    monkeypatch.setattr(telegram, "send_message", lambda chat_id, text: True)
    mon = date(2026, 11, 9)
    user = make_client(remind_hw_at="17:05")
    user.date_joined = timeutil.local_dt(date(2026, 10, 1), time(9, 0))
    user.save()
    assert reminders.run(timeutil.local_dt(mon, time(17, 0)))["hw"] == 0
    assert reminders.run(timeutil.local_dt(mon, time(17, 5)))["hw"] == 1
