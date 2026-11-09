# Scolio — notes of the current code (read-only exploration)

Repo: F:\ProjectCode\scolio. Django 5.2 + HTMX, UI in Russian. Python: `.venv/Scripts/python`. Tests: `.venv/Scripts/python -m pytest -q` (AGENTS.md says 328 passed). Last commit: `0c3569c Autopilot: сборка сдана`.

Global rules (AGENTS.md):
- Time only via `core.timeutil` (`now_local()`, `today()`, `local_dt(d, t)`, `default_now()`). Tests monkeypatch `now_local`. TZ Asia/Almaty.
- Booking rules live only in `schedule/services.py`; views only call them.
- UI texts are taken verbatim from `design/mockups/*.html`.
- Mutating actions are POST with CSRF. HTMX gets the token from `hx-headers` on `<body>` (`templates/base.html`).
- CSS: colors outside `:root` only `var(--…)`; buttons >= `--tap` (44px); new styles go at the END of `static/css/app.css` as `/* === Txx: … === */` (checked by `tests/test_css.py`).
- Network seams in tests: `bot.telegram.send_message`, `homework.storage.make_session`, `homework.storage.get_storage`.
- Dead templates: `templates/client/placeholder.html`, `templates/coach/placeholder.html`.

Known bugs in `.autopilot/PROGRESS.md` relevant to the batch (verbatim):
- «Переключатель уведомлений инвертирует значение — в двух вкладках может встать наоборот»
- «Подпись «Автоматическое напоминание уйдёт в 20:00» не учитывает индивидуальное время клиентов»
- «Инструктор может перенести или записать клиента на сегодняшнее окно, время которого уже прошло»
- «Создание окон не предупреждает о пересечении по времени (12:00–13:00 и 12:45–13:30)»

URL conf: `config/urls.py` includes, with empty prefix, `accounts.urls`, `schedule.urls`, `homework.urls`, `notifications.urls`, `stats.urls`, `bot.urls`. Media is served when DEBUG.

---

## 1. Client settings

### Models: `accounts/models.py`
- `LessonType(TextChoices)`: `INDIVIDUAL="individual"` ("Индивидуальные"), `GROUP="group"` ("Групповые (до 2 человек)").
- `ClientProfile`:
  - `user` OneToOne(User, related_name="profile")
  - `lesson_type` CharField(10, choices=LessonType, default individual)
  - `telegram_chat_id` BigIntegerField(null, blank)
  - `remind_hw_at` CharField(5, choices=REMIND_CHOICES, default="20:00")
  - `notify_telegram` Bool default True ("дублировать в Telegram")
  - `notify_lesson_reminder` Bool default True
  - `notify_new_slots` Bool default True
  - `REMIND_CHOICES = [("19:00","19:00"),("20:00","20:00"),("21:00","21:00"),("off","Выкл.")]`
- `User(AbstractBaseUser, PermissionsMixin)`:
  - `phone` (unique, max 16, USERNAME_FIELD)
  - `first_name`, `last_name`
  - `role` (`User.Role.CLIENT="client"` "Клиент", `User.Role.COACH="coach"` "Инструктор")
  - `avatar` ImageField(upload_to="avatars/", null, blank)
  - `date_joined`, `is_active`, `is_staff`
  - Properties: `full_name` ("Фамилия Имя"), `display_name` ("Имя Фамилия"), `initials`, `is_coach`, `is_client`.
  - `UserManager`: `create_user(phone, password=None, **extra)`, `create_superuser`.
- Migration: only `accounts/migrations/0001_initial.py`.

### URLs: `accounts/urls.py`
| name | path |
|---|---|
| `home` | `` |
| `login` | `login/` |
| `logout` | `logout/` |
| `client_settings` | `settings/` |
| `client_avatar` | `settings/avatar/` |
| `client_avatar_delete` | `settings/avatar/delete/` |
| `client_notify_settings` | `settings/notify/` |
| `client_password` | `settings/password/` |
| `coach_client_create` | `coach/clients/new/` |
| `coach_client_edit` | `coach/clients/<pk>/` |
| `coach_client_reset_password` | `coach/clients/<pk>/reset-password/` |

### Views: `accounts/views.py`
- Module constants:
  - `NOTIFY_TOGGLES = [("notify_telegram","Дублировать в Telegram","Все уведомления придут и в бот"), ("notify_lesson_reminder","Напоминать о тренировке","Накануне вечером"), ("notify_new_slots","Новая запись открыта","Когда инструктор создаёт тренировки")]`
  - `NOTIFY_FIELDS` (tuple of field names)
- Helpers: `client_profile(user)` (get_or_create), `toggle_row(profile, field) -> {field,title,sub,on}`, `_remind_ctx(profile)`, `_settings_context(request, **extra)`. The context has `profile`, `toggles`, `remind_choices`, `coach` (`services.get_coach()`), `coach_wa` (`wa_digits(coach.phone)`), `password_form`, `avatar_error`.
- `client_settings(request)` (`@client_required`): renders `accounts/settings.html`.
- `client_avatar` (POST): `AvatarForm`, then `save_avatar(request.user, file)`, messages.success "Фото обновлено", redirect. On error renders settings with status 400 and `avatar_error`.
- `client_avatar_delete` (POST): `delete_avatar`, "Фото удалено".
- `client_notify_settings` (`@client_required @require_POST`, HTMX):
  - If `POST["field"] in NOTIFY_FIELDS`: `setattr(profile, field, not getattr(profile, field))`, then `profile.save(update_fields=[field])`, then renders `accounts/partials/notify_toggle.html` with `{"t": toggle_row(...), "profile": profile}`.
  - Else if `POST["remind_hw_at"]` is in `REMIND_CHOICES`: saves it, renders `accounts/partials/remind_times.html`.
  - Else renders `remind_times.html` with status 400.
- **THE INVERSION BUG:** `accounts/views.py::client_notify_settings`, line `setattr(profile, field, not getattr(profile, field))`. The server flips the stored value and ignores the checkbox state sent by the client.
  - `templates/accounts/partials/notify_toggle.html` is a `<form hx-post hx-trigger="change" hx-target="this" hx-swap="outerHTML">`. It has hidden `<input name="field" value="{{ t.field }}">` and `<input type="checkbox" name="on" …{% if t.on %} checked{% endif %}>`.
  - The checkbox's `on` is posted when checked, absent when unchecked, but the view never reads `request.POST["on"]`.
  - Two tabs with stale DOM: each sends "toggle" and the DB flips twice or ends opposite to the visible checkbox.
  - The test `tests/test_client_settings.py::test_toggle_saved_immediately` posts only `{"field": field}` with `HTTP_HX_REQUEST="true"` and expects a flip twice, so it encodes the flip semantics.
  - `templates/notifications/list.html` also includes `notify_toggle.html` (telegram toggle in `.card.notif-tg`) via `notifications.views.client_notifications`, which sets `ctx["telegram_toggle"] = toggle_row(profile, "notify_telegram")`.
- No JS handles the toggles: pure HTMX `hx-trigger="change"`, plus a `<noscript>` submit button "Переключить".
- `client_password` (POST, HTMX): `PasswordChangeForm`, `update_session_auth_hash`, renders `accounts/partials/password_form.html` with `password_saved`, `password_open`, toast "Пароль изменён" via `core.htmx.hx_toast`.
- Coach-side client management (same file): `coach_client_create`, `coach_client_edit(request, pk)`, `coach_client_reset_password`, `_client_or_404`.

### Other accounts modules
- `accounts/avatar.py`: `process_avatar(fileobj) -> bytes`, `delete_avatar(user)`, `save_avatar(user, fileobj)`. These take a `User`, not a `ClientProfile`, so they work for the coach too.
- `accounts/forms.py`:
  - `LoginForm`, `ClientDataForm`, `NewClientForm`, `AvatarForm`
  - Constants `LOGIN_ERROR`, `PHONE_TAKEN`, `AVATAR_ERROR="Нужна фотография JPG или PNG до 10 МБ"`, `AVATAR_MAX_BYTES` (10 MB), `AVATAR_MAX_PIXELS`
- `accounts/decorators.py`: `role_home(user)` (coach → `"coach_today"`, client → `"client_booking"`), `client_required`, `coach_required`. A foreign role is redirected to its own home; an anonymous user goes to login.
- `accounts/services.py`:
  - `PASSWORD_ALPHABET`, `PASSWORD_LENGTH=8`
  - `generate_password()`, `create_client(first_name, last_name, phone, lesson_type, password)`, `credentials_text(user, password)`, `whatsapp_link(phone, text)`
  - `get_coach()` (first active coach by pk), `set_new_password(user)`
- Management command: `accounts/management/commands/createcoach.py` (flags `--phone --first-name --last-name --password`).

### Templates
- `templates/accounts/settings.html` (extends `client/base.html`, `{% block scripts %}` loads `static/js/accounts.js`). Layout:
  - `.row.settings-head` with back `a.icon-btn` and `h1.page-title.settings-head__title` "Настройки".
  - `section.card.card--settings` profile: `.avatar.avatar--xl`, upload form with `input[type=file][name=avatar][data-autosubmit]` in `label.btn.btn--outline.btn--sm.file-btn` ("Загрузить фото"/"Сменить фото"), delete form "Удалить". Below: `.info-rows` with `.info-row` (Фамилия и имя, Телефон via `|phone`, Аккаунт создан), then `<span class="tiny muted">Данные меняет инструктор</span>`.
  - `section.settings-group` "Уведомления": `.card.settings-list`, loops `toggles` including `notify_toggle.html`, then a `.settings-row.settings-row--column` "Напоминать о ДЗ в" with sub "Только если ДЗ не сдано и не было тренировки" including `remind_times.html`.
  - `section.settings-group` "Безопасность": `details.pwd-details` "Сменить пароль" including `password_form.html`.
  - `{% if coach %}`: `section.card.stack.coach-contact`, see the Instructor card below.
  - Logout: `button.btn.btn--danger.btn--lg.btn--block[data-sheet-open="logout-sheet"]` and `components/sheet.html` with `id="logout-sheet"`.
- **«Инструктор» card** (`settings.html`):
  ```
  <section class="card stack coach-contact">
    <span class="settings-row__title">Инструктор</span>
    <span class="small coach-contact__line">{{ coach.first_name }} · {{ coach.phone|phone }}</span>
    <div class="row row--wrap">
      <a class="btn btn--sm btn--secondary" href="tel:{{ coach.phone }}">Позвонить</a>
      <a class="btn btn--sm btn--secondary" href="https://wa.me/{{ coach_wa }}" target="_blank" rel="noopener">Написать в WhatsApp</a>
    </div>
    <span class="tiny muted">Если нужно изменить данные</span>
  </section>
  ```
  The «Позвонить» button is `a href="tel:…"`. The «Если нужно изменить данные» line is a `<span class="tiny muted">` inside this card. A separate «Данные меняет инструктор» `tiny muted` is under the info-rows in the profile card.
- Partials in `templates/accounts/partials/`:
  - `notify_toggle.html`: `form.settings-row` with `label.switch > input[type=checkbox][name=on] + span.switch__track`. For `t.field == "notify_telegram"` it includes `telegram_disconnect.html` if `profile.telegram_chat_id`, else `telegram_connect.html`.
  - `remind_times.html`: `form.segmented.segmented--plain[role=group]` hx-post to `client_notify_settings`, with `button.segmented__item[name=remind_hw_at][value=…][aria-pressed]` per `remind_choices`.
  - `telegram_connect.html`: uses `{% load bot_tags %}{% bot_configured as bot_ready %}`. `.tg-connect` has the text «Бот ещё не подключён — уведомления приходят только на сайт» and the button "Подключить Telegram" with `formaction="{% url 'telegram_link' %}" formmethod="post"`. If the bot is not configured the button is disabled, with «Бот не настроен — …».
  - `telegram_disconnect.html`: «Telegram подключён» and "Отключить Telegram" (formaction `telegram_unlink`).
  - `password_form.html`.
- JS: `static/js/accounts.js` (54 lines). Delegated handlers:
  - `[data-generate-password]` (id of input, `data-alphabet`)
  - `[data-copy]` (clipboard, toast "Скопировано")
  - `change` on `[data-autosubmit]` runs `e.target.form.submit()` (avatar autosubmit)
  - No toggle code.
- Client shell tabbar: see section 7.

### `remind_hw_at` in `bot/reminders.py`
```python
HW_TEXT = "Не забудьте загрузить ДЗ за сегодня"
LESSON_REMINDER_FROM = time(18, 0)
def hw_pending_clients(today) -> list        # active clients w/o Homework for today AND in homework_required_ids(clients, today)
def reminded_today_ids(today) -> set         # user_ids with Notification(kind=HW_REMINDER) created today (local-day range)
def _send_hw(client) -> None                 # notify(client, HW_REMINDER, HW_TEXT, reverse("client_homework"))
def remind_all_now() -> int                  # coach button: sends to every hw_pending client not already reminded today; ignores remind_hw_at and notify prefs
def _hw_time(client)                         # profile.remind_hw_at ("20:00" default if no profile); "off" -> None; parsed with strptime "%H:%M"; ValueError -> None
def _run_hw(now) -> int                      # today=now.date(); for each hw_pending client: skip if at is None (off) or now.time() < at or already reminded today; else _send_hw
def _run_lessons(now) -> int
def run(now) -> {"hw": n, "lesson": n}
```
- Time selection logic: a client gets the reminder on the first run at or after their `remind_hw_at` time (HH:MM, `now.time() < at` is skipped). It happens once per day, deduplicated by an existing HW_REMINDER Notification created today. "off" disables it.
- `_run_lessons(now)`: nothing before 18:00. Takes bookings for tomorrow with status ACTIVE and `reminder_sent_at` null. Skips inactive clients, no profile, or `notify_lesson_reminder=False`. Calls `notify(LESSON_REMINDER, f"Завтра тренировка в {hm}", reverse("client_booking"))` and sets `booking.reminder_sent_at = now`.
- `notify_telegram` is used only inside `notifications.services.notify`.

---

## 2. Coach user/profile

- There is NO coach profile model. `ClientProfile` exists only for clients (the coach is `User` with `role="coach"`).
- Coach name, phone and avatar are `User.first_name`, `User.last_name`, `User.phone`, `User.avatar`. `avatar` is on `User`, so it is shared. `accounts.avatar.save_avatar/delete_avatar` work for any user, but the avatar views are `@client_required`.
- No coach settings page or url exists. The coach sidebar has no settings link.
- Coach shell: `templates/coach/base.html`. Footer (`.sidenav__footer`) includes `homework/partials/drive_status.html` plus a logout form (`button.btn.btn--ghost.btn--block.logout-btn`).
- **Google Drive connect/disconnect UI** lives in `templates/homework/partials/drive_status.html` (div `#drive-status.drive-status`), rendered in the coach sidenav footer from the context-processor `drive_status`:
  - mode "drive": «Google Диск подключён», a quota bar (`.bar > .bar__fill`, filters `gb_short`, `percent_of` from `homework_tags`), and a `button.drive-status__link.drive-status__link--muted[data-sheet-open="drive-disconnect-sheet"]` "Отключить". Plus `components/sheet.html id="drive-disconnect-sheet"` ("Отключить Google Диск?") with `action=drive_disconnect`.
  - mode "local": «Локальное хранилище (разработка)».
  - mode "off": «Google Диск не подключён».
  - If `configured`: `a.drive-status__link href="{% url 'drive_connect' %}"` ("Подключить Google Диск" in local mode, else "Подключить"). Otherwise the warning «Диск не настроен: заполните GOOGLE_CLIENT_ID и GOOGLE_CLIENT_SECRET в .env».
- Drive views (`homework/views.py`, all `@coach_required`):
  - `drive_connect` (GET): checks `drive_configured()`, stores `OAUTH_STATE_KEY="drive_oauth_state"` and `drive_oauth_next` (from Referer) in the session, redirects to `oauth.auth_url(state)`.
  - `drive_callback` (GET): verifies state, `oauth.exchange_code`, replaces `DriveCredential` and `DriveFolder` rows, encrypts via `crypto.encrypt`. Returns via `_back` (session next, `_safe_url` fallback `coach_today`).
  - `drive_disconnect` (POST): deletes `DriveCredential` and `DriveFolder`, clears `QUOTA_CACHE_KEY`, returns via `_back_to_referer`.
  - URLs: `drive_connect` `drive/connect/`, `drive_callback` `drive/callback/`, `drive_disconnect` `drive/disconnect/`.
- Models: `DriveCredential(refresh_token_encrypted, connected_at, root_folder_id)` (single row), `DriveFolder(client OneToOne, folder_id)`.
- **Coach Telegram linking:** `bot/views.py` `telegram_link` and `telegram_unlink` are both `@client_required @require_POST`. The coach cannot link. `bot/services.py`:
  - `TOKEN_TTL = timedelta(minutes=30)`, `is_configured()`, `create_link(user) -> "https://t.me/<bot>?start=<token>"` (deletes old unused tokens)
  - `consume_start(token, chat_id) -> str` (does `ClientProfile.objects.get_or_create`, so it would create a client profile; clears the same chat on other profiles; sets `telegram_chat_id`)
  - `unlink(user)` (`ClientProfile.objects.filter(user=user).update(telegram_chat_id=None)`)
  - Texts: `LINKED_TEXT`, `EXPIRED_TEXT`, `GREETING_TEXT`, `NOT_CONFIGURED_TEXT`
  - `bot/models.py`: `TelegramLinkToken(user, token unique, created_at, used_at)`
  - `bot/telegram.py`: `send_message(chat_id, text) -> bool`
  - Command `runbot` (long polling)
  - Template tag `bot_tags.bot_configured`
  - URLs: `telegram_link` `telegram/link/`, `telegram_unlink` `telegram/unlink/`
- **What the coach receives via `notify()`:** nothing. All call sites target clients (section 6). `notify()` sends to Telegram only when `user.is_client` and `profile.telegram_chat_id` and `profile.notify_telegram`; for a coach it only creates a `Notification` row. The coach has no notification page, and the context processor gives the coach only `pending_hw_count` and `drive_status`.
- Coach also has `coach_review_badge` count only (`pending_hw_count`).

---

## 3. Homework

### `homework/models.py`
- `Homework`:
  - `Status.PENDING="pending"` ("На проверке"), `Status.CHECKED="checked"` ("Проверено")
  - `STORAGE_CHOICES=[("drive","Google Диск"),("local","Локальное хранилище")]`
  - `client` FK(related_name="homeworks"), `date` Date
  - `drive_file_id` Char(255) (for local storage this is the path relative to MEDIA_ROOT)
  - `duration_sec` PositiveInteger default 0
  - `status` (default pending), `coach_note` Text, `checked_at` (null), `uploaded_at` (default `timeutil.default_now`), `storage` Char(10) default "drive"
  - Meta: `ordering=["-date"]`, `UniqueConstraint(client, date, name="homework_one_per_client_day")`. So yes: ONE submission per client per day, enforced in the DB. A pending one is REPLACED on re-upload; a checked one cannot be replaced.
- `DriveCredential`, `DriveFolder`: see section 2.
- Only migration: `homework/migrations/0001_initial.py`.

### `homework/services.py`
Constants: `MAX_DURATION_SEC=300`, `MAX_SIZE=1024**3`, `CHUNK_SIZE=8*1024*1024`, `NOTE_PREVIEW=80`. Texts: `LONG_VIDEO`, `TOO_BIG`, `NOT_VIDEO`, `UNAVAILABLE`, `ALREADY_CHECKED="ДЗ за сегодня уже проверено — заменить видео нельзя"`, `CHECKED_TOAST="Проверено — клиент получит уведомление"`. Exception `HomeworkError(message)`.
```python
validate_upload(client, d, size, duration_sec, mime) -> None   # video/ mime, duration 0..300, size 1..1GiB, not already CHECKED for d
save_homework(client, date, file_id, duration_sec, storage_name) -> Homework
    # atomic; rejects a file_id used by another (client,date); select_for_update; CHECKED -> ALREADY_CHECKED;
    # replaces pending: sets file/duration/storage/status=PENDING/uploaded_at=now; deletes the OLD file via storage_for(old_storage).delete(old_id)
note_preview(note, limit=80) -> str
checked_text(hw) -> str          # "ДЗ за {day_month} проверено[: preview]"
check_homework(hw_id, note) -> Homework   # status=checked, coach_note, checked_at; notify(HW_CHECKED, checked_text, link=reverse('client_homework')+"#hw-<pk>"); repeat call does not re-notify
pending_queue()                  # PENDING, select_related client+profile, order uploaded_at,id
```
- There is NO `delete_homework` / client-delete-submission function in services. Deletion of the old file only happens inside `save_homework` when replacing.

### `homework/storage.py`
- Constants: `SCOPE`, `DRIVE_FILES`, `QUOTA_CACHE_KEY="homework:drive_quota"`, `LOCAL_SALT`, `LOCAL_MAX_AGE=6*3600`, error texts `DRIVE_DOWN`, `DRIVE_REVOKED`, `UPLOAD_LOST`. Exception `StorageError(message)`.
- Helpers: `video_ext(filename, mime)`, `parse_range(header, size)`.
- Base class `Storage` (name; abstract `start_upload(client, date, filename, size, mime) -> dict`, `finish_upload(client, date, upload_ref) -> str`, `open_range(file_id, range_header)`, `delete(file_id) -> None`). **A delete method exists on the base and on both adapters.**
- `LocalStorage` (`name="local"`):
  - `start_upload` → signed token (salt `LOCAL_SALT`), returns `{"upload_url": reverse("homework_local_upload", args=[token]), "method": "PUT"}`
  - `receive_chunk(token, client, content_range, stream) -> (status, headers, json|None)`
  - `finish_upload`, `open_range`
  - `delete(file_id)` — `Path.unlink(missing_ok=True)`, errors are logged as a warning only
  - Files live at `MEDIA_ROOT/homework/<client.pk>/<YYYY-MM-DD>-<nonce><ext>`
- `make_session(credential)` (test seam).
- `DriveStorage(credential)` (`name="drive"`):
  - `_call`, `_folder`, `root_folder`, `client_folder`, `start_upload`, `finish_upload`, `open_range`
  - `delete(file_id)` — `DELETE files/<id>` ok=(200,204,404), clears quota cache, swallows `StorageError` with a warning
  - `quota()`
  - Folders: `Scolio/<Фамилия Имя>/`, file `<YYYY-MM-DD>.<ext>`
- Module functions:
  - `drive_configured()`, `get_storage()` (credential present → Drive; else DEBUG → Local; else None)
  - `storage_for(name)` (by `Homework.storage`; returns None for drive without credential)
  - `drive_status() -> {"mode": "drive"|"local"|"off", "used", "total", "configured"}`

### `homework/views.py` and `homework/urls.py`
Constants: `TICKET_SALT="homework.upload"`, `TICKET_MAX_AGE=6*3600`, `HISTORY_DAYS=60`, `QUICK_PHRASES`.

| name | path | view |
|---|---|---|
| `client_homework` | `homework/` | `client_homework` |
| `homework_upload_start` | `homework/upload/start/` | `upload_start` |
| `homework_upload_finish` | `homework/upload/finish/` | `upload_finish` |
| `homework_local_upload` | `homework/upload/local/<str:token>/` | `local_upload` |
| `homework_video` | `homework/<int:pk>/video/` | `homework_video` |
| `coach_review` | `coach/review/` | `coach_review` |
| `coach_review_check` | `coach/review/check/` | `coach_review_check` |
| `drive_connect` / `drive_callback` / `drive_disconnect` | `drive/connect/`, `drive/callback/`, `drive/disconnect/` | |

- `client_homework`: context keys `today_label`, `today_hw`, `training_time` (only if an active booking exists today and no `today_hw`), `upload_available`, `unavailable_text`, `storage_mode`, `waiting`, `streak`, `streak_label`, `history`, `max_duration`, `max_size`, `chunk_size`, `long_video_text`, `too_big_text`.
- `_history(client, today, now)` item dict keys: `id="hw-<pk>"|"day-<iso>"`, `date`, `label` (`day_short`), `kind` ("ok" checked / "wait" pending / "train"), `status` ("Проверено" / "На проверке" / "Тренировка"), `meta` (`"{m:ss} · {проверено|отправлено} {when}"`), `video_url`, `note`, `note_title`. It also adds training-day rows (active bookings without Homework) with note «В этот день вы были на тренировке, поэтому домашка не нужна.»
- `upload_start` (POST): reads `size`, `duration`, `mime`, `filename`; `get_storage()` None → 503; `services.validate_upload`; `backend.start_upload`; returns JSON `{upload_url, method, ticket (signed c, d, dur, st), chunk_size, same_origin}`.
- `local_upload` (PUT, 404 unless DEBUG): `LocalStorage().receive_chunk(...)`.
- `upload_finish` (POST): verifies ticket, `storage_for(ticket["st"])`, `backend.finish_upload(client, d, file_id)`, `services.save_homework(...)`, returns `{"ok": True, "redirect": reverse("client_homework")}`.
- `homework_video` (`@login_required`): coach or owner only; streams via `backend.open_range` with Range support.
- Coach: `_review_context`, `coach_review` (HTMX partial `homework/partials/review.html`, full `homework/coach_review.html`), `coach_review_check` (POST: `hw`, `note`).

### Templates and JS
- `templates/homework/client_homework.html`:
  - `.hw-today` card: states `.hw-done` ("ДЗ за сегодня проверено" + link «Посмотреть заметку» `a.btn--link.hw-today__link[data-open-item]`); `.hw-training[data-hw-training]`; `button.btn--link[data-hw-reveal]` "Всё равно загрузить видео".
  - `.hw-upload#hw-upload` with `data-start-url`, `data-finish-url`, `data-max-duration`, `data-max-size`, `data-chunk-size`, `data-state`. Hidden `input#hw-file[type=file][accept=video/*]`. State blocks `[data-show="idle|checking|uploading|error|rejected|done"]`. «Загрузить видео» is `label.btn.btn--primary.hw-upload__btn[data-hw-pick]`. The «done» block says «Отправлено! Инструктор скоро посмотрит» and, if `today_hw`, `label.btn--link.hw-today__link[data-hw-pick]` "Заменить видео". `template[data-hw-texts]` holds JSON error texts.
  - `.hw-tiles`: `a.hw-tile` (streak link to `client_progress`) and `.hw-tile` («ждут проверки»).
  - History: `section` "История"; for each item `details.hw-item#{{ h.id }}`.
    - Summary `summary.hw-item__head` has `span.hw-item__thumb.hw-item__thumb--{{ h.kind }}` (ok/wait/train), `.hw-item__body` (`.hw-item__date`, `.hw-item__meta`), and `span.status.status--{checked|pending|rest}.hw-item__status` with text `{{ h.status }}`.
    - **The «На проверке» history item** is the one where `h.kind == "wait"`, status class `status--pending`. Expanded `.hw-item__more` holds `video.hw-player[data-src]` and `.hw-note` (if note). **There is no delete / cancel button in the history item.**
  - Tpl-tag `note_html` (`homework_tags`) converts `[m:ss]` stamps into `.ts-link` buttons.
- `static/js/homework.js` (238 lines):
  - History: lazy `prepareVideo` on `toggle`, `.ts-link` seek, `[data-open-item]`, hash open.
  - Upload (IIFE returns if no `#hw-upload`): `setState`, `reject`, `fail`, `setProgress`, `readDuration(file)` (video metadata), `input change` → size and duration checks → POST `data-start-url` → chunked PUT with Content-Range, 8 MB → POST `data-finish-url` with ticket and file_id. Uses `csrfToken()` read from the body's `hx-headers`.

---

## 4. Coach «Сегодня»

### `schedule/models.py`
- `TimeTemplate(coach FK related_name="time_templates", start_time, end_time)`, ordering by start,end. There is NO model named SlotTemplate.
- `Slot(date, start_time, end_time, kind (LessonType, default individual), capacity PositiveSmallInt default 1, is_demo Bool editable=False)`. `UniqueConstraint(date, start_time, name="slot_unique_date_start")`. Migrations: `0001_initial`, `0002_slot_is_demo`.
- `Booking`:
  - `Status`: `ACTIVE="active"` ("Активна"), `CANCELLED_BY_CLIENT="cancelled_by_client"`, `CANCELLED_BY_COACH="cancelled_by_coach"`, `REMOVED_BY_COACH="removed_by_coach"`
  - Fields: `client` FK(related_name="bookings"), `slot` FK(related_name="bookings"), `date`, `status`, `attended` BooleanField(default False) (there is no separate "came" field), `created_at`, `reminder_sent_at` (null)
  - `UniqueConstraint(client, date, condition status="active", name="booking_one_active_per_client_day")`
- **How «Пришёл» is set:** `schedule.services.toggle_attended(booking_id)` flips `booking.attended` (only for ACTIVE; no notification). The view calls it via `coach_booking_action(..., action="attend")`. The button says «Отметить приход» (not attended) / «Пришёл ✓» (attended), `aria-pressed`. Resets: `coach_move` (attended=False, reminder_sent_at=None), `coach_cancel` and `coach_remove` (attended=False). `seed_demo` sets `attended=active and ended` for past bookings. No time restriction: it can be toggled at any time on today's screen. `Booking.attended` is not used by stats, which count status ACTIVE.

### `schedule/services.py` (public functions)
Constants: `ACTIVE = Booking.Status.ACTIVE`, `DURATIONS = (45, 60, 90)`, `TAKEN_MESSAGE`, `TODAY_NO_CANCEL`, `INTERVAL_ERROR="Конец интервала должен быть позже начала"`. Exception `BookingError(message)`.
```python
capacity_for(kind) -> int                        # group 2, else 1
client_kind(client) -> str                       # accounts.views.client_profile(client).lesson_type
one_per_day_message(booking) -> str
slot_state_for(client, slot) -> "free"|"mine"|"full"|"blocked"
client_slots(client, start, end) -> {date: [(slot, state), ...]}
book(client, slot_id) -> Booking                 # client booking, select_for_update
cancel_deadline(booking) -> datetime             # 23:59 of the previous day
can_client_cancel(booking) -> bool               # ACTIVE and today < booking.date
cancel_by_client(client, booking_id) -> Booking
active_booking_on(client, d)
upcoming_bookings(client) -> list
homework_required(client, d) -> bool             # d >= joined date and no active booking that day
homework_required_ids(clients, d) -> set         # same for a list, one query
coach_book(client_id, slot_id) -> Booking        # notify BOOKED
move_targets(booking, d) -> list[Slot]
move_targets_many(bookings, d) -> {booking.pk: [Slot]}   # returns empty lists if d < today()
coach_move(booking_id, new_slot_id) -> Booking   # notify MOVED
coach_cancel(booking_id) -> Booking              # CANCELLED_BY_COACH, notify CANCELLED_BY_COACH
coach_restore(booking_id) -> Booking             # notify BOOKED
coach_remove(booking_id) -> Booking              # REMOVED_BY_COACH, notify REMOVED
toggle_attended(booking_id) -> Booking
bookable_clients(slot) -> list[User]
slice_interval(start, end, duration_min) -> [(start, end), ...]   # tail shorter than duration is dropped
preview_slots(days, start, end, duration_min, kind) -> [{date,start,end,kind,exists}]
create_slots(items, notify_clients: bool) -> int
save_template(coach, start, end) -> TimeTemplate
delete_template(coach, template_id) -> None
```
Private helpers: `_slot_started(slot, now)`, `_state`, `_day_conflict`, `_lock_booking`, `_check_place`, `_create_booking`, `_link`, `_minutes`, `_time`.

- **Past-slot rule:**
  - For clients: `_slot_started(slot, now)` (= `local_dt(slot.date, slot.start_time) <= now`) is checked in `book()` (error «Это время уже прошло — выберите другое») and in `_state()` (returns "blocked").
  - **Missing for the coach:** `coach_book` calls only the client lookup, `slot.kind != client_kind`, `_check_place`, with no `_slot_started` check (nor a past-date check). `coach_move` likewise has no check on the target slot; `move_targets_many` only returns empty if `d < today()` (a past start time today is still offered). `_day_rows` / the "+ Записать клиента" panel lists `bookable_clients` for every slot of today including started ones.

### `schedule/views.py`, constants and urls
Constants: `STRIP_DAYS=7`, `WEEKS_AHEAD=4`, `CREATE_DAYS=14`, `DEFAULT_RANGE=(time(12,0), time(16,0))`, `DONE_TOAST="Готово — клиент получит уведомление"`, `HW_REMINDER_AT="20:00"` (hard-coded), `NOT_SUBMITTED_CHIPS=4`, `PENDING_SHOWN=3`, `ACTIONS=("attend","move","cancel","restore","remove")`.

| name | path | view |
|---|---|---|
| `client_booking` | `booking/` | |
| `client_book` | `booking/<slot_id>/book/` | |
| `client_cancel` | `booking/cancel/<booking_id>/` | |
| `coach_today` | `coach/` | |
| `coach_move_targets` | `coach/booking/<pk>/targets/` | |
| `coach_booking_action` | `coach/booking/<pk>/<str:action>/` | |
| `coach_slot_book` | `coach/slots/<slot_id>/book/` | |
| `coach_remind_all` | `coach/remind/` | |
| `coach_create_slots` | `coach/slots/` | |
| `coach_slots_preview` | `coach/slots/preview/` | |
| `coach_template_create` | `coach/slots/templates/` | |
| `coach_template_delete` | `coach/slots/templates/<pk>/delete/` | |

- There is NO view or url for deleting an existing Slot.
- Coach «Сегодня» functions:
  - `_greeting(now)`, `_ago(dt, now)`, `_reminded_text(n)` ("Напоминание отправлено N клиенту/клиентам"), `_short_name(user)`.
  - `_day_rows(today)` → rows with keys `slot, start, end, group, tag, people[{booking, client, active, cancelled, targets[{slot,label}]}], empty, can_add, candidates, add_hint`.
  - `_today_context(request)`. Keys: `today`, `date_label`, `greeting`, `kpi`, `people_label`, `rows`, `pending` (first 3 of `homework_services.pending_queue()` with `hw`, `client`, `ago`, `duration`), `pending_total`, `waiting_count`, `waiting_label`, `waiting_chips` (first 4 `_short_name`), `waiting_more` (n-4), `all_reminded`, `reminder_at` (=HW_REMINDER_AT), `reminded_label`. `waiting = reminders.hw_pending_clients(today)`; `reminded = reminders.reminded_today_ids(today)`.
  - `render_today_body(request, toast=None)` (renders `schedule/partials/today_body.html` + `hx_toast`).
  - `_today_response(request, toast=None, error=False)` (HTMX → partial; else messages + redirect `coach_today`).
  - `coach_today` (`coach/today.html`).
  - `coach_booking_action(request, pk, action)` (POST): `action not in ACTIONS` → 404. `attend` → `toggle_attended`; `move` → needs `slot` POST int, else `BookingError("Выберите время")` → `coach_move`; `cancel/restore/remove` → `coach_cancel/coach_restore/coach_remove`. A `BookingError` becomes a toast with `error=True`. Success toast is `DONE_TOAST` (none for `attend`).
  - `coach_slot_book(request, slot_id)` (POST `client`): `services.coach_book`.
  - `coach_move_targets(request, pk)` (GET `?day=YYYY-MM-DD`): renders `schedule/partials/move_targets.html` using `services.move_targets(booking, day)`.
  - `coach_remind_all` (POST): `reminders.remind_all_now()`, toast `_reminded_text(sent)`.

### Templates (coach today)
- `templates/coach/today.html` (extends `coach/base.html`): `.coach-head` (`p.kicker` date, `h1.page-title.page-title--lg` greeting, `a.btn.btn--primary.btn--add` "Создать запись" → `coach_create_slots`), includes `today_body.html`, `{% block scripts %}` loads `js/today.js`.
- `templates/schedule/partials/today_body.html`: root `div#today-body.today[hx-target=this][hx-swap=outerHTML]`.
  - `.tiles` with 4 `.tile` (Тренировок сегодня `kpi.trainings`; `a.tile.tile--accent` «ДЗ ждут проверки» `kpi.pending` → `coach_review`; «Сдали ДЗ сегодня» `kpi.hw_done` из `kpi.hw_required`; «Сдают ДЗ за 7 дней» `kpi.week_rate`%).
  - `.coach-grid`: `section.card.card--lg.today-schedule` («Расписание на сегодня», hint «Нажмите «Изменить», чтобы перенести или отменить»). Per row `.session` (`.session__head`, `.status.status--group|status--individual`, `+ Записать клиента` button `.btn.btn--dashed.btn--sm[data-toggle="add-<slot.pk>"]` and `.add-panel#add-<pk>` with `button.chip[hx-post=coach_slot_book][hx-vals client]`). Per person `.person`, `.person__row`, `.avatar.avatar--sm`, `.person__name[--cancelled]`, `.status.status--pending` «Отменено · ждём ДЗ», attendance `button.btn.btn--sm.btn--soft|btn--secondary[aria-pressed][hx-post=coach_booking_action … 'attend']` («Пришёл ✓»/«Отметить приход»), `button[data-toggle="menu-<booking.pk>"]` «Изменить», `.menu-panel#menu-<pk>` (move chips `.chip.chip--primary[hx-post … 'move'][hx-vals slot]`, `.chip.chip--dashed[data-toggle="day-<pk>"]` «Другой день…», `.other-day` with `input[type=date]` hx-get `coach_move_targets` → `#day-targets-<pk>`, `.menu-panel__actions` buttons `.btn.btn--warn` «Отменить тренировку — клиент пришлёт ДЗ» (`cancel`), `.btn.btn--soft` «Вернуть тренировку» (`restore`), `.btn.btn--danger` «Убрать с тренировки» (`remove`), note «О любом изменении клиент сразу получит уведомление»).
  - Side column `.today-side`: `section.today-panel` «Ждут проверки» (`.queue-row`, link «Все {{ pending_total }} →»). `section.today-panel` «Ещё не сдали ДЗ сегодня» with `{{ waiting_label }}`, sub «Без учёта тех, у кого сегодня тренировка», `.waiting-chips` containing `span.name-chip` (names) and **`span.name-chip.name-chip--more` showing `+{{ waiting_more }}` (the «+9» chip: `waiting_more = max(n - 4, 0)`)**. This chip is a non-interactive span. Then, if `all_reminded`: `span.status.status--ok.status--lg.today-panel__done` with `reminded_label`; else `button.btn.btn--secondary.today-panel__btn[hx-post=coach_remind_all]` «Напомнить всем сейчас» and `span.today-panel__note`: «Автоматическое напоминание уйдёт в {{ reminder_at }}» (**value is the constant `HW_REMINDER_AT="20:00"` from `schedule/views.py`; ignores per-client `remind_hw_at`**). If nobody is waiting: «Все, кому нужно, уже сдали ДЗ».
- `templates/schedule/partials/move_targets.html` — chips for the other day.
- JS: `static/js/today.js` — delegated click on `[data-toggle]` toggling `hidden` on the target id plus `aria-expanded`; focuses the first input.

### `stats/services.py` KPI functions
- `coach_today_kpis() -> {"trainings", "clients", "free_slots", "pending", "hw_done", "hw_required", "week_rate"}`.
  - `trainings`: count of today's ACTIVE bookings.
  - `clients`: distinct clients among them.
  - `free_slots`: slots today where active count < capacity.
  - `pending`: `Homework` with status PENDING (all dates).
  - `hw_done` / `hw_required`: among active clients, those in `homework_required_ids(clients, today)` and those of them with Homework today.
  - `week_rate`: mean over clients of `hw_ratio(today-6d, today)`, as a percent.
- Others: `day_status`, `statuses`, `streak`, `best_streak`, `hw_ratio`, `period_summary`, `last_hw_label`, `lesson_type_of`, `clients_table(period_days=30, kind="all", laggards=False, q="", sort="hw", desc=True)`. Constants `HW_DONE, TRAINING, MISSED, TODAY, FUTURE, NONE`, `LOW_PERCENT=50`, `SORT_KEYS`.
- Stats urls: `client_progress` `progress/`, `coach_clients` `coach/clients/`, `coach_clients_table` `coach/clients/table/`, `coach_client_toggle_type` `coach/clients/<pk>/toggle-type/`.

---

## 5. Create slots

- View `schedule.views.coach_create_slots(request)`:
  - GET: `_slot_form(QueryDict(), user)`, renders `schedule/create_slots.html`. `?created=N&notified=0|1` adds `created_text` («Запись создана: N окон. Клиенты получили уведомление.» / «Без уведомления.»).
  - POST: `_slot_form(request.POST, user)`. No items → `messages.error` and redirect. Else `services.create_slots(items, notify_clients=ctx["notify"])`, `messages.success("Создано …")`, redirect with `?created&notified`.
- `coach_slots_preview` (GET, `schedule/partials/slots_preview.html`): same `_slot_form(request.GET, user)`.
- `coach_template_create` (POST `start`, `end`) → `services.save_template`, returns the `template_chips.html` partial with toast «Шаблон сохранён» (error toast from `BookingError`, e.g. `INTERVAL_ERROR` or «Укажите начало и конец интервала»).
- `coach_template_delete(pk)` (POST): `services.delete_template`, toast «Шаблон удалён».
- `_slot_form(data, coach) -> (ctx, to_create)` form fields:
  - `days` (multi, ISO dates; allowed = today..today+13 via `CREATE_DAYS`)
  - `tpl` (a TimeTemplate pk or `"custom"`; defaults to the first template or "custom")
  - `start`, `end` (HH:MM, defaults 12:00 and 16:00; used when `tpl=="custom"`)
  - `duration` (int; allowed `services.DURATIONS=(45, 60, 90)`, default 60)
  - `kind` (`individual`/`group`, default individual)
  - `sent` (hidden "1"), `notify` (checkbox; defaults to on when `sent` is absent)
  - `off` (multi; keys `"<iso-date>|HH:MM"` of windows to skip)
  - `kind_<key>` (per-window type override)
  - plus csrf token
  - ctx keys: `day_options[{iso,label,num,aria,checked}]`, `templates`, `tpl`, `custom_start`, `custom_end`, `durations`, `duration`, `kinds`, `kind`, `notify`, `range_label`, `groups[{date,title,rows}]` (row: `date,start,end,kind,exists,key,off,override,label`), `has_days`, `error`, `summary`, `can_create`.
- Generation: `services.preview_slots(days, start, end, duration, kind)` calls `slice_interval` (windows back-to-back, no gaps; tail shorter than the duration dropped) for each day with `d >= today`. `exists` is true if a Slot with the same (date, start_time) exists. `create_slots(items, notify_clients)` skips `exists` and past dates, uses `get_or_create(date, start_time)` with `defaults` end_time, kind, `capacity_for(kind)` (group → 2); then notifies active clients of the created kinds having `profile.notify_new_slots=True` with `Kind.SLOTS_OPENED` «Открыта запись на {dates_list}» → `client_booking`. Overlapping slots are not checked (only the exact start time is unique).
- **Existing slots for a day:** only visible in the preview as rows with the status chip «уже есть» (`span.status`) and row class `preview-row--off`; there is no list of existing slots, and no way to remove them. Nothing deletes a Slot anywhere except `seed_demo --reset` (and bookings cascade on Slot delete).
- Templates:
  - `templates/schedule/create_slots.html`:
    - `form#slots-form.coach-grid.slots-form` (`hx-get=coach_slots_preview`, `hx-trigger="change, slots:refresh"`, `hx-target="#slots-preview"`, `hx-params="not csrfmiddlewaretoken"`)
    - left `section.card.card--lg.slots-panel` with fieldsets «1. Дни» (`.day-grid`, `label.day-pick > input[name=days]`, `.day-pick__label/__num`), «2. Время — шаблон» (includes `template_chips.html`, `.custom-range` with `input.input.input--time[name=start|end][step=1800]`, button «Сохранить как шаблон» hx-post `coach_template_create`), «3. Длительность занятия» (`label.pick-chip > input[name=duration]` «{m} мин»), «4. Тип по умолчанию» (`label.pick-chip > input[name=kind]`; texts «Индивидуальные» / «Групповые (до 2)»)
    - right `section.card.card--lg.slots-panel.slots-panel--preview#slots-preview`
    - `.created-banner` on success
  - `partials/slots_preview.html`: «Получится» header with `range_label`, `.preview-day` > `.preview-row[--off]` (`.preview-row__time`, `button.chip.chip--kind[.chip--group][data-kind-toggle][data-kind]`, hidden `kind_<key>`, `button.btn.btn--ghost.btn--sm.preview-row__off[data-off-toggle]` «Убрать»/«Вернуть», hidden `off`), `.panel.slots-summary` with the summary and `label.checkbox > input[name=notify]` «Отправить клиентам уведомление о новой записи», submit `button.btn.btn--primary.btn--lg.btn--block` «Создать запись» (disabled if `not can_create`).
  - `partials/template_chips.html`: `#tpl-chips.chips`, `span.tpl-chip > label.pick-chip.pick-chip--tpl > input[name=tpl]` plus `button.tpl-chip__remove` (hx-post `coach_template_delete`), `label.pick-chip.pick-chip--dashed` «+ Свой интервал» (`#tpl-custom`).
- JS `static/js/slots.js`:
  - `[data-kind-toggle]` adds/removes a hidden `kind_<key>` then triggers `slots:refresh` on the form.
  - `[data-off-toggle]` toggles a hidden `off`.
  - On `change` of `kind` it clears the `kind_*` overrides; of `tpl`/`duration`/`start`/`end` it clears overrides and `off`.
  - After htmx `afterRequest` on `/coach/slots/templates/` it refreshes the preview.

---

## 6. Notifications

### `notifications/models.py`
`Notification(user FK related_name="notifications", kind CharField(20), text TextField, link CharField(255, blank), created_at default default_now, read_at null)`. Ordering `-created_at, -id`; Index `(user, read_at)`; `is_read` property. `Kind` (TextChoices): `SLOTS_OPENED="slots_opened"`, `BOOKED="booked"`, `MOVED="moved"`, `CANCELLED_BY_COACH="cancelled_by_coach"`, `REMOVED="removed"`, `HW_CHECKED="hw_checked"`, `HW_REMINDER="hw_reminder"`, `LESSON_REMINDER="lesson_reminder"`. All kinds target clients. A coach-directed kind (e.g. homework submitted) does not exist. Only migration: `0001_initial`.

### `notifications/services.py`
`notify(user, kind, text, link="") -> Notification` — creates the row (`created_at=now_local()`). If `user.is_client`, a profile exists, `telegram_chat_id` is set and `notify_telegram` is on, it calls `bot.telegram.send_message(chat_id, text + "\n" + absolute(link))` synchronously inside try/except (logged). `_absolute(link)` prefixes `settings.SITE_URL` for links starting with "/".

### Every `notify(` call site (non-test)
| file:line | kind | text | link |
|---|---|---|---|
| `schedule/services.py:217` (`coach_book`) | BOOKED | «Инструктор записал вас на {slot_when(slot)}» | `client_booking` |
| `schedule/services.py:267` (`coach_move`) | MOVED | «Тренировка перенесена: {slot_when(old)} → {slot_when(new)}» | `client_booking` |
| `schedule/services.py:280` (`coach_cancel`) | CANCELLED_BY_COACH | «Тренировка {slot_when} отменена — пришлите ДЗ за этот день» | `client_homework` |
| `schedule/services.py:299` (`coach_restore`) | BOOKED | «Инструктор записал вас на {slot_when}» | `client_booking` |
| `schedule/services.py:312` (`coach_remove`) | REMOVED | «Вас убрали с тренировки {slot_when}» | `client_booking` |
| `schedule/services.py:388` (`create_slots`) | SLOTS_OPENED | «Открыта запись на {dates_list(days)}» (per client, by their lesson_type, only `notify_new_slots=True`) | `client_booking` |
| `homework/services.py:103` (`check_homework`) | HW_CHECKED | `checked_text(hw)` = «ДЗ за {day_month} проверено[: заметка…]» | `client_homework` + `#hw-<pk>` |
| `bot/reminders.py:37` (`_send_hw`) | HW_REMINDER | «Не забудьте загрузить ДЗ за сегодня» | `client_homework` |
| `bot/reminders.py:85` (`_run_lessons`) | LESSON_REMINDER | «Завтра тренировка в {hm}» | `client_booking` |
Nothing is notified when a client uploads homework. The tests call `notify(` in 9 places (`tests/test_notify.py` etc.).

### Display / views / templates
- `notifications/display.py`: `KIND_DISPLAY` maps kind → (title, icon, tone, action label), e.g. HW_CHECKED = ("ДЗ проверено", "checked", "ok", "Посмотреть заметку"), SLOTS_OPENED = ("Открыта запись","calendar","ok","Выбрать время"). `relative_time(dt, now)`, `decorate(notifications, now)` → list of `{n, title, icon, tone, action, time, unread}`. Fallback is `(get_kind_display(), "clock", "ok", "Открыть")`, so a new Kind should be added to `KIND_DISPLAY`.
- `notifications/views.py`, all `@client_required`:
  - `client_notifications` → `notifications/list.html`
  - `notification_open(pk)` (marks read, redirects only to local "/" links)
  - `notifications_read_all` (POST; HTMX returns `partials/list.html` with `oob` for the badge)
  - `_list_context` gives `items`, `unread_total`, `unread_count`, `profile`
- URLs: `client_notifications` `notifications/`, `notification_open` `notifications/<pk>/open/`, `notifications_read_all` `notifications/read-all/`.
- Templates:
  - `notifications/list.html` (extends `client/base.html`; includes `partials/list.html` and, under `.card.notif-tg`, the `notify_toggle.html` for `telegram_toggle`)
  - `partials/list.html`: `#notif-list.notif-list`, `.notif-head` ("Уведомления", "Новых: N"/"Всё прочитано", «Прочитать все» `button.btn.btn--link`), `article.notif[.notif--unread]` (`.notif__icon.notif__icon--{kind}.notif__icon--{tone}`, `.notif__body`, `.notif__top`, `.notif__title`, `.notif__time`, `.notif__text`, `a.notif__action`, `.notif__dot`); empty state `.empty` «Пока уведомлений нет»
  - `partials/unread_badge.html`: `span#unread-badge` (hidden when 0; with `oob` it has `hx-swap-oob`) containing `span.badge.tabbar__badge`
- **No coach notification page or nav item exists.** Both the `notifications` urls and views are client-only.
- **Unread badge context processor:** `core/context_processors.py::nav(request)` (registered in `config/settings.py` TEMPLATES `context_processors`, last). For clients it returns `{"unread_count": Notification (user, read_at null) count}`. For coaches it returns `{"pending_hw_count": Homework(PENDING).count(), "drive_status": storage.drive_status()}`. Anonymous → `{}`.

---

## 7. Navigation / layout

- `templates/base.html`: `<body class="{% block body_class %}" hx-headers='{"X-CSRFToken": …}'>`, Manrope font (Google Fonts), HTMX 2.0.4 from unpkg CDN, `static/css/app.css`, `static/js/app.js`, `{% block head %}`, `{% block body %}`, `components/toast.html`, `{% block scripts %}`.
- `static/js/app.js`: `showToast(text, ms)`, `openSheet(id)`, `closeSheet(id)` (delegated `[data-sheet-open]`, `[data-sheet-close]`, backdrop click, Escape), listens for the `toast` event (from `HX-Trigger`), `htmx:afterSwap` (opens a sheet if the swap target is inside a hidden one), `htmx:responseError`, `htmx:sendError`, and Django message from `#toast[data-message]`. Exports `window.showToast/openSheet/closeSheet`.
- Client shell `templates/client/base.html` (`body_class` `shell-client`):
  - `{% firstof active_tab request.resolver_match.url_name as tab %}`
  - `main.client-main` with `header.client-header` (logo → `client_booking`, `a.icon-btn` gear → `client_settings`)
  - `nav.tabbar > .tabbar__inner` with 4 `a.tabbar__item`: «Запись» (`client_booking`), «Домашки» (`client_homework`), «Уведомления» (`client_notifications`, includes `notifications/partials/unread_badge.html`), «Прогресс» (`client_progress`). The active one gets `aria-current="page"`.
  - The tabbar is a bottom tab bar on all widths of the client shell (no client sidebar).
- Coach shell `templates/coach/base.html` (`body_class` `shell-coach`):
  - `.coach-layout` > `aside.sidenav` (`.sidenav__brand` logo, `nav.sidenav__nav` with `a.sidenav__item` for «Сегодня» (`coach_today`), «Создать запись» (`coach_create_slots`), «Проверка ДЗ» (`coach_review`, with `homework/partials/review_badge.html` = `span#review-badge > span.badge.sidenav__badge`), «Клиенты и статистика» (`coach_clients`), and `.sidenav__footer` (drive_status partial + logout form)) + `main.coach-main`
  - Clients pages pass `active_tab="coach_clients"` (e.g. `coach_client_edit`)
  - On mobile (<900px) the sidenav becomes a horizontal wrapping top bar (`flex-direction: row`), not a bottom tab bar
- Other templates: `templates/accounts/login.html`, `components/logo.html`, `components/sheet.html` (params `id`, `title`, `text`, `action`, `confirm_label`, `cancel_label`, `danger`), `components/toast.html`. Template tags: `core/templatetags/ui.py` (`gb`, `percent_of`, `phone`), `homework/templatetags/homework_tags.py` (`note_html`, `gb_short`, `percent_of`), `bot/templatetags/bot_tags.py` (`bot_configured`).
- CSS breakpoints in `static/css/app.css`: `@media (min-width: 900px)` at line 347 (desktop sheet: `.shell-coach .sheet-backdrop/.sheet/.sheet__handle`); `@media (max-width: 899px)` at lines 432 (coach-layout/sidenav collapse), 643, 767 and 927; `@media (prefers-reduced-motion: reduce)` at 463 and 815. So the single layout breakpoint is 900px. `--tap: 44px`. `.coach-grid { grid-template-columns: repeat(auto-fit, minmax(380px, 1fr)) }`. `.shell-client .client-main` rule at line 374.
- `app.css` section headers (`/* === … === */`):
  - L467 `T02: клиенты, настройки, уведомления`
  - L555 `T03: запись и создание окон`
  - L648 `T04: домашки, Google Диск, проверка ДЗ`
  - L771 `T05: статистика — «Прогресс» клиента и таблица клиентов`
  - L882 `T06: «Сегодня» инструктора, Telegram`
  - Lines before L467 are the base (`:root`, buttons, fields, sheet, toast, shells) with `/* ---------- … ---------- */` subheaders. The next free section is `T08` or `F2` and goes at the file end.

---

## 8. Tests (`tests/`)
Conftest (`tests/conftest.py`): autouse `_fast_hasher(settings)` (MD5 hasher); `make_client(phone="+77011112233", password="secret-pass", first_name="Айгерим", last_name="Сапарова", lesson_type=INDIVIDUAL, **profile)` factory (creates User role client + `ClientProfile`); `client_user` (= `make_client()`); `coach_user` (phone `+77019998877`, password `coach-pass`, Алия Иванова). The pytest-django `client` fixture is used by tests as the test client. Test modules define local fixtures `logged`/`coach`/`clock`/`ind`/`grp` etc.

| file | covers |
|---|---|
| `test_auth.py` | login/logout, role redirects (13) |
| `test_booking_pages.py` | client «Запись» screen and coach «Создать запись» screen (20) |
| `test_booking_rules.py` | `schedule.services`: capacity, one per day, cancel deadline, kind, started slot, coach_book/move/cancel/restore/remove, toggle_attended, slice_interval, preview, create_slots (22) |
| `test_client_accounts.py` | coach creates client, credentials text, wa link, edit, reset password (13) |
| `test_client_settings.py` | settings page: avatar, notify toggles (`test_toggle_saved_immediately`), remind times, password, coach contact, logout (14) |
| `test_coach_today.py` | «Сегодня»: tiles, attend/cancel/restore/remove/move, add client, queue, not-submitted panel, remind-all, query count (22) |
| `test_createcoach.py` | `createcoach` command (3) |
| `test_css.py` | CSS rules (see below) |
| `test_hw_client_page.py` | client «Домашки» today card and history (5) |
| `test_hw_crypto.py` | Fernet token encryption (2) |
| `test_hw_drive.py` | `DriveStorage` with mocked `make_session` (11) |
| `test_hw_oauth.py` | Drive OAuth connect/callback/disconnect (11) |
| `test_hw_review.py` | coach review queue, check → notify hw_checked, badge (8) |
| `test_hw_upload_local.py` | local upload, video Range (9) |
| `test_models.py` | model constraints (6) |
| `test_notifications_page.py` | notifications tab: list, relative time, open, read-all, foreign access (10) |
| `test_notify.py` | `notify()` creation and Telegram duplication (8) |
| `test_phone.py` | `core.phone` (4) |
| `test_reminders.py` | `send_reminders`: HW at chosen time, lesson reminder, no duplicates (12) |
| `test_seed_demo.py` | seed_demo creates, idempotent, `--reset`, all screens open (4) |
| `test_settings.py` | production SECRET_KEY and SQLite transaction mode (5) |
| `test_shells.py` | client and coach base shells/nav (5) |
| `test_stats_pages.py` | «Прогресс» and «Клиенты и статистика» pages (20) |
| `test_stats_services.py` | `stats.services` (27) |
| `test_telegram.py` | `consume_start`, links, unlink, runbot without a token (13) |
| `test_timeutil.py` | `core.timeutil` (4) |

`tests/test_css.py` rules (parses `static/css/app.css`, flattening `@media`, skipping `@keyframes`):
- `test_colors_only_through_variables_outside_root`: no `#hex` / `rgb(a)` in any rule body except `:root`.
- `test_pills_are_one_chip_base`: classes `kind-pill`, `type-btn`, `chip-btn` must not appear in the CSS or any template.
- `test_segment_selected_state_described_once`: exactly one rule head containing "segmented" with `aria-pressed`/`input:checked`/`is-active`.
- `test_buttons_are_at_least_tap_size[selector]`: the body must contain `min-height: var(--tap)` for `.btn`, `.btn--sm`, `.btn--link`, `.chip`, `.sort-btn`, `.segmented__item`, `.segmented--tabs .segmented__item`, `.ts-link`, `.notif__action`, `.drive-status__link`, `.pick-chip`.
- `test_icon_buttons_are_tap_size`: `.icon-btn--sm` has `height: var(--tap)`.
- `test_no_min_height_below_tap`: any literal `min-height: Npx` must be >= 44.
- `test_inline_ts_link_has_vertical_padding`: `.ts-link` padding top > 0.
- `test_selected_segment_outweighs_modifier_item_rule[--plain|--tabs|--radio]`: specificity of `.segmented__item[aria-pressed="true"]` must exceed `.segmented--X .segmented__item` that sets background or color.

---

## 9. Management commands
- `bot/management/commands/send_reminders.py`: `Command.handle` calls `reminders.run(timeutil.now_local())` and prints `ДЗ: {hw}, тренировки: {lesson}`. No arguments. Intended for cron every 5 minutes (ADR 0008). Logic in section 1.
- `bot/management/commands/runbot.py`: Telegram long polling (needs `TELEGRAM_BOT_TOKEN`).
- `accounts/management/commands/createcoach.py`: see section 1.
- `core/management/commands/seed_demo.py`: `Command(BaseCommand)` with `add_arguments` (`--reset`), `handle`, `_reset(users)`, `_seed()`, `_slots(today)`, `_book(client, kind, d, slots, load, status=ACTIVE)`, `_bookings(client, kind, weekdays, slots, load, today)`, `_homework(clients, trainings, today, rng)`, `_extras(clients, slots, load, today)`.
  - Module data:
    - `COACH={"phone":"+77010000001","first_name":"Алия","last_name":"Иванова"}`
    - `CLIENTS` = 6 tuples `(name, surname, phone +7701000001x, kind, weekdays, diligence)`: 3 individual (Сапарова, Ержанова, Касымова), 3 group (Бекова, Нурланова, Оспанова)
    - `SLOT_STARTS` = 12:00 and 13:00 individual, 14:00 and 15:00 group
    - `HISTORY_DAYS=30, FUTURE_DAYS=14, JOINED_DAYS_AGO=35, PENDING_DAYS=2`
    - `NOTES`, `STUB=b"scolio-demo-video"` (stub files in `media/homework/` when local)
  - Without `--reset` and with existing users it only prints «Демо-данные уже есть — ничего не создано…». Passwords are printed once on creation. Slots are marked `is_demo=True` (removed by `--reset`). `Booking.attended` is set for past active bookings.

---

## Quick reference: facts the planned batch will hit
- Toggle inversion: `accounts/views.py` `client_notify_settings` (`not getattr`). Template `accounts/partials/notify_toggle.html` has the `on` checkbox that is ignored. Test to update: `tests/test_client_settings.py::test_toggle_saved_immediately`. The same partial is also used on the notifications page.
- Hard-coded «20:00»: `schedule/views.py::HW_REMINDER_AT`, rendered in `today_body.html` as `{{ reminder_at }}`. Actual per-client time: `bot.reminders._hw_time`. Test file for the panel: `tests/test_coach_today.py`.
- «+N» chip: `waiting_more` / `NOT_SUBMITTED_CHIPS=4`, `span.name-chip.name-chip--more` (not clickable, no full list).
- Past-slot coach bug: `schedule.services.coach_book`, `coach_move`, `move_targets_many`; the client-side guard is `_slot_started` in `book()`.
- No coach settings, no coach profile model, no coach notifications UI, no coach Telegram linking (`telegram_link` is `@client_required`; `consume_start` writes `ClientProfile`).
- No homework delete/cancel for a client. `Storage.delete(file_id)` exists in `LocalStorage` and `DriveStorage` (used only in `save_homework` replacement). Homework has a DB unique `(client, date)`.
- No slot-delete feature or url. `TimeTemplate` is the template model.
- Schedule/homework/notifications each have only a single `0001_initial` migration (schedule also `0002_slot_is_demo`).