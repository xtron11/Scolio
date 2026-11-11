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
    K.NO_SHOW: ("Вы не пришли на тренировку", "cancelled", "warn", "Загрузить видео"),
    # лента инструктора: заголовок — подпись строки («13:08 · домашка»), тон — цвет иконки из макета 10
    K.CLIENT_BOOKED: ("запись", "calendar", "booking", "Расписание"),
    K.CLIENT_CANCELLED: ("отмена", "cancelled", "cancel", "Расписание"),
    K.HW_UPLOADED: ("домашка", "video", "hw", "Проверить"),
    K.COACH_ACTION: ("ваше действие", "pencil", "mine", "Открыть"),
    K.MORNING_SUMMARY: ("сводка", "clock", "mine", "Расписание"),
}


# Клиентка (макет 11): вид → (заголовок, иконка, тон, подпись действия). Тон — цвет круглой иконки.
CLIENT_KIND_DISPLAY = {
    K.SLOTS_OPENED: ("Новые окна на неделю", "plus", "peach", "Записаться"),
    K.BOOKED: ("Инструктор записал вас", "calendar", "blue", "Мои записи"),
    K.MOVED: ("Тренировка перенесена", "calendar", "blue", "Мои записи"),
    K.CANCELLED_BY_COACH: ("Тренировка отменена", "cancelled", "cancel", "Загрузить видео"),
    K.REMOVED: ("Вас убрали с тренировки", "cancelled", "cancel", "Мои записи"),
    K.HW_CHECKED: ("Домашка проверена", "checked", "ok", "Открыть видео"),
    K.HW_REMINDER: ("Напоминание", "clock", "pending", "Загрузить видео"),
    K.LESSON_REMINDER: ("Завтра тренировка", "clock", "pending", "Мои записи"),
    K.NO_SHOW: ("Вы не пришли на тренировку", "cancelled", "cancel", "Загрузить видео"),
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


def day_title(day, today) -> str:
    """Заголовок группы ленты инструктора: «Сегодня» / «Вчера, 8 ноября» / «6 ноября» (другой год — с годом)."""
    text = f"{day.day} {MONTHS_GEN[day.month - 1]}"
    if day == today:
        return "Сегодня"
    if day == today - timedelta(days=1):
        return f"Вчера, {text}"
    return text if day.year == today.year else f"{text} {day.year}"


def coach_groups(notifications, now) -> list[dict]:
    """Лента инструктора по дням: [{title, items: [{n, tag, icon, tone, action, time, unread}]}]."""
    groups: list[dict] = []
    for item in decorate(notifications, now):
        local = item["n"].created_at.astimezone(now.tzinfo)
        title = day_title(local.date(), now.date())
        item["tag"] = item["title"]
        item["time"] = f"{local:%H:%M}"
        if not groups or groups[-1]["title"] != title:
            groups.append({"title": title, "items": []})
        groups[-1]["items"].append(item)
    return groups


def client_items(notifications, now) -> list[dict]:
    """Лента клиентки: [{n, title, icon, tone, action, time «09:12», day, unread}]."""
    items = []
    for n in notifications:
        title, icon, tone, action = CLIENT_KIND_DISPLAY.get(n.kind, (n.get_kind_display(), "clock", "pending", "Открыть"))
        local = n.created_at.astimezone(now.tzinfo)
        items.append({"n": n, "title": title, "icon": icon, "tone": tone, "action": action,
                      "time": f"{local:%H:%M}", "day": local.date(), "unread": n.read_at is None})
    return items


def client_group_title(day, today) -> str:
    """«Сегодня» / «Вчера» / «7 ноября» (другой год — с годом)."""
    if day == today:
        return "Сегодня"
    if day == today - timedelta(days=1):
        return "Вчера"
    text = f"{day.day} {MONTHS_GEN[day.month - 1]}"
    return text if day.year == today.year else f"{text} {day.year}"


def client_groups(items, now=None) -> list[tuple[str, list[dict]]]:
    """Элементы `client_items` (новые сверху) → [(заголовок дня, элементы)]."""
    from core import timeutil

    today = (now or timeutil.now_local()).date()
    groups: list[tuple[str, list[dict]]] = []
    for item in items:
        title = client_group_title(item["day"], today)
        if not groups or groups[-1][0] != title:
            groups.append((title, []))
        groups[-1][1].append(item)
    return groups
