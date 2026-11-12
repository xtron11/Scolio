# Архитектура Scolio

Django 5.2 + HTMX, серверные шаблоны, без SPA. Одна БД (SQLite по умолчанию, PostgreSQL через `DATABASE_URL`). Интерфейс русский, пояс Asia/Almaty.

## Приложения и границы

- `core` — служебный пакет без моделей: `timeutil` (`now_local`, `today`, `local_dt`, `default_now`), `phone` (нормализация `+7XXXXXXXXXX`), `htmx.hx_toast`, фильтры `ui`, context processor `nav` (счётчики и статус Диска для меню), команда `seed_demo`.
- `accounts` — `User` (вход по телефону, роль client/coach), `ClientProfile` (тип занятий, настройки уведомлений, `telegram_chat_id`). Клиентов создаёт инструктор (`create_client`); доступ — декораторы `client_required` / `coach_required`.
- `schedule` — `Slot`, `Booking`, `TimeTemplate`. Вся бизнес-логика в `schedule/services.py`; `schedule/dates.py` — русские форматы дат.
- `homework` — `Homework`, `DriveCredential`, `DriveFolder`. `storage.py` (адаптеры), `services.py` (сдача/проверка), `crypto.py` (Fernet), `oauth.py` (подключение Диска).
- `notifications` — `Notification`; `notify()` пишет на сайт и дублирует в Telegram; `display.py` — подписи и относительное время.
- `stats` — чистые функции над моделями (`day_status`, `streak`, `client_tiles`, `client_card`, `coach_today_kpis`); своих данных нет. Таблицы статистики по клиентам нет (ADR 0028).
- `bot` — Telegram: `telegram.send_message`, привязка чата по одноразовому токену (`TelegramLinkToken`, живёт 30 минут), `reminders`, команды `runbot` и `send_reminders`.

## Поток данных

- Запись: вьюха -> `schedule.services.book/cancel_*/coach_*` (правила, `select_for_update`; на SQLite транзакции `IMMEDIATE`) -> `notify()` -> `Notification` + `bot.telegram.send_message` (синхронно, не бросает исключений, без токена возвращает False).
- Видео ДЗ: браузер -> `upload_start` (JSON: `upload_url`, `ticket`, `chunk_size`) -> куски напрямую в Google Диск (в dev — на локальный PUT-эндпойнт) -> `upload_finish` -> `save_homework`. Просмотр — через прокси `homework_video` с поддержкой Range. Инструктор проверяет в `coach_review` -> `check_homework` -> `notify(hw_checked)`.
- Хранилище выбирает `get_storage()`: Диск подключён -> Drive; иначе при DEBUG -> Local; иначе None.
- Напоминания: cron раз в 5 минут -> `bot.reminders.run(now)`: ДЗ в выбранный клиентом час (если `homework_required` и не сдано, раз в день) и тренировка завтра (с 18:00 накануне, раз на запись). Повторный запуск ничего не дублирует.
- Статистика считается на лету из `Booking` и `Homework` через `homework_required`.

## Договорённости

- Время — только `core.timeutil`; тесты подменяют `core.timeutil.now_local`.
- «Нужно ли ДЗ» — только `homework_required` / `homework_required_ids`: нужно, если нет активной записи на день и дата не раньше создания аккаунта.
- Правила записи — только в `schedule.services`; ошибки — `BookingError(.message)` для пользователя.
- Шаблоны: `templates/base.html` -> `client/base.html` (`shell-client`) / `coach/base.html` (`shell-coach`); экраны в `templates/<app>/`, HTMX-фрагменты в `partials/`; общие `components/` (`sheet`, `toast`, `logo`). Тост с сервера — заголовок `HX-Trigger {"toast": …}` (`core.htmx.hx_toast`).
- Изменяющие действия — POST с CSRF; все маршруты подключены в `config/urls.py` без префиксов.
- Стили — один `static/css/app.css`; цвета через `var(--…)`, кнопки не ниже `--tap`; JS по экрану в `static/js/`, общий — `app.js` (`showToast`, шторки `openSheet/closeSheet`, атрибуты `data-sheet-open/close`).
- Секреты только из `.env`, в код, тесты и логи не попадают.
- Тестовые швы: `core.timeutil.now_local`, `bot.telegram.send_message`, `homework.storage.make_session`, `homework.storage.get_storage` (в тестах `LocalStorage` во временном `MEDIA_ROOT`). Сеть в тестах недопустима.

## Доработки (сборка 2026-11-09-scolio-v2)

- Уведомления инструктора — та же `Notification` с полем `actor`; события клиентов идут через `notify_coach`, её действия — через `log_action` (сразу прочитаны, в Telegram не уходят). Telegram инструктора — `CoachSettings.telegram_chat_id` и переключатели по видам событий.
- Расписание: `schedule.services.schedule_days`/`day_rows` — сегодня и будущие дни с окнами; посещаемость вычисляется (`attendance`), «Не пришёл» — статус `NO_SHOW`.
- Окна: набор `Window(start, end, kind)` применяется к каждому выбранному дню; `window_conflicts` запрещает пересечения и прошедшее время; `delete_slot` уведомляет записанных и удаляет окно каскадом.
- Напоминание о ДЗ: `ClientProfile.remind_options` (до 3, вытесняется самое старое) + `remind_hw_at`. Утренняя сводка — `bot.reminders._run_morning` внутри `send_reminders`.

## Клиентская оболочка (сборка 2026-11-11-client-redesign, ADR 0018–0022)

- Вход клиентки -> `role_home` -> `/home/` (`accounts.views.client_home`: карточка дня `day_card`, серия `streak_card`, окна `schedule.views.home_windows`, заметка `last_note_card`). Инструктор -> `coach_today`.
- Страницы клиентки: `/home/`, `/booking/`, `/booking/week/` (`client_week`), `/booking/mine/` (`client_bookings`), `/homework/`, `/progress/`, `/notifications/`, `/settings/`, `/settings/password/` (`client_password`). `client_book`/`client_cancel` принимают `?from=booking|week|mine|home` и перерисовывают свою доску (`#booking-board`, `#week-board`, `#bookings-board`); для `home` — `HX-Redirect`.
- Шаблоны: `client/base.html` (блоки `topbar`, `content`, `bottom`; body-класс `shell-client`), `components/client_nav.html` (5 пунктов, центральный — домашки; `#unread-badge` — сам пункт «Уведомления»), `components/back_header.html`, `schedule/partials/book_sheet.html` (контекст — `schedule.views.book_sheet_context`). Вход — `accounts/login.html`, body-класс `page-auth`.
- Стили: токены `--ab-*` в `:root`, правила клиентки только под `.shell-client`/`.page-auth`; `.shell-client { --tabbar-h: 108px; --font: var(--ab-text) }`; шрифты Manrope, Golos Text, Unbounded — одна ссылка Google Fonts в `base.html`. Эталон обеих ролей — `design/mockups/v4/*.dc.html` (v3 и v2 устарели).
- Отображение уведомлений клиентки — `notifications.display.CLIENT_KIND_DISPLAY`/`client_groups`; инструктора — `coach_row`/`coach_groups` (заголовки собираются при показе разбором текста, ADR 0027).
- Общие помощники: `core.grammar.dative_name(user)`, `pronoun`; `schedule.dates` (`day_month_short`, `weekday_acc`, `dates_span`); `homework.services.note_excerpt`; `stats.services.streak_caption`; фильтр `note_html_plain`.

## Оболочка инструктора (сборка 2026-11-12-design-v4, ADR 0023–0030)

- Только телефон: обе оболочки — колонка `max-width: 480px`. `coach/base.html` (`body.shell-coach`, `main.coach-main`; блоки `topbar`, `content`, `bottom`) + `components/coach_nav.html` (Сегодня, Клиенты, «Создать запись» в центре, Проверка ДЗ с бейджем, Уведомления; `#coach-unread-badge` обновляется OOB). Стили — под `.shell-coach`, токены `--ab-*` общие с клиенткой.
- Экраны и границы:
  - `schedule` — Сегодня/Все записи (`coach_today`, `coach_week`), окна и шторки (запись, перенос, назначение, «Пришла» только на сегодня), «Создать запись» с наборами окон (`TimeTemplate.windows`) и итогом `coach_slots_done`; отмена без ДЗ — `Booking.hw_waived`, учитывает `homework_required` и `stats` (день не `missed`).
  - `accounts` — Клиенты: плитки (`stats.client_tiles`), карточка (`stats.client_card`), запись клиента, «Добавлен» (пароль один раз из сессии), изменить/сброс пароля; Настройки, профиль, пароль инструктора.
  - `homework` — `coach_review`: ждущие, проверенные, одно видео, «Проверять подряд» (состояние в адресе); правка заметки проверенного — без уведомления.
  - `notifications` — лента инструктора (`coach_row`, фильтр «Мои действия» `?f=mine`); события клиентов — `notify_coach`, свои действия — `log_action`.
- URL-имена и пути инструктора стабильны: на них ссылаются `Notification.link` в базе и e2e. Подробный список имён и контрактов — `interfaces.md` сборки.

## Тесты

- Django-слой: `pytest -q` (908 passed, 20 deselected). Браузерный слой: `tests/e2e/` (маркер `e2e`, Playwright, `requirements-e2e.txt`), запуск `pytest -m e2e -q`; `live_server`, Edge -> Chromium, 390×844, время заморожено подменой `core.timeutil.now_local`. Единственное исключение из «тесты без сети» — HTMX с unpkg.com.
