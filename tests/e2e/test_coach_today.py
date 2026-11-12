"""T04: «Сегодня» инструктора в браузере — перенос на другой день, «+ Записать», «Напомнить», «Все записи»."""
from datetime import date, time

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import expect  # noqa: E402

from tests.e2e.conftest import COACH_PASSWORD, COACH_PHONE  # noqa: E402

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]

MON, TUE, WED = date(2026, 11, 9), date(2026, 11, 10), date(2026, 11, 11)


def make_slot(d, start, kind="individual"):
    from schedule.models import Slot

    return Slot.objects.create(date=d, start_time=start, end_time=time(start.hour + 1), kind=kind,
                               capacity=2 if kind == "group" else 1)


def test_move_to_other_day_from_sheet(app, people):
    from schedule import services
    from schedule.models import Booking

    mine = services.book(people["me"], make_slot(MON, time(15)).pk)
    make_slot(TUE, time(10), "group")
    wed = make_slot(WED, time(13))
    page = app.login(COACH_PHONE, COACH_PASSWORD)
    page.wait_for_url("**/coach/")
    page.locator(f'.ct-row__open[data-sheet-open="slot-{mine.slot_id}"]').click()
    page.locator(f'[data-toggle="menu-{mine.pk}"]').click()
    page.get_by_role("button", name="Другой день…").click()
    expect(page.locator("#move-sheet")).to_be_visible()
    expect(page.locator("#move-title")).to_have_text("Перенести Айгерим")
    cta = page.get_by_role("button", name="Перенести на ср 11, 13:00")
    expect(cta).to_be_visible()
    expect(page.locator('#move-body [role="radio"]:disabled')).to_have_count(1)  # вторник: окно только группы
    cta.click()
    expect(page.locator("#toast")).to_have_text("Готово — клиент получит уведомление")
    assert Booking.objects.get(pk=mine.pk).slot_id == wed.pk
    expect(page.locator("#move-sheet")).to_be_hidden()


def test_assign_client_from_free_slot(app, people):
    from schedule.models import Booking

    target = make_slot(MON, time(14))
    page = app.login(COACH_PHONE, COACH_PASSWORD)
    page.wait_for_url("**/coach/")
    page.get_by_role("button", name="+ Записать").first.click()
    expect(page.locator("#assign-sheet")).to_be_visible()
    expect(page.locator("#assign-title")).to_have_text("Записать на 14:00")
    page.get_by_placeholder("Найти клиента").fill("сапар")
    expect(page.locator("#assign-form")).to_be_visible()
    expect(page.get_by_role("button", name="Записать Айгерим на 14:00")).to_be_visible()
    page.get_by_placeholder("Найти клиента").fill("нет такого")
    expect(page.get_by_text("Никого не нашли")).to_be_visible()
    page.get_by_placeholder("Найти клиента").fill("")
    page.get_by_role("button", name="Записать Айгерим на 14:00").click()
    expect(page.locator("#toast")).to_have_text("Готово — клиент получит уведомление")
    assert Booking.objects.filter(client=people["me"], slot=target, status="active").exists()


def test_remind_sheet_confirm_then_done(app, people):
    from notifications.models import Notification

    page = app.login(COACH_PHONE, COACH_PASSWORD)
    page.wait_for_url("**/coach/")
    page.get_by_role("button", name="Напомнить", exact=True).click()
    expect(page.locator("#remind-sheet")).to_be_visible()
    expect(page.get_by_text("Айгерим, напоминаю: пришлите видео домашки за сегодня до 23:59.")).to_be_visible()
    page.get_by_role("button", name="Отправить 1 клиенту").click()
    expect(page.get_by_role("heading", name="Напоминание отправлено")).to_be_visible()
    expect(page.get_by_text("Когда клиент загрузит видео")).to_be_visible()
    assert Notification.objects.filter(user=people["me"], kind="hw_reminder").count() == 1
    page.get_by_role("button", name="Готово").click()
    expect(page.locator("#remind-sheet")).to_be_hidden()
    expect(page.locator(".ct-remind__done")).to_have_text("Напоминание отправлено 1 клиенту")


def test_empty_day_offers_create_with_day_and_week_page(app, people):
    make_slot(WED, time(12))
    page = app.login(COACH_PHONE, COACH_PASSWORD)
    page.wait_for_url("**/coach/")
    page.get_by_role("tab", name="вторник, 10 ноября", exact=False).click()
    expect(page.get_by_text("На вторник окон нет")).to_be_visible()
    link = page.get_by_role("link", name="Создать окна на вторник")
    assert link.get_attribute("href").endswith("/coach/slots/?day=2026-11-10")
    page.get_by_role("link", name="Все записи").click()
    page.wait_for_url("**/coach/week/")
    expect(page.get_by_text("9 – 15 ноября · 0 записей")).to_be_visible()
    page.get_by_role("link", name="Следующая неделя").click()
    expect(page.get_by_text("16 – 22 ноября")).to_be_visible()
