from django.urls import path
from . import views

urlpatterns = [
    path('submit/', views.SubmitReviewView.as_view(), name='submit-review'),
    path('my-delivery-reviews/', views.MyDeliveryReviewsView.as_view(), name='my-delivery-reviews'),
]
