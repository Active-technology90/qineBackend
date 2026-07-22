# companies/serializers.py
from rest_framework import serializers
from .models import Category, SubCategory, Company, CompanyUser, HeadCompany
from users.serializers import UserSerializer


class NullablePKRelatedField(serializers.PrimaryKeyRelatedField):
    """
    PrimaryKeyRelatedField that treats an empty string / "null" as None.
    Needed because multipart form submissions (admin dashboard) send "" to
    clear an optional relation rather than omitting the field.
    """
    def to_internal_value(self, data):
        if data in ("", "null", None):
            if self.allow_null:
                return None
            self.fail("null")
        return super().to_internal_value(data)


def head_company_detail(obj, context):
    """Lightweight nested representation of a company's parent head company."""
    head = getattr(obj, "head_company", None)
    if not head:
        return None
    request = context.get("request")
    logo = None
    if head.logo:
        logo = request.build_absolute_uri(head.logo.url) if request else head.logo.url
    return {
        "id": head.id,
        "name": head.name,
        "name_am": head.name_am,
        "slug": head.slug,
        "logo": logo,
    }


class HeadCompanySerializer(serializers.ModelSerializer):
    branch_count = serializers.SerializerMethodField()

    class Meta:
        model = HeadCompany
        fields = [
            "id", "name", "name_am", "slug",
            "logo", "cover_image", "is_active",
            "branch_count", "created_at",
        ]
        read_only_fields = ["created_at"]
        extra_kwargs = {"slug": {"required": False}}

    def get_branch_count(self, obj):
        return obj.branches.count()


class SubCategorySerializer(serializers.ModelSerializer):
    company_count = serializers.SerializerMethodField()

    class Meta:
        model = SubCategory
        fields = [
            "id", "category", "name", "name_am", "slug",
            "item_code", "description", "icon", "order",
            "is_active", "company_count",
        ]

    def get_company_count(self, obj):
        return obj.companies.filter(is_active=True).count()


class CategorySerializer(serializers.ModelSerializer):
    subcategories = SubCategorySerializer(many=True, read_only=True)
    company_count = serializers.SerializerMethodField()

    class Meta:
        model = Category
        fields = [
            "id", "name", "name_am", "slug", "code",
            "description", "description_am", "icon", "order",
            "is_active", "subcategories", "company_count",
        ]

    def get_company_count(self, obj):
        return Company.objects.filter(category=obj, is_active=True).count()


class CategoryListSerializer(serializers.ModelSerializer):
    """Lightweight serializer for list views (no nested subcategories)."""
    company_count = serializers.SerializerMethodField()

    class Meta:
        model = Category
        fields = [
            "id", "name", "name_am", "slug", "code",
            "icon", "order", "is_active", "company_count",
        ]

    def get_company_count(self, obj):
        return Company.objects.filter(category=obj, is_active=True).count()


class CompanySerializer(serializers.ModelSerializer):
    category_name = serializers.ReadOnlyField(source="category.name")
    sub_category_name = serializers.ReadOnlyField(source="sub_category.name")
    head_company = NullablePKRelatedField(
        queryset=HeadCompany.objects.all(), allow_null=True, required=False
    )
    head_company_detail = serializers.SerializerMethodField()

    class Meta:
        model = Company
        fields = [
            "id", "name", "name_am", "slug",
            "logo", "cover_image",
            "head_company", "head_company_detail",
            "category", "category_name",
            "sub_category", "sub_category_name",
            "business_type",
            "description", "description_am",
            "contact_phone", "contact_email", "address",
            "chapa_sub_account_id", # Financial
            "minimum_order_total",
            "latitude", "longitude", "delivery_fee_per_km", # Delivery Settings
            "theme_primary", "theme_dark", "theme_light", # Dashboard Theme
            "tin_number", "vat_registration_number", "tax_type", # Compliance
            "is_active", "is_featured",
            "created_at",
        ]
        read_only_fields = ["created_at"]

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        user = request.user if request else None

        # Financial fields are Read-Only for everyone except Owners and Superadmins.
        financial_fields = [
            "chapa_sub_account_id", "tin_number", 
            "vat_registration_number", "tax_type"
        ]
        # Admin-only settings fields can be edited by owner/admin/superuser.
        admin_settings_fields = [
            "minimum_order_total", "delivery_fee_per_km", "latitude", "longitude",
            "theme_primary", "theme_dark", "theme_light"
        ]

        if user and user.is_authenticated:
            from .models import CompanyUser
            company = self.instance
            is_owner = False
            is_admin = False
            if company and not user.is_superuser:
                is_owner = CompanyUser.objects.filter(
                    company=company, user=user, role="owner"
                ).exists()
                is_admin = CompanyUser.objects.filter(
                    company=company, user=user, role="admin"
                ).exists()

            if not (user.is_superuser or is_owner):
                for field_name in financial_fields:
                    if field_name in fields:
                        fields[field_name].read_only = True
            if not (user.is_superuser or is_owner or is_admin):
                for field_name in admin_settings_fields:
                    if field_name in fields:
                        fields[field_name].read_only = True

            # Assigning a branch to a head company is a superuser-only decision.
            if not user.is_superuser and "head_company" in fields:
                fields["head_company"].read_only = True

        return fields

    def get_head_company_detail(self, obj):
        return head_company_detail(obj, self.context)


class CompanyListSerializer(serializers.ModelSerializer):
    """Lightweight serializer for list views."""
    category_name = serializers.ReadOnlyField(source="category.name")
    sub_category_name = serializers.ReadOnlyField(source="sub_category.name")
    head_company = NullablePKRelatedField(
        queryset=HeadCompany.objects.all(), allow_null=True, required=False
    )
    head_company_detail = serializers.SerializerMethodField()

    class Meta:
        model = Company
        fields = [
            "id", "name", "name_am", "slug", "logo", "cover_image",
            "head_company", "head_company_detail",
            "category", "category_name",
            "sub_category", "sub_category_name",
            "business_type", "minimum_order_total", "is_active", "is_featured",
            "address", "latitude", "longitude",
            "theme_primary", "theme_dark", "theme_light",
        ]

    def get_head_company_detail(self, obj):
        return head_company_detail(obj, self.context)


class CompanyMinimumOrderSerializer(serializers.ModelSerializer):
    class Meta:
        model = Company
        fields = ["id", "name", "slug", "minimum_order_total"]


class CompanyUserSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(write_only=True, required=False)
    user = UserSerializer(read_only=True)
    company = CompanyListSerializer(read_only=True)

    class Meta:
        model = CompanyUser
        fields = ["id", "user", "email", "company", "role", "is_active"]

    def create(self, validated_data):
        email = validated_data.pop("email", None)
        if email:
            from users.models import CustomUser
            user = CustomUser.objects.filter(email=email).first()
            if not user:
                raise serializers.ValidationError({"email": "User with this email does not exist."})
            validated_data["user"] = user
        
        return super().create(validated_data)


class CompanyStaffOnboardSerializer(serializers.Serializer):
    """
    Handles atomic creation of a CustomUser and their CompanyUser membership.
    Used for administrative onboarding of drivers/staff.
    """
    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150)
    email = serializers.EmailField()
    # Optional: if omitted, we use `email` as username.
    # When provided, allow regular username format.
    username = serializers.CharField(max_length=150, required=False)
    phone_number = serializers.CharField(max_length=20, required=False)
    password = serializers.CharField(write_only=True)
    role = serializers.ChoiceField(choices=CompanyUser.ROLE_CHOICES, default="staff")

    def create(self, validated_data):
        from users.models import CustomUser
        from django.db import transaction

        email = validated_data["email"]
        username = validated_data.get("username") or email
        password = validated_data["password"]
        role = validated_data["role"]
        company = self.context["company"]

        if CustomUser.objects.filter(email=email).exists():
            raise serializers.ValidationError({"email": "A user with this email already exists."})
        if CustomUser.objects.filter(username=username).exists():
            raise serializers.ValidationError({"username": "A user with this username already exists."})

        with transaction.atomic():
            # 1. Create the user
            user = CustomUser.objects.create_user(
                username=username,
                email=email,
                password=password,
                first_name=validated_data["first_name"],
                last_name=validated_data["last_name"],
                phone_number=validated_data.get("phone_number"),
            )

            # 2. Create the company membership
            membership = CompanyUser.objects.create(
                user=user,
                company=company,
                role=role
            )

        return membership
