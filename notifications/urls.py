from django.urls import path

from . import views

urlpatterns = [
    path("notifications/", views.client_notifications, name="client_notifications"),
    path("notifications/<int:pk>/open/", views.notification_open, name="notification_open"),
    path("notifications/read-all/", views.notifications_read_all, name="notifications_read_all"),
]
