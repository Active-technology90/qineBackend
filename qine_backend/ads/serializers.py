# ads/serializers.py
from rest_framework import serializers
from .models import Advertisement


class AdvertisementSerializer(serializers.ModelSerializer):
    """Full serializer for superadmin CRUD operations."""

    class Meta:
        model = Advertisement
        fields = [
            'id', 'title', 'image', 'target_link',
            'target_pages', 'is_active', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']


class AdvertisementPublicSerializer(serializers.ModelSerializer):
    """Read-only serializer for public (mobile) consumption."""

    class Meta:
        model = Advertisement
        fields = ['id', 'title', 'image', 'target_link', 'target_pages']
