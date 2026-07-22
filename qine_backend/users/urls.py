# users/urls.py
from django.urls import path
from . import views

urlpatterns = [
    # Platform Management (Superuser only)
    path("admin/all-users/", views.AdminUserListView.as_view(), name="admin-all-users"),
    path("admin/users/<int:pk>/", views.AdminUserDetailView.as_view(), name="admin-user-detail"),

    # Searching/Invitation (Company Admin only)
    path("search/", views.UserDiscoveryView.as_view(), name="user-discovery"),

    # Staff Profile Management (Company Admin only)
    path("admin/companies/<slug:company_slug>/staff/<int:pk>/profile/", views.CompanyStaffProfileView.as_view(), name="company-staff-profile"),

    # Password Reset OTP endpoints
    path("auth/password-reset-otp/request/", views.PasswordResetOTPRequestView.as_view(), name="password-reset-otp-request"),
    path("auth/password-reset-otp/validate/", views.PasswordResetOTPValidateView.as_view(), name="password-reset-otp-validate"),
    path("auth/password-reset-otp/confirm/", views.PasswordResetOTPConfirmView.as_view(), name="password-reset-otp-confirm"),
]

