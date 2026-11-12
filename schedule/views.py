from datetime import date, datetime, time, timedelta
from urllib.parse import urlencode

from django.contrib import messages
from django.http import Http404, HttpResponse, QueryDict
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import NoReverseMatch, reverse
from django.views.decorators.http import require_GET, require_POST

from accounts.decorators import client_required, coach_required
from accounts.models import LessonType
from core import timeutil
from core.grammar import accusative_name, verb
from core.htmx import hx_toast
from bot import reminders
from notifications.services import log_action
from stats import services as stats_services

from . import dates, services
from .models import Booking, Slot, TimeTemplate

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


# ---------- клиент: «Запись», «Вся неделя», «Мои записи» ----------

WEEKS_AHEAD = services.BOOKING_WEEKS_AHEAD  # неделя Пн–Вс: текущая и три следующие
SOURCES = ("booking", "week", "mine", "home")
HOME_WINDOWS = 8
HOME_DAYS = 7
HW_NOT_NEEDED = "В этот день домашку присылать не нужно."


def _monday(d):
    return d - timedelta(days=d.weekday())


def _minutes(slot):
    return dates.minutes_between(slot.start_time, slot.end_time)


def _pick_texts(slot, today):
    """Тексты плашки выбора окна: «Ср 11 ноября, 14:00» и «60 мин · отмена до 23:59 10 ноября»."""
    d = slot.date
    title = f"{dates.WEEKDAYS_SHORT[d.weekday()]} {dates.day_month(d)}, {dates.hm(slot.start_time)}"
    if d == today:
        return title, f"{_minutes(slot)} мин · отменить нельзя"
    deadline = services.cancel_deadline_for(d)
    return title, f"{_minutes(slot)} мин · отмена до {dates.hm(deadline.time())} {dates.day_month(deadline.date())}"


def _action(name, pk, source, day=None):
    query = {"from": source}
    if day is not None:
        query["day"] = day.isoformat()
    return f"{reverse(name, args=[pk])}?{urlencode(query)}"


def book_sheet_context(client, slot, source="booking", day=None) -> dict:
    """Контекст шторки «Записаться на тренировку?» (schedule/partials/book_sheet.html).
    source — откуда открыта (booking | week | home): туда же вернётся ответ на запись."""
    d, today = slot.date, timeutil.today()
    if d == today:
        cancel_text = "Тренировка сегодня — после записи отменить её уже будет нельзя."
    else:
        deadline = services.cancel_deadline_for(d)
        before = deadline.date()
        cancel_text = (f"Отменить можно до {dates.hm(deadline.time())} "
                       f"{dates.weekday_acc(before)}, {dates.day_month(before)}.")
    targets = {"booking": "#booking-board", "week": "#week-board", "home": "#home-windows"}
    return {
        "sheet_id": f"book-{slot.pk}", "action": _action("client_book", slot.pk, source, day),
        "target": targets.get(source, "#booking-board"),
        "weekday": dates.weekday_short_lower(d), "day_num": d.day,
        "start": dates.hm(slot.start_time), "end": dates.hm(slot.end_time),
        "kind_label": "групповая" if slot.kind == LessonType.GROUP else "индивидуальная",
        "cancel_text": cancel_text, "hw_text": HW_NOT_NEEDED,
    }


def _cancel_note(booking):
    deadline = services.cancel_deadline(booking)
    return f"отменить можно до {dates.hm(deadline.time())} {dates.day_month(deadline.date())}"


def _upcoming_item(booking, source, day=None):
    today = timeutil.today()
    can = services.can_client_cancel(booking)
    weekday = dates.WEEKDAYS_FULL[booking.date.weekday()]
    return {
        "booking": booking, "time": dates.hm(booking.slot.start_time),
        "when": f"Сегодня, {weekday.lower()}" if booking.date == today else dates.day_full(booking.date),
        "note": (_cancel_note(booking) if can else "отменить уже нельзя"),
        "can_cancel": can, "is_today": booking.date == today, "sheet_id": f"cancel-{booking.pk}",
        "action": _action("client_cancel", booking.pk, source, day),
        "day_full": dates.day_full(booking.date),
        "range": dates.time_range(booking.slot.start_time, booking.slot.end_time),
    }


ONE_PER_DAY_NOTE = "В один день можно записаться только на одну тренировку."


def _unavail_bar(mine, day, today):
    """Янтарная плашка вместо «Записаться», когда на выбранный день уже есть своя запись."""
    when = "сегодня" if day == today else dates.weekday_acc(day).split(" ", 1)[1]
    if day == today:
        sub = "Тренировка сегодня — отменить её уже нельзя"
    else:
        sub = f"Чтобы выбрать другое время, отмените запись на {dates.hm(mine.start_time)}"
    return {"title": f"На {when} вы уже записаны", "sub": sub}


def _empty_day(client, day):
    """День без окон: ближайший день со свободным окном (или None — свободных нет вовсе)."""
    nearest = services.nearest_free_day(client, day)
    if nearest is None:
        return {"nearest": None}
    return {"nearest": nearest, "iso": nearest.isoformat(),
            "when": f"{dates.weekday_acc(nearest)}, {dates.day_month(nearest)}",
            "button": f"Показать {dates.weekday_acc(nearest).split(' ', 1)[1]}"}


def _board_context(client, raw_day):
    today = timeutil.today()
    first_monday = _monday(today)
    last = first_monday + timedelta(days=7 * WEEKS_AHEAD - 1)
    day = _parse_date(raw_day) or today
    day = min(max(day, today), last)
    week = (_monday(day) - first_monday).days // 7
    start = first_monday + timedelta(days=7 * week)
    end = start + timedelta(days=6)
    by_day = services.client_slots(client, start, end)

    strip = []
    for i in range(7):
        d = start + timedelta(days=i)
        booked = any(state == "mine" for _, state in by_day.get(d, []))
        label = f"{dates.WEEKDAYS_SHORT[d.weekday()]} {d.day}"
        strip.append({
            "date": d, "iso": d.isoformat(), "label": dates.WEEKDAYS_SHORT[d.weekday()], "num": d.day,
            "selected": d == day, "past": d < today, "booked": booked,
            "aria": f"{label}, есть запись" if booked else label,
        })

    slots, mine = [], None
    for slot, state in by_day.get(day, []):
        minutes = _minutes(slot)
        if state == "mine":
            mine = slot
        item = {
            "slot": slot, "state": state, "range": dates.time_range(slot.start_time, slot.end_time),
            "minutes": minutes,
            "sub": "Вы записаны" if state == "mine" else f"{minutes} мин",
        }
        if state == "free":
            item["pick_title"], item["pick_sub"] = _pick_texts(slot, today)
            item["sheet"] = book_sheet_context(client, slot, "booking", day)
        slots.append(item)

    upcoming = [_upcoming_item(b, "booking", day) for b in services.upcoming_bookings(client)]
    month = dates.month_lower(start)
    if end.month != start.month:
        month += " — " + dates.month_lower(end)
    return {
        "month": month, "strip": strip,
        "prev_day": (start - timedelta(days=7)).isoformat() if week > 0 else "",
        "next_day": (start + timedelta(days=7)).isoformat() if week < WEEKS_AHEAD - 1 else "",
        "day": day, "day_title": dates.day_full(day), "slots": slots,
        "day_note": ONE_PER_DAY_NOTE if mine else "",
        "unavail": _unavail_bar(mine, day, today) if mine else None,
        "empty_day": None if slots else _empty_day(client, day),
        "next_booking": upcoming[0] if upcoming else None, "upcoming_count": len(upcoming),
    }


def _week_context(client):
    today = timeutil.today()
    by_day = services.client_slots(client, today, today + timedelta(days=HOME_DAYS - 1))
    days = []
    for i in range(HOME_DAYS):
        d = today + timedelta(days=i)
        pairs = by_day.get(d, [])
        mine = next((s for s, state in pairs if state == "mine"), None)
        free = [s for s, state in pairs if state == "free"]
        title = f"{dates.WEEKDAYS_FULL[d.weekday()]}, {d.day}"
        tickets = []
        for s in free:
            dark = not any(day["tickets"] for day in days) and not tickets
            pick_title, pick_sub = _pick_texts(s, today)
            tickets.append({"slot": s, "time": dates.hm(s.start_time), "minutes": _minutes(s),
                            "aria": f"{title}, {dates.hm(s.start_time)}", "dark": dark,
                            "pick_title": pick_title, "pick_sub": pick_sub,
                            "sheet": book_sheet_context(client, s, "week")})
        days.append({
            "date": d, "title": title, "tickets": tickets,
            "count": dates.windows_count(len(free)) if free else "",
            "mine": f"вы записаны на {dates.hm(mine.start_time)}" if mine else "",
            "empty": not free and mine is None,
        })
    return {"days": days, "active_tab": "client_home"}


def _bookings_context(client):
    from accounts.services import get_coach
    coach = get_coach()
    upcoming = [_upcoming_item(b, "mine") for b in services.upcoming_bookings(client)]
    past = []
    for b in services.past_bookings(client):
        outcome = services.booking_outcome(b)
        if outcome == "attended":
            label = verb(client, "Пришёл", "Пришла")
        elif outcome == "no_show":
            label = verb(client, "Не пришёл", "Не пришла")
        elif outcome == "cancelled_by_client":
            label = "Вы отменили"
        elif coach is not None:
            label = f"{verb(coach, 'Отменил', 'Отменила')} {coach.first_name}"
        else:
            label = "Отменено инструктором"
        past.append({"booking": b, "time": dates.hm(b.slot.start_time), "when": dates.day_short(b.date),
                     "outcome": outcome, "label": label})
    return {"upcoming": upcoming, "past": past, "active_tab": "client_booking"}


def home_windows(client) -> list:
    """Свободные окна для ленты Главной: на 7 дней от сегодня, не больше 8, ближайшие первыми.
    → [{slot, weekday, date_label, time, aria, sheet}]"""
    today = timeutil.today()
    by_day = services.client_slots(client, today, today + timedelta(days=HOME_DAYS - 1))
    result = []
    for d in sorted(by_day):
        for slot, state in by_day[d]:
            if state != "free":
                continue
            weekday = dates.WEEKDAYS_FULL[d.weekday()]
            result.append({
                "slot": slot, "weekday": weekday, "date_label": dates.day_month_short(d),
                "time": dates.hm(slot.start_time),
                "aria": f"{weekday}, {dates.day_month_short(d)}, {dates.hm(slot.start_time)} — записаться",
                "sheet": book_sheet_context(client, slot, "home"),
            })
    return result[:HOME_WINDOWS]


def _respond(request, toast=None):
    """Ответ на запись/отмену: перерисовывает экран, с которого пришли (?from=), и несёт тост."""
    source = request.GET.get("from")
    if source not in SOURCES:
        source = "booking"
    client = request.user
    if source == "home":
        # Главная меняется целиком (карточка дня, окна): переходим на неё, тост — через messages.
        if toast:
            messages.info(request, toast)
        if _is_htmx(request):
            response = HttpResponse(status=204)
            response["HX-Redirect"] = reverse("client_home")
            return response
        return redirect("client_home")
    if source == "week":
        template, ctx, fallback = "schedule/partials/week_board.html", _week_context(client), reverse("client_week")
    elif source == "mine":
        template, ctx, fallback = ("schedule/partials/bookings_board.html", _bookings_context(client),
                                   reverse("client_bookings"))
    else:
        ctx = _board_context(client, request.GET.get("day"))
        template = "schedule/partials/booking_board.html"
        fallback = f"{reverse('client_booking')}?{urlencode({'day': ctx['day'].isoformat()})}"
    if not _is_htmx(request):
        if toast:
            messages.info(request, toast)
        return redirect(fallback)
    response = render(request, template, ctx)
    return hx_toast(response, toast) if toast else response


@client_required
def client_booking(request):
    ctx = _board_context(request.user, request.GET.get("day"))
    if _is_htmx(request):
        return render(request, "schedule/partials/booking_board.html", ctx)
    return render(request, "client/booking.html", ctx)


@client_required
def client_week(request):
    return render(request, "client/week.html", _week_context(request.user))


@client_required
def client_bookings(request):
    return render(request, "client/bookings.html", _bookings_context(request.user))


@client_required
@require_POST
def client_book(request, slot_id):
    try:
        booking = services.book(request.user, slot_id)
    except services.BookingError as e:
        return _respond(request, e.message)
    slot = booking.slot
    return _respond(request, f"Вы записаны: {dates.day_short(slot.date)}, {dates.hm(slot.start_time)}. "
                             "Напомним накануне.")


@client_required
@require_POST
def client_cancel(request, booking_id):
    try:
        booking = services.cancel_by_client(request.user, booking_id)
    except services.BookingError as e:
        return _respond(request, e.message)
    return _respond(request, f"Запись на {dates.day_short(booking.date)} отменена")


# ---------- инструктор: «Сегодня» ----------

DONE_TOAST = "Готово — клиент получит уведомление"
ACTIONS = ("attend", "move", "cancel", "restore", "remove", "no_show")


def _reminded_text(n):
    return f"Напоминание отправлено {n} {dates.plural(n, 'клиенту', 'клиентам', 'клиентам')}"


def _who(user):
    """Имя в строке «Мои действия» — без склонения: «клиента Тимур Нургалиев»."""
    return f"клиента {user.display_name}"


def _day_link(d):
    return f"{reverse('coach_today')}?day={d.isoformat()}"


def _schedule_day(raw, today):
    """Выбранный день «Сегодня»: любой день начиная с понедельника текущей недели (прошедшие — только просмотр);
    раньше и мусор — сегодня."""
    d = _parse_date(raw)
    return d if d is not None and d >= _monday(today) else today


def _view_day(request, today):
    return _schedule_day(request.POST.get("view_day") or request.GET.get("view_day") or request.GET.get("day"), today)


def _week_strip(today, day):
    """Полоса Пн–Вс недели выбранного дня: «N чел» у дня с окнами, «—» без окон."""
    strip = services.week_days(_monday(day))
    for item in strip:
        d = item["date"]
        item.update(iso=d.isoformat(), n=d.day, selected=d == day, is_today=d == today,
                    count=f"{item['people']} чел" if item["has_slots"] else "—", aria=dates.day_full(d))
    return strip


def _optional_url(name):
    """Ссылка на экран, которого может ещё не быть (например, «Все записи» — coach_week)."""
    try:
        return reverse(name)
    except NoReverseMatch:
        return ""


def _decorate_rows(rows, readonly):
    """Подписи строк окна по C1-today: «Свободно / никто не записан», «пришла», «серия 4 дня», «1 из 2 · есть место»;
    действие строки: add («+ Записать»), came («✓ Пришла»), mark («Отметить»)."""
    clients = [p["client"] for r in rows for p in r["people"] if p["active"]]
    streaks = {pk: d.streak() for pk, d in stats_services._load(clients).items()} if clients else {}
    for r in rows:
        active = [p for p in r["people"] if p["active"]]
        names = [p["client"].display_name for p in active]
        r["who"] = ", ".join(names) if names else "Свободно"
        r["all_came"] = bool(active) and all(p["booking"].attended for p in active)
        if not active:
            r["sub"] = "никто не записан"
        elif r["group"]:
            n, cap = r["active_count"], r["slot"].capacity
            r["sub"] = f"{n} из {cap}" + (" · есть место" if n < cap else "")
        elif r["all_came"]:
            r["sub"] = verb(active[0]["client"], "пришёл", "пришла")
        else:
            n = streaks.get(active[0]["client"].pk, 0)
            r["sub"] = f"серия {n} {dates.plural(n, 'день', 'дня', 'дней')}" if n else ""
        r["sheet_sub"] = (f"Группа · {r['active_count']} из {r['slot'].capacity}" if r["group"] else "Индивидуальная")
        r["now_label"] = f"группа {r['active_count']} из {r['slot'].capacity}" if r["group"] else "индивид."
        r["came_label"] = "✓ Пришли" if len(active) > 1 else             ("✓ " + verb(active[0]["client"], "Пришёл", "Пришла") if active else "")
        # «Удалить окно?» — как на «Создать запись»: «На это время записан: <b>Тимур Нургалиев</b>…»
        r["del_word"] = (verb(active[0]["client"], "записан", "записана") if len(active) == 1 else "записаны")
        r["del_names"] = ", ".join(names)
        r["del_notice"] = "клиент получит" if len(active) == 1 else "клиенты получат"
        r["can_delete"] = not readonly and not r["started"]
        r["can_attend_all"] = bool(active) and any(p["can_attend"] for p in active)
        if readonly:
            r["act"] = ""
        elif not active:
            r["act"] = "add" if r["can_add"] else ""
        else:
            r["act"] = "came" if r["all_came"] else "mark"
        for p in r["people"]:
            client = p["client"]
            p["came_label"] = ("✓ " + verb(client, "Пришёл", "Пришла")) if p["booking"].attended \
                else verb(client, "Пришёл?", "Пришла?")
            p["hw_text"] = f"{client.first_name} пришлёт домашку за этот день"
            p["state_label"] = ("Не пришёл · ждём ДЗ" if p["no_show"] else
                                "Отменено · ДЗ не нужно" if p["booking"].hw_waived else "Отменено · ждём ДЗ")
            p["can_act"] = not readonly
    return rows


def _today_context(request, day=None):
    now = timeutil.now_local()
    today = now.date()
    day = day or today
    readonly = day < today
    rows = _decorate_rows(services.day_rows(day, now), readonly)
    current = next((i for i, r in enumerate(rows) if r["now"]), None)
    ctx = {
        "today": today, "day": day, "day_iso": day.isoformat(), "is_today": day == today, "readonly": readonly,
        "day_title": "Сегодня" if day == today else dates.day_short(day), "days": _week_strip(today, day),
        "week_url": _optional_url("coach_week"),
        "rows": rows,
        "rows_before": rows if current is None else rows[:current],
        "now_row": None if current is None else rows[current],
        "rows_after": [] if current is None else rows[current + 1:],
    }
    if not rows:
        word = "сегодня" if day == today else dates.weekday_acc(day).split(" ", 1)[1]
        ctx.update({"empty_word": word,
                    "create_url": f"{reverse('coach_create_slots')}?{urlencode({'day': day.isoformat()})}"})
    if day == today:
        kpis = stats_services.coach_today_kpis()
        waiting = reminders.hw_pending_clients(today)
        reminded = reminders.reminded_today_ids(today)
        n = len(waiting)
        ctx.update({
            "hw_required": kpis["hw_required"], "hw_done": kpis["hw_done"], "waiting_count": n,
            "all_reminded": bool(waiting) and all(c.pk in reminded for c in waiting),
            "reminded_label": _reminded_text(n),
            "remind": _remind_sheet([c for c in waiting if c.pk not in reminded]),
        })
    return ctx


REMIND_NAMES = 6  # сколько имён в шторке «Напомнить», остальные — «ещё N»


def _remind_sheet(targets):
    """Шторка «Напомнить о домашке» (C1-remind): сколько клиентов, имена, пример текста, подпись кнопки."""
    n = len(targets)
    if not n:
        return None
    one = n % 10 == 1 and n % 100 != 11
    names = [c.first_name for c in targets[:REMIND_NAMES]]
    if n > REMIND_NAMES:
        names.append(f"ещё {n - REMIND_NAMES}")
    return {
        "count": n, "names": names, "sample": reminders.hw_reminder_text(targets[0]),
        "intro": (f"{n} {dates.plural(n, 'клиент', 'клиента', 'клиентов')} ещё {'не прислал' if one else 'не прислали'} "
                  "видео за сегодня. У кого сегодня тренировка — тем не напоминаем."),
        "button": f"Отправить {n} {dates.plural(n, 'клиенту', 'клиентам', 'клиентам')}",
    }


def _remind_done(sent):
    one = sent % 10 == 1 and sent % 100 != 11
    who = f"{sent} {dates.plural(sent, 'клиенту', 'клиентам', 'клиентам')}"
    tail = ("Когда клиент загрузит видео, вы увидите его в «Проверке ДЗ»." if one
            else "Когда они загрузят видео, вы увидите их в «Проверке ДЗ».")
    return {"text": f"{who}. {tail}"}


def render_today_body(request, toast=None, **extra):
    day = _view_day(request, timeutil.today())
    response = render(request, "schedule/partials/today_body.html", {**_today_context(request, day), **extra})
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
    """«Сегодня» (C1-today): ?day=YYYY-MM-DD — день недели или будущий; HTMX получает только #today-body."""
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


def _action_text(action, client, slot, hw_required=True):
    when = dates.slot_when(slot)
    if action == "cancel" and not hw_required:
        return f"отменили тренировку {_who(client)} {when} — ДЗ за этот день не нужно"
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
            return _today_response(request, "Приход отмечен" if booking.attended else "Отметка прихода снята")
        if action == "move":
            slot_id = _int(request.POST.get("slot"))
            if slot_id is None:
                raise services.BookingError("Выберите время")
            booking = services.coach_move(pk, slot_id)
            text = _move_text(before.client, before.slot, booking.slot)
        elif action == "cancel":
            # галочка «<Имя> пришлёт домашку за этот день»: без JS и без поля — как раньше, ДЗ нужно
            hw_required = request.POST.get("hw_required") == "on" or "hw_form" not in request.POST
            services.coach_cancel(pk, hw_required=hw_required)
            text = _action_text(action, before.client, before.slot, hw_required)
        else:
            {"restore": services.coach_restore, "remove": services.coach_remove,
             "no_show": services.mark_no_show}[action](pk)
            text = _action_text(action, before.client, before.slot)
    except services.BookingError as e:
        return _today_response(request, e.message, error=True)
    log_action(text, _day_link(booking.date if action == "move" else before.date))
    return _today_response(request, DONE_TOAST)


@coach_required
@require_POST
def coach_slot_attend_all(request, slot_id):
    """«Отметить всех — пришли» в шторке окна (только сегодня)."""
    slot = Slot.objects.filter(pk=slot_id).first()
    try:
        if slot is None:
            raise services.BookingError("Окно не найдено")
        count = services.mark_all_attended(slot_id)
    except services.BookingError as e:
        return _today_response(request, e.message, error=True)
    if count:
        log_action(f"отметили приход всех в окне {dates.hm(slot.start_time)} ({dates.day_when(slot.date)})",
                   _day_link(slot.date))
    return _today_response(request, "Все отмечены")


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


def _move_context(booking, raw_day, raw_slot):
    """Шторка «Перенести» (C1-move): сетка дней, время выбранного дня, подпись кнопки."""
    today = timeutil.today()
    old = booking.slot
    days = []
    for item in services.move_days(booking):
        d, n = item["date"], item["slots_count"]
        days.append({"date": d, "iso": d.isoformat(), "wd": dates.WEEKDAYS_SHORT[d.weekday()], "n": d.day,
                     "count": f"{n} окн." if n else "нет", "off": not n,
                     "aria": dates.day_full(d).lower() + ("" if n else ", нет свободных окон")})
    chosen = _parse_date(raw_day)
    active = [d for d in days if not d["off"]]
    selected = next((d for d in active if d["date"] == chosen), active[0] if active else None)
    slots, slot = [], None
    if selected is not None:
        for t in services.move_targets(booking, selected["date"]):
            places = t.capacity - t.bookings.filter(status=Booking.Status.ACTIVE).count()
            slots.append({"slot": t, "time": dates.hm(t.start_time), "pk": t.pk,
                          "free": f"{places} {dates.plural(places, 'место', 'места', 'мест')}"})
        slot = next((x for x in slots if x["pk"] == _int(raw_slot)), slots[0] if slots else None)
    for d in days:
        d["selected"] = selected is not None and d["date"] == selected["date"]
    for x in slots:
        x["selected"] = slot is not None and x is slot
    when = "сегодня" if old.date == today else dates.day_when(old.date)
    kind = "группа" if old.kind == "group" else "индивидуальная"
    label = ""
    if selected is not None and slot is not None:
        label = (f"Перенести на {dates.WEEKDAYS_SHORT[selected['date'].weekday()].lower()} "
                 f"{selected['date'].day}, {slot['time']}")
    return {"booking": booking, "name_acc": accusative_name(booking.client), "first_name": booking.client.first_name,
            "current": f"Сейчас: {when}, {dates.hm(old.start_time)} · {kind}",
            "days_hint": "свободные места в группе" if old.kind == "group" else "свободные окна",
            "days": days, "slots": slots, "slot": slot, "cta": label}


@coach_required
@require_GET
def coach_move_targets(request, pk):
    """«Другой день…» (C1-move): шторка с сеткой дней и времени (HTMX-фрагмент #move-body).
    ?day=YYYY-MM-DD и ?slot=<id> — выбранные день и окно; без них — первый день с окнами и первое окно."""
    booking = get_object_or_404(Booking.objects.select_related("slot", "client"), pk=pk,
                                status=Booking.Status.ACTIVE)
    return render(request, "schedule/partials/move_sheet.html",
                  _move_context(booking, request.GET.get("day"), request.GET.get("slot")))


def _assign_context(slot, q=""):
    """Шторка «Записать на 14:00» (C1-assign): подходящие клиенты с подписями; q — поиск по имени, фамилии, телефону."""
    today = timeutil.today()
    group = slot.kind == "group"
    can_add = not services.slot_started(slot) and slot.bookings.filter(
        status=Booking.Status.ACTIVE).count() < slot.capacity
    clients = services.bookable_clients(slot) if can_add else []
    q = (q or "").strip().lower()
    if q:
        digits = "".join(ch for ch in q if ch.isdigit())
        clients = [c for c in clients if q in f"{c.first_name} {c.last_name} {c.last_name} {c.first_name}".lower()
                   or (digits and digits in c.phone)]
    labels = services.candidate_labels(clients, today)
    items = [{"client": c, "label": labels[c.pk], "acc": accusative_name(c), "first": c.first_name} for c in clients]
    when = "сегодня" if slot.date == today else "в этот день"
    return {"slot": slot, "time": dates.hm(slot.start_time), "items": items, "q": q, "can_add": can_add,
            "sub": f"{'Сегодня' if slot.date == today else dates.day_short(slot.date)} · "
                   f"{'группа' if group else 'индивидуальная'}",
            "hint": f"{'Клиенты группы' if group else 'Индивидуальные клиенты'}, свободные {when}"}


@coach_required
@require_GET
def coach_slot_assign(request, slot_id):
    """«+ Записать» (C1-assign): шторка выбора клиента; поиск (?q=, HX-Target=assign-results) обновляет только список."""
    slot = get_object_or_404(Slot, pk=slot_id)
    template = ("schedule/partials/assign_results.html" if request.headers.get("HX-Target") == "assign-results"
                else "schedule/partials/assign_sheet.html")
    return render(request, template, {**_assign_context(slot, request.GET.get("q")),
                                      "day_iso": _view_day(request, timeutil.today()).isoformat()})


@coach_required
@require_POST
def coach_remind_all(request):
    """«Отправить N клиентам» в шторке «Напомнить»: каждому — текст со своим именем; итог — «Напоминание отправлено»."""
    sent = reminders.remind_all_now()
    if sent:
        log_action(f"отправили напоминание о ДЗ {sent} {dates.plural(sent, 'клиенту', 'клиентам', 'клиентам')}")
    text = _reminded_text(sent)
    if _is_htmx(request):
        if sent:
            return render_today_body(request, remind_done=_remind_done(sent))
        return render_today_body(request, text)
    messages.success(request, text)
    return redirect("coach_today")


# ---------- инструктор: «Все записи» (W-all) ----------

def _week_label(monday):
    sunday = monday + timedelta(days=6)
    if monday.month == sunday.month:
        return f"{monday.day} – {dates.day_month(sunday)}"
    return f"{dates.day_month(monday)} – {dates.day_month(sunday)}"


def _week_row(item, href):
    """Строка окна: время, цвет типа, имена («свободно»), статус — «пришла» у закончившегося, «1 место» у группы."""
    people = item["people"]
    if people:
        who = ", ".join(c.display_name for c in people)
    elif item["ended"] and item["no_show"]:
        who = ", ".join(c.display_name for c in item["no_show"])
    else:
        who = "свободно"
    status = ""
    if people and item["ended"]:
        status = "пришли" if len(people) > 1 else verb(people[0], "пришёл", "пришла")
    elif not people and item["ended"] and item["no_show"]:
        status = verb(item["no_show"][0], "не пришёл", "не пришла")
    elif people and item["group"] and item["free"] > 0:
        status = f"{item['free']} {dates.plural(item['free'], 'место', 'места', 'мест')}"
    return {"href": href, "start": item["start"], "group": item["group"], "who": who, "free": not people,
            "status": status, "done": item["ended"] and bool(people)}


@coach_required
@require_GET
def coach_week(request):
    """«Все записи»: неделя Пн–Вс (?start=YYYY-MM-DD — любая дата недели), окна по дням; окно открывает свой день.
    Дни прошлых недель «Сегодня» не открывает, поэтому их строки — без ссылки."""
    today = timeutil.today()
    monday = _monday(_parse_date(request.GET.get("start")) or today)
    days, total = [], 0
    for item in services.week_days(monday, detail=True):
        d = item["date"]
        total += item["people"]
        link = f"{reverse('coach_today')}?day={d.isoformat()}" if d >= _monday(today) else ""
        if not item["has_slots"]:
            note = "окон нет"
        elif d == today:
            note = f"сегодня · {item['people']} чел"
        else:
            note = f"{item['people']} чел"
        days.append({"label": dates.day_short(d), "note": note, "is_today": d == today,
                     "rows": [_week_row(r, link) for r in item["slots"]]})
    nav = reverse("coach_week")
    return render(request, "schedule/coach_week.html", {
        "active_tab": "coach_today", "days": days,
        "title": f"{_week_label(monday)} · {total} {dates.plural(total, 'запись', 'записи', 'записей')}",
        "prev_url": f"{nav}?start={(monday - timedelta(days=7)).isoformat()}",
        "next_url": f"{nav}?start={(monday + timedelta(days=7)).isoformat()}",
    })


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
    if request.POST.get("from") == "today":  # «Удалить окно» из шторки окна на «Сегодня»
        return _today_response(request, toast, error=error)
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
