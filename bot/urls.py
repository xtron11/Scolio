from django.urls import path

from . import views

# coach_remind_all живёт в schedule (кнопка на экране «Сегодня» обновляет его панели).
urlpatterns = [
    path("telegram/link/", views.telegram_link, name="telegram_link"),
    path("telegram/unlink/", views.telegram_unlink, name="telegram_unlink"),
]
