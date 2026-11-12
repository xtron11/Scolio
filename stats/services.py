"""Статистика: статусы дней, серия, «ДЗ X из Y», плитки «Сегодня», плитки и карточка клиента у инструктора.

Правила дня (истории 68–70): до создания аккаунта — «none»; после сегодняшнего — «future»; активная запись
(пришёл или нет) — «training» (даже если ДЗ тоже есть); иначе есть Homework — «hw_done»; иначе сегодня — «today»,
прошедший день — «missed». «Нужно ли ДЗ» совпадает с `schedule.services.homework_required`: день до создания
аккаунта и день с активной записью ДЗ не требуют.
"""
from datetime import date, timedelta

from django.utils import timezone

from accounts.models import LessonType, User
from core import timeutil
from core.grammar import verb
from homework.models import Homework
from schedule import services as schedule_services
from schedule.dates import MONTHS_GEN, MONTHS_NOM, WEEKDAYS_SHORT, plural
from schedule.models import Booking, Slot

HW_DONE, TRAINING, MISSED, TODAY, FUTURE, NONE = "hw_done", "training", "missed", "today", "future", "none"
DONE_STATUSES = (HW_DONE, TRAINING)
LOW_PERCENT = 50


class _Days:
    """Дни одного клиента: даты ДЗ и тренировок в памяти, статус считается без запросов."""

    def __init__(self, joined: date, hw: set, training: set, today: date, waived: frozenset = frozenset()):
        # waived — дни, отменённые инструктором без ДЗ (Booking.hw_waived): не пропуск, как в homework_required
        self.joined, self.hw, self.training, self.today, self.waived = joined, hw, training, today, waived

    def status(self, d: date) -> str:
        if d < self.joined:
            return NONE
        if d > self.today:
            return FUTURE
        if d in self.training:
            return TRAINING
        if d in self.hw:
            return HW_DONE
        if d in self.waived:
            return NONE
        return TODAY if d == self.today else MISSED

    def done(self, d: date) -> bool:
        return self.status(d) in DONE_STATUSES

    def streak(self) -> int:
        d = self.today if self.done(self.today) else self.today - timedelta(days=1)
        n = 0
        while d >= self.joined:
            if self.done(d):
                n += 1
            elif d not in self.waived:  # день без ДЗ серию не рвёт и не продлевает
                break
            d -= timedelta(days=1)
        return n

    def _waived_between(self, a: date, b: date) -> bool:
        d = a + timedelta(days=1)
        while d < b:
            if d not in self.waived:
                return False
            d += timedelta(days=1)
        return True

    def best_streak(self) -> int:
        days = sorted(d for d in (self.hw | self.training) if self.joined <= d <= self.today)
        best = run = 0
        prev = None
        for d in days:
            run = run + 1 if prev is not None and self._waived_between(prev, d) else 1
            best = max(best, run)
            prev = d
        return best

    def statuses(self, start: date, end: date) -> dict:
        out, d = {}, start
        while d <= end:
            out[d] = self.status(d)
            d += timedelta(days=1)
        return out

    def hw_ratio(self, start: date, end: date) -> tuple:
        """X из Y: дни с даты создания по сегодня (сегодня — только если уже сдано), без дней тренировок."""
        x = y = 0
        d = max(start, self.joined)
        end = min(end, self.today)
        while d <= end:
            s = self.status(d)
            if s == HW_DONE:
                x += 1
                y += 1
            elif s == MISSED:
                y += 1
            d += timedelta(days=1)
        return x, y


def _joined(client) -> date:
    return timezone.localtime(client.date_joined).date()


def _load(clients) -> dict:
    """{client_id: _Days} тремя запросами на всех клиентов (ДЗ, тренировки, дни без ДЗ — hw_waived)."""
    clients = list(clients)
    ids = [c.pk for c in clients]
    today = timeutil.today()
    hw: dict = {i: set() for i in ids}
    training: dict = {i: set() for i in ids}
    waived: dict = {i: set() for i in ids}
    for cid, d in Homework.objects.filter(client_id__in=ids).values_list("client_id", "date"):
        hw[cid].add(d)
    for cid, d in (Booking.objects.filter(client_id__in=ids, status=Booking.Status.ACTIVE)
                   .values_list("client_id", "date")):
        training[cid].add(d)
    for cid, d in (Booking.objects.filter(client_id__in=ids, status=Booking.Status.CANCELLED_BY_COACH, hw_waived=True)
                   .values_list("client_id", "date")):
        waived[cid].add(d)
    return {c.pk: _Days(_joined(c), hw[c.pk], training[c.pk], today, frozenset(waived[c.pk])) for c in clients}


def _days(client) -> _Days:
    return _load([client])[client.pk]


def day_status(client, d: date) -> str:
    return _days(client).status(d)


def statuses(client, start: date, end: date) -> dict:
    return _days(client).statuses(start, end)


def streak(client) -> int:
    return _days(client).streak()


def best_streak(client) -> int:
    return _days(client).best_streak()


def hw_ratio(client, start: date, end: date) -> tuple:
    return _days(client).hw_ratio(start, end)


def period_summary(client, start: date, end: date) -> dict:
    counts = {"hw_done": 0, "training": 0, "missed": 0}
    for s in statuses(client, start, end).values():
        if s in counts:
            counts[s] += 1
    return counts


# ---------- «Сегодня» у инструктора ----------

def _active_clients():
    return User.objects.filter(role=User.Role.CLIENT, is_active=True).select_related("profile")


def coach_today_kpis() -> dict:
    """Плитки экрана «Сегодня»: тренировки, ДЗ на проверке, сдали сегодня «X из Y», процент сдачи за 7 дней."""
    today = timeutil.today()
    bookings = Booking.objects.filter(date=today, status=Booking.Status.ACTIVE)
    free_slots = sum(1 for s in Slot.objects.filter(date=today).prefetch_related("bookings")
                     if sum(1 for b in s.bookings.all() if b.status == Booking.Status.ACTIVE) < s.capacity)
    clients = list(_active_clients())
    days = _load(clients)
    required = schedule_services.homework_required_ids(clients, today)
    hw_done = hw_required = 0
    rates = []
    for c in clients:
        if c.pk in required:
            hw_required += 1
            if today in days[c.pk].hw:
                hw_done += 1
        x, y = days[c.pk].hw_ratio(today - timedelta(days=6), today)
        if y:
            rates.append(x / y)
    return {
        "trainings": bookings.count(),
        "clients": bookings.values("client_id").distinct().count(),
        "free_slots": free_slots,
        "pending": Homework.objects.filter(status=Homework.Status.PENDING).count(),
        "hw_done": hw_done,
        "hw_required": hw_required,
        "week_rate": round(100 * sum(rates) / len(rates)) if rates else 0,
    }


# ---------- клиенты инструктора: плитки (K3-grid) и карточка (K-profile) ----------

BOOKED = "booked"  # будущая активная запись — только в карточке клиента
RECENT_HW = 7


def lesson_type_of(client) -> str:
    profile = getattr(client, "profile", None)
    return profile.lesson_type if profile else LessonType.INDIVIDUAL


def _matches(client, q: str) -> bool:
    """Поиск по имени и фамилии в любом порядке или по цифрам телефона (8… = +7…)."""
    q = q.strip().lower()
    if not q:
        return True
    if q in f"{client.last_name} {client.first_name}".lower() or q in f"{client.first_name} {client.last_name}".lower():
        return True
    digits = "".join(ch for ch in q if ch.isdigit())
    if digits.startswith("8"):
        digits = "7" + digits[1:]
    return bool(digits) and digits in "".join(ch for ch in client.phone if ch.isdigit())


def client_tiles(order: str = "laggards", kind: str | None = None, q: str = "") -> list:
    """Плитки «Клиенты» (K3-grid): активные клиенты, сдача ДЗ за неделю «X из Y» и статусы 7 последних дней.
    order: «laggards» — сначала меньшая доля сдачи (без данных — в конце), иначе по имени;
    kind: «individual» / «group» / None — все; q — поиск по имени или телефону.
    → [{client, name, initials, kind, hw_x, hw_y, low (< LOW_PERCENT), days: [status × 7]}]."""
    today = timeutil.today()
    start = today - timedelta(days=6)
    clients = [c for c in _active_clients() if _matches(c, q or "")]
    if kind in (LessonType.INDIVIDUAL, LessonType.GROUP):
        clients = [c for c in clients if lesson_type_of(c) == kind]
    days = _load(clients)
    tiles = []
    for c in clients:
        dd = days[c.pk]
        x, y = dd.hw_ratio(start, today)
        tiles.append({"client": c, "name": c.display_name, "initials": c.initials, "kind": lesson_type_of(c),
                      "hw_x": x, "hw_y": y, "low": bool(y) and x * 100 < LOW_PERCENT * y,
                      "days": list(dd.statuses(start, today).values())})
    tiles.sort(key=lambda t: t["name"].lower())
    if order != "name":
        tiles.sort(key=lambda t: t["hw_x"] / t["hw_y"] if t["hw_y"] else 2)
    return tiles


def _month_end(month: date) -> date:
    return _shift_month(month, 1) - timedelta(days=1)


def _shift_month(month: date, delta: int) -> date:
    index = month.year * 12 + month.month - 1 + delta
    return date(index // 12, index % 12 + 1, 1)


def card_months(client) -> tuple:
    """(первый, последний) месяц карточки: с месяца создания аккаунта до месяца конца горизонта записи."""
    last = max(schedule_services.booking_horizon_end(), timeutil.today()).replace(day=1)
    return min(_joined(client).replace(day=1), last), last


def _day_title(d: date) -> str:
    """«Вс, 8 ноября»."""
    return f"{WEEKDAYS_SHORT[d.weekday()]}, {d.day} {MONTHS_GEN[d.month - 1]}"


def _training_title(booking) -> str:
    kind = "групповая" if booking.slot.kind == LessonType.GROUP else "индивидуальная"
    return f"Тренировка в {booking.slot.start_time:%H:%M}, {kind}"


def _day_text(client, d, status, booking, work, waived) -> tuple:
    """Подробности дня под календарём: (заголовок, подпись) — как на доске K-profile."""
    from homework.services import duration_mss

    if status == TRAINING:
        return _training_title(booking), verb(client, "пришёл", "пришла")
    if status == TODAY and booking is not None:
        return _training_title(booking), "сегодня · " + verb(client, "ещё не отмечен", "ещё не отмечена")
    if status == TODAY:
        return "ДЗ ещё не сдано", "сегодня · можно сдать до 23:59"
    if status == BOOKED:
        return _training_title(booking), verb(client, "записан", "записана") + " · отменить может до 23:59 накануне"
    if status == HW_DONE:
        state = "ждёт проверки" if work.status == Homework.Status.PENDING else "проверено"
        return "ДЗ сдано", f"видео {duration_mss(work.duration_sec)} · {state}"
    if status == MISSED:
        return "Пропуск", "не было ни домашки, ни тренировки"
    if status == FUTURE:
        return "Записи нет", f"в этот день {client.first_name} пока " + verb(client, "не записан", "не записана")
    if waived:
        return "Тренировка отменена", "домашка за этот день не нужна"
    return "Нет данных", ""


def client_card(client, month: date) -> dict:
    """Карточка клиента (K-profile) за месяц month (любой его день).
    Плитки — по месяцу до сегодня: «X из Y» ДЗ сдано, серия, тренировки. cells — календарь: None — пустая клетка
    до 1-го числа; клетка {date, n, status, title, sub, selected}; status — hw_done / training / missed /
    booked (будущая запись) / today (сегодня: запись ещё не началась или ДЗ ещё нет) / future / none.
    selected — клетка сегодня (или 1-е число). recent — последние 7 ДЗ: {hw, label «Вс, 8 ноября · 3:05», pending}."""
    from homework.services import duration_mss

    today = timeutil.today()
    month = month.replace(day=1)
    end = _month_end(month)
    dd = _days(client)
    bookings = {b.date: b for b in Booking.objects.filter(
        client=client, status=Booking.Status.ACTIVE, date__range=(month, end)).select_related("slot")}
    homework = {h.date: h for h in Homework.objects.filter(client=client, date__range=(month, end))}
    now = timeutil.now_local()
    cells: list = [None] * month.weekday()
    trainings = 0
    d = month
    while d <= end:
        status, booking = dd.status(d), bookings.get(d)
        if booking is not None and d == today:
            started = schedule_services.attendance(booking, now) in ("auto", "marked")
            status = TRAINING if started else TODAY
        elif booking is not None and d > today:
            status = BOOKED
        if status == TRAINING:
            trainings += 1
        title, sub = _day_text(client, d, status, booking, homework.get(d), d in dd.waived)
        cells.append({"date": d, "n": d.day, "status": status, "title": f"{_day_title(d)} — {title}", "sub": sub,
                      "selected": False})
        d += timedelta(days=1)
    days = [c for c in cells if c]
    selected = next((c for c in days if c["date"] == today), days[0])
    selected["selected"] = True
    x, y = dd.hw_ratio(month, min(end, today))
    streak = dd.streak()
    first, last = card_months(client)
    joined = _joined(client)
    since = f"с {joined.day} {MONTHS_GEN[joined.month - 1]}" + (f" {joined.year}" if joined.year != today.year else "")
    recent = [{"hw": h, "pending": h.status == Homework.Status.PENDING,
               "label": f"{_day_title(h.date)} · {duration_mss(h.duration_sec)}"}
              for h in Homework.objects.filter(client=client).order_by("-date")[:RECENT_HW]]
    return {
        "hw": f"{x} из {y}",
        "streak": streak, "streak_label": plural(streak, "день", "дня", "дней") + " подряд",
        "trainings": trainings, "trainings_label": plural(trainings, "тренировка", "тренировки", "тренировок"),
        "since": since, "month": month,
        "month_title": MONTHS_NOM[month.month - 1] + (f" {month.year}" if month.year != today.year else ""),
        "prev_month": _shift_month(month, -1) if month > first else None,
        "next_month": _shift_month(month, 1) if month < last else None,
        "cells": cells, "selected": selected, "recent": recent,
    }


def streak_caption(count: int, best: int) -> str:
    """Подпись под серией: «Ещё 2 — и новый рекорд» / «Это ваш рекорд!» / «Начните серию сегодня»."""
    if count <= 0:
        return "Начните серию сегодня"
    if count >= best:
        return "Это ваш рекорд!"
    return f"Ещё {best - count} — и новый рекорд"
