window.STATE =
{
  "version": 2,
  "slug": "design-v4",
  "dir": "2026-11-12-design-v4--wip",
  "title": "Scolio — макет целиком: состояния клиентки и экраны инструктора",
  "mode": "semi",
  "depth": "normal",
  "tier": "T3",
  "briefFile": "2026-11-12-brief.md",
  "memoryFile": "AGENTS.md",
  "memoryOwner": "autopilot",
  "skillDir": "C:/Users/xtron/.claude/skills/autopilot",
  "baseCommit": null,
  "startedAt": "2026-11-12T16:22:03+05:00",
  "updatedAt": "2026-11-12T16:42:37+05:00",
  "finishedAt": null,
  "stages": [
    {
      "id": "preflight",
      "status": "done",
      "startedAt": "2026-11-12T16:22:03+05:00",
      "finishedAt": "2026-11-12T16:22:19+05:00"
    },
    {
      "id": "manifest",
      "status": "done",
      "startedAt": "2026-11-12T16:22:19+05:00",
      "finishedAt": "2026-11-12T16:23:18+05:00"
    },
    {
      "id": "briefing",
      "status": "done",
      "startedAt": "2026-11-12T16:23:18+05:00",
      "finishedAt": "2026-11-12T16:28:45+05:00"
    },
    {
      "id": "spec",
      "status": "done",
      "startedAt": "2026-11-12T16:28:45+05:00",
      "finishedAt": "2026-11-12T16:42:36+05:00"
    },
    {
      "id": "plan",
      "status": "active",
      "startedAt": "2026-11-12T16:42:36+05:00"
    },
    {
      "id": "build",
      "status": "pending"
    },
    {
      "id": "review",
      "status": "pending"
    },
    {
      "id": "final",
      "status": "pending"
    }
  ],
  "requirements": {
    "total": 56,
    "done": 0,
    "inTicket": 56,
    "inSpec": 0,
    "placeholder": 0,
    "deferred": 0,
    "dropped": 0
  },
  "tickets": [
    {
      "id": "01",
      "title": "Клиентка: вход, Главная в обычный день, состояния Домашек",
      "requirements": [
        "R01",
        "R02",
        "R03",
        "R05",
        "R06",
        "R07",
        "R08",
        "R09",
        "R10",
        "R11",
        "R20",
        "R23",
        "R53i"
      ],
      "blockedBy": [],
      "wave": 1,
      "zone": [
        "templates/accounts/login.html",
        "accounts/views.py",
        "accounts/forms.py",
        "templates/client/",
        "accounts/views.client_home",
        "day_card",
        "templates/homework/",
        "homework/views.py",
        "static/js/homework.js",
        "static/js/accounts.js",
        "static/css/app.css",
        "tests/e2e/test_client.py"
      ],
      "review": "да — вход",
      "model": "сильная",
      "status": "pending",
      "retries": 0,
      "repairs": 0
    },
    {
      "id": "02",
      "title": "Клиентка: состояния Записи, выбор периода, сверка остальных экранов",
      "requirements": [
        "R02",
        "R03",
        "R12",
        "R13",
        "R14",
        "R15",
        "R16",
        "R17",
        "R18",
        "R19",
        "R21",
        "R22",
        "R24",
        "R25",
        "R26"
      ],
      "blockedBy": [
        "01"
      ],
      "wave": 2,
      "zone": [
        "templates/schedule/",
        "schedule/views.py",
        "schedule/services.py",
        "nearest_free_day",
        "static/js/booking.js",
        "templates/stats/",
        "stats/views.client_progress",
        "static/js/period.js",
        "templates/notifications/",
        "templates/accounts/",
        "static/css/app.css"
      ],
      "review": "нет",
      "model": "обычная",
      "status": "pending",
      "retries": 0,
      "repairs": 0
    },
    {
      "id": "03",
      "title": "Инструктор: новая оболочка, «Сегодня» и шторка окна",
      "requirements": [
        "R01",
        "R04",
        "R05",
        "R27",
        "R28",
        "G02",
        "R53i",
        "R54i"
      ],
      "blockedBy": [
        "02"
      ],
      "wave": 3,
      "zone": [
        "templates/coach/base.html",
        "templates/components/coach_nav.html",
        "templates/coach/today.html",
        "templates/schedule/partials/today_body.html",
        "schedule/views.py",
        "schedule/services.py",
        "coach_cancel",
        "toggle_attended",
        "mark_all_attended",
        "week_days",
        "homework_required*",
        "schedule/models.py",
        "hw_waived",
        "schedule/urls.py",
        "static/js/today.js",
        "core/context_processors.py",
        "static/css/app.css"
      ],
      "review": "да — фундамент",
      "model": "сильная",
      "status": "pending",
      "retries": 0,
      "repairs": 0
    },
    {
      "id": "04",
      "title": "Инструктор: перенос, запись на окно, напоминание, день без окон, «Все записи»",
      "requirements": [
        "R27",
        "R29",
        "R30",
        "R31",
        "R32",
        "R33"
      ],
      "blockedBy": [
        "03"
      ],
      "wave": 4,
      "zone": [
        "templates/schedule/partials/",
        "templates/schedule/coach_week.html",
        "schedule/views.py",
        "coach_move_targets",
        "coach_slot_book",
        "coach_remind_all",
        "coach_week",
        "schedule/services.py",
        "move_days",
        "bookable_slots_for",
        "candidate_label",
        "week_days",
        "schedule/urls.py",
        "bot/reminders.py",
        "core/grammar.py",
        "accusative_name",
        "static/js/today.js",
        "static/css/app.css"
      ],
      "review": "нет",
      "model": "обычная",
      "status": "pending",
      "retries": 0,
      "repairs": 0
    },
    {
      "id": "05",
      "title": "Инструктор: клиенты плитками, карточка, добавление и правка; статистика убрана",
      "requirements": [
        "R34",
        "R35",
        "R36",
        "R37",
        "R38",
        "R39",
        "G01",
        "G02"
      ],
      "blockedBy": [
        "04"
      ],
      "wave": 5,
      "zone": [
        "templates/coach/",
        "accounts/views.py",
        "accounts/services.py",
        "change_lesson_type",
        "accounts/forms.py",
        "accounts/urls.py",
        "stats/services.py",
        "client_card",
        "client_tiles",
        "clients_table",
        "stats/views.py",
        "stats/urls.py",
        "static/js/stats.js",
        "static/js/accounts.js",
        "static/css/app.css",
        "core/seed_demo"
      ],
      "review": "да — пароли",
      "model": "сильная",
      "status": "pending",
      "retries": 0,
      "repairs": 0
    },
    {
      "id": "06",
      "title": "Инструктор: проверка ДЗ — очередь, одно видео, «Проверять подряд», проверенные",
      "requirements": [
        "R40",
        "R41",
        "R42",
        "R43"
      ],
      "blockedBy": [
        "05"
      ],
      "wave": 6,
      "zone": [
        "templates/homework/",
        "homework/views.py",
        "coach_review",
        "coach_review_check",
        "homework/services.py",
        "checked_list",
        "previous_note",
        "static/js/review.js",
        "static/css/app.css",
        "tests/test_hw_review.py"
      ],
      "review": "нет",
      "model": "обычная",
      "status": "pending",
      "retries": 0,
      "repairs": 0
    },
    {
      "id": "07",
      "title": "Инструктор: «Создать запись» одним экраном, редактор окна, шаблоны-наборы, «Готово»",
      "requirements": [
        "R49",
        "R50",
        "R51",
        "R52"
      ],
      "blockedBy": [
        "06"
      ],
      "wave": 7,
      "zone": [
        "templates/schedule/create_slots.html",
        "schedule/views.py",
        "coach_create_slots",
        "coach_slots_preview",
        "coach_slot_delete",
        "coach_slots_done",
        "schedule/services.py",
        "save_template",
        "schedule/models.py",
        "TimeTemplate.windows",
        "schedule/urls.py",
        "static/js/slots.js",
        "static/js/clock.js",
        "static/css/app.css",
        "tests/test_booking_pages.py"
      ],
      "review": "да — миграция данных",
      "model": "сильная",
      "status": "pending",
      "retries": 0,
      "repairs": 0
    },
    {
      "id": "08",
      "title": "Инструктор: уведомления, настройки, профиль, пароль, выход",
      "requirements": [
        "R44",
        "R45",
        "R46",
        "R47",
        "R48",
        "G02"
      ],
      "blockedBy": [
        "07"
      ],
      "wave": 8,
      "zone": [
        "templates/notifications/",
        "notifications/views.py",
        "notifications/display.py",
        "coach_row",
        "templates/accounts/coach_settings.html",
        "accounts/views.py",
        "accounts/forms.py",
        "accounts/urls.py",
        "static/js/notifications.js",
        "static/css/app.css"
      ],
      "review": "да — пароли",
      "model": "обычная",
      "status": "pending",
      "retries": 0,
      "repairs": 0
    },
    {
      "id": "09",
      "title": "Сквозная проверка в браузере обеих ролей и уборка",
      "requirements": [
        "R01",
        "R53i"
      ],
      "blockedBy": [
        "08"
      ],
      "wave": 9,
      "zone": [
        "tests/e2e/",
        "static/css/app.css",
        "templates/coach/placeholder.html",
        "templates/client/placeholder.html",
        "core/",
        "seed_demo",
        "tests/test_seed_demo.py"
      ],
      "review": "нет",
      "model": "обычная",
      "status": "pending",
      "retries": 0,
      "repairs": 0
    }
  ],
  "tests": null,
  "debt": {
    "placeholders": [],
    "assumptions": [],
    "emptyEnv": []
  },
  "additions": [],
  "coverage": {
    "found": 16,
    "fixed": 16,
    "deferred": 0,
    "items": []
  },
  "concerns": [],
  "blind": null,
  "beats": [
    "2026-11-12T16:22:03+05:00",
    "2026-11-12T16:22:19+05:00",
    "2026-11-12T16:22:56+05:00",
    "2026-11-12T16:23:18+05:00",
    "2026-11-12T16:23:48+05:00",
    "2026-11-12T16:28:45+05:00",
    "2026-11-12T16:42:35+05:00",
    "2026-11-12T16:42:36+05:00",
    "2026-11-12T16:42:37+05:00"
  ],
  "rev": 14,
  "waiting": null,
  "waits": [
    {
      "kind": "briefing",
      "from": "2026-11-12T16:23:48+05:00",
      "to": "2026-11-12T16:28:45+05:00"
    }
  ],
  "log": [
    {
      "t": "2026-11-12T16:22:03+05:00",
      "k": "init"
    },
    {
      "t": "2026-11-12T16:22:19+05:00",
      "k": "stage",
      "id": "manifest",
      "act": "start"
    },
    {
      "t": "2026-11-12T16:23:18+05:00",
      "k": "stage",
      "id": "briefing",
      "act": "start"
    },
    {
      "t": "2026-11-12T16:23:48+05:00",
      "k": "ask",
      "kind": "briefing",
      "note": "три вопроса — инструктор на компьютере, что не попало в макет, хвосты прошлой сборки"
    },
    {
      "t": "2026-11-12T16:28:45+05:00",
      "k": "answered",
      "kind": "briefing"
    },
    {
      "t": "2026-11-12T16:28:45+05:00",
      "k": "gate",
      "g": "G1",
      "ok": false,
      "open": 55,
      "total": 56
    },
    {
      "t": "2026-11-12T16:28:45+05:00",
      "k": "stage",
      "id": "spec",
      "act": "start"
    },
    {
      "t": "2026-11-12T16:42:35+05:00",
      "k": "gate",
      "g": "G2",
      "ok": true,
      "found": 16,
      "fixed": 16,
      "deferred": 0
    },
    {
      "t": "2026-11-12T16:42:36+05:00",
      "k": "stage",
      "id": "plan",
      "act": "start"
    },
    {
      "t": "2026-11-12T16:42:36+05:00",
      "k": "tier",
      "v": "T3"
    },
    {
      "t": "2026-11-12T16:42:37+05:00",
      "k": "tickets",
      "n": 9
    },
    {
      "t": "2026-11-12T16:42:37+05:00",
      "k": "gate",
      "g": "G3",
      "ok": true,
      "problems": 0
    }
  ],
  "reqList": [
    {
      "id": "R01",
      "text": "«из макета дизайна превратил это все на сайте»",
      "status": "in-ticket"
    },
    {
      "id": "R02",
      "text": "«Часть макета для клиента уже реализована в коде» — сверить готовые экраны клиентки с макетом",
      "status": "in-ticket"
    },
    {
      "id": "R03",
      "text": "«закончить полностью с клиентом»",
      "status": "in-ticket"
    },
    {
      "id": "R04",
      "text": "«для инструктора нет» — экраны инструктора по макету",
      "status": "in-ticket"
    },
    {
      "id": "R05",
      "text": "«а затем переходить к инструктору» — порядок: сначала клиентка",
      "status": "in-ticket"
    },
    {
      "id": "R06",
      "text": "доска «Вход» (LOGIN.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R07",
      "text": "доска «Вход — ошибка» (LOGIN-error.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R08",
      "text": "доска «AB · Главная — обычный день» (AB-home-day.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R09",
      "text": "доска «AB · Домашки — до загрузки» (AB-hw-empty.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R10",
      "text": "доска «AB · Домашки — видео длиннее 5 минут» (AB-hw-err-long.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R11",
      "text": "доска «AB · Домашки — нет интернета» (AB-hw-err-net.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R12",
      "text": "доска «AB · Запись — «Недоступно»» (AB-book-unavail.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R13",
      "text": "доска «AB · Запись — день без окон» (AB-book-empty.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R14",
      "text": "доска «AB · Прогресс — выбрать период» (AB-period.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R15",
      "text": "доска «AB · Вся неделя» (AB-week.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R16",
      "text": "доска «AB · Все записи» (AB-mybookings.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R17",
      "text": "доска «AB · Своё время напоминания» (AB-time.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R18",
      "text": "доска «AB · Сменить пароль» (AB-password.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R19",
      "text": "доска «AB · Выйти из аккаунта» (AB-logout.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R20",
      "text": "доска «AB · Главная — тест» (AB-home-test.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R21",
      "text": "доска «AB · Запись» (AB-book.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R22",
      "text": "доска «AB · Подтверждение записи» (AB-confirm.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R23",
      "text": "доска «AB · Домашки» (AB-homework.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R24",
      "text": "доска «AB · Прогресс» (AB-progress.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R25",
      "text": "доска «AB · Уведомления» (AB-notifications.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R26",
      "text": "доска «AB · Настройки» (AB-settings.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R27",
      "text": "доска «И1 · Сегодня» (C1-today.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R28",
      "text": "доска «И1 · Отметка и действия — группа 13:00» (C1-sheet.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R29",
      "text": "доска «И1 · «Другой день…» — перенос» (C1-move.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R30",
      "text": "доска «И1 · «+ Записать» на свободное окно» (C1-assign.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R31",
      "text": "доска «И1 · Все записи (кнопка «Все записи»)» (W-all.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R32",
      "text": "доска «И1 · «Напомнить» — подтверждение» (C1-remind.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R33",
      "text": "доска «И1 · День без окон (выбран вторник)» (C1-empty-day.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R34",
      "text": "доска «Клиенты · 3 — плитки» (K3-grid.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R35",
      "text": "доска «Клиенты · карточка клиента» (K-profile.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R36",
      "text": "доска «Клиенты · изменить данные (⋯)» (K-edit.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R37",
      "text": "доска «Клиенты · добавить клиента» (K-add.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R38",
      "text": "доска «Клиенты · клиент добавлен — WhatsApp» (K-added.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R39",
      "text": "доска «Клиенты · «Записать» из карточки» (K-book.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R40",
      "text": "доска «Домашки · 1 — очередь списком» (D2-queue.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R41",
      "text": "доска «Домашки · «Проверять подряд»» (D-run.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R42",
      "text": "доска «Домашки · одно видео (нажали на Тимура)» (D-single.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R43",
      "text": "доска «Домашки · вкладка «Проверенные»» (D2-checked.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R44",
      "text": "доска «Инструктор · Уведомления» (CN-notifications.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R45",
      "text": "доска «Инструктор · Настройки (весь экран с прокруткой)» (CS-settings.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R46",
      "text": "доска «Инструктор · Изменить профиль» (CS-profile-edit.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R47",
      "text": "доска «Инструктор · Сменить пароль» (CS-password.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R48",
      "text": "доска «Инструктор · Выйти из аккаунта» (CS-logout.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R49",
      "text": "доска «Создать запись · 1 — один экран» (S1-form.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R50",
      "text": "доска «Создать запись · 1 — «+ Добавить окно»» (S1-custom.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R51",
      "text": "доска «Создать запись · готово» (S-done.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R52",
      "text": "доска «Создать запись · 1 — «⋯» изменить окно (часики открыты)» (S1-edit.dc.html)",
      "status": "in-ticket"
    },
    {
      "id": "R53i",
      "text": "(подразумевается) то, что уже работает (запись, ДЗ, уведомления, тесты), не ломается",
      "status": "in-ticket"
    },
    {
      "id": "R54i",
      "text": "(подразумевается) инструктор в основном за компьютером (ТЗ), а макет инструктора — только телефон",
      "status": "in-ticket"
    },
    {
      "id": "G01",
      "text": "«статистики по клиентам убираем» — таблица статистики инструктора уходит с сайта",
      "status": "in-ticket"
    },
    {
      "id": "G02",
      "text": "«Все остальное оставляем» — функции инструктора, которых нет в макете («Мои действия», «Не пришёл», сброс пароля клиента), остаются в новом стиле",
      "status": "in-ticket"
    }
  ],
  "gates": {
    "G1": {
      "ok": false,
      "at": "2026-11-12T16:28:45+05:00",
      "open": 55,
      "total": 56
    },
    "G2": {
      "ok": true,
      "at": "2026-11-12T16:42:35+05:00",
      "found": 16,
      "fixed": 16,
      "deferred": 0
    },
    "G3": {
      "ok": true,
      "at": "2026-11-12T16:42:37+05:00",
      "problems": 0
    }
  },
  "result": null
}
