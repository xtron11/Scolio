"""Напоминания о ДЗ и тренировках. Запускать cron-ом раз в 5 минут."""
from django.core.management.base import BaseCommand

from bot import reminders
from core import timeutil


class Command(BaseCommand):
    help = "Отправляет напоминания о ДЗ (в выбранное клиентом время), о тренировке завтра (с 18:00) и утреннюю сводку инструктору"

    def handle(self, *args, **options):
        result = reminders.run(timeutil.now_local())
        self.stdout.write(f"ДЗ: {result['hw']}, тренировки: {result['lesson']}, сводка: {result['morning']}")
