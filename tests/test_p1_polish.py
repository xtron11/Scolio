"""P1: доводка после сборки — WhatsApp инструктора, своё время утренней сводки, очистка уведомлений, прокрутка списка."""
import json
import re
from datetime import date, time

import pytest
from django.urls import reverse

from accounts import services
from accounts.models import CoachSettings
from bot import reminders, telegram
from core import timeutil
from notifications.models import Notification

from .test_css import RULES, _selectors

HX = {"HTTP_HX_REQUEST": "true"}
K = Notification.Kind
MON = date(2026, 11, 9)


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    state = {"now": timeutil.local_dt(MON, time(14, 0))}
    monkeypatch.setattr(timeutil, "now_local", lambda: state["now"])

    def set_now(d, t):
        state["now"] = timeutil.local_dt(d, t)
    return set_now


@pytest.fixture(autouse=True)
def sent(monkeypatch):
    messages = []
    monkeypatch.setattr(telegram, "send_message", lambda chat_id, text: messages.append((chat_id, text)) or True)
    return messages


@pytest.fixture
def logged(client, client_user):
    client.force_login(client_user)
    return client


@pytest.fixture
def coach(client, coach_user):
    client.force_login(coach_user)
    return client


def toast(resp):
    return json.loads(resp["HX-Trigger"])["toast"]


def make(user, kind=K.SLOTS_OPENED, text="Открыта запись", actor="", t=time(13, 0), read=False):
    at = timeutil.local_dt(MON, t)
    return Notification.objects.create(user=user, kind=kind, text=text, actor=actor,
                                       created_at=at, read_at=at if read else None)


# ---------- 1. «Написать в WhatsApp» в карточке инструктора ----------

def test_coach_card_has_whatsapp_but_no_call(logged, coach_user):
    html = logged.get(reverse("client_settings")).content.decode()
    # C04: строка «Написать инструктору — Алия, WhatsApp» (макет 12)
    m = re.search(r'<a[^>]*href="https://wa\.me/77019998877"[^>]*>\s*<span>Написать инструктору</span>', html)
    assert m, "нет ссылки WhatsApp"
    link = m.group(0)
    assert 'target="_blank"' in link and 'rel="noopener"' in link
    assert "Позвонить" not in html and "tel:" not in html
    assert "Если нужно изменить данные" not in html


# ---------- 2. своё время утренней сводки ----------

def cs_of(user):
    return CoachSettings.objects.get(user=user)


def test_morning_defaults_and_fifo(coach_user):
    cs = services.coach_settings(coach_user)
    assert cs.morning_options == ["08:00", "09:00", "10:00"]
    assert services.add_morning_time(cs, "7:30") == ("07:30", "08:00")
    cs = cs_of(coach_user)
    assert cs.morning_options == ["09:00", "10:00", "07:30"] and cs.morning_summary_at == "07:30"
    assert services.add_morning_time(cs, "09:00") == ("09:00", None)
    assert cs_of(coach_user).morning_options == ["09:00", "10:00", "07:30"]
    with pytest.raises(ValueError):
        services.add_morning_time(cs, "07:33")
    with pytest.raises(ValueError):
        services.set_morning_time(cs, "08:00")  # вытеснено
    services.set_morning_time(cs, "off")
    assert cs_of(coach_user).morning_summary_at == "off"


def test_morning_custom_via_htmx_toast_and_log(coach, coach_user):
    services.coach_settings(coach_user)
    resp = coach.post(reverse("coach_notify_settings"), {"morning_custom": "07:30"}, **HX)
    assert resp.status_code == 200
    assert toast(resp) == "Добавлено 07:30 вместо 08:00"
    html = resp.content.decode()
    assert 'id="morning-times"' in html
    assert re.search(r'value="07:30"[^>]*aria-pressed="true"', html) and 'value="08:00"' not in html
    assert html.index('value="07:30"') < html.index('value="09:00"') < html.index('value="off"')
    assert cs_of(coach_user).morning_summary_at == "07:30"
    assert Notification.objects.filter(user=coach_user, kind=K.COACH_ACTION,
                                       text="утренняя сводка — в 07:30").exists()
    resp = coach.post(reverse("coach_notify_settings"), {"morning_custom": "09:00"}, **HX)
    assert toast(resp) == "Сводка в 09:00"


def test_morning_custom_bad_time_400(coach, coach_user):
    resp = coach.post(reverse("coach_notify_settings"), {"morning_custom": "07:33"}, **HX)
    assert resp.status_code == 400 and "5 минут" in toast(resp)
    assert services.coach_settings(coach_user).morning_summary_at == "09:00"


def test_morning_pick_added_option(coach, coach_user):
    services.add_morning_time(services.coach_settings(coach_user), "06:15")
    resp = coach.post(reverse("coach_notify_settings"), {"morning_summary_at": "06:15"}, **HX)
    assert resp.status_code == 200 and cs_of(coach_user).morning_summary_at == "06:15"


def test_coach_settings_page_has_clock(coach, coach_user):
    html = coach.get(reverse("coach_settings_page")).content.decode()
    assert "Выбрать своё время" in html
    assert "Можно держать до 3 вариантов — новое время заменит самое старое из них" in html
    assert 'role="dialog"' in html and 'name="morning_custom"' in html
    assert re.search(r'clock__title">\s*Утренняя сводка в', html)
    assert 'hx-target="#morning-times"' in html and "js/clock.js" in html


def test_client_clock_still_remind(logged, client_user):
    html = logged.get(reverse("client_settings")).content.decode()
    assert 'name="remind_custom"' in html and 'hx-target="#remind-times"' in html
    assert re.search(r'clock__title">\s*Напоминать о домашке в', html)


def test_morning_summary_runs_at_custom_time(coach_user, clock):
    services.add_morning_time(services.coach_settings(coach_user), "07:35")
    clock(MON, time(7, 30))
    assert reminders.run(timeutil.now_local())["morning"] == 0
    clock(MON, time(7, 35))
    assert reminders.run(timeutil.now_local())["morning"] == 1


@pytest.mark.django_db(transaction=True)
def test_morning_options_migration_fills_rows():
    from django.db import connection
    from django.db.migrations.executor import MigrationExecutor

    target = [("accounts", "0002_clientprofile_remind_options_and_more")]
    executor = MigrationExecutor(connection)
    executor.migrate(target)
    apps = executor.loader.project_state(target).apps
    User = apps.get_model("accounts", "User")
    CS = apps.get_model("accounts", "CoachSettings")
    for phone, at in (("+77019998877", "10:00"), ("+77019998878", "off")):
        u = User.objects.create(phone=phone, first_name="Алия", last_name="Иванова", role="coach")
        CS.objects.create(user=u, morning_summary_at=at)

    executor = MigrationExecutor(connection)
    executor.loader.build_graph()
    executor.migrate(executor.loader.graph.leaf_nodes())

    rows = {cs.user.phone: cs for cs in CoachSettings.objects.select_related("user")}
    assert rows["+77019998877"].morning_options == ["08:00", "09:00", "10:00"]
    assert rows["+77019998877"].morning_summary_at == "10:00"
    assert rows["+77019998878"].morning_summary_at == "off"


# ---------- 3. очистка уведомлений ----------

def test_client_clear_hides_own_only(logged, client_user, make_client):
    other = make_client(phone="+77020000000")
    mine = [make(client_user), make(client_user, read=True)]
    foreign = make(other)
    html = logged.get(reverse("client_notifications")).content.decode()
    assert "Очистить" in html and "Очистить уведомления?" in html
    assert "Они пропадут из списка. Это нельзя отменить." in html
    resp = logged.post(reverse("notifications_clear"), **HX)
    assert resp.status_code == 200 and toast(resp) == "Уведомления очищены"
    html = resp.content.decode()
    assert "Пока уведомлений нет" in html
    assert 'id="unread-badge"' in html and 'hx-swap-oob="true"' in html
    for n in mine:
        n.refresh_from_db()
        assert n.cleared_at is not None and n.read_at is not None
    foreign.refresh_from_db()
    assert foreign.cleared_at is None and foreign.read_at is None
    assert Notification.objects.count() == 3  # строки не удаляются
    page = logged.get(reverse("client_notifications")).content.decode()
    assert "Пока уведомлений нет" in page and "ab-nav__dot" not in page


def test_clear_requires_post(logged):
    assert logged.get(reverse("notifications_clear")).status_code == 405


def test_coach_clear_by_filter(coach, coach_user):
    hw = make(coach_user, K.HW_UPLOADED, "загрузила ДЗ", "Ольга Петрова")
    booked = make(coach_user, K.CLIENT_BOOKED, "записалась", "Жанар Омарова")
    resp = coach.post(reverse("coach_notifications_clear") + "?f=homework", **HX)
    assert resp.status_code == 200 and toast(resp) == "Уведомления очищены"
    html = resp.content.decode()
    assert "В этом разделе пока пусто" in html
    assert 'id="coach-unread-badge"' in html and 'hx-swap-oob="true"' in html
    hw.refresh_from_db(), booked.refresh_from_db()
    assert hw.cleared_at is not None and booked.cleared_at is None
    html = coach.get(reverse("coach_notifications")).content.decode()
    assert "записалась" in html and "загрузила ДЗ" not in html and "Новых: 1" in html
    coach.post(reverse("coach_notifications_clear") + "?f=all", **HX)
    booked.refresh_from_db()
    assert booked.cleared_at is not None
    assert "Пока уведомлений нет" in coach.get(reverse("coach_notifications")).content.decode()


def test_coach_clear_form_keeps_filter(coach, coach_user):
    make(coach_user, K.HW_UPLOADED, "загрузила ДЗ", "Ольга Петрова")
    html = coach.get(reverse("coach_notifications") + "?f=homework").content.decode()
    assert reverse("coach_notifications_clear") + "?f=homework" in html
    assert "Очистить уведомления?" in html


def test_cleared_hw_reminder_not_resent(make_client, clock):
    c = make_client()
    c.date_joined = timeutil.local_dt(date(2026, 10, 1), time(9, 0))
    c.save()
    clock(MON, time(20, 0))
    assert reminders.run(timeutil.now_local())["hw"] == 1
    Notification.objects.filter(user=c).update(cleared_at=timeutil.now_local(), read_at=timeutil.now_local())
    clock(MON, time(20, 5))
    assert reminders.run(timeutil.now_local())["hw"] == 0


def test_cleared_morning_summary_not_resent(coach, coach_user, clock):
    clock(MON, time(9, 0))
    assert reminders.run(timeutil.now_local())["morning"] == 1
    coach.post(reverse("coach_notifications_clear"), **HX)
    clock(MON, time(9, 5))
    assert reminders.run(timeutil.now_local())["morning"] == 0


def test_context_unread_ignores_cleared(logged, client_user):
    n = make(client_user)
    Notification.objects.filter(pk=n.pk).update(cleared_at=timeutil.now_local())
    html = logged.get(reverse("client_booking")).content.decode()
    assert "ab-nav__dot" not in html


# ---------- 4. прокрутка только списка ----------

def _body(selector):
    return " ".join(b for h, b in RULES if selector in _selectors(h))


def test_scroll_css():
    body = _body(".notif-scroll")
    assert "overflow-y: auto" in body and "overscroll-behavior: contain" in body
    assert "scrollbar-width: none" in body and "min-height: 0" in body
    assert "display: none" in _body(".notif-scroll::-webkit-scrollbar")
    assert "100dvh" in _body(".page-notif .client-main") and "100dvh" in _body(".page-notif .coach-layout")


def test_scroll_markup_client(logged, client_user):
    make(client_user)
    html = logged.get(reverse("client_notifications")).content.decode()
    assert re.search(r'<body class="[^"]*page-notif', html)
    head, scroll = html.index("notif-head"), html.index('class="notif-scroll')
    assert head < scroll < html.index('class="notif ') and html.index("Прочитать все") < scroll


def test_scroll_markup_coach(coach, coach_user):
    make(coach_user, K.HW_UPLOADED, "загрузила ДЗ", "Ольга Петрова")
    html = coach.get(reverse("coach_notifications")).content.decode()
    assert re.search(r'<body class="[^"]*page-notif', html)
    assert "{#" not in html
    scroll = html.index('class="notif-scroll')
    assert html.index("coach-notif__filters") < scroll < html.index("feed-row")
