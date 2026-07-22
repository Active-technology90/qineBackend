from django.urls import path
from . import views

urlpatterns = [
    path("webhooks/chapa/", views.ChapaWebhookView.as_view(), name="chapa-webhook"),
    path("payment-success/", views.PaymentSuccessView.as_view(), name="payment-success"),

    path("payouts/<slug:company_slug>/", views.PayoutListView.as_view(), name="payout-list"),
    path("bank-info/", views.BankPaymentInfoListView.as_view(), name="bank-info-list"),

    # Platform Management (Superuser only)
    path("admin/payouts/", views.AdminPayoutListView.as_view(), name="admin-payouts"),
    path("admin/receipts/", views.AdminReceiptListView.as_view(), name="admin-receipts"),

    # Company-specific Receipts (Decentralized)
    path("company/<slug:company_slug>/receipts/", views.CompanyReceiptListView.as_view(), name="company-receipts"),

    # Receipt Action (Shared)
    path("receipts/<int:pk>/review/", views.ReceiptReviewView.as_view(), name="receipt-review"),
]

