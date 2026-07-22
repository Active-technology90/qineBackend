from django.contrib import admin
from .models import InventoryReservation

@admin.register(InventoryReservation)
class InventoryReservationAdmin(admin.ModelAdmin):
    list_display = ("reservation_uuid", "company_product", "qty", "expires_at", "committed")
    list_filter = ("committed", "company_product__company")
    search_fields = ("reservation_uuid", "company_product__title")
