# companies/views.py
from django.shortcuts import get_object_or_404
from rest_framework import generics, viewsets
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.views import APIView
from rest_framework.response import Response
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.filters import SearchFilter, OrderingFilter

from .models import Category, SubCategory, Company, CompanyUser, HeadCompany
from .serializers import (
    CategorySerializer, CategoryListSerializer,
    SubCategorySerializer, CompanySerializer,
    CompanyListSerializer, CompanyUserSerializer,
    CompanyStaffOnboardSerializer, CompanyMinimumOrderSerializer,
    HeadCompanySerializer,
)
from .permissions import (
    IsCompanyAdminOrReadOnly, IsCompanyAdmin,
    IsSuperUser, IsSuperUserOrReadOnly
)
from qine_backend.mixins import SafeDeleteMixin


# ── Category & SubCategory (public — mobile app browsing) ──

class CategoryListView(generics.ListCreateAPIView):
    """List all active categories (home screen), or create new (superuser)."""
    queryset = Category.objects.all()
    serializer_class = CategoryListSerializer
    permission_classes = [IsSuperUserOrReadOnly]
    pagination_class = None

    def get_queryset(self):
        # Public users see active only; Superadmins see all for management
        if self.request.user.is_superuser:
            return Category.objects.all()
        return Category.objects.filter(is_active=True)


class CategoryDetailView(SafeDeleteMixin, generics.RetrieveUpdateDestroyAPIView):
    """Category detail with nested subcategories. CRUD for superuser."""
    queryset = Category.objects.all()
    serializer_class = CategorySerializer
    permission_classes = [IsSuperUserOrReadOnly]
    lookup_field = "slug"


class SubCategoryListView(generics.ListCreateAPIView):
    """List subcategories, or create new (superuser)."""
    serializer_class = SubCategorySerializer
    permission_classes = [IsSuperUserOrReadOnly]
    pagination_class = None

    def get_queryset(self):
        # Superadmins see all; public see active only
        if self.request.user.is_superuser:
            qs = SubCategory.objects.all()
        else:
            qs = SubCategory.objects.filter(is_active=True)
            
        category_slug = self.request.query_params.get("category")
        if category_slug:
            qs = qs.filter(category__slug=category_slug)
        return qs


class SubCategoryDetailView(SafeDeleteMixin, generics.RetrieveUpdateDestroyAPIView):
    """Retrieve, update or delete a subcategory (superuser only for write)."""
    queryset = SubCategory.objects.all()
    serializer_class = SubCategorySerializer
    permission_classes = [IsSuperUserOrReadOnly]
    lookup_field = "slug"


# ── Companies ──

def filter_companies_by_location(qs, query_params):
    address = query_params.get("address")
    lat = query_params.get("lat")
    lon = query_params.get("lon")
    distance = query_params.get("distance")

    if address:
        qs = qs.filter(address__icontains=address)

    if lat and lon and distance:
        try:
            lat_val = float(lat)
            lon_val = float(lon)
            dist_val = float(distance)
            from orders.services import calculate_haversine_distance
            company_ids = []
            for company in qs:
                if company.latitude is not None and company.longitude is not None:
                    d = calculate_haversine_distance(
                        lat_val, lon_val, float(company.latitude), float(company.longitude)
                    )
                    if d <= dist_val:
                        company_ids.append(company.id)
            qs = qs.filter(id__in=company_ids)
        except ValueError:
            pass
    return qs


class CompanyListView(generics.ListCreateAPIView):
    """
    List companies (Public) or Register new company (Superuser Only).
    """
    serializer_class = CompanyListSerializer
    permission_classes = [IsSuperUserOrReadOnly]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    search_fields = ["name", "name_am", "description"]
    ordering_fields = ["name", "created_at", "completed_orders_count"]
    ordering = ["name"]

    def get_queryset(self):
        # Superadmins see inactive/pending companies too
        if self.request.user.is_superuser:
            qs = Company.objects.all()
        else:
            qs = Company.objects.filter(is_active=True)
            
        qs = qs.select_related("category", "sub_category", "head_company")

        category = self.request.query_params.get("category")
        sub_category = self.request.query_params.get("sub_category")
        business_type = self.request.query_params.get("business_type")
        featured = self.request.query_params.get("featured")
        head_company = self.request.query_params.get("head_company")

        if category:
            qs = qs.filter(category__slug=category)
        if sub_category:
            qs = qs.filter(sub_category__slug=sub_category)
        if business_type:
            qs = qs.filter(business_type=business_type)
        if featured and featured.lower() in ("true", "1"):
            qs = qs.filter(is_featured=True)
        if head_company:
            qs = qs.filter(head_company_id=head_company)
        
        qs = filter_companies_by_location(qs, self.request.query_params)
        return qs


class CompanyGroupedListView(APIView):
    """
    Public browsing endpoint for the mobile "Companies" tab.
    Returns top-level nodes: each standalone company as a `company` node and
    each head company collapsed into a single `head` node (with branch_count).
    Optional filters: ?category=<slug>&business_type=<type>
    """
    permission_classes = [AllowAny]

    def get(self, request):
        qs = Company.objects.filter(is_active=True).select_related(
            "category", "head_company"
        )
        category = request.query_params.get("category")
        business_type = request.query_params.get("business_type")
        if category:
            qs = qs.filter(category__slug=category)
        if business_type:
            qs = qs.filter(business_type=business_type)
            
        qs = filter_companies_by_location(qs, request.query_params)
        qs = qs.order_by("name")

        def abs_url(image_field):
            if not image_field:
                return None
            return request.build_absolute_uri(image_field.url)

        nodes = []
        heads_by_id = {}
        for company in qs:
            head = company.head_company
            if head and head.is_active:
                node = heads_by_id.get(head.id)
                if node is None:
                    node = {
                        "type": "head",
                        "id": head.id,
                        "name": head.name,
                        "name_am": head.name_am,
                        "slug": head.slug,
                        # Fall back to the first branch's logo when the head has none.
                        "logo": abs_url(head.logo) or abs_url(company.logo),
                        "business_type": None,
                        "branch_count": 0,
                    }
                    heads_by_id[head.id] = node
                    nodes.append(node)
                node["branch_count"] += 1
            else:
                nodes.append({
                    "type": "company",
                    "id": company.id,
                    "name": company.name,
                    "name_am": company.name_am,
                    "slug": company.slug,
                    "logo": abs_url(company.logo),
                    "business_type": company.business_type,
                    "branch_count": None,
                })

        nodes.sort(key=lambda n: (n["name"] or "").lower())
        return Response(nodes)


class CompanyAreasListView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        addresses = Company.objects.filter(is_active=True).values_list('address', flat=True)
        areas = set()
        for addr in addresses:
            if addr:
                parts = [p.strip() for p in addr.split(',') if p.strip()]
                if parts:
                    areas.add(parts[0])
        sorted_areas = sorted(list(areas))
        return Response([{"id": area, "name": area} for area in sorted_areas])


class HeadCompanyListView(generics.ListCreateAPIView):
    """List head companies (public) or create a new one (superuser only)."""
    serializer_class = HeadCompanySerializer
    permission_classes = [IsSuperUserOrReadOnly]
    filter_backends = [SearchFilter, OrderingFilter]
    search_fields = ["name", "name_am"]
    ordering_fields = ["name", "created_at"]
    ordering = ["name"]

    def get_queryset(self):
        if self.request.user.is_superuser:
            return HeadCompany.objects.all()
        return HeadCompany.objects.filter(is_active=True)


class HeadCompanyDetailView(SafeDeleteMixin, generics.RetrieveUpdateDestroyAPIView):
    """
    Head company detail — public read, superuser-only write.
    Deleting one that still has branches deactivates it instead (PROTECT + SafeDeleteMixin).
    """
    queryset = HeadCompany.objects.all()
    serializer_class = HeadCompanySerializer
    permission_classes = [IsSuperUserOrReadOnly]
    lookup_field = "slug"


class HeadCompanyBranchesView(generics.ListAPIView):
    """
    All branches of a head company — public, NOT paginated so every branch
    loads in one call (a head may span many categories, e.g. a conglomerate).
    Ordered by category then name.
    """
    serializer_class = CompanyListSerializer
    permission_classes = [AllowAny]
    pagination_class = None

    def get_queryset(self):
        return (
            Company.objects.filter(
                head_company_id=self.kwargs["head_id"], is_active=True
            )
            .select_related("category", "sub_category", "head_company")
            .order_by("category__order", "category__name", "name")
        )


class CompanyDetailView(SafeDeleteMixin, generics.RetrieveUpdateDestroyAPIView):
    """
    Company detail — public read, admin-only write.
    DELETE is strictly limited to superusers.
    """
    queryset = Company.objects.all()
    serializer_class = CompanySerializer
    lookup_field = "slug"
    permission_classes = [IsCompanyAdminOrReadOnly]

    def perform_destroy(self, instance):
        if not self.request.user.is_superuser:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("Only superusers can delete companies.")
        return super().perform_destroy(instance)


class CompanyUserListView(generics.ListCreateAPIView):
    """List or invite staff for a company (admin-only)."""
    serializer_class = CompanyUserSerializer
    permission_classes = [IsCompanyAdminOrReadOnly]

    def get_queryset(self):
        qs = CompanyUser.objects.filter(
            company__slug=self.kwargs["slug"],
        ).select_related("user", "company")

        role = self.request.query_params.get("role")
        if role:
            qs = qs.filter(role=role)
        
        return qs

    def perform_create(self, serializer):
        company = get_object_or_404(Company, slug=self.kwargs["slug"])
        serializer.save(company=company)


class CompanyUserDetailView(generics.RetrieveUpdateDestroyAPIView):
    """Manage a specific staff membership."""
    serializer_class = CompanyUserSerializer
    permission_classes = [IsCompanyAdmin]
    queryset = CompanyUser.objects.all()

    def get_object(self):
        return get_object_or_404(
            CompanyUser,
            company__slug=self.kwargs["slug"],
            pk=self.kwargs["user_pk"],
        )


from rest_framework.response import Response
from rest_framework import status

class CompanyStaffOnboardView(generics.CreateAPIView):
    """
    Onboard a new staff member (driver/admin/staff) by creating 
    the user account and company membership in one step.
    """
    serializer_class = CompanyStaffOnboardSerializer
    permission_classes = [IsCompanyAdmin]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        membership = serializer.save()
        
        # Use the standard membership serializer for the response
        response_serializer = CompanyUserSerializer(membership, context=self.get_serializer_context())
        return Response(response_serializer.data, status=status.HTTP_201_CREATED)

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["company"] = get_object_or_404(Company, slug=self.kwargs["slug"])
        return context


class CompanyMinimumOrderView(generics.RetrieveUpdateAPIView):
    """
    Dedicated endpoint for minimum order threshold updates.
    - Read: public
    - Write: company owner/admin or superuser
    """
    queryset = Company.objects.all()
    serializer_class = CompanyMinimumOrderSerializer
    lookup_field = "slug"
    permission_classes = [IsCompanyAdminOrReadOnly]
