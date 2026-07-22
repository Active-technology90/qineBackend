# notifications/recipients.py
"""
Recipient resolution helpers — translate a domain object into the list of users
who should be notified. Keeping this here keeps the domain apps free of
notification-targeting logic.
"""
from django.contrib.auth import get_user_model

from companies.models import CompanyUser

# Roles that should receive vendor-side notifications (new order, payment, etc.).
VENDOR_NOTIFY_ROLES = ("owner", "admin", "staff")


def company_staff_users(company):
    """Active owner/admin/staff users for a company (the admin-dashboard audience)."""
    user_ids = (
        CompanyUser.objects
        .filter(company=company, role__in=VENDOR_NOTIFY_ROLES, is_active=True)
        .values_list("user_id", flat=True)
    )
    return list(get_user_model().objects.filter(id__in=user_ids))
