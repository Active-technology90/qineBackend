# inventory/urls.py
from django.urls import path
from . import views

urlpatterns = [
    path("reservations/", views.InventoryReservationListView.as_view(), name="reservation-list"),
]
