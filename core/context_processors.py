"""nav(request): счётчики и статус Диска для оболочек кабинетов."""


def nav(request):
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return {}
    if not (user.is_client or user.is_coach):
        return {}
    from notifications.services import unread_count

    ctx = {"unread_count": unread_count(user)}
    if user.is_coach:
        from homework import storage
        from homework.models import Homework

        ctx["pending_hw_count"] = Homework.objects.filter(status=Homework.Status.PENDING).count()
        ctx["drive_status"] = storage.drive_status()
    return ctx
