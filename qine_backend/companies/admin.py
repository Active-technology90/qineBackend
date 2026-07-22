# companies/admin.py
from django.contrib import admin
from .models import Category, SubCategory, Company, CompanyUser, HeadCompany


class SubCategoryInline(admin.TabularInline):
    model = SubCategory
    extra = 0
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "name_am", "code", "slug", "order", "is_active")
    list_filter = ("is_active",)
    prepopulated_fields = {"slug": ("name",)}
    inlines = [SubCategoryInline]


@admin.register(SubCategory)
class SubCategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "name_am", "category", "item_code", "slug", "order", "is_active")
    list_filter = ("category", "is_active")
    prepopulated_fields = {"slug": ("name",)}


class CompanyUserInline(admin.TabularInline):
    model = CompanyUser
    extra = 0


class CompanyBranchInline(admin.TabularInline):
    model = Company
    fk_name = "head_company"
    extra = 0
    fields = ("name", "category", "sub_category", "business_type", "is_active")
    show_change_link = True
    can_delete = False


@admin.register(HeadCompany)
class HeadCompanyAdmin(admin.ModelAdmin):
    list_display = ("name", "name_am", "slug", "is_active", "created_at")
    list_filter = ("is_active",)
    search_fields = ("name", "name_am", "slug")
    prepopulated_fields = {"slug": ("name",)}
    inlines = [CompanyBranchInline]


@admin.register(Company)
class CompanyAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "sub_category", "business_type", "minimum_order_total", "theme_primary", "tax_type", "tin_number", "is_active", "is_featured")
    list_filter = ("category", "sub_category", "business_type", "tax_type", "is_active", "is_featured")
    search_fields = ("name", "name_am", "slug", "tin_number")
    prepopulated_fields = {"slug": ("name",)}
    inlines = [CompanyUserInline]
    fieldsets = (
        ("Identity", {
            "fields": ("name", "name_am", "slug", "logo", "cover_image"),
        }),
        ("Classification", {
            "fields": ("head_company", "category", "sub_category", "business_type"),
        }),
        ("Details", {
            "fields": ("description", "description_am", "contact_phone", "contact_email", "address"),
        }),
        ("Payments", {
            "fields": ("chapa_sub_account_id", "minimum_order_total"),
        }),
        ("Dashboard Theme", {
            "fields": ("theme_primary", "theme_dark", "theme_light"),
        }),
        ("Tax Compliance (ERCA)", {
            "description": "Set based on company's ERCA registration. Leave 'No Tax' until TIN is confirmed.",
            "fields": ("tin_number", "vat_registration_number", "tax_type"),
        }),
        ("Status", {
            "fields": ("is_active", "is_featured", "metadata"),
        }),
    )


@admin.register(CompanyUser)
class CompanyUserAdmin(admin.ModelAdmin):
    list_display = ("user", "company", "role", "is_active")
    list_filter = ("role", "company", "is_active")
