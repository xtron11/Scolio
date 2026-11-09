"""Шифрование refresh-токена Google Диска: Fernet, ключ = urlsafe_b64(sha256(SECRET_KEY)).

Смена SECRET_KEY делает старый токен нечитаемым — Диск нужно подключить заново (см. README).
"""
import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings


class DecryptError(Exception):
    """Токен не расшифровывается (сменился SECRET_KEY или данные повреждены)."""


def _fernet() -> Fernet:
    key = base64.urlsafe_b64encode(hashlib.sha256(settings.SECRET_KEY.encode("utf-8")).digest())
    return Fernet(key)


def encrypt(value: str) -> str:
    return _fernet().encrypt(value.encode("utf-8")).decode("ascii")


def decrypt(value: str) -> str:
    try:
        return _fernet().decrypt(value.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError) as exc:
        raise DecryptError("Не удалось расшифровать токен Google Диска") from exc
