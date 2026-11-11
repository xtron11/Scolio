"""{% load homework_tags %}: заметка с кликабельными отметками [1:35], объём Диска «3,2» / «15»."""
from django import template
from django.utils.html import escape
from django.utils.safestring import mark_safe

from homework.services import STAMP

register = template.Library()


def _stamped(note, brackets: bool):
    text = escape(note or "")

    def repl(m):
        sec = int(m.group(1)) * 60 + int(m.group(2))
        label = m.group(0) if brackets else f"{m.group(1)}:{m.group(2)}"
        return (f'<button type="button" class="ts-link" data-t="{sec}" '
                f'aria-label="Перемотать на {m.group(1)}:{m.group(2)}">{label}</button>')

    return mark_safe(STAMP.sub(repl, text).replace("\n", "<br>"))


@register.filter
def note_html(note):
    """Экранирует текст и превращает [m:ss] в кнопки перемотки (data-t — секунды)."""
    return _stamped(note, brackets=True)


@register.filter
def note_html_plain(note):
    """Как note_html, но отметки без скобок: «0:35» (новая клиентская часть)."""
    return _stamped(note, brackets=False)


@register.filter
def gb_short(value):
    """Байты → ГБ с одним знаком, без «,0»: 3,2 / 15."""
    try:
        text = f"{int(value) / 1024 ** 3:.1f}".replace(".", ",")
    except (TypeError, ValueError):
        return ""
    return text[:-2] if text.endswith(",0") else text
