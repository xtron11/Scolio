"""Таск 07: seed_demo — данные создаются, повтор не дублирует, --reset пересоздаёт, все экраны открываются."""
import pytest
from django.core.management import call_command
from django.urls import reverse

from accounts.models import User
from homework.models import Homework
from notifications.models import Notification
from schedule.models import Booking, Slot

COACH_PHONE, CLIENT_PHONE = "+77010000001", "+77010000011"


@pytest.fixture(autouse=True)
def _media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


def _seed(capsys, *args):
    call_command("seed_demo", *args)
    return capsys.readouterr().out


def _counts():
    return User.objects.count(), Slot.objects.count(), Booking.objects.count(), Homework.objects.count()


@pytest.mark.django_db
def test_seed_creates_data_and_prints_working_passwords(capsys):
    out = _seed(capsys)
    assert User.objects.filter(role="coach").count() == 1
    assert User.objects.filter(role="client").count() == 6
    kinds = set(User.objects.filter(role="client").values_list("profile__lesson_type", flat=True))
    assert kinds == {"individual", "group"}
    assert {"individual", "group"} <= set(Slot.objects.values_list("kind", flat=True))
    assert Homework.objects.filter(status="pending").exists() and Homework.objects.filter(status="checked").exists()
    assert Homework.objects.filter(coach_note__contains="[1:35]").exists() or Homework.objects.filter(
        coach_note__contains="[0:").exists()
    client_kinds = {"slots_opened", "booked", "moved", "cancelled_by_coach", "removed", "hw_checked",
                    "hw_reminder", "lesson_reminder"}  # все клиентские виды первой сборки
    assert client_kinds <= set(Notification.objects.values_list("kind", flat=True))
    assert Booking.objects.filter(status="active", attended=False, date__lt=Slot.objects.latest("date").date).exists()
    for user in User.objects.all():
        line = next(l for l in out.splitlines() if user.display_name in l)
        assert user.check_password(line.rsplit(": ", 1)[1].strip())


@pytest.mark.django_db
def test_seed_twice_does_not_duplicate_and_reset_recreates(capsys):
    _seed(capsys)
    counts = _counts()
    assert "уже есть" in _seed(capsys)
    assert _counts() == counts
    assert "созданы" in _seed(capsys, "--reset")
    assert _counts() == counts


@pytest.mark.django_db
def test_every_screen_opens_with_data(client, capsys):
    _seed(capsys)
    client.force_login(User.objects.get(phone=CLIENT_PHONE))
    for name in ["client_booking", "client_homework", "client_notifications", "client_progress", "client_settings"]:
        assert client.get(reverse(name)).status_code == 200, name
    assert "Открыта запись" in client.get(reverse("client_notifications")).content.decode()
    client.force_login(User.objects.get(phone=COACH_PHONE))
    for name in ["coach_today", "coach_create_slots", "coach_review", "coach_clients"]:
        assert client.get(reverse(name)).status_code == 200, name
    html = client.get(reverse("coach_clients")).content.decode()
    assert "Сапарова" in html and "Нурланова" in html


@pytest.mark.django_db
def test_reset_keeps_slots_created_by_coach(capsys):
    from datetime import time, timedelta

    from core import timeutil
    _seed(capsys)
    today = timeutil.today()
    own = Slot.objects.create(date=today + timedelta(days=1), start_time=time(9), end_time=time(10))
    past = Slot.objects.create(date=today - timedelta(days=3), start_time=time(18), end_time=time(19))
    demo_slots = Slot.objects.exclude(pk__in=[own.pk, past.pk]).count()
    _seed(capsys, "--reset")
    assert Slot.objects.filter(pk__in=[own.pk, past.pk]).count() == 2
    assert Slot.objects.count() == demo_slots + 2


@pytest.mark.django_db
def test_seed_feeds_every_coach_screen(client, capsys):
    from datetime import timedelta

    from core import timeutil
    _seed(capsys)
    today = timeutil.today()
    coach = User.objects.get(phone=COACH_PHONE)
    assert Slot.objects.filter(date=today).exists() and Booking.objects.filter(date=today, status="active").exists()
    assert Slot.objects.filter(date=today + timedelta(days=3)).exists()  # окна на неделе
    kinds = set(Notification.objects.filter(user=coach).values_list("kind", flat=True))
    assert {"client_booked", "client_cancelled", "hw_uploaded", "coach_action", "morning_summary"} <= kinds
    client.force_login(coach)
    for url in [reverse("coach_notifications"), reverse("coach_notifications") + "?f=mine",
                reverse("coach_review") + "?tab=checked", reverse("coach_week")]:
        assert client.get(url).status_code == 200, url
    assert "Вы" in client.get(reverse("coach_notifications") + "?f=mine").content.decode()


@pytest.mark.django_db
def test_seed_coach_feed_in_real_notify_coach_format(capsys):
    """Строки демо-ленты — в формате настоящих notify_coach: без «(а)»/«(ась)», ДЗ со ссылкой ?hw=<pk>."""
    import re

    from notifications.display import coach_row
    _seed(capsys)
    coach = User.objects.get(phone=COACH_PHONE)
    feed = list(Notification.objects.filter(user=coach))
    rows = [coach_row(n) for n in feed]
    assert rows and all("(" not in r["title"] for r in rows), [r["title"] for r in rows]
    hw_rows = [r for r in rows if r["n"].kind == "hw_uploaded"]
    assert hw_rows
    for r in hw_rows:
        assert re.fullmatch(r"Видео за (сегодня|[а-я]+|\d+ [а-я]+), \d+:\d\d\.", r["text"]), r["text"]
        m = re.fullmatch(r"/coach/review/\?hw=(\d+)", r["n"].link)
        assert m and Homework.objects.filter(pk=int(m[1]), client__phone__isnull=False).exists(), r["n"].link
    booking_rows = [r for r in rows if r["n"].kind in ("client_booked", "client_cancelled")]
    assert booking_rows and all(re.search(r" на \w\w, \d+ \w+, \d\d:\d\d", r["n"].text) for r in booking_rows)


@pytest.mark.django_db
def test_seed_notification_texts_are_real_code_texts(capsys):
    """Демо-уведомления написаны текстами настоящего кода и досок: сводка, напоминание, «Открыта запись на …»."""
    import re
    _seed(capsys)
    coach = User.objects.get(phone=COACH_PHONE)
    summary = Notification.objects.get(user=coach, kind="morning_summary").text
    assert re.fullmatch(r"Сегодня (придут|придёт) \d+ человек(а)?: .+\.|Сегодня тренировок нет\.", summary), summary
    assert "ДЗ ждут проверки" not in summary
    client = User.objects.get(phone=CLIENT_PHONE)
    mine = {n.kind: n.text for n in Notification.objects.filter(user=client)}
    assert re.fullmatch(r"Открыта запись на .+\.", mine["slots_opened"]), mine["slots_opened"]
    assert re.fullmatch(r"[А-Яа-я]+, пришлите|.*напоминаю: пришлите видео домашки за сегодня до 23:59\.", mine["hw_reminder"]), mine["hw_reminder"]
    assert mine["cancelled_by_coach"].endswith("отменена — пришлите ДЗ за этот день")
    assert mine["booked"].startswith("Инструктор записал вас на ")
