# Интерфейсы и правила проекта

Каждый исполнитель читает этот файл первым. Имена здесь обязательны: не переименовывать и не дублировать. Карта текущего кода — `notes.md` рядом. Читай её вместо исследования с нуля; номера строк в ней могли сдвинуться.

## Правила проекта

- **Окружение:**
  - Windows, Python 3.11, Django 5.2, pytest + pytest-django.
  - Интерпретатор: `.venv/Scripts/python`.
  - Проверка: `.venv/Scripts/python -m pytest -q` (сейчас 552 passed) и `.venv/Scripts/python manage.py check`.
  - Новых моделей и миграций в этой сборке нет.
- **Время** — только `core.timeutil` (`now_local()`, `today()`, `local_dt(d, t)`). Тесты подменяют `core.timeutil.now_local`.
- **Тесты не ходят в сеть** (швы `bot.telegram.send_message`, `homework.storage.make_session`, `homework.storage.get_storage`). Единственное исключение — браузерный слой `tests/e2e/` (маркер `e2e`): ему можно грузить HTMX с unpkg.
- **Где живут правила:**
  - правила записи и окон — только `schedule/services.py`;
  - «нужно ли ДЗ» — только `schedule.services.homework_required(_ids)`;
  - уведомления — только через `notifications.services` (`notify`, `notify_coach`, `log_action`).
- **Эталон вида и текстов клиентки** — `design/mockups/v3/NN-*.html`: разметка, снятая с отрисованного макета, стили инлайновые. Открой файл в браузере, чтобы увидеть экран (шрифты не вшиты — смотри разметку и `font-family`). Инлайновые стили переносятся в классы. Тексты UI — дословно из макета, а где в макете пример данных («Айгерим», «12:00», «Алия») — настоящие данные; чего в макете нет — из `spec.md`.
  - 01-week · 02-bookings · 03-reminder-time · 04-password · 05-logout · 06-home · 07-booking · 08-booking-confirm · 09-homework · 10-progress · 11-notifications · 12-settings.
  - Экраны инструктора не трогаются; их эталон — по-прежнему `design/mockups/v2/`.
- **CSS:**
  - один файл `static/css/app.css`; новые стили — в конец, разделом `/* === C0N: … === */`, где C0N — номер таска;
  - всё новое клиентское — под `.shell-client` (вход — под `.page-auth`): общие правила (`.btn`, `.sheet*`, `.toast`, `.notif*`, старые токены) не меняются, иначе поедет инструктор;
  - цвета вне `:root` — только `var(--…)`; кнопки и тапаемые элементы — `min-height: var(--tap)`; `tests/test_css.py` проходит;
  - классы, которые требует `test_css.py` (`.btn`, `.chip`, `.segmented__item`, `.ts-link`, `.notif__action`, …), не удаляются;
  - старые клиентские правила, которые больше не используются ни одним шаблоном, удаляются тем таском, который их осиротил.
- **Шаблоны:** `templates/base.html` → `templates/client/base.html`; фрагменты — `templates/<app>/partials/`; изменяющие действия — POST с CSRF (HTMX берёт токен из `hx-headers` на `<body>`).
- **Должны выжить** (на них держатся JS и тесты): id `booking-board`, `notif-list`, `progress-view`, `remind-times`, `clock-dialog`, `hw-upload`, `hw-file`, `toast`, `unread-badge`, `logout-sheet`, `notif-clear-sheet`, `book-<slot>`, `cancel-<booking>`, `hw-delete-<hw>`, `hw-<hw>`; классы `.sheet-backdrop`, `.ts-link`, `.hw-item`, `.settings-row`; все `data-*`, перечисленные в `notes.md` §5.
- **Существующие тесты**, которые проверяют старую клиентскую копию, обновляются в таске, который эту копию меняет; проверка остаётся той же силы (меняется ожидаемый текст, а не ослабляется утверждение).
- **Новое действие инструктора во вьюхе** — `log_action(...)` (в этой сборке их не должно появиться).

### Договорились с пользователем — не пересматривать

- «Пока не пиши никакие конфиги для серверов. Пока локально сделаем» — этап 8 отложен (R73)
- ДЗ принимается весь день до 23:59 по Алматы (ADR 0010)
- Без Google Диска в разработке видео хранятся в `media/homework/`
- PWA, web-push, автоудаление видео — не брали (R77)
- Код под Python 3.12+, совместим с 3.11
- «Да удаляй» — при замене и удалении ДЗ файл удаляется и с Google Диска
- «Да давай» — «Не пришёл» в «Изменить»: клиенту уведомление, за день нужно ДЗ
- Эталон экранов — `design/mockups/v2/` (макеты пользователя от 9 ноября) — **для клиентки заменён** макетом этой сборки (`design/mockups/v3/`) по задаче пользователя от 11 ноября; для инструктора остаётся
- Эта сборка: «Ок, со всеми» — тесты в два слоя (Django + Playwright), вход в новом стиле, экраны инструктора не трогаем, пункты прошлой сборки не берём

## Границы, решённые в спецификации

### Токены и шрифты (строит C01)

В `:root` добавляются (значения из макета; старые токены не трогаются):

```
--ab-ink: #142420;        /* тёмный: меню, тексты-заголовки, тёмные билеты */
--ab-bg: #F2F5F3;         /* фон экрана, серые карточки и билеты */
--ab-surface: #FFFFFF;
--ab-green: #127160;      /* основной зелёный: карточки дня, выбранное */
--ab-green-dark: #0F6152;
--ab-green-light: #E3F1EC;
--ab-yellow: #F2B441;     /* акцент: центральная кнопка, «Записаться», точки */
--ab-text-2: #556661;
--ab-text-3: #6B7A75;
--ab-text-4: #3E4F4A;
--ab-muted: #8A9893;
--ab-line: #E2E8E5;
--ab-line-2: #C9D6D0;
--ab-dash: #A9BAB4;       /* пунктир билета */
--ab-error: #B00020;
--ab-on-dark-soft: rgba(255, 255, 255, 0.14);
--ab-on-dark-line: rgba(255, 255, 255, 0.3);
--ab-overlay: rgba(20, 36, 32, 0.55);
--ab-display: "Unbounded", system-ui, sans-serif;
--ab-text: "Golos Text", system-ui, -apple-system, "Segoe UI", sans-serif;
```

Остальные цвета статусов (тренировка, пропуск, «На проверке», персик) — существующие токены (`--training`, `--missed`, `--pending`, `--peach*`, `--cancel-*`); если в макете есть цвет, которого нет ни в одном токене, исполнитель добавляет новый `--ab-*` **в блок `:root` в начале файла** (вне `:root` цвета запрещены), строкой с комментарием «C0N».

`.shell-client, .page-auth { --font: var(--ab-text); }`. Шрифты — одна ссылка Google Fonts в `base.html`: Manrope (как было) + Golos Text 400;500;600;700 + Unbounded 500;600;700;800.

### Оболочка клиентки (строит C01)

- `templates/client/base.html`:
  - `{% block topbar %}` — по умолчанию логотип «Scolio» → `client_home` + круглая кнопка «Настройки» → `client_settings`;
  - вложенные экраны переопределяют его: `{% include "components/back_header.html" with href=<url> label="Назад на главную" title="Свободные окна" %}`;
  - `{% block content %}`; `{% block bottom %}` — место для плашки выбора окна над меню;
  - меню — `{% include "components/client_nav.html" %}` (5 пунктов, `active_tab` или `url_name` → `aria-current="page"`; центральный пункт — `client_homework`; точка уведомлений внутри `#unread-badge`).
- `components/back_header.html` — параметры `href`, `label` (aria), `title`.
- Колонка `max-width: 480px` по центру; меню — плашка `position: fixed` внизу колонки; `--tabbar-h` для клиентки переопределяется под высоту новой плашки.
- `accounts.decorators.role_home(user)` → для клиентки `"client_home"`.
- URL `client_home` = `/home/`, вьюха `accounts.views.client_home`. C01 создаёт её с полным контекстом карточки дня (R03, R03.1) и пустыми блоками ниже; C03 достраивает Главную.

### Общие помощники (строит C01, пользуются все)

- `core.grammar.dative_name(first_name: str) -> str` — «Алия» → «Алие», «Мария» → «Марии» (исключения для -ия: Мария, Лидия, Наталия, Юлия, Виктория, Валерия, Анастасия, Евгения, Ксения, София), «Анна» → «Анне», «Ольга» → «Ольге», «Любовь» → «Любови», «Иван» → «Ивану», «Сергей» → «Сергею»; непонятное окончание — без изменений.
- `core.grammar.pronoun(user) -> str` — «она»/«он» по тем же правилам рода, что `verb`.
- `schedule.dates`:
  - `day_month_short(d) -> "10 нояб"` (сокращения: янв, февр, марта, апр, мая, июня, июля, авг, сент, окт, нояб, дек);
  - `weekday_acc(d) -> "во вторник"` / «в среду» / «в пятницу» / «в субботу» / «в воскресенье» / «в понедельник» / «в четверг»;
  - `dates_span(dates) -> "10–15 ноября"` (подряд), иначе «10, 12 ноября», через месяц — «30 ноября – 2 декабря»;
  - `weekday_short_lower(d) -> "ср"`; `month_lower(d) -> "ноябрь"`.
- `homework.services.note_excerpt(note: str, limit: int = 80) -> str` — заметка в одну строку, отметки `[m:ss]` превращены в `m:ss`, обрезка по слову с «…».
- `stats.services.streak_caption(count: int, best: int) -> str` — «Ещё 2 — и новый рекорд» / «Это ваш рекорд!» / «Начните серию сегодня».
- `homework/templatetags/homework_tags.py`: фильтр `note_html_plain` — как `note_html`, но отметки без скобок («0:35», та же кнопка `.ts-link[data-t]`). `note_html` не меняется (им пользуется инструктор).

### schedule (строит C02)

- `schedule.services.past_bookings(client, limit: int = 30) -> list[Booking]` — записи клиентки с датой раньше сегодня, плюс сегодняшние, чьё окно началось (любой статус), новые сверху.
- `schedule.services.booking_outcome(booking) -> str` — `"attended" | "cancelled_by_client" | "cancelled_by_coach" | "no_show"` (`REMOVED_BY_COACH` → `cancelled_by_coach`).
- Вьюхи `schedule.views.client_week` (`/booking/week/`, `client_week`) и `client_bookings` (`/booking/mine/`, `client_bookings`).
- Шторка подтверждения записи — `templates/schedule/partials/book_sheet.html`, id `book-<slot.pk>`, контекст строит `schedule.views.book_sheet_context(client, slot) -> dict`; ей пользуются Запись, Вся неделя и Главная (C03).
- Выбор окна на клиенте — `static/js/booking.js`:
  - выбираемый элемент `[data-pick-slot="<pk>"]` с `data-pick-title` («Ср 11 ноября, 14:00») и `data-pick-sub` («60 мин · отмена до 23:59 10 ноября»);
  - плашка `[data-pick-bar]` (в `{% block bottom %}`, скрыта до выбора) с `[data-pick-title]`, `[data-pick-sub]` и кнопкой `[data-pick-book]`, которая открывает `book-<pk>`;
  - выбор переживает перерисовку `#booking-board` только если окно ещё на экране.

### accounts (строит C07)

- `accounts.forms.ClientPasswordForm(PasswordChangeForm)` — правила 8 символов и цифра; тексты ошибок: «Не меньше 8 символов», «Нужна хотя бы одна цифра», «Пароли не совпадают», «Неверный текущий пароль».
- `client_password` (`/settings/password/`): GET — страница, POST — смена.

### notifications (строит C06)

- Отображение для клиентки — `notifications.display`: `CLIENT_KIND_DISPLAY` (заголовок, подпись действия по виду) и `client_groups(items) -> [(title, items)]` («Сегодня», «Вчера», «7 ноября»). `KIND_DISPLAY` и `coach_groups` инструктора не меняются.

## Что построили таски

### 01 построил

- URL `client_home` (`/home/`) → `accounts.views.client_home`; `role_home(client)` → `"client_home"`.
- `accounts.views.day_card(client) -> {kind: training|hw_done|hw_needed|none, greeting, title, time?, text?, status?, checked?}`.
- `templates/client/base.html`: блоки `topbar` / `content` / `bottom`; меню — `components/client_nav.html`; `components/back_header.html(href, label, title)` → `header.ab-topbar.ab-topbar--back`; `components/client_logo.html(href)`.
- `#unread-badge` теперь сама ссылка-пункт меню «Уведомления» (`notifications/partials/unread_badge.html`): OOB обновляет и точку, и `aria-label`.
- `core.grammar.dative_name(first_name: str | user, female: bool | None = None)` — **передавай user (инструктора), а не строку**: род берётся из `is_female(user)`; женское имя на согласную не склоняется. `pronoun(user)`; `schedule.dates.day_month_short`, `weekday_acc`, `dates_span`, `weekday_short_lower`, `month_lower` (+ `MONTHS_SHORT`, `WEEKDAYS_ACC`); `homework.services.STAMP`, `note_excerpt(note, limit=80)`; `stats.services.streak_caption(count, best)`; фильтр `note_html_plain`.
- CSS: `.ab-topbar`, `.ab-round(--dark)`, `.ab-logo*`, `.ab-nav`, `.ab-nav__item(--main)`, `.ab-nav__dot`, `.day-card*`; токены `--ab-*` (+ `--ab-green-soft`); `.shell-client { --tabbar-h: 108px }`. Правило `.client-header` удалено; `.tabbar*`, `.logo*` остались (инструктор).
- В Настройках пока две шапки (новая + старая «‹ Назад» внутри `settings.html`) — старую убирает 04.

### 02 построил

- `schedule.services.past_bookings(client, limit=30) -> list[Booking]`; `booking_outcome(booking) -> str`.
- `schedule.views.book_sheet_context(client, slot, source="booking", day=None) -> dict` (`source`: booking|week|home); `home_windows(client) -> [{slot, weekday, date_label, time, aria, sheet}]`.
- URL `client_week` (`/booking/week/`), `client_bookings` (`/booking/mine/`); контекст обеих несёт `active_tab`.
- `client_book` / `client_cancel` принимают `?from=booking|week|mine|home` (+ `day`): перерисовывают `#booking-board` / `#week-board` / `#bookings-board`; для `home` — `HX-Redirect` на Главную, тост через messages. **Ссылки «Мои записи» из уведомлений (таск 03) — на `client_bookings`.**
- Шаблоны: `schedule/partials/book_sheet.html` (`include with sheet=<контекст>`, id `book-<pk>`), `pick_bar.html`, `week_board.html`, `bookings_board.html`; `client/booking.html`, `client/week.html`, `client/bookings.html`.
- `booking.js`: `[data-pick-slot]` (`data-pick-title` / `data-pick-sub`), `[data-pick-bar]`, `[data-pick-book]`; на `body` класс `has-pick-bar`.
- `accounts.views.streak_card(client, today)`, `last_note_card(client)`; `client_home` даёт `day`, `streak`, `windows`, `note`.
- Удалены осиротевшие `.day-strip*`, `.slot-card*`, `.my-booking*`, `.booking-board`, `.card--mine/--dim`; `.notice*` ещё нужен Домашкам.

### 03 построил

- `notifications.display.CLIENT_KIND_DISPLAY`, `client_items(notifications, now)`, `client_group_title(day, today)`, `client_groups(items, now=None) -> [(title, items)]`.
- Тексты уведомлений: `schedule.services.moved_text(old_slot, new_slot)`; `bot.reminders.hw_text(today)` (константы `HW_TEXT` больше нет); `homework.services.checked_text(hw)`.
- Ссылки уведомлений BOOKED/MOVED/REMOVED и напоминания о тренировке ведут на `client_bookings`; «Новые окна» — на `client_booking`.
- `stats.views._streak_card` → `{count, unit, caption, bars, chart_label}`; в контексте прогресса `tiles` вместо `summary`.
- `homework.js`: `[data-hw-cancel]` (отмена загрузки), `[data-hw-meta]`, `[data-hw-percent]`, `[data-hw-play]`. Отмена загрузки проверена только разметкой — **её стоит пройти в e2e (таск 05)**.
- На Домашках убраны плитки серии и «ждут проверки», на Прогрессе — заголовок «Мой прогресс» (остался скрытым h1) и легенда календаря: их нет в макете. Блок Telegram внизу ленты уведомлений оставлен.

### 04 построил

- `accounts.forms.ClientPasswordForm(PasswordChangeForm)` + константы `PASSWORD_MIN_LENGTH`, `PASSWORD_TOO_SHORT`, `PASSWORD_NO_DIGIT`, `PASSWORD_MISMATCH`, `PASSWORD_INCORRECT`.
- `client_password` (`/settings/password/`): GET — страница; POST — 400 с ошибками или 302 → `client_settings` + тост «Пароль изменён»; `sensitive_post_parameters`.
- `accounts.views.password_hint(coach)`, `joined_label(user)`, `PASSWORD_CHANGED`; в контексте Настроек `telegram` (dict строки), `joined`.
- `NOTIFY_TOGGLES`: «Напоминать о тренировке накануне», «Сообщать о новых окнах». `clock_dialog.html` принимает `clock_submit` (по умолчанию «ОК») и `clock_kbd_label`; `clock.js` открывается делегированным кликом по `[data-clock-open]`.
- Хуки `accounts.js`: `[data-pwd-form]`, `[data-pwd-new]`, `[data-pwd-eye]` (`data-shown`), `[data-pwd-rule="length|digit"]` (`data-ok`), `[data-pwd-repeat]`, `[data-pwd-mismatch]`, `[data-pwd-server-error]`. Шторка выхода — `accounts/partials/logout_sheet.html` (id `logout-sheet`).
- Сохранение своего времени из циферблата в браузере не нажималось — **пройти в e2e (таск 05)**.

### 05 построил

- Маркер `e2e`; в `pytest.ini` addopts `-m "not e2e"` (явный `-m e2e` перекрывает). `requirements-e2e.txt`: playwright==1.65.0, pytest-playwright==0.10.0.
- `tests/e2e/conftest.py`: `app` (`.go(path)`, `.login(phone, pw)`, `.path()`, проверка консоли на teardown), `people`, `frozen_site`, `browser` (Edge → Chromium), `browser_context_args` (390×844, ru-RU, Asia/Almaty). Внешние запросы обрываются, кроме unpkg; Google Fonts — пустой CSS. На время e2e `DJANGO_ALLOW_ASYNC_UNSAFE=true`.
- `tests/test_smoke_pages.py`, `tests/test_flows.py`.
