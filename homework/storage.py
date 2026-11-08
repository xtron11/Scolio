"""Хранилище видео ДЗ. Таск 01 — только статус для бокового меню; адаптеры Drive/Local добавляет таск «Домашки»."""
from django.conf import settings

from .models import DriveCredential


def drive_status() -> dict:
    """{"mode": "drive"|"local"|"off", "used": int|None, "total": int|None} — байты; квоту заполняет DriveStorage."""
    if DriveCredential.objects.exists():
        return {"mode": "drive", "used": None, "total": None}
    if settings.DEBUG:
        return {"mode": "local", "used": None, "total": None}
    return {"mode": "off", "used": None, "total": None}
