window.STATE =
{
  "version": 2,
  "slug": "client-redesign",
  "dir": "2026-11-11-client-redesign--wip",
  "title": "Scolio — новый дизайн клиентской части и тесты работоспособности",
  "mode": "semi",
  "depth": "normal",
  "tier": "T2",
  "briefFile": "2026-11-11-brief.md",
  "memoryFile": "AGENTS.md",
  "memoryOwner": "autopilot",
  "skillDir": "C:/Users/xtron/.claude/skills/autopilot",
  "baseCommit": "d62fdc9",
  "startedAt": "2026-11-11T03:12:53+05:00",
  "updatedAt": "2026-11-11T11:45:02+05:00",
  "finishedAt": null,
  "stages": [
    {
      "id": "preflight",
      "status": "done",
      "startedAt": "2026-11-11T03:12:53+05:00",
      "finishedAt": "2026-11-11T03:13:18+05:00"
    },
    {
      "id": "manifest",
      "status": "done",
      "startedAt": "2026-11-11T03:13:18+05:00",
      "finishedAt": "2026-11-11T03:16:31+05:00"
    },
    {
      "id": "briefing",
      "status": "done",
      "startedAt": "2026-11-11T03:16:31+05:00",
      "finishedAt": "2026-11-11T10:30:04+05:00"
    },
    {
      "id": "spec",
      "status": "done",
      "startedAt": "2026-11-11T10:30:04+05:00",
      "finishedAt": "2026-11-11T10:41:14+05:00"
    },
    {
      "id": "plan",
      "status": "done",
      "startedAt": "2026-11-11T10:41:14+05:00",
      "finishedAt": "2026-11-11T10:42:19+05:00"
    },
    {
      "id": "build",
      "status": "done",
      "startedAt": "2026-11-11T10:42:19+05:00",
      "finishedAt": "2026-11-11T11:37:53+05:00"
    },
    {
      "id": "review",
      "status": "active",
      "startedAt": "2026-11-11T11:37:53+05:00"
    },
    {
      "id": "final",
      "status": "pending"
    }
  ],
  "requirements": {
    "total": 19,
    "done": 19,
    "inTicket": 0,
    "inSpec": 0,
    "placeholder": 0,
    "deferred": 0,
    "dropped": 0
  },
  "tickets": [
    {
      "id": "01",
      "title": "Новая оболочка клиентки, вход и общие помощники",
      "requirements": [
        "R01",
        "R01.1",
        "R01.2",
        "R03",
        "R03.1",
        "R18i",
        "R19i",
        "R17i"
      ],
      "blockedBy": [],
      "wave": 1,
      "zone": [
        "templates/base.html",
        "templates/client/base.html",
        "templates/components/",
        "templates/accounts/",
        "accounts/views.py",
        "accounts/urls.py",
        "accounts/decorators.py",
        "core/grammar.py",
        "schedule/dates.py",
        "homework/services.py",
        "homework/templatetags/",
        "stats/services.py",
        "static/css/app.css",
        "tests/"
      ],
      "review": "да — фундамент",
      "model": "сильная",
      "status": "done",
      "startedAt": "2026-11-11T10:42:33+05:00",
      "finishedAt": "2026-11-11T10:57:42+05:00",
      "retries": 0,
      "repairs": 1,
      "repairFindings": [
        "dative_name: женские имена на согласную без изменений"
      ],
      "tests": {
        "passed": 638,
        "failed": 0
      },
      "commit": "cc94924"
    },
    {
      "id": "02",
      "title": "Запись, Вся неделя, Мои записи и Главная целиком",
      "requirements": [
        "R02",
        "R03",
        "R03.2",
        "R03.3",
        "R03.4",
        "R04",
        "R04.1",
        "R04.2",
        "R05",
        "R06",
        "R07",
        "R07.1",
        "R07.2"
      ],
      "blockedBy": [
        "01"
      ],
      "wave": 2,
      "zone": [
        "schedule/",
        "templates/schedule/",
        "templates/accounts/home.html",
        "accounts/views.py",
        "static/js/booking.js",
        "static/css/app.css",
        "tests/"
      ],
      "review": "нет",
      "model": "обычная",
      "status": "done",
      "startedAt": "2026-11-11T10:54:13+05:00",
      "finishedAt": "2026-11-11T11:04:29+05:00",
      "retries": 0,
      "repairs": 0,
      "tests": {
        "passed": 679,
        "failed": 0
      },
      "commit": "a195e8c"
    },
    {
      "id": "03",
      "title": "Домашки, Прогресс и Уведомления",
      "requirements": [
        "R02",
        "R08",
        "R09",
        "R10",
        "R10.1",
        "R10.2"
      ],
      "blockedBy": [
        "02"
      ],
      "wave": 3,
      "zone": [
        "homework/",
        "templates/homework/",
        "static/js/homework.js",
        "stats/",
        "templates/stats/",
        "static/js/stats.js",
        "notifications/",
        "templates/notifications/",
        "bot/reminders.py",
        "schedule/services.py",
        "static/css/app.css",
        "tests/"
      ],
      "review": "нет",
      "model": "обычная",
      "status": "done",
      "startedAt": "2026-11-11T11:04:31+05:00",
      "finishedAt": "2026-11-11T11:15:22+05:00",
      "retries": 0,
      "repairs": 0,
      "tests": {
        "passed": 705,
        "failed": 0
      },
      "commit": "d072ae2"
    },
    {
      "id": "04",
      "title": "Настройки, смена пароля, выход и своё время напоминания",
      "requirements": [
        "R02",
        "R11",
        "R12",
        "R13",
        "R13.1",
        "R14"
      ],
      "blockedBy": [
        "03"
      ],
      "wave": 4,
      "zone": [
        "accounts/",
        "templates/accounts/",
        "templates/bot/",
        "static/js/clock.js",
        "static/js/accounts.js",
        "static/css/app.css",
        "tests/"
      ],
      "review": "да — пароли",
      "model": "сильная",
      "status": "done",
      "startedAt": "2026-11-11T11:15:23+05:00",
      "finishedAt": "2026-11-11T11:28:49+05:00",
      "retries": 0,
      "repairs": 0,
      "tests": {
        "passed": 724,
        "failed": 0
      },
      "commit": "b988590"
    },
    {
      "id": "05",
      "title": "Тесты работоспособности: Django-слой и браузер Playwright",
      "requirements": [
        "R15",
        "R15.1",
        "R15.2",
        "R16i",
        "R17i"
      ],
      "blockedBy": [
        "04"
      ],
      "wave": 5,
      "zone": [
        "tests/test_smoke_pages.py",
        "tests/test_flows.py",
        "tests/e2e/",
        "pytest.ini",
        "requirements-e2e.txt"
      ],
      "review": "нет",
      "model": "сильная",
      "status": "done",
      "startedAt": "2026-11-11T11:27:57+05:00",
      "finishedAt": "2026-11-11T11:37:52+05:00",
      "retries": 0,
      "repairs": 0,
      "tests": {
        "passed": 746,
        "failed": 0
      },
      "commit": "36a3540"
    },
    {
      "id": "F1",
      "title": "Ремонт ветки по код-ревью",
      "requirements": [
        "R02",
        "R04",
        "R05",
        "R06"
      ],
      "blockedBy": [],
      "wave": 6,
      "zone": [
        "schedule/services.py",
        "schedule/views.py",
        "templates/schedule/partials/week_board.html",
        "static/css/app.css",
        "tests/"
      ],
      "review": "да — ремонт ветки",
      "model": "сильная",
      "status": "in-progress",
      "retries": 0,
      "repairs": 0,
      "startedAt": "2026-11-11T11:45:02+05:00"
    }
  ],
  "tests": {
    "passed": 746,
    "failed": 0
  },
  "debt": {
    "placeholders": [],
    "assumptions": [],
    "emptyEnv": []
  },
  "additions": [],
  "coverage": {
    "found": 10,
    "fixed": 10,
    "deferred": 0,
    "items": []
  },
  "concerns": [
    "T01: карточка дня — состояния «ДЗ сдано»/«ДЗ нужно» сделаны без макета (решение по спеке)",
    "static/css/app.css:396 .auth__card .logo__name — осиротело после нового входа",
    "templates/client/base.html:9 — aria-current на «Закрыть настройки» (ссылка на /home/), закреплено test_c01_shell",
    "unread_badge.html:4 — «1 новых» без согласования числа",
    "unread_badge.html:4 — OOB всегда ставит aria-current",
    "T02: баннер ДЗ убран с «Записи» (нет в макете 07)",
    "T02: подпись плашки «60 мин · отменить нельзя» для сегодняшнего окна — без макета",
    "T02: стрелки недель — круглые кнопки у месяца, в макете их нет",
    "T02: на «Вся неделя» первый билет не тёмный, а в макете 01 тёмный",
    "T03: убраны с Домашек плитки серии и «ждут проверки», с Прогресса легенда календаря — нет в макете",
    "T03: «Отменить» загрузки не проверялась в браузере",
    "T03: на узком экране «Прочитать все» и «Очистить» переносятся под заголовок",
    "T04: переключатель Telegram в настройках клиентки виден только при подключённом боте",
    "T04: у строки «Написать инструктору» аватар инструктора — в макете его нет",
    "T04: убраны подсказки без макета («Можно держать до 3 вариантов…», «Аккаунт создан», «Имя и телефон меняет инструктор»)",
    "accounts/forms.py:152 — ошибки общих валидаторов Django повешены на поле повтора и прячутся JS при вводе",
    "accounts/views.py:241 — запасная подсказка без инструктора придумана, нет в макете",
    "accounts/views.py:250 — подбор текущего пароля не ограничен (как и вход — известный баг)"
  ],
  "blind": null,
  "beats": [
    "2026-11-11T03:12:53+05:00",
    "2026-11-11T03:13:18+05:00",
    "2026-11-11T03:16:23+05:00",
    "2026-11-11T03:16:31+05:00",
    "2026-11-11T03:16:44+05:00",
    "2026-11-11T10:30:04+05:00",
    "2026-11-11T10:40:07+05:00",
    "2026-11-11T10:41:14+05:00",
    "2026-11-11T10:42:05+05:00",
    "2026-11-11T10:42:06+05:00",
    "2026-11-11T10:42:15+05:00",
    "2026-11-11T10:42:19+05:00",
    "2026-11-11T10:42:33+05:00",
    "2026-11-11T10:53:51+05:00",
    "2026-11-11T10:53:52+05:00",
    "2026-11-11T10:54:13+05:00",
    "2026-11-11T10:56:29+05:00",
    "2026-11-11T10:57:42+05:00",
    "2026-11-11T11:04:29+05:00",
    "2026-11-11T11:04:30+05:00",
    "2026-11-11T11:04:31+05:00",
    "2026-11-11T11:15:22+05:00",
    "2026-11-11T11:15:23+05:00",
    "2026-11-11T11:27:55+05:00",
    "2026-11-11T11:27:56+05:00",
    "2026-11-11T11:27:57+05:00",
    "2026-11-11T11:28:49+05:00",
    "2026-11-11T11:28:50+05:00",
    "2026-11-11T11:37:52+05:00",
    "2026-11-11T11:37:53+05:00",
    "2026-11-11T11:45:01+05:00",
    "2026-11-11T11:45:02+05:00"
  ],
  "rev": 40,
  "waiting": null,
  "waits": [
    {
      "kind": "briefing",
      "from": "2026-11-11T03:16:44+05:00",
      "to": "2026-11-11T10:30:04+05:00"
    }
  ],
  "log": [
    {
      "t": "2026-11-11T03:12:53+05:00",
      "k": "init"
    },
    {
      "t": "2026-11-11T03:13:18+05:00",
      "k": "stage",
      "id": "manifest",
      "act": "start"
    },
    {
      "t": "2026-11-11T03:16:31+05:00",
      "k": "stage",
      "id": "briefing",
      "act": "start"
    },
    {
      "t": "2026-11-11T03:16:44+05:00",
      "k": "ask",
      "kind": "briefing",
      "note": "4 вопроса — вид тестов, страница входа, что взять с прошлой сборки, эталон"
    },
    {
      "t": "2026-11-11T10:30:04+05:00",
      "k": "answered",
      "kind": "briefing"
    },
    {
      "t": "2026-11-11T10:30:04+05:00",
      "k": "gate",
      "g": "G1",
      "ok": false,
      "open": 19,
      "total": 19
    },
    {
      "t": "2026-11-11T10:30:04+05:00",
      "k": "stage",
      "id": "spec",
      "act": "start"
    },
    {
      "t": "2026-11-11T10:40:07+05:00",
      "k": "gate",
      "g": "G2",
      "ok": true,
      "found": 10,
      "fixed": 10,
      "deferred": 0
    },
    {
      "t": "2026-11-11T10:41:14+05:00",
      "k": "stage",
      "id": "plan",
      "act": "start"
    },
    {
      "t": "2026-11-11T10:41:14+05:00",
      "k": "tier",
      "v": "T2"
    },
    {
      "t": "2026-11-11T10:42:05+05:00",
      "k": "tickets",
      "n": 5
    },
    {
      "t": "2026-11-11T10:42:06+05:00",
      "k": "gate",
      "g": "G3",
      "ok": true,
      "problems": 0
    },
    {
      "t": "2026-11-11T10:42:19+05:00",
      "k": "stage",
      "id": "build",
      "act": "start"
    },
    {
      "t": "2026-11-11T10:42:33+05:00",
      "k": "ticket",
      "ids": [
        "01"
      ],
      "act": "start"
    },
    {
      "t": "2026-11-11T10:53:51+05:00",
      "k": "ticket",
      "ids": [
        "01"
      ],
      "act": "done",
      "tests": {
        "passed": 638,
        "failed": 0
      }
    },
    {
      "t": "2026-11-11T10:53:52+05:00",
      "k": "add",
      "key": "concerns",
      "n": 1
    },
    {
      "t": "2026-11-11T10:54:13+05:00",
      "k": "ticket",
      "ids": [
        "01"
      ],
      "act": "review"
    },
    {
      "t": "2026-11-11T10:54:13+05:00",
      "k": "ticket",
      "ids": [
        "02"
      ],
      "act": "start"
    },
    {
      "t": "2026-11-11T10:56:29+05:00",
      "k": "ticket",
      "ids": [
        "01"
      ],
      "act": "repair",
      "note": "dative_name: женские имена на согласную без изменений"
    },
    {
      "t": "2026-11-11T10:56:29+05:00",
      "k": "add",
      "key": "concerns",
      "n": 4
    },
    {
      "t": "2026-11-11T10:57:42+05:00",
      "k": "ticket",
      "ids": [
        "01"
      ],
      "act": "done",
      "tests": {
        "passed": 638,
        "failed": 0
      }
    },
    {
      "t": "2026-11-11T11:04:29+05:00",
      "k": "ticket",
      "ids": [
        "02"
      ],
      "act": "done",
      "tests": {
        "passed": 679,
        "failed": 0
      }
    },
    {
      "t": "2026-11-11T11:04:30+05:00",
      "k": "add",
      "key": "concerns",
      "n": 4
    },
    {
      "t": "2026-11-11T11:04:31+05:00",
      "k": "ticket",
      "ids": [
        "03"
      ],
      "act": "start"
    },
    {
      "t": "2026-11-11T11:15:22+05:00",
      "k": "ticket",
      "ids": [
        "03"
      ],
      "act": "done",
      "tests": {
        "passed": 705,
        "failed": 0
      }
    },
    {
      "t": "2026-11-11T11:15:23+05:00",
      "k": "add",
      "key": "concerns",
      "n": 3
    },
    {
      "t": "2026-11-11T11:15:23+05:00",
      "k": "ticket",
      "ids": [
        "04"
      ],
      "act": "start"
    },
    {
      "t": "2026-11-11T11:27:55+05:00",
      "k": "ticket",
      "ids": [
        "04"
      ],
      "act": "done",
      "tests": {
        "passed": 724,
        "failed": 0
      }
    },
    {
      "t": "2026-11-11T11:27:56+05:00",
      "k": "add",
      "key": "concerns",
      "n": 3
    },
    {
      "t": "2026-11-11T11:27:56+05:00",
      "k": "ticket",
      "ids": [
        "04"
      ],
      "act": "review"
    },
    {
      "t": "2026-11-11T11:27:57+05:00",
      "k": "ticket",
      "ids": [
        "05"
      ],
      "act": "start"
    },
    {
      "t": "2026-11-11T11:28:49+05:00",
      "k": "ticket",
      "ids": [
        "04"
      ],
      "act": "done",
      "tests": {
        "passed": 724,
        "failed": 0
      }
    },
    {
      "t": "2026-11-11T11:28:50+05:00",
      "k": "add",
      "key": "concerns",
      "n": 3
    },
    {
      "t": "2026-11-11T11:37:52+05:00",
      "k": "ticket",
      "ids": [
        "05"
      ],
      "act": "done",
      "tests": {
        "passed": 746,
        "failed": 0
      }
    },
    {
      "t": "2026-11-11T11:37:53+05:00",
      "k": "stage",
      "id": "review",
      "act": "start"
    },
    {
      "t": "2026-11-11T11:45:01+05:00",
      "k": "tickets",
      "n": 6
    },
    {
      "t": "2026-11-11T11:45:01+05:00",
      "k": "add",
      "key": "report",
      "n": 7
    },
    {
      "t": "2026-11-11T11:45:02+05:00",
      "k": "ticket",
      "ids": [
        "F1"
      ],
      "act": "start"
    }
  ],
  "reqList": [
    {
      "id": "R01",
      "text": "«изменил дизайн сайта для клиента»",
      "status": "done"
    },
    {
      "id": "R02",
      "text": "«Макет дизайна лежит в Scolio — варианты структуры.html»",
      "status": "done"
    },
    {
      "id": "R03",
      "text": "макет: «AB · Главная — тест»",
      "status": "done"
    },
    {
      "id": "R04",
      "text": "макет: «AB · Запись»",
      "status": "done"
    },
    {
      "id": "R05",
      "text": "макет: «AB · Подтверждение записи»",
      "status": "done"
    },
    {
      "id": "R06",
      "text": "макет: «AB · Вся неделя»",
      "status": "done"
    },
    {
      "id": "R07",
      "text": "макет: «AB · Все записи»",
      "status": "done"
    },
    {
      "id": "R08",
      "text": "макет: «AB · Домашки»",
      "status": "done"
    },
    {
      "id": "R09",
      "text": "макет: «AB · Прогресс»",
      "status": "done"
    },
    {
      "id": "R10",
      "text": "макет: «AB · Уведомления»",
      "status": "done"
    },
    {
      "id": "R11",
      "text": "макет: «AB · Настройки»",
      "status": "done"
    },
    {
      "id": "R12",
      "text": "макет: «AB · Своё время напоминания»",
      "status": "done"
    },
    {
      "id": "R13",
      "text": "макет: «AB · Сменить пароль»",
      "status": "done"
    },
    {
      "id": "R14",
      "text": "макет: «AB · Выйти из аккаунта»",
      "status": "done"
    },
    {
      "id": "R15",
      "text": "«написал тесты для проверки работоспособности сайта»",
      "status": "done"
    },
    {
      "id": "R16i",
      "text": "(подразумевается) всё, что клиент мог делать до смены дизайна, работает и после",
      "status": "done"
    },
    {
      "id": "R17i",
      "text": "(подразумевается) «для клиента» — часть инструктора остаётся как есть",
      "status": "done"
    },
    {
      "id": "R18i",
      "text": "(подразумевается) макет телефонный (390 px) — клиентская часть должна нормально выглядеть и на компьютере",
      "status": "done"
    },
    {
      "id": "R19i",
      "text": "(подразумевается) страница входа — общая для клиента и инструктора, в макете её нет",
      "status": "done"
    }
  ],
  "gates": {
    "G1": {
      "ok": false,
      "at": "2026-11-11T10:30:04+05:00",
      "open": 19,
      "total": 19
    },
    "G2": {
      "ok": true,
      "at": "2026-11-11T10:40:07+05:00",
      "found": 10,
      "fixed": 10,
      "deferred": 0
    },
    "G3": {
      "ok": true,
      "at": "2026-11-11T10:42:06+05:00",
      "problems": 0
    }
  },
  "result": null,
  "report": [
    "Карточка серии собрана в двух местах (Главная и Прогресс) — при будущей правке они могут разойтись",
    "Если в базе нет инструктора, вместо имени показываются общие слова («Инструктор», «Отменено инструктором») — в обычной работе не видно",
    "Смена пароля: ошибки общих проверок Django показываются под полем повтора и прячутся при вводе в него",
    "Подбор текущего пароля на странице смены пароля не ограничен по попыткам — как и на входе (известный баг)",
    "Экранный диктор читает меню как «Уведомления, 1 новых» — число не согласовано",
    "На узком экране «Прочитать все» и «Очистить» переносятся под заголовок Уведомлений",
    "Билеты «Вся неделя» не переключаются стрелками клавиатуры, только Tab"
  ]
}
