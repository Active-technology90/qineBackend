# orders/models.py
from decimal import Decimal
from django.db import models
from django.conf import settings


class ShippingAddress(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="shipping_addresses")
    recipient_name = models.CharField(max_length=255)
    phone_number = models.CharField(max_length=20)
    city = models.CharField(max_length=100, default="Addis Ababa")
    sub_city = models.CharField(max_length=100, blank=True)
    woreda = models.CharField(max_length=100, blank=True)
    house_number = models.CharField(max_length=100, blank=True)
    latitude = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    longitude = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    is_default = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.recipient_name} - {self.phone_number} ({self.city})"


class MasterOrder(models.Model):
    STATUS_CHOICES = (
        ("pending", "Pending"),
        ("paid", "Paid"),
        ("payment_failed", "Payment Failed"),
        ("cancelled", "Cancelled"),
        ("refunded", "Refunded"),
    )
    FULFILLMENT_CHOICES = (
        ("delivery", "Delivery"),
        ("pickup", "Self Pickup"),
    )
    PAYMENT_METHOD_CHOICES = (
        ("chapa", "Chapa"),
        ("bank_transfer", "Bank Transfer"),
        ("cod", "Cash on Delivery"),
    )
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)

    # Fulfillment
    fulfillment_type = models.CharField(max_length=16, choices=FULFILLMENT_CHOICES, default="delivery")

    # Payment method chosen by customer
    payment_method = models.CharField(max_length=32, choices=PAYMENT_METHOD_CHOICES, default="chapa")

    # Shipping Information
    recipient_name = models.CharField(max_length=255, blank=True)
    shipping_phone = models.CharField(max_length=20, blank=True)
    shipping_address_text = models.TextField(blank=True)  # Snapshot for history
    shipping_address_ref = models.ForeignKey(
        ShippingAddress, null=True, blank=True, on_delete=models.SET_NULL
    )
    
    total_amount = models.DecimalField(max_digits=12, decimal_places=2)   # includes tax and delivery fee
    delivery_fee = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
        help_text="Total calculated delivery fee for the entire order",
    )
    currency = models.CharField(max_length=8, default="ETB")
    status = models.CharField(max_length=32, choices=STATUS_CHOICES, default="pending")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"MasterOrder({self.id}) - {self.user} - {self.total_amount} {self.currency}"

    @property
    def payment_status(self):
        """
        Derive a user-friendly payment status based on MasterOrder status,
        PaymentAttempts, or BankTransferReceipts.
        """
        if self.status == "paid":
            return "Paid"
        
        if self.status == "cancelled":
            return "Cancelled"
        
        if self.status == "refunded":
            return "Refunded"

        if self.status == "pending":
            if self.payment_method == "cod":
                return "Pay on Delivery"
            
            if self.payment_method == "bank_transfer":
                # Check for uploaded receipts
                latest_receipt = self.receipts.order_by("-uploaded_at").first()
                if latest_receipt:
                    if latest_receipt.status == "pending":
                        return "Verifying Receipt"
                    elif latest_receipt.status == "rejected":
                        return "Receipt Rejected"
                return "Awaiting Bank Transfer"
            
            if self.payment_method == "chapa":
                # Check for payment attempts
                latest_attempt = self.payments.order_by("-created_at").first()
                if latest_attempt:
                    if latest_attempt.status == "failed":
                        return "Payment Failed"
                    elif latest_attempt.status == "initiated":
                        return "Checkout Initiated"
                return "Awaiting Payment"
        
        return self.status.title()


class VendorOrder(models.Model):
    STATUS_CHOICES = (
        ("pending", "Pending"),
        ("confirmed", "Confirmed"),
        ("processing", "Processing"),
        ("shipped", "Shipped"),
        ("fulfilled", "Fulfilled"),
        ("cancelled", "Cancelled"),
        ("disputed", "Disputed"),
    )
    master = models.ForeignKey(MasterOrder, related_name="vendor_orders", on_delete=models.CASCADE)
    company = models.ForeignKey("companies.Company", on_delete=models.CASCADE)
    subtotal = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))  # pre-tax
    tax_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))  # total tax
    amount = models.DecimalField(max_digits=12, decimal_places=2)   # subtotal + tax (what customer paid)
    delivery_fee = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
        help_text="Calculated delivery fee for this vendor order",
    )
    status = models.CharField(max_length=32, choices=STATUS_CHOICES, default="pending")
    
    # Delivery/Fulfillment
    DELIVERY_STATUS = (
        ("pending", "Pending"),
        ("shipped", "Out for Delivery"),
        ("delivered", "Delivered"),
        ("failed", "Delivery Failed"),
    )
    delivery_status = models.CharField(max_length=32, choices=DELIVERY_STATUS, default="pending")
    delivery_notes = models.TextField(blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"VendorOrder({self.id}) - {self.company.slug} - {self.amount}"

    def save(self, *args, **kwargs):
        if self.pk:
            old = VendorOrder.objects.get(pk=self.pk)
            if old.status != 'fulfilled' and self.status == 'fulfilled':
                # Increment company order count
                self.company.completed_orders_count += 1
                self.company.save(update_fields=['completed_orders_count'])
                
                # Increment product sales count
                for item in self.items.all():
                    if item.product_reference:
                        item.product_reference.sales_count += item.qty
                        item.product_reference.save(update_fields=['sales_count'])
        super().save(*args, **kwargs)


class OrderItem(models.Model):
    vendor_order = models.ForeignKey(
        VendorOrder, related_name="items", on_delete=models.CASCADE
    )
    title = models.CharField(max_length=300)           # snapshot of product title
    sku = models.CharField(max_length=64)              # snapshot of SKU
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)  # pre-tax unit price
    qty = models.PositiveIntegerField()
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=0)   # e.g. 15.00 = 15%
    tax_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))  # tax for this line
    product_reference = models.ForeignKey(
        "catalog.CompanyProduct", null=True, blank=True, on_delete=models.SET_NULL
    )
    reservation = models.OneToOneField(
        "inventory.InventoryReservation",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="order_item",
    )

    def subtotal(self):
        """Pre-tax line total."""
        if self.unit_price is None or self.qty is None:
            return Decimal("0.00")
        return self.unit_price * self.qty

    def line_total(self):
        """Total including tax."""
        subtot = self.subtotal()
        tax = self.tax_amount if self.tax_amount is not None else Decimal("0.00")
        return subtot + tax

    def __str__(self):
        return f"{self.qty} x {self.title} @ {self.unit_price} (tax: {self.tax_amount})"


class TaxInvoice(models.Model):
    """
    Tax invoice generated per VendorOrder after successful payment.
    Compliant with ERCA (Ethiopian Revenue and Customs Authority) requirements.
    """
    vendor_order = models.OneToOneField(
        VendorOrder, on_delete=models.CASCADE, related_name="tax_invoice"
    )
    # Sequential invoice number: QINE-2026-00001
    invoice_number = models.CharField(max_length=50, unique=True)
    issued_at = models.DateTimeField(auto_now_add=True)

    # Seller snapshot (captured at invoice time, not FK)
    company_name = models.CharField(max_length=200)
    company_tin = models.CharField(max_length=20, blank=True)
    company_vat_number = models.CharField(max_length=50, blank=True)
    company_address = models.TextField(blank=True)
    tax_type = models.CharField(max_length=30)    # vat / turnover_goods / turnover_services / none

    # Buyer snapshot
    customer_name = models.CharField(max_length=200, blank=True)

    # Amounts
    subtotal = models.DecimalField(max_digits=12, decimal_places=2)   # pre-tax
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2)    # e.g. 15.00
    tax_amount = models.DecimalField(max_digits=12, decimal_places=2)
    total = models.DecimalField(max_digits=12, decimal_places=2)      # subtotal + tax
    currency = models.CharField(max_length=8, default="ETB")

    # PDF invoice file (generated by Celery task in V2)
    pdf_url = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ["-issued_at"]

    def __str__(self):
        return f"Invoice {self.invoice_number} — {self.company_name}"
