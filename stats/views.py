import calendar
from datetime import date
from urllib.parse import urlencode

from django.shortcuts import render

from accounts.decorators import client_required, coach_required
from accounts.models import LessonType
from core import timeutil
from schedule.dates import MONTHS_GEN, MONTHS_NOM, WEEKDAYS_SHORT, day_month, plural
from . import services
MAX_MONTHS = 12

# ---------- клиент: «Прогресс» ----------

def _month_start(d: date) -> date:
    return d.replace(day=1)

def _shift_month(d: date, delta: int) -> date:
    index = d.year * 12 + d.month - 1 + delta
    return date(index // 12, index % 12 + 1, 1)

def _month_key(d: date) -> str:
    return f"{d.year}-{d.month:02d}"

def _parse_month(raw, fallback: date) -> date:
    try:
        year, month = (int(part) for part in str(raw).split("-"))
        return date(year, month, 1)
    except (ValueError, TypeError):
        return fallback

def _month_label(d: date, today: date) -> str:
    return MONTHS_NOM[d.month - 1] + (f" {d.year}" if d.year != today.year else "")

STATUS_LABELS = {services.HW_DONE: "ДЗ сдано", services.TRAINING: "тренировка", services.MISSED: "пропуск"}

def _streak_card(client, today: date) -> dict:
    """Карточка серии: число, «дней подряд», подпись и 7 столбиков последних дней."""
    current, best = services.streak(client), services.best_streak(client)
    week = services.statuses(client, date.fromordinal(today.toordinal() - 6), today)
    counted = sum(1 for status in week.values() if status in services.DONE_STATUSES)
    return {
        "count": current, "unit": f"{plural(current, 'день', 'дня', 'дней')} подряд",
        "caption": services.streak_caption(current, best),
        "bars": [{"status": status, "is_today": d == today} for d, status in week.items()],
        "chart_label": "Последние 7 дней: " + ("все засчитаны" if counted == 7 else f"засчитано {counted} из 7"),
    }

def _day_label(d: date, status: str, is_today: bool) -> str:
    """Подпись дня для экранного диктора: «3 ноября, ДЗ сдано», «9 ноября, сегодня», «10 ноября»."""
    parts = [day_month(d)]
    if is_today:
        parts.append("сегодня")
    if status in STATUS_LABELS:
        parts.append(STATUS_LABELS[status])
    return ", ".join(parts)

def _calendar(client, month: date, today: date) -> dict:
    last = date(month.year, month.month, calendar.monthrange(month.year, month.month)[1])
    result = services.statuses(client, month, last)
    counts = {"hw_done": 0, "training": 0, "missed": 0}
    cells: list = [None] * month.weekday()
    for d, status in result.items():
        if status in counts:
            counts[status] += 1
        cells.append({"n": d.day, "status": status, "is_today": d == today,
                      "label": _day_label(d, status, d == today)})
    return {"title": f"{MONTHS_NOM[month.month - 1]} {month.year}", "cells": cells, "counts": counts}

def _tiles(client, start: date, end: date) -> dict:
    """Плитки итогов: «5 из 6 ДЗ сдано», «2 тренировки», «1 пропуск» (склонение по числу)."""
    summary = services.period_summary(client, start, end)
    done, total = services.hw_ratio(client, start, end)
    return {
        "hw": f"{done} из {total}",
        "training": summary["training"], "training_label": plural(summary["training"], "тренировка", "тренировки", "тренировок"),
        "missed": summary["missed"], "missed_label": plural(summary["missed"], "пропуск", "пропуска", "пропусков"),
    }

def _progress_context(request, client) -> dict:
    today = timeutil.today()
    joined_month = _month_start(services._joined(client))
    this_month = _month_start(today)
    first = max(joined_month, _shift_month(this_month, -(MAX_MONTHS - 1)))
    first = min(first, this_month)
    options = []
    m = first
    while m <= this_month:
        options.append({"value": _month_key(m), "label": _month_label(m, today)})
        m = _shift_month(m, 1)
    range_mode = request.GET.get("mode") == "range"
    if range_mode:
        default_from = max(first, _shift_month(this_month, -2))
        start_m = min(max(_parse_month(request.GET.get("from"), default_from), first), this_month)
        end_m = min(max(_parse_month(request.GET.get("to"), this_month), first), this_month)
        if start_m > end_m:
            start_m, end_m = end_m, start_m
        months = []
        m = start_m
        while m <= end_m:
            months.append(m)
            m = _shift_month(m, 1)
        period_start = start_m
        period_end = date(end_m.year, end_m.month, calendar.monthrange(end_m.year, end_m.month)[1])
        low, high = MONTHS_NOM[start_m.month - 1].lower(), MONTHS_NOM[end_m.month - 1].lower()
        period_label = f"Итого за {low}" + (f" — {high}" if start_m != end_m else "")
        from_value, to_value = _month_key(start_m), _month_key(end_m)
    else:
        months = [this_month]
        period_start, period_end = this_month, today
        period_label = f"{MONTHS_NOM[this_month.month - 1]}, по сегодняшний день"
        from_value = to_value = ""
    default_from = max(first, _shift_month(this_month, -2))
    if joined_month == first:
        period_hint = (f"Выберите первый и последний месяц. Данные есть с {MONTHS_GEN[first.month - 1]} — "
                       "с них вы в Scolio.")
    else:
        period_hint = "Выберите первый и последний месяц. Показаны последние 12 месяцев."
    return {
        "range_mode": range_mode,
        "period_first": _month_key(first), "period_last": _month_key(this_month),
        "period_default_from": _month_key(default_from), "period_hint": period_hint,
        "current_month_label": MONTHS_NOM[this_month.month - 1],
        "month_options": options, "from_value": from_value, "to_value": to_value,
        "period_label": period_label,
        "tiles": _tiles(client, period_start, period_end),
        "calendars": [_calendar(client, m, today) for m in months],
        "weekdays": WEEKDAYS_SHORT,
    }

@client_required
def client_progress(request):
    client = request.user
    context = _progress_context(request, client)
    if request.headers.get("HX-Request"):
        return render(request, "stats/partials/progress_view.html", context)
    context.update({"card": _streak_card(client, timeutil.today()), "active_tab": "client_progress"})
    return render(request, "stats/client_progress.html", context)

# ---------- инструктор: «Клиенты» плитками (K3-grid) ----------

ORDERS = (("laggards", "Сначала отстающие"), ("name", "По имени"))
KIND_CHIPS = ((LessonType.GROUP, "Группа"), (LessonType.INDIVIDUAL, "Индивид."))

def _clients_filters(params) -> dict:
    order = params.get("order") if params.get("order") in dict(ORDERS) else "laggards"
    kind = params.get("kind") if params.get("kind") in dict(KIND_CHIPS) else ""
    return {"order": order, "kind": kind, "q": (params.get("q") or "").strip()[:100]}

def _query(**params) -> str:
    return urlencode({k: v for k, v in params.items() if v})

@coach_required
def coach_clients(request):
    """Плитки клиентов: чипы порядка («Сначала отстающие» / «По имени») и типа (повторное нажатие снимает),
    поиск ?q= (HTMX — только список плиток)."""
    f = _clients_filters(request.GET)
    tiles = services.client_tiles(f["order"], f["kind"] or None, f["q"])
    context = {"tiles": tiles, "f": f,
               "chips": [{"label": label, "pressed": f["order"] == key,
                          "query": _query(order=key, kind=f["kind"], q=f["q"])} for key, label in ORDERS]
               + [{"label": label, "pressed": f["kind"] == key,
                   "query": _query(order=f["order"], kind="" if f["kind"] == key else key, q=f["q"])}
                  for key, label in KIND_CHIPS],
               "active_tab": "coach_clients"}
    if request.headers.get("HX-Request"):
        return render(request, "coach/partials/client_tiles.html", context)
    return render(request, "coach/clients.html", context)
