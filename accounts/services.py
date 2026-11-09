"""Аккаунты клиентов: пароль, создание, текст доступа, ссылка WhatsApp, контакт инструктора."""
import secrets
from urllib.parse import quote

from django.conf import settings
from django.db import transaction

from core.phone import format_phone, normalize_phone, wa_digits

from .models import ClientProfile, User

# 8 символов без похожих 0/O/l/1 (и без i/I/o — их тоже путают на слух и на экране)
PASSWORD_ALPHABET = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
PASSWORD_LENGTH = 8


def generate_password() -> str:
    return "".join(secrets.choice(PASSWORD_ALPHABET) for _ in range(PASSWORD_LENGTH))


@transaction.atomic
def create_client(first_name, last_name, phone, lesson_type, password) -> User:
    """Клиент + его ClientProfile. Телефон нормализуется (ValueError при неверном формате)."""
    user = User.objects.create_user(
        normalize_phone(phone), password,
        first_name=first_name.strip(), last_name=last_name.strip(), role=User.Role.CLIENT,
    )
    ClientProfile.objects.create(user=user, lesson_type=lesson_type)
    return user


def credentials_text(user, password) -> str:
    return (f"Здравствуйте, {user.first_name}! Ваш доступ к Scolio: сайт {settings.SITE_URL}, "
            f"логин {format_phone(user.phone)}, пароль {password}")


def whatsapp_link(phone, text) -> str:
    return f"https://wa.me/{wa_digits(phone)}?text={quote(text, safe='')}"


def get_coach():
    return User.objects.filter(role=User.Role.COACH, is_active=True).order_by("pk").first()


def set_new_password(user) -> str:
    """Сброс пароля инструктором: генерирует, сохраняет и возвращает новый пароль."""
    password = generate_password()
    user.set_password(password)
    user.save(update_fields=["password"])
    return password


def coach_settings(user):
    """CoachSettings инструктора (создаётся при первом обращении)."""
    from .models import CoachSettings

    settings_obj, _ = CoachSettings.objects.get_or_create(user=user)
    return settings_obj
