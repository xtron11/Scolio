from django import forms
from django.contrib.auth import authenticate
from django.contrib.auth.forms import PasswordChangeForm

from core.phone import PHONE_ERROR, normalize_phone

from .models import LessonType, User

LOGIN_ERROR = "Неверный телефон или пароль"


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


class NewClientForm(ClientDataForm):
    password = forms.CharField(label="Пароль", min_length=6, max_length=64)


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
