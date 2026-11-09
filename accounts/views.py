from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.forms import PasswordChangeForm
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from core.htmx import hx_toast

from . import services
from .avatar import delete_avatar, save_avatar
from .decorators import client_required, coach_required, role_home
from .forms import AvatarForm, ClientDataForm, LoginForm, NewClientForm
from .models import ClientProfile, LessonType, User

NOTIFY_TOGGLES = [
    ("notify_telegram", "Дублировать в Telegram", "Все уведомления придут и в бот"),
    ("notify_lesson_reminder", "Напоминать о тренировке", "Накануне вечером"),
    ("notify_new_slots", "Новая запись открыта", "Когда инструктор создаёт тренировки"),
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


def _settings_context(request, **extra):
    profile = client_profile(request.user)
    ctx = {
        "toggles": [toggle_row(profile, f) for f in NOTIFY_FIELDS],
        "coach": services.get_coach(),
        "password_form": PasswordChangeForm(request.user),
        "avatar_error": None,
        **_remind_ctx(profile),
    }
    ctx.update(extra)
    return ctx


def _is_htmx(request) -> bool:
    return bool(request.headers.get("HX-Request"))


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
        if not _is_htmx(request):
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
        if not _is_htmx(request):
            messages.error(request, str(exc))
            return render(request, "accounts/settings.html", _settings_context(request), status=400)
        resp = render(request, "accounts/partials/remind_times.html", _remind_ctx(profile), status=400)
        return hx_toast(resp, str(exc))
    if not _is_htmx(request):
        if toast:
            messages.success(request, toast)
        return redirect("client_settings")
    resp = render(request, "accounts/partials/remind_times.html", _remind_ctx(profile))
    return hx_toast(resp, toast) if toast else resp


@client_required
@require_POST
def client_password(request):
    """HTMX: смена пароля (старый + новый дважды); сессия сохраняется."""
    form = PasswordChangeForm(request.user, request.POST)
    saved = form.is_valid()
    if saved:
        form.save()
        update_session_auth_hash(request, form.user)
        form = PasswordChangeForm(request.user)
    response = render(request, "accounts/partials/password_form.html",
                      {"password_form": form, "password_saved": saved, "password_open": True})
    return hx_toast(response, "Пароль изменён") if saved else response


# ---------- клиенты у инструктора ----------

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
    return render(request, "coach/partials/credentials.html",
                  _credentials_ctx(user, password, "Новый пароль — отправьте данные клиенту"))


# ---------- настройки инструктора ----------

@coach_required
def coach_settings_page(request):
    """«Настройки» инструктора (макет 11): Google Диск и выход; профиль, пароль и уведомления — таск 04."""
    return render(request, "accounts/coach_settings.html", {"active_tab": "coach_settings_page"})
