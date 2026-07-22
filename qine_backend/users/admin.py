from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import CustomUser

class CustomUserAdmin(UserAdmin):
    model = CustomUser
    list_display = ("email", "username", "phone_number", "profile_image", "is_staff", "is_active")
    search_fields = ("email", "username", "phone_number")
    ordering = ("email",)
    
    fieldsets = UserAdmin.fieldsets + (
        (None, {"fields": ("phone_number", "profile_image")}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        (None, {"fields": ("phone_number", "profile_image")}),
    )

admin.site.register(CustomUser, CustomUserAdmin)

