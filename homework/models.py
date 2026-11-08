from django.conf import settings
from django.db import models

from core import timeutil


class Homework(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "На проверке"
        CHECKED = "checked", "Проверено"

    STORAGE_CHOICES = [("drive", "Google Диск"), ("local", "Локальное хранилище")]

    client = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="homeworks")
    date = models.DateField()
    drive_file_id = models.CharField(max_length=255)
    duration_sec = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    coach_note = models.TextField(blank=True)
    checked_at = models.DateTimeField(null=True, blank=True)
    uploaded_at = models.DateTimeField(default=timeutil.default_now)
    storage = models.CharField(max_length=10, choices=STORAGE_CHOICES, default="drive")

    class Meta:
        ordering = ["-date"]
        constraints = [
            models.UniqueConstraint(fields=["client", "date"], name="homework_one_per_client_day"),
        ]

    def __str__(self):
        return f"ДЗ {self.client} за {self.date}"


class DriveCredential(models.Model):
    """Одна строка: подключённый Google Диск инструктора."""

    refresh_token_encrypted = models.TextField()
    connected_at = models.DateTimeField(default=timeutil.default_now)
    root_folder_id = models.CharField(max_length=255, blank=True)

    def __str__(self):
        return f"Google Диск (с {self.connected_at:%Y-%m-%d})"


class DriveFolder(models.Model):
    client = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="drive_folder")
    folder_id = models.CharField(max_length=255)

    def __str__(self):
        return f"Папка {self.client}"
