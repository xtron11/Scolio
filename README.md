# Scolio

Сайт для инструктора по сколиозу и её клиентов: запись на тренировки, видео-домашки, проверка ДЗ с заметками, уведомления (сайт + Telegram), статистика. Django 5.2 + HTMX, без отдельного фронтенда.

## Установка

Нужен Python 3.11+ (на сервере — 3.12+).

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt      # Windows
# .venv/bin/python -m pip install -r requirements.txt        # Linux / macOS
cp .env.example .env    # необязательно: без .env проект стартует с dev-значениями
.venv/Scripts/python manage.py migrate
```

`.env` (см. `.env.example`): `SECRET_KEY`, `DEBUG` (по умолчанию True), `ALLOWED_HOSTS`, `DATABASE_URL` (по умолчанию SQLite `db.sqlite3`; для PostgreSQL — `postgres://user:pass@host:5432/scolio`, код менять не нужно), `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_BOT_USERNAME`, `SITE_URL`. Без ключей Google и Telegram работают уведомления на сайте и локальное хранилище видео.

## Запуск

```bash
.venv/Scripts/python manage.py createcoach     # аккаунт инструктора (спросит телефон, имя, фамилию, пароль)
.venv/Scripts/python manage.py runserver
```

Открыть http://localhost:8000/ — вход по телефону и паролю. Инструктор попадает на «Сегодня», клиент — на «Запись». Регистрации нет: клиентов создаёт инструктор.

`createcoach` можно вызвать и флагами:

```bash
.venv/Scripts/python manage.py createcoach --phone "+7 701 234 56 78" --first-name Алия --last-name Иванова --password <пароль>
```

Повторный вызов с тем же телефоном завершится ошибкой «Пользователь с телефоном … уже существует».

## Команды

| Команда | Что делает |
|---------|------------|
| `.venv/Scripts/python -m pytest -q` | все тесты (сеть не используется) |
| `.venv/Scripts/python -m pytest tests/<файл> -q` | один файл тестов |
| `.venv/Scripts/python manage.py check` | проверка проекта Django |
| `.venv/Scripts/python manage.py migrate` | применить миграции |
| `.venv/Scripts/python manage.py createcoach` | создать инструктора |
| `.venv/Scripts/python manage.py runserver` | запустить сайт локально |

## Устройство

- `config/` — настройки (`TIME_ZONE="Asia/Almaty"`, язык ru, всё из `.env`), корневые URL.
- `core/` — `timeutil` (единственный источник «сейчас»/«сегодня»), `phone` (нормализация `+7XXXXXXXXXX`), `htmx.hx_toast`, context processor `nav`.
- Приложения: `accounts`, `schedule`, `homework`, `notifications`, `stats`, `bot`.
- `templates/base.html` → `templates/client/base.html` (шапка + нижнее меню) и `templates/coach/base.html` (боковое меню); общие компоненты — `templates/components/`.
- `static/css/app.css` — единственный файл стилей (токены цветов — CSS-переменные), `static/js/app.js` — `showToast`, шторки, связка с HTMX.
