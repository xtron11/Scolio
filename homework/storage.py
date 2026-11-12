"""Хранилище видео ДЗ: адаптеры Google Диска (DriveStorage) и локальной папки (LocalStorage, разработка).

Выбор (get_storage): Диск подключён → Drive; иначе DEBUG → Local; иначе None («загрузка недоступна»).
Браузер грузит файл сам: кусками PUT с Content-Range по upload_url из start_upload().
"""
import logging
import mimetypes
import os
import re
import secrets
from pathlib import Path

import requests
from django.conf import settings
from django.core import signing
from django.core.cache import cache
from django.urls import reverse

from . import crypto
from .models import DriveCredential, DriveFolder

logger = logging.getLogger(__name__)

SCOPE = "https://www.googleapis.com/auth/drive.file"
TOKEN_URI = "https://oauth2.googleapis.com/token"
DRIVE_FILES = "https://www.googleapis.com/drive/v3/files"
DRIVE_UPLOAD = "https://www.googleapis.com/upload/drive/v3/files?uploadType=resumable"
DRIVE_ABOUT = "https://www.googleapis.com/drive/v3/about?fields=storageQuota"
FOLDER_MIME = "application/vnd.google-apps.folder"
ROOT_FOLDER_NAME = "Scolio"
QUOTA_CACHE_KEY = "homework:drive_quota"
QUOTA_TTL = 600  # 10 минут
STREAM_CHUNK = 256 * 1024
LOCAL_SALT = "homework.local-upload"
LOCAL_MAX_AGE = 6 * 3600

VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".webm", ".3gp", ".mkv", ".avi"}
MIME_EXT = {"video/mp4": ".mp4", "video/quicktime": ".mov", "video/webm": ".webm", "video/3gpp": ".3gp",
            "video/x-m4v": ".m4v", "video/x-matroska": ".mkv"}
LOCAL_MIME = {".mp4": "video/mp4", ".m4v": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm",
              ".3gp": "video/3gpp", ".mkv": "video/x-matroska", ".avi": "video/x-msvideo"}

DRIVE_DOWN = "Google Диск не отвечает — попробуйте ещё раз чуть позже"
DRIVE_REVOKED = "Доступ к Google Диску отозван — инструктору нужно подключить его заново"
UPLOAD_LOST = "Файл не найден — загрузите видео ещё раз"


class StorageError(Exception):
    def __init__(self, message):
        super().__init__(message)
        self.message = message


def video_ext(filename: str, mime: str) -> str:
    """Расширение исходника (.mp4 / .mov …); по MIME, если имя без понятного расширения."""
    ext = os.path.splitext(filename or "")[1].lower()
    if ext in VIDEO_EXTS:
        return ext
    return MIME_EXT.get((mime or "").split(";")[0].strip().lower(), ".mp4")


def parse_range(header, size: int):
    """'bytes=a-b' → (a, b) включительно; None — заголовка нет/не разобран; 'unsatisfiable' — вне файла."""
    if not header:
        return None
    m = re.fullmatch(r"\s*bytes=(\d*)-(\d*)\s*", header)
    if not m or (m.group(1) == "" and m.group(2) == ""):
        return None
    first, last = m.group(1), m.group(2)
    if first == "":  # суффикс: последние N байт
        n = int(last)
        if n == 0:
            return "unsatisfiable"
        return max(0, size - n), size - 1
    start = int(first)
    end = int(last) if last else size - 1
    if start >= size or end < start:
        return "unsatisfiable"
    return start, min(end, size - 1)


class Storage:
    name = ""

    def start_upload(self, client, date, filename, size, mime) -> dict:
        raise NotImplementedError

    def finish_upload(self, client, date, upload_ref) -> str:
        raise NotImplementedError

    def open_range(self, file_id, range_header):
        raise NotImplementedError

    def delete(self, file_id) -> None:
        raise NotImplementedError


# ---------- локальная папка (разработка) ----------

class LocalStorage(Storage):
    """Файлы в MEDIA_ROOT/homework/<id клиента>/<ГГГГ-ММ-ДД>-<nonce>.<ext>; file_id — путь от MEDIA_ROOT."""

    name = "local"

    @property
    def root(self) -> Path:
        return Path(settings.MEDIA_ROOT)

    def _path(self, file_id: str) -> Path:
        root = self.root.resolve()
        path = (root / file_id).resolve()
        if root not in path.parents:
            raise StorageError(UPLOAD_LOST)
        return path

    def start_upload(self, client, date, filename, size, mime) -> dict:
        rel = f"homework/{client.pk}/{date.isoformat()}-{secrets.token_hex(4)}{video_ext(filename, mime)}"
        token = signing.dumps({"c": client.pk, "p": rel, "s": int(size)}, salt=LOCAL_SALT, compress=True)
        return {"upload_url": reverse("homework_local_upload", args=[token]), "method": "PUT"}

    def _ticket(self, token, client) -> dict:
        try:
            data = signing.loads(token, salt=LOCAL_SALT, max_age=LOCAL_MAX_AGE)
        except signing.BadSignature as exc:
            raise StorageError(UPLOAD_LOST) from exc
        if data.get("c") != client.pk:
            raise StorageError(UPLOAD_LOST)
        return data

    def receive_chunk(self, token, client, content_range, stream):
        """Кусок PUT или запрос «bytes */N». → (status, headers, json|None): 308 — ждём ещё (Range — что дошло),
        201 {"id": token} — файл готов."""
        data = self._ticket(token, client)
        total = data["s"]
        path = self._path(data["p"])
        part = path.with_name(path.name + ".part")
        query = re.fullmatch(r"\s*bytes \*/(\d+)\s*", content_range or "")
        if query:  # «сколько дошло» (как у Диска): докачка после обрыва продолжает с этого места
            if int(query.group(1)) != total:
                return 400, {}, {"error": "Неверный заголовок Content-Range"}
            if path.exists() and path.stat().st_size == total:
                return 201, {}, {"id": token}
            have = part.stat().st_size if part.exists() else 0
            return 308, {"Range": f"bytes=0-{have - 1}"} if have else {}, None
        m = re.fullmatch(r"\s*bytes (\d+)-(\d+)/(\d+)\s*", content_range or "")
        if not m or int(m.group(3)) != total:
            return 400, {}, {"error": "Неверный заголовок Content-Range"}
        first, last = int(m.group(1)), int(m.group(2))
        part.parent.mkdir(parents=True, exist_ok=True)
        have = part.stat().st_size if part.exists() else 0
        if first == 0:
            have = 0
        if first != have or last < first or last >= total:
            return 416, {"Range": f"bytes=0-{have - 1}"} if have else {}, None
        with open(part, "r+b" if first and part.exists() else "wb") as fh:
            fh.seek(first)
            remaining = last - first + 1
            while remaining > 0:
                buf = stream.read(min(remaining, 1024 * 1024))
                if not buf:
                    break
                fh.write(buf)
                remaining -= len(buf)
            fh.truncate()
        have = part.stat().st_size
        if have < total:
            return 308, {"Range": f"bytes=0-{have - 1}"}, None
        os.replace(part, path)
        return 201, {}, {"id": token}

    def finish_upload(self, client, date, upload_ref) -> str:
        data = self._ticket(upload_ref, client)
        path = self._path(data["p"])
        if not path.exists() or path.stat().st_size != data["s"]:
            raise StorageError(UPLOAD_LOST)
        return data["p"]

    def open_range(self, file_id, range_header):
        path = self._path(file_id)
        if not path.is_file():
            raise StorageError(UPLOAD_LOST)
        size = path.stat().st_size
        headers = {"Accept-Ranges": "bytes",
                   "Content-Type": LOCAL_MIME.get(path.suffix.lower()) or mimetypes.guess_type(path.name)[0]
                   or "application/octet-stream"}
        rng = parse_range(range_header, size)
        if rng == "unsatisfiable":
            headers["Content-Range"] = f"bytes */{size}"
            return 416, headers, iter(())
        if rng is None:
            start, end, status = 0, size - 1, 200
        else:
            (start, end), status = rng, 206
            headers["Content-Range"] = f"bytes {start}-{end}/{size}"
        headers["Content-Length"] = str(end - start + 1)
        return status, headers, _read_file(path, start, end)

    def delete(self, file_id) -> None:
        try:
            self._path(file_id).unlink(missing_ok=True)
        except (OSError, StorageError):
            logger.warning("Не удалось удалить локальное видео %s", file_id)


def _read_file(path: Path, start: int, end: int):
    with open(path, "rb") as fh:
        fh.seek(start)
        remaining = end - start + 1
        while remaining > 0:
            buf = fh.read(min(STREAM_CHUNK, remaining))
            if not buf:
                break
            remaining -= len(buf)
            yield buf


# ---------- Google Диск ----------

def make_session(credential):
    """HTTP-сессия Drive с авто-обновлением access-токена. Шов: тесты подменяют эту функцию."""
    from google.auth.transport.requests import AuthorizedSession
    from google.oauth2.credentials import Credentials

    try:
        refresh_token = crypto.decrypt(credential.refresh_token_encrypted)
    except crypto.DecryptError as exc:
        raise StorageError(DRIVE_REVOKED) from exc
    creds = Credentials(None, refresh_token=refresh_token, token_uri=TOKEN_URI,
                        client_id=settings.GOOGLE_CLIENT_ID, client_secret=settings.GOOGLE_CLIENT_SECRET,
                        scopes=[SCOPE])
    return AuthorizedSession(creds)


_FILE_ID = re.compile(r"[A-Za-z0-9_-]{5,200}")


class DriveStorage(Storage):
    """Папки Scolio/<Фамилия Имя>/, файл <ГГГГ-ММ-ДД>.<ext>. Файлы не расшариваются (permissions не трогаем)."""

    name = "drive"

    def __init__(self, credential: DriveCredential):
        self.credential = credential
        self._session = None

    @property
    def session(self):
        if self._session is None:
            self._session = make_session(self.credential)
        return self._session

    def _call(self, method, url, ok=(200,), **kwargs):
        from google.auth.exceptions import RefreshError, TransportError

        kwargs.setdefault("timeout", 30)
        try:
            resp = self.session.request(method, url, **kwargs)
        except RefreshError as exc:
            logger.warning("Drive: refresh-токен отклонён")
            raise StorageError(DRIVE_REVOKED) from exc
        except (TransportError, requests.RequestException) as exc:
            logger.warning("Drive: сеть недоступна: %s", type(exc).__name__)
            raise StorageError(DRIVE_DOWN) from exc
        if resp.status_code not in ok:
            logger.warning("Drive: %s %s → %s", method, url.split("?")[0], resp.status_code)
            if resp.status_code == 401:
                raise StorageError(DRIVE_REVOKED)
            raise StorageError(DRIVE_DOWN)
        return resp

    def _folder(self, name, parent=None) -> str:
        """ID папки: найденной среди созданных сайтом (scope drive.file видит только их) или новой."""
        safe = name.replace("\\", "\\\\").replace("'", "\\'")
        q = (f"name = '{safe}' and mimeType = '{FOLDER_MIME}' and trashed = false"
             f" and '{parent or 'root'}' in parents")
        found = self._call("GET", DRIVE_FILES, params={"q": q, "fields": "files(id)", "spaces": "drive"})
        files = found.json().get("files") or []
        if files:
            return files[0]["id"]
        meta = {"name": name, "mimeType": FOLDER_MIME}
        if parent:
            meta["parents"] = [parent]
        resp = self._call("POST", f"{DRIVE_FILES}?fields=id", json=meta)
        return resp.json()["id"]

    def root_folder(self) -> str:
        if not self.credential.root_folder_id:
            self.credential.root_folder_id = self._folder(ROOT_FOLDER_NAME)
            self.credential.save(update_fields=["root_folder_id"])
        return self.credential.root_folder_id

    def client_folder(self, client) -> str:
        cached = DriveFolder.objects.filter(client=client).first()
        if cached:
            return cached.folder_id
        folder_id = self._folder(client.full_name or client.phone, parent=self.root_folder())
        DriveFolder.objects.update_or_create(client=client, defaults={"folder_id": folder_id})
        return folder_id

    def start_upload(self, client, date, filename, size, mime) -> dict:
        meta = {"name": f"{date:%Y-%m-%d}{video_ext(filename, mime)}",
                "parents": [self.client_folder(client)], "mimeType": mime}
        resp = self._call("POST", DRIVE_UPLOAD, json=meta, headers={
            "X-Upload-Content-Type": mime,
            "X-Upload-Content-Length": str(int(size)),
            "Origin": settings.SITE_URL,  # сессия для браузера: CORS на PUT-кусках
        })
        location = resp.headers.get("Location")
        if not location:
            raise StorageError(DRIVE_DOWN)
        return {"upload_url": location, "method": "PUT"}

    def finish_upload(self, client, date, upload_ref) -> str:
        if not upload_ref or not _FILE_ID.fullmatch(upload_ref):
            raise StorageError(UPLOAD_LOST)
        resp = self._call("GET", f"{DRIVE_FILES}/{upload_ref}?fields=id,parents", ok=(200, 404))
        if resp.status_code == 404 or self.client_folder(client) not in (resp.json().get("parents") or []):
            raise StorageError(UPLOAD_LOST)
        cache.delete(QUOTA_CACHE_KEY)
        return upload_ref

    def open_range(self, file_id, range_header):
        headers = {"Range": range_header} if range_header else {}
        resp = self._call("GET", f"{DRIVE_FILES}/{file_id}?alt=media", ok=(200, 206, 416),
                          headers=headers, stream=True)
        out = {"Accept-Ranges": "bytes"}
        for name in ("Content-Type", "Content-Length", "Content-Range"):
            if resp.headers.get(name):
                out[name] = resp.headers[name]
        return resp.status_code, out, _stream(resp)

    def delete(self, file_id) -> None:
        try:
            self._call("DELETE", f"{DRIVE_FILES}/{file_id}", ok=(200, 204, 404))
            cache.delete(QUOTA_CACHE_KEY)
        except StorageError:
            logger.warning("Drive: не удалось удалить файл")

    def quota(self):
        """(занято, всего) в байтах из about.storageQuota; кэш 10 минут. Ошибка — (None, None)."""
        cached = cache.get(QUOTA_CACHE_KEY)
        if cached is not None:
            return tuple(cached)
        try:
            q = self._call("GET", DRIVE_ABOUT).json().get("storageQuota", {})
            value = (int(q["usage"]) if q.get("usage") else None, int(q["limit"]) if q.get("limit") else None)
        except (StorageError, ValueError, KeyError):
            value = (None, None)
        cache.set(QUOTA_CACHE_KEY, list(value), QUOTA_TTL)
        return value


def _stream(resp):
    try:
        yield from resp.iter_content(chunk_size=STREAM_CHUNK)
    finally:
        resp.close()


# ---------- выбор ----------

def drive_configured() -> bool:
    return bool(settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET)


def get_storage():
    """Диск подключён → DriveStorage; иначе DEBUG → LocalStorage; иначе None."""
    credential = DriveCredential.objects.first()
    if credential is not None:
        return DriveStorage(credential)
    if settings.DEBUG:
        return LocalStorage()
    return None


def storage_for(name: str):
    """Хранилище, в котором лежит уже загруженный файл (по Homework.storage)."""
    if name == "local":
        return LocalStorage()
    credential = DriveCredential.objects.first()
    return DriveStorage(credential) if credential is not None else None


def drive_status() -> dict:
    """{"mode": "drive"|"local"|"off", "used": int|None, "total": int|None, "configured": bool} — байты."""
    credential = DriveCredential.objects.first()
    status = {"mode": "off", "used": None, "total": None, "configured": drive_configured()}
    if credential is not None:
        used, total = DriveStorage(credential).quota()
        status.update(mode="drive", used=used, total=total)
    elif settings.DEBUG:
        status["mode"] = "local"
    return status
