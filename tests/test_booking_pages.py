"""Таск 03: экраны «Запись» (клиент) и «Создать запись» (инструктор)."""
import json
from datetime import date, time

import pytest
from django.urls import reverse

from accounts.models import LessonType
from core import timeutil
from notifications.models import Notification
from schedule import services
from schedule.models import Booking, Slot, TimeTemplate

MON = date(2026, 11, 9)
THU = date(2026, 11, 12)
HX = {"HTTP_HX_REQUEST": "true"}


@pytest.fixture
def clock(monkeypatch):
    state = {"now": timeutil.local_dt(MON, time(10, 0))}
    monkeypatch.setattr(timeutil, "now_local", lambda: state["now"])

    def set_now(d, t):
        state["now"] = timeutil.local_dt(d, t)
    return set_now


@pytest.fixture(autouse=True)
def _clock(clock):
    return clock


def slot(d=THU, start=time(12), end=time(13), kind=LessonType.INDIVIDUAL):
    return Slot.objects.create(date=d, start_time=start, end_time=end, kind=kind,
                               capacity=2 if kind == LessonType.GROUP else 1)


def toast(response):
    return json.loads(response["HX-Trigger"])["toast"]


@pytest.fixture
def me(make_client):
    return make_client()


@pytest.fixture
def logged(client, me):
    client.force_login(me)
    return client


@pytest.fixture
def other(make_client):
    return make_client(phone="+77012223344", first_name="Дана", last_name="Ким")


def page(c, day=THU, **extra):
    return c.get(reverse("client_booking"), {"day": day.isoformat()}, **extra).content.decode()


# ---------- клиент ----------

def test_day_shows_only_own_kind_and_statuses(logged, other):
    slot(start=time(12), end=time(13))
    busy = slot(start=time(14), end=time(15))
    slot(start=time(16), end=time(17), kind=LessonType.GROUP)
    services.book(other, busy.pk)
    html = page(logged)
    assert "Четверг, 12 ноября" in html
    assert "12:00–13:00" in html and "60 мин" in html and "Записаться" in html
    assert "14:00–15:00" in html and "Занято" in html
    assert "16:00–17:00" not in html  # групповое окно индивидуальному клиенту не показывается
    assert "мест" not in html  # число мест не показывается
    # шторка подтверждения (макет 08) с правилом отмены
    assert "Записаться на тренировку?" in html
    assert "до 13:00 · индивидуальная" in html
    assert "Отменить можно до 23:59 в среду, 11 ноября." in html
    assert "В этот день домашку присылать не нужно." in html
    assert "Выбрать другое время" in html


def test_book_via_htmx_shows_toast_and_mine(logged, me):
    s = slot()
    r = logged.post(reverse("client_book", args=[s.pk]) + "?day=2026-11-12", **HX)
    assert r.status_code == 200
    assert toast(r) == "Вы записаны: Чт, 12 ноября, 12:00. Напомним накануне."
    html = r.content.decode()
    assert "Вы записаны" in html and "60 мин · ваша тренировка" not in html
    assert "Ваша ближайшая тренировка" in html and "Все записи (1)" in html
    assert "Четверг, 12 ноября" in html and "отменить можно до 23:59 11 ноября" in html
    assert Booking.objects.get(client=me).slot == s


def test_second_slot_same_day_blocked_with_hint(logged, me):
    a, b = slot(), slot(start=time(14), end=time(15))
    services.book(me, a.pk)
    html = page(logged)
    assert "Недоступно" in html
    assert "В один день можно записаться только на одну тренировку." in html
    assert "На четверг вы уже записаны" in html
    assert "Чтобы выбрать другое время, отмените запись на 12:00" in html
    assert f'href="{reverse("client_bookings")}">Мои записи</a>' in html
    assert 'data-pick-bar' in html  # плашка выбора остаётся скрытой — своя янтарная рядом
    r = logged.post(reverse("client_book", args=[b.pk]), **HX)
    assert Booking.objects.filter(client=me).count() == 1
    assert "только один раз" in toast(r)


def test_taken_while_sheet_open(logged, other):
    s = slot()
    page(logged)  # шторка открыта
    services.book(other, s.pk)
    r = logged.post(reverse("client_book", args=[s.pk]) + "?day=2026-11-12", **HX)
    assert toast(r) == "Это время только что заняли — выберите другое"
    assert "Занято" in r.content.decode()


def test_foreign_kind_post_refused(logged, me):
    s = slot(kind=LessonType.GROUP)
    r = logged.post(reverse("client_book", args=[s.pk]), **HX)
    assert r.status_code == 200 and not Booking.objects.exists()
    assert toast(r)


def test_cancel_with_sheet_and_toast(logged, me):
    b = services.book(me, slot().pk)
    html = page(logged)
    assert "Отменить запись?" in html and "Да, отменить" in html and "Не отменять" in html
    r = logged.post(reverse("client_cancel", args=[b.pk]), **HX)
    assert toast(r) == "Запись на Чт, 12 ноября отменена"
    assert "Ваша ближайшая тренировка" not in r.content.decode()  # записей нет — блок скрыт


def test_training_today_cannot_cancel(logged, me, clock):
    b = services.book(me, slot(d=MON, start=time(12), end=time(13)).pk)
    html = page(logged, day=MON)
    assert "Сегодня, понедельник" in html and "отменить уже нельзя" in html
    assert f'data-sheet-open="cancel-{b.pk}"' not in html
    r = logged.post(reverse("client_cancel", args=[b.pk]), **HX)
    assert toast(r) == "Тренировка сегодня — отменить уже нельзя"
    b.refresh_from_db()
    assert b.status == "active"


def test_today_rule_in_sheet(logged):
    slot(d=MON, start=time(15), end=time(16))
    assert "Тренировка сегодня — после записи отменить её уже будет нельзя." in page(logged, day=MON)


def test_strip_marks_only_own_bookings_empty_day_and_weeks(logged, me):
    free = slot(d=date(2026, 11, 10))
    slot(d=date(2026, 11, 11))
    html = page(logged, day=MON)
    assert "bk-day__dot" not in html  # свободные окна точки не дают — только свои записи
    services.book(me, free.pk)
    html = page(logged, day=MON)
    assert html.count("bk-day__dot") == 1 and 'aria-label="Вт 10, есть запись"' in html
    assert 'aria-label="Ср 11"' in html
    assert "В этот день окон нет" in html
    assert "Ближайшие свободные — в среду, 11 ноября" in html
    assert "Показать среду" in html and "?day=2026-11-11" in html
    # листание: дальше 4 недель не уходит, в прошлое — тоже
    far = page(logged, day=date(2027, 1, 1))
    assert "Воскресенье, 6 декабря" in far  # последний день 4-й недели (Пн–Вс)
    assert "Следующая неделя\" disabled" in far
    past = page(logged, day=date(2026, 11, 1))
    assert "Понедельник, 9 ноября" in past and "Предыдущая неделя\" disabled" in past


def test_htmx_get_returns_board_only(logged):
    html = page(logged, **HX)
    assert 'id="booking-board"' in html and "Привет," not in html


def test_coach_cannot_book(client, coach_user):
    client.force_login(coach_user)
    r = client.post(reverse("client_book", args=[slot().pk]))
    assert r.status_code == 302 and not Booking.objects.exists()


# ---------- инструктор ----------

@pytest.fixture
def coach(client, coach_user):
    client.force_login(coach_user)
    return client


def wins(*items):
    """Поля окон формы «Создать запись»: wins(("12:00", "13:00", "individual"), …)."""
    return {"windows": "1", "win_start": [w[0] for w in items], "win_end": [w[1] for w in items],
            "win_kind": [w[2] for w in items]}


def test_create_page_renders(coach, coach_user):
    TimeTemplate.objects.create(coach=coach_user, start_time=time(12), end_time=time(16))
    html = coach.get(reverse("coach_create_slots")).content.decode()
    assert "Создать запись" in html and "Дни" in html and "Окна на каждый день" in html
    assert "12:00–16:00" in html and "12:00–13:00" in html and "15:00–16:00" in html
    assert "45 мин" not in html and "1,5 часа" not in html and "+ Свой интервал" not in html
    assert "Выберите дни" in html
    assert "Сообщить клиентам о новых окнах" in html
    assert html.count('name="days"') == 14


def test_preview_does_not_send_csrf_token_in_url(coach):
    """Предпросмотр — GET формы: токен CSRF не должен попадать в адрес /coach/slots/preview/."""
    import re
    html = coach.get(reverse("coach_create_slots")).content.decode()
    form = re.search(r'<form id="slots-form"[^>]*>', html).group(0)
    assert reverse("coach_slots_preview") in form
    params = re.search(r'hx-params="([^"]*)"', form)
    assert params and params.group(1).startswith("not ") and "csrfmiddlewaretoken" in params.group(1)


def test_preview_existing_conflict_and_counts(coach):
    slot(d=THU, start=time(13), end=time(14))
    query = {"sent": "1", "days": ["2026-11-12"], "notify": "on",
             **wins(("12:00", "13:00", "individual"), ("13:00", "14:00", "individual"))}
    html = coach.get(reverse("coach_slots_preview"), query).content.decode()
    assert "Пересекается с 13:00–14:00" in html and "2 окна" in html and "на 1 день" in html
    query["days"] = ["2026-11-13", "2026-11-14"]
    html = coach.get(reverse("coach_slots_preview"), query).content.decode()
    assert "Пересекается" not in html and "4 окна" in html and "на 2 дня" in html


def test_preview_interval_error(coach):
    html = coach.get(reverse("coach_slots_preview"), {
        "sent": "1", "days": ["2026-11-12"], **wins(("16:00", "12:00", "individual"))}).content.decode()
    assert "Конец должен быть позже начала" in html and "disabled" in html.split("data-create")[1].split(">")[0]


def test_create_with_kinds_and_notify(coach, me, make_client):
    g = make_client(phone="+77050000001", first_name="Гр", last_name="Группа", lesson_type=LessonType.GROUP)
    r = coach.post(reverse("coach_create_slots"), {
        "sent": "1", "days": ["2026-11-12"], "notify": "on",
        **wins(("12:00", "13:00", "individual"), ("13:00", "14:00", "group"))}, follow=True)
    assert list(Slot.objects.values_list("start_time", "kind", "capacity")) == [
        (time(12), "individual", 1), (time(13), "group", 2)]
    html = r.content.decode()
    assert "Создано 2 окна" in html and "Четверг 12 ноября" in html and "12:00–14:00" in html
    assert "Клиенты получили уведомление" in html
    assert Notification.objects.get(user=me).text == "Открыта запись на 12 ноября."
    assert Notification.objects.get(user=g).kind == "slots_opened"


def test_create_without_notify(coach, me):
    r = coach.post(reverse("coach_create_slots"), {
        "sent": "1", "days": ["2026-11-12"], **wins(("12:00", "13:00", "individual"))}, follow=True)
    assert Slot.objects.count() == 1 and not Notification.objects.filter(user=me).exists()
    assert "Клиенты получили уведомление" not in r.content.decode()


def test_templates_save_and_delete(coach, coach_user):
    r = coach.post(reverse("coach_template_create"), {
        "sent": "1", **wins(("09:00", "10:00", "individual"), ("10:00", "12:00", "group"))}, **HX)
    t = TimeTemplate.objects.get(coach=coach_user)
    assert (t.start_time, t.end_time) == (time(9), time(12)) and len(t.windows) == 2
    assert "09:00–12:00 · своё" in r.content.decode() and toast(r) == "Шаблон сохранён"
    bad = coach.post(reverse("coach_template_create"), {"sent": "1", **wins(("12:00", "09:00", "individual"))},
                     **HX)
    assert toast(bad) == "Конец должен быть позже начала" and TimeTemplate.objects.count() == 1
    coach.post(reverse("coach_template_delete", args=[t.pk]), **HX)
    assert not TimeTemplate.objects.exists()


def test_client_cannot_open_coach_slots(logged):
    assert logged.get(reverse("coach_create_slots")).status_code == 302
    assert logged.post(reverse("coach_template_create"), {"start": "09:00", "end": "12:00"}).status_code == 302


def test_empty_day_without_any_free_window_has_no_button(logged):
    html = page(logged, day=MON)
    assert "В этот день окон нет" in html and "Свободных окон пока нет" in html
    assert "Показать" not in html


def test_unavail_bar_for_today_booking_says_cannot_cancel(logged, me, clock):
    s = slot(d=MON, start=time(15), end=time(16))
    services.book(me, s.pk)
    html = page(logged, day=MON)
    assert "На сегодня вы уже записаны" in html
    assert "Тренировка сегодня — отменить её уже нельзя" in html
    assert "отмените запись на" not in html


def test_unavail_bar_absent_without_own_booking(logged):
    slot()
    html = page(logged)
    assert "вы уже записаны" not in html and "В один день можно" not in html
