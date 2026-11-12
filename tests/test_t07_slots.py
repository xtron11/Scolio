"""T07: «Создать запись» одним экраном (S1-form), шаблоны-наборы окон, «Готово» (S-done)."""
import json
from datetime import date, time

import pytest
from django.urls import reverse

from accounts.models import LessonType
from core import timeutil
from notifications.models import Notification
from schedule import services
from schedule.models import Slot, TimeTemplate
from schedule.services import BookingError, Window

MON = date(2026, 11, 9)
WED = date(2026, 11, 11)
THU = date(2026, 11, 12)
IND, GRP = LessonType.INDIVIDUAL, LessonType.GROUP
HX = {"HTTP_HX_REQUEST": "true"}


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    state = {"now": timeutil.local_dt(MON, time(10, 0))}
    monkeypatch.setattr(timeutil, "now_local", lambda: state["now"])


@pytest.fixture
def coach(client, coach_user):
    client.force_login(coach_user)
    return client


def toast(response):
    return json.loads(response["HX-Trigger"])["toast"]


# ---------- сервисы шаблонов ----------

def test_save_template_stores_window_set_with_kinds(coach_user):
    t = services.save_template(coach_user, [Window(time(13), time(14), GRP), Window(time(12), time(13), IND)])
    t.refresh_from_db()
    assert t.windows == [{"start": "12:00", "end": "13:00", "kind": "individual"},
                         {"start": "13:00", "end": "14:00", "kind": "group"}]
    assert t.own and str(t) == "12:00–14:00" and t.label == "12:00–14:00 · своё"
    assert services.template_windows(t) == [Window(time(12), time(13), IND), Window(time(13), time(14), GRP)]


def test_save_template_same_set_is_not_duplicated(coach_user):
    a = services.save_template(coach_user, [Window(time(12), time(13), IND)])
    b = services.save_template(coach_user, [Window(time(12), time(13), IND)])
    c = services.save_template(coach_user, [Window(time(12), time(13), GRP)])
    assert a.pk == b.pk != c.pk and TimeTemplate.objects.count() == 2


def test_save_template_refuses_empty_and_bad_windows(coach_user):
    with pytest.raises(BookingError) as empty:
        services.save_template(coach_user, [])
    assert empty.value.message == "Добавьте хотя бы одно окно"
    with pytest.raises(BookingError) as bad:
        services.save_template(coach_user, [Window(time(14), time(13), IND)])
    assert bad.value.message == services.END_BEFORE_START
    assert not TimeTemplate.objects.exists()


def test_interval_template_gets_hour_windows(coach_user):
    """Шаблон, созданный интервалом (seed_demo), сразу набор по 60 мин, не «своё»."""
    t = TimeTemplate.objects.create(coach=coach_user, start_time=time(10), end_time=time(12))
    assert services.template_windows(t) == [Window(time(10), time(11), IND), Window(time(11), time(12), IND)]
    assert t.label == "10:00–12:00"


# ---------- экран «Создать запись» (S1-form) ----------

def form(days=(WED, THU), wins=(("12:00", "13:00", IND),), notify=True, **extra):
    data = {"sent": "1", "windows": "1", "days": [d.isoformat() for d in days],
            "win_start": [w[0] for w in wins], "win_end": [w[1] for w in wins], "win_kind": [w[2] for w in wins]}
    if notify:
        data["notify"] = "on"
    data.update(extra)
    return data


def preview(coach, **kw):
    return coach.get(reverse("coach_slots_preview"), form(**kw)).content.decode()


def create_disabled(html):
    return "disabled" in html.split("data-create")[1].split(">")[0]


def test_form_page_without_days(coach, coach_user):
    TimeTemplate.objects.create(coach=coach_user, start_time=time(12), end_time=time(16))
    services.save_template(coach_user, [Window(time(10), time(11), IND), Window(time(11), time(12), IND)])
    html = coach.get(reverse("coach_create_slots")).content.decode()
    for text in ["Создать запись", "Дни", "выберите дни", "Время", "Окна на каждый день", "+ Добавить окно",
                 "✓ В «Время»", "Сообщить клиентам о новых окнах", "Выберите дни",
                 "12:00–16:00", "10:00–12:00 · своё", "10:00–11:00", "11:00–12:00", "Индивид."]:
        assert text in html, text
    assert html.count('name="days"') == 14
    assert "45 мин" not in html and "1,5 часа" not in html and "Длительность" not in html
    assert create_disabled(html)


def test_day_param_preselects_day(coach):
    html = coach.get(reverse("coach_create_slots"), {"day": WED.isoformat()}).content.decode()
    assert f'value="{WED.isoformat()}" checked' in html
    assert "выбрано 1" in html and "4 окна" in html and "на 1 день" in html
    assert not create_disabled(html)


def test_summary_counts_windows_and_days(coach):
    html = preview(coach, wins=[("12:00", "13:00", IND), ("13:00", "14:00", GRP), ("14:00", "15:00", IND),
                                ("15:00", "16:00", IND)])
    assert "8 окон" in html and "на 2 дня" in html and "выбрано 2" in html
    assert "Группа до 2" in html and 'aria-label="Изменить окно 13:00"' in html
    assert 'aria-label="Удалить окно 15:00"' in html


def test_windows_are_listed_by_start(coach):
    html = preview(coach, wins=[("15:00", "16:00", IND), ("09:00", "10:00", IND)])
    assert html.index("09:00–10:00") < html.index("15:00–16:00")


def test_conflicts_shown_at_window_and_create_refused(coach):
    Slot.objects.create(date=THU, start_time=time(12), end_time=time(13), kind=IND, capacity=1)
    html = preview(coach, days=[THU], wins=[("12:30", "13:30", IND), ("14:00", "15:00", IND)])
    assert "Пересекается с 12:00–13:00" in html and create_disabled(html)
    coach.post(reverse("coach_create_slots"), form(days=[THU], wins=[("12:30", "13:30", IND)]))
    assert Slot.objects.count() == 1


def test_past_time_today_shown_at_window(coach):
    html = preview(coach, days=[MON], wins=[("09:00", "10:00", IND)])
    assert services.PAST_WINDOW in html and create_disabled(html)


def test_conflict_on_one_of_days_names_the_day(coach):
    Slot.objects.create(date=THU, start_time=time(12), end_time=time(13), kind=IND, capacity=1)
    html = preview(coach, days=[WED, THU], wins=[("12:00", "13:00", IND)])
    assert "Пересекается с 12:00–13:00 · чт, 12 ноября" in html


def test_picking_template_loads_its_windows(coach, coach_user):
    a = TimeTemplate.objects.create(coach=coach_user, start_time=time(12), end_time=time(14))
    b = services.save_template(coach_user, [Window(time(10), time(11), GRP)])
    html = preview(coach, wins=[("12:00", "13:00", IND), ("13:00", "14:00", IND)], tpl=str(b.pk), loaded=str(a.pk))
    assert "10:00–11:00" in html and "12:00–13:00" not in html and "Группа до 2" in html
    # тот же шаблон отмечен, пока окна совпадают с ним; правка снимает отметку и не сбрасывает окна
    edited = preview(coach, wins=[("10:00", "11:30", GRP)], tpl=str(b.pk), loaded=str(b.pk))
    assert "10:00–11:30" in edited and f'value="{b.pk}" checked' not in edited


def test_saved_template_button_state(coach, coach_user):
    html = preview(coach, wins=[("12:00", "13:00", IND)])
    assert "Сохранить как шаблон" in html and "✓ В «Время»" not in html
    services.save_template(coach_user, [Window(time(12), time(13), IND)])
    assert "✓ В «Время»" in preview(coach, wins=[("12:00", "13:00", IND)])


def test_save_as_template_from_form(coach, coach_user):
    r = coach.post(reverse("coach_template_create"), form(wins=[("12:00", "13:00", IND), ("13:00", "14:00", GRP)]),
                   **HX)
    t = TimeTemplate.objects.get(coach=coach_user)
    assert t.own and services.template_windows(t)[1] == Window(time(13), time(14), GRP)
    html = r.content.decode()
    assert toast(r) == "Шаблон сохранён" and "✓ В «Время»" in html and "12:00–14:00 · своё" in html
    assert f'value="{t.pk}" checked' in html
    assert Notification.objects.filter(user=coach_user, kind="coach_action").latest("pk").text == \
        "сохранили шаблон 12:00–14:00"


def test_delete_template_from_form(coach, coach_user):
    t = services.save_template(coach_user, [Window(time(12), time(13), IND)])
    html = preview(coach, wins=[("12:00", "13:00", IND)])
    assert reverse("coach_template_delete", args=[t.pk]) in html
    r = coach.post(reverse("coach_template_delete", args=[t.pk]), form(wins=[("12:00", "13:00", IND)]), **HX)
    assert toast(r) == "Шаблон удалён" and not TimeTemplate.objects.exists()
    assert "12:00–13:00" in r.content.decode()  # окна формы остаются


# ---------- создание и «Готово» (S-done) ----------

def test_create_redirects_to_done(coach, coach_user, make_client):
    me = make_client()
    r = coach.post(reverse("coach_create_slots"), form(wins=[("12:00", "13:00", IND), ("13:00", "14:00", GRP),
                                                             ("14:00", "16:00", IND)]))
    assert r.status_code == 302 and r["Location"].startswith(reverse("coach_slots_done"))
    assert Slot.objects.count() == 6 and Notification.objects.filter(user=me, kind="slots_opened").exists()
    html = coach.get(r["Location"]).content.decode()
    assert "Создано 6 окон" in html and "Среда 11 и четверг 12 ноября" in html and "12:00–16:00" in html
    assert "Клиенты получили уведомление" in html
    assert reverse("coach_week") in html and "Посмотреть все записи" in html and "Создать ещё" in html
    assert Notification.objects.filter(user=coach_user, kind="coach_action").latest("pk").text == \
        "создали 6 окон на 11, 12 ноября (12:00–16:00) и отправили уведомление клиентам"


def test_done_without_notify_or_audience_has_no_notice(coach, make_client):
    make_client()
    r = coach.post(reverse("coach_create_slots"), form(days=[WED], notify=False))
    html = coach.get(r["Location"]).content.decode()
    assert "Создано 1 окно" in html and "Среда 11 ноября" in html and "получили уведомление" not in html
    # уведомление включено, но окна группы, а клиентка индивидуальная — слать некому, плашки нет
    r = coach.post(reverse("coach_create_slots"), form(days=[THU], wins=[("12:00", "13:00", GRP)]))
    assert "получили уведомление" not in coach.get(r["Location"]).content.decode()


def test_done_with_three_days_and_months(coach):
    html = coach.get(reverse("coach_slots_done"), {"n": "3", "days": "2026-11-30,2026-12-01,2026-12-02",
                                                   "span": "12:00–13:00"}).content.decode()
    assert "Создано 3 окна" in html and "Понедельник 30 ноября, вторник 1 и среда 2 декабря" in html


def test_done_with_bad_query_goes_back_to_form(coach):
    r = coach.get(reverse("coach_slots_done"), {"n": "x"})
    assert r.status_code == 302 and r["Location"] == reverse("coach_create_slots")


def test_create_with_nothing_goes_back_to_form(coach):
    r = coach.post(reverse("coach_create_slots"), form(days=[]))
    assert r.status_code == 302 and r["Location"] == reverse("coach_create_slots") and not Slot.objects.exists()
