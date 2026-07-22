# ads/views.py
from rest_framework import generics, filters
from rest_framework.permissions import AllowAny
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from django_filters.rest_framework import DjangoFilterBackend

from companies.permissions import IsSuperUserOrCompanyViewerReadOnly
from .models import Advertisement
from .serializers import AdvertisementSerializer, AdvertisementPublicSerializer


# ── Public Endpoint (Mobile App) ──────────────────────────

class PublicAdvertisementListView(generics.ListAPIView):
    """
    Public endpoint — returns only active ads.
    No authentication required. Used by the mobile app homepage banner.
    """
    serializer_class = AdvertisementPublicSerializer
    permission_classes = [AllowAny]
    pagination_class = None  # Return all active ads without pagination

    def get_queryset(self):
        return Advertisement.objects.filter(is_active=True)


# ── SuperAdmin CRUD ───────────────────────────────────────

class AdminAdvertisementListCreateView(generics.ListCreateAPIView):
    """
    SuperAdmin: list/create ads.
    Company viewer: list only (read-only).
    Supports multipart/form-data for image uploads.
    """
    queryset = Advertisement.objects.all()
    serializer_class = AdvertisementSerializer
    permission_classes = [IsSuperUserOrCompanyViewerReadOnly]
    pagination_class = None
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter]
    search_fields = ['title']
    filterset_fields = ['is_active']


class AdminAdvertisementDetailView(generics.RetrieveUpdateDestroyAPIView):
    """
    SuperAdmin: retrieve, update, or delete a single ad.
    Company viewer: retrieve only.
    Supports multipart/form-data for image updates.
    """
    queryset = Advertisement.objects.all()
    serializer_class = AdvertisementSerializer
    permission_classes = [IsSuperUserOrCompanyViewerReadOnly]
    parser_classes = [MultiPartParser, FormParser, JSONParser]
