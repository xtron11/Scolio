"""Как показывать уведомления: заголовок, иконка, тон и подпись ссылки по виду; относительное время."""
import re
from datetime import timedelta

from core import timeutil

from .models import Notification

K = Notification.Kind

MONTHS_GEN = ["января", "февраля", "марта", "апреля", "мая", "июня",
              "июля", "августа", "сентября", "октября", "ноября", "декабря"]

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
    K.LESSON_TYPE: ("Сменился тип занятий", "calendar", "blue", "Записаться"),
}
# До своего вида смена типа уходила видом SLOTS_OPENED; такие строки узнаются по тексту (сами не переписываются, ADR 0021).
_LEGACY_LESSON_TYPE = "Инструктор перевёл вас"


def _client_kind(n):
    if n.kind == K.SLOTS_OPENED and (n.text or "").startswith(_LEGACY_LESSON_TYPE):
        return K.LESSON_TYPE
    return n.kind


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


def day_title(day, today) -> str:
    """Заголовок группы ленты инструктора: «Сегодня» / «Вчера, 8 ноября» / «6 ноября» (другой год — с годом)."""
    text = f"{day.day} {MONTHS_GEN[day.month - 1]}"
    if day == today:
        return "Сегодня"
    if day == today - timedelta(days=1):
        return f"Вчера, {text}"
    return text if day.year == today.year else f"{text} {day.year}"


# Лента инструктора (CN-notifications): вид → (иконка, тон, подпись действия). Тон — цвет круглой иконки.
COACH_KIND_DISPLAY = {
    K.HW_UPLOADED: ("video", "hw", "Проверить"),
    K.CLIENT_BOOKED: ("calendar", "booking", "Открыть день"),
    K.CLIENT_CANCELLED: ("cancel", "cancel", "Открыть день"),
    K.MORNING_SUMMARY: ("sun", "summary", "Расписание"),
    K.COACH_ACTION: ("pencil", "mine", ""),
}
_HW_UPLOADED = re.compile(r"^(загрузил\w*) ДЗ \((\d+:\d\d)\)$")
_HW_REPLACED = re.compile(r"^(заменил\w*) видео ДЗ \((\d+:\d\d)\)$")
_HW_DELETED = re.compile(r"^(удалил\w*) ДЗ за (.+)$")
_BOOKED = re.compile(r"^(записал\w*) на (.+)$")
_CANCELLED = re.compile(r"^(отменил\w*) запись на (.+)$")


def _upper_first(text: str) -> str:
    return text[:1].upper() + text[1:]


def _coach_sentence(n) -> tuple[str, str]:
    """(заголовок-предложение, описание) из kind/actor/text — при показе; сохранённые строки не переписываются (ADR 0021)."""
    text = (n.text or "").strip()
    if n.kind == K.MORNING_SUMMARY:
        return "Утренняя сводка", text
    if n.kind == K.COACH_ACTION:
        return f"{n.actor or 'Вы'} {text}".strip(), ""
    who = (n.actor or "").split(" ")[0]
    if n.kind == K.HW_UPLOADED:
        if m := _HW_UPLOADED.match(text):
            return f"{who} {m[1]} домашку", f"Видео, {m[2]}."
        if m := _HW_REPLACED.match(text):
            return f"{who} {m[1]} видео", f"Видео, {m[2]}."
        if m := _HW_DELETED.match(text):
            return f"{who} {m[1]} домашку", f"За {m[2]}."
    elif n.kind == K.CLIENT_BOOKED and (m := _BOOKED.match(text)):
        return f"{who} {m[1]}", f"{_upper_first(m[2])}."
    elif n.kind == K.CLIENT_CANCELLED and (m := _CANCELLED.match(text)):
        return f"{who} {m[1]} запись", f"{_upper_first(m[2])} — окно снова свободно."
    return f"{who} {text}".strip(), ""


def coach_row(n) -> dict:
    """Строка ленты инструктора по доске CN-notifications:
    {n, icon, tone, title, text, action_label, action_url, time «13:08», unread}. Время — по Алматы."""
    from django.urls import reverse

    icon, tone, action = COACH_KIND_DISPLAY.get(n.kind, ("clock", "mine", ""))
    title, text = _coach_sentence(n)
    has_action = bool(action and n.link)
    return {"n": n, "icon": icon, "tone": tone, "title": title, "text": text,
            "action_label": action if has_action else "",
            "action_url": reverse("notification_open", args=[n.pk]) if has_action else "",
            "time": f"{n.created_at.astimezone(timeutil.now_local().tzinfo):%H:%M}", "unread": n.read_at is None}


def coach_groups(notifications, now) -> list[dict]:
    """Лента инструктора по дням: [{title, items: [coach_row]}]."""
    groups: list[dict] = []
    for n in notifications:
        title = day_title(n.created_at.astimezone(now.tzinfo).date(), now.date())
        if not groups or groups[-1]["title"] != title:
            groups.append({"title": title, "items": []})
        groups[-1]["items"].append(coach_row(n))
    return groups


def client_items(notifications, now) -> list[dict]:
    """Лента клиентки: [{n, title, icon, tone, action, time «09:12», day, unread}]."""
    items = []
    for n in notifications:
        title, icon, tone, action = CLIENT_KIND_DISPLAY.get(_client_kind(n), (n.get_kind_display(), "clock", "pending", "Открыть"))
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
