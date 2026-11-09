# Интерфейсы и правила проекта

Каждый исполнитель читает этот файл первым. Имена здесь обязательны: не переименовывать, не дублировать. Карта текущего кода — `notes.md` рядом. Читай её вместо исследования с нуля.

## Правила проекта

- **Окружение:**
  - Python 3.11+ (без синтаксиса только для 3.12), Django 5.2, pytest + pytest-django.
  - Интерпретатор: `.venv/Scripts/python`.
  - Проверка: `.venv/Scripts/python -m pytest -q` и `.venv/Scripts/python manage.py check`; новые миграции — `makemigrations`.
- **Время** — только `core.timeutil` (`now_local()`, `today()`, `local_dt(d, t)`). Тесты подменяют `core.timeutil.now_local`.
- **Тесты не ходят в сеть:** швы `bot.telegram.send_message`, `homework.storage.make_session`, `homework.storage.get_storage`.
- **Где живут правила:**
  - бизнес-правила записи и окон — только `schedule/services.py`;
  - «нужно ли ДЗ» — только `schedule.services.homework_required(_ids)`.
- **Уведомления:**
  - любое уведомление идёт через `notifications.services` (`notify`, `notify_coach`, `log_action`); `Notification.objects.create` напрямую не вызывать;
  - Telegram отправляет только `notify()`.
- **Макеты и тексты:**
  - эталон вида и текстов — `design/mockups/v2/*.html` (отрисованный экран) и `*.source.txt` (исходник с интерактивными состояниями: диалоги, циферблат, подтверждения);
  - тексты UI — дословно оттуда, а где их нет — из `spec.md`;
  - inline-стили макета переносятся в классы.
- **CSS:**
  - один файл `static/css/app.css`; новые стили — в конец, разделом `/* === Txx: … === */`, где Txx — номер таска этой сборки (`V01`…);
  - цвета вне `:root` — только `var(--…)`;
  - кнопки — `min-height: var(--tap)`;
  - `tests/test_css.py` должен проходить.
- **Шаблоны:**
  - `templates/base.html` → `client/base.html` / `coach/base.html`;
  - фрагменты — `templates/<app>/partials/`;
  - JS — `static/js/<экран>.js`, без библиотек и сборки.
- **Доступ:** `accounts.decorators.client_required` / `coach_required`.
- **Изменяющие действия** — POST с CSRF; HTMX берёт токен из `hx-headers` на `<body>`.
- **Секреты** только из `.env`. Деплойные конфиги не писать.
- **Коммиты** делает оркестратор, не исполнитель.

### Договорились с пользователем — не пересматривать

- «Пока не пиши никакие конфиги для серверов. Пока локально сделаем» — этап 8 отложен (R73)
- ДЗ принимается весь день до 23:59 по Алматы, а не «до 22:00», как в макете (ADR 0010)
- В режиме разработки без Google Диска видео хранятся локально в `media/homework/`
- «Потом (по желанию)» — PWA, web-push, автоудаление видео — в сборку не брали (R77)
- Код пишется под Python 3.12+, но совместим с 3.11 (на ПК сейчас 3.11)
- (эта сборка) «Да удаляй» — при замене и удалении ДЗ файл удаляется с Google Диска
- (эта сборка) «Да давай» — отметка «Не пришёл»: клиенту уведомление, за день нужно ДЗ

## Границы, решённые в спецификации

### core
- `core/grammar.py` (новый):
  - `is_female(user) -> bool` — True, если `user.last_name` оканчивается на «а»/«я» (без учёта регистра); фамилии нет — по `first_name`.
  - `verb(user, masc: str, fem: str) -> str`.
- `core/context_processors.py::nav`: `unread_count` теперь отдаётся **обеим** ролям (непрочитанные `Notification` пользователя). У инструктора по-прежнему ещё `pending_hw_count`, `drive_status`.

### accounts
- `ClientProfile`:
  - `remind_hw_at` — CharField(5), без choices: «ЧЧ:ММ» или `"off"`, default `"20:00"`;
  - **новое** `remind_options` — JSONField, default `default_remind_options()` → `["19:00","20:00","21:00"]` (порядок добавления, самый старый первым);
  - `REMIND_CHOICES` удаляется — читай `remind_options`.
- **новое** `CoachSettings(user OneToOne related_name="coach_settings")`:
  - `telegram_chat_id` (BigInteger null);
  - `notify_telegram`, `notify_client_booked`, `notify_client_cancelled`, `notify_hw_uploaded` (bool, default True);
  - `morning_summary_at` (CharField(5), `MORNING_CHOICES = ["08:00","09:00","10:00","off"]`, default `"09:00"`).
- `accounts.services` (новое):
  - `coach_settings(user) -> CoachSettings` — get_or_create.
  - `REMIND_MAX = 3`.
  - `add_remind_time(profile, hhmm) -> (selected: str, replaced: str | None)`:
    - проверяет «ЧЧ:ММ», минуты кратны 5, иначе `ValueError`;
    - если время уже есть — только выбирает его;
    - иначе дописывает в конец и, если стало больше 3, выкидывает первый элемент;
    - ставит `remind_hw_at`, сохраняет.
  - `set_remind_time(profile, value) -> None` — значение из `remind_options` или `"off"`, иначе `ValueError`.
  - `update_coach_profile(user, first_name, last_name, phone) -> User` — нормализует телефон (`core.phone.normalize_phone`); занят другим → `ValueError(PHONE_TAKEN)`.
- Вьюхи и URL-имена (новые):
  - `coach_settings_page` `coach/settings/`;
  - `coach_profile_save` `coach/settings/profile/`;
  - `coach_avatar` `coach/settings/avatar/`;
  - `coach_avatar_delete` `coach/settings/avatar/delete/`;
  - `coach_password` `coach/settings/password/`;
  - `coach_notify_settings` `coach/settings/notify/`;
  - клиентский `client_notify_settings` принимает `field` + `on`, `remind_hw_at`, `remind_custom` (ЧЧ:ММ).
- Переключатель (оба экрана): POST `field=<name>` и `on=1`, если включён; отсутствие `on` = выключен. Сервер присваивает значение, не инвертирует.

### schedule
- `Booking.Status.NO_SHOW = "no_show"` («Не пришёл»).
- `schedule.services`:
  - `DURATION_MIN = 15`, `DURATION_MAX = 240`, `DURATIONS = (45, 60, 90)` — пресеты.
  - `parse_duration(value) -> int` — `ValueError` вне 15..240.
  - `slot_started(slot, now=None) -> bool` — публичная, вместо `_slot_started`.
  - `attendance(booking, now=None) -> "auto"|"marked"|"waiting"|"no_show"|"cancelled"` — для отображения:
    - `"auto"` — ACTIVE и окно началось;
    - `"marked"` — `attended=True` до начала;
    - `"waiting"` — ACTIVE до начала;
    - `"no_show"` — статус NO_SHOW;
    - `"cancelled"` — остальные статусы.
  - `mark_no_show(booking_id) -> Booking` — только ACTIVE и окно началось, иначе `BookingError`. Ставит NO_SHOW и вызывает notify клиенту (kind `NO_SHOW`, «Вы не пришли на тренировку {slot_when} — пришлите ДЗ за этот день», ссылка `client_homework`).
  - `coach_restore` принимает и CANCELLED_BY_COACH, и NO_SHOW.
  - `coach_book` и `coach_move` → `BookingError("Это время уже прошло — выберите другое")` для начавшегося окна. `move_targets(_many)` и `bookable` в расписании не предлагают начавшиеся окна.
  - `schedule_days(today) -> list[{"date", "label", "people"}]` — сегодня (всегда) и каждый будущий день, где есть Slot; `people` — число ACTIVE-записей.
  - `day_rows(d, now) -> list[dict]` — строки расписания дня (перенос `_day_rows` из views в сервис, с полем `attendance` у каждого человека).
  - `Window = (start: time, end: time, kind: str)`; `build_windows(start, end, duration_min, kind) -> list[Window]` (нарезка шаблона, как `slice_interval`).
  - `window_conflicts(day, windows) -> dict[int, str]` — индекс окна → текст «Пересекается с 12:00–13:00» (с другим новым окном или с существующим Slot дня). Отдельно: «Конец должен быть позже начала», «Окно короче 15 минут».
  - `create_windows(days, windows, notify_clients: bool) -> int`:
    - перед созданием проверяет `window_conflicts` для каждого дня; есть конфликт → `BookingError`;
    - пропускает прошедшие дни;
    - capacity — по kind;
    - уведомление клиентам — как в старом `create_slots`.
  - `existing_slots(days) -> {date: [{"slot", "people": [User], "started": bool}]}`.
  - `delete_slot(slot_id) -> list[User]`:
    - начавшееся окно → `BookingError("Окно уже началось — удалить нельзя")`;
    - активным клиентам — notify `CANCELLED_BY_COACH` с текстом отмены тренировки;
    - Slot удаляется; возвращает уведомлённых.
- URL-имена (новые):
  - `coach_slot_delete` `coach/slots/<int:slot_id>/delete/` (POST);
  - `coach_today` принимает `?day=YYYY-MM-DD` (HTMX — только тело дня).
  - Действие `no_show` добавляется в `coach_booking_action`.

### homework
- `homework.services.delete_homework(client, hw_id) -> None`:
  - только своё и `PENDING` (любой даты), иначе `HomeworkError`; заменить можно только сегодняшнее (`validate_upload` как сейчас);
  - удаляет строку; после commit — `storage_for(hw.storage).delete(file_id)`;
  - `notify_coach(HW_UPLOADED, actor=client, "удалил(а) ДЗ за {day_month}")`.
- `save_homework`: после сохранения вызывает `notify_coach(HW_UPLOADED, …)` с текстом «загрузил(а) ДЗ (м:сс)» или «заменил(а) видео ДЗ (м:сс)»; ссылка — `coach_review?hw=<pk>`.
- `check_homework` на удалённый id → `HomeworkError("Клиент удалил это видео")`.
- URL: `homework_delete` `homework/<int:pk>/delete/` (POST).

### notifications
- `Notification`: **новое** поле `actor` CharField(120, blank) — имя действующего лица («Вы» для действий инструктора).
- `Notification.Kind` (новые): `CLIENT_BOOKED`, `CLIENT_CANCELLED`, `HW_UPLOADED`, `COACH_ACTION`, `MORNING_SUMMARY`, `NO_SHOW`.
- `notifications.services`:
  - `notify(user, kind, text, link="", actor="", read=False) -> Notification`:
    - клиенту — как раньше;
    - инструктору — Telegram, если `coach_settings.telegram_chat_id` и `notify_telegram` и `kind_allowed(settings, kind)`;
    - `COACH_ACTION` в Telegram не уходит никогда;
    - текст в Telegram — `f"{actor} {text}"`, если actor.
  - `notify_coach(kind, actor, text, link="") -> Notification | None` — получатель `accounts.services.get_coach()`; `actor` — User или строка; имя — `display_name`.
  - `log_action(text, link="") -> Notification | None` — `COACH_ACTION`, `actor="Вы"`, `read=True`.
  - `COACH_FILTERS = {"all": None, "bookings": [CLIENT_BOOKED, CLIENT_CANCELLED], "homework": [HW_UPLOADED], "mine": [COACH_ACTION]}`.
- Вызовы клиентских действий:
  - `schedule.services.book` → `notify_coach(CLIENT_BOOKED, client, "записал(ась) на {slot_when}", link=coach_today?day=…)`;
  - `cancel_by_client` → `notify_coach(CLIENT_CANCELLED, …)`.
- Вьюхи и URL (инструктор):
  - `coach_notifications` `coach/notifications/` (`?f=all|bookings|homework|mine`);
  - `coach_notifications_read_all` `coach/notifications/read-all/`;
  - `notification_open` работает для обеих ролей.
- **Где вызывается `log_action`** — во вьюхах инструктора, после успешного вызова сервиса (сервисы не знают, кто нажал). Список действий — история 26 в `spec.md`.

### bot
- `bot.services.consume_start` пишет `telegram_chat_id` в `CoachSettings` инструктора или `ClientProfile` клиента. `unlink(user)` — так же. `telegram_link` / `telegram_unlink` — `login_required`, обе роли.
- `bot.reminders`:
  - `_hw_time(client)` разбирает любое «ЧЧ:ММ»;
  - **новое** `_run_morning(now) -> int` и `morning_text(today) -> str`;
  - `run(now)` возвращает `{"hw", "lesson", "morning"}`.

## Что построили таски

(дописывается по мере сборки)

### 01 построил
- `core.grammar.is_female(user)`, `verb(user, masc, fem)`; `accounts.models.default_remind_options()`, `ClientProfile.remind_options`, `CoachSettings` (+ `MORNING_CHOICES`); `accounts.services.coach_settings(user)`; `Booking.Status.NO_SHOW`; `Notification.actor`, новые `Kind`.
- `notifications.services.notify(user, kind, text, link="", actor="", read=False)`, `notify_coach(kind, actor, text, link="")`, `log_action(text, link="")`, `kind_allowed(coach_settings, kind)`, `COACH_FILTERS`, `COACH_KIND_SWITCH`; `notifications.display.day_title(day, today)`, `coach_groups(qs, now)`; `homework.services.duration_mss(sec)`.
- URL: `coach_notifications` (`?f=`), `coach_notifications_read_all`, `coach_settings_page`; `notification_open`/`notifications_read_all` — обе роли. Бейджи `#coach-unread-badge` (меню) и `#coach-bell-badge` (колокольчик), OOB после read-all.
- Выход из аккаунта инструктора — только в «Настройках» (как в макете 06). `ClientProfile.REMIND_CHOICES` пока остаётся константой — убрать в 03.

### 02 построил
- `schedule.services`: `DURATION_MIN/MAX`, `DURATIONS`, `PAST_MESSAGE`, `Window(start, end, kind)`, `parse_duration`, `slot_started`, `attendance`, `mark_no_show`, `coach_restore` (и NO_SHOW), `schedule_days`, `day_rows` (у человека `attendance`, `can_attend`, `can_no_show`, `no_show`), `build_windows`, `window_conflicts`, `create_windows`, `existing_slots`, `delete_slot`. Удалены `slice_interval`, `preview_slots`, `create_slots`, `_slot_started`.
- URL `coach_slot_delete` (POST); `coach_today?day=`; действие `no_show`. `schedule.dates.day_when`, `length`, `schedule_title`. `core.grammar.is_female`: фамилия на а/я ИЛИ имя на а/я.

### 03 построил
- `accounts.services`: `REMIND_MAX`, `REMIND_OFF`, `parse_remind_time(value)`, `add_remind_time(profile, hhmm)`, `set_remind_time(profile, value)`. `ClientProfile.REMIND_CHOICES` удалена.
- `homework.services.delete_homework(client, hw_id)`; URL `homework_delete` (POST). Удаление старого файла при замене — после commit.
- `templates/accounts/partials/notify_toggle.html` принимает `toggle_action` (URL формы; по умолчанию `client_notify_settings`) и шлёт `on=1` — переиспользовать в настройках инструктора. Без HTMX настройки уведомлений редиректят на страницу.
