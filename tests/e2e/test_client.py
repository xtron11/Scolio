"""C05 (R15.2, история 30): главные сценарии клиентки в настоящем браузере на ширине телефона."""
import base64
import re
from datetime import date, time

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import expect  # noqa: E402

from tests.e2e.conftest import CLIENT_PASSWORD, CLIENT_PHONE, COACH_PASSWORD, COACH_PHONE  # noqa: E402

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]

TUE = date(2026, 11, 10)


def make_slot(d, hour):
    from schedule.models import Slot
    return Slot.objects.create(date=d, start_time=time(hour), end_time=time(hour + 1), kind="individual",
                               capacity=1)


def toast(page, text):
    expect(page.locator("#toast")).to_contain_text(text)


@pytest.fixture
def her(app, people):
    page = app.login(CLIENT_PHONE, CLIENT_PASSWORD)
    return page


def test_login_lands_on_home_and_menu_walks_all_sections(app, her):
    page = her
    assert app.path() == "/home/"
    expect(page.locator(".ab-nav")).to_be_visible()
    expect(page.get_by_text("Айгерим").first).to_be_visible()
    for label, path in [("Запись", "/booking/"), ("Домашки — загрузить видео", "/homework/"),
                        ("Прогресс", "/progress/"), ("Уведомления", "/notifications/"), ("Главная", "/home/")]:
        item = page.locator(f'.ab-nav a[aria-label^="{label}"]')
        item.click()
        page.wait_for_url(f"**{path}")
        expect(page.locator(f'.ab-nav a[aria-label^="{label}"]')).to_have_attribute("aria-current", "page")
    page.locator('.ab-topbar a[aria-label="Настройки"]').click()
    page.wait_for_url("**/settings/")
    expect(page.locator("h1.set-title")).to_have_text("Настройки")


def test_book_window_through_pick_bar_and_sheet_then_cancel(app, her, people):
    from schedule.models import Booking

    page = her
    noon, later = make_slot(TUE, 12), make_slot(TUE, 15)
    app.go("/booking/")
    page.locator(f'a.bk-day[href$="day={TUE.isoformat()}"]').click()
    pick = page.locator(f'[data-pick-slot="{noon.pk}"]')
    expect(pick).to_be_visible()
    expect(page.locator(f'[data-pick-slot="{later.pk}"]')).to_be_visible()

    bar = page.locator("[data-pick-bar]")
    expect(bar).to_be_hidden()
    pick.click()
    expect(bar).to_be_visible()
    expect(bar.locator("[data-pick-title]")).to_contain_text("12:00")
    bar.locator("[data-pick-book]").click()

    sheet = page.locator(f"#book-{noon.pk}")
    expect(sheet).to_be_visible()
    expect(sheet.locator(".sheet__title")).to_have_text("Записаться на тренировку?")
    sheet.get_by_role("button", name="Записаться").click()
    toast(page, "Вы записаны: Вт, 10 ноября, 12:00. Напомним накануне.")
    expect(sheet).to_be_hidden()
    booking = Booking.objects.get(client=people["me"])
    assert booking.slot_id == noon.pk and booking.status == Booking.Status.ACTIVE

    app.go("/booking/mine/")
    card = page.locator("#bookings-board .bk-card").first
    expect(card).to_contain_text("12:00")
    expect(card).to_contain_text("Вторник, 10 ноября")

    card.get_by_role("button", name="Отменить запись").click()
    cancel = page.locator(f"#cancel-{booking.pk}")
    expect(cancel).to_be_visible()
    cancel.get_by_role("button", name="Да, отменить").click()
    toast(page, "Запись на Вт, 10 ноября отменена")
    expect(page.locator("#bookings-board")).to_contain_text("Предстоящих записей нет")
    booking.refresh_from_db()
    assert booking.status == Booking.Status.CANCELLED_BY_CLIENT


def test_custom_reminder_time_from_clock_dial(app, her, people):
    from accounts.models import ClientProfile

    page = her
    app.go("/settings/")
    page.locator("#remind-times [data-clock-open]").click()
    dialog = page.locator("#clock-dialog")
    expect(dialog).to_be_visible()
    dialog.locator('.clock__num[aria-label="21 час"]').click()
    expect(dialog.locator("[data-clock-hint]")).to_have_text("Выберите минуты")
    dialog.locator('.clock__num[aria-label="30 минут"]').click()
    expect(dialog.locator("[data-clock-hh]")).to_have_text("21")
    expect(dialog.locator("[data-clock-mm]")).to_have_text("30")
    dialog.get_by_role("button", name="Сохранить").click()

    expect(dialog).to_be_hidden()
    expect(page.locator('#remind-times button[aria-pressed="true"]')).to_have_text("21:30")
    toast(page, "21:30")
    assert ClientProfile.objects.get(user=people["me"]).remind_hw_at == "21:30"
    page.reload()
    expect(page.locator('#remind-times button[aria-pressed="true"]')).to_have_text("21:30")


def test_read_all_notifications(app, her, people):
    from notifications.models import Notification
    from notifications.services import notify

    page = her
    notify(people["me"], Notification.Kind.SLOTS_OPENED, "Открыта запись на 12 ноября.", link="/booking/")
    notify(people["me"], Notification.Kind.HW_REMINDER, "Не забудьте домашку.", link="/homework/")
    app.go("/notifications/")
    expect(page.locator(".notif--unread")).to_have_count(2)
    expect(page.locator("#unread-badge .ab-nav__dot")).to_be_visible()
    page.get_by_role("button", name="Прочитать все").click()
    expect(page.locator(".notif--unread")).to_have_count(0)
    expect(page.locator(".notif--read")).to_have_count(2)
    expect(page.get_by_role("button", name="Прочитать все")).to_have_count(0)
    expect(page.locator("#unread-badge .ab-nav__dot")).to_have_count(0)
    assert not Notification.objects.filter(user=people["me"], read_at__isnull=True).exists()


def test_change_password_then_logout_via_sheet_and_login_with_new(app, her, people):
    page = her
    new_password = "e2e-new-pass-42"
    app.go("/settings/")
    page.get_by_role("link", name="Сменить пароль").click()
    page.wait_for_url("**/settings/password/")
    page.fill('input[name="old_password"]', CLIENT_PASSWORD)
    page.fill('input[name="new_password1"]', new_password)
    expect(page.locator('[data-pwd-rule="length"]')).to_have_attribute("data-ok", "true")
    expect(page.locator('[data-pwd-rule="digit"]')).to_have_attribute("data-ok", "true")
    page.fill('input[name="new_password2"]', new_password)
    page.get_by_role("button", name="Сохранить пароль").click()
    page.wait_for_url("**/settings/")
    toast(page, "Пароль изменён")

    page.get_by_role("button", name="Выйти из аккаунта").click()
    sheet = page.locator("#logout-sheet")
    expect(sheet).to_be_visible()
    expect(sheet).to_contain_text("Выйти из аккаунта?")
    expect(sheet).to_contain_text("+7 701 111 22 33")
    sheet.get_by_role("button", name="Остаться").click()
    expect(sheet).to_be_hidden()
    page.get_by_role("button", name="Выйти из аккаунта").click()
    sheet.get_by_role("button", name="Выйти").click()
    page.wait_for_url("**/login/**")

    app.go("/home/")
    assert app.path() == "/login/"  # сессии больше нет
    app.login(CLIENT_PHONE, CLIENT_PASSWORD)
    expect(page.locator("#login-err")).to_have_text("Неверный телефон или пароль. Проверьте номер и попробуйте ещё раз.")
    app.login(CLIENT_PHONE, new_password)
    page.wait_for_url("**/home/")


# Маленькое настоящее видео (~1 с, WebM) снимается в самом браузере: canvas → MediaRecorder. Сети и файлов не нужно.
RECORD_VIDEO = """async () => {
  const canvas = document.createElement("canvas");
  canvas.width = 64; canvas.height = 64;
  const ctx = canvas.getContext("2d");
  const stream = canvas.captureStream(15);
  const rec = new MediaRecorder(stream, { mimeType: "video/webm" });
  const chunks = [];
  rec.ondataavailable = (e) => chunks.push(e.data);
  const stopped = new Promise((r) => (rec.onstop = r));
  rec.start(100);
  for (let i = 0; i < 15; i++) {
    ctx.fillStyle = `rgb(${i * 16}, 120, 90)`;
    ctx.fillRect(0, 0, 64, 64);
    await new Promise((r) => setTimeout(r, 66));
  }
  rec.stop();
  await stopped;
  const buf = new Uint8Array(await new Blob(chunks, { type: "video/webm" }).arrayBuffer());
  let s = "";
  for (let i = 0; i < buf.length; i++) s += String.fromCharCode(buf[i]);
  return btoa(s);
}"""


def test_cancel_video_upload_then_upload_for_real(app, her, people):
    from homework.models import Homework

    page = her
    app.go("/homework/")
    upload = page.locator("#hw-upload")
    expect(upload).to_have_attribute("data-state", "idle")
    video = base64.b64decode(page.evaluate(RECORD_VIDEO))
    assert len(video) > 100
    file = {"name": "IMG_0001.webm", "mimeType": "video/webm", "buffer": video}

    # Кусок видео «висит» в сети: перехватываем PUT и не отвечаем, пока клиентка не нажмёт «Отменить».
    hanging = []
    page.route("**/homework/upload/local/**", lambda route: hanging.append(route))
    page.set_input_files("#hw-file", file)
    expect(upload).to_have_attribute("data-state", "uploading")
    cancel = upload.get_by_role("button", name="Отменить")
    expect(cancel).to_be_visible()
    for _ in range(50):  # обработчик перехвата вызывается, пока Playwright крутит свой цикл
        if hanging:
            break
        page.wait_for_timeout(100)
    assert hanging, "запрос загрузки не ушёл"
    cancel.click()
    expect(upload).to_have_attribute("data-state", "idle")
    expect(upload.locator('[data-show="idle"]')).to_be_visible()
    assert not Homework.objects.filter(client=people["me"]).exists()

    # Без перехвата та же загрузка доходит до конца: «done» и видео в истории после перезагрузки.
    page.unroute("**/homework/upload/local/**")
    page.set_input_files("#hw-file", file)
    expect(upload).to_have_attribute("data-state", "done")
    hw = Homework.objects.get(client=people["me"], date=date(2026, 11, 9))
    assert hw.storage == "local" and hw.status == Homework.Status.PENDING
    page.wait_for_url(re.compile(r".*/homework/"))
    page.reload()
    expect(page.locator(f"#hw-{hw.pk}")).to_have_count(1)


def test_login_eye_and_error_keep_phone(app, people):
    """T01 (R06, R07): глаз показывает пароль; ошибка под паролем, телефон остаётся; инструктор → /coach/."""
    page = app.go("/login/")
    pwd = page.locator('input[name="password"]')
    page.fill('input[name="phone"]', "8 701 111 22 33")
    pwd.fill("wrong-pass")
    page.get_by_role("button", name="Показать пароль").click()
    expect(pwd).to_have_attribute("type", "text")
    page.get_by_role("button", name="Скрыть пароль").click()
    expect(pwd).to_have_attribute("type", "password")
    page.click('button[type="submit"]:has-text("Войти")')
    page.wait_for_load_state()
    expect(page.locator("#login-err")).to_have_text("Неверный телефон или пароль. Проверьте номер и попробуйте ещё раз.")
    expect(page.locator('input[name="phone"]')).to_have_value("8 701 111 22 33")
    expect(pwd).to_have_attribute("aria-invalid", "true")
    app.login(COACH_PHONE, COACH_PASSWORD)
    page.wait_for_url("**/coach/")


def test_long_video_is_rejected_with_its_length_and_not_uploaded(app, her, people, monkeypatch):
    """T01 (R10): видео длиннее предела — розовая карточка с настоящей длиной m:ss, загрузка не начинается."""
    from homework import services
    monkeypatch.setattr(services, "MAX_DURATION_SEC", 0)  # ~1-секундное видео «длиннее» предела
    page = her
    app.go("/homework/")
    started = []
    page.on("request", lambda r: started.append(r.url) if "/homework/upload/" in r.url else None)
    video = base64.b64decode(page.evaluate(RECORD_VIDEO))
    page.set_input_files("#hw-file", {"name": "long.webm", "mimeType": "video/webm", "buffer": video})
    upload = page.locator("#hw-upload")
    expect(upload).to_have_attribute("data-state", "rejected")
    card = upload.locator('[data-show="rejected"]')
    expect(card).to_contain_text("Видео длиннее 5 минут")
    expect(card.locator("[data-hw-reject]")).to_have_text(re.compile(
        r"^Это видео 0:0[1-2]\. Обрежьте его в галерее телефона или снимите заново — и загрузите ещё раз\.$"))
    expect(card.get_by_text("Выбрать другое видео")).to_be_visible()
    assert started == []


def test_upload_pauses_offline_and_resumes_from_the_break(app, her, people, monkeypatch):
    """T01 (R11): обрыв на втором куске → «Нет интернета» с тем, что ушло; по online — докачка с места обрыва."""
    from homework import services
    from homework.models import Homework
    monkeypatch.setattr(services, "CHUNK_SIZE", 512)
    page = her
    app.go("/homework/")
    video = base64.b64decode(page.evaluate(RECORD_VIDEO))
    total = len(video)
    assert total > 1024
    ranges, state = [], {"offline": False}

    def handle(route):
        ranges.append(route.request.headers.get("content-range"))
        if state["offline"]:
            return route.abort("internetdisconnected")
        if len(ranges) == 2:  # второй кусок обрывается — сеть пропала
            state["offline"] = True
            return route.abort("internetdisconnected")
        return route.continue_()

    page.route("**/homework/upload/local/**", handle)
    page.set_input_files("#hw-file", {"name": "IMG_0002.webm", "mimeType": "video/webm", "buffer": video})
    upload = page.locator("#hw-upload")
    expect(upload).to_have_attribute("data-state", "error")
    card = upload.locator('[data-show="error"]')
    expect(card).to_contain_text("Нет интернета")
    expect(card).to_contain_text("Не закрывайте приложение — продолжим, как только появится сеть.")
    expect(card.locator('[role="progressbar"]')).to_have_attribute("aria-label", "Загрузка на паузе")
    expect(card.get_by_role("button", name="Повторить сейчас")).to_be_visible()
    expect(card.get_by_role("button", name="Отменить")).to_be_visible()
    assert ranges[:2] == [f"bytes 0-511/{total}", f"bytes 512-1023/{total}"]

    state["offline"] = False
    page.evaluate("() => window.dispatchEvent(new Event('online'))")
    expect(upload).to_have_attribute("data-state", "done")
    assert ranges[2] == f"bytes */{total}"            # сначала — сколько дошло
    assert ranges[3] == f"bytes 512-1023/{total}"    # затем — с места обрыва, а не с нуля
    hw = Homework.objects.get(client=people["me"])
    from pathlib import Path
    from django.conf import settings
    assert (Path(settings.MEDIA_ROOT) / hw.drive_file_id).read_bytes() == video
    # обрыв — ожидаемая часть сценария: «Failed to load resource» в консоли от прерванных кусков не ошибка сайта
    app.console.errors[:] = [e for e in app.console.errors if "ERR_INTERNET_DISCONNECTED" not in e]


def test_empty_day_offers_nearest_free_day(app, her, people):
    wed = date(2026, 11, 11)
    free = make_slot(wed, 14)
    page = her
    app.go("/booking/")
    expect(page.get_by_text("В этот день окон нет")).to_be_visible()
    expect(page.get_by_text("Ближайшие свободные — в среду, 11 ноября")).to_be_visible()
    page.get_by_role("link", name="Показать среду").click()
    expect(page.locator(f'[data-pick-slot="{free.pk}"]')).to_be_visible()
    expect(page.get_by_text("В этот день окон нет")).to_have_count(0)


def test_progress_period_sheet_picks_range(app, her, people):
    page = her
    app.go("/progress/")
    page.get_by_role("link", name="Выбрать период").click()
    sheet = page.locator("#period-sheet")
    expect(sheet.get_by_role("heading", name="Выбрать период")).to_be_visible()
    expect(sheet.get_by_text("Данные есть с октября — с них вы в Scolio.")).to_be_visible()
    expect(sheet.get_by_role("link", name="Показать октябрь — ноябрь")).to_be_visible()
    expect(sheet.get_by_role("button", name="Сентябрь")).to_be_disabled()
    expect(sheet.get_by_role("button", name="Декабрь")).to_be_disabled()
    expect(sheet.get_by_role("button", name="Следующий год")).to_be_disabled()
    sheet.get_by_role("button", name="Ноябрь").click()
    expect(sheet.get_by_text("Теперь выберите последний месяц")).to_be_visible()
    cta = sheet.get_by_role("link", name="Показать ноябрь")
    cta.click()
    expect(page.locator("#progress-view")).to_contain_text("Итого за ноябрь")
    expect(page.locator("#period-sheet")).to_be_hidden()
    assert "from=2026-11" in page.url and "to=2026-11" in page.url


def test_day_with_own_booking_shows_it_as_mine_and_not_pickable(app, her, people):
    from schedule import services

    mon = date(2026, 11, 9)
    mine = make_slot(mon, 12)
    other = make_slot(mon, 15)
    services.book(people["me"], mine.pk)
    page = her
    app.go("/booking/")
    expect(page.locator(".bk-slot--mine")).to_have_count(1)
    expect(page.locator(".bk-slot--mine")).to_contain_text("12:00")
    expect(page.locator(f'[data-pick-slot="{mine.pk}"]')).to_have_count(0)
    expect(page.locator(f'[data-pick-slot="{other.pk}"]')).to_have_count(0)  # второе окно в тот же день нельзя
