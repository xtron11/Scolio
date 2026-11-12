"""Единственная точка уведомлений: notify() (лента + Telegram), notify_coach() — события клиентов для инструктора,
log_action() — действия самого инструктора (сразу прочитаны, без Telegram); visible()/unread_count()/clear() — лента."""
import logging

from django.conf import settings

from bot import telegram
from core import timeutil

from .models import Notification

logger = logging.getLogger(__name__)

K = Notification.Kind

# Фильтры ленты инструктора (?f=…). «Все» — события клиентов и сводка; свои действия — отдельно, «Мои действия».
COACH_FILTERS = {
    "all": [K.CLIENT_BOOKED, K.CLIENT_CANCELLED, K.HW_UPLOADED, K.MORNING_SUMMARY],
    "bookings": [K.CLIENT_BOOKED, K.CLIENT_CANCELLED],
    "homework": [K.HW_UPLOADED],
    "mine": [K.COACH_ACTION],
}

# Вид события → переключатель в CoachSettings, который разрешает дубль в Telegram.
COACH_KIND_SWITCH = {
    K.CLIENT_BOOKED: "notify_client_booked",
    K.CLIENT_CANCELLED: "notify_client_cancelled",
    K.HW_UPLOADED: "notify_hw_uploaded",
}

YOU = "Вы"


def _absolute(link: str) -> str:
    if link.startswith("/"):
        return settings.SITE_URL.rstrip("/") + link
    return link


def kind_allowed(coach_settings, kind) -> bool:
    """Можно ли дублировать этот вид инструктору в Telegram. COACH_ACTION — никогда."""
    if kind == K.COACH_ACTION:
        return False
    field = COACH_KIND_SWITCH.get(kind)
    return field is None or bool(getattr(coach_settings, field))


def _telegram_chat(user, kind):
    """chat_id для дубля в Telegram или None."""
    if user.is_client:
        profile = getattr(user, "profile", None)
        if profile is not None and profile.telegram_chat_id and profile.notify_telegram:
            return profile.telegram_chat_id
        return None
    if user.is_coach:
        from accounts.models import CoachSettings

        cs = CoachSettings.objects.filter(user=user).first()
        if cs is not None and cs.telegram_chat_id and cs.notify_telegram and kind_allowed(cs, kind):
            return cs.telegram_chat_id
    return None


def notify(user, kind, text, link="", actor="", read=False) -> Notification:
    """Создаёт Notification; при подключённом Telegram и включённых переключателях — дублирует в бот."""
    now = timeutil.now_local()
    notification = Notification.objects.create(
        user=user, kind=kind, text=text, link=link or "", actor=actor or "",
        created_at=now, read_at=now if read else None,
    )
    chat_id = _telegram_chat(user, kind)
    if chat_id:
        message = f"{actor} {text}" if actor else text
        if link:
            message = f"{message}\n{_absolute(link)}"
        try:
            telegram.send_message(chat_id, message)
        except Exception:
            logger.exception("notify: ошибка отправки в Telegram")
    return notification


def _coach():
    from accounts.services import get_coach

    return get_coach()


def notify_coach(kind, actor, text, link="") -> Notification | None:
    """Событие клиента в ленту инструктора. actor — User (берётся display_name) или строка. Нет инструктора — None."""
    coach = _coach()
    if coach is None:
        return None
    name = actor.display_name if hasattr(actor, "display_name") else str(actor or "")
    return notify(coach, kind, text, link, actor=name)


def log_action(text, link="") -> Notification | None:
    """Действие инструктора: строка «Вы …», сразу прочитанная, в Telegram не уходит."""
    coach = _coach()
    if coach is None:
        return None
    return notify(coach, K.COACH_ACTION, text, link, actor=YOU, read=True)


# ---------- лента: что видно, счётчик, очистка ----------

def visible(user):
    """Уведомления пользователя в списках — без очищенных."""
    return Notification.objects.filter(user=user, cleared_at__isnull=True)


def unread_count(user) -> int:
    return visible(user).filter(read_at__isnull=True).count()


def clear(user, kinds=None) -> int:
    """«Очистить»: скрыть видимые уведомления пользователя (kinds — только эти виды; None — все).
    Строки не удаляются: bot.reminders дедуплицирует напоминания по наличию Notification за сегодня."""
    now = timeutil.now_local()
    qs = visible(user)
    if kinds is not None:
        qs = qs.filter(kind__in=kinds)
    qs.filter(read_at__isnull=True).update(read_at=now)
    return qs.update(cleared_at=now)
