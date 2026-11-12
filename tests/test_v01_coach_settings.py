"""V01: каркас «Настройки» инструктора — заголовок, Google Диск, выход (профиль/пароль/уведомления — см. test_v04_*)."""
from django.urls import reverse


def test_coach_settings_page_skeleton(client, coach_user, settings):
    settings.DEBUG = False
    settings.GOOGLE_CLIENT_ID = "id"
    settings.GOOGLE_CLIENT_SECRET = "secret"
    client.force_login(coach_user)
    resp = client.get(reverse("coach_settings_page"))
    html = resp.content.decode()
    assert resp.status_code == 200
    assert '<h1 class="page-title page-title--lg">Настройки</h1>' in html
    assert ">Google Диск<" in html
    assert f'href="{reverse("drive_connect")}"' in html and "Подключить Google Диск" in html
    assert "Выйти из аккаунта" in html and 'data-sheet-open="logout-sheet"' in html
    assert f'action="{reverse("logout")}"' in html
    assert ">Пароль<" in html and "Сменить пароль" in html  # таск 04 добавил профиль, пароль, уведомления


def test_coach_settings_drive_connected(client, coach_user, monkeypatch):
    from homework import storage
    monkeypatch.setattr(storage, "drive_status",
                        lambda: {"mode": "drive", "used": 3 * 1024 ** 3, "total": 15 * 1024 ** 3, "configured": True})
    client.force_login(coach_user)
    html = client.get(reverse("coach_settings_page")).content.decode()
    assert "Подключён" in html and "Занято 3 из 15 ГБ" in html
    assert 'data-sheet-open="settings-drive-sheet"' in html
    assert f'action="{reverse("drive_disconnect")}"' in html


def test_coach_settings_menu_active(client, coach_user):
    client.force_login(coach_user)
    html = client.get(reverse("coach_settings_page")).content.decode()
    # T03: на «Настройках» текущая — шестерёнка в шапке; в нижнем меню активного пункта нет
    assert f'href="{reverse("coach_settings_page")}" class="ab-round" aria-label="Настройки" aria-current="page"' in html
    nav = html[html.index('<nav class="ab-nav"'):]
    assert 'aria-current="page"' not in nav[:nav.index("</nav>")]


def test_client_cannot_open_coach_settings(client, client_user):
    client.force_login(client_user)
    resp = client.get(reverse("coach_settings_page"))
    assert resp.status_code == 302 and resp.url == reverse("client_home")
