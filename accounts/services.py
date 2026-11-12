"""Аккаунты клиентов: пароль, создание, текст доступа, ссылка WhatsApp, контакт инструктора."""
import secrets
from urllib.parse import quote

from django.conf import settings
from django.db import IntegrityError, transaction
from django.urls import reverse

from core.phone import format_phone, normalize_phone, wa_digits

from .models import ClientProfile, LessonType, User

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


def credentials_text(user, password, reset: bool = False) -> str:
    """Готовое сообщение клиенту (доска K-added): приветствие, сайт, логин, пароль — построчно.
    reset=True — после смены пароля инструктором («Ваш новый пароль в Scolio.»)."""
    intro = ("Ваш новый пароль в Scolio." if reset
             else "Вы добавлены в Scolio — здесь запись на тренировки и домашки.")
    return (f"Здравствуйте, {user.first_name}! {intro}\n"
            f"Сайт: {settings.SITE_URL}\nЛогин: {format_phone(user.phone)}\nПароль: {password}")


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


LESSON_TYPE_TEXTS = {
    LessonType.GROUP: "Инструктор перевёл вас в группу (до 2 человек). Теперь вам видны групповые окна.",
    LessonType.INDIVIDUAL: "Инструктор перевёл вас на индивидуальные занятия. Теперь вам видны индивидуальные окна.",
}


def change_lesson_type(client, new_type) -> bool:
    """Тип занятий клиента (K-edit). Сменился — уведомление клиенту и True; тот же — False.
    Будущие записи не трогаются. Неизвестный тип — ValueError."""
    from notifications.models import Notification
    from notifications.services import notify

    if new_type not in LESSON_TYPE_TEXTS:
        raise ValueError("Неизвестный тип занятий")
    profile, _ = ClientProfile.objects.get_or_create(user=client)
    if profile.lesson_type == new_type:
        return False
    profile.lesson_type = new_type
    profile.save(update_fields=["lesson_type"])
    # отдельного вида «смена типа» нет: «Открыта запись» ведёт клиента к окнам его нового типа
    notify(client, Notification.Kind.SLOTS_OPENED, LESSON_TYPE_TEXTS[new_type], reverse("client_booking"))
    return True


def coach_settings(user):
    """CoachSettings инструктора (создаётся при первом обращении)."""
    from .models import CoachSettings

    settings_obj, _ = CoachSettings.objects.get_or_create(user=user)
    return settings_obj


# ---------- время напоминания о ДЗ ----------

REMIND_MAX = 3
REMIND_OFF = "off"
BAD_REMIND_TIME = "Выберите время от 00:00 до 23:55 с шагом 5 минут"
UNKNOWN_REMIND_TIME = "Такого времени нет в списке — выберите его на циферблате"


def parse_remind_time(value) -> str:
    """«ЧЧ:ММ» (00:00–23:55, минуты кратны 5 — cron раз в 5 минут) → нормализованная строка; иначе ValueError."""
    parts = (value or "").strip().split(":")
    if len(parts) != 2 or not all(p.isdigit() and 1 <= len(p) <= 2 for p in parts):
        raise ValueError(BAD_REMIND_TIME)
    hour, minute = int(parts[0]), int(parts[1])
    if hour > 23 or minute > 59 or minute % 5:
        raise ValueError(BAD_REMIND_TIME)
    return f"{hour:02d}:{minute:02d}"


def _add_time(obj, value_field, options_field, hhmm) -> tuple:
    """Общее для «своего времени» (напоминание клиента, сводка инструктора): уже есть — только выбирается;
    новое — в конец, сверх REMIND_MAX вытесняется самое старое. Возвращает (выбранное, вытесненное или None)."""
    value = parse_remind_time(hhmm)
    with transaction.atomic():
        fresh = type(obj).objects.select_for_update().get(pk=obj.pk)
        options = list(getattr(fresh, options_field) or [])
        replaced = None
        if value not in options:
            options.append(value)
            if len(options) > REMIND_MAX:
                replaced = options.pop(0)
        setattr(fresh, options_field, options)
        setattr(fresh, value_field, value)
        fresh.save(update_fields=[options_field, value_field])
    setattr(obj, options_field, options)
    setattr(obj, value_field, value)
    return value, replaced


def _set_time(obj, value_field, options_field, value) -> None:
    """Выбор из вариантов или «off»; иначе ValueError."""
    obj.refresh_from_db(fields=[options_field])  # список мог смениться в другой вкладке
    if value != REMIND_OFF and value not in (getattr(obj, options_field) or []):
        raise ValueError(UNKNOWN_REMIND_TIME)
    setattr(obj, value_field, value)
    obj.save(update_fields=[value_field])


def add_remind_time(profile, hhmm) -> tuple:
    """Своё время напоминания о ДЗ (ClientProfile)."""
    return _add_time(profile, "remind_hw_at", "remind_options", hhmm)


def set_remind_time(profile, value) -> None:
    """Выбор из remind_options или «off»; иначе ValueError."""
    _set_time(profile, "remind_hw_at", "remind_options", value)


def add_morning_time(cs, hhmm) -> tuple:
    """Своё время утренней сводки (CoachSettings) — те же правила, что у напоминания клиента."""
    return _add_time(cs, "morning_summary_at", "morning_options", hhmm)


def set_morning_time(cs, value) -> None:
    """Выбор из morning_options или «off»; иначе ValueError."""
    _set_time(cs, "morning_summary_at", "morning_options", value)


# ---------- профиль инструктора ----------

PHONE_TAKEN = "Этот номер уже занят"


def update_coach_profile(user, first_name, last_name, phone) -> User:
    """Фамилия, имя и телефон-логин инструктора. Неверный телефон — ValueError(PHONE_ERROR), занят — ValueError(PHONE_TAKEN).
    Сессия не сбрасывается: её хэш зависит от пароля, а не от логина."""
    normalized = normalize_phone(phone)
    if User.objects.filter(phone=normalized).exclude(pk=user.pk).exists():
        raise ValueError(PHONE_TAKEN)
    user.first_name = (first_name or "").strip()
    user.last_name = (last_name or "").strip()
    user.phone = normalized
    try:
        with transaction.atomic():
            user.save(update_fields=["first_name", "last_name", "phone"])
    except IntegrityError:  # номер заняли между проверкой и сохранением
        user.refresh_from_db(fields=["first_name", "last_name", "phone"])
        raise ValueError(PHONE_TAKEN)
    return user
