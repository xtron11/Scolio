"""V02: страницы «Расписание» и «Создать запись» инструктора, удаление окна, лента «Мои действия»."""
import json
from datetime import date, time

import pytest
from django.urls import reverse

from accounts.models import LessonType
from core import timeutil
from notifications.models import Notification
from schedule.models import Booking, Slot, TimeTemplate

SUN = date(2026, 11, 8)
MON = date(2026, 11, 9)
WED = date(2026, 11, 11)
THU = date(2026, 11, 12)
FRI = date(2026, 11, 13)
HX = {"HTTP_HX_REQUEST": "true"}
IND, GRP = LessonType.INDIVIDUAL, LessonType.GROUP


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    state = {"now": timeutil.local_dt(MON, time(10, 0))}
    monkeypatch.setattr(timeutil, "now_local", lambda: state["now"])

    def set_now(t, d=MON):
        state["now"] = timeutil.local_dt(d, t)
    return set_now


def slot(d=MON, start=time(12), end=None, kind=IND):
    end = end or time(start.hour + 1, start.minute)
    return Slot.objects.create(date=d, start_time=start, end_time=end, kind=kind,
                               capacity=2 if kind == GRP else 1)


def book(client, s, status=Booking.Status.ACTIVE):
    return Booking.objects.create(client=client, slot=s, date=s.date, status=status)


def toast(response):
    return json.loads(response["HX-Trigger"])["toast"]


def old_client(make_client, **kw):
    user = make_client(**kw)
    user.date_joined = timeutil.local_dt(date(2026, 10, 1), time(9, 0))
    user.save()
    return user


@pytest.fixture
def coach(client, coach_user):
    client.force_login(coach_user)
    return client


@pytest.fixture
def timur(make_client):
    return make_client(phone="+77010000011", first_name="Тимур", last_name="Нургалиев")


@pytest.fixture
def maria(make_client):
    return make_client(phone="+77010000012", first_name="Мария", last_name="Лим", lesson_type=GRP)


def act(coach, booking, action, **data):
    return coach.post(reverse("coach_booking_action", args=[booking.pk, action]), data, **HX)


def today_html(coach, **params):
    return coach.get(reverse("coach_today"), params).content.decode()


def mine(coach_user):
    """Строки «Вы …» ленты инструктора, новые первыми."""
    return list(Notification.objects.filter(user=coach_user, kind=Notification.Kind.COACH_ACTION)
                .values_list("actor", "text", "read_at"))


def last_action(coach_user):
    rows = mine(coach_user)
    assert rows, "нет строки в «Мои действия»"
    actor, text, read_at = rows[0]
    assert actor == "Вы" and read_at is not None
    return text


# ---------- «Расписание»: полоса дней ----------

def test_strip_shows_today_and_future_days_with_slots(coach, timur):
    slot(d=SUN)
    book(timur, slot(d=WED, start=time(13)))
    slot(d=FRI)
    html = today_html(coach)
    assert "Дни, на которые созданы записи" in html
    assert "Сегодня" in html and "Ср 11" in html and "Пт 13" in html and "Вс 8" not in html
    assert "1 чел." in html and "0 чел." in html
    assert "Сегодня, понедельник 9 ноября" in html
    assert "После начала тренировки приход отмечается сам" in html
    assert "{#" not in html and "#}" not in html  # комментарии шаблона не попадают в страницу


def test_day_param_shows_future_day_via_htmx(coach, timur):
    book(timur, slot(d=WED, start=time(13)))
    response = coach.get(reverse("coach_today"), {"day": WED.isoformat()}, **HX)
    html = response.content.decode()
    assert "<html" not in html and 'id="today-body"' in html
    assert "Среда, 11 ноября" in html and "Тимур Нургалиев" in html and "13:00" in html
    assert "После начала тренировки приход отмечается сам" not in html
    assert "Отметить приход" not in html  # только сегодня
    full = today_html(coach, day=WED.isoformat())
    assert "<html" in full and "Тимур Нургалиев" in full


def test_past_day_param_falls_back_to_today(coach, timur):
    book(timur, slot(d=SUN))
    html = today_html(coach, day=SUN.isoformat())
    assert "Сегодня, понедельник 9 ноября" in html and "Тимур Нургалиев" not in html


def test_action_keeps_selected_day(coach, timur, make_client):
    b = book(timur, slot(d=WED, start=time(13)))
    response = coach.post(reverse("coach_booking_action", args=[b.pk, "cancel"]),
                          {"view_day": WED.isoformat()}, **HX)
    assert "Среда, 11 ноября" in response.content.decode()


# ---------- автоприход и «Не пришёл» ----------

def test_attendance_auto_after_start(coach, timur, clock):
    book(timur, slot(start=time(12)))
    clock(time(11, 59))
    html = today_html(coach)
    assert "Отметить приход" in html and "Пришёл · авто" not in html
    clock(time(12, 1))
    html = today_html(coach)
    assert "Пришёл · авто" in html and "Отметить приход" not in html


def test_no_show_from_menu(coach, timur, clock):
    b = book(timur, slot(start=time(12)))
    assert reverse("coach_booking_action", args=[b.pk, "no_show"]) not in today_html(coach)
    clock(time(12, 10))
    html = today_html(coach)
    assert reverse("coach_booking_action", args=[b.pk, "no_show"]) in html
    response = act(coach, b, "no_show")
    b.refresh_from_db()
    assert b.status == Booking.Status.NO_SHOW
    html = response.content.decode()
    assert "Не пришёл · ждём ДЗ" in html and "Вернуть тренировку" in html
    assert Notification.objects.filter(user=timur, kind=Notification.Kind.NO_SHOW).exists()
    act(coach, b, "restore")
    b.refresh_from_db()
    assert b.status == Booking.Status.ACTIVE


def test_started_slot_cannot_be_booked_by_coach(coach, timur, clock):
    s = slot(start=time(9), end=time(10))
    html = today_html(coach)
    assert f'id="add-{s.pk}"' not in html
    response = coach.post(reverse("coach_slot_book", args=[s.pk]), {"client": timur.pk}, **HX)
    assert toast(response) == "Это время уже прошло — выберите другое"
    assert not Booking.objects.exists()


# ---------- «Ещё не сдали ДЗ сегодня» ----------

def test_waiting_panel_show_all(coach, make_client):
    for i in range(13):
        old_client(make_client, phone=f"+770100003{i:02d}", first_name=f"Имя{i:02d}", last_name="Фамилия")
    html = today_html(coach)
    assert "Показать всех (13)" in html and "Свернуть" in html
    assert all(f"Имя{i:02d} Ф." in html for i in range(13))
    assert "Автоматическое напоминание" not in html and "+9" not in html


def test_waiting_panel_without_toggle_when_few(coach, make_client):
    for i in range(3):
        old_client(make_client, phone=f"+770100004{i:02d}", first_name=f"Имя{i}")
    assert "Показать всех" not in today_html(coach)


# ---------- «Создать запись» ----------

def preview(coach, **data):
    base = {"sent": "1", "days": [THU.isoformat()], "tpl": "custom", "start": "12:00", "end": "16:00",
            "duration": "60", "kind": "individual", "notify": "on"}
    base.update(data)
    return coach.get(reverse("coach_slots_preview"), base).content.decode()


def test_create_page_steps_and_durations(coach, coach_user):
    TimeTemplate.objects.create(coach=coach_user, start_time=time(12), end_time=time(16))
    slot(d=THU)
    html = coach.get(reverse("coach_create_slots")).content.decode()
    for text in ["1. Дни", "2. Шаблон времени", "3. Длительность занятия", "4. Тип по умолчанию",
                 "45 мин", "1 час", "1,5 часа", "Своя", "Например, 105 — это 1 час 45 минут",
                 "точка — на этот день уже есть созданные окна", "12:00–16:00", "+ Свой интервал"]:
        assert text in html, text
    assert html.count("day-pick__dot--on") == 1


def test_custom_duration_105_minutes(coach):
    html = preview(coach, duration="custom", minutes="105")
    assert 'value="12:00"' in html and 'value="13:45"' in html and 'value="15:30"' in html
    assert "1 ч 45 мин" in html and "Будет создано 2 окна: Чт 12" in html
    assert "Время можно поменять у любого окна — длительность пересчитается" in html
    assert "+ Добавить окно" in html and "Сбросить по шаблону" in html


def test_bad_custom_duration_is_an_error(coach):
    html = preview(coach, duration="custom", minutes="300")
    assert "Длительность — от 15 до 240 минут" in html


def test_add_window_appends_after_last(coach):
    html = preview(coach, windows="1", win_start=["12:00"], win_end=["13:00"], win_kind=["individual"],
                   add="1")
    assert 'value="13:00"' in html and 'value="14:00"' in html
    assert "Будет создано 2 окна" in html


def test_edited_windows_are_created(coach, timur):
    response = coach.post(reverse("coach_create_slots"), {
        "sent": "1", "days": [THU.isoformat(), FRI.isoformat()], "tpl": "custom", "start": "12:00", "end": "16:00",
        "duration": "60", "kind": "individual", "notify": "on", "windows": "1",
        "win_start": ["12:00", "14:15"], "win_end": ["13:45", "15:00"], "win_kind": ["individual", "group"]},
        follow=True)
    assert list(Slot.objects.filter(date=THU).values_list("start_time", "end_time", "kind")) == [
        (time(12), time(13, 45), IND), (time(14, 15), time(15), GRP)]
    assert Slot.objects.filter(date=FRI).count() == 2
    assert "Запись создана: 4 окна. Клиенты получили уведомление." in response.content.decode()


def test_overlap_highlighted_and_refused(coach):
    slot(d=THU, start=time(12))
    html = preview(coach, windows="1", win_start=["12:30", "14:00"], win_end=["13:30", "15:00"],
                   win_kind=["individual", "individual"])
    assert "Пересекается с 12:00–13:00" in html
    assert "disabled" in html.split("data-create")[1].split(">")[0]
    clash = preview(coach, windows="1", win_start=["14:00", "14:30"], win_end=["15:00", "15:30"],
                    win_kind=["individual", "individual"])
    assert "Пересекается с 14:30–15:30" in clash and "Пересекается с 14:00–15:00" in clash
    coach.post(reverse("coach_create_slots"), {
        "sent": "1", "days": [THU.isoformat()], "tpl": "custom", "windows": "1", "duration": "60",
        "win_start": ["12:30"], "win_end": ["13:30"], "win_kind": ["individual"]})
    assert Slot.objects.count() == 1


def test_existing_windows_of_picked_days(coach, timur, maria, make_client):
    slot(d=THU, start=time(12))
    booked = slot(d=THU, start=time(13))
    book(timur, booked)
    group = slot(d=THU, start=time(14), end=time(15, 30), kind=GRP)
    other = make_client(phone="+77010000013", first_name="Асель", last_name="Бекова", lesson_type=GRP)
    book(maria, group)
    book(other, group)
    html = preview(coach, start="16:00", end="18:00")
    assert "Уже создано · чт, 12 ноября" in html and "3 окна" in html
    assert "Свободно" in html and "Записан: Тимур Нургалиев" in html
    assert "Записаны: Мария Лим, Асель Бекова" in html
    assert "Удалить окно?" in html
    assert "Вы уверены? На это время записан: <b>Тимур Нургалиев</b>. Запись будет отменена, клиент получит уведомление." in html
    assert "Вы уверены? На это время записаны: <b>Мария Лим, Асель Бекова</b>. Запись будет отменена, клиенты получат уведомление." in html
    assert "Да, удалить" in html and "Отмена" in html


def test_delete_free_and_booked_window(coach, timur):
    free = slot(d=THU, start=time(12))
    r = coach.post(reverse("coach_slot_delete", args=[free.pk]), {"sent": "1", "days": [THU.isoformat()]}, **HX)
    assert toast(r) == "Окно удалено" and not Slot.objects.filter(pk=free.pk).exists()
    assert "Новые окна" in r.content.decode()
    booked = slot(d=THU, start=time(13))
    book(timur, booked)
    coach.post(reverse("coach_slot_delete", args=[booked.pk]), {"days": [THU.isoformat()]}, **HX)
    assert not Slot.objects.exists()
    assert Notification.objects.get(user=timur).text == \
        "Тренировка чт, 12 ноября, 13:00 отменена — пришлите ДЗ за этот день"


def test_delete_started_window_refused(coach):
    running = slot(start=time(9), end=time(10))
    r = coach.post(reverse("coach_slot_delete", args=[running.pk]), **HX)
    assert toast(r) == "Окно уже началось — удалить нельзя" and Slot.objects.filter(pk=running.pk).exists()
    assert coach.get(reverse("coach_slot_delete", args=[running.pk])).status_code == 405


def test_client_cannot_delete_window(client, client_user):
    s = slot(d=THU)
    client.force_login(client_user)
    client.post(reverse("coach_slot_delete", args=[s.pk]))
    assert Slot.objects.filter(pk=s.pk).exists()


# ---------- «Мои действия» ----------

def test_log_create_windows(coach, coach_user):
    coach.post(reverse("coach_create_slots"), {
        "sent": "1", "days": [THU.isoformat()], "tpl": "custom", "start": "12:00", "end": "16:30",
        "duration": "90", "kind": "individual", "notify": "on"})
    assert last_action(coach_user) == \
        "создали 3 окна на чт, 12 ноября (12:00–16:30) и отправили уведомление клиентам"
    coach.post(reverse("coach_create_slots"), {
        "sent": "1", "days": [FRI.isoformat()], "tpl": "custom", "start": "12:00", "end": "13:00",
        "duration": "60", "kind": "individual"})
    assert last_action(coach_user) == "создали 1 окно на пт, 13 ноября (12:00–13:00)"


def test_log_delete_window(coach, coach_user):
    s = slot(d=FRI, start=time(16))
    coach.post(reverse("coach_slot_delete", args=[s.pk]), **HX)
    assert last_action(coach_user) == "удалили окно 16:00 на пт, 13 ноября"


def test_log_booking_actions(coach, coach_user, timur, maria, clock):
    s12, s15 = slot(start=time(12)), slot(start=time(15))
    coach.post(reverse("coach_slot_book", args=[s12.pk]), {"client": timur.pk}, **HX)
    assert last_action(coach_user) == "записали клиента Тимур Нургалиев на пн, 9 ноября, 12:00"
    b = Booking.objects.get(client=timur)
    act(coach, b, "attend")
    assert last_action(coach_user) == "отметили приход клиента Тимур Нургалиев"
    act(coach, b, "attend")
    assert last_action(coach_user) == "сняли отметку прихода клиента Тимур Нургалиев"
    act(coach, b, "move", slot=s15.pk)
    assert last_action(coach_user) == "перенесли клиента Тимур Нургалиев с 12:00 на 15:00 (сегодня)"
    act(coach, b, "cancel")
    assert last_action(coach_user) == \
        "отменили тренировку клиента Тимур Нургалиев пн, 9 ноября, 15:00 — ему отправлен запрос ДЗ"
    act(coach, b, "restore")
    assert last_action(coach_user) == "вернули тренировку клиента Тимур Нургалиев пн, 9 ноября, 15:00"
    act(coach, b, "remove")
    assert last_action(coach_user) == "убрали клиента Тимур Нургалиев с тренировки пн, 9 ноября, 15:00"

    g = slot(start=time(11), kind=GRP)
    mb = book(maria, g)
    clock(time(11, 5))
    act(coach, mb, "no_show")
    assert last_action(coach_user) == "отметили, что Мария Лим не пришла на тренировку пн, 9 ноября, 11:00"


def test_log_move_to_other_day(coach, coach_user, timur):
    b = book(timur, slot(start=time(12)))
    thu = slot(d=THU, start=time(13))
    act(coach, b, "move", slot=thu.pk)
    assert last_action(coach_user) == \
        "перенесли клиента Тимур Нургалиев с пн, 9 ноября, 12:00 на чт, 12 ноября, 13:00"


def test_failed_action_is_not_logged(coach, coach_user, timur):
    s = slot(start=time(9), end=time(10))
    coach.post(reverse("coach_slot_book", args=[s.pk]), {"client": timur.pk}, **HX)
    assert mine(coach_user) == []


def test_log_remind_all_and_templates(coach, coach_user, make_client):
    for i in range(2):
        old_client(make_client, phone=f"+770100005{i:02d}")
    coach.post(reverse("coach_remind_all"), **HX)
    assert last_action(coach_user) == "отправили напоминание о ДЗ 2 клиентам"
    coach.post(reverse("coach_template_create"), {"start": "12:00", "end": "16:00", "tpl": "custom"}, **HX)
    assert last_action(coach_user) == "сохранили шаблон 12:00–16:00"
    t = TimeTemplate.objects.get(coach=coach_user)
    coach.post(reverse("coach_template_delete", args=[t.pk]), **HX)
    assert last_action(coach_user) == "удалили шаблон 12:00–16:00"
