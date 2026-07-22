# subscriptions/admin.py
from django.contrib import admin
from .models import SubscriptionPlan, CompanySubscription, SubscriptionPayment

@admin.register(SubscriptionPlan)
class SubscriptionPlanAdmin(admin.ModelAdmin):
    list_display = ('name', 'price', 'can_ad_home_page', 'max_featured_products', 'is_active')
    list_editable = ('price', 'is_active')
    search_fields = ('name',)
    list_filter = ('is_active', 'can_ad_home_page', 'can_ad_companies_list')

@admin.register(CompanySubscription)
class CompanySubscriptionAdmin(admin.ModelAdmin):
    list_display = ('company', 'plan', 'start_date', 'end_date', 'is_active')
    list_filter = ('is_active', 'plan')
    search_fields = ('company__name', 'company__slug')
    
    fieldsets = (
        (None, {
            'fields': ('company', 'plan', 'start_date', 'end_date', 'is_active')
        }),
        ('Enterprise Overrides', {
            'fields': ('custom_max_featured_products',),
            'description': 'Use this to manually override the subscription plan limits for a specific company.'
        }),
    )

@admin.register(SubscriptionPayment)
class SubscriptionPaymentAdmin(admin.ModelAdmin):
    list_display = ('tx_ref', 'company', 'plan', 'amount', 'status', 'created_at')
    list_filter = ('status', 'created_at')
    search_fields = ('tx_ref', 'company__name')
    readonly_fields = ('tx_ref', 'company', 'plan', 'amount', 'status', 'created_at', 'updated_at')

    # Make this a strict read-only audit log
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
