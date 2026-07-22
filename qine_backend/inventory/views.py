# inventory/views.py
from rest_framework import generics
from rest_framework.permissions import IsAuthenticated
from .models import InventoryReservation
from .serializers import InventoryReservationSerializer

class InventoryReservationListView(generics.ListAPIView):
    queryset = InventoryReservation.objects.all()
    serializer_class = InventoryReservationSerializer
    permission_classes = [IsAuthenticated]
