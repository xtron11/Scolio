"""Экран «Сегодня» инструктора (T03: доска C1-today) — окна дня, действия с записями, плашка «не сдали ДЗ»."""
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


def test_today_shows_week_rows_and_people(coach, make_client):
    a = old_client(make_client, phone="+77010000001")
    b = old_client(make_client, phone="+77010000002", first_name="Дана", last_name="Касымова",
                   lesson_type=LessonType.GROUP)
    book(a, slot(start=time(12)))
    group = slot(start=time(13), kind=LessonType.GROUP)
    book(b, group)
    slot(start=time(14))
    html = coach.get(reverse("coach_today")).content.decode()
    for text in ['<h1 class="ct-head__title">Сегодня</h1>', ">Пн<", ">Вс<", "2 чел", "—", "индивид.", "группа",
                 "Айгерим Сапарова", "Дана Касымова", "1 из 2 · есть место", "Свободно", "никто не записан",
                 "+ Записать", ">Отметить<", "Группа · 1 из 2", "Индивидуальная"]:
        assert text in html, text
    for gone in ("Тренировок сегодня", "ДЗ ждут проверки", "Сдают ДЗ за 7 дней", "Доброе утро",
                 "Дни, на которые созданы записи"):
        assert gone not in html, gone


def test_attend_toggles_without_notification(coach, client_user):
    booking = book(client_user, slot())
    response = act(coach, booking, "attend")
    booking.refresh_from_db()
    assert booking.attended and "✓ Пришла" in response.content.decode()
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
    assert f'id="menu-{booking.pk}"' not in response.content.decode()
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
    assert "13:00" in html and "1 место" in html and f'"slot": "{tomorrow.pk}"' in html
    assert "Перенести на вт 10, 13:00" in html
    act(coach, booking, "move", slot=tomorrow.pk)
    booking.refresh_from_db()
    assert booking.date == TUE


def test_move_targets_without_days_with_windows_says_so(coach, client_user):
    booking = book(client_user, slot())
    response = coach.get(reverse("coach_move_targets", args=[booking.pk]), **HX)
    html = response.content.decode()
    assert "Ближайших дней с окнами пока нет" in html and "hx-post" not in html


def test_add_client_opens_assign_sheet_with_matching_unbooked_clients_and_books(coach, make_client):
    fit = make_client(phone="+77010000001", first_name="Нурлан", last_name="Ахметов")
    make_client(phone="+77010000002", first_name="Групповая", last_name="Дана", lesson_type=LessonType.GROUP)
    busy = make_client(phone="+77010000003", first_name="Занят", last_name="Уже")
    book(busy, slot(start=time(11)))
    target = slot(start=time(15))
    html = coach.get(reverse("coach_today")).content.decode()
    assert f'hx-get="{reverse("coach_slot_assign", args=[target.pk])}"' in html and 'id="assign-body"' in html
    sheet = coach.get(reverse("coach_slot_assign", args=[target.pk]), **HX).content.decode()
    assert "Нурлан Ахметов" in sheet and "Дана Групповая" not in sheet and "Занят Уже" not in sheet
    assert "Записать Нурлана на 15:00" in sheet
    response = coach.post(reverse("coach_slot_book", args=[target.pk]), {"client": fit.pk}, **HX)
    assert Booking.objects.filter(client=fit, slot=target, status="active").exists()
    assert toast(response) == DONE
    assert Notification.objects.filter(user=fit, kind="booked").exists()


def test_add_client_without_candidates_message(coach):
    target = slot()
    sheet = coach.get(reverse("coach_slot_assign", args=[target.pk]), **HX).content.decode()
    assert "Нет свободных клиентов подходящего типа" in sheet


def test_full_slot_has_no_add_button(coach, client_user):
    book(client_user, slot())
    assert "+ Записать" not in coach.get(reverse("coach_today")).content.decode()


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


def test_review_count_moved_to_menu_badge(coach, make_client):
    for i in range(4):
        u = make_client(phone=f"+7701000010{i}", first_name=f"Клиент{i}")
        Homework.objects.create(client=u, date=MON, drive_file_id=f"f{i}", duration_sec=192,
                                uploaded_at=timeutil.local_dt(MON, time(9, 48)))
    html = coach.get(reverse("coach_today")).content.decode()
    assert 'aria-label="Проверка ДЗ, 4 видео"' in html and '<span class="ab-nav__badge" aria-hidden="true">4</span>' in html
    assert "queue-row" not in html


def test_not_submitted_bar_excludes_trainees(coach, make_client):
    for i in range(6):
        old_client(make_client, phone=f"+7701000020{i}", first_name=f"Имя{i}", last_name="Фамилия")
    trainee = old_client(make_client, phone="+77010000299", first_name="Тренер", last_name="Тренируется")
    book(trainee, slot())
    html = coach.get(reverse("coach_today")).content.decode()
    assert "<b>6 не сдали ДЗ</b>" in html and "сдали 0 из 6" in html and ">Напомнить<" in html


def test_not_submitted_bar_only_today(coach, make_client):
    old_client(make_client)
    html = coach.get(reverse("coach_today"), {"day": TUE.isoformat()}).content.decode()
    assert "не сдали ДЗ" not in html and ">Напомнить<" not in html


def test_remind_all_sends_and_updates_panel(coach, make_client):
    users = [old_client(make_client, phone=f"+7701000030{i}") for i in range(3)]
    response = coach.post(reverse("coach_remind_all"), **HX)
    assert "HX-Trigger" not in response  # итог — в шторке «Напоминание отправлено», а не тост
    assert all(Notification.objects.filter(user=u, kind="hw_reminder").exists() for u in users)
    html = response.content.decode()
    assert "Напоминание отправлено 3 клиентам" in html and ">Напомнить<" not in html
    assert "<h2" in html and "Напоминание отправлено</h2>" in html and "3 клиентам. Когда они загрузят видео" in html
    assert "data-autoopen" in html


def test_remind_all_singular(coach, make_client):
    old_client(make_client)
    html = coach.post(reverse("coach_remind_all"), **HX).content.decode()
    assert "Напоминание отправлено 1 клиенту" in html and "1 клиенту. Когда клиент загрузит видео" in html


def test_remind_sheet_names_sample_and_button(coach, make_client):
    for i, name in enumerate(["Карина", "Нурлан", "Арман", "Асель", "Руслан", "Мадина", "Дана", "Эльза"]):
        old_client(make_client, phone=f"+7701000040{i}", first_name=name, last_name=f"Фамилия{i}")
    html = coach.get(reverse("coach_today")).content.decode()
    assert 'data-sheet-open="remind-sheet"' in html and 'id="remind-sheet"' in html
    assert "8 клиентов ещё не прислали видео за сегодня. У кого сегодня тренировка — тем не напоминаем." in html
    assert ">Карина<" in html and ">ещё 2<" in html and ">Дана<" not in html
    assert "Карина, напоминаю: пришлите видео домашки за сегодня до 23:59." in html
    assert "Отправить 8 клиентам" in html and "data-autoopen" not in html


def test_remind_each_gets_own_name(coach, make_client):
    a = old_client(make_client, phone="+77010000501", first_name="Карина")
    b = old_client(make_client, phone="+77010000502", first_name="Нурлан")
    coach.post(reverse("coach_remind_all"), **HX)
    assert Notification.objects.get(user=a, kind="hw_reminder").text.startswith("Карина, напоминаю")
    assert Notification.objects.get(user=b, kind="hw_reminder").text.startswith("Нурлан, напоминаю")


def test_remind_sheet_counts_only_not_yet_reminded(coach, make_client):
    first = old_client(make_client, phone="+77010000511", first_name="Карина")
    coach.post(reverse("coach_remind_all"), **HX)
    old_client(make_client, phone="+77010000512", first_name="Нурлан")
    html = coach.get(reverse("coach_today")).content.decode()
    assert "1 клиент ещё не прислал видео" in html and "Отправить 1 клиенту" in html
    assert first.first_name not in html.split('id="remind-sheet"')[1].split("</section>")[0]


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


# ---------- T03: шторка окна (C1-sheet) — «Отметить всех», отмена без ДЗ, «Удалить окно», прошедший день ----------

def coach_actions(coach_user):
    return list(Notification.objects.filter(user=coach_user, kind=Notification.Kind.COACH_ACTION)
                .values_list("text", flat=True))


def test_sheet_attend_all_marks_everyone_and_logs(coach, coach_user, make_client):
    group = slot(start=time(13), kind=LessonType.GROUP)
    a = book(make_client(phone="+77010000401", lesson_type=LessonType.GROUP), group)
    b = book(make_client(phone="+77010000402", first_name="Дана", lesson_type=LessonType.GROUP), group)
    html = coach.get(reverse("coach_today")).content.decode()
    url = reverse("coach_slot_attend_all", args=[group.pk])
    assert url in html and "Отметить всех — пришли" in html
    response = coach.post(url, {"view_day": MON.isoformat()}, **HX)
    a.refresh_from_db(), b.refresh_from_db()
    assert a.attended and b.attended
    assert toast(response) == "Все отмечены" and "✓ Все отмечены" in response.content.decode()
    assert any("отметили приход всех в окне 13:00" in t for t in coach_actions(coach_user))


def test_sheet_attend_all_refused_for_future_day(coach, client_user):
    booking = book(client_user, slot(d=TUE))
    response = coach.post(reverse("coach_slot_attend_all", args=[booking.slot_id]), **HX)
    booking.refresh_from_db()
    assert not booking.attended and toast(response) == "Отметить приход можно только в день тренировки"
    response = act(coach, booking, "attend")
    booking.refresh_from_db()
    assert not booking.attended and toast(response) == "Отметить приход можно только в день тренировки"


def test_sheet_cancel_without_homework(coach, coach_user, make_client):
    user = old_client(make_client)
    booking = book(user, slot())
    html = coach.get(reverse("coach_today")).content.decode()
    assert "Айгерим пришлёт домашку за этот день" in html and 'name="hw_required" value="on" checked' in html
    response = act(coach, booking, "cancel", hw_form="1")  # галочка снята — поля hw_required нет
    booking.refresh_from_db()
    assert booking.status == Booking.Status.CANCELLED_BY_COACH and booking.hw_waived
    text = Notification.objects.get(user=user, kind="cancelled_by_coach").text
    assert text.startswith("Инструктор отменил тренировку ") and "Домашку за этот день присылать не нужно." in text
    assert "пришлите" not in text
    html = response.content.decode()
    assert "Отменено · ДЗ не нужно" in html and "ct-remind" not in html  # ДЗ за день никому не нужно — плашки нет
    assert any("ДЗ за этот день не нужно" in t for t in coach_actions(coach_user))


def test_sheet_cancel_with_homework_checkbox(coach, make_client):
    user = old_client(make_client)
    booking = book(user, slot())
    act(coach, booking, "cancel", hw_form="1", hw_required="on")
    booking.refresh_from_db()
    assert booking.status == Booking.Status.CANCELLED_BY_COACH and not booking.hw_waived
    assert "пришлите ДЗ за этот день" in Notification.objects.get(user=user, kind="cancelled_by_coach").text


def test_sheet_delete_window_returns_today(coach, coach_user, client_user):
    free = slot(start=time(15))
    booked = slot(start=time(16))
    book(client_user, booked)
    html = coach.get(reverse("coach_today")).content.decode()
    assert html.count(">Удалить окно<") == 2 and f'id="slot-del-{booked.pk}"' in html
    response = coach.post(reverse("coach_slot_delete", args=[free.pk]), {"from": "today", "view_day": MON.isoformat()}, **HX)
    assert toast(response) == "Окно удалено" and 'id="today-body"' in response.content.decode()
    assert not Slot.objects.filter(pk=free.pk).exists()
    assert any("удалили окно 15:00" in t for t in coach_actions(coach_user))


def test_past_day_of_week_opens_read_only(coach, client_user, monkeypatch):
    booking = book(client_user, slot(d=MON))
    monkeypatch.setattr(timeutil, "now_local", lambda: timeutil.local_dt(date(2026, 11, 11), time(10, 0)))
    html = coach.get(reverse("coach_today"), {"day": MON.isoformat()}).content.decode()
    assert '<h1 class="ct-head__title">Пн, 9 ноября</h1>' in html and "Айгерим Сапарова" in html
    assert reverse("coach_booking_action", args=[booking.pk, "cancel"]) not in html
    assert reverse("coach_booking_action", args=[booking.pk, "attend"]) not in html
    assert ">Удалить окно<" not in html
