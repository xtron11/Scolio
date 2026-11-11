"""C02: «Вся неделя», «Мои записи», запись из разных экранов, Главная (серия, окна, заметка)."""
import json
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import pytest
from django.urls import reverse

from accounts.models import LessonType
from core import timeutil
from homework.models import Homework
from schedule import services
from schedule.models import Booking, Slot

MON = date(2026, 11, 9)
TUE, WED, THU, FRI = date(2026, 11, 10), date(2026, 11, 11), date(2026, 11, 12), date(2026, 11, 13)
HX = {"HTTP_HX_REQUEST": "true"}


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    monkeypatch.setattr(timeutil, "now_local", lambda: timeutil.local_dt(MON, time(10, 0)))


def slot(d, start=12, kind=LessonType.INDIVIDUAL):
    return Slot.objects.create(date=d, start_time=time(start), end_time=time(start + 1), kind=kind,
                               capacity=2 if kind == LessonType.GROUP else 1)


@pytest.fixture
def me(make_client):
    user = make_client()
    user.date_joined = datetime(2026, 10, 1, tzinfo=ZoneInfo("Asia/Almaty"))
    user.save()
    return user


@pytest.fixture
def logged(client, me):
    client.force_login(me)
    return client


def get(c, name, **params):
    return c.get(reverse(name), params).content.decode()


def toast(response):
    return json.loads(response["HX-Trigger"])["toast"]


# ---------- Вся неделя ----------

def test_week_page_days_tickets_and_notes(logged, me):
    slot(TUE, 12), slot(TUE, 15), slot(WED, 14)
    mine = slot(FRI, 15)
    services.book(me, mine.pk)
    html = get(logged, "client_week")
    assert "Свободные окна" in html and 'aria-label="Назад на главную"' in html
    assert "Вторник, 10" in html and "2 окна" in html and "1 окно" in html
    assert 'aria-label="Вторник, 10, 12:00"' in html and 'aria-label="Вторник, 10, 15:00"' in html
    assert "60 мин" in html and 'data-pick-title="Вт 10 ноября, 12:00"' in html
    assert 'data-pick-sub="60 мин · отмена до 23:59 9 ноября"' in html
    assert "вы записаны на 15:00" in html and 'aria-label="Пятница, 13, 15:00"' not in html
    assert "нет окон" in html  # в понедельник и четверг окон нет
    assert html.count('data-pick-slot=') == 3
    assert "data-pick-bar" in html and f'id="book-{Slot.objects.get(date=TUE, start_time=time(12)).pk}"' in html


def test_week_page_lists_seven_days_from_today(logged):
    html = get(logged, "client_week")
    for title in ("Понедельник, 9", "Вторник, 10", "Воскресенье, 15"):
        assert title in html
    assert "Понедельник, 16" not in html


def test_week_page_hides_other_kind_and_taken_windows(logged, make_client):
    slot(TUE, 12, kind=LessonType.GROUP)
    taken = slot(TUE, 14)
    services.book(make_client(phone="+77012223344", first_name="Дана", last_name="Ким"), taken.pk)
    html = get(logged, "client_week")
    assert 'data-pick-slot=' not in html and html.count("нет окон") == 7


def test_book_from_week_swaps_week_board_with_toast(logged, me):
    s = slot(TUE, 12)
    r = logged.post(reverse("client_book", args=[s.pk]) + "?from=week", **HX)
    assert toast(r) == "Вы записаны: Вт, 10 ноября, 12:00. Напомним накануне."
    html = r.content.decode()
    assert 'id="week-board"' in html and "вы записаны на 12:00" in html
    assert Booking.objects.get(client=me).slot == s


def test_book_from_week_without_htmx_redirects(logged):
    s = slot(TUE, 12)
    r = logged.post(reverse("client_book", args=[s.pk]) + "?from=week")
    assert r.status_code == 302 and r.url == reverse("client_week")


# ---------- шторка подтверждения ----------

def test_sheet_for_today_says_cancel_impossible(logged):
    slot(MON, 15)
    html = get(logged, "client_booking", day=MON.isoformat())
    assert "Тренировка сегодня — после записи отменить её уже будет нельзя." in html
    assert 'data-pick-sub="60 мин · отменить нельзя"' in html


def test_sheet_group_label_and_tile(client, make_client):
    group = make_client(phone="+77050000001", first_name="Гр", last_name="Группа", lesson_type=LessonType.GROUP)
    client.force_login(group)
    slot(WED, 14, kind=LessonType.GROUP)
    html = get(client, "client_booking", day=WED.isoformat())
    assert "до 15:00 · групповая" in html
    assert '<span class="book-sheet__weekday">ср</span><span class="book-sheet__num">11</span>' in html
    assert '<span class="book-sheet__start">14:00</span>' in html


# ---------- Запись: выбор окна ----------

def test_booking_page_has_pick_hooks(logged):
    s = slot(WED, 14)
    html = get(logged, "client_booking", day=WED.isoformat())
    assert f'data-pick-slot="{s.pk}"' in html and 'data-pick-title="Ср 11 ноября, 14:00"' in html
    assert 'data-pick-sub="60 мин · отмена до 23:59 10 ноября"' in html
    assert "data-pick-bar" in html and "data-pick-book" in html and f'id="book-{s.pk}"' in html
    assert ">ноябрь<" in html and "Среда, 11 ноября" in html


def test_booking_page_week_starts_on_monday(logged):
    html = get(logged, "client_booking", day=THU.isoformat())
    assert [f'aria-label="{x}"' in html for x in ("Пн 9", "Чт 12", "Вс 15")] == [True] * 3
    assert 'aria-label="Пн 16"' not in html
    assert 'aria-label="Предыдущая неделя" disabled' in html


def test_booking_page_next_booking_and_all_link(logged, me):
    services.book(me, slot(FRI, 15).pk)
    services.book(me, slot(THU, 12).pk)
    html = get(logged, "client_booking")
    assert "Ваша ближайшая тренировка" in html and "Все записи (2)" in html
    assert f'href="{reverse("client_bookings")}"' in html
    assert "Четверг, 12 ноября" in html and "Пятница, 13 ноября" not in html


# ---------- Мои записи ----------

def test_bookings_page_upcoming_and_cancel(logged, me):
    today = services.book(me, slot(MON, 12).pk)
    later = services.book(me, slot(FRI, 15).pk)
    html = get(logged, "client_bookings")
    assert "Мои записи" in html and 'aria-label="Назад к записи"' in html
    assert "Предстоящие" in html and "Сегодня, понедельник" in html and "отменить уже нельзя" in html
    assert "Пятница, 13 ноября" in html and "отменить можно до 23:59 12 ноября" in html
    assert html.count("Отменить запись</button>") == 1
    assert f'data-sheet-open="cancel-{later.pk}"' in html and f'data-sheet-open="cancel-{today.pk}"' not in html
    assert "Прошедшие" not in html


def test_bookings_page_empty_upcoming(logged):
    html = get(logged, "client_bookings")
    assert "Предстоящих записей нет" in html and reverse("client_booking") in html and "Прошедшие" not in html


def test_cancel_from_mine_swaps_bookings_board(logged, me):
    b = services.book(me, slot(FRI, 15).pk)
    r = logged.post(reverse("client_cancel", args=[b.pk]) + "?from=mine", **HX)
    assert toast(r) == "Запись на Пт, 13 ноября отменена"
    html = r.content.decode()
    assert 'id="bookings-board"' in html and "Предстоящих записей нет" in html


def test_past_statuses_by_gender_and_coach(logged, me, coach_user, make_client):
    def past(d, status):
        s = slot(d, 12)
        Booking.objects.create(client=me, slot=s, date=d, status=status)
    past(date(2026, 11, 7), Booking.Status.ACTIVE)
    past(date(2026, 11, 4), Booking.Status.CANCELLED_BY_COACH)
    past(date(2026, 11, 3), Booking.Status.CANCELLED_BY_CLIENT)
    past(date(2026, 11, 2), Booking.Status.NO_SHOW)
    past(date(2026, 11, 1), Booking.Status.REMOVED_BY_COACH)
    html = get(logged, "client_bookings")
    assert "Прошедшие" in html
    assert ">Пришла<" in html and ">Не пришла<" in html and ">Вы отменили<" in html
    assert html.count(">Отменила Алия<") == 2
    assert html.index("Сб, 7 ноября") < html.index("Ср, 4 ноября") < html.index("Вс, 1 ноября")
    assert "bs-past__status--cancelled_by_coach" in html


def test_past_statuses_for_male_client(client, make_client):
    man = make_client(phone="+77015550000", first_name="Тимур", last_name="Нургалиев")
    client.force_login(man)
    s = slot(date(2026, 11, 7), 12)
    Booking.objects.create(client=man, slot=s, date=s.date)
    s2 = slot(date(2026, 11, 6), 12)
    Booking.objects.create(client=man, slot=s2, date=s2.date, status=Booking.Status.NO_SHOW)
    html = get(client, "client_bookings")
    assert ">Пришёл<" in html and ">Не пришёл<" in html


# ---------- Главная ----------

def test_home_streak_card_and_link(logged, me):
    Homework.objects.create(client=me, date=date(2026, 11, 8), drive_file_id="f")
    Homework.objects.create(client=me, date=date(2026, 11, 7), drive_file_id="f")
    html = get(logged, "client_home")
    assert "2 дня подряд" in html and "Это ваш рекорд!" in html
    assert f'href="{reverse("client_progress")}"' in html and "streak-pill" in html
    assert "streak-pill__bar--hw_done" in html and "streak-pill__bar--today" in html


def test_home_streak_zero(logged):
    html = get(logged, "client_home")
    assert "0 дней подряд" in html and "Начните серию сегодня" in html


def test_home_windows_lane_limits_and_links(logged, me):
    for i in range(10):
        slot(date(2026, 11, 10 + i % 5), 9 + i)
    slot(date(2026, 11, 20), 12)  # дальше 7 дней
    html = get(logged, "client_home")
    assert html.count('data-sheet-open="book-') == 8
    assert "ticket--dark" in html and html.count("ticket--dark") == 1
    assert "Вторник, 10 нояб" in html and "— записаться" in html
    assert f'href="{reverse("client_week")}"' in html and "Вся неделя" in html
    assert html.count('class="sheet-backdrop" id="book-') == 8


def test_home_windows_skip_own_booking_and_empty_state(logged, me):
    mine = slot(TUE, 12)
    services.book(me, mine.pk)
    html = get(logged, "client_home")
    assert "На этой неделе свободных окон нет" in html and "Вся неделя" in html
    assert f'data-sheet-open="book-{mine.pk}"' not in html


def test_book_from_home_redirects_home_with_toast(logged, me):
    s = slot(TUE, 12)
    r = logged.post(reverse("client_book", args=[s.pk]) + "?from=home", **HX)
    assert r.status_code == 204 and r["HX-Redirect"] == reverse("client_home")
    page = logged.get(reverse("client_home")).content.decode()
    assert "Вы записаны: Вт, 10 ноября, 12:00. Напомним накануне." in page
    assert Booking.objects.filter(client=me).count() == 1


def test_home_note_card_from_last_checked_homework(logged, me, coach_user):
    old = Homework.objects.create(client=me, date=date(2026, 11, 5), drive_file_id="f", status="checked",
                                  coach_note="Старая заметка", checked_at=datetime(2026, 11, 6, 9, tzinfo=ZoneInfo("Asia/Almaty")))
    new = Homework.objects.create(client=me, date=date(2026, 11, 7), drive_file_id="f", status="checked",
                                  coach_note="[0:35] Следи за дыханием.",
                                  checked_at=datetime(2026, 11, 8, 9, tzinfo=ZoneInfo("Asia/Almaty")))
    Homework.objects.create(client=me, date=date(2026, 11, 8), drive_file_id="f", status="checked", coach_note="",
                            checked_at=datetime(2026, 11, 9, 9, tzinfo=ZoneInfo("Asia/Almaty")))
    html = get(logged, "client_home")
    assert "Алия о видео за 7 ноября" in html and "«0:35 Следи за дыханием.»" in html
    assert ">АИ<" in html and "Посмотреть с отметками" in html
    assert f'href="{reverse("client_homework")}#hw-{new.pk}"' in html and "Старая заметка" not in html
    assert old.pk != new.pk


def test_home_no_note_card_without_checked_note(logged, me):
    Homework.objects.create(client=me, date=date(2026, 11, 7), drive_file_id="f", status="pending")
    assert 'class="note-card"' not in get(logged, "client_home")


def test_coach_cannot_open_new_client_pages(client, coach_user):
    client.force_login(coach_user)
    for name in ("client_week", "client_bookings"):
        assert client.get(reverse(name)).status_code == 302
