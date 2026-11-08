"""Доступ по ролям: чужая роль → своя главная, аноним → вход."""
from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.shortcuts import redirect


def role_home(user) -> str:
    """URL-имя главной страницы роли: инструктор → coach_today, клиент → client_booking."""
    return "coach_today" if user.is_coach else "client_booking"


def _role_required(check):
    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            user = request.user
            if not user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if not check(user):
                return redirect(role_home(user))
            return view(request, *args, **kwargs)

        return wrapper

    return decorator


client_required = _role_required(lambda u: u.is_client)
coach_required = _role_required(lambda u: u.is_coach)
