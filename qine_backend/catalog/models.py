# catalog/models.py
from django.db import models


class GlobalProduct(models.Model):
    """
    A product concept that may be sold by multiple sister companies.
    Example: "Premium White Flour" can be sold by Hawlet and Alfan at different prices.
    """
    category = models.ForeignKey(
        "companies.Category", on_delete=models.SET_NULL,
        null=True, blank=True, related_name="global_products"
    )
    sub_category = models.ForeignKey(
        "companies.SubCategory", on_delete=models.SET_NULL,
        null=True, blank=True, related_name="global_products"
    )
    name = models.CharField(max_length=300, help_text="Canonical product name in English")
    name_am = models.CharField(max_length=300, blank=True, help_text="Amharic name")
    description = models.TextField(blank=True)
    description_am = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class CompanyProduct(models.Model):
    """
    A specific company's listing of a product with their own pricing, stock, and branding.
    This is what customers actually buy — always tied to a specific company.
    """
    company = models.ForeignKey(
        "companies.Company", on_delete=models.CASCADE, related_name="products"
    )
    global_product = models.ForeignKey(
        GlobalProduct, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="company_listings",
        help_text="Link to global product for cross-company price comparison"
    )
    sku = models.CharField(max_length=64, db_index=True)
    title = models.CharField(max_length=300)
    title_am = models.CharField(max_length=300, blank=True)
    description = models.TextField(blank=True)
    description_am = models.TextField(blank=True)
    price = models.DecimalField(max_digits=12, decimal_places=2)
    compare_at_price = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True,
        help_text="Original price before discount (shows savings in mobile app)"
    )
    currency = models.CharField(max_length=8, default="ETB")
    stock = models.PositiveIntegerField(default=0)
    unit = models.CharField(
        max_length=32, default="piece",
        help_text="Unit of measurement: piece, kg, liter, pack, etc."
    )
    sales_count = models.PositiveIntegerField(
        default=0,
        help_text="Number of units sold. Used for Best Selling ranking."
    )
    average_rating = models.DecimalField(
        max_digits=3, decimal_places=2, default=0.00,
        help_text="Cascaded average rating from VendorReviews"
    )
    total_reviews = models.PositiveIntegerField(
        default=0,
        help_text="Total number of reviews received via cascaded VendorReviews"
    )
    attributes = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=True)
    is_featured = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=["company", "sku"]),
            models.Index(fields=["company", "is_active", "price"]),
            models.Index(fields=["is_active", "is_featured"]),
        ]
        unique_together = ("company", "sku")

    def clean(self):
        super().clean()
        if self.is_featured:
            from django.core.exceptions import ValidationError
            sub = self.company.subscriptions.filter(is_active=True).first()
            if not sub:
                raise ValidationError("Company must have an active subscription to feature products.")
            
            allowed = sub.allowed_max_featured_products
            if allowed == 0:
                raise ValidationError("Current subscription plan does not allow featured products.")
            elif allowed != -1:
                # Count current featured products
                current_count = self.company.products.filter(is_featured=True).exclude(pk=self.pk).count()
                if current_count >= allowed:
                    raise ValidationError(f"Subscription limit reached. Maximum allowed featured products is {allowed}.")

    def __str__(self):
        return f"{self.company.slug} — {self.title} ({self.sku})"


class ProductImage(models.Model):
    """
    Dedicated image model for products.
    Supports multiple images per product with ordering and primary flag.
    """
    product = models.ForeignKey(
        CompanyProduct, on_delete=models.CASCADE, related_name="images"
    )
    image = models.ImageField(upload_to="products/images/")
    alt_text = models.CharField(max_length=200, blank=True)
    order = models.PositiveIntegerField(default=0)
    is_primary = models.BooleanField(default=False)

    class Meta:
        ordering = ["order"]

    def __str__(self):
        return f"Image for {self.product.title} (#{self.order})"
