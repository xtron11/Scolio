"""Таск 06: привязка Telegram — consume_start без сети, ссылки, отключение, runbot без токена."""
from datetime import timedelta

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.urls import reverse

from accounts.models import ClientProfile
from bot import services
from bot.models import TelegramLinkToken
from core import timeutil


@pytest.fixture
def bot_env(settings):
    settings.TELEGRAM_BOT_TOKEN = "test-token"
    settings.TELEGRAM_BOT_USERNAME = "scolio_test_bot"


def chat_id_of(user):
    return ClientProfile.objects.get(user=user).telegram_chat_id


def test_create_link_builds_deeplink_with_one_time_token(client_user, bot_env):
    url = services.create_link(client_user)
    token = TelegramLinkToken.objects.get(user=client_user)
    assert url == f"https://t.me/scolio_test_bot?start={token.token}"
    assert token.used_at is None


def test_consume_start_saves_chat_id_and_burns_token(client_user, bot_env):
    url = services.create_link(client_user)
    token = url.split("start=")[1]
    assert services.consume_start(token, 555) == "Готово! Уведомления Scolio будут приходить сюда."
    assert chat_id_of(client_user) == 555
    assert TelegramLinkToken.objects.get(token=token).used_at is not None
    # токен одноразовый
    assert services.consume_start(token, 777) == "Ссылка устарела — откройте её заново в настройках"
    assert chat_id_of(client_user) == 555


def test_consume_start_expired_token(client_user, bot_env, monkeypatch):
    token = services.create_link(client_user).split("start=")[1]
    later = timeutil.now_local() + timedelta(minutes=31)
    monkeypatch.setattr(timeutil, "now_local", lambda: later)
    assert services.consume_start(token, 555) == "Ссылка устарела — откройте её заново в настройках"
    assert chat_id_of(client_user) is None


def test_consume_start_token_valid_just_before_30_minutes(client_user, bot_env, monkeypatch):
    token = services.create_link(client_user).split("start=")[1]
    later = timeutil.now_local() + timedelta(minutes=29)
    monkeypatch.setattr(timeutil, "now_local", lambda: later)
    assert services.consume_start(token, 555).startswith("Готово")


@pytest.mark.parametrize("token", ["no-such-token", "", None])
def test_consume_start_unknown_or_missing_token(client_user, token):
    assert services.consume_start(token, 555) != "Готово! Уведомления Scolio будут приходить сюда."
    assert chat_id_of(client_user) is None


def test_new_link_replaces_previous_unused_one(client_user, bot_env):
    first = services.create_link(client_user).split("start=")[1]
    services.create_link(client_user)
    assert services.consume_start(first, 555) == "Ссылка устарела — откройте её заново в настройках"


def test_chat_belongs_to_one_client_only(make_client, bot_env):
    a = make_client(phone="+77010000001")
    b = make_client(phone="+77010000002")
    services.consume_start(services.create_link(a).split("start=")[1], 555)
    services.consume_start(services.create_link(b).split("start=")[1], 555)
    assert chat_id_of(a) is None
    assert chat_id_of(b) == 555


def test_telegram_link_view_redirects_to_bot(client, client_user, bot_env):
    client.force_login(client_user)
    response = client.post(reverse("telegram_link"))
    token = TelegramLinkToken.objects.get(user=client_user).token
    assert response.status_code == 302
    assert response["Location"] == f"https://t.me/scolio_test_bot?start={token}"


def test_telegram_link_without_bot_settings_says_not_configured(client, client_user, settings):
    settings.TELEGRAM_BOT_TOKEN = ""
    client.force_login(client_user)
    response = client.post(reverse("telegram_link"), follow=True)
    assert "Бот не настроен" in [str(m) for m in response.context["messages"]]
    assert not TelegramLinkToken.objects.exists()


def test_settings_page_shows_bot_not_configured(client, client_user, settings):
    settings.TELEGRAM_BOT_TOKEN = ""
    client.force_login(client_user)
    html = client.get(reverse("client_settings")).content.decode()
    assert "Бот не настроен" in html


def test_telegram_link_is_post_only_and_for_both_roles(client, client_user, coach_user, bot_env):
    client.force_login(client_user)
    assert client.get(reverse("telegram_link")).status_code == 405
    client.force_login(coach_user)
    resp = client.post(reverse("telegram_link"))
    assert resp.status_code == 302 and resp.url.startswith("https://t.me/scolio_test_bot?start=")
    assert TelegramLinkToken.objects.filter(user=coach_user).exists()
    assert not ClientProfile.objects.filter(user=coach_user).exists()


def test_telegram_link_requires_login(client, db, bot_env):
    resp = client.post(reverse("telegram_link"))
    assert resp.status_code == 302 and "/login/" in resp.url
    assert not TelegramLinkToken.objects.exists()


def test_unlink_clears_chat_id(client, make_client):
    user = make_client(telegram_chat_id=999)
    client.force_login(user)
    client.post(reverse("telegram_unlink"))
    assert chat_id_of(user) is None


def test_runbot_without_token_exits_with_clear_message(settings):
    settings.TELEGRAM_BOT_TOKEN = ""
    with pytest.raises(CommandError, match="TELEGRAM_BOT_TOKEN"):
        call_command("runbot")
