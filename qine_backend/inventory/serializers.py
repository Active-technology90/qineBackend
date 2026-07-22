# inventory/serializers.py
from rest_framework import serializers
from inventory.models import InventoryReservation
from catalog.serializers import CompanyProductSerializer

class InventoryReservationSerializer(serializers.ModelSerializer):
    company_product = CompanyProductSerializer(read_only=True)

    class Meta:
        model = InventoryReservation
        fields = [
            "reservation_uuid",
            "company_product",
            "qty",
            "reserved_at",
            "expires_at",
            "committed",
            "cart",
        ]
        read_only_fields = ["reservation_uuid", "reserved_at"]
