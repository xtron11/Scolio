from django.urls import path

from . import views

urlpatterns = [
    path("booking/", views.client_booking, name="client_booking"),
    path("coach/", views.coach_today, name="coach_today"),
    path("coach/slots/", views.coach_create_slots, name="coach_create_slots"),
]
