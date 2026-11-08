from datetime import date, datetime, time, timedelta
from urllib.parse import urlencode

from django.contrib import messages
from django.http import QueryDict
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from accounts.decorators import client_required, coach_required
from accounts.models import LessonType
from core import timeutil
from core.htmx import hx_toast
from homework.models import Homework

from . import dates, services
from .models import TimeTemplate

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


@coach_required
def coach_today(request):
    return render(request, "coach/placeholder.html", {
        "kicker": timeutil.today(),
        "title": f"Добрый день, {request.user.first_name}",
    })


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
