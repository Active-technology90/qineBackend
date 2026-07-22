from rest_framework import serializers
from .models import VendorReview, DeliveryReview
from orders.models import VendorOrder
from companies.models import Company
from users.models import CustomUser

class VendorReviewSerializer(serializers.ModelSerializer):
    class Meta:
        model = VendorReview
        fields = ['rating', 'comment']
        extra_kwargs = {
            'rating': {'min_value': 1, 'max_value': 5, 'required': True}
        }

class DeliveryReviewSerializer(serializers.ModelSerializer):
    class Meta:
        model = DeliveryReview
        fields = ['rating', 'comment']
        extra_kwargs = {
            'rating': {'min_value': 1, 'max_value': 5, 'required': True}
        }

class DeliveryReviewListSerializer(serializers.ModelSerializer):
    """Read-only serializer used to show a driver the reviews they received."""
    customer_name = serializers.SerializerMethodField()
    customer_image = serializers.ImageField(source='customer.profile_image', read_only=True)
    order_number = serializers.ReadOnlyField(source='delivery_assignment.vendor_order_id')

    class Meta:
        model = DeliveryReview
        fields = ['id', 'rating', 'comment', 'created_at',
                  'customer_name', 'customer_image', 'order_number']

    def get_customer_name(self, obj):
        full = f"{obj.customer.first_name} {obj.customer.last_name}".strip()
        return full or obj.customer.username


class SubmitReviewSerializer(serializers.Serializer):
    vendor_order_id = serializers.IntegerField(required=True)
    vendor_rating = VendorReviewSerializer(required=False, allow_null=True)
    delivery_rating = DeliveryReviewSerializer(required=False, allow_null=True)

    def validate(self, data):
        if not data.get('vendor_rating') and not data.get('delivery_rating'):
            raise serializers.ValidationError("At least one rating (vendor or delivery) must be provided.")
        return data
