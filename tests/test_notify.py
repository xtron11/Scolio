import pytest

from bot import telegram
from notifications.models import Notification
from notifications.services import notify


@pytest.fixture
def sent(monkeypatch):
    calls = []

    def fake_send(chat_id, text):
        calls.append((chat_id, text))
        return True

    monkeypatch.setattr(telegram, "send_message", fake_send)
    return calls


def test_notify_creates_notification_without_telegram(client_user, sent):
    n = notify(client_user, Notification.Kind.BOOKED, "Инструктор записал вас на чт, 12 ноября, 13:00", "/booking/")
    assert isinstance(n, Notification)
    assert n.pk and n.user == client_user and n.kind == "booked" and n.read_at is None
    assert n.link == "/booking/"
    assert sent == []


def test_notify_sends_to_telegram_when_linked_and_enabled(make_client, sent, settings):
    settings.SITE_URL = "http://localhost:8000"
    user = make_client(telegram_chat_id=123456, notify_telegram=True)
    notify(user, Notification.Kind.HW_REMINDER, "Не забудьте загрузить ДЗ за сегодня", "/homework/")
    assert len(sent) == 1
    chat_id, text = sent[0]
    assert chat_id == 123456
    assert "Не забудьте загрузить ДЗ за сегодня" in text
    assert "http://localhost:8000/homework/" in text


def test_notify_skips_telegram_when_disabled(make_client, sent):
    user = make_client(telegram_chat_id=123456, notify_telegram=False)
    notify(user, Notification.Kind.MOVED, "Тренировка перенесена")
    assert sent == []
    assert Notification.objects.filter(user=user).count() == 1


def test_notify_survives_telegram_exception(make_client, monkeypatch):
    user = make_client(telegram_chat_id=1, notify_telegram=True)

    def boom(chat_id, text):
        raise RuntimeError("network down")

    monkeypatch.setattr(telegram, "send_message", boom)
    n = notify(user, Notification.Kind.REMOVED, "Вас убрали с тренировки")
    assert Notification.objects.filter(pk=n.pk).exists()


def test_notify_for_coach_without_profile(coach_user, sent):
    n = notify(coach_user, Notification.Kind.HW_CHECKED, "текст")
    assert n.pk and sent == []


def test_send_message_without_token_returns_false_and_no_network(settings, monkeypatch):
    settings.TELEGRAM_BOT_TOKEN = ""

    def no_network(*a, **kw):
        raise AssertionError("сеть вызывать нельзя")

    monkeypatch.setattr(telegram.requests, "post", no_network)
    assert telegram.send_message(1, "x") is False


def test_send_message_swallows_errors(settings, monkeypatch):
    settings.TELEGRAM_BOT_TOKEN = "test-token"

    def fail(*a, **kw):
        raise ConnectionError("down")

    monkeypatch.setattr(telegram.requests, "post", fail)
    assert telegram.send_message(1, "x") is False


def test_send_message_ok(settings, monkeypatch):
    settings.TELEGRAM_BOT_TOKEN = "test-token"
    seen = {}

    class Resp:
        ok = True
        status_code = 200

    def fake_post(url, json=None, timeout=None, **kw):
        seen.update(url=url, json=json, timeout=timeout)
        return Resp()

    monkeypatch.setattr(telegram.requests, "post", fake_post)
    assert telegram.send_message(42, "привет") is True
    assert seen["url"].endswith("/sendMessage")
    assert seen["json"]["chat_id"] == 42 and seen["json"]["text"] == "привет"
    assert seen["timeout"] == 5
