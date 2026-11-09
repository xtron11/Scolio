"""Таск 06: экран «Сегодня» инструктора — плитки, действия с записями, очередь, напоминание всем."""
import json
from datetime import date, time

import pytest
from django.urls import reverse

from accounts.models import LessonType
from core import timeutil
from homework.models import Homework
from notifications.models import Notification
from schedule.models import Booking, Slot

MON = date(2026, 11, 9)
TUE = date(2026, 11, 10)
HX = {"HTTP_HX_REQUEST": "true"}
DONE = "Готово — клиент получит уведомление"


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    monkeypatch.setattr(timeutil, "now_local", lambda: timeutil.local_dt(MON, time(10, 0)))


def slot(d=MON, start=time(12), kind=LessonType.INDIVIDUAL):
    return Slot.objects.create(date=d, start_time=start, end_time=time(start.hour + 1), kind=kind,
                               capacity=2 if kind == LessonType.GROUP else 1)


def book(client, s):
    return Booking.objects.create(client=client, slot=s, date=s.date)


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


def act(coach, booking, action, **data):
    return coach.post(reverse("coach_booking_action", args=[booking.pk, action]), data, **HX)


def test_today_requires_coach(client, client_user):
    client.force_login(client_user)
    assert client.get(reverse("coach_today")).status_code == 302


def test_today_shows_tiles_schedule_and_people(coach, make_client):
    a = old_client(make_client, phone="+77010000001")
    b = old_client(make_client, phone="+77010000002", first_name="Дана", last_name="Касымова",
                   lesson_type=LessonType.GROUP)
    book(a, slot(start=time(12)))
    group = slot(start=time(13), kind=LessonType.GROUP)
    book(b, group)
    slot(start=time(14))
    html = coach.get(reverse("coach_today")).content.decode()
    for text in ["Тренировок сегодня", "2 клиента · свободных окон: 2", "ДЗ ждут проверки", "Сдали ДЗ сегодня",
                 "Сдают ДЗ за 7 дней", "Расписание", "Дни, на которые созданы записи", "Группа · 1 из 2", "Индивидуальная",
                 "Айгерим Сапарова", "Дана Касымова", "Никто не записан", "Отметить приход", "+ Записать клиента",
                 "Понедельник, 9 ноября", "Доброе утро, Алия"]:
        assert text in html, text


def test_attend_toggles_without_notification(coach, client_user):
    booking = book(client_user, slot())
    response = act(coach, booking, "attend")
    booking.refresh_from_db()
    assert booking.attended and "Пришёл ✓" in response.content.decode()
    assert not Notification.objects.filter(user=client_user).exists()
    act(coach, booking, "attend")
    booking.refresh_from_db()
    assert not booking.attended


def test_cancel_strikes_row_and_notifies(coach, client_user):
    booking = book(client_user, slot())
    response = act(coach, booking, "cancel")
    booking.refresh_from_db()
    assert booking.status == Booking.Status.CANCELLED_BY_COACH
    assert toast(response) == DONE
    html = response.content.decode()
    assert "Отменено · ждём ДЗ" in html and "Вернуть тренировку" in html
    assert Notification.objects.filter(user=client_user, kind="cancelled_by_coach").exists()


def test_restore_returns_active_and_notifies(coach, client_user):
    booking = book(client_user, slot())
    act(coach, booking, "cancel")
    response = act(coach, booking, "restore")
    booking.refresh_from_db()
    assert booking.status == Booking.Status.ACTIVE and toast(response) == DONE


def test_restore_refused_when_place_taken_shows_service_message(coach, make_client):
    first, second = make_client(phone="+77010000001"), make_client(phone="+77010000002")
    s = slot()
    b1 = book(first, s)
    act(coach, b1, "cancel")
    book(second, s)
    response = act(coach, b1, "restore")
    b1.refresh_from_db()
    assert b1.status == Booking.Status.CANCELLED_BY_COACH
    assert toast(response) == "В этом окне нет свободного места"


def test_remove_hides_row_and_notifies(coach, client_user):
    booking = book(client_user, slot())
    response = act(coach, booking, "remove")
    booking.refresh_from_db()
    assert booking.status == Booking.Status.REMOVED_BY_COACH
    assert "person__name" not in response.content.decode()
    assert Notification.objects.filter(user=client_user, kind="removed").exists()


def test_move_to_other_slot_same_day(coach, client_user):
    booking = book(client_user, slot(start=time(12)))
    target = slot(start=time(15))
    response = act(coach, booking, "move", slot=target.pk)
    booking.refresh_from_db()
    assert booking.slot_id == target.pk and toast(response) == DONE
    assert Notification.objects.filter(user=client_user, kind="moved").exists()


def test_menu_offers_only_same_kind_free_slots(coach, client_user, make_client):
    booking = book(client_user, slot(start=time(12)))
    slot(start=time(14))
    slot(start=time(16), kind=LessonType.GROUP)
    full = slot(start=time(15))
    book(make_client(phone="+77015550000"), full)
    html = coach.get(reverse("coach_today")).content.decode()
    menu = html.split(f'id="menu-{booking.pk}"')[1].split("Другой день")[0]
    assert "14:00–15:00" in menu and "Другой день…" in html
    assert "16:00–17:00" not in menu and "15:00–16:00" not in menu


def test_move_to_other_day_via_targets_fragment(coach, client_user):
    booking = book(client_user, slot())
    tomorrow = slot(d=TUE, start=time(13))
    response = coach.get(reverse("coach_move_targets", args=[booking.pk]), {"day": TUE.isoformat()}, **HX)
    html = response.content.decode()
    assert "13:00–14:00" in html and f'"slot": "{tomorrow.pk}"' in html
    act(coach, booking, "move", slot=tomorrow.pk)
    booking.refresh_from_db()
    assert booking.date == TUE


def test_move_targets_empty_day_message(coach, client_user):
    booking = book(client_user, slot())
    response = coach.get(reverse("coach_move_targets", args=[booking.pk]), {"day": TUE.isoformat()}, **HX)
    assert "нет подходящих окон" in response.content.decode()


def test_add_client_lists_matching_unbooked_clients_and_books(coach, make_client):
    fit = make_client(phone="+77010000001", first_name="Нурлан", last_name="Ахметов")
    make_client(phone="+77010000002", first_name="Групповая", last_name="Дана", lesson_type=LessonType.GROUP)
    busy = make_client(phone="+77010000003", first_name="Занят", last_name="Уже")
    book(busy, slot(start=time(11)))
    target = slot(start=time(15))
    html = coach.get(reverse("coach_today")).content.decode()
    panel = html.split(f'id="add-{target.pk}"')[1].split("</div>")[0]
    assert "Нурлан Ахметов" in panel and "Дана Групповая" not in panel and "Занят Уже" not in panel
    response = coach.post(reverse("coach_slot_book", args=[target.pk]), {"client": fit.pk}, **HX)
    assert Booking.objects.filter(client=fit, slot=target, status="active").exists()
    assert toast(response) == DONE
    assert Notification.objects.filter(user=fit, kind="booked").exists()


def test_add_client_without_candidates_message(coach):
    slot()
    assert "Нет свободных клиентов подходящего типа" in coach.get(reverse("coach_today")).content.decode()


def test_full_slot_has_no_add_button(coach, client_user):
    book(client_user, slot())
    assert "+ Записать клиента" not in coach.get(reverse("coach_today")).content.decode()


def test_unknown_action_is_404_and_get_not_allowed(coach, client_user):
    booking = book(client_user, slot())
    assert act(coach, booking, "explode").status_code == 404
    assert coach.get(reverse("coach_booking_action", args=[booking.pk, "cancel"])).status_code == 405


def test_actions_forbidden_for_client(client, client_user):
    booking = book(client_user, slot())
    client.force_login(client_user)
    client.post(reverse("coach_booking_action", args=[booking.pk, "cancel"]))
    booking.refresh_from_db()
    assert booking.status == Booking.Status.ACTIVE


def test_queue_shows_first_three_and_total(coach, make_client):
    for i in range(4):
        u = make_client(phone=f"+7701000010{i}", first_name=f"Клиент{i}")
        Homework.objects.create(client=u, date=MON, drive_file_id=f"f{i}", duration_sec=192,
                                uploaded_at=timeutil.local_dt(MON, time(9, 48)))
    html = coach.get(reverse("coach_today")).content.decode()
    assert "Все 4 →" in html and "3:12 · 12 мин" in html
    assert html.count('class="queue-row"') == 3


def test_not_submitted_panel_excludes_trainees_and_collapses(coach, make_client):
    for i in range(6):
        old_client(make_client, phone=f"+7701000020{i}", first_name=f"Имя{i}", last_name="Фамилия")
    trainee = old_client(make_client, phone="+77010000299", first_name="Тренер", last_name="Тренируется")
    book(trainee, slot())
    html = coach.get(reverse("coach_today")).content.decode()
    assert "6 человек" in html and "Показать всех (6)" in html
    assert "Имя0 Ф." in html and "Имя5 Ф." in html and "Тренер Т." not in html
    assert "Автоматическое напоминание" not in html


def test_remind_all_sends_and_updates_panel(coach, make_client):
    users = [old_client(make_client, phone=f"+7701000030{i}") for i in range(3)]
    response = coach.post(reverse("coach_remind_all"), **HX)
    assert toast(response) == "Напоминание отправлено 3 клиентам"
    assert all(Notification.objects.filter(user=u, kind="hw_reminder").exists() for u in users)
    html = response.content.decode()
    assert "Напоминание отправлено 3 клиентам" in html and "Напомнить всем сейчас" not in html


def test_remind_all_singular(coach, make_client):
    old_client(make_client)
    assert toast(coach.post(reverse("coach_remind_all"), **HX)) == "Напоминание отправлено 1 клиенту"


# ---------- F1: число запросов не растёт с числом клиентов ----------

def _fill_day(make_client, n_clients, prefix):
    clients = [old_client(make_client, phone=f"+77{prefix}{i:08d}", last_name=f"Клиент{i:02d}",
                          lesson_type=LessonType.GROUP if i % 2 else LessonType.INDIVIDUAL)
               for i in range(n_clients)]
    return clients


def _get_today_queries(coach):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    with CaptureQueriesContext(connection) as ctx:
        assert coach.get(reverse("coach_today")).status_code == 200
    return len(ctx.captured_queries)


def test_today_queries_do_not_grow_with_clients(coach, make_client, django_assert_max_num_queries):
    ind, grp = slot(start=time(9)), slot(start=time(12), kind=LessonType.GROUP)
    slot(start=time(15))  # пустое окно — кандидаты на запись
    first = _fill_day(make_client, 5, "0")
    book(first[0], ind)
    book(first[1], grp)
    Homework.objects.create(client=first[4], date=MON, drive_file_id="f-0", duration_sec=60)
    few = _get_today_queries(coach)
    # ещё 25 клиентов: сдали ДЗ, не сдали, в очереди на проверку
    more = _fill_day(make_client, 25, "1")
    for c in more[:10]:
        Homework.objects.create(client=c, date=MON, drive_file_id=f"f-{c.pk}", duration_sec=60)
    book(more[1], grp)  # вторая запись в группе — свои цели переноса
    with django_assert_max_num_queries(few):
        coach.get(reverse("coach_today"))


def test_remind_all_double_press_does_not_duplicate(coach, make_client):
    users = [old_client(make_client, phone=f"+7701000030{i}") for i in range(2)]
    coach.post(reverse("coach_remind_all"), **HX)
    coach.post(reverse("coach_remind_all"), **HX)
    assert [Notification.objects.filter(user=u, kind="hw_reminder").count() for u in users] == [1, 1]
