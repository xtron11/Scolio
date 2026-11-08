"""nav(request): счётчики и статус Диска для оболочек кабинетов."""


def nav(request):
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return {}
    if user.is_client:
        from notifications.models import Notification

        return {"unread_count": Notification.objects.filter(user=user, read_at__isnull=True).count()}
    if user.is_coach:
        from homework import storage
        from homework.models import Homework

        return {
            "pending_hw_count": Homework.objects.filter(status=Homework.Status.PENDING).count(),
            "drive_status": storage.drive_status(),
        }
    return {}
