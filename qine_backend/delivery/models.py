from django.db import models
from django.conf import settings
import uuid


class DeliveryAssignment(models.Model):
    STATUS_CHOICES = (
        ("pending", "Pending Assignment"),
        ("accepted", "Accepted by Driver"),
        ("picked_up", "Picked Up"),
        ("out_for_delivery", "Out for Delivery"),
        ("delivered", "Delivered"),
        ("failed", "Failed/Returned")
    )
    # A unique tracking ID for Firebase Node
    tracking_id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    vendor_order = models.OneToOneField("orders.VendorOrder", on_delete=models.CASCADE, related_name="delivery")
    delivery_person = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    status = models.CharField(max_length=32, choices=STATUS_CHOICES, default="pending")
    
    # DB snapshots for historical data, updated infrequently
    last_lat = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    last_lon = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    
    assigned_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"Delivery for {self.vendor_order} - {self.status}"
