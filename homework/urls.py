from django.urls import path

from . import views

urlpatterns = [
    path("homework/", views.client_homework, name="client_homework"),
    path("coach/review/", views.coach_review, name="coach_review"),
]
