from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from accounts.decorators import client_required, coach_required
from core import timeutil

from .display import coach_groups, decorate
from .models import Notification
from .services import COACH_FILTERS

COACH_FEED_LIMIT = 200
# (значение ?f=, подпись) — макет 10
COACH_FILTER_LABELS = [("all", "Все"), ("bookings", "Записи и отмены"), ("homework", "Домашки"),
                       ("mine", "Мои действия")]


def _is_htmx(request) -> bool:
    return bool(request.headers.get("HX-Request")) and not request.headers.get("HX-History-Restore-Request")


def _unread(user) -> int:
    return Notification.objects.filter(user=user, read_at__isnull=True).count()


def _list_context(request):
    now = timeutil.now_local()
    qs = Notification.objects.filter(user=request.user)[:100]
    items = decorate(qs, now)
    unread = _unread(request.user)
    profile = getattr(request.user, "profile", None)
    return {"items": items, "unread_total": unread, "unread_count": unread, "profile": profile}


def _coach_context(request, f=None):
    f = f if f in COACH_FILTERS else "all"
    qs = Notification.objects.filter(user=request.user)
    kinds = COACH_FILTERS[f]
    if kinds is not None:
        qs = qs.filter(kind__in=kinds)
    unread = _unread(request.user)
    return {"groups": coach_groups(qs[:COACH_FEED_LIMIT], timeutil.now_local()), "filter": f,
            "filters": COACH_FILTER_LABELS, "unread_total": unread, "unread_count": unread,
            "active_tab": "coach_notifications"}


@client_required
def client_notifications(request):
    ctx = _list_context(request)
    if ctx["profile"] is not None:
        from accounts.views import toggle_row
        ctx["telegram_toggle"] = toggle_row(ctx["profile"], "notify_telegram")
    return render(request, "notifications/list.html", ctx)


@coach_required
def coach_notifications(request):
    ctx = _coach_context(request, request.GET.get("f"))
    if _is_htmx(request):
        return render(request, "notifications/partials/coach_feed.html", ctx)
    return render(request, "notifications/coach_list.html", ctx)


def _feed_name(user) -> str:
    return "coach_notifications" if user.is_coach else "client_notifications"


@login_required
def notification_open(request, pk):
    """Отметить прочитанным и перейти по ссылке-действию (только внутри сайта). Обе роли, только своё."""
    if not (request.user.is_coach or request.user.is_client):
        raise Http404
    n = get_object_or_404(Notification, pk=pk, user=request.user)
    if n.read_at is None:
        n.read_at = timeutil.now_local()
        n.save(update_fields=["read_at"])
    link = n.link
    if link and link.startswith("/") and url_has_allowed_host_and_scheme(link, {request.get_host()}, request.is_secure()):
        return redirect(link)
    return redirect(_feed_name(request.user))


def _read_all(request):
    Notification.objects.filter(user=request.user, read_at__isnull=True).update(read_at=timeutil.now_local())
    if request.user.is_coach:
        if _is_htmx(request):
            ctx = _coach_context(request, request.POST.get("f"))
            ctx["oob"] = True
            return render(request, "notifications/partials/coach_feed.html", ctx)
        return redirect("coach_notifications")
    if _is_htmx(request):
        ctx = _list_context(request)
        ctx["oob"] = True
        return render(request, "notifications/partials/list.html", ctx)
    return redirect("client_notifications")


@login_required
@require_POST
def notifications_read_all(request):
    if not (request.user.is_coach or request.user.is_client):
        raise Http404
    return _read_all(request)


@coach_required
@require_POST
def coach_notifications_read_all(request):
    return _read_all(request)
