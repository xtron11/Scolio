from django.urls import path

from . import views

urlpatterns = [
    path("booking/", views.client_booking, name="client_booking"),
    path("booking/week/", views.client_week, name="client_week"),
    path("booking/mine/", views.client_bookings, name="client_bookings"),
    path("booking/<int:slot_id>/book/", views.client_book, name="client_book"),
    path("booking/cancel/<int:booking_id>/", views.client_cancel, name="client_cancel"),
    path("coach/", views.coach_today, name="coach_today"),
    path("coach/booking/<int:pk>/targets/", views.coach_move_targets, name="coach_move_targets"),
    path("coach/booking/<int:pk>/<str:action>/", views.coach_booking_action, name="coach_booking_action"),
    path("coach/slots/<int:slot_id>/book/", views.coach_slot_book, name="coach_slot_book"),
    path("coach/slots/<int:slot_id>/assign/", views.coach_slot_assign, name="coach_slot_assign"),
    path("coach/week/", views.coach_week, name="coach_week"),
    path("coach/slots/<int:slot_id>/attend-all/", views.coach_slot_attend_all, name="coach_slot_attend_all"),
    path("coach/remind/", views.coach_remind_all, name="coach_remind_all"),
    path("coach/slots/", views.coach_create_slots, name="coach_create_slots"),
    path("coach/slots/preview/", views.coach_slots_preview, name="coach_slots_preview"),
    path("coach/slots/done/", views.coach_slots_done, name="coach_slots_done"),
    path("coach/slots/<int:slot_id>/delete/", views.coach_slot_delete, name="coach_slot_delete"),
    path("coach/slots/templates/", views.coach_template_create, name="coach_template_create"),
    path("coach/slots/templates/<int:pk>/delete/", views.coach_template_delete, name="coach_template_delete"),
]
