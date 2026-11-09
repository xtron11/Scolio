"""Привязка Telegram по одноразовой ссылке. Без сети: бот только вызывает consume_start."""
import secrets
from datetime import timedelta

from django.conf import settings

from accounts.models import ClientProfile
from core import timeutil

from .models import TelegramLinkToken

TOKEN_TTL = timedelta(minutes=30)

LINKED_TEXT = "Готово! Уведомления Scolio будут приходить сюда."
EXPIRED_TEXT = "Ссылка устарела — откройте её заново в настройках"
GREETING_TEXT = "Здравствуйте! Чтобы подключить уведомления Scolio, откройте ссылку из настроек на сайте."
NOT_CONFIGURED_TEXT = "Бот не настроен"


def is_configured() -> bool:
    return bool(getattr(settings, "TELEGRAM_BOT_TOKEN", "") and getattr(settings, "TELEGRAM_BOT_USERNAME", ""))


def create_link(user) -> str:
    """Одноразовая ссылка https://t.me/<бот>?start=<токен>; токен живёт 30 минут, прежние неиспользованные гасятся."""
    TelegramLinkToken.objects.filter(user=user, used_at__isnull=True).delete()
    token = secrets.token_urlsafe(24)
    TelegramLinkToken.objects.create(user=user, token=token, created_at=timeutil.now_local())
    username = settings.TELEGRAM_BOT_USERNAME.lstrip("@")
    return f"https://t.me/{username}?start={token}"


def consume_start(token, chat_id) -> str:
    """Обработка «/start <токен>»: сохраняет chat_id клиента, гасит токен, возвращает текст ответа."""
    token = (token or "").strip()
    if not token:
        return GREETING_TEXT
    now = timeutil.now_local()
    link = (TelegramLinkToken.objects.select_related("user")
            .filter(token=token, used_at__isnull=True).first())
    if link is None or now - link.created_at > TOKEN_TTL or not link.user.is_active:
        return EXPIRED_TEXT
    profile, _ = ClientProfile.objects.get_or_create(user=link.user)
    # один чат — один клиент: прежние привязки этого чата снимаются
    ClientProfile.objects.filter(telegram_chat_id=chat_id).exclude(pk=profile.pk).update(telegram_chat_id=None)
    profile.telegram_chat_id = chat_id
    profile.save(update_fields=["telegram_chat_id"])
    link.used_at = now
    link.save(update_fields=["used_at"])
    return LINKED_TEXT


def unlink(user) -> None:
    ClientProfile.objects.filter(user=user).update(telegram_chat_id=None)
