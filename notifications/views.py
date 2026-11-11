from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from accounts.decorators import client_required, coach_required
from core import timeutil
from core.htmx import hx_toast

from .display import client_groups, client_items, coach_groups
from .models import Notification
from .services import COACH_FILTERS, clear, unread_count, visible

COACH_FEED_LIMIT = 200
# (значение ?f=, подпись — макет 10, короткая подпись на телефоне — макет 16)
COACH_FILTER_LABELS = [("all", "Все", "Все"), ("bookings", "Записи и отмены", "Записи"),
                       ("homework", "Домашки", "Домашки"), ("mine", "Мои действия", "Мои действия")]
CLEARED = "Уведомления очищены"


def _is_htmx(request) -> bool:
    return bool(request.headers.get("HX-Request")) and not request.headers.get("HX-History-Restore-Request")


def _list_context(request):
    now = timeutil.now_local()
    qs = visible(request.user)[:100]
    items = client_items(qs, now)
    unread = unread_count(request.user)
    profile = getattr(request.user, "profile", None)
    ctx = {"items": items, "groups": client_groups(items, now), "unread_total": unread, "unread_count": unread, "profile": profile}
    if profile is not None:
        from accounts.views import toggle_row
        ctx["telegram_toggle"] = toggle_row(profile, "notify_telegram")
    return ctx


def _filter(value) -> str:
    return value if value in COACH_FILTERS else "all"


def _coach_context(request, f=None):
    f = _filter(f)
    qs = visible(request.user)
    kinds = COACH_FILTERS[f]
    if kinds is not None:
        qs = qs.filter(kind__in=kinds)
    unread = unread_count(request.user)
    return {"groups": coach_groups(qs[:COACH_FEED_LIMIT], timeutil.now_local()), "filter": f,
            "filters": COACH_FILTER_LABELS, "unread_total": unread, "unread_count": unread,
            "active_tab": "coach_notifications"}


@client_required
def client_notifications(request):
    return render(request, "notifications/list.html", _list_context(request))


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


def _feed_response(request, toast=None):
    """После «Прочитать все» / «Очистить»: HTMX — список с OOB-счётчиками (и тост), иначе — возврат на ленту."""
    if request.user.is_coach:
        if _is_htmx(request):
            ctx = _coach_context(request, _request_filter(request))
            ctx["oob"] = True
            resp = render(request, "notifications/partials/coach_feed.html", ctx)
            return hx_toast(resp, toast) if toast else resp
        if toast:
            messages.success(request, toast)
        f = _request_filter(request)
        return redirect(reverse("coach_notifications") + (f"?f={f}" if f != "all" else ""))
    if _is_htmx(request):
        ctx = _list_context(request)
        ctx["oob"] = True
        resp = render(request, "notifications/partials/list.html", ctx)
        return hx_toast(resp, toast) if toast else resp
    if toast:
        messages.success(request, toast)
    return redirect("client_notifications")


def _request_filter(request) -> str:
    return _filter(request.POST.get("f") or request.GET.get("f"))


def _read_all(request):
    visible(request.user).filter(read_at__isnull=True).update(read_at=timeutil.now_local())
    return _feed_response(request)


def _clear(request):
    """Инструктору — то, что показано фильтром (?f=), на «Все» — всё; клиенту — всё своё."""
    kinds = COACH_FILTERS[_request_filter(request)] if request.user.is_coach else None
    clear(request.user, kinds)
    return _feed_response(request, CLEARED)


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


@login_required
@require_POST
def notifications_clear(request):
    if not (request.user.is_coach or request.user.is_client):
        raise Http404
    return _clear(request)


@coach_required
@require_POST
def coach_notifications_clear(request):
    return _clear(request)
