"""
URL configuration for qine_backend project.
All API endpoints live under /api/v1/ for versioning stability.
"""
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static


urlpatterns = [
    # Django Admin
    path("admin/", admin.site.urls),

    # ── Auth ──
    path("api/v1/auth/", include("djoser.urls")),
    path("api/v1/auth/", include("djoser.urls.jwt")),

    # ── Core Resources ──
    path("api/v1/", include("companies.urls")),
    path("api/v1/catalog/", include("catalog.urls")),
    path("api/v1/cart/", include("cart.urls")),
    path("api/v1/orders/", include("orders.urls")),
    path("api/v1/inventory/", include("inventory.urls")),
    path("api/v1/payments/", include("payments.urls")),
    path("api/v1/deliveries/", include("delivery.urls")),
    path("api/v1/users/", include("users.urls")),
    path("api/v1/ads/", include("ads.urls")),
    path("api/v1/reviews/", include("reviews.urls")),
    path("api/v1/notifications/", include("notifications.urls")),
    path("api/v1/subscriptions/", include("subscriptions.urls")),
]

# Serve media files in development
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
