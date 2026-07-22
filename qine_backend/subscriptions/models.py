from django.db import models
from django.utils import timezone

class SubscriptionPlan(models.Model):
    """
    Defines the available subscription tiers.
    Tiers: Starter (Free), Basic, Professional, Business, Enterprise.
    """
    name = models.CharField(max_length=100, unique=True, help_text="e.g. Starter, Basic, Professional, Business, Enterprise")
    description = models.TextField(blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2, default=0.00, help_text="Monthly price in ETB")
    
    # Features
    can_ad_company_detail = models.BooleanField(default=True, help_text="Can show ads on company detail page")
    can_ad_companies_list = models.BooleanField(default=False, help_text="Can show ads on companies list page")
    can_ad_home_page = models.BooleanField(default=False, help_text="Can show ads on the home page")
    
    max_featured_products = models.IntegerField(default=0, help_text="Max featured products. Use -1 for unlimited.")
    
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return f"{self.name} ({self.price} ETB)"

class CompanySubscription(models.Model):
    """
    Tracks an active or past subscription for a company.
    """
    company = models.ForeignKey('companies.Company', on_delete=models.CASCADE, related_name="subscriptions")
    plan = models.ForeignKey(SubscriptionPlan, on_delete=models.PROTECT, related_name="company_subscriptions")
    
    start_date = models.DateTimeField(default=timezone.now)
    end_date = models.DateTimeField(null=True, blank=True, help_text="When the subscription expires. Null for free/lifetime plans.")
    
    is_active = models.BooleanField(default=True)
    
    # Custom Overrides for Enterprise
    custom_max_featured_products = models.IntegerField(null=True, blank=True, help_text="Overrides plan's max_featured_products if set")
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.company.name} - {self.plan.name}"

    @property
    def allowed_max_featured_products(self):
        if self.custom_max_featured_products is not None:
            return self.custom_max_featured_products
        return self.plan.max_featured_products

    @property
    def is_expired(self):
        """True if the subscription has passed its end_date."""
        if self.end_date is None:
            return False  # Free/lifetime plans never expire
        return timezone.now() >= self.end_date

    @property
    def days_remaining(self):
        """Number of days left on this subscription. None for free plans."""
        if self.end_date is None:
            return None  # Free/lifetime plans
        delta = self.end_date - timezone.now()
        return max(0, delta.days)

class SubscriptionPayment(models.Model):
    """
    Tracks Chapa payments for subscriptions.
    """
    company = models.ForeignKey('companies.Company', on_delete=models.CASCADE, related_name="subscription_payments")
    plan = models.ForeignKey(SubscriptionPlan, on_delete=models.SET_NULL, null=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    tx_ref = models.CharField(max_length=100, unique=True, help_text="Chapa transaction reference")
    status = models.CharField(max_length=20, default="pending", help_text="pending, success, failed")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.tx_ref} - {self.status}"


from django.db.models.signals import post_save
from django.dispatch import receiver

@receiver(post_save, sender='companies.Company')
def provision_free_subscription(sender, instance, created, **kwargs):
    """
    Automatically provision a free subscription plan (if one exists) 
    whenever a new Company is created.
    """
    if created:
        # Find the first active free plan (price=0)
        free_plan = SubscriptionPlan.objects.filter(price=0, is_active=True).first()
        if free_plan:
            CompanySubscription.objects.get_or_create(
                company=instance,
                defaults={"plan": free_plan, "is_active": True}
            )
