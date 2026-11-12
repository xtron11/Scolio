from datetime import timedelta

from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods, require_POST

from core import timeutil
from core.grammar import dative_name, pronoun
from core.htmx import hx_toast, is_htmx
from core.phone import format_phone, wa_digits
from homework import services as homework_services
from homework.models import Homework
from notifications.services import log_action
from schedule import dates
from schedule import services as schedule_services
from schedule import views as schedule_views
from stats import services as stats_services

from . import services
from .avatar import delete_avatar, save_avatar
from .decorators import client_required, coach_required, role_home
from .forms import AvatarForm, ClientDataForm, ClientPasswordForm, CoachPasswordForm, CoachProfileForm, LoginForm, NewClientForm
from .models import ClientProfile, LessonType, User

NOTIFY_TOGGLES = [
    ("notify_telegram", "Дублировать в Telegram", "Все уведомления придут и в бот"),
    ("notify_lesson_reminder", "Напоминать о тренировке накануне", ""),
    ("notify_new_slots", "Сообщать о новых окнах", ""),
]
NOTIFY_FIELDS = tuple(f for f, _, _ in NOTIFY_TOGGLES)


def home(request):
    user = request.user
    if not user.is_authenticated:
        return redirect("login")
    return redirect(role_home(user))


def login_view(request):
    if request.user.is_authenticated:
        return redirect(role_home(request.user))
    form = LoginForm(request, data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        login(request, form.user)
        next_url = request.POST.get("next") or request.GET.get("next")
        if next_url and url_has_allowed_host_and_scheme(next_url, {request.get_host()}, request.is_secure()):
            return redirect(next_url)
        return redirect(role_home(form.user))
    return render(request, "accounts/login.html", {"form": form})


@require_POST
def logout_view(request):
    logout(request)
    return redirect("login")


# ---------- клиент: «Главная» ----------

def _countdown(start, now) -> str:
    """«Через 1 ч 40 мин» / «Через 25 мин» — до начала тренировки, минуты с округлением вверх."""
    minutes = max(1, -(-int((start - now).total_seconds()) // 60))
    return f"Через {dates.length(minutes)}"


def day_card(client) -> dict:
    """Карточка дня на Главной. kind: training | hw_done | hw_needed | none.
    Порядок как у баннера Записи: тренировка сегодня важнее домашки."""
    now = timeutil.now_local()
    today = now.date()
    card = {"greeting": f"Привет, {client.first_name}."}
    booking = schedule_services.active_booking_on(client, today)
    if booking is not None:
        start = timeutil.local_dt(booking.date, booking.slot.start_time)
        time_text = dates.hm(booking.slot.start_time)
        lead = f"Тренировка в {time_text}." if start <= now else f"{_countdown(start, now)}."
        return {**card, "kind": "training", "title": "Сегодня тренировка", "time": time_text,
                "text": f"{lead} Домашку сегодня присылать не нужно."}
    hw = Homework.objects.filter(client=client, date=today).first()
    if hw is not None:
        return {**card, "kind": "hw_done", "title": "Домашка на сегодня сдана",
                "status": hw.get_status_display(), "checked": hw.status == Homework.Status.CHECKED}
    if schedule_services.homework_required(client, today):
        return {**card, "kind": "hw_needed", "title": "Сегодня без тренировки",
                "headline": "Загрузите видео за сегодня", "text": "До 23:59 · длина до 5 минут"}
    return {**card, "kind": "none", "title": ""}


def streak_card(client, today) -> dict:
    """Карточка серии на Главной: «6 дней подряд» + подпись + 7 последних дней для столбиков."""
    current, best = stats_services.streak(client), stats_services.best_streak(client)
    week = stats_services.statuses(client, today - timedelta(days=6), today)
    return {
        "title": f"{current} {dates.plural(current, 'день', 'дня', 'дней')} подряд",
        "caption": stats_services.streak_caption(current, best),
        "bars": [{"status": status, "is_today": d == today} for d, status in week.items()],
    }


def last_note_card(client):
    """Последняя проверенная домашка с заметкой инструктора — или None."""
    hw = (Homework.objects.filter(client=client, status=Homework.Status.CHECKED).exclude(coach_note="")
          .order_by("-checked_at", "-date").first())
    if hw is None:
        return None
    coach = services.get_coach()
    return {
        "initials": coach.initials if coach else "И",
        "title": f"{coach.first_name if coach else 'Инструктор'} о видео за {dates.day_month(hw.date)}",
        "excerpt": homework_services.note_excerpt(hw.coach_note),
        "href": f"{reverse('client_homework')}#hw-{hw.pk}",
    }


@client_required
def client_home(request):
    client = request.user
    return render(request, "accounts/home.html", {
        "day": day_card(client),
        "streak": streak_card(client, timeutil.today()),
        "windows": schedule_views.home_windows(client),
        "note": last_note_card(client),
    })


# ---------- настройки клиента ----------

def client_profile(user) -> ClientProfile:
    profile, _ = ClientProfile.objects.get_or_create(user=user)
    return profile


def toggle_row(profile, field) -> dict:
    for f, title, sub in NOTIFY_TOGGLES:
        if f == field:
            return {"field": f, "title": title, "sub": sub, "on": getattr(profile, f)}
    raise KeyError(field)


def _remind_ctx(profile):
    return {"profile": profile, "remind_times": sorted(profile.remind_options or [])}


def joined_label(user) -> str:
    """«В Scolio с 2 сентября»; год — только если не текущий."""
    d = timezone.localtime(user.date_joined).date()
    text = f"В Scolio с {dates.day_month(d)}"
    return text if d.year == timeutil.today().year else f"{text} {d.year}"


def _settings_context(request, **extra):
    profile = client_profile(request.user)
    coach = services.get_coach()
    ctx = {
        # Telegram на экране — своя строка (макет 12), здесь только переключатели напоминаний
        "toggles": [toggle_row(profile, f) for f in NOTIFY_FIELDS if f != "notify_telegram"],
        "telegram": toggle_row(profile, "notify_telegram"),
        "coach": coach,
        "coach_wa": wa_digits(coach.phone) if coach else "",
        "joined": joined_label(request.user),
        "avatar_error": None,
        **_remind_ctx(profile),
    }
    ctx.update(extra)
    return ctx


@client_required
def client_settings(request):
    return render(request, "accounts/settings.html", _settings_context(request))


@client_required
@require_POST
def client_avatar(request):
    form = AvatarForm(request.POST, request.FILES)
    if not form.is_valid():
        ctx = _settings_context(request, avatar_error=form.errors["avatar"][0])
        return render(request, "accounts/settings.html", ctx, status=400)
    save_avatar(request.user, form.cleaned_data["avatar"])
    messages.success(request, "Фото обновлено")
    return redirect("client_settings")


@client_required
@require_POST
def client_avatar_delete(request):
    delete_avatar(request.user)
    messages.success(request, "Фото удалено")
    return redirect("client_settings")


@client_required
@require_POST
def client_notify_settings(request):
    """Сохраняется сразу. HTMX: переключатель (field + on, если включён — значение присваивается, не переворачивается),
    время напоминания из списка (remind_hw_at) или своё (remind_custom=ЧЧ:ММ). Без HTMX — возврат на настройки."""
    profile = client_profile(request.user)
    field = request.POST.get("field")
    if field in NOTIFY_FIELDS:
        setattr(profile, field, bool(request.POST.get("on")))
        profile.save(update_fields=[field])
        if not is_htmx(request):
            return redirect("client_settings")
        return render(request, "accounts/partials/notify_toggle.html",
                      {"t": toggle_row(profile, field), "profile": profile})
    toast = None
    try:
        if "remind_custom" in request.POST:
            selected, replaced = services.add_remind_time(profile, request.POST["remind_custom"])
            toast = f"Добавлено {selected} вместо {replaced}" if replaced else f"Напоминание в {selected}"
        elif "remind_hw_at" in request.POST:
            services.set_remind_time(profile, request.POST["remind_hw_at"])
        else:
            raise ValueError(services.BAD_REMIND_TIME)
    except ValueError as exc:
        if not is_htmx(request):
            messages.error(request, str(exc))
            return render(request, "accounts/settings.html", _settings_context(request), status=400)
        resp = render(request, "accounts/partials/remind_times.html", _remind_ctx(profile), status=400)
        return hx_toast(resp, str(exc))
    if not is_htmx(request):
        if toast:
            messages.success(request, toast)
        return redirect("client_settings")
    resp = render(request, "accounts/partials/remind_times.html", _remind_ctx(profile))
    return hx_toast(resp, toast) if toast else resp


PASSWORD_CHANGED = "Пароль изменён"


def password_hint(coach) -> str:
    """Подсказка под формой пароля: «… Напишите Алие — она сбросит его и пришлёт новый.»"""
    if coach is None:
        return "Забыли текущий пароль? Напишите инструктору — пароль сбросят и пришлют новый."
    return (f"Забыли текущий пароль? Напишите {dative_name(coach)} — {pronoun(coach)} "
            "сбросит его и пришлёт новый.")


@sensitive_post_parameters("old_password", "new_password1", "new_password2")
@client_required
@require_http_methods(["GET", "POST"])
def client_password(request):
    """GET — страница «Сменить пароль»; POST — смена (ClientPasswordForm): успех — сессия сохраняется,
    возврат в Настройки с тостом; ошибки — та же страница (400), введённые пароли не возвращаются."""
    form = ClientPasswordForm(request.user, request.POST if request.method == "POST" else None)
    if form.is_bound:
        if form.is_valid():
            form.save()
            update_session_auth_hash(request, form.user)
            messages.success(request, PASSWORD_CHANGED)
            return redirect("client_settings")
    return render(request, "accounts/password.html",
                  {"form": form, "hint": password_hint(services.get_coach())},
                  status=400 if form.is_bound else 200)


# ---------- клиенты у инструктора ----------

def lesson_word(lesson_type) -> str:
    """Тип занятий в строке «Мои действия»: «индивидуальные» / «группа»."""
    return "группа" if lesson_type == LessonType.GROUP else "индивидуальные"


def _client_form_ctx(form):
    return {"form": form, "lesson_types": LessonType.choices, "password_alphabet": services.PASSWORD_ALPHABET}


def _credentials_ctx(user, password, title):
    text = services.credentials_text(user, password)
    return {"client": user, "password": password, "credentials": text,
            "wa_link": services.whatsapp_link(user.phone, text), "done_title": title}


@coach_required
@require_POST
def coach_client_create(request):
    """HTMX-фрагмент внутри шторки «Добавить клиента»: форма с ошибками или текст доступа."""
    form = NewClientForm(request.POST)
    if not form.is_valid():
        return render(request, "coach/partials/client_form.html", _client_form_ctx(form))
    data = form.cleaned_data
    user = services.create_client(data["first_name"], data["last_name"], data["phone"],
                                  data["lesson_type"], data["password"])
    log_action(f"добавили клиента {user.display_name} ({lesson_word(data['lesson_type'])})",
               reverse("coach_client_edit", args=[user.pk]))
    return render(request, "coach/partials/credentials.html",
                  _credentials_ctx(user, data["password"], "Аккаунт создан — отправьте данные клиенту"))


def _client_or_404(pk):
    user = get_object_or_404(User, pk=pk)
    if not user.is_client:
        raise Http404
    return user


@coach_required
def coach_client_edit(request, pk):
    user = _client_or_404(pk)
    profile = client_profile(user)
    if request.method == "POST":
        form = ClientDataForm(request.POST, instance=user)
        if form.is_valid():
            data = form.cleaned_data
            user.last_name = data["last_name"].strip()
            user.first_name = data["first_name"].strip()
            user.phone = data["phone"]
            user.save(update_fields=["last_name", "first_name", "phone"])
            profile.lesson_type = data["lesson_type"]
            profile.save(update_fields=["lesson_type"])
            log_action(f"изменили данные клиента {user.display_name}", reverse("coach_client_edit", args=[user.pk]))
            messages.success(request, "Данные клиента сохранены")
            return redirect("coach_client_edit", pk=user.pk)
    else:
        form = ClientDataForm(instance=user, initial={
            "last_name": user.last_name, "first_name": user.first_name,
            "phone": user.phone, "lesson_type": profile.lesson_type,
        })
    ctx = _client_form_ctx(form)
    ctx.update({"client": user, "profile": profile, "active_tab": "coach_clients"})
    return render(request, "coach/client_edit.html", ctx)


@coach_required
@require_POST
def coach_client_reset_password(request, pk):
    user = _client_or_404(pk)
    password = services.set_new_password(user)
    log_action(f"сбросили пароль клиенту {user.display_name}", reverse("coach_client_edit", args=[user.pk]))
    return render(request, "coach/partials/credentials.html",
                  _credentials_ctx(user, password, "Новый пароль — отправьте данные клиенту"))




# ---------- настройки инструктора ----------

COACH_TOGGLES = [
    ("notify_telegram", "Дублировать в Telegram", "Все уведомления придут и в бот"),
    ("notify_client_booked", "Клиент записался", "Сразу, как только кто-то занял окно"),
    ("notify_client_cancelled", "Клиент отменил запись", "Чтобы успеть предложить время другому"),
    ("notify_hw_uploaded", "Клиент загрузил ДЗ", "По каждому видео (иначе — только в сводке)"),
]
COACH_FIELDS = tuple(f for f, _, _ in COACH_TOGGLES)
PROFILE_SAVED = "Профиль сохранён"
PASSWORD_SAVED = "Пароль изменён"


def coach_toggle_row(cs, field) -> dict:
    for f, title, sub in COACH_TOGGLES:
        if f == field:
            return {"field": f, "title": title, "sub": sub, "on": getattr(cs, f)}
    raise KeyError(field)


def _morning_ctx(cs) -> dict:
    return {"morning_at": cs.morning_summary_at, "morning_times": sorted(cs.morning_options or [])}


def _profile_initial(user) -> dict:
    return {"last_name": user.last_name, "first_name": user.first_name, "phone": format_phone(user.phone)}


def _coach_settings_context(request, **extra) -> dict:
    cs = services.coach_settings(request.user)
    ctx = {
        "active_tab": "coach_settings_page",
        "coach_settings": cs,
        "toggles": [coach_toggle_row(cs, f) for f in COACH_FIELDS],
        "profile_form": CoachProfileForm(initial=_profile_initial(request.user)),
        "password_form": CoachPasswordForm(request.user),
        "avatar_error": None,
        **_morning_ctx(cs),
    }
    ctx.update(extra)
    return ctx


@coach_required
def coach_settings_page(request):
    """«Настройки» инструктора (макет 11): профиль, пароль, уведомления и сводка, Google Диск, выход."""
    return render(request, "accounts/coach_settings.html", _coach_settings_context(request))


@coach_required
@require_POST
def coach_profile_save(request):
    """Фамилия, имя, телефон-логин. HTMX — фрагмент формы (с ошибками полей или тостом); сессия остаётся."""
    user = request.user
    form = CoachProfileForm(request.POST)
    saved = False
    if form.is_valid():
        data = form.cleaned_data
        try:
            services.update_coach_profile(user, data["first_name"], data["last_name"], data["phone"])
        except ValueError as exc:
            form.add_error("phone", str(exc))
        else:
            saved = True
    if saved:
        log_action("обновили профиль")
        form = CoachProfileForm(initial=_profile_initial(user))
    if not is_htmx(request):
        if saved:
            messages.success(request, PROFILE_SAVED)
            return redirect("coach_settings_page")
        ctx = _coach_settings_context(request, profile_form=form)
        return render(request, "accounts/coach_settings.html", ctx, status=400)
    resp = render(request, "accounts/partials/coach_profile_form.html", {"profile_form": form})
    return hx_toast(resp, PROFILE_SAVED) if saved else resp


@coach_required
@require_POST
def coach_avatar(request):
    form = AvatarForm(request.POST, request.FILES)
    if not form.is_valid():
        ctx = _coach_settings_context(request, avatar_error=form.errors["avatar"][0])
        return render(request, "accounts/coach_settings.html", ctx, status=400)
    save_avatar(request.user, form.cleaned_data["avatar"])
    log_action("обновили фото")
    messages.success(request, "Фото обновлено")
    return redirect("coach_settings_page")


@coach_required
@require_POST
def coach_avatar_delete(request):
    if request.user.avatar:
        delete_avatar(request.user)
        log_action("удалили фото")
    messages.success(request, "Фото удалено")
    return redirect("coach_settings_page")


@coach_required
@require_POST
def coach_password(request):
    """«Текущий» + «Новый»; неверный текущий — ошибка поля; сессия сохраняется."""
    form = CoachPasswordForm(request.user, request.POST)
    saved = form.is_valid()
    if saved:
        form.save()
        update_session_auth_hash(request, form.user)
        log_action("сменили пароль")
        form = CoachPasswordForm(request.user)
    if not is_htmx(request):
        if saved:
            messages.success(request, PASSWORD_SAVED)
            return redirect("coach_settings_page")
        ctx = _coach_settings_context(request, password_form=form)
        return render(request, "accounts/coach_settings.html", ctx, status=400)
    resp = render(request, "accounts/partials/coach_password_form.html",
                  {"password_form": form, "password_saved": saved})
    return hx_toast(resp, PASSWORD_SAVED) if saved else resp


@coach_required
@require_POST
def coach_notify_settings(request):
    """Переключатель (field + on, если включён — значение присваивается) или время утренней сводки:
    из списка (morning_summary_at) или своё (morning_custom=ЧЧ:ММ) — как напоминание клиента.
    Сохраняется сразу; HTMX — фрагмент, без HTMX — возврат на настройки."""
    cs = services.coach_settings(request.user)
    field = request.POST.get("field")
    if field in COACH_FIELDS:
        value = bool(request.POST.get("on"))
        if getattr(cs, field) != value:
            setattr(cs, field, value)
            cs.save(update_fields=[field])
            row = coach_toggle_row(cs, field)
            log_action(f"{'включили' if value else 'выключили'} «{row['title']}»")
        if not is_htmx(request):
            return redirect("coach_settings_page")
        return render(request, "accounts/partials/notify_toggle.html",
                      {"t": coach_toggle_row(cs, field), "profile": cs,
                       "toggle_action": reverse("coach_notify_settings")})
    before = cs.morning_summary_at
    toast = None
    try:
        if "morning_custom" in request.POST:
            selected, replaced = services.add_morning_time(cs, request.POST["morning_custom"])
            toast = f"Добавлено {selected} вместо {replaced}" if replaced else f"Сводка в {selected}"
        elif "morning_summary_at" in request.POST:
            services.set_morning_time(cs, request.POST["morning_summary_at"])
        else:
            raise ValueError(services.BAD_REMIND_TIME)
    except ValueError as exc:
        if not is_htmx(request):
            messages.error(request, str(exc))
            return redirect("coach_settings_page")
        resp = render(request, "accounts/partials/morning_times.html", _morning_ctx(cs), status=400)
        return hx_toast(resp, str(exc))
    at = cs.morning_summary_at
    if at != before:
        log_action("утренняя сводка — выключена" if at == services.REMIND_OFF else f"утренняя сводка — в {at}")
    if not is_htmx(request):
        if toast:
            messages.success(request, toast)
        return redirect("coach_settings_page")
    resp = render(request, "accounts/partials/morning_times.html", _morning_ctx(cs))
    return hx_toast(resp, toast) if toast else resp
