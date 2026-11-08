"""notify() — единственная точка создания уведомлений (колокольчик + Telegram)."""
import logging

from django.conf import settings

from bot import telegram
from core import timeutil

from .models import Notification

logger = logging.getLogger(__name__)


def _absolute(link: str) -> str:
    if link.startswith("/"):
        return settings.SITE_URL.rstrip("/") + link
    return link


def notify(user, kind, text, link="") -> Notification:
    """Создаёт Notification; если у клиента есть telegram_chat_id и включено notify_telegram — дублирует в бот."""
    notification = Notification.objects.create(
        user=user, kind=kind, text=text, link=link or "", created_at=timeutil.now_local()
    )
    profile = getattr(user, "profile", None) if user.is_client else None
    if profile is not None and profile.telegram_chat_id and profile.notify_telegram:
        message = text
        if link:
            message = f"{text}\n{_absolute(link)}"
        try:
            telegram.send_message(profile.telegram_chat_id, message)
        except Exception:
            logger.exception("notify: ошибка отправки в Telegram")
    return notification
