from django.urls import path

from . import views

urlpatterns = [
    path("progress/", views.client_progress, name="client_progress"),
    path("coach/clients/", views.coach_clients, name="coach_clients"),
    path("coach/clients/table/", views.coach_clients_table, name="coach_clients_table"),
    path("coach/clients/<int:pk>/toggle-type/", views.coach_client_toggle_type, name="coach_client_toggle_type"),
]
