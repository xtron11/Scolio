import json
import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.db import transaction
from django.http import Http404, HttpResponse, JsonResponse, StreamingHttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from accounts.decorators import client_required, coach_required
from accounts.models import LessonType
from core import timeutil
from core.htmx import hx_toast, is_htmx
from notifications.display import relative_time
from notifications.services import log_action
from schedule import services as schedule_services
from schedule.dates import WEEKDAYS_FULL, day_month, day_short, hm, plural
from schedule.models import Booking

from . import oauth, services
from .models import DriveCredential, DriveFolder, Homework
from .storage import LocalStorage, StorageError, drive_configured, get_storage, storage_for

logger = logging.getLogger(__name__)

TICKET_SALT = "homework.upload"
TICKET_MAX_AGE = 6 * 3600
HISTORY_DAYS = 60
UPLOAD_EXPIRED = "Загрузка устарела — попробуйте ещё раз"
QUICK_PHRASES = ["Всё правильно, молодец!", "Следи за дыханием", "Чуть медленнее темп", "Плечи на одном уровне"]
NOT_CONFIGURED = "Диск не настроен: заполните GOOGLE_CLIENT_ID и GOOGLE_CLIENT_SECRET в .env"
OAUTH_STATE_KEY = "drive_oauth_state"


def duration_label(sec) -> str:
    sec = int(sec or 0)
    return f"{sec // 60}:{sec % 60:02d}"


def _when(dt, now) -> str:
    """«сегодня в 14:05» / «вчера в 21:40» / «7 ноября»."""
    local = dt.astimezone(now.tzinfo)
    if local.date() == now.date():
        return f"сегодня в {local:%H:%M}"
    if local.date() == now.date() - timedelta(days=1):
        return f"вчера в {local:%H:%M}"
    return day_month(local.date())


# ---------- клиент: «Домашки» ----------

def _history(client, today, now) -> list:
    since = today - timedelta(days=HISTORY_DAYS)
    hws = list(Homework.objects.filter(client=client, date__gte=since, date__lte=today))
    hw_dates = {h.date for h in hws}
    items = []
    for h in hws:
        checked = h.status == Homework.Status.CHECKED
        when = _when(h.checked_at, now) if checked and h.checked_at else _when(h.uploaded_at, now)
        items.append({
            "id": f"hw-{h.pk}", "date": h.date, "label": day_short(h.date), "kind": "ok" if checked else "wait",
            "status": "Проверено" if checked else "На проверке",
            "meta": f"{duration_label(h.duration_sec)} · {'проверено' if checked else 'отправлено'} {when}",
            "video_url": reverse("homework_video", args=[h.pk]), "note": h.coach_note,
            "note_title": "Заметка инструктора",
            "pk": h.pk, "sheet_id": f"hw-delete-{h.pk}",
            "can_delete": not checked, "can_replace": not checked and h.date == today,
        })
    trainings = (Booking.objects.filter(client=client, status=Booking.Status.ACTIVE, date__gte=since, date__lt=today)
                 .exclude(date__in=hw_dates).select_related("slot"))
    for b in trainings:
        items.append({
            "id": f"day-{b.date.isoformat()}", "date": b.date, "label": day_short(b.date), "kind": "train",
            "status": "Тренировка", "meta": f"Тренировка {hm(b.slot.start_time)} · ДЗ не требовалось",
            "video_url": "", "note": "В этот день вы были на тренировке, поэтому домашка не нужна.",
            "note_title": "Тренировка",
        })
    items.sort(key=lambda i: i["date"], reverse=True)
    return items


def _streak(client):
    try:
        from stats.services import streak  # таск «Статистика»; до него плитки серии нет
    except ImportError:
        return None
    try:
        return streak(client)
    except Exception:  # noqa: BLE001 — плитка не должна ронять страницу
        logger.exception("streak() упал")
        return None


@client_required
def client_homework(request):
    now = timeutil.now_local()
    today = now.date()
    client = request.user
    today_hw = Homework.objects.filter(client=client, date=today).first()
    booking = schedule_services.active_booking_on(client, today)
    backend = get_storage()
    streak = _streak(client)
    context = {
        "today_label": f"{WEEKDAYS_FULL[today.weekday()].lower()}, {day_month(today)}",
        "today_hw": today_hw,
        "training_time": hm(booking.slot.start_time) if booking and not today_hw else None,
        "upload_available": backend is not None,
        "unavailable_text": services.UNAVAILABLE,
        "storage_mode": backend.name if backend else "",
        "waiting": Homework.objects.filter(client=client, status=Homework.Status.PENDING).count(),
        "streak": streak,
        "streak_label": f"{streak} {plural(streak, 'день', 'дня', 'дней')}" if streak is not None else "",
        "history": _history(client, today, now),
        "max_duration": services.MAX_DURATION_SEC,
        "max_size": services.MAX_SIZE,
        "chunk_size": services.CHUNK_SIZE,
        "long_video_text": services.LONG_VIDEO,
        "too_big_text": services.TOO_BIG,
    }
    return render(request, "homework/client_homework.html", context)


def _int(raw):
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def _error(text, status=400):
    return JsonResponse({"error": text}, status=status)


@client_required
@require_POST
def upload_start(request):
    client = request.user
    today = timeutil.today()
    size, duration = _int(request.POST.get("size")), _int(request.POST.get("duration"))
    mime = (request.POST.get("mime") or "").strip()[:100]
    filename = (request.POST.get("filename") or "")[:255]
    backend = get_storage()
    if backend is None:
        return _error(services.UNAVAILABLE, 503)
    try:
        services.validate_upload(client, today, size, duration, mime)
        session = backend.start_upload(client, today, filename, size, mime)
    except services.HomeworkError as exc:
        return _error(exc.message)
    except StorageError as exc:
        return _error(exc.message, 502)
    ticket = signing.dumps({"c": client.pk, "d": today.isoformat(), "dur": duration, "st": backend.name},
                           salt=TICKET_SALT)
    return JsonResponse({**session, "ticket": ticket, "chunk_size": services.CHUNK_SIZE,
                         "same_origin": session["upload_url"].startswith("/")})


@client_required
@require_http_methods(["PUT"])
def local_upload(request, token):
    """Dev-эндпоинт вместо Drive: принимает куски с Content-Range в media/homework/."""
    if not settings.DEBUG:
        raise Http404
    try:
        status, headers, payload = LocalStorage().receive_chunk(
            token, request.user, request.headers.get("Content-Range"), request)
    except StorageError:
        raise Http404
    resp = JsonResponse(payload, status=status) if payload is not None else HttpResponse(status=status)
    for key, value in headers.items():
        resp[key] = value
    return resp


@client_required
@require_POST
def upload_finish(request):
    client = request.user
    try:
        ticket = signing.loads(request.POST.get("ticket") or "", salt=TICKET_SALT, max_age=TICKET_MAX_AGE)
    except signing.BadSignature:
        return _error(UPLOAD_EXPIRED)
    if ticket.get("c") != client.pk:
        return _error(UPLOAD_EXPIRED)
    backend = storage_for(ticket["st"])
    if backend is None:
        return _error(services.UNAVAILABLE, 503)
    from datetime import date as date_cls
    d = date_cls.fromisoformat(ticket["d"])
    try:
        file_id = backend.finish_upload(client, d, (request.POST.get("file_id") or "").strip())
        services.save_homework(client, d, file_id, int(ticket["dur"]), backend.name)
    except StorageError as exc:
        return _error(exc.message)
    except services.HomeworkError as exc:
        return _error(exc.message)
    return JsonResponse({"ok": True, "redirect": reverse("client_homework")})


@client_required
@require_POST
def homework_delete(request, pk):
    """«Удалить видео» из шторки подтверждения: своё ДЗ «На проверке». Уже удалённое, несуществующее и чужое —
    одинаково: на «Домашки» с тостом «Видео уже удалено» (сервис ищет только среди своих)."""
    try:
        services.delete_homework(request.user, pk)
    except services.HomeworkError as exc:
        messages.error(request, exc.message)
    else:
        messages.success(request, services.DELETED_TOAST)
    return redirect("client_homework")


@login_required
@require_GET
def homework_video(request, pk):
    hw = get_object_or_404(Homework, pk=pk)
    user = request.user
    if not (user.is_coach or hw.client_id == user.pk):
        raise Http404
    backend = storage_for(hw.storage)
    if backend is None:
        raise Http404
    try:
        status, headers, body = backend.open_range(hw.drive_file_id, request.headers.get("Range"))
    except StorageError:
        raise Http404
    resp = StreamingHttpResponse(body, status=status, content_type=headers.pop("Content-Type", "video/mp4"))
    for key, value in headers.items():
        resp[key] = value
    resp["Cache-Control"] = "private, max-age=3600"
    return resp


# ---------- инструктор: «Проверка ДЗ» ----------

def _lesson_type_label(client) -> str:
    profile = getattr(client, "profile", None)
    if profile is None:
        return ""
    return "группа" if profile.lesson_type == LessonType.GROUP else "индивидуальные"


def _review_context(selected_id=None):
    now = timeutil.now_local()
    queue = list(services.pending_queue())
    current = next((h for h in queue if h.pk == selected_id), None) or (queue[0] if queue else None)
    items = [{"hw": h, "meta": f"{duration_label(h.duration_sec)} · {relative_time(h.uploaded_at, now)}",
              "current": current is not None and h.pk == current.pk} for h in queue]
    cur = None
    if current is not None:
        cur = {"hw": current, "name": current.client.display_name, "date": day_month(current.date),
               "type": _lesson_type_label(current.client), "len": duration_label(current.duration_sec),
               "video_url": reverse("homework_video", args=[current.pk]),
               "source": "Google Диск" if current.storage == "drive" else "Локально"}
    return {"queue": items, "cur": cur, "left": len(queue), "quick_phrases": QUICK_PHRASES}


@coach_required
@require_GET
def coach_review(request):
    context = _review_context(_int(request.GET.get("hw")))
    if is_htmx(request):
        return render(request, "homework/partials/review.html", context)
    return render(request, "homework/coach_review.html", context)


@coach_required
@require_POST
def coach_review_check(request):
    hw_id = _int(request.POST.get("hw"))
    if hw_id is None:
        raise Http404
    was_pending = Homework.objects.filter(pk=hw_id, status=Homework.Status.PENDING).exists()
    try:
        hw = services.check_homework(hw_id, request.POST.get("note", ""))
        toast, ok = services.CHECKED_TOAST, True
        if was_pending:
            log_action(f"проверили ДЗ клиента {hw.client.display_name}"
                       + (" и оставили заметку" if hw.coach_note else ""))
    except services.HomeworkError as exc:  # клиент удалил видео, пока его смотрели
        toast, ok = exc.message, False
    context = _review_context()
    next_url = reverse("coach_review") + (f"?hw={context['cur']['hw'].pk}" if context["cur"] else "")
    if is_htmx(request):
        context["oob_badge"] = True
        resp = render(request, "homework/partials/review.html", context)
        resp["HX-Push-Url"] = next_url
        return hx_toast(resp, toast)
    (messages.success if ok else messages.error)(request, toast)
    return redirect(next_url)


# ---------- Google Диск: подключение ----------

def _safe_url(request, url):
    """Адрес возврата — только на свой хост, иначе «Сегодня»."""
    if url and url_has_allowed_host_and_scheme(url, {request.get_host()}, require_https=request.is_secure()):
        return url
    return reverse("coach_today")


def _back(request):
    return redirect(_safe_url(request, request.session.pop("drive_oauth_next", None)))


def _back_to_referer(request):
    return redirect(_safe_url(request, request.META.get("HTTP_REFERER")))


@coach_required
@require_GET
def drive_connect(request):
    if not drive_configured():
        messages.error(request, NOT_CONFIGURED)
        return _back_to_referer(request)
    state = secrets.token_urlsafe(24)
    request.session[OAUTH_STATE_KEY] = state
    request.session["drive_oauth_next"] = _safe_url(request, request.META.get("HTTP_REFERER"))
    return redirect(oauth.auth_url(state))


@coach_required
@require_GET
def drive_callback(request):
    expected = request.session.pop(OAUTH_STATE_KEY, None)
    if request.GET.get("error"):
        messages.error(request, "Google Диск не подключён: доступ не разрешён")
        return _back(request)
    if not expected or not secrets.compare_digest(expected, request.GET.get("state") or ""):
        messages.error(request, "Ссылка подключения устарела — нажмите «Подключить» ещё раз")
        return _back(request)
    code = request.GET.get("code")
    if not code:
        messages.error(request, "Google Диск не подключён: Google не вернул код — попробуйте ещё раз")
        return _back(request)
    try:
        refresh_token = oauth.exchange_code(code)
    except oauth.OAuthError as exc:
        messages.error(request, exc.message)
        return _back(request)
    from . import crypto
    with transaction.atomic():
        DriveCredential.objects.all().delete()
        DriveFolder.objects.all().delete()
        DriveCredential.objects.create(refresh_token_encrypted=crypto.encrypt(refresh_token),
                                       connected_at=timeutil.now_local())
    log_action("подключили Google Диск")
    messages.success(request, "Google Диск подключён")
    return _back(request)


@coach_required
@require_POST
def drive_disconnect(request):
    was_connected = DriveCredential.objects.exists()
    with transaction.atomic():
        DriveCredential.objects.all().delete()
        DriveFolder.objects.all().delete()
    from django.core.cache import cache
    from .storage import QUOTA_CACHE_KEY
    cache.delete(QUOTA_CACHE_KEY)
    if was_connected:
        log_action("отключили Google Диск")
    messages.success(request, "Google Диск отключён")
    return _back_to_referer(request)
