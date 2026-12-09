# Scolio

Сайт для инструктора по сколиозу и её клиентов: запись на тренировки, видео-домашки, проверка ДЗ с заметками, уведомления (сайт + Telegram), статистика. Django 5.2 + HTMX, без отдельного фронтенда.

## Запуск на ноутбуке с нуля (Windows)

1. Поставить [Python 3.11](https://www.python.org/downloads/) (при установке отметить «Add python.exe to PATH») и [Git](https://git-scm.com/download/win).
2. В PowerShell или Git Bash:

```bash
git clone <адрес репозитория на GitHub> scolio
cd scolio
py -3.11 -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python manage.py migrate
PYTHONIOENCODING=utf-8 .venv/Scripts/python manage.py seed_demo   # в PowerShell: $env:PYTHONIOENCODING="utf-8"; .venv/Scripts/python manage.py seed_demo
.venv/Scripts/python manage.py runserver
```

3. Открыть http://localhost:8000/ и войти по телефону и паролю, которые напечатал `seed_demo` (база с демо-данными на ноутбуке своя, пароли — свои).
4. Обновить код позже: `git pull`, затем снова `.venv/Scripts/python manage.py migrate`.

### На Mac

1. Поставить [Python 3.11](https://www.python.org/downloads/macos/) (установщик с python.org) и Git: в Терминале `xcode-select --install`.
2. В Терминале:

```bash
git -c http.version=HTTP/1.1 clone --depth 1 https://github.com/xtron11/Scolio.git scolio
cd scolio
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python manage.py migrate
.venv/bin/python manage.py seed_demo
.venv/bin/python manage.py runserver
```

3. Открыть http://localhost:8000/ — дальше так же, как выше. Во всех командах этого README на Mac вместо `.venv/Scripts/python` пишется `.venv/bin/python`.

Сайт сделан под телефон; на компьютере он открывается узкой колонкой по центру. Чтобы открыть с телефона — раздел «Проверка с телефона» ниже.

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
.venv/Scripts/python manage.py createcoach --phone "+7 701 234 56 78" --first-name Маргарита --last-name Яковлева --password <пароль>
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
| `.venv/Scripts/python manage.py seed_demo` | демо-данные: инструктор, 6 клиентов, окна, записи, ДЗ, уведомления (`--reset` — пересоздать) |
| `.venv/Scripts/python manage.py runbot` | Telegram-бот (long polling): привязка чата по ссылке из настроек |
| `.venv/Scripts/python manage.py send_reminders` | напоминания о ДЗ и тренировке (cron раз в 5 минут) |

## Демо-данные

```bash
.venv/Scripts/python manage.py seed_demo           # на пустой базе
.venv/Scripts/python manage.py seed_demo --reset   # удалить демо-данные и создать заново
```

Создаётся инструктор Маргарита Яковлева (`+7 701 000 00 01`) и 6 клиентов (`+7 701 000 00 11` … `16`: трое индивидуальных, трое групповых). Окна — каждый день 12:00–16:00 на 30 дней назад и 14 вперёд, у клиентов записи, пропуск и отмены, ДЗ за месяц (на проверке и проверенные с заметками и отметками времени), уведомления всех видов. Видео — файлы-заглушки в `media/homework/` (плеер их не проиграет, но весь сценарий проверки работает). **Пароли генерируются при запуске и печатаются в консоль — запишите их**, повторный запуск без `--reset` ничего не меняет и паролей не показывает. Демо-данные не для боевой базы: запускайте на локальной.

## Проверка с телефона (та же Wi-Fi сеть)

1. Узнать адрес ПК в сети: `ipconfig` (Windows) → «Адаптер беспроводной сети» → IPv4-адрес, например `192.168.1.25`; на Mac — `ipconfig getifaddr en0` (на Mac при первом запуске разрешить Python входящие подключения, если macOS спросит).
2. В `.env` добавить этот адрес: `ALLOWED_HOSTS=localhost,127.0.0.1,192.168.1.25` и `SITE_URL=http://192.168.1.25:8000` (ссылки в уведомлениях строятся из `SITE_URL`).
3. Запустить сайт на всех интерфейсах: `.venv/Scripts/python manage.py runserver 0.0.0.0:8000`. Если Windows спросит про брандмауэр — разрешить доступ для частных сетей.
4. На телефоне (в той же Wi-Fi) открыть `http://192.168.1.25:8000/`.

Сценарий проверки (после `seed_demo`):

- **Запись.** Войти клиентом, на «Запись» выбрать свободное окно → «Записаться» → подтвердить в шторке; запись появилась в «Мои записи», отмена — там же.
- **Загрузка видео.** Клиентом (у которого на сегодня нет записи) на «Домашки» нажать «Загрузить видео» и выбрать ролик с телефона (камера или галерея). Без Google работает локальное хранилище (`DEBUG=True`): файл уходит в `media/homework/`. Затем инструктором в «Проверке ДЗ» открыть видео, написать заметку с отметкой вроде `[0:35]` и отправить.
- **Уведомления.** После проверки клиент получает «ДЗ проверено» на «Уведомления» (бейдж в меню); инструктор, записав или перенеся клиента на «Сегодня», создаёт клиенту уведомление. «Прочитать все» сбрасывает бейдж.
- **Telegram** (по желанию, нужен бот — раздел ниже): `.venv/Scripts/python manage.py runbot` в отдельном окне; клиент в «Настройках» нажимает «Подключить Telegram» и переходит по ссылке. Там же появится «Отключить Telegram».
- **Напоминания вручную:** `.venv/Scripts/python manage.py send_reminders` (одно выполнение; на сервере — cron раз в 5 минут) или кнопка «Напомнить всем сейчас» у инструктора на «Сегодня».

Google OAuth с телефона по IP не работает (Google принимает только `localhost` или домен), поэтому Диск подключайте с компьютера по `http://localhost:8000`.

## Устройство

- `config/` — настройки (`TIME_ZONE="Asia/Almaty"`, язык ru, всё из `.env`), корневые URL.
- `core/` — `timeutil` (единственный источник «сейчас»/«сегодня»), `phone` (нормализация `+7XXXXXXXXXX`), `htmx.hx_toast`, context processor `nav`.
- Приложения: `accounts`, `schedule`, `homework`, `notifications`, `stats`, `bot`.
- `templates/base.html` → `templates/client/base.html` (шапка + нижнее меню) и `templates/coach/base.html` (боковое меню); общие компоненты — `templates/components/`.
- `static/css/app.css` — единственный файл стилей (токены цветов — CSS-переменные), `static/js/app.js` — `showToast`, шторки, связка с HTMX.

## Google Диск для видео ДЗ

Видео домашек хранятся на Google Диске инструктора: браузер клиента загружает файл прямо в Диск (через сервер видео не проходит), просмотр идёт через сайт с проверкой прав. Файлы раскладываются по папкам `Scolio/<Фамилия Имя>/<ГГГГ-ММ-ДД>.mp4` (или `.mov` — по исходнику); доступ «по ссылке» не открывается.

**Без Google** (пустые `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET`, `DEBUG=True`) видео сохраняются локально в `media/homework/` — весь сценарий загрузки и проверки работает на компьютере. При `DEBUG=False` без подключённого Диска клиент увидит «Загрузка временно недоступна: инструктор не подключил Google Диск».

### Настройка Google Cloud (один раз, на аккаунте инструктора)

1. [console.cloud.google.com](https://console.cloud.google.com) → создать проект «Scolio».
2. APIs & Services → Library → включить **Google Drive API**.
3. OAuth consent screen → тип **External**, указать название приложения и почту; в Scopes добавить `https://www.googleapis.com/auth/drive.file` (сайт видит только файлы, которые создал сам).
4. Перевести приложение в статус **In production** (Publishing status → Publish app). В режиме Testing Google отзывает доступ через 7 дней, и загрузка перестанет работать.
5. Credentials → Create credentials → **OAuth client ID** → тип **Web application**. Authorized redirect URIs:
   - `http://localhost:8000/drive/callback/` — разработка;
   - `https://<домен>/drive/callback/` — сервер.

   Authorized JavaScript origins — тот же адрес сайта без пути (`http://localhost:8000`, `https://<домен>`): браузер грузит видео в Диск напрямую.
6. Client ID и Client Secret записать в `.env` — `GOOGLE_CLIENT_ID=`, `GOOGLE_CLIENT_SECRET=`; `SITE_URL` должен совпадать с адресом, с которого открыт сайт (из него строится redirect URI).
7. Перезапустить `runserver`, войти инструктором → внизу бокового меню «Подключить» → выбрать аккаунт и разрешить доступ к файлам. После этого там же видно «Google Диск подключён · Занято X из 15 ГБ» (обновляется раз в 10 минут).

Пока ключи не заполнены, вместо кнопки в меню написано «Диск не настроен: заполните GOOGLE_CLIENT_ID и GOOGLE_CLIENT_SECRET в .env».

Refresh-токен хранится в БД зашифрованным (Fernet, ключ выводится из `SECRET_KEY`). **Смена `SECRET_KEY` делает токен нечитаемым — после неё Диск нужно подключить заново.** «Отключить» внизу меню удаляет токен; уже загруженные видео остаются на Диске и снова видны после подключения того же аккаунта.

## Telegram и напоминания

1. В @BotFather создать бота, записать в `.env` `TELEGRAM_BOT_TOKEN=` (токен) и `TELEGRAM_BOT_USERNAME=` (имя без `@`). Без них в настройках клиента написано «Бот не настроен», а `runbot` завершается с этим же пояснением.
2. Держать запущенным `python manage.py runbot` (long polling, отдельный процесс рядом с сайтом). Клиент в «Настройках» нажимает «Подключить Telegram», переходит по одноразовой ссылке `t.me/<бот>?start=<токен>` (живёт 30 минут), бот отвечает «Готово!» и сохраняет `chat_id`. Дальше все уведомления с сайта дублируются в бот.
3. Напоминания: `python manage.py send_reminders` запускать cron-ом раз в 5 минут. Он шлёт напоминание о ДЗ в выбранное клиентом время (если ДЗ сегодня нужно и не сдано; один раз в день) и напоминание о тренировке завтра — начиная с 18:00 накануне (один раз на запись). Повторный запуск ничего не дублирует. Пример строки cron: `*/5 * * * * cd /путь/к/scolio && .venv/bin/python manage.py send_reminders`.
