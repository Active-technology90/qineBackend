from rest_framework import serializers
from .models import SubscriptionPlan, CompanySubscription

class SubscriptionPlanSerializer(serializers.ModelSerializer):
    class Meta:
        model = SubscriptionPlan
        fields = [
            'id', 'name', 'description', 'price', 
            'can_ad_company_detail', 'can_ad_companies_list', 'can_ad_home_page',
            'max_featured_products', 'is_active'
        ]

class CompanySubscriptionSerializer(serializers.ModelSerializer):
    plan = SubscriptionPlanSerializer(read_only=True)
    allowed_max_featured_products = serializers.IntegerField(read_only=True)
    days_remaining = serializers.IntegerField(read_only=True)
    is_expired = serializers.BooleanField(read_only=True)
    
    class Meta:
        model = CompanySubscription
        fields = [
            'id', 'company', 'plan', 'start_date', 'end_date', 'is_active',
            'custom_max_featured_products', 'allowed_max_featured_products',
            'days_remaining', 'is_expired'
        ]

class AdminCompanySubscriptionSerializer(CompanySubscriptionSerializer):
    company_name = serializers.CharField(source='company.name', read_only=True)
    company_slug = serializers.CharField(source='company.slug', read_only=True)
    
    class Meta(CompanySubscriptionSerializer.Meta):
        fields = CompanySubscriptionSerializer.Meta.fields + ['company_name', 'company_slug']
