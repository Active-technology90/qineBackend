# payments/serializers.py
from rest_framework import serializers
from .models import Payout, BankPaymentInfo, BankTransferReceipt
from orders.serializers import VendorOrderSerializer

class PayoutSerializer(serializers.ModelSerializer):
    company_name = serializers.ReadOnlyField(source="company.name")
    company_slug = serializers.ReadOnlyField(source="company.slug")
    company_logo = serializers.ImageField(source="company.logo", read_only=True)
    vendor_order_details = VendorOrderSerializer(source='vendor_order', read_only=True)

    class Meta:
        model = Payout
        fields = [
            "id", "vendor_order", "company_name", "company_slug", "company_logo",
            "gross_amount", "platform_fee", "net_amount",
            "status", "scheduled_at", "paid_at", "reference", "vendor_order_details"
        ]
        read_only_fields = ["id", "vendor_order", "gross_amount", "platform_fee", "net_amount", "scheduled_at", "paid_at"]


class BankPaymentInfoSerializer(serializers.ModelSerializer):
    class Meta:
        model = BankPaymentInfo
        fields = ["id", "bank_name", "account_name", "account_number", "logo", "order"]


class BankTransferReceiptSerializer(serializers.ModelSerializer):
    customer_name = serializers.ReadOnlyField(source="master_order.user.username")
    order_total = serializers.ReadOnlyField(source="master_order.total_amount")
    receipt_history = serializers.SerializerMethodField()

    class Meta:
        model = BankTransferReceipt
        fields = [
            "id", "master_order", "customer_name", "order_total",
            "bank_info", "bank_name", "receipt_image", 
            "amount", "status", "admin_notes", "uploaded_at", "receipt_history"
        ]
        read_only_fields = ["id", "uploaded_at"]

    def get_receipt_history(self, obj):
        """Fetch other bank transfer receipts uploaded for the same master order (history)."""
        receipts = obj.master_order.receipts.exclude(id=obj.id).order_by("-uploaded_at")
        request = self.context.get("request")
        
        history = []
        for receipt in receipts:
            image_url = receipt.receipt_image.url if receipt.receipt_image else None
            if image_url and request:
                image_url = request.build_absolute_uri(image_url)
                
            history.append({
                "id": receipt.id,
                "status": receipt.status,
                "receipt_image": image_url,
                "bank_name": receipt.bank_name,
                "amount": str(receipt.amount),
                "uploaded_at": receipt.uploaded_at,
                "admin_notes": receipt.admin_notes,
                "reviewed_at": receipt.reviewed_at,
            })
        return history

    def validate_status(self, value):
        """
        Explicitly ensure only staff/admins can change the status.
        """
        request = self.context.get("request")
        if not request or not request.user:
            raise serializers.ValidationError("Authentication required.")

        # If the status is being changed, check permissions
        if self.instance and self.instance.status != value:
            from companies.models import CompanyUser
            
            is_super = request.user.is_superuser
            is_staff = CompanyUser.objects.filter(
                user=request.user,
                role__in=["owner", "admin", "staff"]
            ).exists()

            if not (is_super or is_staff):
                raise serializers.ValidationError("Only authorized staff can change the receipt status.")
        
        return value

