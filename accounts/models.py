from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models

from core import timeutil
from core.phone import normalize_phone


class LessonType(models.TextChoices):
    INDIVIDUAL = "individual", "Индивидуальные"
    GROUP = "group", "Групповые (до 2 человек)"


class UserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, phone, password=None, **extra):
        if not phone:
            raise ValueError("Нужен телефон")
        user = self.model(phone=normalize_phone(phone), **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, phone, password=None, **extra):
        extra.setdefault("role", User.Role.COACH)
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        return self.create_user(phone, password, **extra)

    def get_by_natural_key(self, username):
        try:
            username = normalize_phone(username)
        except (ValueError, TypeError):
            pass
        return super().get_by_natural_key(username)


class User(AbstractBaseUser, PermissionsMixin):
    class Role(models.TextChoices):
        CLIENT = "client", "Клиент"
        COACH = "coach", "Инструктор"

    phone = models.CharField("телефон", max_length=16, unique=True)
    first_name = models.CharField("имя", max_length=150)
    last_name = models.CharField("фамилия", max_length=150)
    role = models.CharField("роль", max_length=10, choices=Role.choices, default=Role.CLIENT)
    avatar = models.ImageField("аватар", upload_to="avatars/", null=True, blank=True)
    date_joined = models.DateTimeField("создан", default=timeutil.default_now)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)

    objects = UserManager()

    USERNAME_FIELD = "phone"
    REQUIRED_FIELDS = ["first_name", "last_name"]

    class Meta:
        verbose_name = "пользователь"
        verbose_name_plural = "пользователи"

    def __str__(self):
        return self.full_name or self.phone

    @property
    def full_name(self) -> str:
        return f"{self.last_name} {self.first_name}".strip()

    @property
    def display_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()

    @property
    def initials(self) -> str:
        return ((self.first_name[:1] + self.last_name[:1]) or self.phone[-2:]).upper()

    @property
    def is_coach(self) -> bool:
        return self.role == self.Role.COACH

    @property
    def is_client(self) -> bool:
        return self.role == self.Role.CLIENT


def default_remind_options() -> list:
    """Варианты времени напоминания о ДЗ по умолчанию (порядок добавления — самый старый первым)."""
    return ["19:00", "20:00", "21:00"]


class ClientProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    lesson_type = models.CharField("тип занятий", max_length=10, choices=LessonType.choices, default=LessonType.INDIVIDUAL)
    telegram_chat_id = models.BigIntegerField(null=True, blank=True)
    remind_hw_at = models.CharField("напоминание о ДЗ", max_length=5, default="20:00")  # «ЧЧ:ММ» или "off"
    remind_options = models.JSONField("варианты времени напоминания", default=default_remind_options)
    notify_telegram = models.BooleanField("дублировать в Telegram", default=True)
    notify_lesson_reminder = models.BooleanField("напоминание о тренировке накануне", default=True)
    notify_new_slots = models.BooleanField("оповещение о новой записи", default=True)

    class Meta:
        verbose_name = "профиль клиента"
        verbose_name_plural = "профили клиентов"

    def __str__(self):
        return f"Профиль {self.user}"


def default_morning_options() -> list:
    """Варианты времени утренней сводки по умолчанию (порядок добавления — самый старый первым)."""
    return ["08:00", "09:00", "10:00"]


class CoachSettings(models.Model):
    """Настройки инструктора: Telegram и какие события дублировать, время утренней сводки. Создаётся лениво."""
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="coach_settings")
    telegram_chat_id = models.BigIntegerField(null=True, blank=True)
    notify_telegram = models.BooleanField("дублировать в Telegram", default=True)
    notify_client_booked = models.BooleanField("клиент записался", default=True)
    notify_client_cancelled = models.BooleanField("клиент отменил запись", default=True)
    notify_hw_uploaded = models.BooleanField("клиент загрузил ДЗ", default=True)
    morning_summary_at = models.CharField("утренняя сводка", max_length=5, default="09:00")  # «ЧЧ:ММ» или "off"
    morning_options = models.JSONField("варианты времени сводки", default=default_morning_options)

    class Meta:
        verbose_name = "настройки инструктора"
        verbose_name_plural = "настройки инструктора"

    def __str__(self):
        return f"Настройки {self.user}"
