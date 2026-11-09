"""Вся бизнес-логика записи. Вьюхи ничего не проверяют сами — только вызывают эти функции."""
from collections import defaultdict
from datetime import date, datetime, time, timedelta

from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.urls import reverse
from django.utils import timezone

from accounts.models import LessonType, User
from core import timeutil
from notifications.models import Notification
from core.grammar import verb
from notifications.services import notify, notify_coach

from . import dates
from .models import Booking, Slot, TimeTemplate

ACTIVE = Booking.Status.ACTIVE
DURATIONS = (45, 60, 90)
TAKEN_MESSAGE = "Это время только что заняли — выберите другое"
TODAY_NO_CANCEL = "Тренировка сегодня — отменить уже нельзя"


class BookingError(Exception):
    """Отказ по правилам записи; .message — текст для пользователя."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message


# ---------- общее ----------

def capacity_for(kind) -> int:
    """Индивидуальное окно — 1 человек, групповое — 2."""
    return 2 if kind == LessonType.GROUP else 1


def client_kind(client) -> str:
    from accounts.views import client_profile  # get_or_create профиля (таск 02)
    return client_profile(client).lesson_type


def _active_count(slot) -> int:
    return slot.bookings.filter(status=ACTIVE).count()


def _slot_started(slot, now: datetime) -> bool:
    return timeutil.local_dt(slot.date, slot.start_time) <= now


def _day_conflict(client, d: date, exclude_pk=None):
    qs = Booking.objects.filter(client=client, date=d, status=ACTIVE).select_related("slot")
    if exclude_pk:
        qs = qs.exclude(pk=exclude_pk)
    return qs.first()


def one_per_day_message(booking) -> str:
    return (f"В этот день вы уже записаны на {dates.hm(booking.slot.start_time)}. "
            "На один день можно записаться только один раз.")


def _state(slot, active_count: int, my_booking, now: datetime) -> str:
    """my_booking — активная запись клиента на день окна (или None)."""
    if my_booking is not None and my_booking.slot_id == slot.pk:
        return "mine"
    if _slot_started(slot, now):
        return "blocked"
    if active_count >= slot.capacity:
        return "full"
    if my_booking is not None:
        return "blocked"
    return "free"


def slot_state_for(client, slot) -> str:
    """«free» | «mine» | «full» | «blocked» (чужой тип, прошедшее время, уже есть запись в этот день)."""
    my = _day_conflict(client, slot.date)
    if slot.kind != client_kind(client) and not (my and my.slot_id == slot.pk):
        return "blocked"
    return _state(slot, _active_count(slot), my, timeutil.now_local())


def client_slots(client, start: date, end: date) -> dict:
    """Окна типа клиента с start по end включительно: {date: [(slot, state), ...]} — без запросов в цикле."""
    now = timeutil.now_local()
    slots = (Slot.objects.filter(date__range=(start, end), kind=client_kind(client))
             .annotate(active=Count("bookings", filter=Q(bookings__status=ACTIVE))))
    mine = {b.date: b for b in Booking.objects.filter(client=client, status=ACTIVE, date__range=(start, end))
            .select_related("slot")}
    result = defaultdict(list)
    for s in slots:
        result[s.date].append((s, _state(s, s.active, mine.get(s.date), now)))
    # окно, на которое клиент записан, показываем даже если его тип с тех пор сменился
    for d, b in mine.items():
        if all(s.pk != b.slot_id for s, _ in result[d]):
            result[d].append((b.slot, "mine"))
            result[d].sort(key=lambda pair: pair[0].start_time)
    return dict(result)


# ---------- запись клиентом ----------

def book(client, slot_id) -> Booking:
    """Клиент записывается на окно. Все проверки — под блокировкой окна (select_for_update)."""
    kind = client_kind(client)
    with transaction.atomic():
        slot = Slot.objects.select_for_update().filter(pk=slot_id).first()
        if slot is None:
            raise BookingError("Это окно больше недоступно — выберите другое")
        if slot.kind != kind:
            raise BookingError("Это окно для другого типа занятий")
        if _slot_started(slot, timeutil.now_local()):
            raise BookingError("Это время уже прошло — выберите другое")
        existing = _day_conflict(client, slot.date)
        if existing is not None:
            if existing.slot_id == slot.pk:
                raise BookingError("Вы уже записаны на это время")
            raise BookingError(one_per_day_message(existing))
        if _active_count(slot) >= slot.capacity:
            raise BookingError(TAKEN_MESSAGE)
        booking = _create_booking(client, slot)
    when = f"{dates.slot_when(slot)}–{dates.hm(slot.end_time)}"
    notify_coach(Notification.Kind.CLIENT_BOOKED, client,
                 f"{verb(client, 'записался', 'записалась')} на {when}", link=_day_link(slot.date))
    return booking


def _day_link(d: date) -> str:
    """Расписание инструктора на этот день."""
    return f"{reverse('coach_today')}?day={d.isoformat()}"


def _create_booking(client, slot) -> Booking:
    try:
        with transaction.atomic():
            return Booking.objects.create(client=client, slot=slot, date=slot.date, status=ACTIVE)
    except IntegrityError:
        raise BookingError("На один день можно записаться только один раз.")


def cancel_deadline(booking) -> datetime:
    """23:59 дня накануне тренировки (Алматы)."""
    return timeutil.local_dt(booking.date - timedelta(days=1), time(23, 59))


def can_client_cancel(booking) -> bool:
    """Активная запись, и тренировка не сегодня и не в прошлом (до 23:59 накануне включительно)."""
    return booking.status == ACTIVE and timeutil.today() < booking.date


def cancel_by_client(client, booking_id) -> Booking:
    booking = Booking.objects.filter(pk=booking_id, client=client, status=ACTIVE).select_related("slot").first()
    if booking is None:
        raise BookingError("Запись не найдена")
    if not can_client_cancel(booking):
        raise BookingError(TODAY_NO_CANCEL)
    booking.status = Booking.Status.CANCELLED_BY_CLIENT
    booking.save(update_fields=["status"])
    notify_coach(Notification.Kind.CLIENT_CANCELLED, client,
                 f"{verb(client, 'отменил', 'отменила')} запись на {dates.slot_when(booking.slot)}",
                 link=_day_link(booking.date))
    return booking


def active_booking_on(client, d: date):
    return _day_conflict(client, d)


def upcoming_bookings(client) -> list:
    """Сегодняшние и будущие активные записи клиента."""
    return list(Booking.objects.filter(client=client, status=ACTIVE, date__gte=timeutil.today())
                .select_related("slot").order_by("date", "slot__start_time"))


def homework_required(client, d: date) -> bool:
    """ДЗ нужно, если в этот день нет активной записи и день не раньше создания аккаунта."""
    if d < timezone.localtime(client.date_joined).date():
        return False
    return _day_conflict(client, d) is None


def homework_required_ids(clients, d: date) -> set:
    """То же, что homework_required, для списка клиентов — одним запросом броней на дату."""
    clients = [c for c in clients if d >= timezone.localtime(c.date_joined).date()]
    if not clients:
        return set()
    booked = set(Booking.objects.filter(date=d, status=ACTIVE, client_id__in=[c.pk for c in clients])
                 .values_list("client_id", flat=True))
    return {c.pk for c in clients if c.pk not in booked}


# ---------- действия инструктора ----------

def _link(name):
    return reverse(name)


def _lock_booking(booking_id) -> Booking:
    booking = Booking.objects.select_for_update().filter(pk=booking_id).first()
    if booking is None:
        raise BookingError("Запись не найдена")
    return booking


def _check_place(slot, client, exclude_pk=None):
    taken = slot.bookings.filter(status=ACTIVE).exclude(pk=exclude_pk).count()
    if taken >= slot.capacity:
        raise BookingError("В этом окне нет свободного места")
    other = _day_conflict(client, slot.date, exclude_pk=exclude_pk)
    if other is not None:
        raise BookingError(f"Клиент уже записан в этот день на {dates.hm(other.slot.start_time)}")


def coach_book(client_id, slot_id) -> Booking:
    """Инструктор записывает клиента подходящего типа на окно со свободным местом."""
    client = User.objects.filter(pk=client_id, role=User.Role.CLIENT, is_active=True).first()
    if client is None:
        raise BookingError("Клиент не найден")
    with transaction.atomic():
        slot = Slot.objects.select_for_update().filter(pk=slot_id).first()
        if slot is None:
            raise BookingError("Окно не найдено")
        if slot.kind != client_kind(client):
            raise BookingError("У клиента другой тип занятий")
        _check_place(slot, client)
        booking = _create_booking(client, slot)
    notify(client, Notification.Kind.BOOKED, f"Инструктор записал вас на {dates.slot_when(slot)}",
           _link("client_booking"))
    return booking


def move_targets(booking, d: date) -> list:
    """Окна того же типа со свободным местом на дату d (кроме текущего); на другой день — если клиент там не записан."""
    return move_targets_many([booking], d)[booking.pk]


def move_targets_many(bookings, d: date) -> dict:
    """move_targets для нескольких записей разом: {booking.pk: [Slot]} — два запроса на всех."""
    bookings = list(bookings)
    result = {b.pk: [] for b in bookings}
    if d < timeutil.today() or not bookings:
        return result
    busy = defaultdict(set)  # клиент → его активные записи на дату d
    for cid, pk in (Booking.objects.filter(date=d, status=ACTIVE, client_id__in={b.client_id for b in bookings})
                    .values_list("client_id", "pk")):
        busy[cid].add(pk)
    free = [s for s in Slot.objects.filter(date=d).annotate(active=Count("bookings", filter=Q(bookings__status=ACTIVE)))
            if s.active < s.capacity]
    for b in bookings:
        if busy[b.client_id] - {b.pk}:
            continue
        result[b.pk] = [s for s in free if s.kind == b.slot.kind and s.pk != b.slot_id]
    return result


def coach_move(booking_id, new_slot_id) -> Booking:
    with transaction.atomic():
        booking = _lock_booking(booking_id)
        if booking.status != ACTIVE:
            raise BookingError("Перенести можно только активную запись")
        old_slot = booking.slot
        slot = Slot.objects.select_for_update().filter(pk=new_slot_id).first()
        if slot is None:
            raise BookingError("Окно не найдено")
        if slot.pk == old_slot.pk:
            raise BookingError("Клиент уже записан на это окно")
        if slot.kind != old_slot.kind:
            raise BookingError("Можно перенести только в окно того же типа")
        _check_place(slot, booking.client, exclude_pk=booking.pk)
        booking.slot, booking.date = slot, slot.date
        booking.attended, booking.reminder_sent_at = False, None
        try:
            with transaction.atomic():
                booking.save(update_fields=["slot", "date", "attended", "reminder_sent_at"])
        except IntegrityError:
            raise BookingError("Клиент уже записан в этот день")
    notify(booking.client, Notification.Kind.MOVED,
           f"Тренировка перенесена: {dates.slot_when(old_slot)} → {dates.slot_when(slot)}", _link("client_booking"))
    return booking


def coach_cancel(booking_id) -> Booking:
    """«Клиент не пришёл»: запись остаётся в окне зачёркнутой, ДЗ за этот день снова нужно."""
    with transaction.atomic():
        booking = _lock_booking(booking_id)
        if booking.status != ACTIVE:
            raise BookingError("Запись уже не активна")
        booking.status, booking.attended = Booking.Status.CANCELLED_BY_COACH, False
        booking.save(update_fields=["status", "attended"])
    notify(booking.client, Notification.Kind.CANCELLED_BY_COACH,
           f"Тренировка {dates.slot_when(booking.slot)} отменена — пришлите ДЗ за этот день", _link("client_homework"))
    return booking


def coach_restore(booking_id) -> Booking:
    """Вернуть отменённую инструктором тренировку, если место и день клиента свободны."""
    with transaction.atomic():
        booking = _lock_booking(booking_id)
        if booking.status != Booking.Status.CANCELLED_BY_COACH:
            raise BookingError("Вернуть можно только отменённую тренировку")
        slot = Slot.objects.select_for_update().get(pk=booking.slot_id)
        _check_place(slot, booking.client, exclude_pk=booking.pk)
        booking.status = ACTIVE
        try:
            with transaction.atomic():
                booking.save(update_fields=["status"])
        except IntegrityError:
            raise BookingError("Клиент уже записан в этот день")
    notify(booking.client, Notification.Kind.BOOKED, f"Инструктор записал вас на {dates.slot_when(booking.slot)}",
           _link("client_booking"))
    return booking


def coach_remove(booking_id) -> Booking:
    """Убрать с тренировки: строка исчезает из окна, ДЗ за этот день снова нужно."""
    with transaction.atomic():
        booking = _lock_booking(booking_id)
        if booking.status not in (ACTIVE, Booking.Status.CANCELLED_BY_COACH):
            raise BookingError("Запись уже не активна")
        booking.status, booking.attended = Booking.Status.REMOVED_BY_COACH, False
        booking.save(update_fields=["status", "attended"])
    notify(booking.client, Notification.Kind.REMOVED, f"Вас убрали с тренировки {dates.slot_when(booking.slot)}",
           _link("client_booking"))
    return booking


def toggle_attended(booking_id) -> Booking:
    """«Отметить приход» ⇄ «Пришёл ✓» (без уведомления)."""
    with transaction.atomic():
        booking = _lock_booking(booking_id)
        if booking.status != ACTIVE:
            raise BookingError("Запись не активна")
        booking.attended = not booking.attended
        booking.save(update_fields=["attended"])
    return booking


def bookable_clients(slot) -> list:
    """Активные клиенты типа окна, не записанные в этот день, — по фамилии."""
    busy = Booking.objects.filter(date=slot.date, status=ACTIVE).values("client_id")
    return list(User.objects.filter(role=User.Role.CLIENT, is_active=True, profile__lesson_type=slot.kind)
                .exclude(pk__in=busy).order_by("last_name", "first_name", "pk"))


# ---------- создание окон ----------

def _minutes(t: time) -> int:
    return t.hour * 60 + t.minute


def _time(m: int) -> time:
    return time(m // 60, m % 60)


def slice_interval(start: time, end: time, duration_min: int) -> list:
    """Интервал → [(начало, конец), …] по длительности; хвост короче длительности отбрасывается."""
    result, t = [], _minutes(start)
    if duration_min <= 0:
        return result
    while t + duration_min <= _minutes(end):
        result.append((_time(t), _time(t + duration_min)))
        t += duration_min
    return result


def preview_slots(days, start: time, end: time, duration_min: int, kind) -> list:
    """Окна для каждого дня: [{date, start, end, kind, exists}] — exists, если окно с этим началом уже есть."""
    days = sorted(set(d for d in days if d >= timeutil.today()))
    parts = slice_interval(start, end, duration_min)
    existing = set(Slot.objects.filter(date__in=days).values_list("date", "start_time"))
    return [{"date": d, "start": s, "end": e, "kind": kind, "exists": (d, s) in existing}
            for d in days for s, e in parts]


def create_slots(items, notify_clients: bool) -> int:
    """Создаёт окна (существующие и прошедшие дни пропускаются); уведомляет клиентов нужного типа. → число созданных."""
    today = timeutil.today()
    created_by_kind = defaultdict(set)
    count = 0
    with transaction.atomic():
        for item in items:
            if item.get("exists") or item["date"] < today:
                continue
            kind = item["kind"] if item["kind"] in LessonType.values else LessonType.INDIVIDUAL
            _, made = Slot.objects.get_or_create(
                date=item["date"], start_time=item["start"],
                defaults={"end_time": item["end"], "kind": kind, "capacity": capacity_for(kind)},
            )
            if made:
                count += 1
                created_by_kind[kind].add(item["date"])
    if notify_clients and count:
        clients = (User.objects.filter(role=User.Role.CLIENT, is_active=True,
                                       profile__lesson_type__in=list(created_by_kind),
                                       profile__notify_new_slots=True).select_related("profile"))
        for client in clients:
            days = created_by_kind[client.profile.lesson_type]
            notify(client, Notification.Kind.SLOTS_OPENED, f"Открыта запись на {dates.dates_list(days)}",
                   _link("client_booking"))
    return count


# ---------- шаблоны времени ----------

INTERVAL_ERROR = "Конец интервала должен быть позже начала"


def save_template(coach, start: time, end: time):
    """«Сохранить как шаблон»: тот же интервал второй раз не дублируется."""
    if end <= start:
        raise BookingError(INTERVAL_ERROR)
    template, _ = TimeTemplate.objects.get_or_create(coach=coach, start_time=start, end_time=end)
    return template


def delete_template(coach, template_id) -> None:
    TimeTemplate.objects.filter(coach=coach, pk=template_id).delete()
