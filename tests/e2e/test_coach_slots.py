"""T07: «Создать запись» в браузере — шторка окна с циферблатом, правка и удаление окна, шаблон, «Готово»."""
import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import expect  # noqa: E402

from tests.e2e.conftest import COACH_PASSWORD, COACH_PHONE  # noqa: E402

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]


def test_create_slots_with_dial_template_and_done(app, people):
    from schedule.models import Slot, TimeTemplate

    page = app.login(COACH_PHONE, COACH_PASSWORD)
    page.wait_for_url("**/coach/")
    page = app.go("/coach/slots/?day=2026-11-11")
    bar = page.locator(".sf-bar")
    expect(bar).to_contain_text("4 окна")
    expect(bar).to_contain_text("на 1 день")

    # «+ Добавить окно»: начало 17:30 (час → минуты), сразу конец 18:30, группа
    page.get_by_role("button", name="+ Добавить окно").click()
    sheet = page.locator("#win-sheet")
    expect(sheet).to_be_visible()
    expect(sheet.locator("#win-title")).to_have_text("Добавить окно")
    expect(sheet.locator('[data-win-value="from"]')).to_have_text("16:00")
    sheet.get_by_role("button", name="Начало 16:00, выбрать время").click()
    expect(sheet.locator("[data-win-hint]")).to_have_text("Начало: выберите час")
    sheet.locator('.sf-mark[aria-label="17 часов"]').click()
    expect(sheet.locator("[data-win-hint]")).to_have_text("Начало: выберите минуты")
    sheet.locator('.sf-mark[aria-label="30 минут"]').click()
    expect(sheet.locator("[data-win-hint]")).to_have_text("Конец: выберите час")
    expect(sheet.locator('[data-win-value="to"]')).to_have_text("18:00")
    sheet.locator('.sf-mark[aria-label="18 часов"]').click()
    sheet.locator('.sf-mark[aria-label="45 минут"]').click()
    expect(sheet.locator("[data-win-picker]")).to_be_hidden()
    sheet.get_by_role("radio", name="Группа до 2").click()
    sheet.get_by_role("button", name="Добавить").click()
    expect(sheet).to_be_hidden()
    expect(page.locator(".sf-row", has_text="17:30–18:45")).to_contain_text("Группа до 2")
    expect(bar).to_contain_text("5 окон")

    # «⋯» → «Изменить окно» → «Удалить окно»; «×» у строки
    page.get_by_role("button", name="Изменить окно 17:30").click()
    expect(sheet.locator("#win-title")).to_have_text("Изменить окно")
    sheet.get_by_role("button", name="Удалить окно").click()
    expect(page.locator(".sf-row", has_text="17:30")).to_have_count(0)
    page.get_by_role("button", name="Удалить окно 15:00").click()
    expect(bar).to_contain_text("3 окна")

    page.get_by_role("button", name="Сохранить как шаблон").click()
    expect(page.get_by_role("button", name="✓ В «Время»")).to_be_visible()
    expect(page.locator(".sf-tpl", has_text="12:00–15:00 · своё")).to_be_visible()
    assert TimeTemplate.objects.get().own

    page.get_by_role("button", name="Создать").click()
    page.wait_for_url("**/coach/slots/done/**")
    expect(page.get_by_role("heading", name="Создано 3 окна")).to_be_visible()
    expect(page.get_by_text("Среда 11 ноября")).to_be_visible()
    expect(page.get_by_text("Клиенты получили уведомление")).to_be_visible()
    assert Slot.objects.count() == 3
    page.get_by_role("link", name="Посмотреть все записи").click()
    page.wait_for_url("**/coach/week/**")
