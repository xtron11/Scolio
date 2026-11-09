"""Помощники для HTMX-ответов."""
import json


def hx_toast(response, text):
    """Добавляет к ответу HX-Trigger {"toast": text}; app.js покажет тост. JSON в ASCII — заголовки HTTP не принимают кириллицу."""
    response["HX-Trigger"] = json.dumps({"toast": text}, ensure_ascii=True)
    return response


def is_htmx(request) -> bool:
    """Запрос от HTMX (кроме восстановления истории — тогда нужна целая страница)."""
    return bool(request.headers.get("HX-Request")) and not request.headers.get("HX-History-Restore-Request")
