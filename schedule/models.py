from django.conf import settings
from django.db import models

from accounts.models import LessonType
from core import timeutil


class TimeTemplate(models.Model):
    coach = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="time_templates")
    start_time = models.TimeField()
    end_time = models.TimeField()

    class Meta:
        ordering = ["start_time", "end_time"]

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
