from django import forms
from django.contrib.auth import authenticate

from core.phone import PHONE_ERROR, normalize_phone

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
