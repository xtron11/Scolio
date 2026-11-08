from django.urls import path

from . import views

urlpatterns = [
    path("notifications/", views.client_notifications, name="client_notifications"),
]
