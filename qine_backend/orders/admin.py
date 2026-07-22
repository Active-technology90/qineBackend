# orders/admin.py
from django.contrib import admin
from .models import MasterOrder, VendorOrder, OrderItem, TaxInvoice


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ("subtotal_display", "line_total_display")
    fields = ("title", "sku", "unit_price", "qty", "tax_rate", "tax_amount", "subtotal_display", "line_total_display", "product_reference")

    def subtotal_display(self, obj):
        return f"{obj.subtotal()} ETB"
    subtotal_display.short_description = "Subtotal (pre-tax)"

    def line_total_display(self, obj):
        return f"{obj.line_total()} ETB"
    line_total_display.short_description = "Line Total (incl. tax)"


class TaxInvoiceInline(admin.StackedInline):
    model = TaxInvoice
    extra = 0
    readonly_fields = ("invoice_number", "issued_at", "company_name", "company_tin",
                       "company_vat_number", "tax_type", "subtotal", "tax_rate",
                       "tax_amount", "total", "currency")
    can_delete = False


class VendorOrderInline(admin.TabularInline):
    model = VendorOrder
    extra = 0
    readonly_fields = ("subtotal", "tax_amount", "amount")
    fields = ("company", "subtotal", "tax_amount", "amount", "status")


@admin.register(MasterOrder)
class MasterOrderAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "total_amount", "currency", "status", "fulfillment_type", "payment_method", "created_at")
    list_filter = ("status", "fulfillment_type", "payment_method", "created_at", "currency")
    search_fields = ("user__email", "user__username")
    readonly_fields = ("total_amount", "created_at", "updated_at")
    inlines = [VendorOrderInline]


@admin.register(VendorOrder)
class VendorOrderAdmin(admin.ModelAdmin):
    list_display = ("id", "company", "master", "subtotal", "tax_amount", "amount", "status", "created_at")
    list_filter = ("status", "company", "created_at")
    search_fields = ("company__name", "master__user__email")
    readonly_fields = ("subtotal", "tax_amount", "amount", "created_at")
    inlines = [OrderItemInline, TaxInvoiceInline]


@admin.register(OrderItem)
class OrderItemAdmin(admin.ModelAdmin):
    list_display = ("title", "vendor_order", "sku", "unit_price", "qty", "tax_rate", "tax_amount")
    search_fields = ("title", "sku")
    list_filter = ("tax_rate",)


@admin.register(TaxInvoice)
class TaxInvoiceAdmin(admin.ModelAdmin):
    list_display = ("invoice_number", "company_name", "company_tin", "tax_type", "subtotal", "tax_amount", "total", "issued_at")
    list_filter = ("tax_type", "issued_at")
    search_fields = ("invoice_number", "company_name", "company_tin", "customer_name")
    readonly_fields = ("invoice_number", "issued_at", "subtotal", "tax_rate", "tax_amount", "total")

    fieldsets = (
        ("Invoice Info", {
            "fields": ("invoice_number", "issued_at", "vendor_order"),
        }),
        ("Seller (Company)", {
            "fields": ("company_name", "company_tin", "company_vat_number", "company_address", "tax_type"),
        }),
        ("Buyer", {
            "fields": ("customer_name",),
        }),
        ("Amounts", {
            "fields": ("subtotal", "tax_rate", "tax_amount", "total", "currency"),
        }),
        ("Documents", {
            "fields": ("pdf_url",),
        }),
    )
