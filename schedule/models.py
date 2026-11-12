from datetime import time

from django.conf import settings
from django.db import models

from accounts.models import LessonType
from core import timeutil


HOUR_WINDOW = 60  # старый шаблон-интервал режется на окна по часу (миграция 0005 и создание по интервалу)


def interval_windows(start, end) -> list:
    """Интервал → набор окон по 60 мин, индивидуальные; хвост короче часа отбрасывается,
    интервал короче часа — одно окно целиком. Формат элемента TimeTemplate.windows."""
    a, b = start.hour * 60 + start.minute, end.hour * 60 + end.minute
    hm = lambda m: f"{m // 60:02d}:{m % 60:02d}"  # noqa: E731
    result = []
    while a + HOUR_WINDOW <= b:
        result.append({"start": hm(a), "end": hm(a + HOUR_WINDOW), "kind": LessonType.INDIVIDUAL.value})
        a += HOUR_WINDOW
    if not result and b > a:
        result.append({"start": hm(a), "end": hm(b), "kind": LessonType.INDIVIDUAL.value})
    return result


class TimeTemplate(models.Model):
    """Шаблон «Время» — набор окон с типами. windows: [{"start": "ЧЧ:ММ", "end": "ЧЧ:ММ", "kind": LessonType}]
    по возрастанию начала; start_time/end_time — охват набора (подпись «12:00–16:00», порядок чипов)."""
    coach = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="time_templates")
    start_time = models.TimeField()
    end_time = models.TimeField()
    windows = models.JSONField(default=list)
    own = models.BooleanField(default=False)  # сохранён инструктором из «Создать запись» — подпись « · своё»

    class Meta:
        ordering = ["start_time", "end_time", "pk"]

    def save(self, *args, **kwargs):
        if self.windows:
            self.windows = sorted(self.windows, key=lambda w: w["start"])
            self.start_time = time.fromisoformat(self.windows[0]["start"])
            self.end_time = time.fromisoformat(max(w["end"] for w in self.windows))
        elif self.start_time is not None and self.end_time is not None:  # создан интервалом (seed_demo)
            self.windows = interval_windows(self.start_time, self.end_time)
        super().save(*args, **kwargs)

    @property
    def label(self) -> str:
        return str(self) + (" · своё" if self.own else "")

    def __str__(self):
        return f"{self.start_time:%H:%M}–{self.end_time:%H:%M}"


class Slot(models.Model):
    date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()
    kind = models.CharField(max_length=10, choices=LessonType.choices, default=LessonType.INDIVIDUAL)
    capacity = models.PositiveSmallIntegerField(default=1)
    is_demo = models.BooleanField(default=False, editable=False)  # создано seed_demo — его удаляет --reset

    class Meta:
        ordering = ["date", "start_time"]
        constraints = [
            models.UniqueConstraint(fields=["date", "start_time"], name="slot_unique_date_start"),
        ]

    def __str__(self):
        return f"{self.date} {self.start_time:%H:%M}–{self.end_time:%H:%M}"


class Booking(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "Активна"
        CANCELLED_BY_CLIENT = "cancelled_by_client", "Отменена клиентом"
        CANCELLED_BY_COACH = "cancelled_by_coach", "Отменена инструктором"
        REMOVED_BY_COACH = "removed_by_coach", "Убран инструктором"
        NO_SHOW = "no_show", "Не пришёл"

    client = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="bookings")
    slot = models.ForeignKey(Slot, on_delete=models.CASCADE, related_name="bookings")
    date = models.DateField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    attended = models.BooleanField(default=False)
    hw_waived = models.BooleanField(default=False)  # отменена инструктором без ДЗ за этот день (homework_required)
    created_at = models.DateTimeField(default=timeutil.default_now)
    reminder_sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["date", "slot__start_time"]
        constraints = [
            models.UniqueConstraint(
                fields=["client", "date"],
                condition=models.Q(status="active"),
                name="booking_one_active_per_client_day",
            ),
        ]

    def __str__(self):
        return f"{self.client} — {self.slot} ({self.status})"
