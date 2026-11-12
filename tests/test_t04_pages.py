"""T04: шторки «Другой день…» (C1-move), «+ Записать» (C1-assign), день без окон (C1-empty-day), «Все записи» (W-all)."""
from datetime import date, time

import pytest
from django.urls import reverse

from accounts.models import LessonType
from core import timeutil
from schedule.models import Booking, Slot

MON = date(2026, 11, 9)
TUE = date(2026, 11, 10)
WED = date(2026, 11, 11)
HX = {"HTTP_HX_REQUEST": "true"}
HX_RESULTS = {"HTTP_HX_REQUEST": "true", "HTTP_HX_TARGET": "assign-results"}
IND, GRP = LessonType.INDIVIDUAL, LessonType.GROUP


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    monkeypatch.setattr(timeutil, "now_local", lambda: timeutil.local_dt(MON, time(13, 30)))


@pytest.fixture
def coach(client, coach_user):
    client.force_login(coach_user)
    return client


def slot(d=MON, start=time(12), kind=IND):
    return Slot.objects.create(date=d, start_time=start, end_time=time(start.hour + 1), kind=kind,
                               capacity=2 if kind == GRP else 1)


def book(client, s, **kw):
    return Booking.objects.create(client=client, slot=s, date=s.date, **kw)


# ---------- C1-move ----------

def test_move_sheet_grid_selection_and_cta(coach, make_client):
    maria = make_client(phone="+77010000101", first_name="Мария", last_name="Лим", lesson_type=GRP)
    booking = book(maria, slot(start=time(15), kind=GRP))
    slot(d=TUE, start=time(10))                    # окна есть, подходящих нет
    wed = slot(d=WED, start=time(13), kind=GRP)
    html = coach.get(reverse("coach_move_targets", args=[booking.pk]), **HX).content.decode()
    assert "Перенести Марию" in html and "Сейчас: сегодня, 15:00 · группа" in html
    assert "свободные места в группе" in html
    tue_btn = html.split('aria-label="вторник, 10 ноября, нет свободных окон"')[1].split("</button>")[0]
    assert "нет" in tue_btn and "disabled" in html
    assert 'class="ct-day" aria-checked="true"' in html  # первый подходящий день — выбран (среда)
    assert "1 окн." in html and "13:00" in html and "2 места" in html
    assert "Перенести на ср 11, 13:00" in html and "Мария получит уведомление о переносе" in html
    assert f'"slot": "{wed.pk}"' in html


def test_move_sheet_second_slot_selected_by_query(coach, make_client):
    user = make_client(phone="+77010000102")
    booking = book(user, slot())
    slot(d=WED, start=time(12))
    second = slot(d=WED, start=time(16))
    html = coach.get(reverse("coach_move_targets", args=[booking.pk]), {"day": WED.isoformat(), "slot": second.pk},
                     **HX).content.decode()
    assert "Перенести на ср 11, 16:00" in html and f'"slot": "{second.pk}"' in html


def test_move_sheet_only_for_active_booking(coach, client_user):
    booking = book(client_user, slot(), status=Booking.Status.CANCELLED_BY_COACH)
    assert coach.get(reverse("coach_move_targets", args=[booking.pk]), **HX).status_code == 404


def test_slot_sheet_opens_move_sheet_by_htmx(coach, client_user):
    booking = book(client_user, slot())
    html = coach.get(reverse("coach_today")).content.decode()
    assert f'hx-get="{reverse("coach_move_targets", args=[booking.pk])}" hx-target="#move-body"' in html
    assert 'id="move-sheet"' in html and 'type="date"' not in html


# ---------- C1-assign ----------

def test_assign_sheet_labels_and_search(coach, make_client):
    target = slot(start=time(14))
    make_client(phone="+77010000201", first_name="Тимур", last_name="Нургалиев")
    ruslan = make_client(phone="+77010000202", first_name="Руслан", last_name="Ли")
    book(ruslan, slot(d=WED))
    html = coach.get(reverse("coach_slot_assign", args=[target.pk]), **HX).content.decode()
    assert "Записать на 14:00" in html and "Сегодня · индивидуальная" in html
    assert "Индивидуальные клиенты, свободные сегодня" in html
    assert "Тимур Нургалиев" in html and "Руслан Ли" in html
    assert "записан на ср, 11 ноября" in html and "ещё не занимался" in html
    assert "Записать Руслана на 14:00" in html and "Руслан получит уведомление о записи" in html  # первый по фамилии (Ли)
    assert html.index("Руслан Ли") < html.index("Тимур Нургалиев") and "data-acc=\"Тимура\"" in html
    found = coach.get(reverse("coach_slot_assign", args=[target.pk]), {"q": "руслан"}, **HX_RESULTS).content.decode()
    assert "Руслан Ли" in found and "Тимур Нургалиев" not in found and "<h2" not in found
    none = coach.get(reverse("coach_slot_assign", args=[target.pk]), {"q": "ъъъ"}, **HX_RESULTS).content.decode()
    assert "Никого не нашли" in none


def test_assign_sheet_group_wording_and_started_slot(coach, make_client):
    make_client(phone="+77010000211", first_name="Дана", last_name="Касымова", lesson_type=GRP)
    grp = slot(start=time(16), kind=GRP)
    html = coach.get(reverse("coach_slot_assign", args=[grp.pk]), **HX).content.decode()
    assert "Сегодня · группа" in html and "Клиенты группы, свободные сегодня" in html
    started = slot(start=time(13))
    stale = coach.get(reverse("coach_slot_assign", args=[started.pk]), **HX).content.decode()
    assert "Нет свободных клиентов подходящего типа" in stale and "Касымова" not in stale


def test_assign_search_by_phone_digits(coach, make_client):
    target = slot(start=time(14))
    make_client(phone="+77010000221", first_name="Арман", last_name="Есенов")
    make_client(phone="+77010000222", first_name="Нурлан", last_name="Ахметов")
    found = coach.get(reverse("coach_slot_assign", args=[target.pk]), {"q": "0222"}, **HX_RESULTS).content.decode()
    assert "Нурлан Ахметов" in found and "Арман Есенов" not in found


def test_assign_requires_coach(client, client_user):
    client.force_login(client_user)
    assert client.get(reverse("coach_slot_assign", args=[slot().pk])).status_code == 302


# ---------- C1-empty-day ----------

def test_empty_day_board_text_and_create_link(coach):
    html = coach.get(reverse("coach_today"), {"day": TUE.isoformat()}).content.decode()
    assert "На вторник окон нет" in html
    assert "Клиенты не смогут записаться на этот день, пока вы не создадите время." in html
    assert f'href="{reverse("coach_create_slots")}?day=2026-11-10"' in html and "Создать окна на вторник" in html
    assert "Вернуться к сегодня" in html


def test_empty_today_has_no_back_link_and_past_day_no_create(coach, monkeypatch):
    html = coach.get(reverse("coach_today")).content.decode()
    assert "На сегодня окон нет" in html and "Создать окна на сегодня" in html and "Вернуться к сегодня" not in html
    monkeypatch.setattr(timeutil, "now_local", lambda: timeutil.local_dt(TUE, time(10, 0)))
    past = coach.get(reverse("coach_today"), {"day": MON.isoformat()}).content.decode()
    assert "На понедельник окон нет" in past and "Создать окна на" not in past


# ---------- W-all ----------

def test_week_page_title_rows_and_statuses(coach, make_client):
    came = make_client(phone="+77010000301", first_name="Айгерим", last_name="Сапарова")
    book(came, slot(start=time(12)))                               # окончилось в 13:00 — «пришла»
    slot(start=time(14))                                           # свободно
    grp = slot(start=time(16), kind=GRP)
    book(make_client(phone="+77010000302", first_name="Светлана", last_name="Ким", lesson_type=GRP), grp)
    wed = slot(d=WED, start=time(12))
    book(make_client(phone="+77010000303", first_name="Тимур", last_name="Нургалиев"), wed)
    html = coach.get(reverse("coach_week")).content.decode()
    assert "9 – 15 ноября · 3 записи" in html
    assert 'aria-label="Прошлая неделя"' in html and 'aria-label="Следующая неделя"' in html
    assert "start=2026-11-02" in html and "start=2026-11-16" in html
    assert "Пн, 9 ноября" in html and "сегодня · 2 чел" in html and "Вт, 10 ноября" in html and "окон нет" in html
    assert "Ср, 11 ноября" in html and "1 чел" in html
    assert "Айгерим Сапарова" in html and ">пришла<" in html and ">свободно<" in html and ">1 место<" in html
    assert f'href="{reverse("coach_today")}?day=2026-11-11"' in html
    assert html.index("Пн, 9 ноября") < html.index("Вт, 10 ноября") < html.index("Ср, 11 ноября")


def test_week_page_other_week_and_month_boundary(coach):
    html = coach.get(reverse("coach_week"), {"start": "2026-11-30"}).content.decode()
    assert "30 ноября – 6 декабря · 0 записей" in html
    prev = coach.get(reverse("coach_week"), {"start": "2026-11-04"}).content.decode()
    assert "2 – 8 ноября" in prev and "start=2026-10-26" in prev


def test_week_page_past_week_rows_are_not_links(coach, client_user):
    book(client_user, slot(d=date(2026, 11, 3)))
    html = coach.get(reverse("coach_week"), {"start": "2026-11-02"}).content.decode()
    assert "Сапарова" in html and "?day=2026-11-03" not in html


def test_week_page_garbage_start_falls_back_to_current_week(coach):
    assert "9 – 15 ноября" in coach.get(reverse("coach_week"), {"start": "nope"}).content.decode()


def test_week_page_requires_coach_and_back_link(client, client_user, coach_user):
    client.force_login(client_user)
    assert client.get(reverse("coach_week")).status_code == 302
    client.force_login(coach_user)
    html = client.get(reverse("coach_week")).content.decode()
    assert f'href="{reverse("coach_today")}" class="ab-round" aria-label="Назад на главную"' in html
    assert ">Все записи<" in html


def test_today_links_to_week_page(coach):
    slot()
    assert f'href="{reverse("coach_week")}"' in coach.get(reverse("coach_today")).content.decode()
