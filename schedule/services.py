"""Вся бизнес-логика записи. Вьюхи ничего не проверяют сами — только вызывают эти функции."""
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from typing import NamedTuple

from django.db import IntegrityError, transaction
from django.db.models import Count, Max, Prefetch, Q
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
DURATION_MIN, DURATION_MAX = 15, 240
DURATIONS = (45, 60, 90)  # пресеты; «Своя» — любое целое DURATION_MIN..DURATION_MAX
TAKEN_MESSAGE = "Это время только что заняли — выберите другое"
PAST_MESSAGE = "Это время уже прошло — выберите другое"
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


def slot_started(slot, now: datetime | None = None) -> bool:
    """Окно уже началось (начало <= сейчас по Алматы)."""
    return timeutil.local_dt(slot.date, slot.start_time) <= (now or timeutil.now_local())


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
    if slot_started(slot, now):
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


BOOKING_WEEKS_AHEAD = 4  # горизонт записи клиентки: неделя Пн–Вс с сегодняшним днём и три следующие


def booking_horizon_end() -> date:
    """Последний день, на который клиентка может записаться (воскресенье 4-й недели)."""
    today = timeutil.today()
    return today - timedelta(days=today.weekday()) + timedelta(days=7 * BOOKING_WEEKS_AHEAD - 1)


def nearest_free_day(client, after: date) -> date | None:
    """Ближайший день после `after` со свободным окном типа клиента в горизонте записи; нет — None."""
    start, end = after + timedelta(days=1), booking_horizon_end()
    if start > end:
        return None
    by_day = client_slots(client, start, end)
    for d in sorted(by_day):
        if any(state == "free" for _, state in by_day[d]):
            return d
    return None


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
        if slot_started(slot, timeutil.now_local()):
            raise BookingError(PAST_MESSAGE)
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


def cancel_deadline_for(d: date) -> datetime:
    """Срок отмены тренировки в день d: 23:59 накануне (Алматы)."""
    return timeutil.local_dt(d - timedelta(days=1), time(23, 59))


def cancel_deadline(booking) -> datetime:
    """23:59 дня накануне тренировки (Алматы)."""
    return cancel_deadline_for(booking.date)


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


def past_bookings(client, limit: int = 30) -> list:
    """Записи клиентки, которые уже прошли: дата раньше сегодня, плюс сегодняшние с начавшимся окном.
    Любой статус; новые сверху."""
    today = timeutil.today()
    now = timeutil.now_local()
    rows = (Booking.objects.filter(client=client, date__lte=today).select_related("slot")
            .order_by("-date", "-slot__start_time"))
    result = []
    for b in rows:
        if b.date == today and not slot_started(b.slot, now):
            continue
        result.append(b)
        if len(result) >= limit:
            break
    return result


def booking_outcome(booking) -> str:
    """Исход прошедшей записи: attended | cancelled_by_client | cancelled_by_coach | no_show."""
    status = booking.status
    if status == Booking.Status.CANCELLED_BY_CLIENT:
        return "cancelled_by_client"
    if status in (Booking.Status.CANCELLED_BY_COACH, Booking.Status.REMOVED_BY_COACH):
        return "cancelled_by_coach"
    if status == Booking.Status.NO_SHOW:
        return "no_show"
    return "attended"


_NO_HW_NEEDED = Q(status=ACTIVE) | Q(status=Booking.Status.CANCELLED_BY_COACH, hw_waived=True)


def homework_required(client, d: date) -> bool:
    """ДЗ нужно, если день не раньше создания аккаунта, в этот день нет активной записи и инструктор не отменил
    тренировку этого дня со снятой галочкой «пришлёт домашку» (hw_waived)."""
    if d < timezone.localtime(client.date_joined).date():
        return False
    return not Booking.objects.filter(_NO_HW_NEEDED, client=client, date=d).exists()


def homework_required_ids(clients, d: date) -> set:
    """То же, что homework_required, для списка клиентов — одним запросом броней на дату."""
    clients = [c for c in clients if d >= timezone.localtime(c.date_joined).date()]
    if not clients:
        return set()
    free = set(Booking.objects.filter(_NO_HW_NEEDED, date=d, client_id__in=[c.pk for c in clients])
               .values_list("client_id", flat=True))
    return {c.pk for c in clients if c.pk not in free}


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
        if slot_started(slot):
            raise BookingError(PAST_MESSAGE)
        if slot.kind != client_kind(client):
            raise BookingError("У клиента другой тип занятий")
        _check_place(slot, client)
        booking = _create_booking(client, slot)
    notify(client, Notification.Kind.BOOKED, f"Инструктор записал вас на {dates.slot_when(slot)}",
           _link("client_bookings"))
    return booking


def move_targets(booking, d: date) -> list:
    """Окна того же типа со свободным местом на дату d (кроме текущего); на другой день — если клиент там не записан."""
    return move_targets_many([booking], d)[booking.pk]


def move_targets_many(bookings, d: date) -> dict:
    """move_targets для нескольких записей разом: {booking.pk: [Slot]} — два запроса на всех. Начавшиеся окна не предлагаются."""
    bookings = list(bookings)
    result = {b.pk: [] for b in bookings}
    if d < timeutil.today() or not bookings:
        return result
    busy = defaultdict(set)  # клиент → его активные записи на дату d
    for cid, pk in (Booking.objects.filter(date=d, status=ACTIVE, client_id__in={b.client_id for b in bookings})
                    .values_list("client_id", "pk")):
        busy[cid].add(pk)
    now = timeutil.now_local()
    free = [s for s in Slot.objects.filter(date=d).annotate(active=Count("bookings", filter=Q(bookings__status=ACTIVE)))
            if s.active < s.capacity and not slot_started(s, now)]
    for b in bookings:
        if busy[b.client_id] - {b.pk}:
            continue
        result[b.pk] = [s for s in free if s.kind == b.slot.kind and s.pk != b.slot_id]
    return result


MOVE_DAYS_AHEAD = 60  # как далеко ищем дни для «Другой день…»


def move_days(booking, limit: int = 6) -> list:
    """Сетка «Другой день…» (C1-move): ближайшие со следующего дня `limit` дней, на которые вообще созданы окна.
    → [{"date", "slots_count"}], slots_count — окна, куда можно перенести эту запись (те же, что даёт
    move_targets); 0 — день неактивен (окна есть, но не того типа, заняты или клиент уже записан)."""
    today = timeutil.today()
    start, end = today + timedelta(days=1), today + timedelta(days=MOVE_DAYS_AHEAD)
    busy = set(Booking.objects.filter(client_id=booking.client_id, status=ACTIVE, date__range=(start, end))
               .exclude(pk=booking.pk).values_list("date", flat=True))
    count = defaultdict(int)
    for s in (Slot.objects.filter(date__range=(start, end))
              .annotate(active=Count("bookings", filter=Q(bookings__status=ACTIVE)))):
        count[s.date] += 0
        if s.kind == booking.slot.kind and s.pk != booking.slot_id and s.active < s.capacity and s.date not in busy:
            count[s.date] += 1
    return [{"date": d, "slots_count": count[d]} for d in sorted(count)[:limit]]


def moved_text(old_slot, new_slot) -> str:
    """Текст «Тренировка перенесена» для клиента: «Пятница, 13 ноября: теперь в 15:00 вместо 13:00.»;
    на другой день — «Теперь пятница, 13 ноября, в 15:00 вместо четверг, 12 ноября, 13:00.»"""
    new_time, old_time = dates.hm(new_slot.start_time), dates.hm(old_slot.start_time)
    if new_slot.date == old_slot.date:
        return f"{dates.day_full(new_slot.date)}: теперь в {new_time} вместо {old_time}."
    return (f"Теперь {dates.day_full(new_slot.date).lower()}, в {new_time} "
            f"вместо {dates.day_full(old_slot.date).lower()}, {old_time}.")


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
        if slot_started(slot):
            raise BookingError(PAST_MESSAGE)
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
    notify(booking.client, Notification.Kind.MOVED, moved_text(old_slot, slot), _link("client_bookings"))
    return booking


def coach_cancel(booking_id, hw_required: bool = True) -> Booking:
    """Отмена инструктором: запись остаётся в окне зачёркнутой. hw_required — галочка «<Имя> пришлёт домашку за
    этот день»: True — ДЗ за день снова нужно; False — hw_waived, ДЗ не нужно, уведомление без «пришлите ДЗ»."""
    with transaction.atomic():
        booking = _lock_booking(booking_id)
        if booking.status != ACTIVE:
            raise BookingError("Запись уже не активна")
        booking.status, booking.attended = Booking.Status.CANCELLED_BY_COACH, False
        booking.hw_waived = not hw_required
        booking.save(update_fields=["status", "attended", "hw_waived"])
    when = dates.slot_when(booking.slot)
    if hw_required:
        notify(booking.client, Notification.Kind.CANCELLED_BY_COACH,
               f"Тренировка {when} отменена — пришлите ДЗ за этот день", _link("client_homework"))
    else:
        notify(booking.client, Notification.Kind.CANCELLED_BY_COACH,
               f"Инструктор отменил тренировку {when}. Домашку за этот день присылать не нужно.",
               _link("client_bookings"))
    return booking


RESTORABLE = (Booking.Status.CANCELLED_BY_COACH, Booking.Status.NO_SHOW)


def coach_restore(booking_id) -> Booking:
    """Вернуть отменённую инструктором тренировку или снять «Не пришёл», если место и день клиента свободны."""
    with transaction.atomic():
        booking = _lock_booking(booking_id)
        if booking.status not in RESTORABLE:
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
           _link("client_bookings"))
    return booking


def coach_remove(booking_id) -> Booking:
    """Убрать с тренировки: строка исчезает из окна, ДЗ за этот день снова нужно."""
    with transaction.atomic():
        booking = _lock_booking(booking_id)
        if booking.status not in (ACTIVE, *RESTORABLE):
            raise BookingError("Запись уже не активна")
        booking.status, booking.attended = Booking.Status.REMOVED_BY_COACH, False
        booking.save(update_fields=["status", "attended"])
    notify(booking.client, Notification.Kind.REMOVED, f"Вас убрали с тренировки {dates.slot_when(booking.slot)}",
           _link("client_bookings"))
    return booking


ATTEND_ONLY_TODAY = "Отметить приход можно только в день тренировки"


def toggle_attended(booking_id) -> Booking:
    """«Пришла?» ⇄ «✓ Пришла» (без уведомления); только у записи на сегодня — начавшееся окно или нет."""
    with transaction.atomic():
        booking = _lock_booking(booking_id)
        if booking.status != ACTIVE:
            raise BookingError("Запись не активна")
        if booking.date != timeutil.today():
            raise BookingError(ATTEND_ONLY_TODAY)
        booking.attended = not booking.attended
        booking.save(update_fields=["attended"])
    return booking


def mark_all_attended(slot_id) -> int:
    """«Отметить всех — пришли»: всем активным записям окна attended=True; только сегодня. → число активных записей."""
    with transaction.atomic():
        slot = Slot.objects.select_for_update().filter(pk=slot_id).first()
        if slot is None:
            raise BookingError("Окно не найдено")
        if slot.date != timeutil.today():
            raise BookingError(ATTEND_ONLY_TODAY)
        active = slot.bookings.filter(status=ACTIVE)
        count = active.count()
        active.update(attended=True)
    return count


def mark_no_show(booking_id) -> Booking:
    """«Не пришёл»: только активная запись на начавшееся окно. Клиенту — уведомление, ДЗ за день снова нужно."""
    with transaction.atomic():
        booking = _lock_booking(booking_id)
        if booking.status != ACTIVE:
            raise BookingError("Запись не активна")
        if not slot_started(booking.slot):
            raise BookingError("Тренировка ещё не началась")
        booking.status, booking.attended = Booking.Status.NO_SHOW, False
        booking.save(update_fields=["status", "attended"])
    notify(booking.client, Notification.Kind.NO_SHOW,
           f"Вы не пришли на тренировку {dates.slot_when(booking.slot)} — пришлите ДЗ за этот день",
           _link("client_homework"))
    return booking


def attendance(booking, now: datetime | None = None) -> str:
    """Для отображения: «auto» — активна и окно началось; «marked» — ранняя ручная отметка;
    «waiting» — активна до начала; «no_show»; «cancelled» — остальные статусы."""
    if booking.status == Booking.Status.NO_SHOW:
        return "no_show"
    if booking.status != ACTIVE:
        return "cancelled"
    if slot_started(booking.slot, now):
        return "auto"
    return "marked" if booking.attended else "waiting"


def bookable_clients(slot) -> list:
    """Активные клиенты типа окна, не записанные в этот день, — по фамилии."""
    busy = Booking.objects.filter(date=slot.date, status=ACTIVE).values("client_id")
    return list(User.objects.filter(role=User.Role.CLIENT, is_active=True, profile__lesson_type=slot.kind)
                .exclude(pk__in=busy).order_by("last_name", "first_name", "pk"))


def bookable_slots_for(client, d: date) -> list:
    """Окна типа клиента на день d, куда его можно записать: не началось, есть место, в этот день у него нет
    другой записи. У окна — атрибут free_places. Пользуются C1-move (T04) и K-book (T05)."""
    if d < timeutil.today() or _day_conflict(client, d) is not None:
        return []
    now = timeutil.now_local()
    result = []
    for s in (Slot.objects.filter(date=d, kind=client_kind(client))
              .annotate(active=Count("bookings", filter=Q(bookings__status=ACTIVE)))):
        if s.active < s.capacity and not slot_started(s, now):
            s.free_places = s.capacity - s.active
            result.append(s)
    return result


MISSED_LABEL_MIN = 2   # «N дня без ДЗ» — от скольких подряд пропущенных дней
MISSED_LOOKBACK = 30


def candidate_labels(clients, today: date) -> dict:
    """{client.pk: подпись} для списка «+ Записать» (C1-assign): «записан на ср, 11 ноября» (ближайшая запись) →
    «3 дня без ДЗ» (пропущено подряд до вчера) → «последняя тренировка — пт, 6 ноября» → «ещё не занимался»."""
    from stats import services as stats_services  # stats импортирует schedule.services

    clients = list(clients)
    ids = [c.pk for c in clients]
    upcoming: dict = {}
    for cid, d in (Booking.objects.filter(client_id__in=ids, status=ACTIVE, date__gte=today)
                   .order_by("date").values_list("client_id", "date")):
        upcoming.setdefault(cid, d)
    last = dict(Booking.objects.filter(client_id__in=ids, status=ACTIVE, date__lt=today).values("client_id")
                .annotate(last=Max("date")).values_list("client_id", "last"))
    days = stats_services._load(clients)
    labels = {}
    for c in clients:
        if c.pk in upcoming:
            labels[c.pk] = f"записан на {dates.day_when(upcoming[c.pk])}"
            continue
        missed, d = 0, today - timedelta(days=1)
        while missed < MISSED_LOOKBACK and days[c.pk].status(d) == stats_services.MISSED:
            missed += 1
            d -= timedelta(days=1)
        if missed >= MISSED_LABEL_MIN:
            labels[c.pk] = f"{missed} {dates.plural(missed, 'день', 'дня', 'дней')} без ДЗ"
        elif c.pk in last:
            labels[c.pk] = f"последняя тренировка — {dates.day_when(last[c.pk])}"
        else:
            labels[c.pk] = verb(c, "ещё не занимался", "ещё не занималась")
    return labels


def candidate_label(client, today: date) -> str:
    return candidate_labels([client], today)[client.pk]


# ---------- расписание инструктора по дням ----------

SHOWN_STATUSES = (ACTIVE, Booking.Status.CANCELLED_BY_COACH, Booking.Status.NO_SHOW)


def schedule_days(today: date) -> list:
    """Полоса «Дни, на которые созданы записи»: сегодня (всегда) и каждый будущий день с окнами.
    → [{"date", "label", "people"}], people — число активных записей."""
    people = defaultdict(int)
    for d, n in (Slot.objects.filter(date__gte=today).values("date")
                 .annotate(people=Count("bookings", filter=Q(bookings__status=ACTIVE)))
                 .values_list("date", "people")):
        people[d] += n
    days = sorted(set(people) | {today})
    return [{"date": d, "label": "Сегодня" if d == today else f"{dates.WEEKDAYS_SHORT[d.weekday()]} {d.day}",
             "people": people[d]} for d in days]


def week_days(monday: date, detail: bool = False) -> list:
    """Неделя Пн–Вс с monday: [{"date", "label" («Пн»), "people" — активных записей, "has_slots"}].
    detail=True («Все записи», W-all) добавляет "slots" — окна дня по времени: {"slot", "start", "group",
    "people" (активные клиенты), "no_show" (клиенты «Не пришёл»), "active_count", "free" (свободных мест),
    "ended" (окно закончилось)}."""
    days = [monday + timedelta(days=i) for i in range(7)]
    people, with_slots = defaultdict(int), set()
    for d, n in (Slot.objects.filter(date__range=(days[0], days[-1])).values("date")
                 .annotate(people=Count("bookings", filter=Q(bookings__status=ACTIVE)))
                 .values_list("date", "people")):
        people[d] += n
        with_slots.add(d)
    result = [{"date": d, "label": dates.WEEKDAYS_SHORT[d.weekday()], "people": people[d], "has_slots": d in with_slots}
              for d in days]
    if detail:
        now = timeutil.now_local()
        shown = (Booking.objects.filter(status__in=(ACTIVE, Booking.Status.NO_SHOW))
                 .select_related("client").order_by("created_at", "pk"))
        by_day = defaultdict(list)
        for s in (Slot.objects.filter(date__range=(days[0], days[-1]))
                  .prefetch_related(Prefetch("bookings", queryset=shown, to_attr="shown")).order_by("start_time")):
            active = [b.client for b in s.shown if b.status == ACTIVE]
            by_day[s.date].append({
                "slot": s, "start": dates.hm(s.start_time), "group": s.kind == LessonType.GROUP,
                "people": active, "no_show": [b.client for b in s.shown if b.status == Booking.Status.NO_SHOW],
                "active_count": len(active), "free": s.capacity - len(active),
                "ended": timeutil.local_dt(s.date, s.end_time) <= now,
            })
        for item in result:
            item["slots"] = by_day[item["date"]]
    return result


def day_rows(d: date, now: datetime) -> list:
    """Окна дня для расписания инструктора: люди (активные, отменённые инструктором, «Не пришёл») с attendance,
    заполненность, кандидаты «+ Записать клиента» (только у не начавшихся окон), цели переноса."""
    people_qs = (Booking.objects.filter(status__in=SHOWN_STATUSES)
                 .select_related("client", "client__profile").order_by("created_at", "pk"))
    slots = list(Slot.objects.filter(date=d).prefetch_related(
        Prefetch("bookings", queryset=people_qs, to_attr="shown")).order_by("start_time"))
    all_targets = move_targets_many([b for s in slots for b in s.shown if b.status == ACTIVE], d)
    is_today = d == now.date()
    rows = []
    for slot in slots:
        started = slot_started(slot, now)
        active = sum(1 for b in slot.shown if b.status == ACTIVE)
        group = slot.kind == LessonType.GROUP
        people = []
        for booking in slot.shown:
            booking.slot = slot
            state = attendance(booking, now)
            is_active = booking.status == ACTIVE
            targets = all_targets.get(booking.pk, []) if is_active else []
            people.append({
                "booking": booking, "client": booking.client, "attendance": state,
                "active": is_active, "cancelled": state == "cancelled", "no_show": state == "no_show",
                "can_attend": is_today and is_active,  # «Пришла?» — ручная отметка, только сегодня
                "can_no_show": state == "auto",
                "targets": [{"slot": t, "label": dates.time_range(t.start_time, t.end_time)} for t in targets],
            })
        can_add = slot.capacity - active > 0 and not started
        kind_word = "групповыми" if group else "индивидуальными"
        day_word = "сегодня" if is_today else "в этот день"
        ended = timeutil.local_dt(slot.date, slot.end_time) <= now
        rows.append({
            "slot": slot, "start": dates.hm(slot.start_time), "end": dates.hm(slot.end_time),
            "started": started, "ended": ended, "now": started and not ended, "group": group,
            "kind_short": "группа" if group else "индивид.", "active_count": active,
            "tag": f"Группа · {active} из {slot.capacity}" if group else "Индивидуальная",
            "people": people, "empty": not people, "can_add": can_add,
            "candidates": bookable_clients(slot) if can_add else [],
            "add_hint": f"Клиенты с {kind_word} занятиями, не записанные {day_word}:",
        })
    return rows


# ---------- создание окон ----------

class Window(NamedTuple):
    """Новое окно: начало, конец, тип занятий."""
    start: time
    end: time
    kind: str


END_BEFORE_START = "Конец должен быть позже начала"
TOO_SHORT = f"Окно короче {DURATION_MIN} минут"
PAST_WINDOW = "Это время уже прошло"


def _minutes(t: time) -> int:
    return t.hour * 60 + t.minute


def _time(m: int) -> time:
    return time(m // 60, m % 60)


def parse_duration(value) -> int:
    """Длительность занятия в минутах: целое DURATION_MIN..DURATION_MAX, иначе ValueError."""
    minutes = int(str(value).strip())
    if not DURATION_MIN <= minutes <= DURATION_MAX:
        raise ValueError(f"Длительность — от {DURATION_MIN} до {DURATION_MAX} минут")
    return minutes


def build_windows(start: time, end: time, duration_min: int, kind) -> list:
    """Нарезка шаблона на окна подряд по длительности; хвост короче длительности отбрасывается."""
    result, t = [], _minutes(start)
    if duration_min <= 0:
        return result
    while t + duration_min <= _minutes(end):
        result.append(Window(_time(t), _time(t + duration_min), kind))
        t += duration_min
    return result


def _overlap(a_start, a_end, b_start, b_end) -> bool:
    """Полуоткрытые интервалы: 12:00–13:00 и 13:00–14:00 не пересекаются."""
    return a_start < b_end and b_start < a_end


def window_conflicts(day: date, windows) -> dict:
    """Ошибки новых окон дня: {индекс окна: текст} — неверный интервал, начало сегодня уже наступило
    или пересечение с другим новым окном или с уже созданным окном этого дня."""
    result = {}
    now = timeutil.now_local()
    for i, w in enumerate(windows):
        if w.end <= w.start:
            result[i] = END_BEFORE_START
        elif _minutes(w.end) - _minutes(w.start) < DURATION_MIN:
            result[i] = TOO_SHORT
        elif day < now.date() or (day == now.date() and w.start <= now.time()):
            result[i] = PAST_WINDOW
    valid = [i for i in range(len(windows)) if i not in result]
    existing = list(Slot.objects.filter(date=day).order_by("start_time"))
    for i in valid:
        w = windows[i]
        other = next((windows[j] for j in valid
                      if j != i and _overlap(w.start, w.end, windows[j].start, windows[j].end)), None)
        if other is not None:
            result[i] = f"Пересекается с {dates.time_range(other.start, other.end)}"
            continue
        slot = next((s for s in existing if _overlap(w.start, w.end, s.start_time, s.end_time)), None)
        if slot is not None:
            result[i] = f"Пересекается с {dates.time_range(slot.start_time, slot.end_time)}"
    return result


def free_windows(days, windows) -> list:
    """Окна набора, не пересекающиеся с уже созданными окнами ни одного из дней (для нарезки по шаблону)."""
    existing = [(s.start_time, s.end_time) for s in Slot.objects.filter(date__in=list(days))]
    return [w for w in windows if not any(_overlap(w.start, w.end, a, b) for a, b in existing)]


def new_slots_audience(kinds):
    """Кому уходит «Открыта запись на …»: активные клиенты этих типов с notify_new_slots (QuerySet)."""
    return User.objects.filter(role=User.Role.CLIENT, is_active=True, profile__lesson_type__in=list(kinds),
                               profile__notify_new_slots=True)


def create_windows(days, windows, notify_clients: bool) -> int:
    """Создаёт набор окон на каждый день (прошедшие дни пропускаются). Любое пересечение — BookingError,
    ничего не создаётся. Клиентам нужного типа с notify_new_slots — уведомление. → число созданных."""
    today = timeutil.today()
    days = sorted(set(d for d in days if d >= today))
    windows = list(windows)
    created_by_kind = defaultdict(set)
    count = 0
    with transaction.atomic():
        for d in days:
            conflicts = window_conflicts(d, windows)
            if conflicts:
                first = min(conflicts)
                w = windows[first]
                raise BookingError(f"{dates.day_short(d)}, {dates.time_range(w.start, w.end)}: {conflicts[first]}")
        for d in days:
            for w in windows:
                kind = w.kind if w.kind in LessonType.values else LessonType.INDIVIDUAL
                try:
                    with transaction.atomic():
                        Slot.objects.create(date=d, start_time=w.start, end_time=w.end, kind=kind,
                                            capacity=capacity_for(kind))
                except IntegrityError:
                    raise BookingError(f"{dates.day_short(d)}: окно на {dates.hm(w.start)} уже есть")
                count += 1
                created_by_kind[kind].add(d)
    if notify_clients and count:
        for client in new_slots_audience(created_by_kind).select_related("profile"):
            opened = created_by_kind[client.profile.lesson_type]
            notify(client, Notification.Kind.SLOTS_OPENED, f"Открыта запись на {dates.dates_span(opened)}.",
                   _link("client_booking"))
    return count


def existing_slots(days) -> dict:
    """Уже созданные окна выбранных дней: {date: [{"slot", "people": [User], "started"}]}; дни без окон не входят."""
    now = timeutil.now_local()
    active = Booking.objects.filter(status=ACTIVE).select_related("client").order_by("created_at", "pk")
    slots = (Slot.objects.filter(date__in=list(days)).order_by("date", "start_time")
             .prefetch_related(Prefetch("bookings", queryset=active, to_attr="active_list")))
    result = defaultdict(list)
    for s in slots:
        result[s.date].append({"slot": s, "people": [b.client for b in s.active_list],
                               "started": slot_started(s, now)})
    return dict(result)


def delete_slot(slot_id) -> list:
    """Удалить не начавшееся окно. Активным клиентам — уведомление об отмене (пришлите ДЗ); записи удаляются
    вместе с окном. → уведомлённые клиенты."""
    with transaction.atomic():
        slot = Slot.objects.select_for_update().filter(pk=slot_id).first()
        if slot is None:
            raise BookingError("Окно не найдено")
        if slot_started(slot):
            raise BookingError("Окно уже началось — удалить нельзя")
        people = [b.client for b in slot.bookings.filter(status=ACTIVE).select_related("client")
                  .order_by("created_at", "pk")]
        when = dates.slot_when(slot)
        slot.delete()
    for client in people:
        notify(client, Notification.Kind.CANCELLED_BY_COACH,
               f"Тренировка {when} отменена — пришлите ДЗ за этот день", _link("client_homework"))
    return people


# ---------- шаблоны времени ----------

INTERVAL_ERROR = "Конец интервала должен быть позже начала"
NO_WINDOWS = "Добавьте хотя бы одно окно"


def window_dicts(windows) -> list:
    """Набор окон → формат TimeTemplate.windows: [{"start": "ЧЧ:ММ", "end": "ЧЧ:ММ", "kind"}] по началу."""
    return [{"start": dates.hm(w.start), "end": dates.hm(w.end),
             "kind": w.kind if w.kind in LessonType.values else LessonType.INDIVIDUAL}
            for w in sorted(windows, key=lambda w: (w.start, w.end))]


def template_windows(template) -> list:
    """Окна шаблона как list[Window] (по началу)."""
    return [Window(time.fromisoformat(w["start"]), time.fromisoformat(w["end"]),
                   w.get("kind") if w.get("kind") in LessonType.values else LessonType.INDIVIDUAL)
            for w in sorted(template.windows, key=lambda w: w["start"])]


def save_template(coach, windows) -> TimeTemplate:
    """«Сохранить как шаблон»: набор окон с типами становится шаблоном «· своё».
    Тот же набор второй раз не дублируется. Пустой набор или окно с концом не позже начала — BookingError."""
    windows = list(windows)
    if not windows:
        raise BookingError(NO_WINDOWS)
    if any(w.end <= w.start for w in windows):
        raise BookingError(END_BEFORE_START)
    data = window_dicts(windows)
    for template in TimeTemplate.objects.filter(coach=coach):
        if window_dicts(template_windows(template)) == data:
            return template
    return TimeTemplate.objects.create(coach=coach, windows=data, own=True)


def delete_template(coach, template_id) -> None:
    TimeTemplate.objects.filter(coach=coach, pk=template_id).delete()
