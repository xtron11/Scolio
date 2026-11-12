# Интерфейсы и правила проекта

Каждый исполнитель читает этот файл первым. Имена здесь обязательны: не переименовывать и не дублировать. Карта текущего кода — `notes-coach.md` (инструктор) и `notes-client.md` (клиентка, сверка с макетом) рядом; читай их вместо исследования с нуля, номера строк могли сдвинуться. Спецификация — `spec.md` (истории с номерами).

## Правила проекта

- **Окружение:** Windows, Python 3.11, Django 5.2, pytest + pytest-django. Интерпретатор `.venv/Scripts/python`. Проверка: `.venv/Scripts/python -m pytest -q` (на старте 747 passed) и `.venv/Scripts/python manage.py check`. Браузерный слой: `.venv/Scripts/python -m pytest -m e2e -q` (7 passed на старте). Миграции — `makemigrations` в своём таске, имя осмысленное.
- **Время** — только `core.timeutil` (`now_local()`, `today()`, `local_dt(d, t)`). Тесты подменяют `core.timeutil.now_local`.
- **Тесты не ходят в сеть** (швы `bot.telegram.send_message`, `homework.storage.make_session`, `homework.storage.get_storage`); исключение — e2e грузит HTMX с unpkg.
- **Где живут правила:** запись, окна, перенос, отмена, приход — только `schedule/services.py`; «нужно ли ДЗ» — только `schedule.services.homework_required(_ids)`; уведомления — только `notifications.services` (`notify`, `notify_coach`, `log_action`); вьюхи тонкие. Новое действие инструктора во вьюхе — `log_action(...)` после успешного сервиса.
- **Эталон вида и текстов** — `design/mockups/v4/<доска>.dc.html` (обе роли). Это разметка с инлайн-стилями; данные и часть текстов — в `renderVals()` внутри `<script type="text/x-dc">`; `<sc-for>`/`<sc-if>` — циклы/условия; ссылки `href="X.dc.html"` показывают, куда ведёт нажатие. Подписи досок — `design/mockups/v4/canvas.json`. Открыть доску в браузере как есть нельзя (нужен рантайм холста) — читай разметку. Тексты UI — дословно; примеры данных («Айгерим», «12:00», «13») — настоящие данные; чего на доске нет — из `spec.md`. `design/mockups/v3/` и `v2/` больше не эталон.
- **Только телефон:** обе оболочки — колонка `max-width: 480px` по центру, без настольной раскладки.
- **CSS:**
  - один файл `static/css/app.css`; новые стили — в конец, разделом `/* === Txx: … === */` (Txx — номер таска);
  - клиентское — под `.shell-client` (вход — `.page-auth`); новое инструкторское — под `.shell-coach`; цвета вне `:root` только `var(--…)`; новые цвета — токены `--ab-*` в блок `:root` в начале файла (строка с комментарием «Txx»); тапаемое — `min-height: var(--tap)`; `tests/test_css.py` проходит;
  - классы, которые требует `test_css.py` (`.btn`, `.chip`, `.segmented__item`, `.ts-link`, `.notif__action`, `.drive-status__link`, `.pick-chip`, `.sort-btn`, …), не удаляются — даже осиротевшие; `test_css.py` не ослаблять;
  - старые инструкторские правила, которые ни один шаблон больше не использует, удаляет таск, который их осиротил (сверь с тестами, проверяющими CSS: `test_p1_polish.py`, `test_p2_daystrip_notif.py`, `test_c01_shell.py`).
- **Шаблоны:** `templates/base.html` → `client/base.html` / `coach/base.html`; фрагменты — `templates/<app>/partials/`; изменяющие действия — POST с CSRF (HTMX берёт токен из `hx-headers` на `<body>`).
- **Должны выжить** (JS и тесты): id `booking-board`, `notif-list`, `progress-view`, `remind-times`, `clock-dialog`, `hw-upload`, `hw-file`, `toast`, `unread-badge`, `logout-sheet`, `notif-clear-sheet`, `book-<slot>`, `cancel-<booking>`, `hw-delete-<hw>`, `hw-<hw>`, `today-body`, `coach-unread-badge`; классы `.sheet-backdrop`, `.ts-link`, `.hw-item`, `.settings-row`; механика `app.js` (`[data-sheet-open|close]`, `window.showToast/openSheet/closeSheet`, событие `toast`).
- **URL-имена и пути инструктора сохраняются** (на них стоят `Notification.link` в базе и e2e): `coach_today`, `coach_booking_action`, `coach_move_targets`, `coach_slot_book`, `coach_remind_all`, `coach_create_slots`, `coach_slots_preview`, `coach_slot_delete`, `coach_template_create`, `coach_template_delete`, `coach_review`, `coach_review_check`, `coach_clients`, `coach_client_create`, `coach_client_edit`, `coach_client_reset_password`, `coach_notifications`, `coach_notifications_read_all`, `coach_notifications_clear`, `coach_settings_page`, `coach_profile_save`, `coach_avatar`, `coach_avatar_delete`, `coach_password`, `coach_notify_settings`. Удаляются только `coach_clients_table` и `coach_client_toggle_type` (G01). Новые страницы — новые имена (ниже). Ссылки старых уведомлений (`/coach/?day=…`, `/coach/review/?hw=…`) продолжают открывать нужное.
- **Существующие тесты**, проверяющие старую разметку, обновляются в таске, который её меняет; сила проверки та же (меняется ожидаемое, не ослабляется утверждение). Тесты удалённой статистики удаляются вместе с ней.
- **Конец таска:** `pytest -q` зелёный, `manage.py check` чистый; e2e гоняет таск, который их трогает, и последний таск.

### Договорились с пользователем — не пересматривать

- «Пока не пиши никакие конфиги для серверов. Пока локально сделаем» — этап 8 отложен (R73)
- ДЗ принимается весь день до 23:59 по Алматы (ADR 0010)
- Без Google Диска в разработке видео хранятся в `media/homework/`
- PWA, web-push, автоудаление видео — не брали (R77)
- Код под Python 3.12+, совместим с 3.11
- «Да удаляй» — при замене и удалении ДЗ файл удаляется и с Google Диска
- «Да давай» — «Не пришёл» в «Изменить»: клиенту уведомление, за день нужно ДЗ
- Тесты — два слоя: Django и Playwright в браузере
- ~~«Экраны инструктора при редизайне клиентки не трогаем», «эталон инструктора — v2»~~ — заменено задачей от 12 ноября («из макета дизайна превратил это все на сайте … для инструктора нет»); эталон обеих ролей — `design/mockups/v4/`
- 12 ноября: «Делаем вариант только для мобильного устройства так как в 99% случаях будет с телефона»
- 12 ноября: «статистики по клиентам убираем. Все остальное оставляем»
- 12 ноября: «Пока сделаем все по макету, а остальное позже допилим» — баги прошлой сборки не чиним, если они не лежат на пути истории

## Границы, решённые в спецификации

### Токены (клиентка — T01, инструктор — T03)
Существующие `--ab-*` переиспользуются инструктором: палитра досок общая (#142420, #127160, #F2B441, #F2F5F3, #556661 …). Недостающие (#C93C37, #A3302B, #FBE3E1, #FDF1D6, #6B5A2E, #C79A3E, #F3DDB4, #B7C1BD и другие с досок) — новые `--ab-*` в `:root` с именем по смыслу (`--ab-red`, `--ab-red-dark`, `--ab-red-light`, `--ab-amber-light`, `--ab-amber-text`, …); добавивший таск пишет их список в «Что построили». Шрифты — Golos Text + Unbounded (уже подключены).

### Оболочка инструктора (строит T03)
- `templates/coach/base.html` переписан: `body.shell-coach`; блоки `{% block topbar %}` (по умолчанию логотип «Scolio» → `coach_today` + круглая шестерёнка → `coach_settings_page`), `{% block content %}`, `{% block bottom %}` (плашки над меню); меню — `{% include "components/coach_nav.html" %}`.
- `components/coach_nav.html`: 5 пунктов `coach_today`, `coach_clients`, `coach_create_slots` (центр, жёлтый), `coach_review` (бейдж `pending_hw_count`), `coach_notifications` (бейдж в `#coach-unread-badge`, OOB-обновление сохраняется); активный — `{% firstof active_tab request.resolver_match.url_name %}` → `aria-current="page"`.
- Шапка вложенных экранов — `components/back_header.html` (есть у клиентки: `href`, `label`, `title`) — переиспользуется.
- Шторки — общий механизм `app.js`; вид шторки инструктора — классы под `.shell-coach`.

### schedule (T03, T04, T01)
- `Booking.hw_waived: BooleanField(default=False)` (T03). `homework_required(client, d)` / `homework_required_ids(clients, d)`: день не требует ДЗ, если на него есть запись `CANCELLED_BY_COACH` с `hw_waived=True` (и нет активной).
- `coach_cancel(booking_id, hw_required: bool = True)` (T03) — при `False` ставит `hw_waived=True`; текст уведомления клиентке без «пришлите ДЗ». POST-поле `hw_required` (`on`/отсутствует) у `coach_booking_action` для `cancel`.
- `toggle_attended(booking_id)` (T03) — `BookingError`, если дата записи не сегодня.
- `mark_all_attended(slot_id) -> int` (T03) — всем ACTIVE записям окна `attended=True`; только сегодня. Действие `attend_all` у отдельного маршрута `/coach/slots/<slot_id>/attend-all/` `coach_slot_attend_all`.
- `week_days(monday: date) -> list[dict]` (T03 строит для полосы, T04 — для «Все записи»): 7 дней `{date, label, people, has_slots}`; T04 расширяет `slots` при необходимости, не меняя существующие ключи.
- `nearest_free_day(client, after: date) -> date | None` (T01) — ближайший день после `after` со свободным окном её типа в горизонте записи клиентки.
- `move_days(booking, limit: int = 6) -> list[dict]` (T04) — `{date, slots_count}` ближайших дней с подходящими окнами (дни без окон — с 0).
- `bookable_slots_for(client, d) -> list[Slot]` (T04) — окна типа клиента на день, куда его можно записать; пользуются `C1-move` и `K-book` (T05).
- `candidate_label(client, today) -> str` (T04) — «последняя тренировка — пт, 6 ноября» / «3 дня без ДЗ» / «записан на ср, 11 ноября».
- `TimeTemplate.windows: JSONField` (T07); `save_template(coach, windows: list[Window]) -> TimeTemplate`; `delete_template` — без изменений; `create_windows`, `window_conflicts`, `free_windows` — как есть.
- Новые маршруты: `/coach/week/` `coach_week` (T04, `?start=YYYY-MM-DD`); `/coach/slots/done/` `coach_slots_done` (T07).

### grammar (T04)
- `core.grammar.accusative_name(user) -> str`: род по `is_female` (как `dative_name`); «Тимур» → «Тимура», «Ержан» → «Ержана», «Асель» (жен.) → «Асель», «Алия» → «Алию», «Мария» → «Марию», «Ольга» → «Ольгу», «Сергей» → «Сергея»; непонятное — без изменений.

### accounts, stats (T05)
- `stats.services.client_card(client, month: date) -> dict` — плитки, календарь месяца со статусами (`hw_done/training/missed/booked/today/future/none`), подробности дней, последние 7 ДЗ.
- `stats.services.client_tiles(order: str, kind: str | None, q: str) -> list[dict]` — `{client, name, initials, kind, hw_x, hw_y, low, days:[status×7]}`.
- Новые маршруты: `/coach/clients/<pk>/card/` `coach_client_card`, `/coach/clients/<pk>/book/` `coach_client_book`, `/coach/clients/<pk>/added/` `coach_client_added`. `coach_client_edit` — экран «Изменить данные».
- `accounts.services.change_lesson_type(client, new_type) -> bool` — меняет тип, шлёт клиенту уведомление, если тип сменился.

### homework (T06)
- `homework.services.checked_list(client=None, limit: int = 30, offset: int = 0)` — проверенные, новые сверху.
- `homework.services.previous_note(hw) -> Homework | None` — прошлая проверенная с заметкой этого клиента.
- «Проверенные» — `coach_review?tab=checked`; «Проверять подряд» — `coach_review?run=1&skip=<ids>`.

### notifications (T08)
- `notifications.display.coach_row(n) -> dict` `{icon, tone, title, text, action_label, action_url, time}` — строка ленты по доске `CN-notifications`.
- «Мои действия» — `coach_notifications?f=mine`.

## Что построили таски

### T01 — вход, Главная (обычный день), состояния Домашек
- Токены в `:root` (T01): `--ab-red` #C93C37, `--ab-red-dark` #A3302B, `--ab-red-light` #FBE3E1, `--ab-amber-pale` #FCEFD9, `--ab-amber-dark` #845508, `--ab-amber-track` #F3DDB4, `--ab-amber` #C79A3E. #FDF1D6, #6B5A2E, #B7C1BD не заведены.
- Глаз пароля — общий в `static/js/accounts.js`: любая `button[data-pwd-eye][aria-controls=<id поля>][data-shown]`; классы иконок `.pwd-eye--show/--hide`.
- `accounts.forms.LOGIN_ERROR` = «Неверный телефон или пароль. Проверьте номер и попробуйте ещё раз.»; на входе — `#login-err.form-error` под паролем.
- Карточка Домашек: `.hw-card[data-hw-state]` = `idle|checking|uploading|error|rejected|done|checked|training|unavailable` (JS дублирует `#hw-upload[data-state]`).
- Докачка: `LocalStorage.receive_chunk` понимает запрос `Content-Range: bytes */N` (308 + `Range` / 201 `{id}`), как Диск.

### 02 построил
- `schedule.services.nearest_free_day(client, after: date) -> date | None`; `schedule.services.BOOKING_WEEKS_AHEAD = 4`, `booking_horizon_end() -> date` (горизонт записи клиентки; `views.WEEKS_AHEAD` берётся оттуда).
- Доска записи: контекст `unavail` (`{title, sub}` | None), `empty_day` (`{nearest, iso, when, button}`); Прогресс: `period_first`, `period_last`, `period_default_from`, `period_hint`; шторка `#period-sheet` с `[data-period]`, `static/js/period.js`.
- Классы `.unavail-bar*`, `.bk-empty*`, `.bk-slots__note`, `.period-sheet*`. Токены `--ab-amber-light` #FDF1D6, `--ab-amber-text` #6B5A2E, `--ab-disabled` #B7C1BD.

### 03 построил
- Модель/сервисы: `Booking.hw_waived` (миграция 0004); `homework_required(_ids)` учитывает его; `coach_cancel(booking_id, hw_required=True)`; `toggle_attended` → `BookingError(ATTEND_ONLY_TODAY)` не на сегодня; `mark_all_attended(slot_id) -> int`; `week_days(monday) -> [{date, label, people, has_slots}]`; `day_rows` добавил ключи строки `ended, now, kind_short, active_count`.
- Маршруты: `/coach/slots/<slot_id>/attend-all/` `coach_slot_attend_all` (POST, тост «Все отмечены»); `coach_booking_action` cancel принимает `hw_form=1` + `hw_required=on|нет`; `coach_slot_delete` с `from=today` отдаёт `#today-body`; `?day=` — любая дата с понедельника текущей недели (прошлые — только просмотр).
- Контекст `_today_context`: `day, day_iso, is_today, readonly, day_title, days` (`_week_strip`: `iso, n, selected, is_today, count, aria`), `week_url` (через `_optional_url("coach_week")` — пусто до T04), `rows, rows_before, now_row, rows_after`, для сегодня — `hw_required, hw_done, waiting_count, all_reminded, reminded_label`. `_decorate_rows(rows, readonly)`: у строки `who, sub, all_came, sheet_sub, now_label, came_label, del_*, can_delete, can_attend_all, act`; у человека `came_label, hw_text, state_label, can_act`.
- Шаблоны: `coach/base.html` (`body.shell-coach`, `main.coach-main`, блоки `topbar` — `header.ab-topbar` с логотипом и `a.ab-round`, `content`, `bottom`); `components/coach_nav.html` (`nav.ab-nav`, `.ab-nav__item`, `--main`, `.ab-nav__badge`; `#review-badge` и `#coach-unread-badge` — сами ссылки меню, OOB сохранён); партиалы `today_row.html`, `slot_sheet.html` (`#slot-<pk>`, `#slot-del-<pk>`, `#menu-<booking>`, `#day-<booking>`, `data-keep-sheet`), `add_panel.html` (`#add-<pk>`); `today.js` — `[data-toggle]`, `data-keep-sheet`.
- CSS (под `.shell-coach`): `.ct-*` (today, head, week, rows, row, act, now, empty, remind, sheet, person, came, chips, check, cancel, btn, all, add). Токены: `--ab-group` #9A4A22, `--ab-peach` #FBE9DE, `--ab-peach-dark` #8A3E1B, `--ab-cancel-text` #A8431B, `--ab-on-dark-rule`, `--ab-on-dark-edge`. CSS старой оболочки (`.tabbar*`, `.sidenav*`, `.coach-topbar`, `.drive-status` кроме `__link/__dot`) удалён; `drive_status.html` удалён (комментарий о нём остался в `coach_settings.html` — убирает T08).

### 03 ремонт
- `stats.services._Days(joined, hw, training, today, waived=frozenset())`: день `CANCELLED_BY_COACH` + `hw_waived` без ДЗ → статус `none` (не `missed`), не входит в `hw_ratio`, серию не рвёт и не продлевает. `_load` — 3 запроса.

### 04 построил
- `schedule.services`: `move_days(booking, limit=6) -> [{date, slots_count}]` (дни с любыми окнами); `bookable_slots_for(client, d) -> [Slot]` (у окна `.free_places`); `candidate_label(client, today)` и пакетная `candidate_labels(clients, today) -> {pk: str}`; `week_days(monday, detail=False)` — при `detail=True` у дня `slots: [{slot, start, group, people, no_show, active_count, free, ended}]`.
- `core.grammar.accusative_name(user | str, female=None)`.
- `bot.reminders`: `hw_reminder_text(client)`, `remind_targets(today)`; `hw_text` удалён (автонапоминания тоже «<Имя>, напоминаю: …»).
- Маршруты: `coach_week` `/coach/week/?start=`; `coach_slot_assign` `/coach/slots/<id>/assign/` (GET `?q=`; при `HX-Target=assign-results` — только список); `coach_move_targets` отдаёт шторку (`?day=&slot=`); `coach_remind_all` в HTMX отдаёт `today_body` с `remind_done`.
- Партиалы: `move_sheet.html` (`#move-body` в `#move-sheet`), `assign_sheet.html` + `assign_results.html` (`#assign-body`/`#assign-results` в `#assign-sheet`), `#remind-sheet` (`data-autoopen`) в `today_body`. Удалены `add_panel.html`, `move_targets.html`. Классы для переиспользования: `.ct-cta`, `.ct-day`, `.ct-time`, `.ct-cand`. Токен `--ab-group-dot`.

### 05 построил
- `stats.services.client_tiles(order="laggards"|"name", kind=None|"individual"|"group", q="") -> [{client,name,initials,kind,hw_x,hw_y,low,days[7]}]`; `client_card(client, month) -> {hw, streak, streak_label, trainings, trainings_label, since, month, month_title, prev_month, next_month, cells, selected, recent[{hw,label,pending}]}`; `card_months(client) -> (first, last)`; статус `BOOKED="booked"`. Таблица статистики (`clients_table` и соседи, `stats.js`, шаблоны) удалена.
- `accounts.services.change_lesson_type(client, new_type) -> bool` (уведомление клиенту видом `SLOTS_OPENED`); `credentials_text(user, password, reset=False)` — многострочный текст доски K-added.
- Маршруты: `coach_clients` `?order=&kind=&q=` (HTMX → `#client-tiles`); `coach_client_create` GET форма / POST → 302 `coach_client_added`; `coach_client_card` `/coach/clients/<pk>/card/?month=YYYY-MM`; `coach_client_book` `/coach/clients/<pk>/book/` (GET `?day=&slot=`, POST `slot`); `coach_client_added` `/coach/clients/<pk>/added/` (never_cache, пароль один раз из сессии `client_access`, иначе 302 на карточку); `coach_client_edit` + `new_password`; `coach_client_reset_password` POST → 302 `coach_client_added`.
- Ссылки карточки: «Проверить» → `coach_review?hw=<pk>`; «Все» → `coach_review?tab=checked&client=<pk>` (**таск 06 принимает `client`**). Классы `.kc-*`; токены `--ab-training` #CFE3F7, `--ab-training-text` #1D4F7A, `--ab-training-dash` #9FC8EC.

### 06 построил
- `coach_review` GET: без параметров — «Ждут» (новые сверху); `?tab=checked[&client=<pk>&offset=<n>]` — проверенные (HTMX с `offset>0` — только строки + «Показать ещё»); `?hw=<pk>` — одно видео (ждущее и проверенное); `?run=1[&skip=<id,id>&done=<n>]` — «Проверять подряд», состояние только в адресе.
- `coach_review_check` POST `hw, note, [run, skip, done]`: новое — `check_homework`; уже проверенное — правка заметки без уведомления, `log_action` «поправили заметку к ДЗ клиента X», тост «Заметка сохранена». Ответ 302 / HTMX 200 + `HX-Redirect`.
- `homework.services`: `checked_list(client=None, limit=30, offset=0)`, `previous_note(hw)`, `update_note(hw_id, note)`. Шаблоны `review_video.html`, `review_finish.html`, `partials/checked_rows.html`; `partials/review.html` удалён. Переменная очереди в шаблоне — `section` (`tab` занята `coach/base.html`). На одном видео и в проходе меню скрыто классом `hw-focus` на body.

### 07 построил
- `TimeTemplate.windows: JSONField` = `[{"start":"ЧЧ:ММ","end":"ЧЧ:ММ","kind":"individual|group"}]`; `TimeTemplate.own: bool` (« · своё»), `TimeTemplate.label`; `start_time/end_time` — охват набора (в `save()`); миграция 0005 переносит интервалы в окна по 60 мин; `schedule.models.interval_windows(start, end) -> list[dict]`.
- `services.save_template(coach, windows: list[Window]) -> TimeTemplate` (`BookingError` `NO_WINDOWS` / `END_BEFORE_START`); `template_windows(t) -> list[Window]`; `window_dicts(windows)`; `new_slots_audience(kinds) -> QuerySet`.
- Форма: `days`*, `tpl`, `loaded`, `windows=1`, `win_start/win_end/win_kind`*, `notify`, `sent=1` (поля длительности удалены). `coach_create_slots?day=ISO` — день предвыбран; POST → 302 `coach_slots_done` `/coach/slots/done/?n=&days=&span=&sent=`. `coach_slots_preview`, шаблоны и HTMX-ветка `coach_slot_delete` (без `from=today`) отдают `#slots-form` (`partials/slots_preview.html`); `template_chips.html` удалён.
- CSS `.sf-*` под `.shell-coach`; body `sf-focus` скрывает меню; токены `--ab-divider` #EEF2F0, `--ab-dark-off` #3A4E49; шторка `#win-sheet` (циферблат — свой в `slots.js`, `clock.js` не тронут).

### 08 построил
- `notifications.display.coach_row(n) -> {n, icon, tone, title, text, action_label, action_url, time, unread}`; `coach_groups(notifications, now) -> [{title, items:[coach_row]}]`; `COACH_FILTERS["all"]` — события клиентов + сводка; свои действия — только `?f=mine`.
- Маршруты: `coach_profile_edit` `/coach/settings/profile/edit/` (GET); `coach_password` GET+POST (экран CS-password); `coach_profile_save` POST → 302 в настройки / 400 на экране профиля; `coach_avatar(_delete)` → 302 на `coach_profile_edit`.
- `accounts.forms.CoachPasswordForm(ClientPasswordForm)` — правила наследуются. Шаблоны `coach_profile_edit.html`, `coach_password.html`, `partials/coach_telegram_row.html`; удалены `coach_profile_form.html`, `coach_password_form.html`, `tests/test_p2_daystrip_notif.py`.
- Классы `.cn-*`, `.set-card*`, `.pe-*`, `body.cs-focus`; остальное — клиентские `.set-*`, `.pwd-*`, `.out-sheet`, `.clock` под `.shell-coach`.
