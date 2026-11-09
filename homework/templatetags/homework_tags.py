"""{% load homework_tags %}: заметка с кликабельными отметками [1:35], объём Диска «3,2» / «15»."""
import re

from django import template
from django.utils.html import escape
from django.utils.safestring import mark_safe

register = template.Library()

STAMP = re.compile(r"\[(\d{1,2}):([0-5]\d)\]")


@register.filter
def note_html(note):
    """Экранирует текст и превращает [m:ss] в кнопки перемотки (data-t — секунды)."""
    text = escape(note or "")

    def repl(m):
        sec = int(m.group(1)) * 60 + int(m.group(2))
        return (f'<button type="button" class="ts-link" data-t="{sec}" '
                f'aria-label="Перемотать на {m.group(1)}:{m.group(2)}">{m.group(0)}</button>')

    return mark_safe(STAMP.sub(repl, text).replace("\n", "<br>"))


@register.filter
def gb_short(value):
    """Байты → ГБ с одним знаком, без «,0»: 3,2 / 15."""
    try:
        text = f"{int(value) / 1024 ** 3:.1f}".replace(".", ",")
    except (TypeError, ValueError):
        return ""
    return text[:-2] if text.endswith(",0") else text
