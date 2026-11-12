window.STATE =
{
  "version": 2,
  "slug": "design-v4",
  "dir": "2026-11-12-design-v4",
  "title": "Scolio — макет целиком: состояния клиентки и экраны инструктора",
  "mode": "semi",
  "depth": "normal",
  "tier": "T3",
  "briefFile": "2026-11-12-brief.md",
  "memoryFile": "AGENTS.md",
  "memoryOwner": "autopilot",
  "skillDir": "C:/Users/xtron/.claude/skills/autopilot",
  "baseCommit": "682117f",
  "startedAt": "2026-11-12T16:22:03+05:00",
  "updatedAt": "2026-11-13T01:47:20+05:00",
  "finishedAt": "2026-11-13T01:47:20+05:00",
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
      "status": "done",
      "startedAt": "2026-11-12T16:42:36+05:00",
      "finishedAt": "2026-11-12T16:43:02+05:00"
    },
    {
      "id": "build",
      "status": "done",
      "startedAt": "2026-11-12T16:43:02+05:00",
      "finishedAt": "2026-11-13T01:19:22+05:00"
    },
    {
      "id": "review",
      "status": "done",
      "startedAt": "2026-11-13T01:19:22+05:00",
      "finishedAt": "2026-11-13T01:32:31+05:00"
    },
    {
      "id": "final",
      "status": "done",
      "startedAt": "2026-11-13T01:32:31+05:00",
      "finishedAt": "2026-11-13T01:47:20+05:00"
    }
  ],
  "requirements": {
    "total": 56,
    "done": 56,
    "inTicket": 0,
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
      "status": "done",
      "startedAt": "2026-11-12T16:43:02+05:00",
      "finishedAt": "2026-11-12T16:59:17+05:00",
      "retries": 0,
      "repairs": 0,
      "tests": {
        "passed": 753,
        "failed": 0
      },
      "commit": "5b37867"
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
      "status": "done",
      "startedAt": "2026-11-12T16:57:54+05:00",
      "finishedAt": "2026-11-12T17:04:06+05:00",
      "retries": 0,
      "repairs": 0,
      "tests": {
        "passed": 765,
        "failed": 0
      },
      "commit": "b1e4202"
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
      "status": "done",
      "startedAt": "2026-11-12T17:04:07+05:00",
      "finishedAt": "2026-11-12T20:03:51+05:00",
      "retries": 0,
      "repairs": 1,
      "repairFindings": [
        "hw_waived не учтён в stats.services._load: отменённый без ДЗ день считается пропуском"
      ],
      "tests": {
        "passed": 781,
        "failed": 0
      },
      "commit": "ef147d8"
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
      "status": "done",
      "startedAt": "2026-11-12T19:59:58+05:00",
      "finishedAt": "2026-11-12T20:12:41+05:00",
      "retries": 0,
      "repairs": 0,
      "tests": {
        "passed": 817,
        "failed": 0
      },
      "commit": "3eff084"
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
      "status": "done",
      "startedAt": "2026-11-12T20:12:42+05:00",
      "finishedAt": "2026-11-12T20:32:58+05:00",
      "retries": 0,
      "repairs": 0,
      "tests": {
        "passed": 840,
        "failed": 0
      },
      "commit": "3fe9daa"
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
      "status": "done",
      "startedAt": "2026-11-12T20:31:07+05:00",
      "finishedAt": "2026-11-12T20:39:11+05:00",
      "retries": 0,
      "repairs": 0,
      "tests": {
        "passed": 853,
        "failed": 0
      },
      "commit": "a1ffac6"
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
      "status": "done",
      "startedAt": "2026-11-12T20:39:13+05:00",
      "finishedAt": "2026-11-12T20:58:50+05:00",
      "retries": 0,
      "repairs": 0,
      "tests": {
        "passed": 870,
        "failed": 0
      },
      "commit": "bd76e91"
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
      "status": "done",
      "startedAt": "2026-11-12T20:57:28+05:00",
      "finishedAt": "2026-11-13T01:13:33+05:00",
      "retries": 0,
      "repairs": 0,
      "tests": {
        "passed": 890,
        "failed": 0
      },
      "commit": "1352210"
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
      "status": "done",
      "startedAt": "2026-11-12T21:09:17+05:00",
      "finishedAt": "2026-11-13T01:19:20+05:00",
      "retries": 0,
      "repairs": 0,
      "tests": {
        "passed": 891,
        "failed": 0
      },
      "commit": "fe57733"
    },
    {
      "id": "F1",
      "title": "Ремонт ветки по код-ревью",
      "requirements": [
        "R35",
        "R36",
        "R42",
        "R44",
        "R53i",
        "R01"
      ],
      "blockedBy": [],
      "wave": 10,
      "zone": [
        "accounts/services.py",
        "accounts/views.py",
        "_genitive_name",
        "core/grammar.py",
        "homework/views.py",
        "templates/homework/review_video.html",
        "notifications/display.py",
        "notifications/models.py",
        "core/management/commands/seed_demo.py",
        "tests/",
        "tests/e2e/test_coach_route.py"
      ],
      "review": "да — ремонт ветки",
      "model": "сильная",
      "status": "done",
      "startedAt": "2026-11-13T01:23:07+05:00",
      "finishedAt": "2026-11-13T01:32:30+05:00",
      "retries": 0,
      "repairs": 0,
      "tests": {
        "passed": 905,
        "failed": 0
      },
      "commit": "c14a979"
    },
    {
      "id": "F2",
      "title": "Тексты уведомлений по доскам (расхождение слепой приёмки)",
      "requirements": [
        "R44",
        "R25"
      ],
      "blockedBy": [],
      "wave": 11,
      "zone": [
        "homework/services.py",
        "notify_coach",
        "bot/reminders.py",
        "morning_text",
        "notifications/display.py",
        "core/management/commands/seed_demo.py",
        "tests/"
      ],
      "review": "нет",
      "model": "обычная",
      "status": "done",
      "retries": 0,
      "repairs": 0,
      "startedAt": "2026-11-13T01:41:03+05:00",
      "finishedAt": "2026-11-13T01:45:51+05:00",
      "tests": {
        "passed": 908,
        "failed": 0
      },
      "commit": "7b921b9"
    }
  ],
  "tests": {
    "passed": 908,
    "failed": 0
  },
  "debt": {
    "placeholders": [],
    "assumptions": [
      "Плашка записи на сегодня: «На сегодня вы уже записаны / Тренировка сегодня — отменить её уже нельзя» — текста в макете нет",
      "Тексты «Пароль изменён / Ваш новый пароль в Scolio.», «сегодня · можно сдать до 23:59», «Тренировка отменена» в карточке — своих формулировок на досках нет",
      "Пароль клиента генерируется 8 случайными символами, а не в виде «luna-4827» с доски — надёжнее",
      "Правка уже проверенной заметки и тексты «Заметка сохранена», «Проверенных пока нет», «Новых видео пока нет.», «Сохранить заметку» — на досках не нарисованы",
      "Заголовок «Сменился тип занятий» у уведомления клиентке — текста на досках нет"
    ],
    "emptyEnv": []
  },
  "additions": [],
  "coverage": {
    "found": 16,
    "fixed": 16,
    "deferred": 0,
    "items": []
  },
  "concerns": [
    "homework/storage.py — докачка на Google Диске не проверена вживую (CORS заголовка Range)",
    "static/js/homework.js:352 — 308 без Range после куска считается принятым целиком (должно быть offset=0)",
    "static/js/homework.js:333 — 5xx при докачке показывается как «Нет интернета»",
    "schedule/views.py _decorate_rows — вызывает приватный stats_services._load",
    "schedule/views.py coach_booking_action/coach_slot_delete — прошедший день «только просмотр» держится только на разметке, сервер принимает POST",
    "«Все записи»: строки недель до текущего понедельника без ссылки — coach_today?day= не открывает такие дни",
    "schedule/services.move_days — только дни, где созданы окна, а не 6 календарных",
    "accounts/services.change_lesson_type — уведомление о смене типа идёт видом SLOTS_OPENED, отдельного вида нет",
    "accounts/views.py:203 _remember_access — пароль открытым текстом в сессии, пока не показан; нет срока годности",
    "accounts/forms.py:21 — пароль, который ставит инструктор: ≥6 без цифры, у клиентки 8+цифра (ADR 0020)",
    "stats/views.py:647 — HX-Request вручную вместо core.htmx.is_htmx; пустые строки между функциями",
    "accounts/views.py:500 coach_client_reset_password — на маршрут никто не ссылается",
    "homework/views.py — «Заметка для <Тимура>» через приватную accounts.views._genitive_name (нужен core.grammar.genitive_name)",
    "static/js/slots.js — циферблат окна продублирован с clock.js",
    "Миграция 0005 при откате теряет типы окон в наборе (вперёд без потерь)",
    "schedule/migrations/0005:25-29 — forward не пересчитывает start_time/end_time по окнам: 09:30–12:00 подписан «09:30–12:00», а окна до 11:30",
    "schedule/migrations/0005:32-37 — круг вперёд-назад для некратного интервала возвращает другой end_time",
    "schedule/migrations/0005:24-29 — шаблон с end<=start переезжает с windows=[] и может открыть форму пустой; тест миграции без некратных/дубликатов",
    "notifications/display.coach_row — старые строки ДЗ без даты показывают «Видео, 3:12.» вместо «Видео за сегодня, 3:12.»",
    "notifications/services.py:16-22 — ключи bookings/homework в COACH_FILTERS остались без интерфейса",
    "notifications/display.py:71-91 — заголовки строятся регулярками по текстам; нет тестов, привязанных к текстам notify_coach"
  ],
  "blind": {
    "checked": 56,
    "matched": 54,
    "mismatches": [
      "R44 — тексты ленты инструктора не как на доске: «Видео, 1:00.» вместо «Видео за сегодня, 3:12.», утренняя сводка «Сегодня N тренировок…» вместо «Сегодня придут N человек: 12:00, 13:00 (группа)…»",
      "R25 — демо-данные заливают клиентке старые тексты уведомлений, не как на доске AB-notifications"
    ]
  },
  "beats": [
    "2026-11-12T16:22:03+05:00",
    "2026-11-12T16:22:19+05:00",
    "2026-11-12T16:22:56+05:00",
    "2026-11-12T16:23:18+05:00",
    "2026-11-12T16:23:48+05:00",
    "2026-11-12T16:28:45+05:00",
    "2026-11-12T16:42:35+05:00",
    "2026-11-12T16:42:36+05:00",
    "2026-11-12T16:42:37+05:00",
    "2026-11-12T16:42:48+05:00",
    "2026-11-12T16:43:02+05:00",
    "2026-11-12T16:57:53+05:00",
    "2026-11-12T16:57:54+05:00",
    "2026-11-12T16:59:17+05:00",
    "2026-11-12T17:04:06+05:00",
    "2026-11-12T17:04:07+05:00",
    "2026-11-12T19:59:57+05:00",
    "2026-11-12T19:59:58+05:00",
    "2026-11-12T20:01:46+05:00",
    "2026-11-12T20:01:47+05:00",
    "2026-11-12T20:03:51+05:00",
    "2026-11-12T20:12:41+05:00",
    "2026-11-12T20:12:42+05:00",
    "2026-11-12T20:31:05+05:00",
    "2026-11-12T20:31:06+05:00",
    "2026-11-12T20:31:07+05:00",
    "2026-11-12T20:32:58+05:00",
    "2026-11-12T20:39:11+05:00",
    "2026-11-12T20:39:12+05:00",
    "2026-11-12T20:39:13+05:00",
    "2026-11-12T20:57:26+05:00",
    "2026-11-12T20:57:27+05:00",
    "2026-11-12T20:57:28+05:00",
    "2026-11-12T20:58:50+05:00",
    "2026-11-12T20:58:51+05:00",
    "2026-11-12T21:09:16+05:00",
    "2026-11-12T21:09:17+05:00",
    "2026-11-13T01:13:33+05:00",
    "2026-11-13T01:13:34+05:00",
    "2026-11-13T01:19:20+05:00",
    "2026-11-13T01:19:21+05:00",
    "2026-11-13T01:19:22+05:00",
    "2026-11-13T01:23:06+05:00",
    "2026-11-13T01:23:07+05:00",
    "2026-11-13T01:31:21+05:00",
    "2026-11-13T01:31:22+05:00",
    "2026-11-13T01:32:30+05:00",
    "2026-11-13T01:32:31+05:00",
    "2026-11-13T01:40:53+05:00",
    "2026-11-13T01:41:02+05:00",
    "2026-11-13T01:41:03+05:00",
    "2026-11-13T01:45:51+05:00",
    "2026-11-13T01:45:52+05:00",
    "2026-11-13T01:47:20+05:00"
  ],
  "rev": 76,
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
    },
    {
      "t": "2026-11-12T16:43:02+05:00",
      "k": "stage",
      "id": "build",
      "act": "start"
    },
    {
      "t": "2026-11-12T16:43:02+05:00",
      "k": "ticket",
      "ids": [
        "01"
      ],
      "act": "start"
    },
    {
      "t": "2026-11-12T16:57:53+05:00",
      "k": "ticket",
      "ids": [
        "01"
      ],
      "act": "done",
      "tests": {
        "passed": 753,
        "failed": 0
      }
    },
    {
      "t": "2026-11-12T16:57:53+05:00",
      "k": "add",
      "key": "concerns",
      "n": 1
    },
    {
      "t": "2026-11-12T16:57:54+05:00",
      "k": "ticket",
      "ids": [
        "01"
      ],
      "act": "review"
    },
    {
      "t": "2026-11-12T16:57:54+05:00",
      "k": "ticket",
      "ids": [
        "02"
      ],
      "act": "start"
    },
    {
      "t": "2026-11-12T16:59:17+05:00",
      "k": "ticket",
      "ids": [
        "01"
      ],
      "act": "done",
      "tests": {
        "passed": 753,
        "failed": 0
      }
    },
    {
      "t": "2026-11-12T16:59:17+05:00",
      "k": "add",
      "key": "concerns",
      "n": 2
    },
    {
      "t": "2026-11-12T17:04:06+05:00",
      "k": "ticket",
      "ids": [
        "02"
      ],
      "act": "done",
      "tests": {
        "passed": 765,
        "failed": 0
      }
    },
    {
      "t": "2026-11-12T17:04:07+05:00",
      "k": "add",
      "key": "debt.assumptions",
      "n": 1
    },
    {
      "t": "2026-11-12T17:04:07+05:00",
      "k": "ticket",
      "ids": [
        "03"
      ],
      "act": "start"
    },
    {
      "t": "2026-11-12T19:59:57+05:00",
      "k": "ticket",
      "ids": [
        "03"
      ],
      "act": "done",
      "tests": {
        "passed": 779,
        "failed": 0
      }
    },
    {
      "t": "2026-11-12T19:59:58+05:00",
      "k": "ticket",
      "ids": [
        "03"
      ],
      "act": "review"
    },
    {
      "t": "2026-11-12T19:59:58+05:00",
      "k": "ticket",
      "ids": [
        "04"
      ],
      "act": "start"
    },
    {
      "t": "2026-11-12T20:01:46+05:00",
      "k": "ticket",
      "ids": [
        "03"
      ],
      "act": "repair",
      "note": "hw_waived не учтён в stats.services._load: отменённый без ДЗ день считается пропуском"
    },
    {
      "t": "2026-11-12T20:01:47+05:00",
      "k": "add",
      "key": "concerns",
      "n": 2
    },
    {
      "t": "2026-11-12T20:03:51+05:00",
      "k": "ticket",
      "ids": [
        "03"
      ],
      "act": "done",
      "tests": {
        "passed": 781,
        "failed": 0
      }
    },
    {
      "t": "2026-11-12T20:12:41+05:00",
      "k": "ticket",
      "ids": [
        "04"
      ],
      "act": "done",
      "tests": {
        "passed": 817,
        "failed": 0
      }
    },
    {
      "t": "2026-11-12T20:12:41+05:00",
      "k": "add",
      "key": "concerns",
      "n": 2
    },
    {
      "t": "2026-11-12T20:12:42+05:00",
      "k": "ticket",
      "ids": [
        "05"
      ],
      "act": "start"
    },
    {
      "t": "2026-11-12T20:31:05+05:00",
      "k": "ticket",
      "ids": [
        "05"
      ],
      "act": "done",
      "tests": {
        "passed": 840,
        "failed": 0
      }
    },
    {
      "t": "2026-11-12T20:31:05+05:00",
      "k": "add",
      "key": "concerns",
      "n": 1
    },
    {
      "t": "2026-11-12T20:31:06+05:00",
      "k": "add",
      "key": "debt.assumptions",
      "n": 2
    },
    {
      "t": "2026-11-12T20:31:06+05:00",
      "k": "ticket",
      "ids": [
        "05"
      ],
      "act": "review"
    },
    {
      "t": "2026-11-12T20:31:07+05:00",
      "k": "ticket",
      "ids": [
        "06"
      ],
      "act": "start"
    },
    {
      "t": "2026-11-12T20:32:58+05:00",
      "k": "ticket",
      "ids": [
        "05"
      ],
      "act": "done",
      "tests": {
        "passed": 840,
        "failed": 0
      }
    },
    {
      "t": "2026-11-12T20:32:58+05:00",
      "k": "add",
      "key": "concerns",
      "n": 4
    },
    {
      "t": "2026-11-12T20:39:11+05:00",
      "k": "ticket",
      "ids": [
        "06"
      ],
      "act": "done",
      "tests": {
        "passed": 853,
        "failed": 0
      }
    },
    {
      "t": "2026-11-12T20:39:12+05:00",
      "k": "add",
      "key": "concerns",
      "n": 1
    },
    {
      "t": "2026-11-12T20:39:12+05:00",
      "k": "add",
      "key": "debt.assumptions",
      "n": 1
    },
    {
      "t": "2026-11-12T20:39:13+05:00",
      "k": "ticket",
      "ids": [
        "07"
      ],
      "act": "start"
    },
    {
      "t": "2026-11-12T20:57:26+05:00",
      "k": "ticket",
      "ids": [
        "07"
      ],
      "act": "done",
      "tests": {
        "passed": 870,
        "failed": 0
      }
    },
    {
      "t": "2026-11-12T20:57:27+05:00",
      "k": "add",
      "key": "concerns",
      "n": 2
    },
    {
      "t": "2026-11-12T20:57:27+05:00",
      "k": "ticket",
      "ids": [
        "07"
      ],
      "act": "review"
    },
    {
      "t": "2026-11-12T20:57:28+05:00",
      "k": "ticket",
      "ids": [
        "08"
      ],
      "act": "start"
    },
    {
      "t": "2026-11-12T20:58:50+05:00",
      "k": "ticket",
      "ids": [
        "07"
      ],
      "act": "done",
      "tests": {
        "passed": 870,
        "failed": 0
      }
    },
    {
      "t": "2026-11-12T20:58:51+05:00",
      "k": "add",
      "key": "concerns",
      "n": 3
    },
    {
      "t": "2026-11-12T21:09:16+05:00",
      "k": "ticket",
      "ids": [
        "08"
      ],
      "act": "done",
      "tests": {
        "passed": 890,
        "failed": 0
      }
    },
    {
      "t": "2026-11-12T21:09:16+05:00",
      "k": "add",
      "key": "concerns",
      "n": 1
    },
    {
      "t": "2026-11-12T21:09:17+05:00",
      "k": "ticket",
      "ids": [
        "08"
      ],
      "act": "review"
    },
    {
      "t": "2026-11-12T21:09:17+05:00",
      "k": "ticket",
      "ids": [
        "09"
      ],
      "act": "start"
    },
    {
      "t": "2026-11-13T01:13:33+05:00",
      "k": "ticket",
      "ids": [
        "08"
      ],
      "act": "done",
      "tests": {
        "passed": 890,
        "failed": 0
      }
    },
    {
      "t": "2026-11-13T01:13:34+05:00",
      "k": "add",
      "key": "concerns",
      "n": 2
    },
    {
      "t": "2026-11-13T01:19:20+05:00",
      "k": "ticket",
      "ids": [
        "09"
      ],
      "act": "done",
      "tests": {
        "passed": 891,
        "failed": 0
      }
    },
    {
      "t": "2026-11-13T01:19:21+05:00",
      "k": "tests",
      "passed": 891,
      "failed": 0
    },
    {
      "t": "2026-11-13T01:19:22+05:00",
      "k": "stage",
      "id": "review",
      "act": "start"
    },
    {
      "t": "2026-11-13T01:23:06+05:00",
      "k": "tickets",
      "n": 10
    },
    {
      "t": "2026-11-13T01:23:06+05:00",
      "k": "gate",
      "g": "G3",
      "ok": true,
      "problems": 0
    },
    {
      "t": "2026-11-13T01:23:07+05:00",
      "k": "ticket",
      "ids": [
        "F1"
      ],
      "act": "start"
    },
    {
      "t": "2026-11-13T01:23:07+05:00",
      "k": "add",
      "key": "report",
      "n": 12
    },
    {
      "t": "2026-11-13T01:31:21+05:00",
      "k": "ticket",
      "ids": [
        "F1"
      ],
      "act": "done",
      "tests": {
        "passed": 905,
        "failed": 0
      }
    },
    {
      "t": "2026-11-13T01:31:22+05:00",
      "k": "ticket",
      "ids": [
        "F1"
      ],
      "act": "review"
    },
    {
      "t": "2026-11-13T01:31:22+05:00",
      "k": "add",
      "key": "debt.assumptions",
      "n": 1
    },
    {
      "t": "2026-11-13T01:32:30+05:00",
      "k": "ticket",
      "ids": [
        "F1"
      ],
      "act": "done",
      "tests": {
        "passed": 905,
        "failed": 0
      }
    },
    {
      "t": "2026-11-13T01:32:31+05:00",
      "k": "stage",
      "id": "final",
      "act": "start"
    },
    {
      "t": "2026-11-13T01:40:53+05:00",
      "k": "gate",
      "g": "G4",
      "ok": false,
      "checked": 56,
      "matched": 54
    },
    {
      "t": "2026-11-13T01:41:02+05:00",
      "k": "tickets",
      "n": 11
    },
    {
      "t": "2026-11-13T01:41:03+05:00",
      "k": "ticket",
      "ids": [
        "F2"
      ],
      "act": "start"
    },
    {
      "t": "2026-11-13T01:45:51+05:00",
      "k": "ticket",
      "ids": [
        "F2"
      ],
      "act": "done",
      "tests": {
        "passed": 908,
        "failed": 0
      }
    },
    {
      "t": "2026-11-13T01:45:52+05:00",
      "k": "tests",
      "passed": 908,
      "failed": 0
    },
    {
      "t": "2026-11-13T01:47:20+05:00",
      "k": "finish",
      "result": "Весь макет на сайте: состояния клиентки, вход и мобильные экраны инструктора; таблица статистики убрана; 908 Django-тестов и 20 браузерных"
    }
  ],
  "reqList": [
    {
      "id": "R01",
      "text": "«из макета дизайна превратил это все на сайте»",
      "status": "done"
    },
    {
      "id": "R02",
      "text": "«Часть макета для клиента уже реализована в коде» — сверить готовые экраны клиентки с макетом",
      "status": "done"
    },
    {
      "id": "R03",
      "text": "«закончить полностью с клиентом»",
      "status": "done"
    },
    {
      "id": "R04",
      "text": "«для инструктора нет» — экраны инструктора по макету",
      "status": "done"
    },
    {
      "id": "R05",
      "text": "«а затем переходить к инструктору» — порядок: сначала клиентка",
      "status": "done"
    },
    {
      "id": "R06",
      "text": "доска «Вход» (LOGIN.dc.html)",
      "status": "done"
    },
    {
      "id": "R07",
      "text": "доска «Вход — ошибка» (LOGIN-error.dc.html)",
      "status": "done"
    },
    {
      "id": "R08",
      "text": "доска «AB · Главная — обычный день» (AB-home-day.dc.html)",
      "status": "done"
    },
    {
      "id": "R09",
      "text": "доска «AB · Домашки — до загрузки» (AB-hw-empty.dc.html)",
      "status": "done"
    },
    {
      "id": "R10",
      "text": "доска «AB · Домашки — видео длиннее 5 минут» (AB-hw-err-long.dc.html)",
      "status": "done"
    },
    {
      "id": "R11",
      "text": "доска «AB · Домашки — нет интернета» (AB-hw-err-net.dc.html)",
      "status": "done"
    },
    {
      "id": "R12",
      "text": "доска «AB · Запись — «Недоступно»» (AB-book-unavail.dc.html)",
      "status": "done"
    },
    {
      "id": "R13",
      "text": "доска «AB · Запись — день без окон» (AB-book-empty.dc.html)",
      "status": "done"
    },
    {
      "id": "R14",
      "text": "доска «AB · Прогресс — выбрать период» (AB-period.dc.html)",
      "status": "done"
    },
    {
      "id": "R15",
      "text": "доска «AB · Вся неделя» (AB-week.dc.html)",
      "status": "done"
    },
    {
      "id": "R16",
      "text": "доска «AB · Все записи» (AB-mybookings.dc.html)",
      "status": "done"
    },
    {
      "id": "R17",
      "text": "доска «AB · Своё время напоминания» (AB-time.dc.html)",
      "status": "done"
    },
    {
      "id": "R18",
      "text": "доска «AB · Сменить пароль» (AB-password.dc.html)",
      "status": "done"
    },
    {
      "id": "R19",
      "text": "доска «AB · Выйти из аккаунта» (AB-logout.dc.html)",
      "status": "done"
    },
    {
      "id": "R20",
      "text": "доска «AB · Главная — тест» (AB-home-test.dc.html)",
      "status": "done"
    },
    {
      "id": "R21",
      "text": "доска «AB · Запись» (AB-book.dc.html)",
      "status": "done"
    },
    {
      "id": "R22",
      "text": "доска «AB · Подтверждение записи» (AB-confirm.dc.html)",
      "status": "done"
    },
    {
      "id": "R23",
      "text": "доска «AB · Домашки» (AB-homework.dc.html)",
      "status": "done"
    },
    {
      "id": "R24",
      "text": "доска «AB · Прогресс» (AB-progress.dc.html)",
      "status": "done"
    },
    {
      "id": "R25",
      "text": "доска «AB · Уведомления» (AB-notifications.dc.html)",
      "status": "done"
    },
    {
      "id": "R26",
      "text": "доска «AB · Настройки» (AB-settings.dc.html)",
      "status": "done"
    },
    {
      "id": "R27",
      "text": "доска «И1 · Сегодня» (C1-today.dc.html)",
      "status": "done"
    },
    {
      "id": "R28",
      "text": "доска «И1 · Отметка и действия — группа 13:00» (C1-sheet.dc.html)",
      "status": "done"
    },
    {
      "id": "R29",
      "text": "доска «И1 · «Другой день…» — перенос» (C1-move.dc.html)",
      "status": "done"
    },
    {
      "id": "R30",
      "text": "доска «И1 · «+ Записать» на свободное окно» (C1-assign.dc.html)",
      "status": "done"
    },
    {
      "id": "R31",
      "text": "доска «И1 · Все записи (кнопка «Все записи»)» (W-all.dc.html)",
      "status": "done"
    },
    {
      "id": "R32",
      "text": "доска «И1 · «Напомнить» — подтверждение» (C1-remind.dc.html)",
      "status": "done"
    },
    {
      "id": "R33",
      "text": "доска «И1 · День без окон (выбран вторник)» (C1-empty-day.dc.html)",
      "status": "done"
    },
    {
      "id": "R34",
      "text": "доска «Клиенты · 3 — плитки» (K3-grid.dc.html)",
      "status": "done"
    },
    {
      "id": "R35",
      "text": "доска «Клиенты · карточка клиента» (K-profile.dc.html)",
      "status": "done"
    },
    {
      "id": "R36",
      "text": "доска «Клиенты · изменить данные (⋯)» (K-edit.dc.html)",
      "status": "done"
    },
    {
      "id": "R37",
      "text": "доска «Клиенты · добавить клиента» (K-add.dc.html)",
      "status": "done"
    },
    {
      "id": "R38",
      "text": "доска «Клиенты · клиент добавлен — WhatsApp» (K-added.dc.html)",
      "status": "done"
    },
    {
      "id": "R39",
      "text": "доска «Клиенты · «Записать» из карточки» (K-book.dc.html)",
      "status": "done"
    },
    {
      "id": "R40",
      "text": "доска «Домашки · 1 — очередь списком» (D2-queue.dc.html)",
      "status": "done"
    },
    {
      "id": "R41",
      "text": "доска «Домашки · «Проверять подряд»» (D-run.dc.html)",
      "status": "done"
    },
    {
      "id": "R42",
      "text": "доска «Домашки · одно видео (нажали на Тимура)» (D-single.dc.html)",
      "status": "done"
    },
    {
      "id": "R43",
      "text": "доска «Домашки · вкладка «Проверенные»» (D2-checked.dc.html)",
      "status": "done"
    },
    {
      "id": "R44",
      "text": "доска «Инструктор · Уведомления» (CN-notifications.dc.html)",
      "status": "done"
    },
    {
      "id": "R45",
      "text": "доска «Инструктор · Настройки (весь экран с прокруткой)» (CS-settings.dc.html)",
      "status": "done"
    },
    {
      "id": "R46",
      "text": "доска «Инструктор · Изменить профиль» (CS-profile-edit.dc.html)",
      "status": "done"
    },
    {
      "id": "R47",
      "text": "доска «Инструктор · Сменить пароль» (CS-password.dc.html)",
      "status": "done"
    },
    {
      "id": "R48",
      "text": "доска «Инструктор · Выйти из аккаунта» (CS-logout.dc.html)",
      "status": "done"
    },
    {
      "id": "R49",
      "text": "доска «Создать запись · 1 — один экран» (S1-form.dc.html)",
      "status": "done"
    },
    {
      "id": "R50",
      "text": "доска «Создать запись · 1 — «+ Добавить окно»» (S1-custom.dc.html)",
      "status": "done"
    },
    {
      "id": "R51",
      "text": "доска «Создать запись · готово» (S-done.dc.html)",
      "status": "done"
    },
    {
      "id": "R52",
      "text": "доска «Создать запись · 1 — «⋯» изменить окно (часики открыты)» (S1-edit.dc.html)",
      "status": "done"
    },
    {
      "id": "R53i",
      "text": "(подразумевается) то, что уже работает (запись, ДЗ, уведомления, тесты), не ломается",
      "status": "done"
    },
    {
      "id": "R54i",
      "text": "(подразумевается) инструктор в основном за компьютером (ТЗ), а макет инструктора — только телефон",
      "status": "done"
    },
    {
      "id": "G01",
      "text": "«статистики по клиентам убираем» — таблица статистики инструктора уходит с сайта",
      "status": "done"
    },
    {
      "id": "G02",
      "text": "«Все остальное оставляем» — функции инструктора, которых нет в макете («Мои действия», «Не пришёл», сброс пароля клиента), остаются в новом стиле",
      "status": "done"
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
      "at": "2026-11-13T01:23:06+05:00",
      "problems": 0
    },
    "G4": {
      "ok": false,
      "at": "2026-11-13T01:40:53+05:00",
      "checked": 56,
      "matched": 54
    }
  },
  "result": "Весь макет на сайте: состояния клиентки, вход и мобильные экраны инструктора; таблица статистики убрана; 908 Django-тестов и 20 браузерных",
  "report": [
    "Прошедшие дни у инструктора «только для просмотра» лишь на экране: вручную отправленный запрос отменить/вернуть запись прошлой недели сервер примет",
    "Старые шаблоны окон с нецелым числом часов (например 09:30–12:00) после переноса подписаны прежним интервалом, а окна идут до 11:30; пустой шаблон (конец раньше начала) открывает форму без окон",
    "«Создать окна на <день>» с дня дальше двух недель открывает форму без выбранного дня",
    "Пароль клиента, заданный инструктором, проверяется по старому правилу (от 6 символов, цифра не нужна), а не 8 символов + цифра",
    "Новый пароль клиента хранится в сессии открытым текстом, пока инструктор не увидит экран с ним",
    "В ленте инструктора строка о домашке пишет «Видео, 3:12.» без дня — в старых уведомлениях дня нет",
    "Любая ошибка сервера при загрузке видео показывается клиентке как «Нет интернета»",
    "Докачка видео после обрыва на настоящем Google Диске не проверена — нет ключей",
    "«Выбрать период» в Прогрессе даёт только последние 12 месяцев, а не всю историю с регистрации",
    "Если на выбранный день окон нет, «ближайший свободный» ищется только вперёд",
    "В «Клиентах» нажатие чипа сортировки после поиска сбрасывает введённый текст",
    "Циферблат в «Создать запись» продублирован отдельно от клиентского"
  ]
}
