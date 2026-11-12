from datetime import date, timedelta

from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from core import timeutil
from core.grammar import accusative_name, dative_name, is_female, pronoun, verb
from core.htmx import hx_toast, is_htmx
from core.phone import format_phone, wa_digits
from homework import services as homework_services
from homework.models import Homework
from notifications.services import log_action
from schedule import dates
from schedule import services as schedule_services
from schedule.models import Booking, Slot
from schedule import views as schedule_views
from stats import services as stats_services

from . import services
from .avatar import delete_avatar, save_avatar
from .decorators import client_required, coach_required, role_home
from .forms import AvatarForm, ClientEditForm, ClientPasswordForm, CoachPasswordForm, CoachProfileForm, LoginForm, NewClientForm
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


# ---------- клиенты у инструктора: карточка, правка, добавление, текст доступа, «Записать» ----------

ACCESS_KEY = "client_access"  # пароль ждёт одного показа на экране «Клиент добавлен» (только в сессии)
BOOK_DAYS = 6
DONE_TOAST = "Готово — клиент получит уведомление"


def lesson_word(lesson_type) -> str:
    """Тип занятий в строке «Мои действия»: «индивидуальные» / «группа»."""
    return "группа" if lesson_type == LessonType.GROUP else "индивидуальные"


def _client_or_404(pk):
    user = get_object_or_404(User.objects.select_related("profile"), pk=pk)
    if not user.is_client:
        raise Http404
    return user


def _genitive_name(user) -> str:
    """«Открыть карточку Ержана / Алии / Ольги / Асель»: у мужских — как винительный, у женских на -а/-я — -ы/-и."""
    name = (user.first_name or "").strip()
    if not is_female(user):
        return accusative_name(user)
    low = name.lower()
    if low.endswith("я") or (low.endswith("а") and len(low) > 1 and low[-2] in "гкхжшщч"):
        return name[:-1] + "и"
    if low.endswith("а"):
        return name[:-1] + "ы"
    return name


def _remember_access(request, user, password, reset):
    """Пароль — в сессию до первого показа: в адрес, ленту и логи он не попадает."""
    request.session[ACCESS_KEY] = {"pk": user.pk, "password": password, "reset": reset}


def _form_ctx(form, **extra):
    return {"form": form, "lesson_types": [(LessonType.INDIVIDUAL, "Индивидуальные"), (LessonType.GROUP, "Группа (до 2)")],
            "password_alphabet": services.PASSWORD_ALPHABET, "active_tab": "coach_clients", **extra}


@coach_required
@sensitive_post_parameters("password")
@require_http_methods(["GET", "POST"])
def coach_client_create(request):
    """«Новый клиент» (K-add): пароль сгенерирован заранее; после создания — экран с готовым сообщением (K-added)."""
    if request.method == "POST":
        form = NewClientForm(request.POST)
        if form.is_valid():
            data = form.cleaned_data
            user = services.create_client(data["first_name"], data["last_name"], data["phone"],
                                          data["lesson_type"], data["password"])
            log_action(f"добавили клиента {user.display_name} ({lesson_word(data['lesson_type'])})",
                       reverse("coach_client_card", args=[user.pk]))
            _remember_access(request, user, data["password"], reset=False)
            return redirect("coach_client_added", pk=user.pk)
    else:
        form = NewClientForm(initial={"password": services.generate_password(), "lesson_type": LessonType.INDIVIDUAL})
    return render(request, "coach/client_add.html", _form_ctx(form))


@coach_required
@never_cache
@require_GET
def coach_client_added(request, pk):
    """«<Асель> добавлена» (K-added) / новый пароль: текст доступа показывается один раз — сразу после
    создания или смены пароля. Повторный заход по ссылке ведёт в карточку."""
    user = _client_or_404(pk)
    access = request.session.get(ACCESS_KEY)
    if not access or access.get("pk") != user.pk:
        return redirect("coach_client_card", pk=user.pk)
    del request.session[ACCESS_KEY]
    reset = bool(access.get("reset"))
    text = services.credentials_text(user, access["password"], reset=reset)
    title = "Пароль изменён" if reset else f"{user.first_name} {verb(user, 'добавлен', 'добавлена')}"
    return render(request, "coach/client_added.html", {
        "client": user, "title": title, "credentials": text,
        "lead": f"Отправьте {verb(user, 'ему', 'ей')} логин и пароль — вот готовое сообщение.",
        "wa_link": services.whatsapp_link(user.phone, text), "card_name": _genitive_name(user),
        "active_tab": "coach_clients",
    })


def _month(raw, client) -> date:
    first, last = stats_services.card_months(client)
    try:
        year, month = (int(part) for part in str(raw).split("-"))
        chosen = date(year, month, 1)
    except (TypeError, ValueError):
        chosen = timeutil.today().replace(day=1)
    return min(max(chosen, first), last)


def _card_ctx(user, raw_month=None) -> dict:
    card = stats_services.client_card(user, _month(raw_month, user))
    return {"client": user, "card": card, "phone": format_phone(user.phone),
            "wa_link": f"https://wa.me/{wa_digits(user.phone)}",
            "prev_month": card["prev_month"] and f"{card['prev_month']:%Y-%m}",
            "next_month": card["next_month"] and f"{card['next_month']:%Y-%m}",
            "group": stats_services.lesson_type_of(user) == LessonType.GROUP, "active_tab": "coach_clients"}


@coach_required
@require_GET
def coach_client_card(request, pk):
    """Карточка клиента (K-profile): шапка, «Записать», «WhatsApp», плитки месяца, календарь ?month=YYYY-MM,
    подробности выбранного дня, последние домашки."""
    user = _client_or_404(pk)
    return render(request, "coach/client_card.html", _card_ctx(user, request.GET.get("month")))


def _next_booking_label(user, today) -> str:
    booking = (Booking.objects.filter(client=user, status=Booking.Status.ACTIVE, date__gte=today)
               .select_related("slot").order_by("date", "slot__start_time").first())
    if booking is None:
        return "записей нет"
    t = dates.hm(booking.slot.start_time)
    if booking.date == today:
        return f"ближайшая запись — сегодня, {t}"
    if booking.date == today + timedelta(days=1):
        return f"ближайшая запись — завтра, {t}"
    return f"ближайшая запись — {dates.slot_when(booking.slot)}"


def _book_ctx(user, raw_day=None, raw_slot=None, error="") -> dict:
    """Шторка «Записать <Ержана>» (K-book): ближайшие дни с окнами, время — только окна типа клиента."""
    today = timeutil.today()
    group = stats_services.lesson_type_of(user) == LessonType.GROUP
    with_slots = sorted(set(Slot.objects.filter(
        date__range=(today, today + timedelta(days=schedule_services.MOVE_DAYS_AHEAD))).values_list("date", flat=True)))
    days = []
    for d in with_slots[:BOOK_DAYS]:
        slots = schedule_services.bookable_slots_for(user, d)
        days.append({"date": d, "iso": d.isoformat(), "wd": dates.WEEKDAYS_SHORT[d.weekday()], "n": d.day,
                     "slots": slots, "off": not slots, "count": f"{len(slots)} окн." if slots else "нет",
                     "aria": dates.day_full(d).lower() + ("" if slots else ", нет свободных окон")})
    try:
        chosen = date.fromisoformat(raw_day or "")
    except ValueError:
        chosen = None
    active = [d for d in days if not d["off"]]
    selected = next((d for d in active if d["date"] == chosen), active[0] if active else None)
    times, slot = [], None
    if selected is not None:
        for s in selected["slots"]:
            free = ("свободно" if not group
                    else f"{s.free_places} {dates.plural(s.free_places, 'место', 'места', 'мест')}")
            times.append({"slot": s, "pk": s.pk, "time": dates.hm(s.start_time), "free": free})
        slot = next((x for x in times if str(x["pk"]) == str(raw_slot)), times[0] if times else None)
    for d in days:
        d["selected"] = selected is not None and d["date"] == selected["date"]
    for x in times:
        x["selected"] = x is slot
    cta = ""
    if slot is not None:
        cta = f"Записать на {dates.weekday_short_lower(selected['date'])} {selected['date'].day}, {slot['time']}"
    return {"client": user, "name_acc": accusative_name(user),
            "sub": f"{'Группа' if group else 'Индивидуальные'} · {_next_booking_label(user, today)}",
            "hint": "только групповые окна" if group else "только индивидуальные окна",
            "days": days, "times": times, "slot": slot, "cta": cta, "error": error}


@coach_required
@require_http_methods(["GET", "POST"])
def coach_client_book(request, pk):
    """«Записать» из карточки (K-book). GET ?day=&slot= — шторка (HTMX — только содержимое, иначе карточка с
    открытой шторкой); POST slot — schedule.services.coach_book, затем в карточку."""
    user = _client_or_404(pk)
    if request.method == "POST":
        try:
            booking = schedule_services.coach_book(user.pk, request.POST.get("slot"))
        except schedule_services.BookingError as e:
            if is_htmx(request):
                return render(request, "coach/partials/book_sheet.html", _book_ctx(user, error=e.message))
            messages.error(request, e.message)
            return redirect("coach_client_card", pk=user.pk)
        log_action(f"записали клиента {user.display_name} на {dates.slot_when(booking.slot)}",
                   f"{reverse('coach_today')}?day={booking.date.isoformat()}")
        messages.success(request, DONE_TOAST)
        if is_htmx(request):
            response = HttpResponse(status=204)
            response["HX-Redirect"] = reverse("coach_client_card", args=[user.pk])
            return response
        return redirect("coach_client_card", pk=user.pk)
    ctx = _book_ctx(user, request.GET.get("day"), request.GET.get("slot"))
    if is_htmx(request):
        return render(request, "coach/partials/book_sheet.html", ctx)
    return render(request, "coach/client_card.html", {**_card_ctx(user), **ctx, "book": True})


@coach_required
@sensitive_post_parameters("new_password")
@require_http_methods(["GET", "POST"])
def coach_client_edit(request, pk):
    """«Данные клиента» (K-edit): ФИО, телефон, тип (смена — уведомление клиенту), новый пароль
    (пусто — не менять; задан — экран с текстом доступа)."""
    user = _client_or_404(pk)
    profile = client_profile(user)
    if request.method == "POST":
        form = ClientEditForm(request.POST, instance=user)
        if form.is_valid():
            data = form.cleaned_data
            user.last_name = data["last_name"].strip()
            user.first_name = data["first_name"].strip()
            user.phone = data["phone"]
            user.save(update_fields=["last_name", "first_name", "phone"])
            card = reverse("coach_client_card", args=[user.pk])
            log_action(f"изменили данные клиента {user.display_name}", card)
            if services.change_lesson_type(user, data["lesson_type"]):
                log_action(f"перевели клиента {user.display_name} "
                           + ("в группу" if data["lesson_type"] == LessonType.GROUP else "на индивидуальные"), card)
            password = data["new_password"]
            if password:
                user.set_password(password)
                user.save(update_fields=["password"])
                log_action(f"сменили пароль клиенту {user.display_name}", card)
                _remember_access(request, user, password, reset=True)
                return redirect("coach_client_added", pk=user.pk)
            messages.success(request, "Данные клиента сохранены")
            return redirect("coach_client_card", pk=user.pk)
    else:
        form = ClientEditForm(instance=user, initial={
            "last_name": user.last_name, "first_name": user.first_name,
            "phone": format_phone(user.phone), "lesson_type": profile.lesson_type,
        })
    return render(request, "coach/client_edit.html", _form_ctx(form, client=user))


@coach_required
@require_POST
def coach_client_reset_password(request, pk):
    """Прежний «Сбросить пароль»: новый случайный пароль и экран с текстом доступа (как «Новый пароль» в K-edit)."""
    user = _client_or_404(pk)
    password = services.set_new_password(user)
    log_action(f"сбросили пароль клиенту {user.display_name}", reverse("coach_client_card", args=[user.pk]))
    _remember_access(request, user, password, reset=True)
    return redirect("coach_client_added", pk=user.pk)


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


def coach_joined_label(user) -> str:
    """«В Scolio с 2 сентября 2026»."""
    d = timezone.localtime(user.date_joined).date()
    return f"В Scolio с {dates.day_month(d)} {d.year}"


def _coach_settings_context(request, **extra) -> dict:
    cs = services.coach_settings(request.user)
    ctx = {
        "active_tab": "coach_settings_page",
        "coach_settings": cs,
        "toggles": [coach_toggle_row(cs, f) for f in COACH_FIELDS],
        "joined": coach_joined_label(request.user),
        **_morning_ctx(cs),
    }
    ctx.update(extra)
    return ctx


@coach_required
def coach_settings_page(request):
    """«Настройки» инструктора (CS-settings): профиль, уведомления и сводка, Google Диск, пароль, выход."""
    return render(request, "accounts/coach_settings.html", _coach_settings_context(request))


def _profile_edit_response(request, form=None, avatar_error=None, status=200):
    ctx = {"profile_form": form or CoachProfileForm(initial=_profile_initial(request.user)),
           "avatar_error": avatar_error, "active_tab": "coach_settings_page"}
    return render(request, "accounts/coach_profile_edit.html", ctx, status=status)


@coach_required
@require_GET
def coach_profile_edit(request):
    """«Профиль» (CS-profile-edit): фото, фамилия, имя, телефон-логин."""
    return _profile_edit_response(request)


@coach_required
@require_POST
def coach_profile_save(request):
    """Фамилия, имя, телефон-логин. Успех — в настройки с тостом; ошибки — тот же экран (400); сессия остаётся."""
    user = request.user
    form = CoachProfileForm(request.POST)
    if form.is_valid():
        data = form.cleaned_data
        try:
            services.update_coach_profile(user, data["first_name"], data["last_name"], data["phone"])
        except ValueError as exc:
            form.add_error("phone", str(exc))
        else:
            log_action("обновили профиль")
            messages.success(request, PROFILE_SAVED)
            return redirect("coach_settings_page")
    return _profile_edit_response(request, form, status=400)


@coach_required
@require_POST
def coach_avatar(request):
    form = AvatarForm(request.POST, request.FILES)
    if not form.is_valid():
        return _profile_edit_response(request, avatar_error=form.errors["avatar"][0], status=400)
    save_avatar(request.user, form.cleaned_data["avatar"])
    log_action("обновили фото")
    messages.success(request, "Фото обновлено")
    return redirect("coach_profile_edit")


@coach_required
@require_POST
def coach_avatar_delete(request):
    if request.user.avatar:
        delete_avatar(request.user)
        log_action("удалили фото")
    messages.success(request, "Фото удалено")
    return redirect("coach_profile_edit")


@coach_required
@sensitive_post_parameters("old_password", "new_password1", "new_password2")
@require_http_methods(["GET", "POST"])
def coach_password(request):
    """«Сменить пароль» (CS-password): GET — экран; POST с CSRF — текущий, новый, повтор по правилам клиентки
    (ClientPasswordForm). Успех — сессия сохраняется, тост, назад в настройки; ошибки — тот же экран (400),
    введённые пароли не возвращаются; сам пароль нигде не пишется."""
    form = CoachPasswordForm(request.user, request.POST if request.method == "POST" else None)
    if form.is_bound and form.is_valid():
        form.save()
        update_session_auth_hash(request, form.user)
        log_action("сменили пароль")
        messages.success(request, PASSWORD_SAVED)
        return redirect("coach_settings_page")
    return render(request, "accounts/coach_password.html", {"form": form, "active_tab": "coach_settings_page"},
                  status=400 if form.is_bound else 200)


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
