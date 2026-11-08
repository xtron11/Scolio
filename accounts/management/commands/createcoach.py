"""python manage.py createcoach [--phone … --first-name … --last-name … --password …]"""
import getpass

from django.core.management.base import BaseCommand, CommandError

from accounts.models import User
from core.phone import PHONE_ERROR, format_phone, normalize_phone


class Command(BaseCommand):
    help = "Создаёт аккаунт инструктора (интерактивно или флагами)."

    def add_arguments(self, parser):
        parser.add_argument("--phone")
        parser.add_argument("--first-name", dest="first_name")
        parser.add_argument("--last-name", dest="last_name")
        parser.add_argument("--password")

    def _ask(self, prompt, secret=False):
        value = (getpass.getpass(prompt) if secret else input(prompt)).strip()
        if not value:
            raise CommandError("Значение не может быть пустым.")
        return value

    def handle(self, *args, **opts):
        raw_phone = opts.get("phone") or self._ask("Телефон: ")
        try:
            phone = normalize_phone(raw_phone)
        except ValueError:
            raise CommandError(PHONE_ERROR)
        if User.objects.filter(phone=phone).exists():
            raise CommandError(f"Пользователь с телефоном {format_phone(phone)} уже существует.")
        first_name = opts.get("first_name") or self._ask("Имя: ")
        last_name = opts.get("last_name") or self._ask("Фамилия: ")
        password = opts.get("password")
        if not password:
            password = self._ask("Пароль: ", secret=True)
            if self._ask("Пароль ещё раз: ", secret=True) != password:
                raise CommandError("Пароли не совпадают.")
        User.objects.create_user(phone, password, first_name=first_name, last_name=last_name, role=User.Role.COACH)
        self.stdout.write(self.style.SUCCESS(f"Инструктор {first_name} {last_name} создан, логин {format_phone(phone)}."))
