"""Как показывать уведомления: заголовок, иконка, тон и подпись ссылки по виду; относительное время."""
from datetime import timedelta

from .models import Notification

K = Notification.Kind

MONTHS_GEN = ["января", "февраля", "марта", "апреля", "мая", "июня",
              "июля", "августа", "сентября", "октября", "ноября", "декабря"]

# вид → (заголовок, иконка, тон, подпись ссылки). Иконки и тона — из макета 03-client-notifications.
KIND_DISPLAY = {
    K.SLOTS_OPENED: ("Открыта запись", "calendar", "ok", "Выбрать время"),
    K.BOOKED: ("Инструктор записал вас", "calendar", "ok", "Мои записи"),
    K.MOVED: ("Тренировка перенесена", "moved", "ok", "Мои записи"),
    K.CANCELLED_BY_COACH: ("Тренировка отменена", "cancelled", "warn", "Загрузить видео"),
    K.REMOVED: ("Вас убрали с тренировки", "cancelled", "warn", "Мои записи"),
    K.HW_CHECKED: ("ДЗ проверено", "checked", "ok", "Посмотреть заметку"),
    K.HW_REMINDER: ("Напоминание о ДЗ", "clock", "warn", "Загрузить видео"),
    K.LESSON_REMINDER: ("Завтра тренировка", "clock", "warn", "Мои записи"),
}


def relative_time(dt, now) -> str:
    """«сегодня, 14:05» / «вчера, 21:40» / «7 ноября» / «31 декабря 2025» (другой год)."""
    local = dt.astimezone(now.tzinfo)
    day = local.date()
    if day == now.date():
        return f"сегодня, {local:%H:%M}"
    if day == now.date() - timedelta(days=1):
        return f"вчера, {local:%H:%M}"
    text = f"{day.day} {MONTHS_GEN[day.month - 1]}"
    return text if day.year == now.year else f"{text} {day.year}"


def decorate(notifications, now) -> list[dict]:
    items = []
    for n in notifications:
        title, icon, tone, action = KIND_DISPLAY.get(n.kind, (n.get_kind_display(), "clock", "ok", "Открыть"))
        items.append({"n": n, "title": title, "icon": icon, "tone": tone, "action": action,
                      "time": relative_time(n.created_at, now), "unread": n.read_at is None})
    return items
