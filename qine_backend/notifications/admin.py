# notifications/admin.py
from django.contrib import admin

from .models import Device, Notification


@admin.register(Device)
class DeviceAdmin(admin.ModelAdmin):
    list_display = ("user", "app", "platform", "is_active", "last_seen_at")
    list_filter = ("app", "platform", "is_active")
    search_fields = ("user__username", "user__email", "fcm_token")


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = (
        "event", "recipient", "target_app", "delivery_status",
        "attempts", "created_at", "sent_at",
    )
    list_filter = ("delivery_status", "target_app", "event")
    search_fields = ("recipient__username", "recipient__email", "event")
    readonly_fields = ("created_at", "updated_at", "sent_at")
