# catalog/urls.py
from django.urls import path
from . import views

urlpatterns = [
    # Global products (cross-company catalog)
    path("global/", views.GlobalProductListView.as_view(), name="global-product-list"),
    path("global/<int:pk>/", views.GlobalProductDetailView.as_view(), name="global-product-detail"),
    path("global/<int:pk>/offers/", views.GlobalProductOfferListView.as_view(), name="global-product-offers"),

    # Platform Management (Superuser only)
    path("admin/global-products/", views.GlobalProductAdminListView.as_view(), name="admin-global-product-list"),
    path("admin/global-products/<int:pk>/", views.GlobalProductAdminDetailView.as_view(), name="admin-global-product-detail"),

    # Cross-company product search
    path("search/", views.ProductSearchView.as_view(), name="product-search"),

    # Homepage Featured Products
    path("featured/homepage/", views.FeaturedHomepageProductListView.as_view(), name="homepage-featured-products"),

    # Company-specific products
    path("company/<slug:company_slug>/", views.CompanyProductListCreateView.as_view(), name="company-product-list-create"),
    path("company/<slug:company_slug>/<int:pk>/", views.CompanyProductDetailView.as_view(), name="company-product-detail"),

    # Company product images
    path("company/<slug:company_slug>/<int:product_id>/images/", views.CompanyProductImageListCreateView.as_view(), name="company-product-image-list-create"),
    path("company/<slug:company_slug>/<int:product_id>/images/<int:pk>/", views.CompanyProductImageDetailView.as_view(), name="company-product-image-detail"),
]
