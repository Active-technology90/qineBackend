# inventory/models.py
import uuid
from django.db import models
from django.utils import timezone


class InventoryReservation(models.Model):
    reservation_uuid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    company_product = models.ForeignKey(
        "catalog.CompanyProduct",
        on_delete=models.CASCADE,
        related_name="reservations"
    )
    qty = models.PositiveIntegerField()
    reserved_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    committed = models.BooleanField(default=False)
    committed_at = models.DateTimeField(null=True, blank=True)  # track commit time
    cart = models.ForeignKey(
        "cart.Cart",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reservations"
    )

    def mark_committed(self):
        """Mark reservation as permanently committed and return self."""
        self.committed = True
        self.committed_at = timezone.now()
        self.save(update_fields=["committed", "committed_at"])
        return self   # ✅ return self for chaining

    def __str__(self):
        return f"Reservation({self.reservation_uuid}) - {self.qty} of {self.company_product}"
