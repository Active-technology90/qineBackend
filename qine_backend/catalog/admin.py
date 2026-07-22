# catalog/admin.py
from django.contrib import admin
from .models import GlobalProduct, CompanyProduct, ProductImage


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 1


@admin.register(GlobalProduct)
class GlobalProductAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "sub_category", "created_at")
    list_filter = ("category", "sub_category")
    search_fields = ("name", "name_am", "description")


@admin.register(CompanyProduct)
class CompanyProductAdmin(admin.ModelAdmin):
    list_display = ("title", "company", "sku", "price", "compare_at_price", "stock", "unit", "is_active", "is_featured")
    list_filter = ("company", "is_active", "is_featured", "company__category")
    search_fields = ("title", "title_am", "sku", "company__name")
    inlines = [ProductImageInline]


@admin.register(ProductImage)
class ProductImageAdmin(admin.ModelAdmin):
    list_display = ("product", "order", "is_primary", "alt_text")
    list_filter = ("is_primary",)
