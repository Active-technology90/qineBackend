from rest_framework import serializers
from .models import DeliveryAssignment
from companies.models import CompanyUser
from orders.serializers import VendorOrderSerializer

class DeliveryAssignmentSerializer(serializers.ModelSerializer):
    # Full vendor order details (read-only, nested)
    vendor_order_detail = VendorOrderSerializer(source='vendor_order', read_only=True)

    # Map Routing Data (Read Only)
    customer_lat = serializers.DecimalField(source='vendor_order.master.shipping_address_ref.latitude', max_digits=10, decimal_places=7, read_only=True)
    customer_lon = serializers.DecimalField(source='vendor_order.master.shipping_address_ref.longitude', max_digits=10, decimal_places=7, read_only=True)
    customer_name = serializers.ReadOnlyField(source='vendor_order.master.recipient_name')
    customer_phone = serializers.ReadOnlyField(source='vendor_order.master.shipping_phone')
    customer_email = serializers.ReadOnlyField(source='vendor_order.master.user.email')
    customer_image = serializers.ImageField(source='vendor_order.master.user.profile_image', read_only=True)
    company_name = serializers.ReadOnlyField(source='vendor_order.company.name')
    company_address = serializers.ReadOnlyField(source='vendor_order.company.address')

    class Meta:
        model = DeliveryAssignment
        fields = [
            'id', 
            'tracking_id', 
            'vendor_order',          # ID (used for write/create)
            'vendor_order_detail',   # Full nested details (read-only)
            'delivery_person', 
            'status', 
            'last_lat', 
            'last_lon', 
            'assigned_at', 
            'completed_at',
            # Nested Routing Data
            'customer_lat',
            'customer_lon',
            'customer_name',
            'customer_phone',
            'customer_email',
            'customer_image',
            'company_name',
            'company_address'
        ]
        read_only_fields = ['id', 'tracking_id', 'assigned_at', 'completed_at']

    def validate(self, data):
        # Determine the company based on whether we are updating or creating
        if self.instance:
            company = self.instance.vendor_order.company
        else:
            vendor_order = data.get('vendor_order')
            if not vendor_order:
                return data
            company = vendor_order.company

        request = self.context.get('request')
        if not request:
            return data

        # 1. Ensure the requesting user is Staff/Admin/Owner for the VendorOrder's company
        if not request.user.is_superuser:
            is_staff = CompanyUser.objects.filter(
                user=request.user, 
                company=company, 
                role__in=['owner', 'admin', 'staff']
            ).exists()
            if not is_staff:
                raise serializers.ValidationError("You do not have permission to assign orders for this company.")

        # 2. Check if delivery_person is being set/changed
        delivery_person = data.get('delivery_person')
        if delivery_person:
            is_valid_driver = CompanyUser.objects.filter(
                user=delivery_person,
                company=company,
                role='delivery',
                is_active=True
            ).exists()

            if not is_valid_driver:
                raise serializers.ValidationError(
                    {"delivery_person": f"This user is not an active delivery driver for {company.name}."}
                )

        return data
