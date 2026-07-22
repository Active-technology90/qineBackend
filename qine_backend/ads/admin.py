# ads/admin.py
from django.contrib import admin
from .models import Advertisement


@admin.register(Advertisement)
class AdvertisementAdmin(admin.ModelAdmin):
    list_display = ['title', 'company', 'is_active', 'target_link', 'created_at']
    list_filter = ['is_active', 'company', 'created_at']
    search_fields = ['title', 'company__name']
    readonly_fields = ['created_at', 'updated_at']
