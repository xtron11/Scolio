"""Единственный источник «сейчас» и «сегодня» (пояс Asia/Almaty). Тесты подменяют now_local."""
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from django.conf import settings
from django.utils import timezone

_TZ_NAME = "Asia/Almaty"


def _tz() -> ZoneInfo:
    return ZoneInfo(getattr(settings, "TIME_ZONE", _TZ_NAME) or _TZ_NAME)


def now_local() -> datetime:
    """Текущий момент, aware, в поясе Asia/Almaty."""
    return timezone.now().astimezone(_tz())


def today() -> date:
    """Сегодняшняя дата по Алматы."""
    return now_local().date()


def local_dt(d: date, t: time) -> datetime:
    """Дата + время по Алматы → aware datetime."""
    return datetime.combine(d, t).replace(tzinfo=_tz())


def default_now() -> datetime:
    """Для default= полей моделей: вызывает now_local() в момент создания (уважает подмену в тестах)."""
    return now_local()
