from django.urls import path

from . import views

urlpatterns = [
    path("notifications/", views.client_notifications, name="client_notifications"),
    path("notifications/<int:pk>/open/", views.notification_open, name="notification_open"),
    path("notifications/read-all/", views.notifications_read_all, name="notifications_read_all"),
    path("coach/notifications/", views.coach_notifications, name="coach_notifications"),
    path("coach/notifications/read-all/", views.coach_notifications_read_all, name="coach_notifications_read_all"),
    path("notifications/clear/", views.notifications_clear, name="notifications_clear"),
    path("coach/notifications/clear/", views.coach_notifications_clear, name="coach_notifications_clear"),
]
