# notifications/serializers.py
from rest_framework import serializers

from .models import Device, Notification


class DeviceRegisterSerializer(serializers.ModelSerializer):
    # Declared explicitly to drop the auto UniqueValidator: re-registering an
    # existing token is a valid update_or_create, not a validation error.
    fcm_token = serializers.CharField(max_length=512)

    class Meta:
        model = Device
        fields = ["fcm_token", "platform", "app", "is_active", "last_seen_at"]
        read_only_fields = ["is_active", "last_seen_at"]


class NotificationSerializer(serializers.ModelSerializer):
    is_read = serializers.SerializerMethodField()

    class Meta:
        model = Notification
        fields = ["id", "event", "title", "body", "data", "is_read", "read_at", "created_at"]

    def get_is_read(self, obj):
        return obj.read_at is not None
