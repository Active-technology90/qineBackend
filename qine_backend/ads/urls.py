# ads/urls.py
from django.urls import path
from . import views

urlpatterns = [
    # Public — active ads only (for mobile homepage)
    path('', views.PublicAdvertisementListView.as_view(), name='public-ads'),

    # SuperAdmin CRUD
    path('admin/', views.AdminAdvertisementListCreateView.as_view(), name='admin-ads-list'),
    path('admin/<int:pk>/', views.AdminAdvertisementDetailView.as_view(), name='admin-ads-detail'),
]
