from django.conf import settings
from django.db import models

from core import timeutil


class Notification(models.Model):
    class Kind(models.TextChoices):
        SLOTS_OPENED = "slots_opened", "Открыта запись"
        BOOKED = "booked", "Инструктор записал"
        MOVED = "moved", "Тренировка перенесена"
        CANCELLED_BY_COACH = "cancelled_by_coach", "Тренировка отменена"
        REMOVED = "removed", "Убрали с тренировки"
        HW_CHECKED = "hw_checked", "ДЗ проверено"
        HW_REMINDER = "hw_reminder", "Напоминание о ДЗ"
        LESSON_REMINDER = "lesson_reminder", "Напоминание о тренировке"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    kind = models.CharField(max_length=20, choices=Kind.choices)
    text = models.TextField()
    link = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(default=timeutil.default_now)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["user", "read_at"])]

    def __str__(self):
        return f"{self.user}: {self.text[:40]}"

    @property
    def is_read(self) -> bool:
        return self.read_at is not None
