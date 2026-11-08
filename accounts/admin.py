from django.contrib import admin

from .models import ClientProfile, User


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ("phone", "last_name", "first_name", "role", "is_active")
    search_fields = ("phone", "last_name", "first_name")
    exclude = ("password",)


admin.site.register(ClientProfile)
