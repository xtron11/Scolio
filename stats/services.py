"""Статистика: статусы дней, серия, «ДЗ X из Y», таблица клиентов, плитки «Сегодня».

Правила дня (истории 68–70): до создания аккаунта — «none»; после сегодняшнего — «future»; активная запись
(пришёл или нет) — «training» (даже если ДЗ тоже есть); иначе есть Homework — «hw_done»; иначе сегодня — «today»,
прошедший день — «missed». «Нужно ли ДЗ» совпадает с `schedule.services.homework_required`: день до создания
аккаунта и день с активной записью ДЗ не требуют.
"""
from datetime import date, timedelta

from django.utils import timezone

from accounts.models import LessonType, User
from core import timeutil
from homework.models import Homework
from schedule import services as schedule_services
from schedule.dates import MONTHS_GEN, plural
from schedule.models import Booking, Slot

HW_DONE, TRAINING, MISSED, TODAY, FUTURE, NONE = "hw_done", "training", "missed", "today", "future", "none"
DONE_STATUSES = (HW_DONE, TRAINING)
LOW_PERCENT = 50
SORT_KEYS = ("name", "type", "hw", "streak", "trainings", "last")
DEFAULT_SORT = "hw"
ASC_FIRST = ("name", "type")  # у остальных колонок первый клик — по убыванию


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


# ---------- таблица клиентов ----------

def last_hw_label(last, today: date) -> str:
    if last is None:
        return "—"
    n = (today - last).days
    if n <= 0:
        return "сегодня"
    if n == 1:
        return "вчера"
    if n > 30:
        return f"{last.day} {MONTHS_GEN[last.month - 1]}"
    return f"{n} {plural(n, 'день', 'дня', 'дней')} назад"


def lesson_type_of(client) -> str:
    profile = getattr(client, "profile", None)
    return profile.lesson_type if profile else LessonType.INDIVIDUAL


def _matches(client, q: str) -> bool:
    q = q.strip().lower()
    if not q:
        return True
    if q in f"{client.last_name} {client.first_name}".lower() or q in f"{client.first_name} {client.last_name}".lower():
        return True
    digits = "".join(ch for ch in q if ch.isdigit())
    if digits.startswith("8"):
        digits = "7" + digits[1:]
    return bool(digits) and digits in "".join(ch for ch in client.phone if ch.isdigit())


def clients_table(period_days: int = 30, kind: str = "all", laggards: bool = False, q: str = "",
                  sort: str = DEFAULT_SORT, desc: bool = True) -> list:
    """Строки таблицы: фильтры по типу, «отстающим» (< 50% ДЗ) и поиску, сортировка по любой колонке."""
    period_days = 7 if period_days == 7 else 30
    today = timeutil.today()
    start = today - timedelta(days=period_days - 1)
    clients = [c for c in _active_clients() if _matches(c, q)]
    if kind in (LessonType.INDIVIDUAL, LessonType.GROUP):
        clients = [c for c in clients if lesson_type_of(c) == kind]
    days = _load(clients)
    last_hw: dict = {}
    for cid, d in (Homework.objects.filter(client_id__in=days.keys()).order_by("date")
                   .values_list("client_id", "date")):
        last_hw[cid] = d
    rows = []
    for c in clients:
        dd = days[c.pk]
        x, y = dd.hw_ratio(start, today)
        low = bool(y) and x * 100 < LOW_PERCENT * y
        if laggards and not low:
            continue
        last = last_hw.get(c.pk)
        rows.append({
            "client": c, "pk": c.pk, "name": c.full_name, "phone": c.phone, "lesson_type": lesson_type_of(c),
            "hw_x": x, "hw_y": y, "pct": round(100 * x / y) if y else 0, "low": low, "streak": dd.streak(),
            "trainings": sum(1 for s in dd.statuses(max(start, dd.joined), today).values() if s == TRAINING),
            "last": last, "last_label": last_hw_label(last, today),
        })
    if sort not in SORT_KEYS:
        sort = DEFAULT_SORT
    keys = {
        "name": lambda r: r["name"].lower(),
        "type": lambda r: r["lesson_type"],
        "hw": lambda r: (r["pct"] if r["hw_y"] else -1, r["hw_x"]),
        "streak": lambda r: r["streak"],
        "trainings": lambda r: r["trainings"],
        "last": lambda r: r["last"] or date.min,
    }
    rows.sort(key=lambda r: r["name"].lower())  # при равенстве ключа — по имени
    rows.sort(key=keys[sort], reverse=desc)
    return rows


def streak_caption(count: int, best: int) -> str:
    """Подпись под серией: «Ещё 2 — и новый рекорд» / «Это ваш рекорд!» / «Начните серию сегодня»."""
    if count <= 0:
        return "Начните серию сегодня"
    if count >= best:
        return "Это ваш рекорд!"
    return f"Ещё {best - count} — и новый рекорд"
