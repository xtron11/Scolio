"""Таск 06: проверка ДЗ по доскам D2-queue / D-single / D-run / D2-checked."""
import json
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import pytest
from django.urls import reverse

from core import timeutil
from homework import services
from homework.models import Homework
from notifications.models import Notification

TZ = ZoneInfo("Asia/Almaty")
MON = date(2026, 11, 9)
HX = {"HTTP_HX_REQUEST": "true"}


@pytest.fixture(autouse=True)
def clock(monkeypatch, settings):
    settings.DEBUG = True
    monkeypatch.setattr(timeutil, "now_local", lambda: timeutil.local_dt(MON, time(15, 0)))


def hw(client, d, uploaded, duration=192, **extra):
    return Homework.objects.create(client=client, date=d, drive_file_id=f"homework/x/{d}.mp4", storage="local",
                                   duration_sec=duration, uploaded_at=uploaded, **extra)


def checked(client, d, note, at):
    return hw(client, d, at, status=Homework.Status.CHECKED, coach_note=note, checked_at=at)


@pytest.fixture
def coach(client, coach_user):
    client.force_login(coach_user)
    return client


@pytest.fixture
def three(make_client):
    a = make_client(phone="+77010000001", first_name="Тимур", last_name="Нургалиев")
    b = make_client(phone="+77010000002", first_name="Ольга", last_name="Петрова")
    c = make_client(phone="+77010000003", first_name="Асель", last_name="Бекова")
    h_new = hw(a, MON, datetime(2026, 11, 9, 14, 48, tzinfo=TZ))
    h_mid = hw(b, MON, datetime(2026, 11, 9, 14, 20, tzinfo=TZ), duration=284)
    h_old = hw(c, date(2026, 11, 8), datetime(2026, 11, 8, 22, 15, tzinfo=TZ), duration=178)
    return h_new, h_mid, h_old


def test_checked_list_newest_first_filtered_and_paged(make_client):
    a = make_client(phone="+77010000001")
    b = make_client(phone="+77010000002", first_name="Ольга", last_name="Петрова")
    h1 = checked(a, date(2026, 11, 5), "раз", datetime(2026, 11, 6, 10, 0, tzinfo=TZ))
    h2 = checked(b, date(2026, 11, 6), "два", datetime(2026, 11, 7, 10, 0, tzinfo=TZ))
    h3 = checked(a, date(2026, 11, 7), "три", datetime(2026, 11, 8, 10, 0, tzinfo=TZ))
    hw(a, MON, datetime(2026, 11, 9, 9, 0, tzinfo=TZ))  # не проверено — не в списке
    assert list(services.checked_list()) == [h3, h2, h1]
    assert list(services.checked_list(client=a)) == [h3, h1]
    assert list(services.checked_list(limit=1, offset=1)) == [h2]


def test_previous_note_is_latest_earlier_checked_with_note(make_client):
    a = make_client(phone="+77010000001")
    b = make_client(phone="+77010000002", first_name="Ольга", last_name="Петрова")
    first = checked(a, date(2026, 11, 3), "давняя", datetime(2026, 11, 4, 9, 0, tzinfo=TZ))
    want = checked(a, date(2026, 11, 6), "[0:35] Следи за дыханием", datetime(2026, 11, 7, 9, 0, tzinfo=TZ))
    checked(a, date(2026, 11, 7), "", datetime(2026, 11, 8, 9, 0, tzinfo=TZ))  # без заметки — не считается
    checked(b, date(2026, 11, 8), "чужая", datetime(2026, 11, 8, 9, 0, tzinfo=TZ))
    cur = hw(a, MON, datetime(2026, 11, 9, 14, 0, tzinfo=TZ))
    assert services.previous_note(cur) == want
    assert services.previous_note(want) == first
    assert services.previous_note(first) is None


def test_update_note_changes_checked_note_without_notifying(make_client):
    a = make_client(phone="+77010000001")
    h = checked(a, date(2026, 11, 6), "старая", datetime(2026, 11, 7, 9, 0, tzinfo=TZ))
    services.update_note(h.pk, "  новая  ")
    h.refresh_from_db()
    assert h.coach_note == "новая" and h.status == Homework.Status.CHECKED
    assert h.checked_at == datetime(2026, 11, 7, 9, 0, tzinfo=TZ)
    assert not Notification.objects.exists()


def test_queue_page_tabs_and_rows_newest_first(coach, three):
    html = coach.get(reverse("coach_review")).content.decode()
    assert "Домашки" in html and "Ждут · 3" in html and "Проверенные" in html
    assert "Проверять подряд" in html and "run=1" in html
    assert html.index("Тимур Нургалиев") < html.index("Ольга Петрова") < html.index("Асель Бекова")
    for text in ("3:12", "4:44", "2:58", "за сегодня · 12 мин назад", "за сегодня · 40 мин назад",
                 "за воскресенье · вчера"):
        assert text in html
    assert f"?hw={three[0].pk}" in html


def test_queue_empty(coach, three):
    for h in three:
        services.check_homework(h.pk, "")
    html = coach.get(reverse("coach_review")).content.decode()
    assert "Очередь пуста" in html and "Проверять подряд" not in html


def test_single_page_shows_previous_note_and_card_link(coach, three):
    a = three[0].client
    checked(a, date(2026, 11, 6), "[0:35] Следи за дыханием на подъёме", datetime(2026, 11, 7, 9, 0, tzinfo=TZ))
    html = coach.get(reverse("coach_review") + f"?hw={three[0].pk}").content.decode()
    assert "Тимур Нургалиев" in html and "ДЗ за сегодня · прислал 12 мин назад" in html
    assert reverse("coach_client_card", args=[a.pk]) in html and "Карточка" in html
    assert "Ваша прошлая заметка, 7 ноября:" in html and "Следи за дыханием на подъёме" in html
    assert "Заметка для Тимура" in html
    assert reverse("homework_video", args=[three[0].pk]) in html
    assert "+ Отметка" in html and "Всё правильно, молодец!" in html and "Проверено" in html
    assert "Тимур получит заметку, вы вернётесь к списку" in html


def test_old_link_to_checked_video_opens_it_with_note(coach, three):
    h = three[1]
    services.check_homework(h.pk, "Хорошо")
    html = coach.get(reverse("coach_review") + f"?hw={h.pk}").content.decode()
    assert reverse("homework_video", args=[h.pk]) in html and ">Хорошо</textarea>" in html


def test_check_single_goes_back_to_list(coach, three):
    r = coach.post(reverse("coach_review_check"), {"hw": three[0].pk, "note": "Отлично"})
    assert r.status_code == 302 and r.url == reverse("coach_review")
    three[0].refresh_from_db()
    assert three[0].status == Homework.Status.CHECKED and three[0].coach_note == "Отлично"


def test_recheck_edits_note_and_logs(coach, three, coach_user):
    h = three[0]
    services.check_homework(h.pk, "Старая")
    coach.post(reverse("coach_review_check"), {"hw": h.pk, "note": "Поправлено"})
    h.refresh_from_db()
    assert h.coach_note == "Поправлено"
    assert Notification.objects.filter(user=coach_user, text="поправили заметку к ДЗ клиента Тимур Нургалиев").exists()


def test_run_first_video_counter_next_and_skip(coach, three):
    html = coach.get(reverse("coach_review") + "?run=1").content.decode()
    assert "Видео 1 из 3" in html and "Пропустить" in html
    assert "ДЗ за сегодня · серия" in html and "Следующее: Ольга Петрова, 4:44" in html
    assert "Проверено, дальше" in html and "Заметка" in html
    assert f"skip={three[0].pk}" in html  # «Пропустить» кладёт текущее в адрес


def test_run_skip_keeps_pending_and_shows_next(coach, three):
    html = coach.get(reverse("coach_review") + f"?run=1&skip={three[0].pk}").content.decode()
    assert "Видео 2 из 3" in html and "Ольга Петрова" in html
    assert reverse("homework_video", args=[three[1].pk]) in html


def test_run_last_video_and_finish(coach, three):
    url = reverse("coach_review") + f"?run=1&skip={three[0].pk},{three[1].pk}&done=0"
    html = coach.get(url).content.decode()
    assert "Это последнее видео в очереди" in html and "Проверено, завершить" in html
    assert "Асель Бекова" in html


def test_run_check_redirects_with_progress_and_final_summary(coach, three):
    r = coach.post(reverse("coach_review_check"), {"hw": three[1].pk, "note": "", "run": "1",
                                                   "skip": str(three[0].pk), "done": "0"})
    assert r.status_code == 302
    assert r.url == reverse("coach_review") + f"?run=1&skip={three[0].pk}&done=1"
    coach.post(reverse("coach_review_check"), {"hw": three[2].pk, "note": "", "run": "1",
                                               "skip": str(three[0].pk), "done": "1"})
    html = coach.get(reverse("coach_review") + f"?run=1&skip={three[0].pk}&done=2").content.decode()
    assert "Очередь пуста" in html
    assert "Проверено 2, пропущено 1 — они остались в очереди. Клиенты получили ваши заметки." in html
    assert "К домашкам" in html and "Показать сначала" in html


def test_checked_tab_rows_filter_and_load_more(coach, make_client, monkeypatch):
    monkeypatch.setattr("homework.views.CHECKED_PAGE", 2)
    a = make_client(phone="+77010000001", first_name="Тимур", last_name="Нургалиев")
    b = make_client(phone="+77010000002", first_name="Ольга", last_name="Петрова")
    checked(a, date(2026, 11, 5), "[2:05] Медленнее на повороте", datetime(2026, 11, 7, 9, 0, tzinfo=TZ))
    checked(b, date(2026, 11, 8), "Всё правильно, молодец!", datetime(2026, 11, 9, 9, 0, tzinfo=TZ))
    checked(a, date(2026, 11, 8), "", datetime(2026, 11, 8, 9, 0, tzinfo=TZ))
    html = coach.get(reverse("coach_review") + "?tab=checked").content.decode()
    assert "Ольга Петрова" in html and "«Всё правильно, молодец!»" in html and "сегодня" in html
    assert "Тимур Нургалиев" in html and "вчера" in html
    assert "offset=2" in html  # есть ещё одна — кнопка догрузки
    more = coach.get(reverse("coach_review") + "?tab=checked&offset=2", **HX).content.decode()
    assert "«[2:05] Медленнее на повороте»" in more and "7 нояб" in more and "<html" not in more
    only = coach.get(reverse("coach_review") + f"?tab=checked&client={b.pk}").content.decode()
    assert "Ольга Петрова" in only and only.count("Тимур Нургалиев") == 0


def test_check_via_htmx_redirects_with_toast(coach, three):
    r = coach.post(reverse("coach_review_check"), {"hw": three[0].pk, "note": "Отлично"}, **HX)
    assert r.status_code == 200 and r["HX-Redirect"] == reverse("coach_review")
    assert json.loads(r["HX-Trigger"]) == {"toast": "Проверено — клиент получит уведомление"}


def test_queue_page_counts_after_check(coach, three):
    coach.post(reverse("coach_review_check"), {"hw": three[0].pk, "note": ""})
    html = coach.get(reverse("coach_review")).content.decode()
    assert "Ждут · 2" in html and 'aria-label="Проверка ДЗ, 2 видео" aria-current="page"' in html


def test_client_cannot_open_review(client, three):
    client.force_login(three[0].client)
    assert client.get(reverse("coach_review")).status_code in (302, 403, 404)


def test_single_page_sent_verb_by_gender(coach, three):
    """«прислал» / «прислала» — по роду клиента (verb), а «Заметка для» — в родительном падеже."""
    html = coach.get(reverse("coach_review") + f"?hw={three[1].pk}").content.decode()
    assert "ДЗ за сегодня · прислала 40 мин назад" in html and "прислал " not in html
    assert "Заметка для Ольги" in html
