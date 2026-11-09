from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("settings/", views.client_settings, name="client_settings"),
    path("settings/avatar/", views.client_avatar, name="client_avatar"),
    path("settings/avatar/delete/", views.client_avatar_delete, name="client_avatar_delete"),
    path("settings/notify/", views.client_notify_settings, name="client_notify_settings"),
    path("settings/password/", views.client_password, name="client_password"),
    path("coach/settings/", views.coach_settings_page, name="coach_settings_page"),
    path("coach/clients/new/", views.coach_client_create, name="coach_client_create"),
    path("coach/clients/<int:pk>/", views.coach_client_edit, name="coach_client_edit"),
    path("coach/clients/<int:pk>/reset-password/", views.coach_client_reset_password,
         name="coach_client_reset_password"),
]
