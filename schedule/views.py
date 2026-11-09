from datetime import date, datetime, time, timedelta
from urllib.parse import urlencode

from django.contrib import messages
from django.http import Http404, QueryDict
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from accounts.decorators import client_required, coach_required
from accounts.models import LessonType
from core import timeutil
from core.grammar import verb
from core.htmx import hx_toast
from bot import reminders
from homework import services as homework_services
from homework.models import Homework
from notifications.services import log_action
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


# ---------- инструктор: «Расписание» ----------

DONE_TOAST = "Готово — клиент получит уведомление"
NOT_SUBMITTED_CHIPS = 4
PENDING_SHOWN = 3
ACTIONS = ("attend", "move", "cancel", "restore", "remove", "no_show")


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


def _who(user):
    """Имя в строке «Мои действия» — без склонения: «клиента Тимур Нургалиев»."""
    return f"клиента {user.display_name}"


def _day_link(d):
    return f"{reverse('coach_today')}?day={d.isoformat()}"


def _schedule_day(raw, today):
    """Выбранный день расписания: сегодня или будущий; прошлое и мусор — сегодня."""
    d = _parse_date(raw)
    return d if d is not None and d >= today else today


def _view_day(request, today):
    return _schedule_day(request.POST.get("view_day") or request.GET.get("view_day") or request.GET.get("day"), today)


def _day_strip(today, day):
    strip = services.schedule_days(today)
    if all(item["date"] != day for item in strip):
        strip.append({"date": day, "label": f"{dates.WEEKDAYS_SHORT[day.weekday()]} {day.day}", "people": 0})
        strip.sort(key=lambda item: item["date"])
    for item in strip:
        item.update(iso=item["date"].isoformat(), selected=item["date"] == day, count=f"{item['people']} чел.",
                    aria=dates.day_full(item["date"]))
    return strip


def _today_context(request, day=None):
    now = timeutil.now_local()
    today = now.date()
    day = day or today
    kpis = stats_services.coach_today_kpis()
    pending = []
    for hw in homework_services.pending_queue()[:PENDING_SHOWN]:
        sec = int(hw.duration_sec or 0)
        pending.append({"hw": hw, "client": hw.client, "ago": _ago(hw.uploaded_at, now),
                        "duration": f"{sec // 60}:{sec % 60:02d}"})
    waiting = reminders.hw_pending_clients(today)
    reminded = reminders.reminded_today_ids(today)
    names = [_short_name(c) for c in waiting]
    n = len(waiting)
    return {
        "today": today, "date_label": dates.day_full(today),
        "greeting": f"{_greeting(now)}, {request.user.first_name}",
        "kpi": kpis,
        "people_label": f"{kpis['clients']} {dates.plural(kpis['clients'], 'клиент', 'клиента', 'клиентов')}"
                        f" · свободных окон: {kpis['free_slots']}",
        "day": day, "day_iso": day.isoformat(), "is_today": day == today,
        "day_title": dates.schedule_title(day, today), "days": _day_strip(today, day),
        "rows": services.day_rows(day, now),
        "pending": pending, "pending_total": kpis["pending"],
        "waiting_count": n, "waiting_label": f"{n} {dates.plural(n, 'человек', 'человека', 'человек')}",
        "waiting_chips": names[:NOT_SUBMITTED_CHIPS], "waiting_rest": names[NOT_SUBMITTED_CHIPS:],
        "all_reminded": bool(waiting) and all(c.pk in reminded for c in waiting),
        "reminded_label": _reminded_text(n),
    }


def render_today_body(request, toast=None):
    day = _view_day(request, timeutil.today())
    response = render(request, "schedule/partials/today_body.html", _today_context(request, day))
    return hx_toast(response, toast) if toast else response


def _today_response(request, toast=None, error=False):
    """HTMX — заменяем #today-body (выбранный день — из view_day); без JS — сообщение и редирект на тот же день."""
    if _is_htmx(request):
        return render_today_body(request, toast)
    if toast:
        (messages.error if error else messages.success)(request, toast)
    day = _view_day(request, timeutil.today())
    if day != timeutil.today():
        return redirect(_day_link(day))
    return redirect("coach_today")


@coach_required
def coach_today(request):
    """«Расписание»: ?day=YYYY-MM-DD — будущий день; HTMX получает только #today-body."""
    day = _schedule_day(request.GET.get("day"), timeutil.today())
    ctx = _today_context(request, day)
    if _is_htmx(request):
        return render(request, "schedule/partials/today_body.html", ctx)
    return render(request, "coach/today.html", ctx)


def _int(raw):
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def _move_text(client, old_slot, new_slot):
    if old_slot.date == new_slot.date:
        day = "сегодня" if new_slot.date == timeutil.today() else dates.day_when(new_slot.date)
        return (f"перенесли {_who(client)} с {dates.hm(old_slot.start_time)} на {dates.hm(new_slot.start_time)}"
                f" ({day})")
    return f"перенесли {_who(client)} с {dates.slot_when(old_slot)} на {dates.slot_when(new_slot)}"


def _action_text(action, client, slot):
    when = dates.slot_when(slot)
    if action == "cancel":
        return f"отменили тренировку {_who(client)} {when} — {verb(client, 'ему', 'ей')} отправлен запрос ДЗ"
    if action == "restore":
        return f"вернули тренировку {_who(client)} {when}"
    if action == "remove":
        return f"убрали {_who(client)} с тренировки {when}"
    return (f"отметили, что {client.display_name} {verb(client, 'не пришёл', 'не пришла')} "
            f"на тренировку {when}")


@coach_required
@require_POST
def coach_booking_action(request, pk, action):
    if action not in ACTIONS:
        raise Http404
    before = Booking.objects.select_related("slot", "client").filter(pk=pk).first()
    try:
        if before is None:
            raise services.BookingError("Запись не найдена")
        if action == "attend":
            booking = services.toggle_attended(pk)
            log_action(("отметили приход " if booking.attended else "сняли отметку прихода ") + _who(before.client),
                       _day_link(before.date))
            return _today_response(request)
        if action == "move":
            slot_id = _int(request.POST.get("slot"))
            if slot_id is None:
                raise services.BookingError("Выберите время")
            booking = services.coach_move(pk, slot_id)
            text = _move_text(before.client, before.slot, booking.slot)
        else:
            {"cancel": services.coach_cancel, "restore": services.coach_restore,
             "remove": services.coach_remove, "no_show": services.mark_no_show}[action](pk)
            text = _action_text(action, before.client, before.slot)
    except services.BookingError as e:
        return _today_response(request, e.message, error=True)
    log_action(text, _day_link(booking.date if action == "move" else before.date))
    return _today_response(request, DONE_TOAST)


@coach_required
@require_POST
def coach_slot_book(request, slot_id):
    client_id = _int(request.POST.get("client"))
    try:
        if client_id is None:
            raise services.BookingError("Клиент не найден")
        booking = services.coach_book(client_id, slot_id)
    except services.BookingError as e:
        return _today_response(request, e.message, error=True)
    log_action(f"записали {_who(booking.client)} на {dates.slot_when(booking.slot)}", _day_link(booking.date))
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
    if sent:
        log_action(f"отправили напоминание о ДЗ {sent} {dates.plural(sent, 'клиенту', 'клиентам', 'клиентам')}")
    text = _reminded_text(sent)
    if _is_htmx(request):
        return render_today_body(request, text)
    messages.success(request, text)
    return redirect("coach_today")


# ---------- инструктор: «Создать запись» ----------

DURATION_CHOICES = (("45", "45 мин"), ("60", "1 час"), ("90", "1,5 часа"), ("custom", "Своя"))
DURATION_ERROR = (f"Длительность — от {services.DURATION_MIN} до {services.DURATION_MAX} минут")
KIND_LABEL = {LessonType.INDIVIDUAL: "Индивидуальная", LessonType.GROUP: "Группа · до 2"}
KIND_SHORT = {LessonType.INDIVIDUAL: "Индивид.", LessonType.GROUP: "Группа"}
LAST_START = time(23, 55)


def _windows_from(data):
    """Набор новых окон из формы (списки win_start / win_end / win_kind). Пустое время — 00:00 (ошибка у строки)."""
    starts, ends, kinds = data.getlist("win_start"), data.getlist("win_end"), data.getlist("win_kind")
    windows = []
    for i, raw in enumerate(starts):
        start = _parse_time(raw) or time(0)
        end = _parse_time(ends[i] if i < len(ends) else None) or time(0)
        kind = kinds[i] if i < len(kinds) and kinds[i] in LessonType.values else LessonType.INDIVIDUAL
        windows.append(services.Window(start, end, kind))
    return windows


def _next_window(windows, start, duration, kind):
    """«+ Добавить окно»: сразу после последнего окна, той же длительности."""
    begin = windows[-1].end if windows else start
    minutes = min(begin.hour * 60 + begin.minute + duration, LAST_START.hour * 60 + LAST_START.minute)
    return services.Window(begin, time(minutes // 60, minutes % 60), kind)


def _existing_groups(picked):
    existing = services.existing_slots(picked) if picked else {}
    groups = []
    for d in picked:
        items = existing.get(d, [])
        if not items:
            continue
        rows = []
        for item in items:
            slot, people = item["slot"], item["people"]
            names = ", ".join(p.display_name for p in people)
            booked_word = (verb(people[0], "Записан", "Записана") if len(people) == 1 else "Записаны") if people else ""
            rows.append({
                "slot": slot, "label": dates.time_range(slot.start_time, slot.end_time),
                "kind_label": KIND_SHORT.get(slot.kind, slot.get_kind_display()),
                "group": slot.kind == LessonType.GROUP, "started": item["started"], "booked": bool(people),
                "who": f"{booked_word}: {names}" if people else "Свободно",
                "names": names, "booked_word": booked_word.lower(),
                "notice": "клиент получит" if len(people) == 1 else "клиенты получат",
                "when": f"{dates.day_short(d)}, {dates.time_range(slot.start_time, slot.end_time)}",
            })
        groups.append({"date": d, "title": dates.day_when(d), "count": dates.windows_count(len(rows)), "rows": rows})
    return groups


def _slot_form(data, coach):
    """Разбор формы «Создать запись» (GET-предпросмотр, POST создания и удаления окна).
    → (контекст, выбранные дни, набор новых окон)."""
    today = timeutil.today()
    allowed = [today + timedelta(days=i) for i in range(CREATE_DAYS)]
    picked = sorted({d for d in (_parse_date(raw) for raw in data.getlist("days")) if d in allowed})
    with_slots = set(Slot.objects.filter(date__in=allowed).values_list("date", flat=True))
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

    choice = data.get("duration") or "60"
    minutes_raw = (data.get("minutes") or "").strip()
    error = ""
    if choice == "custom":
        try:
            duration = services.parse_duration(minutes_raw)
        except ValueError:
            duration, error = 60, DURATION_ERROR
    else:
        choice = choice if choice in dict(DURATION_CHOICES) else "60"
        duration = int(choice)
    kind = data.get("kind") if data.get("kind") in LessonType.values else LessonType.INDIVIDUAL
    notify_on = ("notify" in data) if data.get("sent") else True

    edited = data.get("windows") == "1"
    if edited:
        windows = _windows_from(data)
    else:
        if not error and end <= start:
            error = services.INTERVAL_ERROR
        # Нарезка по шаблону не предлагает окон поверх уже созданных (хотя бы в одном из выбранных дней).
        windows = [] if error else services.free_windows(picked, services.build_windows(start, end, duration, kind))
    if data.get("add") == "1":
        windows.append(_next_window(windows, start, duration, kind))
        edited = True

    conflicts = {}
    for d in picked:
        for i, message in services.window_conflicts(d, windows).items():
            conflicts.setdefault(i, message)
    rows = [{"index": i, "start": dates.hm(w.start), "end": dates.hm(w.end), "kind": w.kind,
             "kind_label": KIND_LABEL.get(w.kind, ""), "group": w.kind == LessonType.GROUP,
             "len": dates.length(dates.minutes_between(w.start, w.end)) if w.end > w.start else "—",
             "error": conflicts.get(i, "")} for i, w in enumerate(windows)]

    day_list = ", ".join(f"{dates.WEEKDAYS_SHORT[d.weekday()]} {d.day}" for d in picked)
    if not picked:
        summary = "Выберите хотя бы один день"
    elif error:
        summary = error
    elif not windows:
        summary = "Добавьте хотя бы одно окно" if edited else "В этот интервал не помещается ни одно занятие."
    elif conflicts and all(m == services.PAST_WINDOW for m in conflicts.values()):
        summary = services.PAST_MESSAGE
    elif conflicts:
        summary = "Окна пересекаются — поправьте время"
    else:
        summary = f"Будет создано {dates.windows_count(len(windows) * len(picked))}: {day_list}"

    ctx = {
        "day_options": [{"iso": d.isoformat(), "label": dates.WEEKDAYS_SHORT[d.weekday()], "num": d.day,
                         "aria": dates.day_full(d), "checked": d in picked, "dot": d in with_slots}
                        for d in allowed],
        "templates": templates, "tpl": tpl,
        "custom_start": dates.hm(custom_start), "custom_end": dates.hm(custom_end),
        "durations": DURATION_CHOICES, "duration": choice, "minutes": minutes_raw if choice == "custom" else str(duration),
        "duration_min": services.DURATION_MIN, "duration_max": services.DURATION_MAX,
        "kinds": [(LessonType.INDIVIDUAL, "Индивидуальные"), (LessonType.GROUP, "Групповые (до 2)")],
        "kind": kind, "notify": notify_on,
        "existing": _existing_groups(picked), "windows": rows, "edited": edited,
        "has_days": bool(picked), "error": error,
        "summary": summary, "can_create": bool(picked and windows and not conflicts and not error),
    }
    return ctx, picked, windows


def _created_text(count, days, windows, notified):
    where = dates.day_when(days[0]) if len(days) == 1 else dates.dates_list(days)
    span = dates.time_range(min(w.start for w in windows), max(w.end for w in windows))
    text = f"создали {dates.windows_count(count)} на {where} ({span})"
    return text + (" и отправили уведомление клиентам" if notified else "")


@coach_required
def coach_create_slots(request):
    if request.method == "POST":
        ctx, days, windows = _slot_form(request.POST, request.user)
        if not ctx["can_create"]:
            messages.error(request, ctx["summary"] if not ctx["summary"].startswith("Будет")
                           else "Нечего создавать")
            return redirect("coach_create_slots")
        try:
            created = services.create_windows(days, windows, notify_clients=ctx["notify"])
        except services.BookingError as e:
            messages.error(request, e.message)
            return redirect("coach_create_slots")
        if created:
            log_action(_created_text(created, days, windows, ctx["notify"]), _day_link(days[0]))
        messages.success(request, f"Создано {dates.windows_count(created)}")
        query = urlencode({"created": created, "notified": int(ctx["notify"])})
        return redirect(f"{reverse('coach_create_slots')}?{query}")

    ctx, _, _ = _slot_form(QueryDict(), request.user)
    created = request.GET.get("created")
    if created and created.isdigit():
        ctx["created_text"] = (f"Запись создана: {dates.windows_count(int(created))}. "
                               + ("Клиенты получили уведомление." if request.GET.get("notified") == "1"
                                  else "Без уведомления."))
    return render(request, "schedule/create_slots.html", ctx)


@coach_required
@require_GET
def coach_slots_preview(request):
    ctx, _, _ = _slot_form(request.GET, request.user)
    return render(request, "schedule/partials/slots_preview.html", ctx)


@coach_required
@require_POST
def coach_slot_delete(request, slot_id):
    """«Убрать» уже созданное окно (с записью — после «Удалить окно?»). HTMX — правая колонка с тостом."""
    slot = Slot.objects.filter(pk=slot_id).first()
    error = False
    try:
        if slot is None:
            raise services.BookingError("Окно не найдено")
        services.delete_slot(slot_id)
    except services.BookingError as e:
        toast, error = e.message, True
    else:
        log_action(f"удалили окно {dates.hm(slot.start_time)} на {dates.day_when(slot.date)}", _day_link(slot.date))
        toast = "Окно удалено"
    if _is_htmx(request):
        ctx, _, _ = _slot_form(request.POST, request.user)
        return hx_toast(render(request, "schedule/partials/slots_preview.html", ctx), toast)
    (messages.error if error else messages.success)(request, toast)
    return redirect("coach_create_slots")


def _template_chips(request, data, selected=None, toast=None):
    ctx, _, _ = _slot_form(data, request.user)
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
    log_action(f"сохранили шаблон {template}")
    return _template_chips(request, request.POST, selected=str(template.pk), toast="Шаблон сохранён")


@coach_required
@require_POST
def coach_template_delete(request, pk):
    template = TimeTemplate.objects.filter(coach=request.user, pk=pk).first()
    services.delete_template(request.user, pk)
    if template is not None:
        log_action(f"удалили шаблон {template}")
    return _template_chips(request, request.POST, toast="Шаблон удалён")
