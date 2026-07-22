# payments/models.py
from django.db import models
from django.conf import settings


class PaymentAttempt(models.Model):
    """Tracks each payment attempt for a master order."""
    STATUS = (
        ("initiated", "Initiated"),
        ("success", "Success"),
        ("failed", "Failed"),
        ("refunded", "Refunded"),
    )
    master_order = models.ForeignKey(
        "orders.MasterOrder", on_delete=models.CASCADE, related_name="payments"
    )
    gateway = models.CharField(max_length=64)
    reference = models.CharField(max_length=255, unique=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(max_length=32, choices=STATUS, default="initiated")
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Payment({self.gateway}) {self.reference} — {self.amount} ({self.status})"


class Payout(models.Model):
    """
    Tracks payouts to each company from a vendor order.
    Includes platform fee calculations: gross → fee → net.
    """
    STATUS_CHOICES = (
        ("pending", "Pending"),
        ("processing", "Processing"),
        ("completed", "Completed"),
        ("failed", "Failed"),
    )
    vendor_order = models.ForeignKey(
        "orders.VendorOrder", on_delete=models.CASCADE, related_name="payouts"
    )
    company = models.ForeignKey("companies.Company", on_delete=models.CASCADE)
    gross_amount = models.DecimalField(
        max_digits=12, decimal_places=2,
        help_text="What the customer paid for this company's items"
    )
    platform_fee = models.DecimalField(
        max_digits=12, decimal_places=2, default=0,
        help_text="Qine's cut from this transaction"
    )
    net_amount = models.DecimalField(
        max_digits=12, decimal_places=2,
        help_text="What the company actually receives"
    )
    status = models.CharField(max_length=32, choices=STATUS_CHOICES, default="pending")
    chapa_transfer_id = models.CharField(max_length=255, blank=True)
    scheduled_at = models.DateTimeField()
    paid_at = models.DateTimeField(null=True, blank=True)
    reference = models.CharField(max_length=255, null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-scheduled_at"]

    def __str__(self):
        return f"Payout {self.company.slug} — net {self.net_amount} ETB"


class BankPaymentInfo(models.Model):
    """
    Bank accounts managed by the superadmin.
    Displayed to customers on the bank transfer screen (single-vendor orders only).
    """
    bank_name = models.CharField(max_length=100)
    account_name = models.CharField(max_length=200)
    account_number = models.CharField(max_length=50)
    logo = models.ImageField(upload_to="banks/logos/", blank=True)
    is_active = models.BooleanField(default=True)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order"]
        verbose_name = "Bank Payment Info"
        verbose_name_plural = "Bank Payment Info"

    def __str__(self):
        return f"{self.bank_name} — {self.account_number}"


class BankTransferReceipt(models.Model):
    """
    Receipt uploaded by the customer for a bank transfer payment.
    Only allowed for single-vendor orders.
    Requires superadmin approval to mark the order as paid.
    """
    STATUS = (
        ("pending", "Pending Review"),
        ("approved", "Approved"),
        ("rejected", "Rejected"),
    )
    master_order = models.ForeignKey(
        "orders.MasterOrder", on_delete=models.CASCADE, related_name="receipts"
    )
    bank_info = models.ForeignKey(BankPaymentInfo, on_delete=models.SET_NULL, null=True)
    bank_name = models.CharField(max_length=100)
    receipt_image = models.ImageField(upload_to="receipts/%Y/%m/")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(max_length=32, choices=STATUS, default="pending")
    admin_notes = models.TextField(blank=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="reviewed_receipts"
    )

    def __str__(self):
        return f"Receipt for Order #{self.master_order.id} via {self.bank_name}"

