from django.urls import path
from .views import DeliveryListCreateView, DeliveryDetailView, DeliveryStatusUpdateView, DeliveryToggleStatusView, DeliveryDriverStatsView, DeliveryCashOnHandView


urlpatterns = [
    path('', DeliveryListCreateView.as_view(), name='delivery-list-create'),
    path('stats/', DeliveryDriverStatsView.as_view(), name='delivery-stats'),
    path('cash-on-hand/', DeliveryCashOnHandView.as_view(), name='delivery-cash-on-hand'),
    path('toggle-status/', DeliveryToggleStatusView.as_view(), name='delivery-toggle-status'),
    path('<int:pk>/', DeliveryDetailView.as_view(), name='delivery-detail'),
    path('<int:pk>/status/', DeliveryStatusUpdateView.as_view(), name='delivery-status-update'),
]
