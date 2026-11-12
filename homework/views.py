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
from accounts.models import User
from accounts.services import get_coach
from core import timeutil
from core.grammar import genitive_name, verb
from core.htmx import hx_toast, is_htmx
from notifications.services import log_action
from schedule import services as schedule_services
from schedule.dates import day_full, day_month, hm
from schedule.dates import plural as schedule_plural
from stats import services as stats_services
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


# ---------- клиент: «Домашки» ----------

def _history(client, today) -> list:
    since = today - timedelta(days=HISTORY_DAYS)
    hws = list(Homework.objects.filter(client=client, date__gte=since, date__lte=today))
    hw_dates = {h.date for h in hws}
    items = []
    for h in hws:
        checked = h.status == Homework.Status.CHECKED
        items.append({
            "id": f"hw-{h.pk}", "date": h.date, "label": day_full(h.date), "kind": "ok" if checked else "wait",
            "status": "Проверено" if checked else "На проверке",
            "meta": duration_label(h.duration_sec),
            "video_url": reverse("homework_video", args=[h.pk]), "note": h.coach_note,
            "pk": h.pk, "sheet_id": f"hw-delete-{h.pk}",
            "can_delete": not checked, "can_replace": not checked and h.date == today,
        })
    trainings = (Booking.objects.filter(client=client, status=Booking.Status.ACTIVE, date__gte=since, date__lt=today)
                 .exclude(date__in=hw_dates))
    for b in trainings:
        items.append({
            "id": f"day-{b.date.isoformat()}", "date": b.date, "label": day_full(b.date), "kind": "train",
            "status": "Тренировка", "meta": "", "video_url": "", "note": "",
        })
    items.sort(key=lambda i: i["date"], reverse=True)
    return items


@client_required
def client_homework(request):
    now = timeutil.now_local()
    today = now.date()
    client = request.user
    today_hw = Homework.objects.filter(client=client, date=today).first()
    booking = schedule_services.active_booking_on(client, today)
    backend = get_storage()
    coach = get_coach()
    context = {
        "today_hw": today_hw,
        "training_time": hm(booking.slot.start_time) if booking and not today_hw else None,
        "upload_available": backend is not None,
        "unavailable_text": services.UNAVAILABLE,
        "coach_initials": coach.initials if coach else "И",
        "history": _history(client, today),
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


# ---------- инструктор: «Домашки» (проверка ДЗ) ----------

CHECKED_PAGE = 30
CHECKED_TOAST_EDIT = "Заметка сохранена"
WEEKDAY_ACC = ["понедельник", "вторник", "среду", "четверг", "пятницу", "субботу", "воскресенье"]
MONTH_SHORT = ["янв", "февр", "мар", "апр", "мая", "июн", "июл", "авг", "сент", "окт", "нояб", "дек"]


def for_day(d, today) -> str:
    """«за сегодня» / «за воскресенье» (до недели назад) / «за 7 ноября»."""
    if d == today:
        return "за сегодня"
    if 0 < (today - d).days < 7:
        return f"за {WEEKDAY_ACC[d.weekday()]}"
    return f"за {day_month(d)}"


def ago(dt, now) -> str:
    """«12 мин назад» / «час назад» / «5 часов назад» / «вчера» / «2 дня назад»."""
    local = dt.astimezone(now.tzinfo)
    minutes = int((now - local).total_seconds() // 60)
    if minutes < 1:
        return "только что"
    if minutes < 60:
        return f"{minutes} мин назад"
    if minutes < 120:
        return "час назад"
    days = (now.date() - local.date()).days
    if days == 0:
        hours = minutes // 60
        return f"{hours} {schedule_plural(hours, 'час', 'часа', 'часов')} назад"
    if days == 1:
        return "вчера"
    return f"{days} {schedule_plural(days, 'день', 'дня', 'дней')} назад"


def day_badge(dt, today) -> str:
    """Метка дня в «Проверенных»: «сегодня» / «вчера» / «7 нояб»."""
    d = dt.astimezone(timeutil.now_local().tzinfo).date()
    if d == today:
        return "сегодня"
    if d == today - timedelta(days=1):
        return "вчера"
    return f"{d.day} {MONTH_SHORT[d.month - 1]}"


def _ids(raw) -> list:
    """«3,5,7» → [3, 5, 7]; мусор и повторы отбрасываются."""
    out = []
    for part in (raw or "").split(","):
        n = _int(part.strip())
        if n is not None and n not in out:
            out.append(n)
    return out


def _run_url(skip, done) -> str:
    url = reverse("coach_review") + "?run=1"
    if skip:
        url += "&skip=" + ",".join(str(n) for n in skip)
    if done:
        url += f"&done={done}"
    return url


def _pending_newest_first() -> list:
    return list(reversed(list(services.pending_queue())))


def _queue(request):
    now = timeutil.now_local()
    pending = _pending_newest_first()
    rows = [{"hw": h, "name": h.client.display_name, "len": duration_label(h.duration_sec),
             "when": f"{for_day(h.date, now.date())} · {ago(h.uploaded_at, now)}"} for h in pending]
    return render(request, "homework/coach_review.html", {"section": "pending", "pending_count": len(pending), "rows": rows})


def _checked(request):
    now = timeutil.now_local()
    client = None
    client_id = _int(request.GET.get("client"))
    if client_id is not None:
        client = User.objects.filter(pk=client_id, role=User.Role.CLIENT).first()
    offset = max(_int(request.GET.get("offset")) or 0, 0)
    items = list(services.checked_list(client, CHECKED_PAGE + 1, offset))
    more = len(items) > CHECKED_PAGE
    rows = [{"hw": h, "name": h.client.display_name, "len": duration_label(h.duration_sec),
             "note": services.note_preview(h.coach_note), "day": day_badge(h.checked_at or h.uploaded_at, now.date())}
            for h in items[:CHECKED_PAGE]]
    more_url = ""
    if more:
        more_url = reverse("coach_review") + f"?tab=checked&offset={offset + CHECKED_PAGE}"
        if client is not None:
            more_url += f"&client={client.pk}"
    context = {"section": "checked", "rows": rows, "more_url": more_url, "only_client": client}
    if is_htmx(request) and offset:
        return render(request, "homework/partials/checked_rows.html", context)
    context["pending_count"] = Homework.objects.filter(status=Homework.Status.PENDING).count()
    return render(request, "homework/coach_review.html", context)


def _video_context(hw, now) -> dict:
    client = hw.client
    prev = services.previous_note(hw)
    prev_day = (prev.checked_at or prev.uploaded_at).astimezone(now.tzinfo).date() if prev else None
    return {
        "hw": hw, "client": client, "name": client.display_name, "initials": client.initials,
        "first_name": client.first_name, "for_name": genitive_name(client),
        "len": duration_label(hw.duration_sec), "video_url": reverse("homework_video", args=[hw.pk]),
        "is_checked": hw.status == Homework.Status.CHECKED,
        "for_day": for_day(hw.date, now.date()), "sent_ago": ago(hw.uploaded_at, now),
        "sent_verb": verb(client, "прислал", "прислала"),
        "prev_note": prev.coach_note if prev else "", "prev_day": day_month(prev_day) if prev else "",
        "quick_phrases": QUICK_PHRASES,
    }


def _single(request, hw):
    context = _video_context(hw, timeutil.now_local())
    context["back_url"] = reverse("coach_review") + ("?tab=checked" if context["is_checked"] else "")
    return render(request, "homework/review_video.html", context)


def _run(request):
    now = timeutil.now_local()
    skip = _ids(request.GET.get("skip"))
    done = max(_int(request.GET.get("done")) or 0, 0)
    pending = _pending_newest_first()
    pending_ids = {h.pk for h in pending}
    skip = [n for n in skip if n in pending_ids]
    queue = [h for h in pending if h.pk not in skip]
    if not queue:
        if done:
            text = f"Проверено {done}"
            if skip:
                text += f", пропущено {len(skip)} — они остались в очереди"
            text += ". Клиенты получили ваши заметки."
        else:
            text = "Новых видео пока нет."
        return render(request, "homework/review_finish.html", {
            "summary": text, "restart_url": _run_url([], 0) if skip else ""})
    cur, nxt = queue[0], (queue[1] if len(queue) > 1 else None)
    total = done + len(pending)
    position = done + len(skip) + 1
    segments = (["done"] * done + ["skip"] * len(skip) + ["cur"] + ["todo"] * (total - position))[:total]
    context = _video_context(cur, now)
    streak = stats_services.streak(cur.client)
    context.update({
        "run": True, "skip": ",".join(str(n) for n in skip), "done": done, "counter": f"Видео {position} из {total}",
        "segments": segments, "back_url": reverse("coach_review"),
        "streak_line": f"ДЗ {context['for_day']} · серия {streak} " + schedule_plural(streak, "день", "дня", "дней"),
        "skip_url": _run_url(skip + [cur.pk], done),
        "next_line": (f"Следующее: {nxt.client.display_name}, {duration_label(nxt.duration_sec)}" if nxt
                      else "Это последнее видео в очереди"),
        "approve_label": "Проверено, дальше" if nxt else "Проверено, завершить",
    })
    return render(request, "homework/review_video.html", context)


@coach_required
@require_GET
def coach_review(request):
    """Домашки: очередь (по умолчанию), `?tab=checked[&client=<pk>&offset=<n>]`, одно видео `?hw=<pk>`,
    проверка подряд `?run=1[&skip=<id,id>&done=<n>]` — состояние прохода только в адресе."""
    hw_id = _int(request.GET.get("hw"))
    if hw_id is not None:
        hw = Homework.objects.select_related("client", "client__profile").filter(pk=hw_id).first()
        if hw is not None:
            return _single(request, hw)
    if request.GET.get("run") == "1":
        return _run(request)
    if request.GET.get("tab") == "checked":
        return _checked(request)
    return _queue(request)


@coach_required
@require_POST
def coach_review_check(request):
    """«Проверено»: впервые — check_homework + уведомление клиенту; повторно — правка заметки без уведомления.
    Поля run/skip/done продолжают проход «Проверять подряд»; иначе возврат к списку."""
    hw_id = _int(request.POST.get("hw"))
    if hw_id is None:
        raise Http404
    existing = Homework.objects.select_related("client").filter(pk=hw_id).first()
    was_pending = existing is not None and existing.status == Homework.Status.PENDING
    was_checked = existing is not None and existing.status == Homework.Status.CHECKED
    note = request.POST.get("note", "")
    ok, advanced = True, False
    try:
        if was_checked:
            hw = services.update_note(hw_id, note)
            toast = CHECKED_TOAST_EDIT
            if existing.coach_note != hw.coach_note:
                log_action(f"поправили заметку к ДЗ клиента {hw.client.display_name}")
        else:
            hw = services.check_homework(hw_id, note)
            toast, advanced = services.CHECKED_TOAST, was_pending
            if was_pending:
                log_action(f"проверили ДЗ клиента {hw.client.display_name}"
                           + (" и оставили заметку" if hw.coach_note else ""))
    except services.HomeworkError as exc:  # клиент удалил видео, пока его смотрели
        toast, ok = exc.message, False
    if request.POST.get("run") == "1":
        done = max(_int(request.POST.get("done")) or 0, 0) + int(advanced)
        next_url = _run_url(_ids(request.POST.get("skip")), done)
    else:
        next_url = reverse("coach_review") + ("?tab=checked" if was_checked else "")
    (messages.success if ok else messages.error)(request, toast)
    if is_htmx(request):
        resp = HttpResponse(status=200)
        resp["HX-Redirect"] = next_url
        return hx_toast(resp, toast)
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
