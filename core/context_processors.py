"""nav(request): счётчики и статус Диска для оболочек кабинетов."""


def nav(request):
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return {}
    if not (user.is_client or user.is_coach):
        return {}
    from notifications.models import Notification

    ctx = {"unread_count": Notification.objects.filter(user=user, read_at__isnull=True).count()}
    if user.is_coach:
        from homework import storage
        from homework.models import Homework

        ctx["pending_hw_count"] = Homework.objects.filter(status=Homework.Status.PENDING).count()
        ctx["drive_status"] = storage.drive_status()
    return ctx
