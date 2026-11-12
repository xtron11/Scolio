"""Бизнес-логика ДЗ: проверка загрузки, сохранение (с заменой), удаление клиентом, проверка инструктором, очередь."""
import logging
import re

from django.db import transaction
from django.urls import reverse

from accounts.services import get_coach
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
DELETED_BY_CLIENT = "Клиент удалил это видео"
ALREADY_DELETED = "Видео уже удалено"
CHECKED_NO_DELETE = "ДЗ уже проверено — удалить видео нельзя"
DELETED_TOAST = "Видео удалено"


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
        _delete_file_on_commit(*old)
    day_label = day_month(date)  # абсолютный день ДЗ; «сегодня»/«вчера» считает display при показе
    if old is None:
        text = f"{verb(client, 'загрузил', 'загрузила')} ДЗ за {day_label} ({duration_mss(duration_sec)})"
    else:
        text = f"{verb(client, 'заменил', 'заменила')} видео ДЗ за {day_label} ({duration_mss(duration_sec)})"
    notify_coach(Notification.Kind.HW_UPLOADED, client, text, link=f"{reverse('coach_review')}?hw={hw.pk}")
    return hw


def _delete_file_on_commit(storage_name, file_id) -> None:
    """Файл из хранилища удаляется только после фиксации транзакции; ошибки хранилища — только в лог."""
    def run():
        try:
            backend = storage_mod.storage_for(storage_name)
            if backend is not None:
                backend.delete(file_id)
        except Exception:  # noqa: BLE001 — запись в базе уже удалена/заменена, файл не должен ронять запрос
            logger.exception("Не удалось удалить файл ДЗ %s:%s", storage_name, file_id)
    transaction.on_commit(run)


def delete_homework(client, hw_id) -> None:
    """Клиент удаляет своё ДЗ «На проверке» (любой даты): строка — сразу, файл — после commit; инструктору — в ленту."""
    with transaction.atomic():
        hw = Homework.objects.select_for_update().filter(pk=hw_id, client=client).first()
        if hw is None:
            raise HomeworkError(ALREADY_DELETED)
        if hw.status != Homework.Status.PENDING:
            raise HomeworkError(CHECKED_NO_DELETE)
        storage_name, file_id, day = hw.storage, hw.drive_file_id, hw.date
        hw.delete()
        if file_id:
            _delete_file_on_commit(storage_name, file_id)
    notify_coach(Notification.Kind.HW_UPLOADED, client,
                 f"{verb(client, 'удалил', 'удалила')} ДЗ за {day_month(day)}")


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


# Отметка времени в заметке инструктора: [1:35].
STAMP = re.compile(r"\[(\d{1,2}):([0-5]\d)\]")


def note_excerpt(note: str, limit: int = NOTE_PREVIEW) -> str:
    """Заметка в одну строку для карточек: отметки [m:ss] → m:ss, обрезка по слову с «…»."""
    return note_preview(STAMP.sub(r"\1:\2", note or ""), limit)


def checked_text(hw: Homework) -> str:
    """«<Имя инструктора>: «<заметка до 80 символов>»»; без заметки — «Домашка за 7 ноября проверена.»"""
    excerpt = note_excerpt(hw.coach_note)
    if not excerpt:
        return f"Домашка за {day_month(hw.date)} проверена."
    coach = get_coach()
    return f"{coach.first_name if coach else 'Инструктор'}: «{excerpt}»"


def check_homework(hw_id, note) -> Homework:
    """status=checked, checked_at, заметка; клиенту — notify(hw_checked). Повторно не уведомляет.
    Клиент успел удалить видео → HomeworkError(DELETED_BY_CLIENT)."""
    with transaction.atomic():
        hw = Homework.objects.select_for_update().select_related("client").filter(pk=hw_id).first()
        if hw is None:
            raise HomeworkError(DELETED_BY_CLIENT)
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


def checked_list(client=None, limit: int = 30, offset: int = 0):
    """Проверенные ДЗ (все или одного клиента), новые сверху; limit/offset — для догрузки."""
    qs = Homework.objects.filter(status=Homework.Status.CHECKED).select_related("client", "client__profile")
    if client is not None:
        qs = qs.filter(client=client)
    return qs.order_by("-checked_at", "-id")[offset:offset + limit]


def previous_note(hw: Homework):
    """Прошлая проверенная ДЗ этого клиента (раньше по дате) с непустой заметкой — или None."""
    return (Homework.objects.filter(client_id=hw.client_id, status=Homework.Status.CHECKED, date__lt=hw.date)
            .exclude(coach_note="").order_by("-date", "-id").first())


def update_note(hw_id, note) -> Homework:
    """Правка заметки уже проверенного ДЗ: статус и время проверки не трогаем, клиенту не пишем."""
    with transaction.atomic():
        hw = Homework.objects.select_for_update().select_related("client").filter(pk=hw_id).first()
        if hw is None:
            raise HomeworkError(DELETED_BY_CLIENT)
        hw.coach_note = (note or "").strip()
        hw.save(update_fields=["coach_note"])
    return hw
