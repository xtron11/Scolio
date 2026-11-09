"""F1: ремонт ветки по код-ревью — прошедшее время в новых окнах, шаблон без пересечений с созданными окнами,
повторное удаление ДЗ, кнопки Telegram вне формы переключателя."""
from datetime import date, time
from html.parser import HTMLParser

import pytest
from django.urls import reverse

from accounts.models import ClientProfile, LessonType
from accounts.services import coach_settings
from core import timeutil
from schedule import services
from schedule.models import Slot, TimeTemplate
from schedule.services import BookingError, Window

MON = date(2026, 11, 9)   # «сегодня»
THU = date(2026, 11, 12)
FRI = date(2026, 11, 13)
IND = LessonType.INDIVIDUAL
PAST_WINDOW = "Это время уже прошло"


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    state = {"now": timeutil.local_dt(MON, time(10, 0))}
    monkeypatch.setattr(timeutil, "now_local", lambda: state["now"])

    def set_now(t, d=MON):
        state["now"] = timeutil.local_dt(d, t)
    return set_now


def slot(d, start, end):
    return Slot.objects.create(date=d, start_time=start, end_time=end, kind=IND, capacity=1)


@pytest.fixture
def coach(client, coach_user):
    client.force_login(coach_user)
    return client


def form(**data):
    base = {"sent": "1", "days": [THU.isoformat()], "tpl": "custom", "start": "12:00", "end": "16:00",
            "duration": "60", "kind": "individual", "notify": "on"}
    base.update(data)
    return base


def preview(coach, **data):
    return coach.get(reverse("coach_slots_preview"), form(**data)).content.decode()


def create_disabled(html):
    return "disabled" in html.split("data-create")[1].split(">")[0]


# ---------- прошедшее время сегодня ----------

def test_window_conflicts_today_started_or_now_is_past(db):
    windows = [Window(time(9), time(10), IND), Window(time(10), time(11), IND), Window(time(10, 5), time(11, 5), IND)]
    conflicts = services.window_conflicts(MON, [windows[0]])
    assert conflicts == {0: PAST_WINDOW}
    assert services.window_conflicts(MON, [windows[1]]) == {0: PAST_WINDOW}
    assert services.window_conflicts(MON, [windows[2]]) == {}
    assert services.window_conflicts(THU, [Window(time(9), time(10), IND)]) == {}


def test_create_windows_refuses_past_time_today(db):
    with pytest.raises(BookingError) as exc:
        services.create_windows([MON], [Window(time(9, 30), time(10, 30), IND)], notify_clients=False)
    assert PAST_WINDOW in exc.value.message
    assert not Slot.objects.exists()


def test_past_window_today_highlighted_and_refused(coach):
    html = preview(coach, days=[MON.isoformat()], windows="1", win_start=["09:00"], win_end=["10:00"],
                   win_kind=["individual"])
    assert PAST_WINDOW in html and create_disabled(html)
    coach.post(reverse("coach_create_slots"), form(days=[MON.isoformat()], windows="1", win_start=["09:00"],
                                                   win_end=["10:00"], win_kind=["individual"]))
    assert not Slot.objects.exists()


# ---------- шаблон не предлагает окон поверх созданных ----------

def test_template_skips_windows_overlapping_existing(coach, coach_user):
    slot(THU, time(13), time(14))
    tpl = TimeTemplate.objects.create(coach=coach_user, start_time=time(12), end_time=time(16))
    html = preview(coach, tpl=str(tpl.pk))
    assert "Пересекается" not in html and not create_disabled(html)
    assert "Будет создано 3 окна: Чт 12" in html
    coach.post(reverse("coach_create_slots"), form(tpl=str(tpl.pk)))
    assert list(Slot.objects.filter(date=THU).order_by("start_time").values_list("start_time", flat=True)) == [
        time(12), time(13), time(14), time(15)]


def test_template_several_days_skips_overlap_in_any_day(coach):
    slot(FRI, time(14, 30), time(15, 30))
    html = preview(coach, days=[THU.isoformat(), FRI.isoformat()])
    assert "Пересекается" not in html and "Будет создано 4 окна" in html
    coach.post(reverse("coach_create_slots"), form(days=[THU.isoformat(), FRI.isoformat()]))
    for d in (THU, FRI):
        starts = set(Slot.objects.filter(date=d).values_list("start_time", flat=True))
        assert {time(12), time(13)} <= starts and time(14) not in starts and time(15) not in starts


def test_edited_window_made_overlapping_still_highlighted(coach):
    slot(THU, time(13), time(14))
    html = preview(coach, windows="1", win_start=["12:00", "13:30"], win_end=["13:00", "14:30"],
                   win_kind=["individual", "individual"])
    assert "Пересекается с 13:00–14:00" in html and create_disabled(html)


# ---------- кнопки Telegram не в форме переключателя ----------

class FormTree(HTMLParser):
    """Для каждой кнопки — стек action'ов окружающих <form>; отмечает вложенные формы."""

    def __init__(self):
        super().__init__()
        self.stack, self.nested, self.buttons, self._button = [], False, [], None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "form":
            self.nested = self.nested or bool(self.stack)
            self.stack.append(attrs.get("action", ""))
        elif tag == "button":
            self._button = {"forms": list(self.stack), "formaction": attrs.get("formaction"), "text": ""}

    def handle_data(self, data):
        if self._button is not None:
            self._button["text"] += data

    def handle_endtag(self, tag):
        if tag == "form" and self.stack:
            self.stack.pop()
        elif tag == "button" and self._button is not None:
            self.buttons.append(self._button)
            self._button = None


def telegram_buttons(html, label):
    tree = FormTree()
    tree.feed(html)
    assert not tree.nested
    found = [b for b in tree.buttons if label in b["text"]]
    assert found, label
    return found


@pytest.fixture
def bot(settings):
    settings.TELEGRAM_BOT_TOKEN = "test-token"
    settings.TELEGRAM_BOT_USERNAME = "scolio_test_bot"


@pytest.mark.parametrize("linked", [False, True])
def test_client_telegram_buttons_outside_toggle_form(client, client_user, bot, linked):
    if linked:
        ClientProfile.objects.filter(user=client_user).update(telegram_chat_id=555)
    client.force_login(client_user)
    label, url = ("Отключить Telegram", "telegram_unlink") if linked else ("Подключить Telegram", "telegram_link")
    for page in ("client_settings", "client_notifications"):
        html = client.get(reverse(page)).content.decode()
        if label not in html:
            continue
        for b in telegram_buttons(html, label):
            assert b["forms"] == [reverse(url)] and not b["formaction"]


@pytest.mark.parametrize("linked", [False, True])
def test_coach_telegram_buttons_outside_toggle_form(coach, coach_user, bot, linked):
    if linked:
        cs = coach_settings(coach_user)
        cs.telegram_chat_id = 1
        cs.save()
    label, url = ("Отключить Telegram", "telegram_unlink") if linked else ("Подключить Telegram", "telegram_link")
    html = coach.get(reverse("coach_settings_page")).content.decode()
    for b in telegram_buttons(html, label):
        assert b["forms"] == [reverse(url)] and not b["formaction"]


def test_toggle_still_saves_and_returns_row(client, client_user, bot):
    client.force_login(client_user)
    resp = client.post(reverse("client_notify_settings"), {"field": "notify_telegram"}, HTTP_HX_REQUEST="true")
    html = resp.content.decode()
    assert resp.status_code == 200 and "Подключить Telegram" in html
    assert ClientProfile.objects.get(user=client_user).notify_telegram is False
    for b in telegram_buttons(html, "Подключить Telegram"):
        assert b["forms"] == [reverse("telegram_link")]
