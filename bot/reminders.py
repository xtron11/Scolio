"""Напоминания: ДЗ (в выбранное клиентом время), тренировка накануне вечером, утренняя сводка инструктору.
Повторный запуск не дублирует."""
from datetime import datetime, time, timedelta

from django.urls import reverse

from accounts.models import User
from accounts.services import coach_settings, get_coach
from core import timeutil
from homework.models import Homework
from notifications.models import Notification
from notifications.services import notify
from schedule import dates
from schedule.models import Booking
from schedule.services import homework_required_ids

LESSON_REMINDER_FROM = time(18, 0)


def hw_pending_clients(today) -> list:
    """Активные клиенты, которым ДЗ сегодня нужно (нет тренировки) и которые его ещё не сдали."""
    done = set(Homework.objects.filter(date=today).values_list("client_id", flat=True))
    clients = (User.objects.filter(role=User.Role.CLIENT, is_active=True)
               .select_related("profile").order_by("last_name", "first_name", "pk"))
    clients = [c for c in clients if c.pk not in done]
    required = homework_required_ids(clients, today)
    return [c for c in clients if c.pk in required]


def reminded_today_ids(today) -> set:
    start = timeutil.local_dt(today, time(0, 0))
    return set(Notification.objects.filter(kind=Notification.Kind.HW_REMINDER, created_at__gte=start,
                                           created_at__lt=start + timedelta(days=1))
               .values_list("user_id", flat=True))


def hw_reminder_text(client) -> str:
    """«Карина, напоминаю: пришлите видео домашки за сегодня до 23:59.» — у каждого своё имя (C1-remind)."""
    name = (client.first_name or "").strip()
    head = f"{name}, напоминаю" if name else "Напоминаю"
    return f"{head}: пришлите видео домашки за сегодня до 23:59."


def remind_targets(today) -> list:
    """Кому «Напомнить» отправит сейчас: ДЗ нужно, не сдали и сегодня ещё не напоминали."""
    reminded = reminded_today_ids(today)
    return [c for c in hw_pending_clients(today) if c.pk not in reminded]


def _send_hw(client) -> None:
    notify(client, Notification.Kind.HW_REMINDER, hw_reminder_text(client), reverse("client_homework"))


def remind_all_now() -> int:
    """Кнопка инструктора: hw_reminder со своим именем каждому, кто сегодня ещё не сдал (и кому ДЗ нужно)
    и кому сегодня не напоминали."""
    clients = remind_targets(timeutil.today())
    for client in clients:
        _send_hw(client)
    return len(clients)


def _hw_time(client):
    profile = getattr(client, "profile", None)
    raw = profile.remind_hw_at if profile is not None else "20:00"
    if raw == "off":
        return None
    try:
        return datetime.strptime(raw, "%H:%M").time()
    except ValueError:
        return None


def _run_hw(now) -> int:
    today = now.date()
    reminded = reminded_today_ids(today)
    sent = 0
    for client in hw_pending_clients(today):
        at = _hw_time(client)
        if at is None or now.time() < at or client.pk in reminded:
            continue
        _send_hw(client)
        sent += 1
    return sent


def _run_lessons(now) -> int:
    if now.time() < LESSON_REMINDER_FROM:
        return 0
    tomorrow = now.date() + timedelta(days=1)
    bookings = (Booking.objects.filter(date=tomorrow, status=Booking.Status.ACTIVE, reminder_sent_at__isnull=True)
                .select_related("client", "client__profile", "slot"))
    sent = 0
    for booking in bookings:
        profile = getattr(booking.client, "profile", None)
        if not booking.client.is_active or profile is None or not profile.notify_lesson_reminder:
            continue
        notify(booking.client, Notification.Kind.LESSON_REMINDER,
               f"Завтра тренировка в {dates.hm(booking.slot.start_time)}", reverse("client_bookings"))
        booking.reminder_sent_at = now
        booking.save(update_fields=["reminder_sent_at"])
        sent += 1
    return sent


# ---------- утренняя сводка инструктора ----------

def morning_text(today) -> str:
    """«Сегодня 2 тренировки: 12:00 Айгерим Сапарова, 13:00 Дана Касымова, Мария Лим · ДЗ ждут проверки: 7».
    Тренировка — окно с активными записями; люди группы — через запятую после времени окна."""
    bookings = (Booking.objects.filter(date=today, status=Booking.Status.ACTIVE)
                .select_related("slot", "client").order_by("slot__start_time", "created_at", "pk"))
    by_slot = {}
    for b in bookings:
        by_slot.setdefault(b.slot_id, (b.slot, []))[1].append(b.client.display_name)
    pending = Homework.objects.filter(status=Homework.Status.PENDING).count()
    queue = f"ДЗ ждут проверки: {pending}"
    if not by_slot:
        return f"Сегодня тренировок нет · {queue}"
    n = len(by_slot)
    parts = [f"{dates.hm(slot.start_time)} {', '.join(names)}" for slot, names in by_slot.values()]
    return f"Сегодня {n} {dates.plural(n, 'тренировка', 'тренировки', 'тренировок')}: {', '.join(parts)} · {queue}"


def _morning_time(raw):
    if raw == "off":
        return None
    try:
        return datetime.strptime(raw, "%H:%M").time()
    except (TypeError, ValueError):
        return None


def _run_morning(now) -> int:
    """Сводка инструктору один раз в день, при первом запуске не раньше выбранного времени; «Выкл.» — ничего.
    Время проверяется здесь: notify() пропускает MORNING_SUMMARY в Telegram без переключателя."""
    coach = get_coach()
    if coach is None:
        return 0
    at = _morning_time(coach_settings(coach).morning_summary_at)
    if at is None or now.time() < at:
        return 0
    start = timeutil.local_dt(now.date(), time(0, 0))
    if Notification.objects.filter(user=coach, kind=Notification.Kind.MORNING_SUMMARY, created_at__gte=start,
                                   created_at__lt=start + timedelta(days=1)).exists():
        return 0
    notify(coach, Notification.Kind.MORNING_SUMMARY, morning_text(now.date()),
           f"{reverse('coach_today')}?day={now.date().isoformat()}")
    return 1


def run(now) -> dict:
    return {"hw": _run_hw(now), "lesson": _run_lessons(now), "morning": _run_morning(now)}
