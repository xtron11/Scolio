"""python manage.py seed_demo [--reset] — демо-данные для проверки всех экранов (инструктор, 6 клиентов, окна, ДЗ, уведомления)."""
import random
from types import SimpleNamespace
from datetime import time, timedelta

from django.db import transaction
from django.core.management.base import BaseCommand
from django.urls import reverse

from accounts.models import LessonType, User
from accounts.services import create_client, generate_password
from core import timeutil
from core.grammar import verb
from core.phone import format_phone
from homework.models import Homework
from bot.reminders import hw_reminder_text, morning_text
from homework.services import checked_text, duration_mss
from homework.storage import LocalStorage
from notifications.models import Notification
from schedule.dates import dates_span, day_month, hm, slot_when
from schedule.models import Booking, Slot, TimeTemplate
from schedule.services import capacity_for, moved_text

K = Notification.Kind

COACH = {"phone": "+77010000001", "first_name": "Маргарита", "last_name": "Яковлева"}
# (имя, фамилия, телефон, тип, дни недели тренировок (Пн=0), прилежание с ДЗ)
CLIENTS = [
    ("Айгерим", "Сапарова", "+77010000011", LessonType.INDIVIDUAL, {0, 3}, 1.0),
    ("Мадина", "Ержанова", "+77010000012", LessonType.INDIVIDUAL, {1, 4}, 0.8),
    ("Динара", "Касымова", "+77010000013", LessonType.INDIVIDUAL, {2, 5}, 0.6),
    ("Алина", "Бекова", "+77010000014", LessonType.GROUP, {0, 2}, 0.85),
    ("Асем", "Нурланова", "+77010000015", LessonType.GROUP, {1, 3}, 0.3),
    ("Томирис", "Оспанова", "+77010000016", LessonType.GROUP, {0, 4}, 0.5),
]
# окна каждого дня: 12:00–16:00; первые два — индивидуальные, вторые два — групповые
SLOT_STARTS = [(12, LessonType.INDIVIDUAL), (13, LessonType.INDIVIDUAL), (14, LessonType.GROUP), (15, LessonType.GROUP)]
HISTORY_DAYS, FUTURE_DAYS, JOINED_DAYS_AGO, PENDING_DAYS = 30, 14, 35, 2
NOTES = [
    "Хорошо держишь спину в планке. На [0:25] плечи чуть поднялись — следи, чтобы они были опущены.",
    "Отличная работа. На [1:10] таз уходит влево, держи его ровно. Дыхание ровное, так и продолжай.",
    "Упражнение на [0:40] выполнено правильно. Добавь ещё один подход, если не устаёшь.",
    "Молодец! Движение стало плавнее, особенно на [1:35]. Продолжай в том же темпе.",
    "На [0:55] отведи лопатки назад, спина должна оставаться прямой.",
]
STUB = b"scolio-demo-video"


def _label(user):
    return f"{format_phone(user.phone)} — {user.display_name}"


class Command(BaseCommand):
    help = "Наполняет базу демо-данными. Повторный запуск ничего не дублирует; --reset пересоздаёт демо-данные."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="удалить демо-данные и создать заново")

    def handle(self, *args, **opts):
        phones = [COACH["phone"]] + [c[2] for c in CLIENTS]
        existing = User.objects.filter(phone__in=phones)
        if existing.exists() and not opts["reset"]:
            self.stdout.write("Демо-данные уже есть — ничего не создано. Пересоздать: seed_demo --reset "
                              "(пароли печатаются только при создании).")
            return
        with transaction.atomic():
            if opts["reset"]:
                self._reset(existing)
            passwords = self._seed()
        self.stdout.write(self.style.SUCCESS("Демо-данные созданы. Логин — телефон, пароли сгенерированы сейчас "
                                             "(в коде не хранятся, запишите):"))
        for label, password in passwords:
            self.stdout.write(f"  {label}: {password}")

    # ---------- сброс ----------

    def _reset(self, users):
        storage = LocalStorage()
        for hw in Homework.objects.filter(client__in=users, storage="local"):
            storage.delete(hw.drive_file_id)
        users.delete()  # записи, ДЗ, уведомления, шаблоны уходят каскадом
        # только окна, созданные сидом (метка is_demo), и только без чужих записей
        Slot.objects.filter(is_demo=True, bookings__isnull=True).delete()

    # ---------- создание ----------

    def _seed(self):
        rng = random.Random(2026)
        today = timeutil.today()
        passwords = []

        coach_password = generate_password()
        coach = User.objects.create_user(COACH["phone"], coach_password, first_name=COACH["first_name"],
                                         last_name=COACH["last_name"], role=User.Role.COACH)
        passwords.append((f"инструктор {_label(coach)}", coach_password))
        TimeTemplate.objects.create(coach=coach, start_time=time(12), end_time=time(16))

        clients = []
        for first, last, phone, kind, weekdays, diligence in CLIENTS:
            password = generate_password()
            user = create_client(first, last, phone, kind, password)
            User.objects.filter(pk=user.pk).update(
                date_joined=timeutil.local_dt(today - timedelta(days=JOINED_DAYS_AGO), time(9)))
            user.refresh_from_db()
            passwords.append((f"клиент {_label(user)}", password))
            clients.append((user, kind, weekdays, diligence))

        slots = self._slots(today)
        load = {}  # id окна → число записей
        trainings = {}  # id клиента → даты тренировок
        for user, kind, weekdays, _ in clients:
            trainings[user.pk] = self._bookings(user, kind, weekdays, slots, load, today)
        self._homework(clients, trainings, today, rng)
        self._extras(coach, clients, slots, load, today)
        return passwords

    def _slots(self, today):
        slots = {}
        for offset in range(-HISTORY_DAYS, FUTURE_DAYS + 1):
            d = today + timedelta(days=offset)
            for hour, kind in SLOT_STARTS:
                slot, _ = Slot.objects.get_or_create(
                    date=d, start_time=time(hour),
                    defaults={"end_time": time(hour + 1), "kind": kind, "capacity": capacity_for(kind), "is_demo": True})
                slots[(d, hour)] = slot
        return slots

    def _book(self, client, kind, d, slots, load, status=Booking.Status.ACTIVE):
        for hour, _ in SLOT_STARTS:
            slot = slots[(d, hour)]
            if slot.kind != kind or load.get(slot.pk, 0) >= slot.capacity:
                continue
            active = status == Booking.Status.ACTIVE
            ended = timeutil.local_dt(d, slot.end_time) < timeutil.now_local()
            created = max(d - timedelta(days=3), client.date_joined.date())
            booking = Booking.objects.create(
                client=client, slot=slot, date=d, status=status, attended=active and ended,
                created_at=timeutil.local_dt(created, time(10)))
            if active:
                load[slot.pk] = load.get(slot.pk, 0) + 1
            return booking
        return None

    def _bookings(self, client, kind, weekdays, slots, load, today):
        days = set()
        for offset in range(-HISTORY_DAYS, FUTURE_DAYS + 1):
            d = today + timedelta(days=offset)
            if d.weekday() in weekdays and self._book(client, kind, d, slots, load):
                days.add(d)
        return days

    def _homework(self, clients, trainings, today, rng):
        storage_root = LocalStorage().root
        notifications = []
        for user, _, _, diligence in clients:
            joined = user.date_joined.date()
            for back in range(HISTORY_DAYS, -1, -1):
                d = today - timedelta(days=back)
                if d < joined or d in trainings[user.pk]:
                    continue
                if not (diligence == 1.0 and back <= 12) and rng.random() >= diligence:
                    continue
                if back == 0 and diligence < 1.0 and rng.random() < 0.5:
                    continue  # сегодня часть клиентов ещё не сдала
                pending = back < PENDING_DAYS
                rel = f"homework/{user.pk}/{d.isoformat()}-demo.mp4"
                path = storage_root / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(STUB)
                uploaded = timeutil.local_dt(d, time(19 + rng.randint(0, 2), rng.randint(0, 59)))
                hw = Homework.objects.create(
                    client=user, date=d, drive_file_id=rel, duration_sec=rng.randint(45, 110), storage="local",
                    status=Homework.Status.PENDING if pending else Homework.Status.CHECKED, uploaded_at=uploaded)
                if pending:
                    continue
                note = rng.choice(NOTES)
                checked_at = timeutil.local_dt(d + timedelta(days=1), time(10, rng.randint(0, 59)))
                Homework.objects.filter(pk=hw.pk).update(coach_note=note, checked_at=checked_at)
                hw.coach_note = note
                notifications.append(Notification(
                    user=user, kind=K.HW_CHECKED, text=checked_text(hw), link=f"/homework/#hw-{hw.pk}",
                    created_at=checked_at, read_at=checked_at + timedelta(hours=3) if back > 3 else None))
        Notification.objects.bulk_create(notifications)

    def _extras(self, coach, clients, slots, load, today):
        """Пропуск, отмены и уведомления остальных видов (у первой клиентки — все 8 видов)."""
        now = timeutil.now_local()
        first, second = clients[0][0], clients[1][0]
        missed = (Booking.objects.filter(client=second, status=Booking.Status.ACTIVE, attended=True, date__lt=today)
                  .order_by("-date").first())
        if missed:  # пропуск: записана, но не пришла
            Booking.objects.filter(pk=missed.pk).update(attended=False)
        cancelled_day = today - timedelta(days=4)
        for user, kind, _, _ in clients[1:3]:  # отмена клиентом в прошлом, на день без тренировки
            if not Booking.objects.filter(client=user, date=cancelled_day).exists():
                self._book(user, kind, cancelled_day, slots, load, Booking.Status.CANCELLED_BY_CLIENT)
                break
        coach_cancel_day = today + timedelta(days=5)
        if not Booking.objects.filter(client=first, date=coach_cancel_day).exists():
            self._book(first, clients[0][1], coach_cancel_day, slots, load, Booking.Status.CANCELLED_BY_COACH)

        def add(user, kind, text, link, ago, read):
            at = now - ago
            Notification.objects.create(user=user, kind=kind, text=text, link=link, created_at=at,
                                        read_at=at + timedelta(hours=1) if read else None)

        upcoming = Booking.objects.filter(client=first, status=Booking.Status.ACTIVE, date__gt=today
                                          ).select_related("slot").first()
        when = slot_when(upcoming.slot) if upcoming else "ближайшие дни"
        # Тексты — те же, что пишет настоящий код (schedule.services, bot.reminders), по доске AB-notifications.
        add(first, K.SLOTS_OPENED, f"Открыта запись на {dates_span([today + timedelta(days=3)])}.",
            reverse("client_booking"), timedelta(days=6), True)
        add(first, K.BOOKED, f"Инструктор записал вас на {when}", reverse("client_bookings"),
            timedelta(days=5), True)
        if upcoming:
            earlier = SimpleNamespace(date=upcoming.slot.date,
                                      start_time=time(max(upcoming.slot.start_time.hour - 2, 8), 0))
            moved = moved_text(earlier, upcoming.slot)
        else:
            moved = "Тренировка перенесена."
        add(first, K.MOVED, moved, reverse("client_bookings"), timedelta(days=3), True)
        add(first, K.CANCELLED_BY_COACH, f"Тренировка {when} отменена — пришлите ДЗ за этот день",
            reverse("client_homework"), timedelta(days=2), False)
        add(first, K.REMOVED, f"Вас убрали с тренировки {when}", reverse("client_bookings"),
            timedelta(days=1, hours=3), False)
        add(first, K.LESSON_REMINDER,
            f"Завтра тренировка в {hm(upcoming.slot.start_time)}" if upcoming else "Завтра тренировка",
            reverse("client_bookings"), timedelta(hours=20), False)
        add(first, K.HW_REMINDER, hw_reminder_text(first), reverse("client_homework"),
            timedelta(minutes=40), False)
        self._coach_feed(coach, clients, now, today)
        for user, *_ in clients[1:]:
            add(user, K.SLOTS_OPENED, f"Открыта запись на {dates_span([today + timedelta(days=2)])}.",
                reverse("client_booking"), timedelta(days=2), True)
            add(user, K.HW_REMINDER, hw_reminder_text(user), reverse("client_homework"), timedelta(hours=2), False)

    def _coach_feed(self, coach, clients, now, today):
        """Лента инструктора: события клиентов, её действия («Мои действия»), утренняя сводка."""
        users = [c[0] for c in clients]
        names = [u.display_name for u in users]

        def add(kind, actor, text, link, ago, read):
            at = now - ago
            Notification.objects.create(user=coach, kind=kind, actor=actor, text=text, link=link, created_at=at,
                                        read_at=at + timedelta(minutes=30) if read else None)

        def hw_text(user):  # как homework.services.submit_homework → notify_coach
            mine = Homework.objects.filter(client=user).order_by("-date")
            hw = mine.filter(status=Homework.Status.PENDING).first() or mine.first()
            return (f"{verb(user, 'загрузил', 'загрузила')} ДЗ за {day_month(hw.date)} "
                    f"({duration_mss(hw.duration_sec)})",
                    f"{reverse('coach_review')}?hw={hw.pk}")

        def day_link(d):
            return f"{reverse('coach_today')}?day={d.isoformat()}"

        add(K.MORNING_SUMMARY, "", morning_text(today), f"{reverse('coach_today')}?day={today.isoformat()}",
            timedelta(hours=1), False)
        booked = (Booking.objects.filter(client=users[3], status=Booking.Status.ACTIVE, date__gte=today)
                  .select_related("slot").order_by("date").first())
        cancelled = (Booking.objects.filter(client=users[4]).select_related("slot").order_by("-date").first())

        add(K.HW_UPLOADED, names[1], *hw_text(users[1]), timedelta(minutes=50), False)
        if booked:  # как schedule.services.book
            add(K.CLIENT_BOOKED, names[3], f"{verb(users[3], 'записался', 'записалась')} на "
                f"{slot_when(booked.slot)}–{hm(booked.slot.end_time)}", day_link(booked.date), timedelta(hours=3), False)
        if cancelled:  # как schedule.services.client_cancel
            add(K.CLIENT_CANCELLED, names[4], f"{verb(users[4], 'отменил', 'отменила')} запись на "
                f"{slot_when(cancelled.slot)}", day_link(cancelled.date), timedelta(hours=6), True)
        add(K.HW_UPLOADED, names[0], *hw_text(users[0]), timedelta(days=1, hours=2), True)
        add(K.COACH_ACTION, "Вы", f"проверили ДЗ клиента {names[0]} и оставили заметку", "",
            timedelta(days=1), True)
        coach_booked = (Booking.objects.filter(client=users[2], status=Booking.Status.ACTIVE, date__gte=today)
                        .select_related("slot").order_by("date").first())
        if coach_booked:  # как accounts.views.client_book → log_action
            add(K.COACH_ACTION, "Вы", f"записали клиента {names[2]} на {slot_when(coach_booked.slot)}",
                day_link(coach_booked.date), timedelta(days=2), True)
