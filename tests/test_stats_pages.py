"""Таск 05: экраны «Прогресс» клиента и «Клиенты и статистика» инструктора."""
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest
from django.urls import reverse

from accounts.models import LessonType
from core import timeutil
from homework.models import Homework
from schedule.models import Booking, Slot

TZ = ZoneInfo("Asia/Almaty")
TODAY = date(2026, 11, 9)


def day(n):
    return TODAY - timedelta(days=n)


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    monkeypatch.setattr(timeutil, "now_local", lambda: timeutil.local_dt(TODAY, time(14, 0)))


def joined(user, d):
    user.date_joined = datetime(d.year, d.month, d.day, 9, 0, tzinfo=TZ)
    user.save()
    return user


def hw(user, d):
    return Homework.objects.create(client=user, date=d, drive_file_id="f", duration_sec=30)


def train(user, d, kind=LessonType.INDIVIDUAL):
    slot = Slot.objects.create(date=d, start_time=time(12), end_time=time(13), kind=kind, capacity=1)
    return Booking.objects.create(client=user, slot=slot, date=d)


@pytest.fixture
def me(client_user):
    return joined(client_user, date(2026, 8, 20))


@pytest.fixture
def progress(client, me):
    client.force_login(me)
    return lambda **params: client.get(reverse("client_progress"), params)


# ---------- клиент ----------

def test_progress_requires_client_role(client, coach_user):
    client.force_login(coach_user)
    assert client.get(reverse("client_progress")).status_code == 302


def test_streak_zero_prompts_to_start(progress):
    html = progress().content.decode()
    assert "Начните серию сегодня" in html
    assert "дней подряд" in html and "Мой прогресс" not in html


def test_streak_card_record_and_distance_to_record(progress, me):
    for n in (10, 11, 12, 13, 14, 15, 16):  # рекорд 7 дней
        hw(me, day(n))
    for n in (1, 2, 3, 4, 5):               # сейчас 5
        hw(me, day(n))
    html = progress().content.decode()
    assert "Ещё 2 — и новый рекорд" in html and 'class="pr-streak__num">5<' in html
    hw(me, day(6))
    hw(me, TODAY)
    assert "Это ваш рекорд!" in progress().content.decode()


def test_streak_card_unit_follows_the_number(progress, me):
    hw(me, TODAY)
    assert "день подряд" in progress().content.decode()
    for n in (1, 2):
        hw(me, day(n))
    assert "дня подряд" in progress().content.decode()


def test_streak_card_has_seven_bars_by_status(progress, me):
    hw(me, day(1))
    train(me, day(2))
    html = progress().content.decode()
    assert html.count('class="pr-streak__bar ') == 7
    assert "pr-streak__bar--hw_done" in html and "pr-streak__bar--training" in html
    assert "pr-streak__bar--missed" in html and "pr-streak__bar--today is-today" in html
    assert 'aria-label="Последние 7 дней: засчитано 2 из 7"' in html


def test_streak_chart_label_when_all_counted(progress, me):
    for n in range(0, 7):
        hw(me, day(n))
    assert 'aria-label="Последние 7 дней: все засчитаны"' in progress().content.decode()


def test_current_month_tiles_and_calendar(progress, me):
    hw(me, day(1))
    hw(me, day(2))
    train(me, day(3))
    html = progress().content.decode()
    assert ">Ноябрь<" in html and "Выбрать период" in html
    assert "Ноябрь, по сегодняшний день" in html
    assert 'pr-tile__num">2 из 7<' in html and "ДЗ сдано" in html  # hw_ratio: 2 сдано из 7 нужных дней
    assert 'pr-tile__num">1<' in html and ">тренировка<" in html
    assert 'pr-tile__num">5<' in html and ">пропусков<" in html
    assert html.count('class="pr-cal"') == 1 and 'aria-label="Ноябрь 2026"' in html


def test_tiles_plural_forms(progress, me):
    train(me, day(1))
    train(me, day(2))
    for n in (3, 4, 5, 6, 7):
        hw(me, day(n))
    html = progress().content.decode()
    assert ">тренировки<" in html and ">пропуск<" in html  # 2 тренировки, 1 пропуск (1 ноября)


def test_calendar_days_have_screen_reader_labels(progress, me):
    hw(me, day(1))
    train(me, day(3))
    html = progress().content.decode()
    assert 'aria-label="8 ноября, ДЗ сдано"' in html
    assert 'aria-label="6 ноября, тренировка"' in html
    assert 'aria-label="3 ноября, пропуск"' in html
    assert 'aria-label="9 ноября, сегодня"' in html
    assert 'aria-label="10 ноября"' in html


def test_calendar_today_label_names_status_when_done(progress, me):
    hw(me, TODAY)
    assert 'aria-label="9 ноября, сегодня, ДЗ сдано"' in progress().content.decode()


def test_range_mode_shows_calendar_per_month(progress, me):
    html = progress(mode="range", **{"from": "2026-08", "to": "2026-10"}).content.decode()
    assert html.count('class="pr-cal"') == 3
    assert "Итого за август — октябрь" in html
    assert "Август 2026" in html and "Сентябрь 2026" in html and "Октябрь 2026" in html


def test_range_limits_to_account_creation_and_current_month(progress):
    html = progress(mode="range", **{"from": "2026-01", "to": "2027-05"}).content.decode()
    assert html.count('class="pr-cal"') == 4      # август (месяц создания) … ноябрь
    assert "Август 2026" in html and "Ноябрь 2026" in html
    assert "Январь 2026" not in html and "Декабрь 2026" not in html


def test_range_limited_to_twelve_months(client, make_client):
    old = joined(make_client(), date(2024, 1, 5))
    client.force_login(old)
    html = client.get(reverse("client_progress"), {"mode": "range", "from": "2025-01", "to": "2026-11"}).content.decode()
    assert html.count('class="pr-cal"') == 12
    assert "Декабрь 2025" in html and "Ноябрь 2025" not in html


def test_range_swaps_reversed_months(progress):
    html = progress(mode="range", **{"from": "2026-10", "to": "2026-09"}).content.decode()
    assert html.count('class="pr-cal"') == 2


def test_progress_htmx_returns_only_the_view(client, me):
    client.force_login(me)
    resp = client.get(reverse("client_progress"), {"mode": "range"}, HTTP_HX_REQUEST="true")
    html = resp.content.decode()
    assert 'id="progress-view"' in html and "<html" not in html and "pr-streak__num" not in html



# ---------- инструктор ----------

@pytest.fixture
def coach(client, coach_user):
    client.force_login(coach_user)
    return coach_user


@pytest.fixture
def team(make_client):
    a = joined(make_client("+77010000001", first_name="Асель", last_name="Бекова",
                           lesson_type=LessonType.GROUP), date(2026, 10, 1))
    b = joined(make_client("+77010000002", first_name="Дана", last_name="Касымова"), date(2026, 10, 1))
    for n in range(1, 8):
        hw(a, day(n))
    hw(b, day(1))
    return a, b


def table(client, **params):
    return client.get(reverse("coach_clients_table"), params, HTTP_HX_REQUEST="true").content.decode()


def test_clients_page_keeps_add_sheet_and_client_card_link(client, coach, team):
    html = client.get(reverse("coach_clients")).content.decode()
    assert "Добавить клиента" in html and "Новый клиент" in html and "Сгенерировать" in html
    assert reverse("coach_client_edit", args=[team[0].pk]) in html
    assert "2 клиента" in html and "1 индивидуальных, 1 в группах" in html
    assert "Только отстающие" in html and "Поиск по имени или телефону" in html
    assert "ДЗ за 30 дней" in html and "Последнее ДЗ" in html


def test_clients_page_is_coach_only(client, client_user):
    client.force_login(client_user)
    assert client.get(reverse("coach_clients")).status_code == 302
    assert client.get(reverse("coach_clients_table")).status_code == 302


def test_table_fragment_filters_and_sorting(client, coach, team):
    html = table(client, period="7")
    assert "ДЗ за 7 дней" in html
    assert html.index("Бекова Асель") < html.index("Касымова Дана")       # по умолчанию: ДЗ по убыванию
    assert "6 из 6" in html and "1 из 6" in html and "вчера" in html
    assert 'class="bar__fill bar__fill--low" style="width: 17%"' in html   # < 50% — оранжевая полоска
    assert "Касымова Дана" not in table(client, type="group")
    assert "Бекова Асель" not in table(client, low="1", period="7")
    assert "Бекова Асель" not in table(client, q="касым")
    assert "Касымова Дана" in table(client, q="+7 701 000 00 02")


def test_table_sort_reverses_on_second_click(client, coach, team):
    asc = table(client, sort="name", dir="asc")
    desc = table(client, sort="name", dir="desc")
    assert asc.index("Бекова") < asc.index("Касымова")
    assert desc.index("Касымова") < desc.index("Бекова")
    # заголовок активной колонки предлагает обратный порядок, у остальных — порядок по умолчанию
    assert 'aria-sort="ascending"' in asc and '"sort": "name", "dir": "desc"' in asc
    assert 'aria-sort="descending"' in desc and '"sort": "name", "dir": "asc"' in desc
    assert '"sort": "streak", "dir": "desc"' in asc


def test_table_fragment_syncs_sort_state(client, coach, team):
    html = table(client, sort="streak", dir="asc")
    assert 'id="clients-sort" value="streak" hx-swap-oob="true"' in html
    assert 'id="clients-dir" value="asc" hx-swap-oob="true"' in html


def test_table_empty(client, coach, team):
    assert "Никого не нашли" in table(client, q="нет такого")


def test_toggle_type_changes_only_profile_and_keeps_bookings(client, coach, team):
    a, b = team
    booking = train(b, day(-3))
    resp = client.post(reverse("coach_client_toggle_type", args=[b.pk]), {"period": "7", "type": "all"},
                       HTTP_HX_REQUEST="true")
    assert resp.status_code == 200
    b.profile.refresh_from_db()
    assert b.profile.lesson_type == LessonType.GROUP
    booking.refresh_from_db()
    assert booking.status == Booking.Status.ACTIVE and booking.slot.kind == LessonType.INDIVIDUAL
    assert "HX-Trigger" in resp and "Касымова Дана" in resp.content.decode()
    client.post(reverse("coach_client_toggle_type", args=[b.pk]))
    b.profile.refresh_from_db()
    assert b.profile.lesson_type == LessonType.INDIVIDUAL


def test_toggle_type_requires_post_and_coach(client, coach, client_user):
    assert client.get(reverse("coach_client_toggle_type", args=[client_user.pk])).status_code == 405
    client.force_login(client_user)
    client.post(reverse("coach_client_toggle_type", args=[client_user.pk]))
    client_user.profile.refresh_from_db()
    assert client_user.profile.lesson_type == LessonType.INDIVIDUAL


def test_toggle_type_unknown_client_404(client, coach):
    assert client.post(reverse("coach_client_toggle_type", args=[coach.pk])).status_code == 404
