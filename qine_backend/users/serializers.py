# users/serializers.py
import re
from django.contrib.auth import get_user_model
from djoser.serializers import UserCreateSerializer as BaseUserCreateSerializer
from djoser.serializers import UserSerializer as BaseUserSerializer
from rest_framework import serializers
from .models import CustomUser


def generate_unique_username(email):
    """
    Generates a unique username from the email by excluding the last @ and domain part,
    sanitizing special characters, and appending sequential numbers to resolve conflicts.
    """
    if not email or '@' not in email:
        from django.utils.crypto import get_random_string
        return f"user_{get_random_string(8)}"
    
    # Exclude last @ and everything after it
    base_username = email.rsplit('@', 1)[0]
    
    # Sanitize: Django username allows alphanumeric, ., _, -
    cleaned_username = re.sub(r'[^a-zA-Z0-9._-]', '', base_username)
    if not cleaned_username:
        cleaned_username = "user"
        
    UserModel = get_user_model()
    username = cleaned_username
    counter = 1
    # Django's max_length limit for username is 150 characters
    while UserModel.objects.filter(username__iexact=username).exists():
        suffix = str(counter)
        max_len = 150 - len(suffix)
        username = f"{cleaned_username[:max_len]}{suffix}"
        counter += 1
        
    return username


class UserCreateSerializer(BaseUserCreateSerializer):
    username = serializers.CharField(required=False, allow_blank=True)

    class Meta(BaseUserCreateSerializer.Meta):
        model = CustomUser
        fields = ("id", "email", "username", "password", "phone_number", "profile_image", "first_name", "last_name")

    def validate(self, attrs):
        email = attrs.get("email")
        if not attrs.get("username") and email:
            attrs["username"] = generate_unique_username(email)
        return super().validate(attrs)



class UserSerializer(BaseUserSerializer):
    """
    Enhanced User Serializer that includes company memberships.
    Used for the /api/v1/auth/users/me/ endpoint to inform the frontend
    about the user's roles across different sister companies.
    """
    memberships = serializers.SerializerMethodField()

    class Meta(BaseUserSerializer.Meta):
        model = CustomUser
        fields = (
            "id", "email", "username", "phone_number", "profile_image",
            "first_name", "last_name", "memberships",
            "average_rating", "total_reviews"
        )
        read_only_fields = ("id", "email", "memberships", "average_rating", "total_reviews")

    def get_memberships(self, obj):
        # We use SerializerMethodField to avoid circular imports with companies app
        return [
            {
                "company_id": m.company.id,
                "company_name": m.company.name,
                "company_slug": m.company.slug,
                "role": m.role,
                "is_active": m.is_active
            }
            for m in obj.company_memberships.select_related("company").all()
        ]


class UserDiscoverySerializer(serializers.ModelSerializer):
    """
    Lightweight serializer for finding users to add as staff.
    Exposes only safe, identifying information.
    """
    class Meta:
        model = CustomUser
        fields = ("id", "username", "first_name", "last_name", "email", "phone_number", "profile_image")
        read_only_fields = fields


class StaffProfileSerializer(serializers.ModelSerializer):
    """
    Serializer for Company Admins to manage their staff's basic profile info
    and their company-specific role.
    """
    role = serializers.CharField(required=False, help_text="Company-specific role (owner, admin, staff, viewer, delivery)")
    memberships = serializers.SerializerMethodField()

    class Meta:
        model = CustomUser
        fields = ("id", "first_name", "last_name", "phone_number", "profile_image", "role", "memberships")
        read_only_fields = ("id", "memberships")

    def get_memberships(self, obj):
        return [
            {
                "company_id": m.company.id,
                "company_name": m.company.name,
                "company_slug": m.company.slug,
                "role": m.role,
                "is_active": m.is_active
            }
            for m in obj.company_memberships.select_related("company").all()
        ]


class AdminUserSerializer(serializers.ModelSerializer):
    """
    Full-access serializer for Superadmins to manage any user account.
    """
    memberships = serializers.SerializerMethodField()

    class Meta:
        model = CustomUser
        fields = (
            "id", "email", "username", "phone_number", "profile_image",
            "first_name", "last_name", "is_active", "is_staff", "is_superuser",
            "date_joined", "memberships"
        )
        read_only_fields = ("id", "date_joined", "memberships")

    def get_memberships(self, obj):
        return [
            {
                "company_id": m.company.id,
                "company_name": m.company.name,
                "company_slug": m.company.slug,
                "role": m.role,
                "is_active": m.is_active
            }
            for m in obj.company_memberships.select_related("company").all()
        ]


class PasswordResetOTPRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()


class PasswordResetOTPValidateSerializer(serializers.Serializer):
    email = serializers.EmailField()
    otp = serializers.CharField(max_length=6, min_length=6)


class PasswordResetOTPConfirmSerializer(serializers.Serializer):
    email = serializers.EmailField()
    otp = serializers.CharField(max_length=6, min_length=6)
    new_password = serializers.CharField(write_only=True)

    def validate_new_password(self, value):
        from django.contrib.auth.password_validation import validate_password
        from django.core.exceptions import ValidationError as DjangoValidationError
        try:
            # Validates against AUTH_PASSWORD_VALIDATORS in settings.py
            validate_password(value)
        except DjangoValidationError as e:
            raise serializers.ValidationError(list(e.messages))
        return value

