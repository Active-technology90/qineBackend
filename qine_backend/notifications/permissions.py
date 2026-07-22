# notifications/permissions.py
from django.conf import settings
from rest_framework.permissions import BasePermission


class HasInternalToken(BasePermission):
    """
    Guards the internal outbox-drain endpoint (the no-cron fallback trigger).
    Access requires the X-Internal-Token header to match FCM_INTERNAL_CRON_TOKEN.
    """
    def has_permission(self, request, view):
        expected = settings.FCM_CONFIG.get("INTERNAL_CRON_TOKEN")
        if not expected:
            return False
        return request.headers.get("X-Internal-Token") == expected
