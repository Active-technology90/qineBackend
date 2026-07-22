# notifications/views.py
from django.conf import settings
from django.utils import timezone
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Device, Notification
from .permissions import HasInternalToken
from .serializers import DeviceRegisterSerializer, NotificationSerializer
from .services import drain_pending_notifications, notify


class DeviceView(APIView):
    """Register (POST) or deactivate (DELETE) the caller's FCM device token."""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = DeviceRegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        token = serializer.validated_data["fcm_token"]
        # A token may previously have belonged to another user on the same phone
        # (account switch) — claim it for the current user and reactivate it.
        device, _ = Device.objects.update_or_create(
            fcm_token=token,
            defaults={
                "user": request.user,
                "platform": serializer.validated_data["platform"],
                "app": serializer.validated_data["app"],
                "is_active": True,
            },
        )
        return Response(DeviceRegisterSerializer(device).data, status=status.HTTP_200_OK)

    def delete(self, request):
        token = request.data.get("fcm_token")
        if not token:
            return Response({"detail": "fcm_token is required."}, status=status.HTTP_400_BAD_REQUEST)
        Device.objects.filter(fcm_token=token, user=request.user).update(is_active=False)
        return Response(status=status.HTTP_204_NO_CONTENT)


class NotificationListView(generics.ListAPIView):
    """The in-app notification center: the caller's notifications, newest first."""
    serializer_class = NotificationSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Notification.objects.filter(recipient=self.request.user)


class UnreadCountView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        count = Notification.objects.filter(
            recipient=request.user, read_at__isnull=True
        ).count()
        return Response({"unread": count})


class MarkReadView(APIView):
    """Mark notifications read. Pass {"ids": [...]} or omit to mark all read."""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        qs = Notification.objects.filter(recipient=request.user, read_at__isnull=True)
        ids = request.data.get("ids")
        if ids:
            qs = qs.filter(id__in=ids)
        updated = qs.update(read_at=timezone.now())
        return Response({"marked_read": updated})


class TestSendView(APIView):
    """
    DEV-ONLY: queue a `test.ping` to the current user and drain it immediately,
    so a real push can be verified end-to-end without waiting for cron.
    Returns 403 unless DEBUG is on.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request):
        if not settings.DEBUG:
            return Response({"detail": "Disabled outside DEBUG."}, status=status.HTTP_403_FORBIDDEN)

        app = request.data.get("app", "admin")
        n = notify(
            "test.ping", request.user,
            context={"name": request.user.username or "there"},
            target_app=app,
        )
        summary = drain_pending_notifications()
        device_count = Device.objects.filter(
            user=request.user, app=app, is_active=True
        ).count()
        return Response({
            "notification_id": getattr(n, "id", None),
            "target_app": app,
            "active_devices_for_app": device_count,
            "drain": summary,
        })


class InternalDrainView(APIView):
    """
    Fallback trigger for the outbox when cPanel cron is unavailable: an external
    scheduler hits this with the X-Internal-Token header every minute.
    Functionally identical to the `send_pending_notifications` management command.
    """
    authentication_classes = []  # header-token guarded, not JWT
    permission_classes = [HasInternalToken]

    def post(self, request):
        return Response(drain_pending_notifications())
