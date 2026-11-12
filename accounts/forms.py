import re

from django import forms
from django.contrib.auth import authenticate
from django.contrib.auth.forms import PasswordChangeForm
from django.views.decorators.debug import sensitive_variables

from core.phone import PHONE_ERROR, normalize_phone

from .models import LessonType, User

LOGIN_ERROR = "Неверный телефон или пароль. Проверьте номер и попробуйте ещё раз."


class LoginForm(forms.Form):
    phone = forms.CharField(label="Телефон", max_length=32)
    password = forms.CharField(label="Пароль", widget=forms.PasswordInput, strip=False)

    def __init__(self, request=None, *args, **kwargs):
        self.request = request
        self.user = None
        super().__init__(*args, **kwargs)

    def clean_phone(self):
        try:
            return normalize_phone(self.cleaned_data["phone"])
        except ValueError:
            raise forms.ValidationError(PHONE_ERROR)

    def clean(self):
        data = super().clean()
        phone, password = data.get("phone"), data.get("password")
        if phone and password:
            self.user = authenticate(self.request, username=phone, password=password)
            if self.user is None:
                raise forms.ValidationError(LOGIN_ERROR)
        return data


PHONE_TAKEN = "Этот телефон уже занят другим аккаунтом"
AVATAR_ERROR = "Нужна фотография JPG или PNG до 10 МБ"
AVATAR_MAX_BYTES = 10 * 1024 * 1024
AVATAR_MAX_PIXELS = 40_000_000  # больше — отказ до декодирования (защита от «бомбы»)


class ClientDataForm(forms.Form):
    """Данные клиента, которые меняет инструктор: фамилия, имя, телефон (логин), тип занятий."""

    last_name = forms.CharField(label="Фамилия", max_length=150)
    first_name = forms.CharField(label="Имя", max_length=150)
    phone = forms.CharField(label="Телефон (это логин)", max_length=32)
    lesson_type = forms.ChoiceField(label="Тип занятий", choices=LessonType.choices, initial=LessonType.INDIVIDUAL)

    def __init__(self, *args, instance=None, **kwargs):
        self.instance = instance
        super().__init__(*args, **kwargs)

    def clean_phone(self):
        try:
            phone = normalize_phone(self.cleaned_data["phone"])
        except ValueError:
            raise forms.ValidationError(PHONE_ERROR)
        taken = User.objects.filter(phone=phone)
        if self.instance is not None:
            taken = taken.exclude(pk=self.instance.pk)
        if taken.exists():
            raise forms.ValidationError(PHONE_TAKEN)
        return phone


CLIENT_PASSWORD_MIN = 6
CLIENT_PASSWORD_ERRORS = {"min_length": "Не меньше 6 символов", "max_length": "Не больше 64 символов"}


class NewClientForm(ClientDataForm):
    """«Новый клиент» (K-add): пароль генерирует сайт, поле только для чтения."""

    password = forms.CharField(label="Пароль", min_length=CLIENT_PASSWORD_MIN, max_length=64,
                               error_messages=CLIENT_PASSWORD_ERRORS)


class ClientEditForm(ClientDataForm):
    """«Данные клиента» (K-edit): «Новый пароль» — пусто, если пароль менять не нужно."""

    new_password = forms.CharField(label="Новый пароль", required=False, min_length=CLIENT_PASSWORD_MIN,
                                   max_length=64, error_messages=CLIENT_PASSWORD_ERRORS)


class AvatarForm(forms.Form):
    avatar = forms.FileField(error_messages={"required": AVATAR_ERROR})

    def clean_avatar(self):
        from PIL import Image, UnidentifiedImageError

        f = self.cleaned_data["avatar"]
        if f.size > AVATAR_MAX_BYTES:
            raise forms.ValidationError(AVATAR_ERROR)
        try:
            image = Image.open(f)
            if image.format not in ("JPEG", "PNG"):
                raise forms.ValidationError(AVATAR_ERROR)
            width, height = image.size
            if width * height > AVATAR_MAX_PIXELS:
                raise forms.ValidationError(AVATAR_ERROR)
            image.verify()
        except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError, ValueError):
            raise forms.ValidationError(AVATAR_ERROR)
        f.seek(0)
        return f


class CoachProfileForm(forms.Form):
    """Профиль инструктора (макет 11). Телефон проверяет accounts.services.update_coach_profile."""

    last_name = forms.CharField(label="Фамилия", max_length=150)
    first_name = forms.CharField(label="Имя", max_length=150)
    phone = forms.CharField(label="Телефон (логин)", max_length=32)


class CoachPasswordForm(PasswordChangeForm):
    """Смена пароля инструктора: «Текущий» и «Новый» без повтора (макет 11); валидаторы паролей Django — те же."""

    def __init__(self, user, *args, **kwargs):
        super().__init__(user, *args, **kwargs)
        self.fields.pop("new_password2")

    def clean(self):
        self.validate_password_for_user(self.user, "new_password1")
        return forms.Form.clean(self)


PASSWORD_MIN_LENGTH = 8
PASSWORD_TOO_SHORT = "Не меньше 8 символов"
PASSWORD_NO_DIGIT = "Нужна хотя бы одна цифра"
PASSWORD_MISMATCH = "Пароли не совпадают"
PASSWORD_INCORRECT = "Неверный текущий пароль"
_DIGIT = re.compile(r"[0-9]")


class ClientPasswordForm(PasswordChangeForm):
    """Смена пароля клиенткой (макет 04): не меньше 8 символов и хотя бы одна цифра — те же правила,
    что у живого чек-листа на странице. Правила только для клиентки: пароли, которые выдаёт инструктор,
    и createcoach их не проверяют."""

    error_messages = {
        **PasswordChangeForm.error_messages,
        "password_mismatch": PASSWORD_MISMATCH,
        "password_incorrect": PASSWORD_INCORRECT,
    }

    @sensitive_variables("password")
    def clean_new_password1(self):
        password = self.cleaned_data["new_password1"]
        errors = []
        if len(password) < PASSWORD_MIN_LENGTH:
            errors.append(forms.ValidationError(PASSWORD_TOO_SHORT, code="password_too_short"))
        if not _DIGIT.search(password):
            errors.append(forms.ValidationError(PASSWORD_NO_DIGIT, code="password_no_digit"))
        if errors:
            raise forms.ValidationError(errors)
        return password

    def clean(self):
        self.validate_passwords("new_password1", "new_password2")
        if not self.has_error("new_password1"):  # общие валидаторы Django — только для пароля по нашим правилам
            self.validate_password_for_user(self.user, "new_password2")
        return forms.Form.clean(self)
