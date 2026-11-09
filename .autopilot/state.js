window.STATE =
{
  "version": 2,
  "slug": "scolio-v2",
  "dir": "2026-11-09-scolio-v2--wip",
  "title": "Scolio — доработки: время напоминаний, перезаливка ДЗ, расписание по дням, гибкие окна, уведомления инструктора",
  "mode": "semi",
  "depth": "normal",
  "tier": "T2",
  "briefFile": "2026-11-09-brief.md",
  "memoryFile": "AGENTS.md",
  "memoryOwner": "autopilot",
  "skillDir": "C:/Users/xtron/.claude/skills/autopilot",
  "baseCommit": null,
  "startedAt": "2026-11-09T18:34:07+05:00",
  "updatedAt": "2026-11-09T18:53:26+05:00",
  "finishedAt": null,
  "stages": [
    {
      "id": "preflight",
      "status": "done",
      "startedAt": "2026-11-09T18:34:07+05:00",
      "finishedAt": "2026-11-09T18:36:39+05:00"
    },
    {
      "id": "manifest",
      "status": "done",
      "startedAt": "2026-11-09T18:36:39+05:00",
      "finishedAt": "2026-11-09T18:37:49+05:00"
    },
    {
      "id": "briefing",
      "status": "done",
      "startedAt": "2026-11-09T18:37:49+05:00",
      "finishedAt": "2026-11-09T18:43:55+05:00"
    },
    {
      "id": "spec",
      "status": "done",
      "startedAt": "2026-11-09T18:43:55+05:00",
      "finishedAt": "2026-11-09T18:53:13+05:00"
    },
    {
      "id": "plan",
      "status": "active",
      "startedAt": "2026-11-09T18:53:13+05:00"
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
    "total": 29,
    "done": 0,
    "inTicket": 29,
    "inSpec": 0,
    "placeholder": 0,
    "deferred": 0,
    "dropped": 0
  },
  "tickets": [
    {
      "id": "01",
      "title": "Фундамент: модели, уведомления инструктора, новое меню",
      "requirements": [
        "R16",
        "R18",
        "R19",
        "R22",
        "R23i"
      ],
      "blockedBy": [],
      "wave": 1,
      "zone": [
        "accounts/models.py",
        "accounts/migrations/",
        "schedule/models.py",
        "schedule/migrations/",
        "notifications/",
        "core/grammar.py",
        "core/context_processors.py",
        "templates/coach/base.html",
        "templates/notifications/",
        "templates/accounts/coach_settings.html",
        "static/css/app.css",
        "tests/test_v01_*.py",
        "tests/test_shells.py",
        "tests/test_notify.py"
      ],
      "review": "да — фундамент",
      "model": "сильная",
      "status": "pending",
      "retries": 0,
      "repairs": 0
    },
    {
      "id": "02",
      "title": "Расписание по дням, автоприход и удобное создание окон",
      "requirements": [
        "R09",
        "R10",
        "R11",
        "R12",
        "R13",
        "R14",
        "R15",
        "R17",
        "R26i",
        "G01",
        "G03"
      ],
      "blockedBy": [
        "01"
      ],
      "wave": 2,
      "zone": [
        "schedule/",
        "templates/schedule/",
        "templates/coach/today.html",
        "static/js/today.js",
        "static/js/slots.js",
        "stats/services.py",
        "static/css/app.css",
        "tests/test_v02_*.py",
        "tests/test_coach_today.py",
        "tests/test_booking_rules.py",
        "tests/test_booking_pages.py"
      ],
      "review": "нет",
      "model": "сильная",
      "status": "pending",
      "retries": 0,
      "repairs": 0
    },
    {
      "id": "03",
      "title": "Своё время напоминания, карточка инструктора, замена и удаление ДЗ",
      "requirements": [
        "R01",
        "R02",
        "R03",
        "R04",
        "R05",
        "R06",
        "R07",
        "R08",
        "R25i",
        "G02"
      ],
      "blockedBy": [
        "01",
        "02"
      ],
      "wave": 3,
      "zone": [
        "accounts/views.py",
        "accounts/services.py",
        "templates/accounts/settings.html",
        "templates/accounts/partials/",
        "static/js/clock.js",
        "static/js/accounts.js",
        "homework/services.py",
        "homework/views.py",
        "homework/urls.py",
        "templates/homework/",
        "static/js/homework.js",
        "bot/reminders.py",
        "_hw_time",
        "static/css/app.css",
        "tests/test_v03_*.py",
        "tests/test_client_settings.py",
        "tests/test_hw_*.py",
        "tests/test_reminders.py"
      ],
      "review": "да — удаление данных (видео клиента)",
      "model": "сильная",
      "status": "pending",
      "retries": 0,
      "repairs": 0
    },
    {
      "id": "04",
      "title": "Настройки инструктора, утренняя сводка, остальные её действия в ленте",
      "requirements": [
        "R17",
        "R20",
        "R21",
        "R24i"
      ],
      "blockedBy": [
        "01",
        "03"
      ],
      "wave": 4,
      "zone": [
        "accounts/",
        "templates/accounts/coach_settings.html",
        "templates/accounts/partials/",
        "bot/",
        "homework/views.py",
        "log_action",
        "stats/views.py",
        "log_action",
        "templates/client/…",
        "static/css/app.css",
        "tests/test_v04_*.py",
        "tests/test_telegram.py",
        "tests/test_reminders.py",
        "tests/test_client_accounts.py"
      ],
      "review": "да — пароли и смена логина",
      "model": "сильная",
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
    "found": 5,
    "fixed": 5,
    "deferred": 0,
    "items": []
  },
  "concerns": [],
  "blind": null,
  "beats": [
    "2026-11-09T18:34:07+05:00",
    "2026-11-09T18:36:39+05:00",
    "2026-11-09T18:37:48+05:00",
    "2026-11-09T18:37:49+05:00",
    "2026-11-09T18:37:50+05:00",
    "2026-11-09T18:43:54+05:00",
    "2026-11-09T18:43:55+05:00",
    "2026-11-09T18:53:12+05:00",
    "2026-11-09T18:53:13+05:00",
    "2026-11-09T18:53:14+05:00",
    "2026-11-09T18:53:26+05:00"
  ],
  "rev": 15,
  "waiting": null,
  "waits": [
    {
      "kind": "briefing",
      "from": "2026-11-09T18:37:50+05:00",
      "to": "2026-11-09T18:43:54+05:00"
    }
  ],
  "log": [
    {
      "t": "2026-11-09T18:34:07+05:00",
      "k": "init"
    },
    {
      "t": "2026-11-09T18:36:39+05:00",
      "k": "stage",
      "id": "manifest",
      "act": "start"
    },
    {
      "t": "2026-11-09T18:37:49+05:00",
      "k": "stage",
      "id": "briefing",
      "act": "start"
    },
    {
      "t": "2026-11-09T18:37:50+05:00",
      "k": "ask",
      "kind": "briefing",
      "note": "три вопроса — удаление видео с Диска, отметка «не пришёл», что взять из старых багов"
    },
    {
      "t": "2026-11-09T18:43:54+05:00",
      "k": "answered",
      "kind": "briefing"
    },
    {
      "t": "2026-11-09T18:43:55+05:00",
      "k": "gate",
      "g": "G1",
      "ok": false,
      "open": 29,
      "total": 29
    },
    {
      "t": "2026-11-09T18:43:55+05:00",
      "k": "stage",
      "id": "spec",
      "act": "start"
    },
    {
      "t": "2026-11-09T18:53:12+05:00",
      "k": "gate",
      "g": "G2",
      "ok": true,
      "found": 5,
      "fixed": 5,
      "deferred": 0
    },
    {
      "t": "2026-11-09T18:53:13+05:00",
      "k": "stage",
      "id": "plan",
      "act": "start"
    },
    {
      "t": "2026-11-09T18:53:13+05:00",
      "k": "tier",
      "v": "T2"
    },
    {
      "t": "2026-11-09T18:53:14+05:00",
      "k": "tickets",
      "n": 4
    },
    {
      "t": "2026-11-09T18:53:14+05:00",
      "k": "gate",
      "g": "G3",
      "ok": false,
      "problems": 1
    },
    {
      "t": "2026-11-09T18:53:26+05:00",
      "k": "tickets",
      "n": 4
    },
    {
      "t": "2026-11-09T18:53:26+05:00",
      "k": "gate",
      "g": "G3",
      "ok": true,
      "problems": 0
    }
  ],
  "reqList": [
    {
      "id": "R01",
      "text": "«добавить клиенту во вкладке настройки где напоминать о ДЗ, был выбор о выборе своего времени»",
      "status": "in-ticket"
    },
    {
      "id": "R02",
      "text": "«Можно сделать в дизайне как на фото. Чтобы были часики и на них можно было выбрать время»",
      "status": "in-ticket"
    },
    {
      "id": "R03",
      "text": "«нельзя чтобы было больше 3 выборов времени»",
      "status": "in-ticket"
    },
    {
      "id": "R04",
      "text": "«изначально стоит 19:00 20:00 21:00 если он добавляет свое время то одно убирается и становится к примеру 17:00 20:00 21:00»",
      "status": "in-ticket"
    },
    {
      "id": "R05",
      "text": "«во вкладке настройки где Инструктор убрать кнопку позвонить»",
      "status": "in-ticket"
    },
    {
      "id": "R06",
      "text": "«текст снизу \"Если нужно изменить данные\" тоже убрать»",
      "status": "in-ticket"
    },
    {
      "id": "R07",
      "text": "«во вкладке домашки ... если стоит На проверке можно было бы изменить видео (то есть загрузить новое)»",
      "status": "in-ticket"
    },
    {
      "id": "R08",
      "text": "«либо же удалить. Если вдруг случайно выбрали не то видео»",
      "status": "in-ticket"
    },
    {
      "id": "R09",
      "text": "«У инструктора во вкладке сегодня убрать текст Автоматическое напоминание уйдет в 20:00»",
      "status": "in-ticket"
    },
    {
      "id": "R10",
      "text": "«где +9 справа путь будет кнопка показать всех»",
      "status": "in-ticket"
    },
    {
      "id": "R11",
      "text": "«расписание не только на сегодня но и все последующие созданные записи. То есть она может выбрать день который она ранее создала и там будет расписание кто во сколько приходит»",
      "status": "in-ticket"
    },
    {
      "id": "R12",
      "text": "«если к примеру запись стоит на 12:00 а уже 12:01 автоматически ставиться Пришел»",
      "status": "in-ticket"
    },
    {
      "id": "R13",
      "text": "«хочется сделать не только диапозон час с 12 до 16 а какое то время 90 минут. или вообще час 45 минут»",
      "status": "in-ticket"
    },
    {
      "id": "R14",
      "text": "«выбирает шаблон с 12 до 16, справа в колонках можно будет не только убрать но и изменить время»",
      "status": "in-ticket"
    },
    {
      "id": "R15",
      "text": "«если вдруг кто то записался ... кнопка убрать не пропадает, но появляется окно вы уверены что хотите удалить запись? так как на это время записаны ...»",
      "status": "in-ticket"
    },
    {
      "id": "R16",
      "text": "«нужн проработать уведомления для инструктора»",
      "status": "in-ticket"
    },
    {
      "id": "R17",
      "text": "«В уведомлениях должны отображаться все её изменения которые она делала»",
      "status": "in-ticket"
    },
    {
      "id": "R18",
      "text": "«а также те кто записался»",
      "status": "in-ticket"
    },
    {
      "id": "R19",
      "text": "«и загрузил дз»",
      "status": "in-ticket"
    },
    {
      "id": "R20",
      "text": "«В настройках пусть будет тоже самое что и у клиента»",
      "status": "in-ticket"
    },
    {
      "id": "R21",
      "text": "«но инструктор сама может все там изменить»",
      "status": "in-ticket"
    },
    {
      "id": "R22",
      "text": "«изменил макет сайта, посмотри файл Scoilio - макеты сайта» — экраны по design/mockups/v2/ (меню инструктора: Расписание, Создать запись, Проверка ДЗ, Клиенты и статистика, Уведомления, Настройки)",
      "status": "in-ticket"
    },
    {
      "id": "R23i",
      "text": "(из макета) телефонная версия экранов инструктора с нижней панелью (макеты 12–17)",
      "status": "in-ticket"
    },
    {
      "id": "R24i",
      "text": "(из макета 11) утренняя сводка инструктору в 08:00 / 09:00 / 10:00 / Выкл. и переключатели «Клиент записался / отменил / загрузил ДЗ»",
      "status": "in-ticket"
    },
    {
      "id": "R25i",
      "text": "(подразумевается R08) что становится с удалённым видео на Google Диске",
      "status": "in-ticket"
    },
    {
      "id": "R26i",
      "text": "(подразумевается R12) клиент на самом деле не пришёл — как инструктору это исправить",
      "status": "in-ticket"
    },
    {
      "id": "G01",
      "text": "«исправляй все баги» — создание/правка окон предупреждает о пересечении по времени (12:00–13:00 и 12:45–13:30)",
      "status": "in-ticket"
    },
    {
      "id": "G02",
      "text": "«исправляй все баги» — переключатель уведомлений не инвертирует значение (в двух вкладках не встаёт наоборот)",
      "status": "in-ticket"
    },
    {
      "id": "G03",
      "text": "«исправляй все баги» — инструктор не может записать/перенести клиента на сегодняшнее окно, время которого уже прошло",
      "status": "in-ticket"
    }
  ],
  "gates": {
    "G1": {
      "ok": false,
      "at": "2026-11-09T18:43:55+05:00",
      "open": 29,
      "total": 29
    },
    "G2": {
      "ok": true,
      "at": "2026-11-09T18:53:12+05:00",
      "found": 5,
      "fixed": 5,
      "deferred": 0
    },
    "G3": {
      "ok": true,
      "at": "2026-11-09T18:53:26+05:00",
      "problems": 0
    }
  },
  "result": null
}
