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

### T01 — каркас (готово)
- Проверка: `.venv/Scripts/python -m pytest -q` и `.venv/Scripts/python manage.py check`; один файл — `.venv/Scripts/python -m pytest tests/<файл> -q`. Тесты в `tests/` (корень), `tests/conftest.py` — общие фикстуры.
- `core.timeutil.now_local/today/local_dt` + `default_now()` (для `default=` полей моделей; уважает подмену в тестах).
- `core.phone.normalize_phone/format_phone/wa_digits`, `PHONE_ERROR`.
- `core.htmx.hx_toast(response, text) -> response` — тост через `HX-Trigger {"toast": …}`. Шаблонные фильтры `{% load ui %}`: `gb`, `percent_of`, `phone`.
- `accounts.decorators.client_required`, `coach_required`, `role_home(user) -> url name`; `accounts.forms.LoginForm`. Метки `LessonType`: «Индивидуальные», «Групповые (до 2 человек)».
- **`ClientProfile` автоматически НЕ создаётся** — его создаёт `accounts.services.create_client` (таск 02).
- `notify(user, kind, text, link="")` — в Telegram уходит текст + `SITE_URL + link`. `bot.telegram.send_message(chat_id, text) -> bool` (requests, timeout 5; без токена → False). `homework.storage.drive_status()` → `{"mode": drive|local|off, "used", "total"}` (пока заглушка; адаптеры — таск 04).
- URL (сейчас экраны-заглушки `client/placeholder.html`, `coach/placeholder.html` — заменить своими шаблонами): `home "/"`, `login`, `logout` (POST), `client_settings /settings/`, `client_booking /booking/`, `client_homework /homework/`, `client_notifications /notifications/`, `client_progress /progress/`, `coach_today /coach/`, `coach_create_slots /coach/slots/`, `coach_review /coach/review/`, `coach_clients /coach/clients/`.
- Компоненты: `templates/components/sheet.html` (параметры id, title, summary_label, summary_value, text, action, confirm_label, cancel_label, danger, body_template, hx), `toast.html` (+ django messages), `logo.html` (size, role, href). JS: `openSheet/closeSheet/showToast`, атрибуты `data-sheet-open` / `data-sheet-close`.
- Классы `app.css`: `btn--primary/secondary/outline/danger…`, `card`, `notice`, `status--*`, `chip`, `badge`, `tile`, `avatar`, `field/input`, `switch`, `segmented`, `sheet`, `toast`, `bar`, `table`. Новые стили — добавлять в конец `app.css` своим разделом `/* === Txx: … === */`, общие классы переиспользовать.

### T02 — клиенты, настройки, уведомления (готово)
- `accounts.services`: `generate_password()` (8 симв., без 0/O/l/1/i/o), `create_client(first_name, last_name, phone, lesson_type, password) -> User` (+ профиль), `credentials_text(user, password)`, `whatsapp_link(phone, text)`, `get_coach()`, `set_new_password(user) -> str`.
- `accounts.avatar`: `process_avatar(file) -> bytes`, `save_avatar(user, file)`, `delete_avatar(user)`; `accounts.views.client_profile(user) -> ClientProfile` (get_or_create — используйте его, если профиль может отсутствовать).
- URL: `client_avatar`, `client_avatar_delete`, `client_notify_settings` (POST), `client_password` (POST, HTMX), `coach_clients`, `coach_client_create`, `coach_client_edit` (pk), `coach_client_reset_password` (pk), `notification_open` (pk), `notifications_read_all` (POST).
- **`coach_clients` сейчас объявлен в `accounts/urls.py` → `templates/coach/clients.html` (простой список + шторка «Добавить клиента»).** Таск 05 переносит маршрут в stats (убрать строку из accounts/urls.py и заглушку) и сохраняет шторку добавления и ссылку на карточку клиента.
- `notifications.display`: `relative_time(dt, now)`, `decorate(qs, now)`, `KIND_DISPLAY`; бейдж — `notifications/partials/unread_badge.html` (oob), обёртка `#unread-badge` в клиентской оболочке есть всегда.
- Место под Telegram: `templates/accounts/partials/telegram_connect.html` — кнопка шлёт POST на `telegram_link`, как только URL появится (таск 06).

### T03 — запись и создание окон (готово)
- `schedule.services` (всё по границам выше) + `capacity_for(kind)`, `client_kind(client)`, `client_slots(client, start, end) -> {date: [(slot, state)]}`, `upcoming_bookings(client)`, `slice_interval(start, end, duration_min)`, `save_template`, `delete_template`, `DURATIONS`, `TAKEN_MESSAGE`, `INTERVAL_ERROR`. `coach_restore` шлёт уведомление вида `booked`.
- **`homework_required(client, date)` — используйте его** для «нужно ли ДЗ» (домашки, статистика, напоминания).
- `schedule.dates`: `day_short` «Чт, 12 ноября», `day_full`, `slot_when` «чт, 12 ноября, 13:00», `dates_list`, `time_range`, `windows_count` — для всех русских дат в интерфейсе.
- URL: `client_book` `booking/<slot_id>/book/` POST, `client_cancel` `booking/cancel/<booking_id>/` POST (оба принимают `?day=`), `coach_slots_preview` GET, `coach_template_create` POST, `coach_template_delete` `<pk>` POST. Клиентская доска — `#booking-board` (outerHTML). `coach_today` и `coach_booking_action` — ещё не сделаны (таск 06).
- Плашка на «Записи» про ДЗ («ДЗ за сегодня ещё не загружено / отправлено») смотрит на Homework за сегодня — после таска 04 убедитесь, что она верна.

### T04 — домашки, Google Диск, проверка ДЗ (готово)
- `homework.storage`: `StorageError(.message)`, `LocalStorage`, `DriveStorage(credential)`, `make_session(credential)` (шов HTTP для тестов), `storage_for(name)`, `drive_configured()`, `parse_range(h, size)`, `video_ext`; `drive_status()` → `{mode, used, total, configured}`; `QUOTA_TTL=600`.
- `homework.services`: `validate_upload`, `save_homework(...)` (заменяет непроверенное ДЗ, удаляет старый файл), `check_homework(hw_id, note)`, `pending_queue()`, `checked_text(hw)`, `HomeworkError`; `homework.crypto.encrypt/decrypt/DecryptError`; `homework.oauth.auth_url/exchange_code/OAuthError`.
- Загрузка: `upload_start` POST → JSON `{upload_url, method, ticket, chunk_size, same_origin}`; локальный PUT → 308, последний кусок 201 `{"id"}`; `upload_finish` POST(ticket, file_id) → `{"ok","redirect"}`. Ссылка `hw_checked` → `/homework/#hw-<id>`.
- Фильтры `{% load homework_tags %}`: `note_html` (кликабельные `[m:ss]`), `gb_short`. Низ меню инструктора — `templates/homework/partials/drive_status.html`, счётчик — `review_badge.html`.
- На «Домашках» клиента плитка «N дней подряд» ждёт `stats.services.streak` (таск 05 подключает).

### T05 — статистика (готово)
- `stats.services`: `day_status`, `statuses`, `streak`, `best_streak`, `hw_ratio`, `period_summary`, `clients_table(period_days, kind, laggards, q, sort, desc)`, `last_hw_label(last, today)`, `lesson_type_of(client)`.
- **`coach_today_kpis()` → `{trainings, clients, free_slots, pending, hw_done, hw_required, week_rate}`** (week_rate — целый %) — для плиток «Сегодня».
- URL: `client_progress` (`?mode=range&from=YYYY-MM&to=YYYY-MM`), `coach_clients` теперь в stats (`templates/coach/clients.html`), `coach_clients_table` (HTMX), `coach_client_toggle_type` (POST pk).
- `accounts.views.coach_clients` — мёртвый код (маршрут убран).

### T06 — «Сегодня», Telegram, напоминания (готово)
- `bot.services`: `is_configured()`, `create_link(user)`, `consume_start(token, chat_id)`, `unlink(user)`, `TOKEN_TTL`; `bot.reminders`: `run(now)`, `remind_all_now()`, `hw_pending_clients(today)`, `reminded_today_ids(today)`. Команды `runbot`, `send_reminders`.
- URL: `telegram_link`, `telegram_unlink` (bot); `coach_today`, `coach_booking_action` (pk, action attend|move|cancel|restore|remove), `coach_slot_book`, `coach_move_targets`, `coach_remind_all` (живёт в schedule). Тег `{% load bot_tags %}{% bot_configured %}`.
- **Не включено:** `templates/accounts/partials/telegram_disconnect.html` нигде не подключён — `notify_toggle.html` показывает блок Telegram только без chat_id (доделывает таск 07).
