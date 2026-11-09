"""Бизнес-логика ДЗ: проверка загрузки, сохранение (с заменой), проверка инструктором, очередь."""
import logging

from django.db import transaction
from django.urls import reverse

from core import timeutil
from core.grammar import verb
from notifications.models import Notification
from notifications.services import notify, notify_coach
from schedule.dates import day_month

from . import storage as storage_mod
from .models import Homework

logger = logging.getLogger(__name__)

MAX_DURATION_SEC = 300
MAX_SIZE = 1024 ** 3
CHUNK_SIZE = 8 * 1024 * 1024
NOTE_PREVIEW = 80

LONG_VIDEO = "Видео длиннее 5 минут — обрежьте его и загрузите снова"
TOO_BIG = "Файл больше 1 ГБ — снимите видео покороче"
NOT_VIDEO = "Это не видео — выберите видеофайл"
UNAVAILABLE = "Загрузка временно недоступна: инструктор не подключил Google Диск"
ALREADY_CHECKED = "ДЗ за сегодня уже проверено — заменить видео нельзя"
CHECKED_TOAST = "Проверено — клиент получит уведомление"


class HomeworkError(Exception):
    def __init__(self, message):
        super().__init__(message)
        self.message = message


def validate_upload(client, d, size, duration_sec, mime) -> None:
    """Серверные правила до создания сессии загрузки; нарушение → HomeworkError."""
    if not (mime or "").lower().startswith("video/"):
        raise HomeworkError(NOT_VIDEO)
    if duration_sec is None or duration_sec < 0 or duration_sec > MAX_DURATION_SEC:
        raise HomeworkError(LONG_VIDEO)
    if size is None or size <= 0 or size > MAX_SIZE:
        raise HomeworkError(TOO_BIG)
    if Homework.objects.filter(client=client, date=d, status=Homework.Status.CHECKED).exists():
        raise HomeworkError(ALREADY_CHECKED)


def save_homework(client, date, file_id, duration_sec, storage_name) -> Homework:
    """Создаёт ДЗ за день или заменяет непроверенное (старый файл удаляется)."""
    if duration_sec > MAX_DURATION_SEC:
        raise HomeworkError(LONG_VIDEO)
    with transaction.atomic():
        reused = (Homework.objects.filter(storage=storage_name, drive_file_id=file_id)
                  .exclude(client=client, date=date).exists())
        if reused:  # чужой файл или ДЗ за другой день: не привязываем и не удаляем
            raise HomeworkError(storage_mod.UPLOAD_LOST)
        hw = Homework.objects.select_for_update().filter(client=client, date=date).first()
        old = None
        if hw is None:
            hw = Homework(client=client, date=date)
        elif hw.status == Homework.Status.CHECKED:
            raise HomeworkError(ALREADY_CHECKED)
        else:
            old = (hw.storage, hw.drive_file_id)
        hw.drive_file_id = file_id
        hw.duration_sec = duration_sec
        hw.storage = storage_name
        hw.status = Homework.Status.PENDING
        hw.uploaded_at = timeutil.now_local()
        hw.save()
    if old and old[1] and old != (storage_name, file_id):
        backend = storage_mod.storage_for(old[0])
        if backend is not None:
            backend.delete(old[1])
    if old is None:
        text = f"{verb(client, 'загрузил', 'загрузила')} ДЗ ({duration_mss(duration_sec)})"
    else:
        text = f"{verb(client, 'заменил', 'заменила')} видео ДЗ ({duration_mss(duration_sec)})"
    notify_coach(Notification.Kind.HW_UPLOADED, client, text, link=f"{reverse('coach_review')}?hw={hw.pk}")
    return hw


def duration_mss(sec) -> str:
    """«3:12»."""
    sec = int(sec or 0)
    return f"{sec // 60}:{sec % 60:02d}"


def note_preview(note: str, limit: int = NOTE_PREVIEW) -> str:
    text = " ".join((note or "").split())
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0] or text[:limit]
    return cut.rstrip(" ,.;:—-") + "…"


def checked_text(hw: Homework) -> str:
    """«ДЗ за 9 ноября проверено: <начало заметки>»."""
    text = f"ДЗ за {day_month(hw.date)} проверено"
    preview = note_preview(hw.coach_note)
    return f"{text}: {preview}" if preview else text


def check_homework(hw_id, note) -> Homework:
    """status=checked, checked_at, заметка; клиенту — notify(hw_checked). Повторно не уведомляет."""
    with transaction.atomic():
        hw = Homework.objects.select_for_update().select_related("client").get(pk=hw_id)
        if hw.status == Homework.Status.CHECKED:
            return hw
        hw.status = Homework.Status.CHECKED
        hw.coach_note = (note or "").strip()
        hw.checked_at = timeutil.now_local()
        hw.save(update_fields=["status", "coach_note", "checked_at"])
    notify(hw.client, Notification.Kind.HW_CHECKED, checked_text(hw),
           link=f"{reverse('client_homework')}#hw-{hw.pk}")
    return hw


def pending_queue():
    """ДЗ на проверке, старые сверху."""
    return (Homework.objects.filter(status=Homework.Status.PENDING)
            .select_related("client", "client__profile").order_by("uploaded_at", "id"))
