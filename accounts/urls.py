from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("home/", views.client_home, name="client_home"),
    path("settings/", views.client_settings, name="client_settings"),
    path("settings/avatar/", views.client_avatar, name="client_avatar"),
    path("settings/avatar/delete/", views.client_avatar_delete, name="client_avatar_delete"),
    path("settings/notify/", views.client_notify_settings, name="client_notify_settings"),
    path("settings/password/", views.client_password, name="client_password"),
    path("coach/settings/", views.coach_settings_page, name="coach_settings_page"),
    path("coach/settings/profile/", views.coach_profile_save, name="coach_profile_save"),
    path("coach/settings/profile/edit/", views.coach_profile_edit, name="coach_profile_edit"),
    path("coach/settings/avatar/", views.coach_avatar, name="coach_avatar"),
    path("coach/settings/avatar/delete/", views.coach_avatar_delete, name="coach_avatar_delete"),
    path("coach/settings/password/", views.coach_password, name="coach_password"),
    path("coach/settings/notify/", views.coach_notify_settings, name="coach_notify_settings"),
    path("coach/clients/new/", views.coach_client_create, name="coach_client_create"),
    path("coach/clients/<int:pk>/", views.coach_client_edit, name="coach_client_edit"),
    path("coach/clients/<int:pk>/card/", views.coach_client_card, name="coach_client_card"),
    path("coach/clients/<int:pk>/book/", views.coach_client_book, name="coach_client_book"),
    path("coach/clients/<int:pk>/added/", views.coach_client_added, name="coach_client_added"),
    path("coach/clients/<int:pk>/reset-password/", views.coach_client_reset_password,
         name="coach_client_reset_password"),
]
