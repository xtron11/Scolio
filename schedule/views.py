from datetime import date, datetime, time, timedelta
from urllib.parse import urlencode

from django.contrib import messages
from django.db.models import Prefetch
from django.http import Http404, QueryDict
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from accounts.decorators import client_required, coach_required
from accounts.models import LessonType
from core import timeutil
from core.htmx import hx_toast
from bot import reminders
from homework import services as homework_services
from homework.models import Homework
from stats import services as stats_services

from . import dates, services
from .models import Booking, Slot, TimeTemplate

STRIP_DAYS = 7
WEEKS_AHEAD = 4
CREATE_DAYS = 14
DEFAULT_RANGE = (time(12, 0), time(16, 0))


def _is_htmx(request) -> bool:
    return bool(request.headers.get("HX-Request")) and not request.headers.get("HX-History-Restore-Request")


def _parse_date(raw):
    try:
        return date.fromisoformat(raw)
    except (TypeError, ValueError):
        return None


def _parse_time(raw):
    try:
        return datetime.strptime(raw, "%H:%M").time()
    except (TypeError, ValueError):
        return None


# ---------- клиент: «Запись» ----------

def _banner(client, today):
    booking = services.active_booking_on(client, today)
    if booking is not None:
        return {"kind": "training", "time": dates.hm(booking.slot.start_time)}
    if Homework.objects.filter(client=client, date=today).exists():
        return {"kind": "hw_done"}
    if services.homework_required(client, today):
        return {"kind": "hw_needed"}
    return None


def _cancel_rule(d, today):
    if d == today:
        return "Тренировка сегодня — после записи отменить её уже будет нельзя."
    return (f"Отменить запись можно до 23:59, {dates.day_month(d - timedelta(days=1))}. "
            "В день тренировки домашку присылать не нужно.")


def _board_context(client, raw_day):
    today = timeutil.today()
    last = today + timedelta(days=STRIP_DAYS * WEEKS_AHEAD - 1)
    day = _parse_date(raw_day) or today
    day = min(max(day, today), last)
    week = (day - today).days // STRIP_DAYS
    strip_start = today + timedelta(days=STRIP_DAYS * week)
    strip_end = strip_start + timedelta(days=STRIP_DAYS - 1)
    by_day = services.client_slots(client, strip_start, strip_end)

    strip = []
    for i in range(STRIP_DAYS):
        d = strip_start + timedelta(days=i)
        states = [state for _, state in by_day.get(d, [])]
        strip.append({
            "date": d, "iso": d.isoformat(), "label": dates.WEEKDAYS_SHORT[d.weekday()], "num": d.day,
            "selected": d == day, "dot": any(s in ("free", "mine") for s in states),
            "aria": dates.day_full(d),
        })

    query = urlencode({"day": day.isoformat()})
    slots, mine = [], None
    for slot, state in by_day.get(day, []):
        minutes = dates.minutes_between(slot.start_time, slot.end_time)
        if state == "mine":
            mine = slot
        slots.append({
            "slot": slot, "state": state, "range": dates.time_range(slot.start_time, slot.end_time),
            "sub": f"{minutes} мин · ваша тренировка" if state == "mine" else f"{minutes} мин",
            "sheet_id": f"book-{slot.pk}",
            "action": f"{reverse('client_book', args=[slot.pk])}?{query}",
            "day_full": dates.day_full(slot.date), "rule": _cancel_rule(slot.date, today),
        })
    free = sum(1 for s in slots if s["state"] == "free")

    upcoming = []
    for b in services.upcoming_bookings(client):
        can = services.can_client_cancel(b)
        upcoming.append({
            "booking": b,
            "title": f"{dates.day_short(b.date)} · {dates.time_range(b.slot.start_time, b.slot.end_time)}",
            "note": (f"Отменить можно до 23:59, {dates.day_month(b.date - timedelta(days=1))}" if can
                     else "Тренировка сегодня — отменить уже нельзя"),
            "can_cancel": can, "sheet_id": f"cancel-{b.pk}",
            "action": f"{reverse('client_cancel', args=[b.pk])}?{query}",
            "day_full": dates.day_full(b.date), "range": dates.time_range(b.slot.start_time, b.slot.end_time),
        })

    month = dates.MONTHS_NOM[strip_start.month - 1]
    if strip_end.month != strip_start.month:
        month += " — " + dates.MONTHS_NOM[strip_end.month - 1]
    return {
        "banner": _banner(client, today),
        "month": month, "strip": strip,
        "prev_day": (strip_start - timedelta(days=STRIP_DAYS)).isoformat() if week > 0 else "",
        "next_day": (strip_start + timedelta(days=STRIP_DAYS)).isoformat() if week < WEEKS_AHEAD - 1 else "",
        "day": day, "day_title": dates.day_full(day), "slots": slots,
        "free_label": f"свободно: {free}" if free else "",
        "day_note": (f"В этот день вы уже записаны на {dates.hm(mine.start_time)}. "
                     "На один день можно записаться только один раз.") if mine else "",
        "upcoming": upcoming,
    }


def _board_response(request, toast=None):
    ctx = _board_context(request.user, request.GET.get("day"))
    if _is_htmx(request):
        response = render(request, "schedule/partials/booking_board.html", ctx)
    else:
        if toast:
            messages.info(request, toast)
        return redirect(f"{reverse('client_booking')}?{urlencode({'day': ctx['day'].isoformat()})}")
    return hx_toast(response, toast) if toast else response


@client_required
def client_booking(request):
    ctx = _board_context(request.user, request.GET.get("day"))
    if _is_htmx(request):
        return render(request, "schedule/partials/booking_board.html", ctx)
    return render(request, "client/booking.html", ctx)


@client_required
@require_POST
def client_book(request, slot_id):
    try:
        booking = services.book(request.user, slot_id)
    except services.BookingError as e:
        return _board_response(request, e.message)
    slot = booking.slot
    return _board_response(request, f"Вы записаны: {dates.day_short(slot.date)}, {dates.hm(slot.start_time)}. "
                                    "Напомним накануне.")


@client_required
@require_POST
def client_cancel(request, booking_id):
    try:
        booking = services.cancel_by_client(request.user, booking_id)
    except services.BookingError as e:
        return _board_response(request, e.message)
    return _board_response(request, f"Запись на {dates.day_short(booking.date)} отменена")


# ---------- инструктор: «Сегодня» ----------

DONE_TOAST = "Готово — клиент получит уведомление"
HW_REMINDER_AT = "20:00"
NOT_SUBMITTED_CHIPS = 4
PENDING_SHOWN = 3
ACTIONS = ("attend", "move", "cancel", "restore", "remove")


def _greeting(now):
    hour = now.hour
    if hour < 5 or hour >= 22:
        return "Доброй ночи"
    if hour < 12:
        return "Доброе утро"
    if hour < 18:
        return "Добрый день"
    return "Добрый вечер"


def _ago(dt, now):
    minutes = max(int((now - dt).total_seconds() // 60), 0)
    if minutes < 60:
        return f"{minutes} мин"
    if minutes < 24 * 60:
        return f"{minutes // 60} ч"
    return f"{minutes // (24 * 60)} дн"


def _reminded_text(n):
    return f"Напоминание отправлено {n} {dates.plural(n, 'клиенту', 'клиентам', 'клиентам')}"


def _short_name(user):
    return f"{user.first_name} {user.last_name[:1]}." if user.last_name else user.first_name


def _day_rows(today):
    """Окна дня: люди (активные и отменённые инструктором), заполненность, кандидаты, цели переноса."""
    people_qs = Booking.objects.filter(
        status__in=(Booking.Status.ACTIVE, Booking.Status.CANCELLED_BY_COACH)
    ).select_related("client", "client__profile").order_by("created_at", "pk")
    slots = Slot.objects.filter(date=today).prefetch_related(
        Prefetch("bookings", queryset=people_qs, to_attr="shown")).order_by("start_time")
    slots = list(slots)
    all_targets = services.move_targets_many(
        [b for s in slots for b in s.shown if b.status == Booking.Status.ACTIVE], today)
    rows = []
    for slot in slots:
        active = sum(1 for b in slot.shown if b.status == Booking.Status.ACTIVE)
        group = slot.kind == LessonType.GROUP
        people = []
        for booking in slot.shown:
            is_active = booking.status == Booking.Status.ACTIVE
            targets = all_targets.get(booking.pk, []) if is_active else []
            people.append({
                "booking": booking, "client": booking.client, "active": is_active, "cancelled": not is_active,
                "targets": [{"slot": t, "label": dates.time_range(t.start_time, t.end_time)} for t in targets],
            })
        free = slot.capacity - active
        rows.append({
            "slot": slot, "start": dates.hm(slot.start_time), "end": dates.hm(slot.end_time),
            "group": group, "tag": f"Группа · {active} из {slot.capacity}" if group else "Индивидуальная",
            "people": people, "empty": not people, "can_add": free > 0,
            "candidates": services.bookable_clients(slot) if free > 0 else [],
            "add_hint": ("Клиенты с групповыми занятиями, не записанные сегодня:" if group
                         else "Клиенты с индивидуальными занятиями, не записанные сегодня:"),
        })
    return rows


def _today_context(request):
    now = timeutil.now_local()
    today = now.date()
    kpis = stats_services.coach_today_kpis()
    pending = []
    for hw in homework_services.pending_queue()[:PENDING_SHOWN]:
        sec = int(hw.duration_sec or 0)
        pending.append({"hw": hw, "client": hw.client, "ago": _ago(hw.uploaded_at, now),
                        "duration": f"{sec // 60}:{sec % 60:02d}"})
    waiting = reminders.hw_pending_clients(today)
    reminded = reminders.reminded_today_ids(today)
    n = len(waiting)
    return {
        "today": today, "date_label": dates.day_full(today),
        "greeting": f"{_greeting(now)}, {request.user.first_name}",
        "kpi": kpis,
        "people_label": f"{kpis['clients']} {dates.plural(kpis['clients'], 'клиент', 'клиента', 'клиентов')}"
                        f" · свободных окон: {kpis['free_slots']}",
        "rows": _day_rows(today),
        "pending": pending, "pending_total": kpis["pending"],
        "waiting_count": n, "waiting_label": f"{n} {dates.plural(n, 'человек', 'человека', 'человек')}",
        "waiting_chips": [_short_name(c) for c in waiting[:NOT_SUBMITTED_CHIPS]],
        "waiting_more": max(n - NOT_SUBMITTED_CHIPS, 0),
        "all_reminded": bool(waiting) and all(c.pk in reminded for c in waiting),
        "reminder_at": HW_REMINDER_AT, "reminded_label": _reminded_text(n),
    }


def render_today_body(request, toast=None):
    response = render(request, "schedule/partials/today_body.html", _today_context(request))
    return hx_toast(response, toast) if toast else response


def _today_response(request, toast=None, error=False):
    """HTMX — заменяем #today-body; без JS — сообщение и редирект."""
    if _is_htmx(request):
        return render_today_body(request, toast)
    if toast:
        (messages.error if error else messages.success)(request, toast)
    return redirect("coach_today")


@coach_required
def coach_today(request):
    return render(request, "coach/today.html", _today_context(request))


def _int(raw):
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


@coach_required
@require_POST
def coach_booking_action(request, pk, action):
    if action not in ACTIONS:
        raise Http404
    try:
        if action == "attend":
            services.toggle_attended(pk)
            return _today_response(request)
        if action == "move":
            slot_id = _int(request.POST.get("slot"))
            if slot_id is None:
                raise services.BookingError("Выберите время")
            services.coach_move(pk, slot_id)
        else:
            {"cancel": services.coach_cancel, "restore": services.coach_restore,
             "remove": services.coach_remove}[action](pk)
    except services.BookingError as e:
        return _today_response(request, e.message, error=True)
    return _today_response(request, DONE_TOAST)


@coach_required
@require_POST
def coach_slot_book(request, slot_id):
    client_id = _int(request.POST.get("client"))
    try:
        if client_id is None:
            raise services.BookingError("Клиент не найден")
        services.coach_book(client_id, slot_id)
    except services.BookingError as e:
        return _today_response(request, e.message, error=True)
    return _today_response(request, DONE_TOAST)


@coach_required
@require_GET
def coach_move_targets(request, pk):
    """«Другой день…»: окна выбранного дня, куда можно перенести запись (HTMX-фрагмент)."""
    booking = get_object_or_404(Booking.objects.select_related("slot", "client"), pk=pk,
                                status=Booking.Status.ACTIVE)
    day = _parse_date(request.GET.get("day"))
    targets = []
    if day is not None:
        targets = [{"slot": s, "label": dates.time_range(s.start_time, s.end_time)}
                   for s in services.move_targets(booking, day)]
    return render(request, "schedule/partials/move_targets.html",
                  {"booking": booking, "targets": targets, "day_label": dates.day_short(day) if day else ""})


@coach_required
@require_POST
def coach_remind_all(request):
    sent = reminders.remind_all_now()
    text = _reminded_text(sent)
    if _is_htmx(request):
        return render_today_body(request, text)
    messages.success(request, text)
    return redirect("coach_today")


# ---------- инструктор: «Создать запись» ----------

def _key(d, t):
    return f"{d.isoformat()}|{dates.hm(t)}"


def _slot_form(data, coach):
    """Разбор формы «Создать запись» (GET-предпросмотр и POST создания) → контекст и окна к созданию."""
    today = timeutil.today()
    allowed = [today + timedelta(days=i) for i in range(CREATE_DAYS)]
    picked = {d for d in (_parse_date(raw) for raw in data.getlist("days")) if d in allowed}
    templates = list(TimeTemplate.objects.filter(coach=coach))
    by_id = {str(t.pk): t for t in templates}

    tpl = data.get("tpl")
    if tpl != "custom" and tpl not in by_id:
        tpl = str(templates[0].pk) if templates else "custom"
    custom_start = _parse_time(data.get("start")) or DEFAULT_RANGE[0]
    custom_end = _parse_time(data.get("end")) or DEFAULT_RANGE[1]
    if tpl == "custom":
        start, end = custom_start, custom_end
    else:
        start, end = by_id[tpl].start_time, by_id[tpl].end_time

    try:
        duration = int(data.get("duration", 60))
    except ValueError:
        duration = 60
    if duration not in services.DURATIONS:
        duration = 60
    kind = data.get("kind") if data.get("kind") in LessonType.values else LessonType.INDIVIDUAL
    notify_on = ("notify" in data) if data.get("sent") else True

    error = services.INTERVAL_ERROR if end <= start else ""
    off = set(data.getlist("off"))
    rows, to_create = [], []
    if not error:
        for item in services.preview_slots(sorted(picked), start, end, duration, kind):
            key = _key(item["date"], item["start"])
            override = data.get(f"kind_{key}")
            if override in LessonType.values:
                item["kind"] = override
            item.update(key=key, off=key in off, override=override if override in LessonType.values else "",
                        label=dates.time_range(item["start"], item["end"]))
            rows.append(item)
            if not item["off"] and not item["exists"]:
                to_create.append(item)

    groups = []
    for item in rows:
        if not groups or groups[-1]["date"] != item["date"]:
            groups.append({"date": item["date"], "title": dates.day_short(item["date"]), "rows": []})
        groups[-1]["rows"].append(item)

    day_list = ", ".join(f"{dates.WEEKDAYS_SHORT[d.weekday()]} {d.day}" for d in sorted(picked))
    if not picked:
        summary = "Выберите хотя бы один день"
    elif error:
        summary = error
    elif not rows:
        summary = "В этот интервал не помещается ни одно занятие."
    else:
        summary = f"Будет создано {dates.windows_count(len(to_create))}: {day_list}"

    return {
        "day_options": [{"iso": d.isoformat(), "label": dates.WEEKDAYS_SHORT[d.weekday()], "num": d.day,
                         "aria": dates.day_full(d), "checked": d in picked} for d in allowed],
        "templates": templates, "tpl": tpl,
        "custom_start": dates.hm(custom_start), "custom_end": dates.hm(custom_end),
        "durations": services.DURATIONS, "duration": duration,
        "kinds": [(LessonType.INDIVIDUAL, "Индивидуальные"), (LessonType.GROUP, "Групповые (до 2)")],
        "kind": kind, "notify": notify_on,
        "range_label": f"{dates.time_range(start, end)} · {duration} мин",
        "groups": groups, "has_days": bool(picked), "error": error,
        "summary": summary, "can_create": bool(to_create),
    }, to_create


@coach_required
def coach_create_slots(request):
    if request.method == "POST":
        ctx, items = _slot_form(request.POST, request.user)
        if not items:
            messages.error(request, ctx["summary"] if ctx["error"] or not ctx["has_days"]
                           else "Нечего создавать — все окна убраны или уже есть")
            return redirect("coach_create_slots")
        created = services.create_slots(items, notify_clients=ctx["notify"])
        messages.success(request, f"Создано {dates.windows_count(created)}")
        query = urlencode({"created": created, "notified": int(ctx["notify"])})
        return redirect(f"{reverse('coach_create_slots')}?{query}")

    ctx, _ = _slot_form(QueryDict(), request.user)
    created = request.GET.get("created")
    if created and created.isdigit():
        ctx["created_text"] = (f"Запись создана: {dates.windows_count(int(created))}. "
                               + ("Клиенты получили уведомление." if request.GET.get("notified") == "1"
                                  else "Без уведомления."))
    return render(request, "schedule/create_slots.html", ctx)


@coach_required
@require_GET
def coach_slots_preview(request):
    ctx, _ = _slot_form(request.GET, request.user)
    return render(request, "schedule/partials/slots_preview.html", ctx)


def _template_chips(request, data, selected=None, toast=None):
    ctx, _ = _slot_form(data, request.user)
    if selected is not None:
        ctx["tpl"] = selected
    response = render(request, "schedule/partials/template_chips.html", ctx)
    return hx_toast(response, toast) if toast else response


@coach_required
@require_POST
def coach_template_create(request):
    start, end = _parse_time(request.POST.get("start")), _parse_time(request.POST.get("end"))
    try:
        if start is None or end is None:
            raise services.BookingError("Укажите начало и конец интервала")
        template = services.save_template(request.user, start, end)
    except services.BookingError as e:
        return _template_chips(request, request.POST, selected="custom", toast=e.message)
    return _template_chips(request, request.POST, selected=str(template.pk), toast="Шаблон сохранён")


@coach_required
@require_POST
def coach_template_delete(request, pk):
    services.delete_template(request.user, pk)
    return _template_chips(request, request.POST, toast="Шаблон удалён")
