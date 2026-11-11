# F1 — Ремонт ветки по код-ревью

**Требования:** R02, R04, R05, R06
**Зависит от:** —
**Зона:** `schedule/services.py` · `schedule/views.py` · `templates/schedule/partials/week_board.html` · `static/css/app.css` · `tests/`
**Волна:** 6
**Ревью:** да — ремонт ветки
**Модель:** сильная

## Что должно заработать

Три замечания ревью всей ветки, которые дешевле закрыть сейчас.

## Из брифа, дословно

> «изменил дизайн сайта для клиента. Макет дизайна лежит в Scolio — варианты структуры.html»

## Критерии приёмки

- [ ] Craft · schedule/views.py:68, :86, :105 — срок отмены «23:59 накануне» сейчас собирается вручную в трёх подписях (`d - timedelta(days=1)` + литерал «23:59»: плашка выбора, шторка записи, карточка записи). Нужно: все три подписи берут дату и время из одной функции `schedule.services` (`cancel_deadline` или её вариант по дате), в schedule/views.py не остаётся `timedelta(days=1)` для срока отмены
- [ ] Craft/Spec · static/css/app.css — осиротевшие правила `.notice*` (~200–220), `.status--plain` (231), `.auth__card .logo__name` (403) удалены; `tests/test_css.py` зелёный; `.icon-btn--sm` не трогать
- [ ] R02 · templates/schedule/partials/week_board.html:15 — первый билет экрана «Вся неделя» получает `ticket--dark`, как на Главной (home.html:37), по макету `design/mockups/v3/01-week.html`
- [ ] `pytest -q` и `pytest -m e2e -q` зелёные
