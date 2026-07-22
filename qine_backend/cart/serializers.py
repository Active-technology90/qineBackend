# cart/serializers.py
from rest_framework import serializers
from .models import Cart, CartItem
from catalog.models import CompanyProduct


class CartItemSerializer(serializers.ModelSerializer):
    product_title = serializers.CharField(source="company_product.title", read_only=True)
    product_price = serializers.DecimalField(
        max_digits=12, decimal_places=2, source="company_product.price", read_only=True
    )
    product_stock = serializers.IntegerField(source="company_product.stock", read_only=True)
    company_name = serializers.CharField(source="company_product.company.name", read_only=True)
    company_slug = serializers.CharField(source="company_product.company.slug", read_only=True)
    company_latitude = serializers.DecimalField(source="company_product.company.latitude", max_digits=9, decimal_places=6, read_only=True)
    company_longitude = serializers.DecimalField(source="company_product.company.longitude", max_digits=9, decimal_places=6, read_only=True)
    company_delivery_fee_per_km = serializers.DecimalField(source="company_product.company.delivery_fee_per_km", max_digits=10, decimal_places=2, read_only=True)
    unit_price = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    product_image = serializers.SerializerMethodField()
    line_total = serializers.SerializerMethodField()

    class Meta:
        model = CartItem
        fields = [
            "id", "company_product",
            "product_title", "product_price", "product_stock", "product_image",
            "company_name", "company_slug",
            "company_latitude", "company_longitude", "company_delivery_fee_per_km",
            "qty", "unit_price", "line_total",
        ]

    def get_product_image(self, obj):
        primary = obj.company_product.images.filter(is_primary=True).first()
        if primary:
            request = self.context.get('request')
            if request:
                return request.build_absolute_uri(primary.image.url)
            return primary.image.url
        # Fallback to any image if no primary
        first = obj.company_product.images.first()
        if first:
            request = self.context.get('request')
            if request:
                return request.build_absolute_uri(first.image.url)
            return first.image.url
        return None

    def get_line_total(self, obj):
        return str(obj.unit_price * obj.qty)


class CartSerializer(serializers.ModelSerializer):
    items = CartItemSerializer(many=True, read_only=True)
    total = serializers.SerializerMethodField()
    item_count = serializers.SerializerMethodField()
    vendor_count = serializers.SerializerMethodField()

    class Meta:
        model = Cart
        fields = ["id", "items", "total", "item_count", "vendor_count", "updated_at"]

    def get_total(self, obj):
        return str(sum(item.unit_price * item.qty for item in obj.items.all()))

    def get_item_count(self, obj):
        return obj.items.count()

    def get_vendor_count(self, obj):
        return obj.items.values("company_product__company").distinct().count()
