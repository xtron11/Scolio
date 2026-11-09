from django.urls import path

from . import views

urlpatterns = [
    path("homework/", views.client_homework, name="client_homework"),
    path("homework/upload/start/", views.upload_start, name="homework_upload_start"),
    path("homework/upload/finish/", views.upload_finish, name="homework_upload_finish"),
    path("homework/upload/local/<str:token>/", views.local_upload, name="homework_local_upload"),
    path("homework/<int:pk>/video/", views.homework_video, name="homework_video"),
    path("homework/<int:pk>/delete/", views.homework_delete, name="homework_delete"),
    path("coach/review/", views.coach_review, name="coach_review"),
    path("coach/review/check/", views.coach_review_check, name="coach_review_check"),
    path("drive/connect/", views.drive_connect, name="drive_connect"),
    path("drive/callback/", views.drive_callback, name="drive_callback"),
    path("drive/disconnect/", views.drive_disconnect, name="drive_disconnect"),
]
