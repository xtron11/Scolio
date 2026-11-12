"""V03: замена и удаление ДЗ «На проверке» (файл удаляется из хранилища после commit), удалённое ДЗ в проверке."""
import json
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from django.db import transaction
from django.test import Client
from django.urls import reverse

from core import timeutil
from homework import services
from homework.models import Homework
from homework.storage import LocalStorage
from notifications.models import Notification

MON = date(2026, 11, 9)
SUN = MON - timedelta(days=1)


@pytest.fixture(autouse=True)
def env(settings, tmp_path, monkeypatch):
    settings.DEBUG = True
    settings.MEDIA_ROOT = tmp_path
    monkeypatch.setattr(timeutil, "now_local", lambda: timeutil.local_dt(MON, time(14, 5)))
    return tmp_path


@pytest.fixture
def me(client_user):
    client_user.date_joined = datetime(2026, 10, 1, tzinfo=ZoneInfo("Asia/Almaty"))
    client_user.save()
    return client_user


@pytest.fixture
def logged(client, me):
    client.force_login(me)
    return client


def stored(env, client, d, data=b"video", name=None):
    """Файл в LocalStorage (tmp MEDIA_ROOT) и его file_id."""
    rel = f"homework/{client.pk}/{name or d.isoformat()}.mp4"
    path = Path(env) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return rel, path


def make_hw(env, client, d=MON, status=Homework.Status.PENDING, name=None):
    rel, path = stored(env, client, d, name=name)
    hw = Homework.objects.create(client=client, date=d, drive_file_id=rel, storage="local", duration_sec=200,
                                 status=status)
    return hw, path


# ---------- сервис ----------

def test_delete_removes_row_file_and_notifies_coach(env, me, coach_user, django_capture_on_commit_callbacks):
    hw, path = make_hw(env, me)
    with django_capture_on_commit_callbacks(execute=True):
        services.delete_homework(me, hw.pk)
    assert not Homework.objects.filter(pk=hw.pk).exists()
    assert not path.exists()
    n = Notification.objects.get(user=coach_user, kind=Notification.Kind.HW_UPLOADED)
    assert n.actor == "Айгерим Сапарова" and n.text == "удалила ДЗ за 9 ноября"


def test_delete_file_only_after_commit(env, me):
    hw, path = make_hw(env, me)
    with pytest.raises(RuntimeError):
        with transaction.atomic():
            services.delete_homework(me, hw.pk)
            raise RuntimeError("откат")
    assert Homework.objects.filter(pk=hw.pk).exists() and path.exists()


def test_replace_deletes_old_file_only_after_commit(env, me, django_capture_on_commit_callbacks):
    hw, old = make_hw(env, me)
    new_rel, new_path = stored(env, me, MON, b"new", name="new")
    with pytest.raises(RuntimeError):
        with transaction.atomic():
            services.save_homework(me, MON, new_rel, 90, "local")
            raise RuntimeError("откат")
    assert old.exists()  # транзакция откатилась — старый файл на месте
    with django_capture_on_commit_callbacks(execute=True):
        services.save_homework(me, MON, new_rel, 90, "local")
    assert not old.exists() and new_path.exists()
    hw.refresh_from_db()
    assert hw.drive_file_id == new_rel and hw.status == Homework.Status.PENDING


def test_storage_error_is_logged_row_still_deleted(env, me, monkeypatch, django_capture_on_commit_callbacks):
    hw, _ = make_hw(env, me)

    def boom(self, file_id):
        raise OSError("disk")
    monkeypatch.setattr(LocalStorage, "delete", boom)
    with django_capture_on_commit_callbacks(execute=True):
        services.delete_homework(me, hw.pk)
    assert not Homework.objects.filter(pk=hw.pk).exists()


def test_cannot_delete_foreign_or_checked(env, me, make_client):
    other = make_client(phone="+77015556677")
    foreign, fpath = make_hw(env, other)
    with pytest.raises(services.HomeworkError):
        services.delete_homework(me, foreign.pk)
    checked, cpath = make_hw(env, me, status=Homework.Status.CHECKED)
    with pytest.raises(services.HomeworkError):
        services.delete_homework(me, checked.pk)
    assert Homework.objects.count() == 2 and fpath.exists() and cpath.exists()


def test_yesterday_pending_can_be_deleted(env, me, django_capture_on_commit_callbacks):
    hw, path = make_hw(env, me, d=SUN)
    with django_capture_on_commit_callbacks(execute=True):
        services.delete_homework(me, hw.pk)
    assert not Homework.objects.filter(pk=hw.pk).exists() and not path.exists()


def test_check_deleted_homework_raises(env, me):
    hw, _ = make_hw(env, me)
    pk = hw.pk
    hw.delete()
    with pytest.raises(services.HomeworkError) as exc:
        services.check_homework(pk, "ok")
    assert exc.value.message == "Клиент удалил это видео"


# ---------- вьюхи ----------

def test_delete_view_redirects_with_toast(logged, env, me, django_capture_on_commit_callbacks):
    hw, path = make_hw(env, me)
    with django_capture_on_commit_callbacks(execute=True):
        resp = logged.post(reverse("homework_delete", args=[hw.pk]), follow=True)
    assert resp.redirect_chain[-1][0] == reverse("client_homework")
    html = resp.content.decode()
    assert "Видео удалено" in html
    assert "Снять или выбрать видео" in html and 'data-state="idle"' in html
    assert not path.exists()


def test_delete_view_get_not_allowed_and_foreign_reveals_nothing(logged, env, make_client):
    """Чужой id отвечает так же, как несуществующий: ничего не раскрывает и ничего не удаляет."""
    other = make_client(phone="+77015556677")
    foreign, fpath = make_hw(env, other)
    assert logged.get(reverse("homework_delete", args=[foreign.pk])).status_code == 405
    resp = logged.post(reverse("homework_delete", args=[foreign.pk]), follow=True)
    missing = logged.post(reverse("homework_delete", args=[foreign.pk + 1000]), follow=True)
    for r in (resp, missing):
        assert r.redirect_chain[-1][0] == reverse("client_homework")
        assert "Видео уже удалено" in r.content.decode()
    assert Homework.objects.filter(pk=foreign.pk).exists() and fpath.exists()


def test_delete_view_repeated_post_toasts_already_deleted(logged, env, me, django_capture_on_commit_callbacks):
    hw, _ = make_hw(env, me)
    with django_capture_on_commit_callbacks(execute=True):
        logged.post(reverse("homework_delete", args=[hw.pk]))
    again = logged.post(reverse("homework_delete", args=[hw.pk]), follow=True)
    assert again.redirect_chain[-1][0] == reverse("client_homework")
    assert "Видео уже удалено" in again.content.decode()


def test_delete_view_checked_refused(logged, env, me):
    hw, _ = make_hw(env, me, status=Homework.Status.CHECKED)
    resp = logged.post(reverse("homework_delete", args=[hw.pk]), follow=True)
    assert Homework.objects.filter(pk=hw.pk).exists()
    assert "ДЗ уже проверено — удалить видео нельзя" in resp.content.decode()


def test_yesterday_pending_cannot_be_replaced(logged, env, me):
    """Загрузка (и замена) — только за сегодня: билет загрузки выписывается на сегодняшнюю дату."""
    make_hw(env, me, d=SUN)
    s = logged.post(reverse("homework_upload_start"),
                    {"size": 10, "mime": "video/mp4", "duration": 30, "filename": "a.mp4"}).json()
    from django.core import signing
    from homework.views import TICKET_SALT
    assert signing.loads(s["ticket"], salt=TICKET_SALT)["d"] == MON.isoformat()


# ---------- экран «Домашки» ----------

def test_today_pending_has_replace_and_delete(logged, env, me):
    hw, _ = make_hw(env, me)
    html = logged.get(reverse("client_homework")).content.decode()
    assert "Заменить видео" in html and "Удалить видео" in html
    assert f'data-sheet-open="hw-delete-{hw.pk}"' in html
    assert f'class="sheet-backdrop" id="hw-delete-{hw.pk}"' in html  # кнопка открывает именно эту шторку
    assert "Удалить видео?" in html
    assert "Инструктор его не увидит, а сегодняшнюю домашку нужно будет загрузить заново." in html
    assert reverse("homework_delete", args=[hw.pk]) in html


def test_yesterday_pending_only_delete_checked_none(logged, env, me):
    past, _ = make_hw(env, me, d=SUN)
    checked, _ = make_hw(env, me, d=SUN - timedelta(days=1), status=Homework.Status.CHECKED)
    html = logged.get(reverse("client_homework")).content.decode()
    assert f'data-sheet-open="hw-delete-{past.pk}"' in html
    assert "Заменить видео" not in html
    assert f"hw-delete-{checked.pk}" not in html
    assert reverse("homework_delete", args=[checked.pk]) not in html


def test_coach_check_of_deleted_video_toasts_and_refreshes(env, me, coach_user):
    hw, _ = make_hw(env, me)
    other, _ = make_hw(env, me, d=SUN)
    pk = hw.pk
    hw.delete()
    c = Client()
    c.force_login(coach_user)
    resp = c.post(reverse("coach_review_check"), {"hw": pk, "note": "ok"}, HTTP_HX_REQUEST="true")
    assert resp.status_code == 200
    assert json.loads(resp["HX-Trigger"])["toast"] == "Клиент удалил это видео"
    assert resp["HX-Redirect"] == reverse("coach_review")
    assert f"?hw={other.pk}" in c.get(resp["HX-Redirect"]).content.decode()
    resp = c.post(reverse("coach_review_check"), {"hw": pk, "note": "ok"}, follow=True)
    assert "Клиент удалил это видео" in resp.content.decode()
