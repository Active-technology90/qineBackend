from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views

router = DefaultRouter()
router.register(r'admin/plans', views.AdminSubscriptionPlanViewSet, basename='admin-plans')
router.register(r'admin/company-subscriptions', views.AdminCompanySubscriptionViewSet, basename='admin-company-subscriptions')

urlpatterns = [
    path('plans/', views.SubscriptionPlanListView.as_view(), name='subscription-plans'),
    path('my-subscription/', views.MyCompanySubscriptionView.as_view(), name='my-subscription'),
    path('initialize/', views.InitializeSubscriptionPaymentView.as_view(), name='initialize-subscription-payment'),
    path('webhook/chapa/', views.SubscriptionChapaWebhookView.as_view(), name='chapa-subscription-webhook'),
    path('', include(router.urls)),
]
