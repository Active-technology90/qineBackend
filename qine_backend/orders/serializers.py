# orders/serializers.py
from decimal import Decimal
from rest_framework import serializers
from .models import MasterOrder, VendorOrder, OrderItem, TaxInvoice, ShippingAddress
from cart.models import Cart
from companies.serializers import CompanyListSerializer


class ShippingAddressSerializer(serializers.ModelSerializer):
    class Meta:
        model = ShippingAddress
        fields = [
            "id", "recipient_name", "phone_number",
            "city", "sub_city", "woreda", "house_number",
            "latitude", "longitude",
            "is_default", "created_at"
        ]
        read_only_fields = ["id", "created_at"]


class CheckoutSerializer(serializers.Serializer):
    """Validates checkout data with payment method and vendor count rules."""
    cart_id = serializers.IntegerField()

    # Payment & Fulfillment
    payment_method = serializers.ChoiceField(
        choices=["chapa", "bank_transfer", "cod"],
        default="chapa"
    )
    fulfillment_type = serializers.ChoiceField(
        choices=["delivery", "pickup"],
        default="delivery"
    )

    # Shipping address
    shipping_address_id = serializers.IntegerField(required=False)

    # Raw shipping fields if not using a saved ID
    recipient_name = serializers.CharField(max_length=255, required=False)
    recipient_phone = serializers.CharField(max_length=20, required=False)
    shipping_address_text = serializers.CharField(required=False)

    def validate_cart_id(self, value):
        try:
            cart = Cart.objects.prefetch_related("items__company_product__company").get(id=value)
        except Cart.DoesNotExist:
            raise serializers.ValidationError("Cart does not exist.")
        request = self.context.get("request")
        if request and cart.user != request.user:
            raise serializers.ValidationError("This cart does not belong to you.")
        if not cart.items.exists():
            raise serializers.ValidationError("Cart is empty.")
        return value

    def validate_shipping_address_id(self, value):
        request = self.context.get("request")
        if request and not ShippingAddress.objects.filter(id=value, user=request.user).exists():
            raise serializers.ValidationError("This shipping address does not exist or does not belong to you.")
        return value

    def validate(self, data):
        # ── Multi-vendor validation: only Chapa allowed ──
        payment_method = data.get("payment_method", "chapa")
        cart = Cart.objects.prefetch_related("items__company_product__company").get(id=data["cart_id"])
        vendor_ids = set(item.company_product.company_id for item in cart.items.all())
        if len(vendor_ids) > 1 and payment_method in ("bank_transfer", "cod"):
            raise serializers.ValidationError(
                "Multi-vendor orders must use Chapa payment. "
                "Bank transfer and COD are only available for single-vendor orders."
            )

        # ── Company-level minimum order enforcement (per vendor company) ──
        vendor_totals = {}
        for item in cart.items.all():
            company = item.company_product.company
            item_subtotal = Decimal(item.company_product.price) * item.qty
            item_tax = (item_subtotal * company.tax_rate / Decimal("100")).quantize(Decimal("0.01"))
            item_total = item_subtotal + item_tax
            vendor_totals.setdefault(company.id, {"company": company, "total": Decimal("0.00")})
            vendor_totals[company.id]["total"] += item_total

        violations = []
        for entry in vendor_totals.values():
            company = entry["company"]
            total = entry["total"].quantize(Decimal("0.01"))
            minimum = (company.minimum_order_total or Decimal("0.00")).quantize(Decimal("0.01"))
            if minimum > Decimal("0.00") and total < minimum:
                violations.append(
                    f"{company.name}: minimum is {minimum} ETB, cart total is {total} ETB"
                )

        if violations:
            raise serializers.ValidationError({
                "detail": "Minimum order total not met for one or more companies.",
                "minimum_order_violations": violations,
            })

        # ── Shipping address validation (delivery only) ──
        fulfillment = data.get("fulfillment_type", "delivery")
        if fulfillment == "delivery":
            if not data.get("shipping_address_id") and not data.get("shipping_address_text"):
                raise serializers.ValidationError("Please provide a shipping address for delivery.")
            if not data.get("shipping_address_id") and (not data.get("recipient_name") or not data.get("recipient_phone")):
                raise serializers.ValidationError("Recipient name and phone are required for new addresses.")
        return data


class OrderItemSerializer(serializers.ModelSerializer):
    """A single item inside a VendorOrder (snapshot of product at purchase time)."""
    subtotal = serializers.SerializerMethodField()
    line_total = serializers.SerializerMethodField()
    company_name = serializers.ReadOnlyField(source="product_reference.company.name")
    product_image = serializers.SerializerMethodField()

    class Meta:
        model = OrderItem
        fields = [
            "id", "title", "sku",
            "unit_price", "qty",
            "subtotal",           # pre-tax line total
            "tax_rate", "tax_amount",
            "line_total",         # subtotal + tax
            "company_name", "product_reference",
            "product_image",
        ]

    def get_subtotal(self, obj):
        return str(obj.subtotal())

    def get_line_total(self, obj):
        return str(obj.line_total())

    def get_product_image(self, obj):
        if not obj.product_reference:
            return None
        
        primary = obj.product_reference.images.filter(is_primary=True).first()
        if primary:
            request = self.context.get('request')
            if request:
                return request.build_absolute_uri(primary.image.url)
            return primary.image.url
        
        # Fallback to any image
        first = obj.product_reference.images.first()
        if first:
            request = self.context.get('request')
            if request:
                return request.build_absolute_uri(first.image.url)
            return first.image.url
        return None


class TaxInvoiceSerializer(serializers.ModelSerializer):
    class Meta:
        model = TaxInvoice
        fields = [
            "invoice_number", "issued_at",
            "company_name", "company_tin", "company_vat_number",
            "tax_type", "customer_name",
            "subtotal", "tax_rate", "tax_amount", "total", "currency",
            "pdf_url",
        ]


class DeliveryTrackingSerializer(serializers.Serializer):
    """Lightweight read-only serializer for embedding delivery info in order responses."""
    id = serializers.IntegerField(read_only=True)
    tracking_id = serializers.UUIDField(read_only=True)
    status = serializers.CharField(read_only=True)
    delivery_person_name = serializers.SerializerMethodField()
    delivery_person_phone = serializers.SerializerMethodField()
    delivery_person_image = serializers.SerializerMethodField()
    delivery_person_rating = serializers.SerializerMethodField()
    delivery_person_total_reviews = serializers.SerializerMethodField()
    # Destination coordinates for map rendering
    customer_lat = serializers.ReadOnlyField(source='vendor_order.master.shipping_address_ref.latitude')
    customer_lon = serializers.ReadOnlyField(source='vendor_order.master.shipping_address_ref.longitude')

    def get_delivery_person_rating(self, obj):
        if obj.delivery_person:
            return f"{obj.delivery_person.average_rating:.2f}"
        return None

    def get_delivery_person_total_reviews(self, obj):
        if obj.delivery_person:
            return obj.delivery_person.total_reviews
        return None

    def get_delivery_person_name(self, obj):
        if obj.delivery_person:
            return f"{obj.delivery_person.first_name} {obj.delivery_person.last_name}".strip() or obj.delivery_person.username
        return None
    
    def get_delivery_person_phone(self, obj):
        if obj.delivery_person:
            return obj.delivery_person.phone_number
        return None

    def get_delivery_person_image(self, obj):
        if obj.delivery_person:
            request = self.context.get('request')
            if request:
                return request.build_absolute_uri(obj.delivery_person.profile_image.url) if obj.delivery_person.profile_image else None
            return obj.delivery_person.profile_image.url if obj.delivery_person.profile_image else None
        return None


class VendorOrderSerializer(serializers.ModelSerializer):
    """A vendor-specific order (child of MasterOrder)."""
    company = CompanyListSerializer(read_only=True)
    items = OrderItemSerializer(many=True, read_only=True)
    tax_invoice = TaxInvoiceSerializer(read_only=True)
    delivery = DeliveryTrackingSerializer(read_only=True, default=None)

    receipt = serializers.SerializerMethodField()
    receipt_history = serializers.SerializerMethodField()


    class Meta:
        model = VendorOrder
        fields = [
            "id", "company",
            "subtotal", "tax_amount", "delivery_fee", "amount",   # full tax breakdown
            "status", "delivery_status", "delivery_notes",
            "created_at",
            "items", "tax_invoice", "delivery", "receipt", "receipt_history",
            # Shared shipping info from MasterOrder
            "master_order_id", "recipient_name", "recipient_image", "shipping_phone", "shipping_address_text", 
            "payment_method", "payment_status", "fulfillment_type"
        ]

    master_order_id = serializers.ReadOnlyField(source="master.id")
    recipient_name = serializers.ReadOnlyField(source="master.recipient_name")
    recipient_image = serializers.ImageField(source="master.user.profile_image", read_only=True)
    shipping_phone = serializers.ReadOnlyField(source="master.shipping_phone")
    shipping_address_text = serializers.ReadOnlyField(source="master.shipping_address_text")
    payment_method = serializers.ReadOnlyField(source="master.payment_method")
    payment_status = serializers.ReadOnlyField(source="master.payment_status")
    fulfillment_type = serializers.ReadOnlyField(source="master.fulfillment_type")

    def get_receipt(self, obj):
        """Fetch the latest bank receipt if this order used bank transfer."""
        if obj.master.payment_method != "bank_transfer":
            return None
            
        receipt = obj.master.receipts.order_by("-uploaded_at").first()
        if not receipt:
            return None
            
        request = self.context.get("request")
        image_url = receipt.receipt_image.url if receipt.receipt_image else None
        if image_url and request:
            image_url = request.build_absolute_uri(image_url)
            
        return {
            "id": receipt.id,
            "status": receipt.status,
            "receipt_image": image_url,
            "bank_name": receipt.bank_name,
            "amount": str(receipt.amount),
            "uploaded_at": receipt.uploaded_at
        }

    def get_receipt_history(self, obj):
        """Fetch all bank transfer receipts uploaded for this master order (history)."""
        if obj.master.payment_method != "bank_transfer":
            return []
            
        receipts = obj.master.receipts.order_by("-uploaded_at")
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

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        user = request.user if request else None

        if user and user.is_authenticated and not user.is_superuser:
            from companies.models import CompanyUser
            # Check if self.instance is a single object (has 'company') or a queryset/list
            if hasattr(self.instance, 'company'):
                company = self.instance.company
            else:
                company = None            
            # Check if user is ONLY staff (not admin/owner)
            if company:
                is_admin_or_owner = CompanyUser.objects.filter(
                    company=company, user=user, role__in=["owner", "admin"]
                ).exists()

                if not is_admin_or_owner:
                    # Staff can ONLY change status and delivery fields. Everything else is read-only.
                    allowed_fields = ["status", "delivery_status", "delivery_notes"]
                    for field_name, field in fields.items():
                        if field_name not in allowed_fields:
                            field.read_only = True
        
        return fields


class MasterOrderSerializer(serializers.ModelSerializer):
    """The overall order placed by a customer."""
    vendor_orders = VendorOrderSerializer(many=True, read_only=True)
    vendor_count = serializers.SerializerMethodField()
    tax_total = serializers.SerializerMethodField()
    subtotal = serializers.SerializerMethodField()
    payment_status = serializers.SerializerMethodField()
    latest_receipt = serializers.SerializerMethodField()
    receipt_history = serializers.SerializerMethodField()

    class Meta:
        model = MasterOrder
        fields = [
            "id", "user", "status",
            "fulfillment_type", "payment_method",
            "payment_status", "latest_receipt", "receipt_history",
            "subtotal", "tax_total", "delivery_fee", "total_amount",
            "currency",
            "recipient_name", "shipping_phone", "shipping_address_text",
            "shipping_lat", "shipping_lon",
            "created_at", "updated_at",
            "vendor_orders", "vendor_count",
        ]
        read_only_fields = ["user", "created_at", "updated_at"]

    shipping_lat = serializers.ReadOnlyField(source="shipping_address_ref.latitude")
    shipping_lon = serializers.ReadOnlyField(source="shipping_address_ref.longitude")

    def get_latest_receipt(self, obj):
        """Show the most recent receipt for the customer's overview."""
        if obj.payment_method != "bank_transfer":
            return None
        receipt = obj.receipts.order_by("-uploaded_at").first()
        if not receipt:
            return None
        request = self.context.get("request")
        image_url = receipt.receipt_image.url if receipt.receipt_image else None
        if image_url and request:
            image_url = request.build_absolute_uri(image_url)
        return {
            "id": receipt.id,
            "status": receipt.status,
            "receipt_image": image_url,
            "bank_name": receipt.bank_name,
            "amount": str(receipt.amount),
            "uploaded_at": receipt.uploaded_at,
            "admin_notes": receipt.admin_notes,
            "reviewed_at": receipt.reviewed_at
        }

    def get_receipt_history(self, obj):
        """Fetch all bank transfer receipts uploaded for this master order (history)."""
        if obj.payment_method != "bank_transfer":
            return []
            
        receipts = obj.receipts.order_by("-uploaded_at")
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

    def get_vendor_count(self, obj):
        return obj.vendor_orders.count()

    def get_tax_total(self, obj):
        total = sum(vo.tax_amount for vo in obj.vendor_orders.all())
        return str(total)

    def get_subtotal(self, obj):
        total = sum(vo.subtotal for vo in obj.vendor_orders.all())
        return str(total)

    def get_payment_status(self, obj):
        return obj.payment_status
