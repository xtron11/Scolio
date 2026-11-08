from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from accounts.decorators import client_required
from core import timeutil

from .display import decorate
from .models import Notification


def _list_context(request):
    now = timeutil.now_local()
    qs = Notification.objects.filter(user=request.user)[:100]
    items = decorate(qs, now)
    unread = Notification.objects.filter(user=request.user, read_at__isnull=True).count()
    profile = getattr(request.user, "profile", None)
    return {"items": items, "unread_total": unread, "unread_count": unread, "profile": profile}


@client_required
def client_notifications(request):
    ctx = _list_context(request)
    if ctx["profile"] is not None:
        from accounts.views import toggle_row
        ctx["telegram_toggle"] = toggle_row(ctx["profile"], "notify_telegram")
    return render(request, "notifications/list.html", ctx)


@client_required
def notification_open(request, pk):
    """Отметить прочитанным и перейти по ссылке-действию (только внутри сайта)."""
    n = get_object_or_404(Notification, pk=pk, user=request.user)
    if n.read_at is None:
        n.read_at = timeutil.now_local()
        n.save(update_fields=["read_at"])
    link = n.link
    if link and link.startswith("/") and url_has_allowed_host_and_scheme(link, {request.get_host()}, request.is_secure()):
        return redirect(link)
    return redirect("client_notifications")


@client_required
@require_POST
def notifications_read_all(request):
    Notification.objects.filter(user=request.user, read_at__isnull=True).update(read_at=timeutil.now_local())
    if request.headers.get("HX-Request"):
        ctx = _list_context(request)
        ctx["oob"] = True
        return render(request, "notifications/partials/list.html", ctx)
    return redirect("client_notifications")
