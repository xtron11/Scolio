from django.contrib import messages
from django.shortcuts import redirect
from django.views.decorators.http import require_POST

from accounts.decorators import client_required

from . import services


@client_required
@require_POST
def telegram_link(request):
    if not services.is_configured():
        messages.error(request, services.NOT_CONFIGURED_TEXT)
        return redirect("client_settings")
    return redirect(services.create_link(request.user))


@client_required
@require_POST
def telegram_unlink(request):
    services.unlink(request.user)
    messages.success(request, "Telegram отключён")
    return redirect("client_settings")
