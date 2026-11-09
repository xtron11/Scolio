from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect
from django.views.decorators.http import require_POST

from notifications.services import log_action

from . import services


def _settings_url(user) -> str:
    """Откуда пришла кнопка: «Настройки» инструктора или клиента."""
    return "coach_settings_page" if user.is_coach else "client_settings"


@login_required
@require_POST
def telegram_link(request):
    """Обе роли: одноразовая ссылка на бота; chat_id запишет bot.services.consume_start."""
    if not services.is_configured():
        messages.error(request, services.NOT_CONFIGURED_TEXT)
        return redirect(_settings_url(request.user))
    return redirect(services.create_link(request.user))


@login_required
@require_POST
def telegram_unlink(request):
    services.unlink(request.user)
    if request.user.is_coach:
        log_action("отключили Telegram")
    messages.success(request, "Telegram отключён")
    return redirect(_settings_url(request.user))
