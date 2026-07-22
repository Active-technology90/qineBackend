# catalog/views.py
from rest_framework import generics
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.filters import SearchFilter, OrderingFilter
from django_filters.rest_framework import DjangoFilterBackend
from django.shortcuts import get_object_or_404

from .models import GlobalProduct, CompanyProduct, ProductImage
from .serializers import (
    GlobalProductSerializer, CompanyProductSerializer,
    CompanyProductListSerializer, ProductImageSerializer,
)
from companies.permissions import IsCompanyAdminOrReadOnly, IsCompanyStaffOrReadOnly
from companies.models import Company
from qine_backend.mixins import SafeDeleteMixin


# ── Global Products (cross-company catalog) ──

class GlobalProductListView(generics.ListAPIView):
    """List/search global products. Public endpoint."""
    queryset = GlobalProduct.objects.all().select_related("category", "sub_category")
    serializer_class = GlobalProductSerializer
    permission_classes = [AllowAny]
    filter_backends = [DjangoFilterBackend, SearchFilter]
    search_fields = ["name", "name_am", "description"]


class GlobalProductDetailView(generics.RetrieveAPIView):
    """View a specific global product (public)."""
    queryset = GlobalProduct.objects.all()
    serializer_class = GlobalProductSerializer
    permission_classes = [AllowAny]


class GlobalProductAdminListView(generics.ListCreateAPIView):
    """Platform Admin view to manage global catalog."""
    queryset = GlobalProduct.objects.all().select_related("category", "sub_category")
    serializer_class = GlobalProductSerializer
    permission_classes = [IsAuthenticated]

    def get_permissions(self):
        if self.request.user.is_superuser:
            return []
        return super().get_permissions()

    def get_queryset(self):
        if self.request.user.is_superuser:
            return GlobalProduct.objects.all()
        return GlobalProduct.objects.none()


class GlobalProductAdminDetailView(SafeDeleteMixin, generics.RetrieveUpdateDestroyAPIView):
    """Platform Admin view to manage global catalog."""
    queryset = GlobalProduct.objects.all()
    serializer_class = GlobalProductSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        if not self.request.user.is_superuser:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("Only platform admins can access this.")
        return super().get_object()


class GlobalProductOfferListView(generics.ListAPIView):
    """
    List all CompanyProduct offerings for a specific GlobalProduct.
    Used for price comparison across sister companies.
    Example: GET /api/v1/catalog/global/5/offers/
    → Shows all companies selling "Premium White Flour" with their prices.
    """
    serializer_class = CompanyProductListSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        return CompanyProduct.objects.filter(
            global_product_id=self.kwargs["pk"],
            is_active=True,
            company__is_active=True,
        ).select_related("company").order_by("price")


# ── Company Products (per-company catalog) ──

class CompanyProductListCreateView(generics.ListCreateAPIView):
    """
    List products for a specific company, or create new product (staff only).
    GET is public, POST requires company admin.
    """
    permission_classes = [IsCompanyAdminOrReadOnly]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    search_fields = ["title", "title_am", "description", "sku"]
    ordering_fields = ["price", "created_at", "title", "sales_count"]
    ordering = ["-created_at"]

    def get_serializer_class(self):
        if self.request.method == "GET":
            return CompanyProductListSerializer
        return CompanyProductSerializer

    def get_queryset(self):
        qs = CompanyProduct.objects.filter(
            company__slug=self.kwargs["company_slug"]
        ).select_related("company").prefetch_related("images")
        # Public users only see active products
        if not self.request.user.is_authenticated:
            qs = qs.filter(is_active=True)
        # Optional ?featured=true filter for the company's featured products
        featured = self.request.query_params.get("featured")
        if featured and featured.lower() in ("true", "1"):
            qs = qs.filter(is_featured=True)
        return qs

    def perform_create(self, serializer):
        company = get_object_or_404(Company, slug=self.kwargs["company_slug"])
        serializer.save(company=company)


class CompanyProductDetailView(SafeDeleteMixin, generics.RetrieveUpdateDestroyAPIView):
    serializer_class = CompanyProductSerializer
    permission_classes = [IsCompanyStaffOrReadOnly]

    def get_queryset(self):
        return CompanyProduct.objects.filter(
            company__slug=self.kwargs["company_slug"]
        ).select_related("company").prefetch_related("images")

    def perform_update(self, serializer):
        company = get_object_or_404(Company, slug=self.kwargs["company_slug"])
        serializer.save(company=company)


# ── Cross-company product search ──

class ProductSearchView(generics.ListAPIView):
    """
    Search products across ALL companies.
    GET /api/v1/catalog/search/?search=bread&category=consumption-products
    """
    serializer_class = CompanyProductListSerializer
    permission_classes = [AllowAny]
    filter_backends = [SearchFilter, OrderingFilter]
    search_fields = ["title", "title_am", "description", "company__name"]
    ordering_fields = ["price", "created_at", "title", "sales_count"]
    ordering = ["price"]

    def get_queryset(self):
        qs = CompanyProduct.objects.filter(
            is_active=True,
            company__is_active=True,
        ).select_related("company")

        category = self.request.query_params.get("category")
        sub_category = self.request.query_params.get("sub_category")
        business_type = self.request.query_params.get("business_type")
        price_min = self.request.query_params.get("price_min")
        price_max = self.request.query_params.get("price_max")

        if category:
            qs = qs.filter(company__category__slug=category)
        if sub_category:
            qs = qs.filter(company__sub_category__slug=sub_category)
        if business_type:
            qs = qs.filter(company__business_type=business_type)
        if price_min:
            qs = qs.filter(price__gte=price_min)
        if price_max:
            qs = qs.filter(price__lte=price_max)
        return qs


# ── Company Product Images ──

class CompanyProductImageListCreateView(generics.ListCreateAPIView):
    """
    List images for a product or upload a new one.
    """
    serializer_class = ProductImageSerializer
    permission_classes = [IsCompanyStaffOrReadOnly]

    def get_queryset(self):
        return ProductImage.objects.filter(
            product_id=self.kwargs["product_id"],
            product__company__slug=self.kwargs["company_slug"]
        ).select_related("product")

    def perform_create(self, serializer):
        product = get_object_or_404(
            CompanyProduct, 
            id=self.kwargs["product_id"],
            company__slug=self.kwargs["company_slug"]
        )
        
        # Auto-set first image as primary
        is_primary = serializer.validated_data.get("is_primary", False)
        if not product.images.exists():
            is_primary = True
            
        serializer.save(product=product, is_primary=is_primary)


class CompanyProductImageDetailView(generics.RetrieveUpdateDestroyAPIView):
    """
    Manage a specific product image.
    """
    serializer_class = ProductImageSerializer
    permission_classes = [IsCompanyStaffOrReadOnly]

    def get_queryset(self):
        return ProductImage.objects.filter(
            product_id=self.kwargs["product_id"],
            product__company__slug=self.kwargs["company_slug"]
        )

# ── Homepage Featured Products ──

class FeaturedHomepageProductListView(generics.ListAPIView):
    """
    Returns 8 featured products for the homepage using random rotation.
    Only products from companies with active subscriptions allowing homepage ads are eligible.
    """
    serializer_class = CompanyProductListSerializer
    permission_classes = [AllowAny]
    pagination_class = None

    def get_queryset(self):
        qs = CompanyProduct.objects.filter(
            is_active=True,
            is_featured=True,
            company__is_active=True,
            company__subscriptions__is_active=True,
            company__subscriptions__plan__can_ad_home_page=True
        ).select_related("company").distinct()
        
        # Simple random rotation. For large datasets, caching should be applied.
        return qs.order_by('?')[:8]