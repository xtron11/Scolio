"""T09: сквозной маршрут инструктора на 390×844 — каждый экран открывается кликом, консоль без ошибок."""
import re
from datetime import date, time

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import expect  # noqa: E402

from tests.e2e.conftest import COACH_PASSWORD, COACH_PHONE  # noqa: E402

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]


def test_coach_walks_every_screen_from_login_to_settings(app, people):
    from homework.models import Homework
    from schedule import services
    from schedule.models import Slot

    me = people["me"]
    slot = Slot.objects.create(date=date(2026, 11, 9), start_time=time(12), end_time=time(13), kind="individual",
                               capacity=1)
    services.book(me, slot.pk)
    Homework.objects.create(client=me, date=date(2026, 11, 8), drive_file_id="x.mp4", duration_sec=60,
                            storage="local", status=Homework.Status.PENDING)
    from notifications.services import notify_coach
    from notifications.models import Notification
    notify_coach(Notification.Kind.CLIENT_BOOKED, me, "записалась на тренировку", "/coach/")

    page = app.login(COACH_PHONE, COACH_PASSWORD)
    page.wait_for_url("**/coach/")
    nav = page.locator(".ab-nav")

    page.locator(f'.ct-row__open[data-sheet-open="slot-{slot.pk}"]').click()
    expect(page.locator(f"#slot-{slot.pk}")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator(f"#slot-{slot.pk}")).to_be_hidden()

    page.get_by_role("link", name="Все записи").click()
    page.wait_for_url("**/coach/week/")

    app.go("/coach/")
    nav.locator('a[href="/coach/clients/"]').click()
    page.wait_for_url("**/coach/clients/")
    expect(page.locator("h1.kc-head__title")).to_have_text("Клиенты")
    page.locator('#client-tiles a[href*="/card/"]').first.click()
    page.wait_for_url("**/card/**")
    expect(page.get_by_text("Сапарова").first).to_be_visible()

    nav.locator('a[href="/coach/review/"]').click()
    page.wait_for_url("**/coach/review/")
    expect(page.get_by_text("Сапарова").first).to_be_visible()

    nav.locator('a[href="/coach/slots/"]').click()
    page.wait_for_url("**/coach/slots/")
    expect(page.locator("#slots-form")).to_be_visible()

    app.go("/coach/")  # на «Создать запись» меню скрыто
    nav.locator('a[href="/coach/notifications/"]').click()
    page.wait_for_url("**/coach/notifications/")
    expect(page.locator("#coach-notif")).to_contain_text("Айгерим")

    app.go("/coach/")
    page.locator('.ab-topbar a[href="/coach/settings/"]').click()
    page.wait_for_url("**/coach/settings/")
    expect(page.locator("h1.set-title")).to_have_text("Настройки")


def test_coach_route_add_edit_book_profile_password_logout_mine(app, people):
    """История 44: K-add → K-added, K-edit, шторка K-book, CS-profile-edit, CS-password (чек-лист),
    шторка выхода и «Мои действия» — кликами, на каждом экране видимый признак, консоль без ошибок."""
    from schedule.models import Slot

    Slot.objects.create(date=date(2026, 11, 11), start_time=time(14), end_time=time(15), kind="individual",
                        capacity=1)

    page = app.login(COACH_PHONE, COACH_PASSWORD)
    page.wait_for_url("**/coach/")
    nav = page.locator(".ab-nav")

    # K-add → K-added
    nav.locator('a[href="/coach/clients/"]').click()
    page.wait_for_url("**/coach/clients/")
    page.get_by_role("link", name="Добавить клиента").click()
    page.wait_for_url("**/coach/clients/new/")
    expect(page.locator("h1.ab-topbar__title")).to_have_text("Новый клиент")
    expect(page.locator("#client-password")).not_to_have_value("")
    page.fill('input[name="last_name"]', "Бекова")
    page.fill('input[name="first_name"]', "Асель")
    page.fill('input[name="phone"]', "+7 701 000 00 17")
    page.locator("label.kc-seg__item", has=page.locator('input[value="individual"]')).click()
    page.get_by_role("button", name="Создать клиента").click()
    page.wait_for_url("**/added/")
    expect(page.locator("h1.kc-added__title")).to_have_text("Асель добавлена")
    expect(page.get_by_role("button", name="Скопировать текст")).to_be_visible()
    expect(page.locator("#access-text")).to_contain_text("Пароль:")

    # карточка → K-edit
    page.get_by_role("link", name="Открыть карточку Асель").click()
    page.wait_for_url("**/card/")
    expect(page.locator("h1.kc-who__name")).to_have_text("Асель Бекова")
    page.get_by_role("link", name="Изменить данные клиента").click()
    page.wait_for_url(re.compile(r"/coach/clients/\d+/$"))
    expect(page.locator("h1.ab-topbar__title")).to_have_text("Данные клиента")
    expect(page.locator('input[name="first_name"]')).to_have_value("Асель")
    page.get_by_role("link", name="Назад к карточке клиента").click()
    page.wait_for_url("**/card/")

    # шторка K-book: день → время → «Записать на …»
    page.locator(".kc-action--main", has_text="Записать").click()
    sheet = page.locator("#book-sheet")
    expect(sheet).to_be_visible()
    expect(page.locator("#book-title")).to_have_text("Записать Асель")
    sheet.locator(".ct-day:not([disabled])").first.click()
    expect(sheet.locator('.ct-time[aria-checked="true"]')).to_be_visible()
    cta = sheet.locator("button.ct-cta")
    expect(cta).to_contain_text("Записать на ср 11, 14:00")
    cta.click()
    page.wait_for_url("**/card/")
    expect(page.locator("#book-sheet")).to_be_hidden()

    # CS-profile-edit
    app.go("/coach/")
    page.locator('.ab-topbar a[href="/coach/settings/"]').click()
    page.wait_for_url("**/coach/settings/")
    page.locator(".set-profile__edit").click()
    page.wait_for_url("**/settings/profile/edit/")
    expect(page.locator("h1.ab-topbar__title")).to_have_text("Профиль")
    expect(page.locator('#profile-form input[name="first_name"]')).to_have_value("Алия")
    page.get_by_role("link", name="Назад в настройки").click()
    page.wait_for_url("**/coach/settings/")

    # CS-password: чек-лист правил оживает при вводе
    page.get_by_role("link", name="Сменить пароль").click()
    page.wait_for_url("**/password/")
    expect(page.locator("h1.ab-topbar__title")).to_have_text("Сменить пароль")
    length = page.locator('[data-pwd-rule="length"]')
    digit = page.locator('[data-pwd-rule="digit"]')
    page.fill("#pwd-new", "abc")
    expect(length).to_have_attribute("data-ok", "false")
    expect(digit).to_have_attribute("data-ok", "false")
    page.fill("#pwd-new", "abcdefg1")
    expect(length).to_have_attribute("data-ok", "true")
    expect(digit).to_have_attribute("data-ok", "true")
    page.get_by_role("link", name="Назад в настройки").click()
    page.wait_for_url("**/coach/settings/")

    # шторка выхода
    page.get_by_role("button", name="Выйти из аккаунта").click()
    expect(page.locator("#logout-sheet")).to_be_visible()
    expect(page.locator("#logout-sheet-title")).to_have_text("Выйти из аккаунта?")
    page.keyboard.press("Escape")
    expect(page.locator("#logout-sheet")).to_be_hidden()

    # «Мои действия»
    nav.locator('a[href="/coach/notifications/"]').click()
    page.wait_for_url("**/coach/notifications/")
    page.get_by_role("link", name="Мои действия").click()
    page.wait_for_url("**/coach/notifications/?f=mine")
    expect(page.locator("h1.cn-head__title")).to_have_text("Мои действия")
    expect(page.locator("#coach-notif")).to_contain_text("добавили клиента Асель Бекова")
    expect(page.locator("#coach-notif")).to_contain_text("записали клиента Асель Бекова")
