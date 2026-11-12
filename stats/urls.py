from django.urls import path

from . import views

urlpatterns = [
    path("progress/", views.client_progress, name="client_progress"),
    path("coach/clients/", views.coach_clients, name="coach_clients"),
]
