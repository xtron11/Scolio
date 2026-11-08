from django.conf import settings
from django.db import models

from core import timeutil


class TelegramLinkToken(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="telegram_tokens")
    token = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(default=timeutil.default_now)
    used_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"Токен Telegram для {self.user}"
