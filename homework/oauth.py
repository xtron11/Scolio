"""OAuth Google для Диска инструктора: ссылка на согласие и обмен кода на refresh-токен."""
import logging
from urllib.parse import urlencode

import requests
from django.conf import settings
from django.urls import reverse

from .storage import SCOPE, TOKEN_URI

logger = logging.getLogger(__name__)

AUTH_URI = "https://accounts.google.com/o/oauth2/v2/auth"


class OAuthError(Exception):
    def __init__(self, message):
        super().__init__(message)
        self.message = message


def redirect_uri() -> str:
    return settings.SITE_URL.rstrip("/") + reverse("drive_callback")


def auth_url(state: str) -> str:
    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": redirect_uri(),
        "response_type": "code",
        "scope": SCOPE,
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
        "state": state,
    }
    return f"{AUTH_URI}?{urlencode(params)}"


def exchange_code(code: str) -> str:
    """Код авторизации → refresh-токен. Ошибка → OAuthError (без подробностей ответа в логах)."""
    try:
        resp = requests.post(TOKEN_URI, data={
            "code": code,
            "client_id": settings.GOOGLE_CLIENT_ID,
            "client_secret": settings.GOOGLE_CLIENT_SECRET,
            "redirect_uri": redirect_uri(),
            "grant_type": "authorization_code",
        }, timeout=15)
    except requests.RequestException as exc:
        logger.warning("OAuth: Google недоступен: %s", type(exc).__name__)
        raise OAuthError("Google не отвечает — попробуйте подключить Диск ещё раз") from exc
    if resp.status_code != 200:
        logger.warning("OAuth: обмен кода отклонён, статус %s", resp.status_code)
        raise OAuthError("Google отклонил подключение — попробуйте ещё раз")
    try:
        data = resp.json()
    except ValueError as exc:
        raise OAuthError("Google отклонил подключение — попробуйте ещё раз") from exc
    granted = (data.get("scope") or SCOPE).split()
    if SCOPE not in granted:
        raise OAuthError("Нужно разрешить доступ к файлам Диска — подключите ещё раз")
    token = data.get("refresh_token")
    if not token:
        raise OAuthError("Google не выдал ключ доступа — подключите Диск ещё раз")
    return token
