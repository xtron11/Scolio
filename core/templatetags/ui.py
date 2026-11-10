"""Фильтры для шаблонов: {% load ui %}."""
from django import template

from core.phone import format_phone

register = template.Library()


@register.filter
def gb(value):
    """Байты → «3,2» (ГБ, один знак после запятой)."""
    try:
        return f"{int(value) / 1024 ** 3:.1f}".replace(".", ",")
    except (TypeError, ValueError):
        return ""


@register.filter
def percent_of(used, total):
    """Доля used от total в процентах (0–100, целое)."""
    try:
        return max(0, min(100, round(int(used) * 100 / int(total))))
    except (TypeError, ValueError, ZeroDivisionError):
        return 0


@register.filter
def phone(value):
    """'+77012345678' → '+7 701 234 56 78'."""
    return format_phone(value)


@register.simple_tag
def vstatic(path):
    """URL статики с версией по времени изменения файла — браузер не держит старый CSS/JS."""
    import os

    from django.contrib.staticfiles import finders
    from django.templatetags.static import static

    url = static(path)
    found = finders.find(path)
    if found:
        url += f"?v={int(os.path.getmtime(found))}"
    return url
