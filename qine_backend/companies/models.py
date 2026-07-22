# companies/models.py
from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models
from django.utils.text import slugify
from decimal import Decimal

hex_color_validator = RegexValidator(
    regex=r"^#[0-9A-Fa-f]{6}$",
    message="Enter a valid hex color in #RRGGBB format.",
)


class Category(models.Model):
    """
    Top-level business category.
    Examples: Consumption Products, Cloth & Garment, Education & Media, etc.
    """
    name = models.CharField(max_length=100)
    name_am = models.CharField(max_length=100, blank=True, help_text="Amharic name")
    slug = models.SlugField(unique=True)
    code = models.CharField(max_length=10, unique=True, help_text="Category code: 1, 2, 3...")
    description = models.TextField(blank=True)
    description_am = models.TextField(blank=True)
    icon = models.ImageField(upload_to="categories/icons/", null=True, blank=True)
    order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = "Categories"
        ordering = ["order", "name"]

    def __str__(self):
        return self.name


class SubCategory(models.Model):
    """
    Second-level grouping within a category.
    Examples: Grain, Food, Flour, Media, Furniture, etc.
    """
    category = models.ForeignKey(
        Category, on_delete=models.CASCADE, related_name="subcategories"
    )
    name = models.CharField(max_length=100)
    name_am = models.CharField(max_length=100, blank=True, help_text="Amharic name")
    slug = models.SlugField(unique=True)
    item_code = models.CharField(max_length=10, unique=True, help_text="Item code: 01-22")
    description = models.TextField(blank=True)
    icon = models.ImageField(upload_to="subcategories/icons/", null=True, blank=True)
    order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name_plural = "Sub-Categories"
        ordering = ["category__order", "order", "name"]

    def __str__(self):
        return f"{self.category.name} > {self.name} ({self.item_code})"


class HeadCompany(models.Model):
    """
    A parent/umbrella company that groups several branch ``Company`` records.
    It is purely a grouping label for browsing — it is NOT a sellable entity
    and owns no products, inventory, payments, or staff of its own.
    Each branch stays a full ``Company`` and continues to operate independently.
    """
    name = models.CharField(max_length=200)
    name_am = models.CharField(max_length=200, blank=True, help_text="Amharic name")
    slug = models.SlugField(unique=True, blank=True, help_text="Auto-generated from name if left blank")
    logo = models.ImageField(upload_to="headcompanies/logos/", null=True, blank=True)
    cover_image = models.ImageField(upload_to="headcompanies/covers/", null=True, blank=True)

    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "Head Companies"
        ordering = ["name"]

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.name) or "head-company"
            slug = base
            counter = 1
            while HeadCompany.objects.exclude(pk=self.pk).filter(slug=slug).exists():
                counter += 1
                slug = f"{base}-{counter}"
            self.slug = slug
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Company(models.Model):
    """
    A sister company within the Qine Business Group.
    Each company belongs to a category and sub-category, and can be a
    brand (manufactures products), store (sells products), factory, or service provider.
    """
    BUSINESS_TYPE_CHOICES = (
        ("brand", "Brand"),
        ("store", "Store"),
        ("factory", "Factory"),
        ("service", "Service Provider"),
        ("other", "Other"),
    )

    # Identity
    name = models.CharField(max_length=200)
    name_am = models.CharField(max_length=200, blank=True, help_text="Amharic name")
    slug = models.SlugField(unique=True)
    logo = models.ImageField(upload_to="companies/logos/", null=True, blank=True)
    cover_image = models.ImageField(upload_to="companies/covers/", null=True, blank=True)

    # Grouping — optional parent/umbrella company. Null means a standalone company.
    # PROTECT prevents deleting a head company that still has branches.
    head_company = models.ForeignKey(
        HeadCompany,
        on_delete=models.PROTECT,
        related_name="branches",
        null=True,
        blank=True,
        help_text="Parent company this branch belongs to. Leave empty for a standalone company.",
    )

    # Classification — PROTECT prevents deleting a category that still has companies
    category = models.ForeignKey(
        Category, on_delete=models.PROTECT, related_name="companies"
    )
    sub_category = models.ForeignKey(
        SubCategory, on_delete=models.PROTECT, related_name="companies"
    )
    business_type = models.CharField(
        max_length=50, choices=BUSINESS_TYPE_CHOICES, default="brand"
    )

    # Details
    description = models.TextField(blank=True)
    description_am = models.TextField(blank=True)
    contact_phone = models.CharField(max_length=20, blank=True)
    contact_email = models.EmailField(blank=True)
    address = models.TextField(blank=True)

    # Payments — required for Chapa sub-account split payouts
    chapa_sub_account_id = models.CharField(
        max_length=100, blank=True,
        help_text="Chapa sub-account ID for automatic payouts"
    )
    minimum_order_total = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        help_text="Minimum payable total required to place an order with this company. 0 means no minimum.",
    )
    latitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True,
        help_text="Latitude coordinate of the company branch for delivery calculations",
    )
    longitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True,
        help_text="Longitude coordinate of the company branch for delivery calculations",
    )
    delivery_fee_per_km = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
        help_text="Cost per kilometer for delivery from this company",
    )
    completed_orders_count = models.PositiveIntegerField(
        default=0,
        help_text="Number of successfully fulfilled orders. Used for Top Store ranking.",
    )
    average_rating = models.DecimalField(
        max_digits=3, decimal_places=2, default=0.00,
        help_text="Cached average rating from VendorReviews"
    )
    total_reviews = models.PositiveIntegerField(
        default=0,
        help_text="Total number of reviews received"
    )
    theme_primary = models.CharField(
        max_length=7,
        default="#674FA3",
        validators=[hex_color_validator],
        help_text="Dashboard primary brand color in #RRGGBB format",
    )
    theme_dark = models.CharField(
        max_length=7,
        default="#6750A4",
        validators=[hex_color_validator],
        help_text="Dashboard dark brand color in #RRGGBB format",
    )
    theme_light = models.CharField(
        max_length=7,
        default="#8B6BB5",
        validators=[hex_color_validator],
        help_text="Dashboard light brand color in #RRGGBB format",
    )

    # Tax Compliance (ERCA — Ethiopian Revenue and Customs Authority)
    TAX_TYPE_CHOICES = (
        ("none", "No Tax"),                    # below threshold / exempt
        ("vat", "VAT (15%)"),                  # annual turnover > 2M ETB
        ("turnover_goods", "Turnover Tax - Goods (2%)"),   # below VAT threshold
        ("turnover_services", "Turnover Tax - Services (10%)"),
    )
    tin_number = models.CharField(
        max_length=20, blank=True,
        help_text="Taxpayer Identification Number (TIN) issued by ERCA"
    )
    vat_registration_number = models.CharField(
        max_length=50, blank=True,
        help_text="VAT registration number (if VAT-registered)"
    )
    tax_type = models.CharField(
        max_length=30, choices=TAX_TYPE_CHOICES, default="none",
        help_text="Applicable tax type based on ERCA registration status"
    )

    @property
    def tax_rate(self):
        """Return the applicable tax rate as a Decimal percentage."""
        from decimal import Decimal
        rates = {
            "vat": Decimal("15.00"),
            "turnover_goods": Decimal("2.00"),
            "turnover_services": Decimal("10.00"),
            "none": Decimal("0.00"),
        }
        return rates.get(self.tax_type, Decimal("0.00"))

    # Status
    is_active = models.BooleanField(default=True)
    is_featured = models.BooleanField(default=False)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "Companies"
        ordering = ["category__order", "sub_category__order", "name"]

    def __str__(self):
        return self.name


class CompanyUser(models.Model):
    """
    Maps users to companies with roles.
    Used for the staff React/Vite dashboard access control.
    """
    ROLE_CHOICES = (
        ("owner", "Owner"),
        ("admin", "Admin"),
        ("staff", "Staff"),
        ("viewer", "Viewer"),
        ("delivery", "Delivery"),
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name="company_memberships"
    )
    company = models.ForeignKey(
        Company, on_delete=models.CASCADE, related_name="members"
    )
    role = models.CharField(max_length=32, choices=ROLE_CHOICES, default="viewer")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("user", "company")

    def __str__(self):
        return f"{self.user} @ {self.company} ({self.role})"
