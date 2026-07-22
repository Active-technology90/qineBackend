from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views

router = DefaultRouter()
router.register(r"shipping-addresses", views.ShippingAddressViewSet, basename="shipping-address")

urlpatterns = [
    # Checkout
    path("checkout/", views.CheckoutView.as_view(), name="checkout"),

    # Receipt upload for bank transfer orders
    path("<int:pk>/upload-receipt/", views.ReceiptUploadView.as_view(), name="upload-receipt"),

    # Customer orders
    path("my/", views.MyOrdersListView.as_view(), name="my-orders"),
    path("<int:pk>/", views.OrderDetailView.as_view(), name="order-detail"),
    path("<int:pk>/payment-method/", views.OrderPaymentMethodUpdateView.as_view(), name="order-update-payment-method"),
    path("vendor-orders/<int:pk>/confirm-receipt/", views.CustomerVendorOrderConfirmReceiptView.as_view(), name="customer-vendor-order-confirm-receipt"),
    path("vendor-orders/<int:pk>/confirm-selfpickup/", views.CustomerSelfPickupVendorOrderConfirmReceiptView.as_view(), name="customer-vendor-order-confirm-selfpickup"),
    path("vendor-orders/<int:pk>/report-issue/", views.CustomerVendorOrderReportIssueView.as_view(), name="customer-vendor-order-report-issue"),

    # Vendor orders (staff dashboard)
    path("company/<slug:company_slug>/", views.VendorOrderListView.as_view(), name="vendor-orders"),
    path("company/<slug:company_slug>/<int:pk>/", views.VendorOrderDetailView.as_view(), name="vendor-order-detail"),
    path("company/<slug:company_slug>/<int:pk>/prepare/", views.VendorOrderPrepareView.as_view(), name="vendor-order-prepare"),
    path("company/<slug:company_slug>/<int:pk>/confirm-cod/", views.VendorOrderConfirmCODView.as_view(), name="vendor-order-confirm-cod"),
    path("company/<slug:company_slug>/<int:pk>/confirm-pickup-payment/", views.VendorOrderConfirmPickupPaymentView.as_view(), name="vendor-order-confirm-pickup-payment"),

    # Platform Management (Superuser only)
    path("admin/master-orders/", views.AdminMasterOrderListView.as_view(), name="admin-master-orders"),
    path("admin/vendor-orders/", views.AdminVendorOrderListView.as_view(), name="admin-vendor-orders"),
    path("admin/analytics/overview/", views.AdminAnalyticsOverviewView.as_view(), name="admin-analytics-overview"),

    path("", include(router.urls)),
]
