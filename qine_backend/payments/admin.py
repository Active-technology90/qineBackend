# payments/admin.py
from django.contrib import admin
from django.utils import timezone
from .models import PaymentAttempt, Payout, BankPaymentInfo, BankTransferReceipt


@admin.register(PaymentAttempt)
class PaymentAttemptAdmin(admin.ModelAdmin):
    list_display = ("reference", "master_order", "gateway", "amount", "status", "created_at")
    list_filter = ("status", "gateway")
    search_fields = ("reference",)


@admin.register(Payout)
class PayoutAdmin(admin.ModelAdmin):
    list_display = ("company", "gross_amount", "platform_fee", "net_amount", "status", "scheduled_at", "paid_at")
    list_filter = ("status", "company")
    search_fields = ("reference", "company__name")


@admin.register(BankPaymentInfo)
class BankPaymentInfoAdmin(admin.ModelAdmin):
    list_display = ("bank_name", "account_name", "account_number", "is_active", "order")
    list_filter = ("is_active",)
    list_editable = ("is_active", "order")
    search_fields = ("bank_name", "account_name", "account_number")


@admin.register(BankTransferReceipt)
class BankTransferReceiptAdmin(admin.ModelAdmin):
    list_display = ("master_order", "bank_name", "amount", "status", "uploaded_at", "reviewed_at")
    list_filter = ("status", "uploaded_at")
    search_fields = ("master_order__id", "bank_name")
    readonly_fields = ("master_order", "bank_info", "bank_name", "receipt_image", "amount", "uploaded_at")
    actions = ["approve_receipts", "reject_receipts"]

    def approve_receipts(self, request, queryset):
        """Approve selected receipts and mark their single-vendor orders as paid."""
        for receipt in queryset.filter(status="pending"):
            receipt.status = "approved"
            receipt.reviewed_at = timezone.now()
            receipt.reviewed_by = request.user
            receipt.save()
            # Mark master order as paid
            master = receipt.master_order
            master.status = "paid"
            master.save(update_fields=["status"])
            # Commit inventory reservations
            for vo in master.vendor_orders.all():
                for item in vo.items.all():
                    if hasattr(item, 'reservation') and item.reservation and not item.reservation.committed:
                        item.reservation.mark_committed()
    approve_receipts.short_description = "✅ Approve receipts (mark orders paid)"

    def reject_receipts(self, request, queryset):
        """Reject selected receipts."""
        for receipt in queryset.filter(status="pending"):
            receipt.status = "rejected"
            receipt.reviewed_at = timezone.now()
            receipt.reviewed_by = request.user
            receipt.save()
    reject_receipts.short_description = "❌ Reject selected receipts"
