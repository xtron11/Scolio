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
        NO_SHOW = "no_show", "Не пришёл на тренировку"
        LESSON_TYPE = "lesson_type", "Сменился тип занятий"
        # инструктору
        CLIENT_BOOKED = "client_booked", "Клиент записался"
        CLIENT_CANCELLED = "client_cancelled", "Клиент отменил запись"
        HW_UPLOADED = "hw_uploaded", "Клиент загрузил ДЗ"
        COACH_ACTION = "coach_action", "Ваше действие"
        MORNING_SUMMARY = "morning_summary", "Утренняя сводка"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    kind = models.CharField(max_length=20, choices=Kind.choices)
    actor = models.CharField(max_length=120, blank=True)  # кто — жирным в начале строки («Вы» для действий инструктора)
    text = models.TextField()
    link = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(default=timeutil.default_now)
    read_at = models.DateTimeField(null=True, blank=True)
    # «Очистить»: строка скрыта из списков и счётчиков, но остаётся — по ней bot.reminders не шлёт напоминание повторно
    cleared_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["user", "read_at"])]

    def __str__(self):
        return f"{self.user}: {self.text[:40]}"

    @property
    def is_read(self) -> bool:
        return self.read_at is not None
