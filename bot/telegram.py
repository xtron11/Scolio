"""Отправка сообщений через Telegram Bot API (синхронно, requests, таймаут 5 с). Никогда не бросает."""
import logging

import requests
from django.conf import settings

logger = logging.getLogger(__name__)

API_URL = "https://api.telegram.org/bot{token}/sendMessage"
TIMEOUT_SEC = 5


def send_message(chat_id, text) -> bool:
    """True — сообщение принято Telegram; False — бот не настроен или ошибка (записана в лог)."""
    token = getattr(settings, "TELEGRAM_BOT_TOKEN", "")
    if not token or not chat_id:
        return False
    try:
        resp = requests.post(
            API_URL.format(token=token),
            json={"chat_id": chat_id, "text": text, "disable_web_page_preview": True},
            timeout=TIMEOUT_SEC,
        )
    except Exception as exc:  # сеть, таймаут, что угодно — действие пользователя не должно ломаться
        logger.warning("Telegram: не удалось отправить сообщение (%s)", type(exc).__name__)
        return False
    if not getattr(resp, "ok", False):
        logger.warning("Telegram: ответ %s", getattr(resp, "status_code", "?"))
        return False
    return True
