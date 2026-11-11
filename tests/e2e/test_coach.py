"""C05 (R15.2, R17i): вход инструктора открывает его главную; его страницы открываются без ошибок консоли."""
from datetime import date, time

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import expect  # noqa: E402

from tests.e2e.conftest import COACH_PASSWORD, COACH_PHONE  # noqa: E402

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]


def test_coach_login_opens_coach_home_and_pages(app, people):
    from schedule import services
    from schedule.models import Slot

    slot = Slot.objects.create(date=date(2026, 11, 9), start_time=time(12), end_time=time(13), kind="individual",
                               capacity=1)
    services.book(people["me"], slot.pk)

    page = app.login(COACH_PHONE, COACH_PASSWORD)
    page.wait_for_url("**/coach/")
    assert app.path() == "/coach/"
    expect(page.locator("body")).not_to_have_class("shell-client")
    expect(page.get_by_text("Сапарова").first).to_be_visible()

    for path in ["/coach/slots/", "/coach/review/", "/coach/clients/", "/coach/notifications/",
                 "/coach/settings/", f"/coach/clients/{people['me'].pk}/"]:
        app.go(path)
        assert app.path() == path

    app.go("/home/")  # клиентская страница уводит инструктора на его главную
    assert app.path() == "/coach/"
