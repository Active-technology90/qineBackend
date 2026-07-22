# cart/urls.py
from django.urls import path
from . import views

urlpatterns = [
    path("", views.CartDetailView.as_view(), name="cart-detail"),
    path("items/", views.CartItemAddView.as_view(), name="cart-item-add"),
    path("items/<int:pk>/", views.CartItemDetailView.as_view(), name="cart-item-detail"),
]
