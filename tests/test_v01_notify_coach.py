"""V01: уведомления инструктора — род глагола, notify/notify_coach/log_action, Telegram инструктора, вызовы из сервисов."""
from datetime import date, time
from types import SimpleNamespace

import pytest
from django.urls import reverse

from accounts.models import CoachSettings
from accounts.services import coach_settings
from bot import telegram
from core import timeutil
from core.grammar import is_female, verb
from homework import services as hw_services
from homework import storage as storage_mod
from notifications.models import Notification
from notifications.services import COACH_FILTERS, log_action, notify, notify_coach
from schedule import services as schedule_services
from schedule.models import Slot

K = Notification.Kind
MON = date(2026, 11, 9)
THU = date(2026, 11, 12)


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    monkeypatch.setattr(timeutil, "now_local", lambda: timeutil.local_dt(MON, time(13, 8)))


@pytest.fixture
def sent(monkeypatch):
    calls = []
    monkeypatch.setattr(telegram, "send_message", lambda chat_id, text: calls.append((chat_id, text)) or True)
    return calls


# ---------- core.grammar ----------

@pytest.mark.parametrize("first, last, female", [
    ("Айгерим", "Сапарова", True),
    ("Тимур", "Нургалиев", False),
    ("Ольга", "ПЕТРОВА", True),
    ("Мадина", "Алиевая", True),
    ("Мадина", "", True),       # фамилии нет — по имени
    ("Ержан", "", False),
])
def test_is_female_by_last_name(first, last, female):
    assert is_female(SimpleNamespace(first_name=first, last_name=last)) is female


def test_verb_picks_form():
    assert verb(SimpleNamespace(first_name="Айгерим", last_name="Сапарова"), "записался", "записалась") == "записалась"
    assert verb(SimpleNamespace(first_name="Тимур", last_name="Нургалиев"), "записался", "записалась") == "записался"


# ---------- notify / notify_coach / log_action ----------

def test_notify_actor_and_read_flag(coach_user, sent):
    n = notify(coach_user, K.HW_UPLOADED, "загрузила ДЗ (3:12)", actor="Ольга Петрова")
    assert n.actor == "Ольга Петрова" and n.read_at is None
    m = notify(coach_user, K.COACH_ACTION, "создали окна", actor="Вы", read=True)
    assert m.read_at is not None


def test_notify_coach_uses_display_name(coach_user, client_user, sent):
    n = notify_coach(K.CLIENT_BOOKED, client_user, "записалась на чт, 12 ноября, 13:00–14:00", link="/coach/?day=2026-11-12")
    assert n.user == coach_user and n.actor == "Айгерим Сапарова" and n.read_at is None
    assert n.link == "/coach/?day=2026-11-12"
    s = notify_coach(K.CLIENT_BOOKED, "Кто-то", "текст")
    assert s.actor == "Кто-то"


def test_notify_coach_without_coach_returns_none(client_user, sent):
    assert notify_coach(K.CLIENT_BOOKED, client_user, "текст") is None
    assert log_action("создали окна") is None
    assert not Notification.objects.exists()


def test_log_action_read_actor_you_no_telegram(coach_user, sent):
    s = coach_settings(coach_user)
    s.telegram_chat_id = 777
    s.save()
    n = log_action("создали 4 окна на чт, 12 ноября", link="/coach/")
    assert n.user == coach_user and n.kind == K.COACH_ACTION and n.actor == "Вы" and n.read_at is not None
    assert sent == []


def test_coach_settings_lazy(coach_user):
    assert not CoachSettings.objects.exists()
    s = coach_settings(coach_user)
    assert s.pk and coach_settings(coach_user).pk == s.pk
    assert (s.notify_telegram, s.notify_client_booked, s.notify_client_cancelled, s.notify_hw_uploaded) == (True,) * 4
    assert s.morning_summary_at == "09:00" and s.telegram_chat_id is None
    assert s.morning_options == ["08:00", "09:00", "10:00"]  # P1: choices сняты, варианты — как у клиента


def test_coach_telegram_only_when_linked(coach_user, client_user, sent):
    notify_coach(K.CLIENT_BOOKED, client_user, "записалась")
    assert sent == []  # чат не подключён


def test_coach_telegram_sent_with_actor(coach_user, client_user, sent, settings):
    settings.SITE_URL = "http://localhost:8000"
    s = coach_settings(coach_user)
    s.telegram_chat_id = 555
    s.save()
    notify_coach(K.CLIENT_BOOKED, client_user, "записалась на чт, 12 ноября, 13:00–14:00", link="/coach/")
    assert sent == [(555, "Айгерим Сапарова записалась на чт, 12 ноября, 13:00–14:00\nhttp://localhost:8000/coach/")]


def test_coach_telegram_respects_duplicate_switch(coach_user, client_user, sent):
    s = coach_settings(coach_user)
    s.telegram_chat_id = 555
    s.notify_telegram = False
    s.save()
    notify_coach(K.CLIENT_BOOKED, client_user, "записалась")
    assert sent == []
    assert Notification.objects.filter(user=coach_user).count() == 1  # лента пишется всегда


@pytest.mark.parametrize("kind, field", [
    (K.CLIENT_BOOKED, "notify_client_booked"),
    (K.CLIENT_CANCELLED, "notify_client_cancelled"),
    (K.HW_UPLOADED, "notify_hw_uploaded"),
])
def test_coach_telegram_respects_kind_switch(coach_user, client_user, sent, kind, field):
    s = coach_settings(coach_user)
    s.telegram_chat_id = 555
    setattr(s, field, False)
    s.save()
    notify_coach(kind, client_user, "текст")
    assert sent == []
    setattr(s, field, True)
    s.save()
    notify_coach(kind, client_user, "текст")
    assert len(sent) == 1


def test_coach_filters():
    assert COACH_FILTERS == {"all": [K.CLIENT_BOOKED, K.CLIENT_CANCELLED, K.HW_UPLOADED, K.MORNING_SUMMARY],
                             "bookings": [K.CLIENT_BOOKED, K.CLIENT_CANCELLED],
                             "homework": [K.HW_UPLOADED], "mine": [K.COACH_ACTION]}


def test_client_telegram_unchanged(make_client, sent):
    user = make_client(telegram_chat_id=1, notify_telegram=True)
    notify(user, K.MOVED, "Тренировка перенесена")
    assert sent == [(1, "Тренировка перенесена")]


# ---------- вызовы из сервисов ----------

def _slot(d=THU, start=time(13), end=time(14)):
    return Slot.objects.create(date=d, start_time=start, end_time=end)


def test_client_book_notifies_coach(coach_user, client_user, sent):
    s = _slot()
    schedule_services.book(client_user, s.pk)
    n = Notification.objects.get(user=coach_user)
    assert n.kind == K.CLIENT_BOOKED and n.actor == "Айгерим Сапарова" and n.read_at is None
    assert n.text == "записалась на чт, 12 ноября, 13:00–14:00"
    assert n.link == reverse("coach_today") + "?day=2026-11-12"


def test_client_book_masculine(coach_user, make_client, sent):
    timur = make_client(phone="+77013334455", first_name="Тимур", last_name="Нургалиев")
    schedule_services.book(timur, _slot().pk)
    assert Notification.objects.get(user=coach_user).text.startswith("записался на ")


def test_failed_book_does_not_notify(coach_user, client_user, sent):
    s = _slot(d=MON, start=time(12), end=time(13))  # уже началось
    with pytest.raises(schedule_services.BookingError):
        schedule_services.book(client_user, s.pk)
    assert not Notification.objects.filter(user=coach_user).exists()


def test_client_cancel_notifies_coach(coach_user, client_user, sent):
    b = schedule_services.book(client_user, _slot(start=time(14), end=time(15)).pk)
    Notification.objects.all().delete()
    schedule_services.cancel_by_client(client_user, b.pk)
    n = Notification.objects.get(user=coach_user)
    assert n.kind == K.CLIENT_CANCELLED and n.actor == "Айгерим Сапарова"
    assert n.text == "отменила запись на чт, 12 ноября, 14:00"
    assert n.link == reverse("coach_today") + "?day=2026-11-12"


@pytest.fixture
def no_storage(monkeypatch):
    monkeypatch.setattr(storage_mod, "storage_for", lambda name: None)


def test_upload_and_replace_notify_coach(coach_user, client_user, sent, no_storage, clock):
    hw = hw_services.save_homework(client_user, MON, "file-1", 192, "local")
    n = Notification.objects.get(user=coach_user)
    assert n.kind == K.HW_UPLOADED and n.actor == "Айгерим Сапарова" and n.read_at is None
    assert n.text == "загрузила ДЗ за 9 ноября (3:12)"
    assert n.link == reverse("coach_review") + f"?hw={hw.pk}"
    hw_services.save_homework(client_user, MON, "file-2", 238, "local")
    last = Notification.objects.filter(user=coach_user).order_by("-id").first()
    assert last.text == "заменила видео ДЗ за 9 ноября (3:58)" and last.link == reverse("coach_review") + f"?hw={hw.pk}"


def test_upload_link_opens_this_homework(client, coach_user, client_user, make_client, sent, no_storage):
    other = make_client(phone="+77013334455", first_name="Тимур", last_name="Нургалиев")
    hw_services.save_homework(other, MON, "a", 60, "local")
    hw = hw_services.save_homework(client_user, MON, "b", 60, "local")
    link = Notification.objects.get(user=coach_user, actor="Айгерим Сапарова").link
    client.force_login(coach_user)
    resp = client.get(link)
    assert resp.status_code == 200
    assert resp.context["hw"].pk == hw.pk
