<!-- autopilot:start -->
# Scolio

Сайт для инструктора по сколиозу и её клиентов: запись на тренировки, видео-домашки через Google Диск, проверка ДЗ с заметками, уведомления (сайт + Telegram), статистика. Django 5.2 + HTMX, без SPA; интерфейс русский.

## Команды

Windows; `.venv` в корне. Интерпретатор: `.venv/Scripts/python`.

| Команда | Что делает |
|---------|------------|
| `python -m venv .venv` затем `.venv/Scripts/python -m pip install -r requirements.txt` | окружение (Python 3.11) |
| `.venv/Scripts/python manage.py migrate` | миграции (SQLite `db.sqlite3` по умолчанию, `.env` не обязателен) |
| `.venv/Scripts/python manage.py seed_demo` | демо-данные; пароли печатаются один раз; `--reset` пересоздаёт |
| `.venv/Scripts/python manage.py createcoach` | аккаунт инструктора (регистрации нет, клиентов создаёт инструктор) |
| `.venv/Scripts/python manage.py runserver` | сайт на :8000; с телефона `runserver 0.0.0.0:8000` + свой IP в `ALLOWED_HOSTS` |
| `.venv/Scripts/python -m pytest -q` | Django-слой: 747 passed, 7 deselected (e2e не запускает: addopts `-m "not e2e"`) |
| `.venv/Scripts/python -m pip install -r requirements-e2e.txt` | Playwright для браузерного слоя |
| `.venv/Scripts/python -m pytest -m e2e -q` | браузерный слой `tests/e2e/`: 7 passed; Edge (`channel="msedge"`), запасной Chromium; нужна сеть до unpkg.com (HTMX) |
| `.venv/Scripts/python -m pytest tests/test_booking_rules.py -q` | один файл |
| `.venv/Scripts/python manage.py check` | проверка Django |
| `.venv/Scripts/python manage.py send_reminders` | напоминания о ДЗ/тренировке и утренняя сводка инструктору; на сервере cron раз в 5 мин |
| `.venv/Scripts/python manage.py runbot` | Telegram-бот (long polling); нужен `TELEGRAM_BOT_TOKEN` |

## Где что

- `schedule/services.py` — все правила записи/отмены/переноса и `homework_required`; вьюхи (`schedule/views.py`) только вызывают.
- `homework/storage.py` — адаптеры хранилища видео (`DriveStorage`, `LocalStorage`), `get_storage()`; `homework/services.py` — сдача и проверка ДЗ.
- `notifications/services.py` — `notify()`, `notify_coach()` (события клиентов → инструктору), `log_action()` (её действия, «Мои действия»); других способов создавать уведомления нет; `bot/` — Telegram, напоминания (`bot/reminders.py`), команды.
- `stats/services.py` — стрик, статусы дней, таблица клиентов, KPI «Сегодня».
- `core/` — `timeutil`, `phone`, `htmx` (`is_htmx`), `grammar` (`verb`, `pronoun`, `dative_name` — род по фамилии/имени, ADR 0012), `seed_demo`; `accounts/` — `User` по телефону, `decorators.py` (`client_required`/`coach_required`, `role_home`: клиентка после входа → `/home/`, `client_home`, ADR 0019; инструктор → `coach_today`).
- Клиентка: `/home/` (`accounts.views.client_home`, `day_card`), `/booking/`, `/booking/week/`, `/booking/mine/`, `/homework/`, `/settings/`, `/settings/password/`; оболочка — `templates/client/base.html` (`topbar`/`content`/`bottom`), меню `components/client_nav.html`, шторка записи `schedule/partials/book_sheet.html`, выбор окна `static/js/booking.js`. Детали — `docs/architecture.md`.
- `templates/<app>/…` (HTMX-фрагменты в `partials/`), `static/css/app.css` (один файл), `static/js/<экран>.js`; эталон экранов клиентки — `design/mockups/v3/*.html` (инлайновые стили, 12 экранов), инструктора — `design/mockups/v2/*.html` (+ `*.source.txt` — диалоги и состояния); `design/mockups/*.html` — устаревшие.
- `tests/` + `tests/conftest.py` — общие фикстуры; `tests/e2e/` — Playwright (`conftest.py`: фикстуры `app`, `people`, `frozen_site`; экран 390×844, время заморожено, внешние запросы оборваны кроме unpkg); настройки — `config/settings.py`.

## Подводные камни

- Время только через `core.timeutil` (`now_local`, `today`, `local_dt`); `date.today()`/`datetime.now()` не использовать — тесты подменяют `now_local`. Пояс Asia/Almaty.
- «Нужно ли ДЗ» — только `schedule.services.homework_required` / `homework_required_ids`.
- Бизнес-правила записи — только в `schedule.services`, во вьюхи не копировать.
- Тесты не ходят в сеть: швы `bot.telegram.send_message`, `homework.storage.make_session`, `homework.storage.get_storage`.
- Refresh-токен Диска шифруется Fernet-ключом от `SECRET_KEY` (`homework/crypto.py`): сменил ключ — переподключи Диск. При `DEBUG=False` пустой `SECRET_KEY` — ошибка старта.
- Без подключённого Диска и при `DEBUG=True` видео пишутся в `media/homework/` (`LocalStorage`); при `DEBUG=False` без Диска загрузка недоступна.
- Стили: цвета вне `:root` только `var(--…)`, кнопки не ниже `--tap`; новые стили — в конец `app.css` разделом `/* === Txx: … === */`. Проверяет `tests/test_css.py`.
- Клиентские стили — только под `.shell-client` (вход — `.page-auth`), цвета — токены `--ab-*` из `:root` (ADR 0018); общие `.btn`, `.sheet*`, `.toast`, `.notif*`, `.tabbar*` и старые токены — это инструктор, не менять. Классы, нужные `test_css.py`, не удалять.
- `core.grammar.dative_name` вызывать с user (род из `is_female`), не со строкой: женское имя на согласную без user склонится как мужское.
- Пароль клиентки: правила (8 символов + цифра) только в `accounts.forms.ClientPasswordForm` (ADR 0020). Тексты уведомлений — по макету при создании, старые не переписываются (ADR 0021).
- e2e не в обычном `pytest -q`; без `playwright` (requirements-e2e.txt) модули `tests/e2e/` не собираются (ADR 0022). Нужные JS и тестам id (`booking-board`, `notif-list`, `logout-sheet`, `unread-badge`, …) не переименовывать.
- Тексты UI — дословно из макетов; изменяющие действия — POST с CSRF (HTMX берёт токен из `hx-headers` на `<body>`).
- Консоль Windows (cp1251) печатает кириллицу `seed_demo` кракозябрами: `PYTHONIOENCODING=utf-8`.
- На сервере нужен tzdata >= 2024a (`zoneinfo` для Asia/Almaty); в `requirements.txt` его нет.
- Мёртвый код: `templates/client/placeholder.html`, `templates/coach/placeholder.html` (нигде не используются). `ClientProfile` создаёт `accounts.services.create_client`; если профиля может не быть — `accounts.views.client_profile`.
- Деплойные конфиги не писать (решение пользователя).
- Новое действие инструктора во вьюхе — добавь `log_action(...)` после успешного сервиса, иначе оно не попадёт в её ленту.
- «Пришёл» не хранится: это ACTIVE-запись с начавшимся окном (`schedule.services.attendance`); `attended` — только ранняя ручная отметка.
- Настройки инструктора — `accounts.CoachSettings` (`accounts.services.coach_settings(user)`), не `ClientProfile`.

## Окружение

Имена из `.env.example`; без `.env` проект стартует с dev-значениями.

- `SECRET_KEY` — подпись Django и ключ шифрования токена Диска; обязателен при `DEBUG=False`.
- `DEBUG` — по умолчанию True; включает локальное хранилище видео и раздачу `media/`.
- `ALLOWED_HOSTS` — разрешённые хосты через запятую.
- `DATABASE_URL` — БД (по умолчанию SQLite; PostgreSQL — `postgres://…`).
- `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` — OAuth для Google Диска.
- `TELEGRAM_BOT_TOKEN`, `TELEGRAM_BOT_USERNAME` — бот; без них уведомления только на сайте.
- `SITE_URL` — база для ссылок в Telegram-уведомлениях и OAuth-callback `/drive/callback/`.

## Ещё

Архитектура, поток данных, договорённости — `docs/architecture.md`; решения и причины — `docs/adr/`; словарь — `CONTEXT.md`.

## Как здесь работает Autopilot

Сборка ведётся навыком `/autopilot`. Требования, спецификация и таски — в `.autopilot/`.
Прогресс — `.autopilot/dashboard.html`. Требование из `manifest.md` может снять
только пользователь. Прерванную сборку продолжает «продолжи автопилот».

### Правка без автопилота

Мелкий баг или доводка после сборки — обычная сессия, без прогона.

Сначала прочитай:
1. `.autopilot/PROGRESS.md` — что не доделано, известные баги, о чём договорились с пользователем.
2. Что правили после последней сборки — первая строка таблицы в «История git».
3. Только если правка их касается: почему сделано так — `docs/adr/`; что значат слова — `CONTEXT.md`;
   что именно просили — `manifest.md` в папке сборки (указана в начале `PROGRESS.md`).

После правки:
- коммит — по правилам из «История git»;
- строка в «Правки без автопилота» в `PROGRESS.md`: дата — что — почему;
- починенный пункт из «Не доделано» или «Известные баги» — удали;
- договорились с пользователем о том, что следующая сборка не должна пересматривать, —
  строка в «Договорились», его словами.

### История git

Целиком не читай — бери срез под вопрос:

| Вопрос | Команда |
|---|---|
| что правили после последней сборки | `git log --oneline "$(git log -1 --format=%h --grep='^Autopilot: сборка сдана')"..HEAD -- . ':(exclude).autopilot'` |
| всё, что делали ради требования | `git log --oneline --grep="R02"` |
| история файла | `git log --oneline -10 -- <файл>` |
| когда появился или исчез код | `git log --oneline -S "<фрагмент>"` |
| почему строка такая | `git blame -L <с>,<по> <файл>`, затем `git show <sha>` |
| что внутри коммита | `git show --stat <sha>` |

Срез длиннее ~30 коммитов — отдай его субагенту и возьми выжимку в десять строк.

Коммит: заголовок — что (`fix: даты в одном формате`), тело — почему, трейлер
`--trailer "Requirements: R02"`, если правка касается требования из `manifest.md`.
Заголовок `Autopilot: сборка сдана` пишет только автопилот — по нему находят последнюю сборку.
<!-- autopilot:end -->
