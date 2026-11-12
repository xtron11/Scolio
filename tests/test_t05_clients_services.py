"""T05: сервисы клиентов инструктора — плитки (K3-grid), карточка (K-profile), смена типа, текст доступа."""
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from accounts import services as account_services
from accounts.models import LessonType, User
from core import timeutil
from homework.models import Homework
from notifications.models import Notification
from schedule.models import Booking, Slot
from stats import services as stats

TZ = ZoneInfo("Asia/Almaty")
TODAY = date(2026, 11, 9)  # понедельник; 1 ноября 2026 — воскресенье


def day(n):
    return TODAY - timedelta(days=n)


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    monkeypatch.setattr(timeutil, "now_local", lambda: timeutil.local_dt(TODAY, time(14, 0)))


def joined(user, d):
    user.date_joined = datetime(d.year, d.month, d.day, 9, 0, tzinfo=TZ)
    user.save()
    return user


def hw(user, d, sec=30, checked=False):
    return Homework.objects.create(client=user, date=d, drive_file_id="f", duration_sec=sec,
                                   status=Homework.Status.CHECKED if checked else Homework.Status.PENDING)


def train(user, d, kind=LessonType.INDIVIDUAL, start=time(12), status=Booking.Status.ACTIVE):
    slot = Slot.objects.filter(date=d, start_time=start).first() or Slot.objects.create(
        date=d, start_time=start, end_time=time(start.hour + 1), kind=kind,
        capacity=2 if kind == LessonType.GROUP else 1)
    return Booking.objects.create(client=user, slot=slot, date=d, status=status)


# ---------- плитки ----------

@pytest.fixture
def team(make_client):
    a = joined(make_client("+77010000001", first_name="Асель", last_name="Бекова",
                           lesson_type=LessonType.GROUP), date(2026, 10, 1))
    b = joined(make_client("+77010000002", first_name="Дана", last_name="Касымова"), date(2026, 10, 1))
    c = joined(make_client("+77010000003", first_name="Ержан", last_name="Тулегенов"), date(2026, 10, 1))
    for n in range(1, 8):
        hw(a, day(n))      # 6 из 6 за неделю
    for n in (1, 2):
        hw(b, day(n))      # 2 из 6 — отстаёт
    train(c, day(1))       # 0 из 5 — отстаёт
    return a, b, c


def names(tiles):
    return [t["name"] for t in tiles]


def test_tile_numbers_and_week_squares(team):
    tiles = {t["name"]: t for t in stats.client_tiles("name", None, "")}
    bek = tiles["Асель Бекова"]
    assert (bek["initials"], bek["kind"], bek["hw_x"], bek["hw_y"], bek["low"]) == ("АБ", "group", 6, 6, False)
    assert bek["days"] == ["hw_done"] * 6 + ["today"]
    kas = tiles["Дана Касымова"]
    assert (kas["hw_x"], kas["hw_y"], kas["low"]) == (2, 6, True)
    tul = tiles["Ержан Тулегенов"]
    assert (tul["hw_x"], tul["hw_y"], tul["low"], tul["kind"]) == (0, 5, True, "individual")
    assert tul["days"] == ["missed"] * 5 + ["training", "today"]
    assert tul["client"].pk == team[2].pk


def test_tiles_laggards_first_then_by_name(team, make_client):
    joined(make_client("+77010000004", first_name="Новая", last_name="Абаева"), TODAY)  # данных нет — не отстаёт
    assert names(stats.client_tiles("laggards", None, "")) == [
        "Ержан Тулегенов", "Дана Касымова", "Асель Бекова", "Новая Абаева"]
    assert names(stats.client_tiles("name", None, "")) == [
        "Асель Бекова", "Дана Касымова", "Ержан Тулегенов", "Новая Абаева"]


def test_tiles_filters_and_search(team, coach_user, make_client):
    ghost = make_client("+77010000009", first_name="Тень", last_name="Яя")
    ghost.is_active = False
    ghost.save()
    assert names(stats.client_tiles("name", "group", "")) == ["Асель Бекова"]
    assert names(stats.client_tiles("name", "individual", "")) == ["Дана Касымова", "Ержан Тулегенов"]
    assert names(stats.client_tiles("name", None, "касым")) == ["Дана Касымова"]
    assert names(stats.client_tiles("name", None, "8 701 000 00 03")) == ["Ержан Тулегенов"]
    assert stats.client_tiles("name", None, "нет такого") == []


def test_statistics_table_is_gone():
    for name in ("clients_table", "last_hw_label", "SORT_KEYS", "DEFAULT_SORT", "ASC_FIRST"):
        assert not hasattr(stats, name), name


# ---------- карточка ----------

@pytest.fixture
def me(client_user):
    """Айгерим Сапарова, с 2 сентября. Ноябрь: 1,2,4,6,7,8 — ДЗ, 3 — пропуск, 5 — тренировка в 15:00,
    сегодня (9) — запись на 15:00 (ещё не началась), 12 — будущая запись на 12:00."""
    me = joined(client_user, date(2026, 9, 2))
    for d in (1, 2, 4, 6):
        hw(me, date(2026, 11, d))
    hw(me, date(2026, 11, 7), sec=200, checked=True)
    hw(me, date(2026, 11, 8), sec=185)
    train(me, date(2026, 11, 5), start=time(15))
    train(me, TODAY, start=time(15))
    train(me, date(2026, 11, 12), start=time(12))
    return me


def test_card_tiles_and_header(me):
    card = stats.client_card(me, date(2026, 11, 1))
    assert card["hw"] == "6 из 7"
    assert (card["streak"], card["streak_label"]) == (6, "дней подряд")
    assert (card["trainings"], card["trainings_label"]) == (1, "тренировка")
    assert card["since"] == "с 2 сентября"
    assert card["month_title"] == "Ноябрь"
    assert card["prev_month"] == date(2026, 10, 1) and card["next_month"] == date(2026, 12, 1)


def test_card_calendar_statuses(me):
    cells = stats.client_card(me, date(2026, 11, 1))["cells"]
    assert [c for c in cells[:6]] == [None] * 6  # 1 ноября — воскресенье
    days = {c["n"]: c for c in cells if c}
    assert len(days) == 30
    got = {n: days[n]["status"] for n in range(1, 13)}
    assert got == {1: "hw_done", 2: "hw_done", 3: "missed", 4: "hw_done", 5: "training", 6: "hw_done",
                   7: "hw_done", 8: "hw_done", 9: "today", 10: "future", 11: "future", 12: "booked"}
    assert days[9]["selected"] and not days[8]["selected"]


def test_card_day_details(me):
    days = {c["n"]: c for c in stats.client_card(me, date(2026, 11, 1))["cells"] if c}
    assert (days[8]["title"], days[8]["sub"]) == ("Вс, 8 ноября — ДЗ сдано", "видео 3:05 · ждёт проверки")
    assert (days[7]["title"], days[7]["sub"]) == ("Сб, 7 ноября — ДЗ сдано", "видео 3:20 · проверено")
    assert (days[3]["title"], days[3]["sub"]) == ("Вт, 3 ноября — Пропуск", "не было ни домашки, ни тренировки")
    assert (days[5]["title"], days[5]["sub"]) == ("Чт, 5 ноября — Тренировка в 15:00, индивидуальная", "пришла")
    assert (days[9]["title"], days[9]["sub"]) == ("Пн, 9 ноября — Тренировка в 15:00, индивидуальная",
                                                  "сегодня · ещё не отмечена")
    assert (days[12]["title"], days[12]["sub"]) == ("Чт, 12 ноября — Тренировка в 12:00, индивидуальная",
                                                    "записана · отменить может до 23:59 накануне")
    assert (days[20]["title"], days[20]["sub"]) == ("Пт, 20 ноября — Записи нет",
                                                    "в этот день Айгерим пока не записана")


def test_card_before_account_has_no_data_and_month_limits(me):
    sept = stats.client_card(me, date(2026, 9, 1))
    first = next(c for c in sept["cells"] if c)
    assert (first["status"], first["title"], first["sub"]) == ("none", "Вт, 1 сентября — Нет данных", "")
    assert sept["prev_month"] is None
    assert stats.client_card(me, date(2026, 12, 1))["next_month"] is None


def test_card_recent_homework_newest_first(me):
    recent = stats.client_card(me, date(2026, 11, 1))["recent"]
    assert len(recent) == 6
    assert (recent[0]["label"], recent[0]["pending"]) == ("Вс, 8 ноября · 3:05", True)
    assert (recent[1]["label"], recent[1]["pending"]) == ("Сб, 7 ноября · 3:20", False)
    assert recent[0]["hw"].date == date(2026, 11, 8)


def test_card_waived_day_is_not_a_miss(me):
    train(me, date(2026, 11, 3), start=time(10), status=Booking.Status.CANCELLED_BY_COACH)
    Booking.objects.filter(date=date(2026, 11, 3)).update(hw_waived=True)
    days = {c["n"]: c for c in stats.client_card(me, date(2026, 11, 1))["cells"] if c}
    assert days[3]["status"] == "none"
    assert days[3]["sub"] == "домашка за этот день не нужна"


# ---------- смена типа, текст доступа ----------

def test_change_lesson_type_notifies_only_on_change(client_user):
    assert account_services.change_lesson_type(client_user, LessonType.GROUP) is True
    client_user.profile.refresh_from_db()
    assert client_user.profile.lesson_type == LessonType.GROUP
    notes = list(Notification.objects.filter(user=client_user))
    assert len(notes) == 1 and "групп" in notes[0].text
    assert account_services.change_lesson_type(client_user, LessonType.GROUP) is False
    assert Notification.objects.filter(user=client_user).count() == 1
    assert account_services.change_lesson_type(client_user, LessonType.INDIVIDUAL) is True
    assert "индивидуальн" in Notification.objects.filter(user=client_user).latest("pk").text


def test_change_lesson_type_rejects_unknown(client_user):
    with pytest.raises(ValueError):
        account_services.change_lesson_type(client_user, "pair")


def test_credentials_text_as_on_board(settings):
    settings.SITE_URL = "https://scolio.example"
    user = User(first_name="Асель", last_name="Бекова", phone="+77010000017")
    assert account_services.credentials_text(user, "luna-4827") == (
        "Здравствуйте, Асель! Вы добавлены в Scolio — здесь запись на тренировки и домашки.\n"
        "Сайт: https://scolio.example\nЛогин: +7 701 000 00 17\nПароль: luna-4827")
    assert account_services.credentials_text(user, "x2", reset=True) == (
        "Здравствуйте, Асель! Ваш новый пароль в Scolio.\n"
        "Сайт: https://scolio.example\nЛогин: +7 701 000 00 17\nПароль: x2")
