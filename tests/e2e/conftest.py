"""C05 (R15.2): браузерный слой Playwright. Запуск — `pytest -m e2e`; обычный `pytest -q` его не запускает.

- Сайт — `live_server` pytest-django (поток того же процесса), данные создаются в тестах, БД — тестовая.
- Время заморожено подменой `core.timeutil.now_local` — подмена видна и потоку live_server.
- Браузер — установленный Microsoft Edge (`channel="msedge"`), если не запускается — Chromium Playwright.
- Экран телефона 390×844. В сеть ходит только HTMX с unpkg.com; Google Fonts отвечают пустым CSS, прочее чужое — abort.
- Ошибки консоли и необработанные исключения страницы собираются и роняют тест на teardown.
- Без пакета playwright модули этой папки не собираются.
"""
import os
from datetime import datetime, time
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import pytest

try:
    from playwright.sync_api import Error as PlaywrightError
except ImportError:  # requirements-e2e.txt не установлен — e2e просто нет
    collect_ignore_glob = ["test_*.py"]
    PlaywrightError = Exception

TZ = ZoneInfo("Asia/Almaty")
PHONE_VIEWPORT = {"width": 390, "height": 844}
ALLOWED_EXTERNAL = {"unpkg.com"}
STUBBED_FONTS = {"fonts.googleapis.com", "fonts.gstatic.com"}

CLIENT_PHONE, CLIENT_PASSWORD = "+77011112233", "e2e-client-pass1"
COACH_PHONE, COACH_PASSWORD = "+77019998877", "e2e-coach-pass1"


def pytest_collection_modifyitems(items):
    here = os.path.dirname(__file__)
    for item in items:
        if str(item.fspath).startswith(here):
            item.add_marker(pytest.mark.e2e)


@pytest.fixture(scope="session", autouse=True)
def _allow_sync_orm_next_to_playwright():
    """Sync API Playwright держит asyncio-цикл в главном потоке; ORM в коде тестов Django иначе запрещает."""
    old = os.environ.get("DJANGO_ALLOW_ASYNC_UNSAFE")
    os.environ["DJANGO_ALLOW_ASYNC_UNSAFE"] = "true"
    yield
    if old is None:
        os.environ.pop("DJANGO_ALLOW_ASYNC_UNSAFE", None)
    else:
        os.environ["DJANGO_ALLOW_ASYNC_UNSAFE"] = old


@pytest.fixture(scope="session")
def browser(launch_browser, browser_name, browser_channel):
    """Edge, если он есть; иначе — Chromium, скачанный `playwright install chromium`."""
    browser = None
    if browser_name == "chromium" and not browser_channel:
        try:
            browser = launch_browser(channel="msedge")
        except PlaywrightError:
            browser = None
    if browser is None:
        browser = launch_browser()
    yield browser
    browser.close()


@pytest.fixture(scope="session")
def browser_context_args(browser_context_args):
    return {**browser_context_args, "viewport": PHONE_VIEWPORT, "locale": "ru-RU", "timezone_id": "Asia/Almaty"}


@pytest.fixture(autouse=True)
def frozen_site(settings, tmp_path, monkeypatch):
    """Понедельник 9 ноября 2026, 10:00 по Алматы; локальное хранилище видео; Telegram заглушён."""
    from bot import telegram
    from core import timeutil

    settings.DEBUG = True  # без Диска видео пишутся в MEDIA_ROOT (LocalStorage)
    settings.MEDIA_ROOT = tmp_path
    now = {"at": datetime(2026, 11, 9, 10, 0, tzinfo=TZ)}
    monkeypatch.setattr(timeutil, "now_local", lambda: now["at"])
    monkeypatch.setattr(telegram, "send_message", lambda *a, **k: None)
    return now


@pytest.fixture
def people(transactional_db):
    from accounts.models import ClientProfile, LessonType, User

    coach = User.objects.create_user(COACH_PHONE, COACH_PASSWORD, first_name="Алия", last_name="Иванова",
                                     role=User.Role.COACH)
    me = User.objects.create_user(CLIENT_PHONE, CLIENT_PASSWORD, first_name="Айгерим", last_name="Сапарова",
                                  role=User.Role.CLIENT)
    me.date_joined = datetime(2026, 10, 1, tzinfo=TZ)
    me.save()
    ClientProfile.objects.create(user=me, lesson_type=LessonType.INDIVIDUAL)
    return {"me": me, "coach": coach}


class ConsoleWatch:
    def __init__(self):
        self.errors = []

    def on_console(self, msg):
        if msg.type == "error":
            self.errors.append(f"console: {msg.text} @ {msg.location.get('url', '')}")

    def on_page_error(self, exc):
        self.errors.append(f"pageerror: {exc}")


def _route(route):
    host = urlsplit(route.request.url).hostname or ""
    if host in ("localhost", "127.0.0.1") or host in ALLOWED_EXTERNAL:
        return route.continue_()
    if host in STUBBED_FONTS:
        return route.fulfill(status=200, content_type="text/css", body="")
    return route.abort()


@pytest.fixture
def app(page, live_server):
    """Страница на сайте live_server: `app.go("/home/")`; на teardown — ни одной ошибки консоли."""
    watch = ConsoleWatch()
    page.on("console", watch.on_console)
    page.on("pageerror", watch.on_page_error)
    page.context.route("**/*", _route)
    page.set_default_timeout(10_000)

    class App:
        url = live_server.url
        console = watch

        def go(self, path):
            page.goto(live_server.url + path)
            page.wait_for_function("() => window.htmx !== undefined")
            return page

        def path(self):
            return urlsplit(page.url).path

        def login(self, phone, password):
            self.go("/login/")
            page.fill('input[name="phone"]', phone)
            page.fill('input[name="password"]', password)
            page.click('button[type="submit"]:has-text("Войти")')
            page.wait_for_load_state()
            page.wait_for_function("() => window.htmx !== undefined")
            return page

    yield App()
    assert watch.errors == [], "ошибки в консоли браузера:\n" + "\n".join(watch.errors)
