"""Таск 02: настройки клиента — аватар, уведомления, пароль, контакт инструктора, выход."""
import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image

from accounts.models import ClientProfile

AVATAR_ERROR = "Нужна фотография JPG или PNG до 10 МБ"


@pytest.fixture(autouse=True)
def _media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


def _image(fmt="PNG", size=(800, 400), color=(200, 30, 30), name="photo.png"):
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format=fmt)
    return SimpleUploadedFile(name, buf.getvalue(), content_type=f"image/{fmt.lower()}")


@pytest.fixture
def logged(client, client_user):
    client.force_login(client_user)
    return client


def test_settings_page_shows_readonly_data(logged, client_user, coach_user):
    html = logged.get(reverse("client_settings")).content.decode()
    assert "Сапарова Айгерим" in html and "+7 701 111 22 33" in html
    assert "Аккаунт создан" in html and "Имя и телефон меняет инструктор" in html
    assert 'name="last_name"' not in html  # данные только для чтения
    assert ">АС<" in html  # без аватара — инициалы
    # карточка инструктора из БД (V03: только фото/инициал и имя)
    assert "Ваш инструктор" in html and "Алия" in html
    # выход через шторку подтверждения
    assert "Выйти из аккаунта" in html and "Точно выйти?" in html
    assert f'action="{reverse("logout")}"' in html


def test_avatar_is_center_cropped_to_256_jpeg(logged, client_user):
    resp = logged.post(reverse("client_avatar"), {"avatar": _image(size=(800, 400))})
    assert resp.status_code == 302
    client_user.refresh_from_db()
    with Image.open(client_user.avatar.path) as img:
        assert img.format == "JPEG"
        assert img.size == (256, 256)
    assert "Сменить фото" in logged.get(reverse("client_settings")).content.decode()


def test_avatar_replace_removes_old_file_and_delete_clears(logged, client_user):
    logged.post(reverse("client_avatar"), {"avatar": _image()})
    client_user.refresh_from_db()
    first = client_user.avatar.path
    logged.post(reverse("client_avatar"), {"avatar": _image(fmt="JPEG", name="b.jpg")})
    client_user.refresh_from_db()
    import os
    assert not os.path.exists(first) and os.path.exists(client_user.avatar.path)
    second = client_user.avatar.path
    logged.post(reverse("client_avatar_delete"))
    client_user.refresh_from_db()
    assert not client_user.avatar and not os.path.exists(second)


def test_avatar_rejects_not_image(logged, client_user):
    resp = logged.post(reverse("client_avatar"),
                       {"avatar": SimpleUploadedFile("x.png", b"not an image", content_type="image/png")})
    assert resp.status_code == 400
    assert AVATAR_ERROR in resp.content.decode()
    client_user.refresh_from_db()
    assert not client_user.avatar


def _huge_png(width, height):
    """Настоящий PNG (1 бит, все нули) огромного размера — файл маленький, пикселей много."""
    import struct
    import zlib

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    row = b"\x00" * (1 + (width + 7) // 8)
    comp = zlib.compressobj(9)
    idat = b"".join(comp.compress(row) for _ in range(height)) + comp.flush()
    ihdr = struct.pack(">IIBBBBB", width, height, 1, 0, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


@pytest.mark.parametrize("size", [(20000, 20000), (7000, 7000)])
def test_avatar_rejects_too_many_pixels(logged, client_user, size):
    data = _huge_png(*size)
    assert len(data) < 10 * 1024 * 1024
    resp = logged.post(reverse("client_avatar"),
                       {"avatar": SimpleUploadedFile("bomb.png", data, content_type="image/png")})
    assert resp.status_code == 400 and AVATAR_ERROR in resp.content.decode()
    client_user.refresh_from_db()
    assert not client_user.avatar


def test_avatar_rejects_over_10mb(logged, client_user):
    import os
    buf = io.BytesIO()
    # шум не сжимается: настоящий PNG 1900×1900 RGB > 10 МБ, пикселей немного
    Image.frombytes("RGB", (1900, 1900), os.urandom(1900 * 1900 * 3)).save(buf, format="PNG", compress_level=0)
    assert buf.tell() > 10 * 1024 * 1024
    big = SimpleUploadedFile("big.png", buf.getvalue(), content_type="image/png")
    resp = logged.post(reverse("client_avatar"), {"avatar": big})
    assert resp.status_code == 400 and AVATAR_ERROR in resp.content.decode()
    client_user.refresh_from_db()
    assert not client_user.avatar


@pytest.mark.parametrize("field", ["notify_telegram", "notify_lesson_reminder", "notify_new_slots"])
def test_toggle_saved_immediately(logged, client_user, field):
    """V03 (G02): сервер записывает присланное значение — без on выключено, с on=1 включено."""
    resp = logged.post(reverse("client_notify_settings"), {"field": field}, HTTP_HX_REQUEST="true")
    assert resp.status_code == 200
    assert getattr(ClientProfile.objects.get(user=client_user), field) is False
    logged.post(reverse("client_notify_settings"), {"field": field, "on": "1"}, HTTP_HX_REQUEST="true")
    assert getattr(ClientProfile.objects.get(user=client_user), field) is True


def test_remind_time_saved(logged, client_user):
    logged.post(reverse("client_notify_settings"), {"remind_hw_at": "off"})
    assert ClientProfile.objects.get(user=client_user).remind_hw_at == "off"
    resp = logged.post(reverse("client_notify_settings"), {"remind_hw_at": "23:00"})
    assert resp.status_code == 400
    assert ClientProfile.objects.get(user=client_user).remind_hw_at == "off"


def test_telegram_without_link_shows_connect_place(logged):
    html = logged.get(reverse("client_settings")).content.decode()
    assert "Подключить Telegram" in html


def test_telegram_linked_hides_connect(logged, client_user):
    ClientProfile.objects.filter(user=client_user).update(telegram_chat_id=12345)
    html = logged.get(reverse("client_settings")).content.decode()
    assert "Подключить Telegram" not in html


def test_change_password_keeps_session(logged, client_user):
    resp = logged.post(reverse("client_password"), {
        "old_password": "secret-pass", "new_password1": "new-pass-77", "new_password2": "new-pass-77"})
    assert "Пароль изменён" in resp.content.decode()
    client_user.refresh_from_db()
    assert client_user.check_password("new-pass-77")
    assert logged.get(reverse("client_settings")).status_code == 200  # сессия жива


def test_change_password_errors_in_russian(logged, client_user):
    html = logged.post(reverse("client_password"), {
        "old_password": "wrong", "new_password1": "new-pass-77", "new_password2": "other-pass"}).content.decode()
    assert "Ваш старый пароль введен неправильно" in html
    client_user.refresh_from_db()
    assert client_user.check_password("secret-pass")


def test_coach_cannot_open_client_settings(client, coach_user):
    client.force_login(coach_user)
    assert client.get(reverse("client_settings")).url == reverse("coach_today")


def test_telegram_disconnect_button_visible_only_when_linked(logged, client_user):
    url = reverse("client_settings")
    html = logged.get(url).content.decode()
    assert "Отключить Telegram" not in html and "Подключить Telegram" in html
    ClientProfile.objects.filter(user=client_user).update(telegram_chat_id=555)
    html = logged.get(url).content.decode()
    assert "Отключить Telegram" in html and "Подключить Telegram" not in html
    assert reverse("telegram_unlink") in html
