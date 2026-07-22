# notifications/models.py
from django.conf import settings
from django.db import models
from django.utils import timezone


class Device(models.Model):
    """
    A single client device/browser registered to receive push notifications.
    A user may have many devices across the three client apps.
    """
    PLATFORM_CHOICES = (
        ("android", "Android"),
        ("ios", "iOS"),
        ("web", "Web"),
    )
    APP_CHOICES = (
        ("customer", "Customer App"),
        ("delivery", "Delivery App"),
        ("admin", "Admin Dashboard"),
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="devices"
    )
    fcm_token = models.CharField(max_length=512, unique=True)
    platform = models.CharField(max_length=16, choices=PLATFORM_CHOICES)
    app = models.CharField(max_length=16, choices=APP_CHOICES)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_seen_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=["user", "app", "is_active"]),
        ]

    def __str__(self):
        return f"{self.user} [{self.app}/{self.platform}]"


class Notification(models.Model):
    """
    A single notification destined for one recipient.

    This table doubles as the **transactional outbox**: domain code creates rows
    with delivery_status="pending"; a cron-driven drain (see services.py) sends
    them via FCM and updates their status. It is also the source of truth for the
    in-app notification center (read_at), so a missed push is never lost.
    """
    DELIVERY_STATUS = (
        ("pending", "Pending"),
        ("sending", "Sending"),
        ("sent", "Sent"),
        ("failed", "Failed"),
    )
    APP_CHOICES = Device.APP_CHOICES

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications"
    )
    event = models.CharField(max_length=64, help_text="Event key, e.g. 'order.paid'")
    target_app = models.CharField(max_length=16, choices=APP_CHOICES)
    title = models.CharField(max_length=255)
    body = models.TextField()
    data = models.JSONField(default=dict, blank=True, help_text="Deep-link / payload data")
    language = models.CharField(max_length=8, default="en")

    # ── Outbox fields ──
    delivery_status = models.CharField(
        max_length=16, choices=DELIVERY_STATUS, default="pending"
    )
    attempts = models.PositiveIntegerField(default=0)
    next_attempt_at = models.DateTimeField(default=timezone.now)
    dedup_key = models.CharField(
        max_length=255, null=True, blank=True, unique=True,
        help_text="Idempotency key; a second notify() with the same key is skipped.",
    )
    sent_at = models.DateTimeField(null=True, blank=True)

    # ── In-app notification center ──
    read_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["delivery_status", "next_attempt_at"]),
            models.Index(fields=["recipient", "read_at"]),
        ]

    def __str__(self):
        return f"{self.event} -> {self.recipient} ({self.delivery_status})"
