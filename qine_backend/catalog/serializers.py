# catalog/serializers.py
from rest_framework import serializers
from .models import GlobalProduct, CompanyProduct, ProductImage
from companies.serializers import CompanyListSerializer


class ProductImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductImage
        fields = ["id", "image", "alt_text", "order", "is_primary"]


class GlobalProductSerializer(serializers.ModelSerializer):
    """Base catalog entry that represents a unique product globally."""
    category_name = serializers.ReadOnlyField(source="category.name")
    sub_category_name = serializers.ReadOnlyField(source="sub_category.name")
    seller_count = serializers.SerializerMethodField()

    class Meta:
        model = GlobalProduct
        fields = [
            "id", "name", "name_am",
            "description", "description_am",
            "category", "category_name",
            "sub_category", "sub_category_name",
            "seller_count",
            "created_at", "updated_at",
        ]

    def get_seller_count(self, obj):
        return obj.company_listings.filter(is_active=True).count()


class CompanyProductSerializer(serializers.ModelSerializer):
    """A company's specific product listing (what customers browse and buy)."""
    company = CompanyListSerializer(read_only=True)
    global_product = serializers.PrimaryKeyRelatedField(
        queryset=GlobalProduct.objects.all(),
        required=False,
        allow_null=True,
    )
    images = ProductImageSerializer(many=True, read_only=True)
    primary_image = serializers.SerializerMethodField()

    class Meta:
        model = CompanyProduct
        fields = [
            "id", "company", "global_product",
            "sku", "title", "title_am",
            "description", "description_am",
            "price", "compare_at_price", "currency",
            "stock", "unit",
            "attributes",
            "is_active", "is_featured",
            "average_rating", "total_reviews",
            "images", "primary_image",
            "created_at", "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at", "average_rating", "total_reviews"]

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        user = request.user if request else None

        if user and user.is_authenticated and not user.is_superuser:
            from companies.models import CompanyUser
            company = self.instance.company if self.instance else None
            
            # Check if user is ONLY staff (not admin/owner)
            if company:
                is_admin_or_owner = CompanyUser.objects.filter(
                    company=company, user=user, role__in=["owner", "admin"]
                ).exists()

                if not is_admin_or_owner:
                    # Warehouse Staff can ONLY change 'stock'. Everything else is read-only.
                    for field_name, field in fields.items():
                        if field_name != "stock":
                            field.read_only = True
        
        return fields

    def get_primary_image(self, obj):
        img = obj.images.filter(is_primary=True).first()
        if img:
            return ProductImageSerializer(img).data
        img = obj.images.first()
        if img:
            return ProductImageSerializer(img).data
        return None


class CompanyProductListSerializer(serializers.ModelSerializer):
    """Lightweight serializer for product list views (no nested company)."""
    company_name = serializers.ReadOnlyField(source="company.name")
    company_slug = serializers.ReadOnlyField(source="company.slug")
    primary_image = serializers.SerializerMethodField()

    class Meta:
        model = CompanyProduct
        fields = [
            "id", "company", "company_name", "company_slug",
            "global_product",
            "sku", "title", "title_am",
            "price", "compare_at_price", "currency",
            "stock", "unit",
            "is_active", "is_featured",
            "average_rating", "total_reviews",
            "primary_image",
        ]

    def get_primary_image(self, obj):
        img = obj.images.filter(is_primary=True).first()
        if not img:
            img = obj.images.first()
        if img:
            request = self.context.get("request")
            if request:
                return request.build_absolute_uri(img.image.url)
            return img.image.url
        return None
