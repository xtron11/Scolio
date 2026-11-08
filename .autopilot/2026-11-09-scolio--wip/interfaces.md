# Интерфейсы и правила проекта

Читается каждым исполнителем первым. Имена здесь — обязательны: не переименовывать, не дублировать.

## Правила проекта

- Python 3.11+ (без синтаксиса 3.12-only), Django 5.2, pytest + pytest-django. Окружение: `.venv` в корне, `python -m pip install -r requirements.txt`.
- Проверка одной командой: `python -m pytest -q` (и `python manage.py check`). Тесты никогда не ходят в сеть: Drive и Telegram подменяются.
- Время: **только** через `core.timeutil` — `now_local()`, `today()`, `local_dt(date, time)`. Никаких `date.today()` / `datetime.now()` в коде приложений. Тесты подменяют `core.timeutil.now_local`.
- Тексты интерфейса — русские, дословно из макетов `design/mockups/*.html`, где они есть. Макет — эталон вида: структура блоков, inline-стили макета переносятся в классы `static/css/app.css`, цвета — только `var(--…)`.
- Шаблоны: `templates/base.html` → `templates/client/base.html` и `templates/coach/base.html`. Экранные шаблоны — `templates/<app>/…`. HTMX-фрагменты — `templates/<app>/partials/…`.
- Общие UI-элементы (`templates/components/`): `sheet.html` (шторка подтверждения), `toast.html`; JS-хелперы в `static/js/app.js`: `showToast(text)`, открытие/закрытие шторок; сервер может вызвать тост заголовком `HX-Trigger: {"toast": "текст"}`.
- Доступ: декораторы `accounts.decorators.client_required`, `coach_required` (не тот role → редирект на свою главную; аноним → вход).
- Все изменяющие действия — POST с CSRF; HTMX получает CSRF через `hx-headers` на `<body>`.
- Секреты только из `.env`; значения никогда не пишутся в код, тесты, логи.
- Деплойные конфиги не писать (решение пользователя).
- Коммиты не делает исполнитель — их делает оркестратор.

## Границы, решённые в спецификации

### core (служебный пакет, не приложение с моделями)
- `core/timeutil.py`: `now_local() -> datetime` (aware, Asia/Almaty), `today() -> date`, `local_dt(d: date, t: time) -> datetime` (aware).
- `core/phone.py`: `normalize_phone(raw: str) -> str` (`+7XXXXXXXXXX`, иначе `ValueError`), `format_phone(p) -> "+7 701 234 56 78"`, `wa_digits(p) -> "77012345678"`.
- `core/context_processors.py`: `nav(request)` → `unread_count` (клиент), `pending_hw_count` (инструктор), `drive_status` (инструктор; из `homework.storage.drive_status()`).

### accounts
- `User` (`AUTH_USER_MODEL = "accounts.User"`): `phone` (unique, USERNAME_FIELD), `first_name`, `last_name`, `role` (`User.Role.CLIENT="client"`, `COACH="coach"`), `avatar` (ImageField, `upload_to="avatars/"`, null), `date_joined`, `is_active`, `is_staff`. Свойства: `full_name` («Фамилия Имя»), `display_name` («Имя Фамилия»), `initials`, `is_coach`, `is_client`.
- `ClientProfile` (`user.profile`, related_name `profile`): `lesson_type` (`LessonType.INDIVIDUAL="individual"`, `GROUP="group"` — enum в `accounts.models.LessonType`, им же пользуется `schedule`), `telegram_chat_id` (BigInteger null), `remind_hw_at` (CharField choices `"19:00" "20:00" "21:00" "off"`, default `"20:00"`), `notify_telegram`, `notify_lesson_reminder`, `notify_new_slots` (bool, default True).
- `accounts.services`: `generate_password() -> str`, `create_client(first_name, last_name, phone, lesson_type, password) -> User`, `credentials_text(user, password) -> str`, `whatsapp_link(phone, text) -> str`, `get_coach() -> User | None` (первый активный coach).
- URL-имена: `login`, `logout`, `home` (редирект по роли), `client_settings`, `coach_clients` (живёт в stats, см. ниже), `coach_client_create`, `coach_client_edit` (pk), `coach_client_reset_password` (pk).

### schedule
- `TimeTemplate(coach, start_time, end_time)`; `Slot(date, start_time, end_time, kind, capacity)` + `UniqueConstraint(date, start_time)`; `Booking(client, slot, date, status, attended, created_at, reminder_sent_at null)`, `Booking.Status.ACTIVE="active" CANCELLED_BY_CLIENT CANCELLED_BY_COACH REMOVED_BY_COACH` (значения из брифа).
- `schedule.services` (вся бизнес-логика записи — только здесь; вьюхи ничего не проверяют сами):
  - `class BookingError(Exception)` — `.message` для пользователя.
  - `slot_state_for(client, slot) -> "free"|"mine"|"full"|"blocked"`.
  - `book(client, slot_id) -> Booking` (клиентом; все правила + select_for_update).
  - `cancel_by_client(client, booking_id) -> Booking`.
  - `can_client_cancel(booking) -> bool`, `cancel_deadline(booking) -> datetime`.
  - `coach_book(client_id, slot_id) -> Booking`, `coach_move(booking_id, new_slot_id) -> Booking`, `coach_cancel(booking_id)`, `coach_restore(booking_id)`, `coach_remove(booking_id)`, `toggle_attended(booking_id) -> Booking` — каждое, кроме attended, вызывает `notify()`.
  - `move_targets(booking, date) -> list[Slot]`, `bookable_clients(slot) -> list[User]`.
  - `active_booking_on(client, date) -> Booking | None`.
  - `homework_required(client, date) -> bool` — True, если нет активной записи на этот день и дата ≥ даты создания аккаунта.
  - `preview_slots(days, start, end, duration_min, kind) -> list[dict]` (`date,start,end,kind,exists`), `create_slots(items, notify_clients: bool) -> int`.
- URL-имена: `client_booking`, `client_book` (POST), `client_cancel` (POST), `coach_today`, `coach_create_slots`, `coach_slots_preview`, `coach_booking_action` (POST, pk + action), `coach_template_*`.

### notifications
- `Notification(user, kind, text, link, created_at, read_at null)`, `Notification.Kind` — 8 значений из брифа.
- `notifications.services.notify(user, kind, text, link="") -> Notification` — единственная точка; Telegram — через `bot.telegram.send_message(chat_id, text) -> bool` (никогда не бросает).
- URL-имена: `client_notifications`, `notification_open` (pk → отметить и редирект), `notifications_read_all` (POST).

### homework
- `Homework(client, date, drive_file_id, duration_sec, status, coach_note, checked_at null, uploaded_at, storage)`; `Homework.Status.PENDING/CHECKED`; `storage` — `"drive"|"local"`; `UniqueConstraint(client, date)`.
- `DriveCredential` (одна строка): `refresh_token_encrypted`, `connected_at`, `root_folder_id`; `DriveFolder(client 1:1, folder_id)`.
- `homework.storage`:
  - `get_storage() -> Storage | None`; `drive_status() -> {"mode": "drive"|"local"|"off", "used": int|None, "total": int|None}`.
  - `Storage.start_upload(client, date, filename, size, mime) -> {"upload_url": str, "method": "PUT"}`
  - `Storage.finish_upload(client, date, upload_ref) -> file_id` (Drive: ID из ответа последнего куска; Local: путь).
  - `Storage.open_range(file_id, range_header: str|None) -> (status:int, headers:dict, iterator)`; `Storage.delete(file_id)`.
- `homework.crypto`: `encrypt(str) -> str`, `decrypt(str) -> str`.
- `homework.services`: `save_homework(client, date, file_id, duration_sec, storage_name) -> Homework`, `check_homework(hw_id, note) -> Homework` (→ `notify(hw_checked)`), `pending_queue() -> QuerySet`.
- URL-имена: `client_homework`, `homework_upload_start`, `homework_upload_finish`, `homework_local_upload` (dev, PUT), `homework_video` (pk), `coach_review` (+ `?hw=<id>`), `coach_review_check` (POST), `drive_connect`, `drive_callback` (`/drive/callback/`), `drive_disconnect`.

### stats
- `stats.services` (чистые функции над моделями, без запросов в цикле по дням, где можно): `day_status(client, d) -> str`, `statuses(client, start, end) -> dict[date, str]`, `streak(client) -> int`, `best_streak(client) -> int`, `hw_ratio(client, start, end) -> (x, y)`, `period_summary(client, start, end) -> {"hw_done","training","missed"}`, `coach_today_kpis() -> dict`, `clients_table(period_days, kind, laggards, q, sort, desc) -> list[dict]`.
- URL-имена: `client_progress`, `coach_clients`, `coach_clients_table` (HTMX-фрагмент), `coach_client_toggle_type` (POST).

### bot
- `bot.telegram.send_message(chat_id, text) -> bool`; `bot.models.TelegramLinkToken(user, token, created_at, used_at)`; `bot.services.create_link(user) -> url`, `bot.services.consume_start(token, chat_id) -> str` (текст ответа; чистая функция — тестируется без сети).
- Команды: `runbot`, `send_reminders`; `bot.reminders.run(now) -> {"hw": n, "lesson": m}`; `bot.reminders.remind_all_now() -> n` (кнопка инструктора).
- URL-имена: `telegram_link` (POST), `telegram_unlink` (POST), `coach_remind_all` (POST).

## Швы для тестов
- `core.timeutil.now_local` — подмена времени.
- `bot.telegram.send_message` — подмена отправки.
- `homework.storage.get_storage` — подмена хранилища (тесты используют `LocalStorage` во временной папке `MEDIA_ROOT`).

## Что построили завершённые таски
(дописывается оркестратором после каждого таска)
