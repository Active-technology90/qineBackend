# companies/permissions.py
from rest_framework.permissions import BasePermission, SAFE_METHODS
from .models import Company, CompanyUser
from orders.models import MasterOrder, VendorOrder

def _get_company_from_view_or_obj(view, request, obj=None):
    """
    Try to find a company context for permission checks.
    Order of attempts:
      1. view.kwargs['company_slug'] or ['company_pk']
      2. request.data.get('company') (create)
      3. object's company attribute (obj.company or obj.company_product.company)
    Returns Company instance or None.
    """
    # 1. kwargs
    kw = getattr(view, "kwargs", {}) or {}
    slug = kw.get("company_slug") or kw.get("slug")
    pk = kw.get("company_pk") or kw.get("company_id") or kw.get("pk")
    if slug:
        return Company.objects.filter(slug=slug).first()
    if pk:
        return Company.objects.filter(pk=pk).first()

    # 2. request body
    company_id = request.data.get("company") or request.data.get("company_id")
    if company_id:
        return Company.objects.filter(pk=company_id).first()

    # 3. object
    if obj is not None:
        company = getattr(obj, "company", None)
        if company:
            return company
        # product-based objects
        cp = getattr(obj, "company_product", None)
        if cp:
            return getattr(cp, "company", None)

    return None


class IsCompanyOwner(BasePermission):
    """Allow access only for 'owner' or superuser."""
    message = "You must be the company owner to perform this action."

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        if request.user.is_superuser:
            return True
        company = _get_company_from_view_or_obj(view, request)
        if company is None:
            return False
        return CompanyUser.objects.filter(company=company, user=request.user, role="owner").exists()

    def has_object_permission(self, request, view, obj):
        if request.user.is_superuser:
            return True
        company = _get_company_from_view_or_obj(view, request, obj=obj)
        if company is None:
            return False
        return CompanyUser.objects.filter(company=company, user=request.user, role="owner").exists()


class IsCompanyAdmin(BasePermission):
    """Allow access for 'owner', 'admin', or superuser."""
    message = "You must be a company admin or owner to perform this action."

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        if request.user.is_superuser:
            return True
        company = _get_company_from_view_or_obj(view, request)
        if company is None:
            return False
        return CompanyUser.objects.filter(company=company, user=request.user, role__in=["owner", "admin"]).exists()

    def has_object_permission(self, request, view, obj):
        if request.user.is_superuser:
            return True
        company = _get_company_from_view_or_obj(view, request, obj=obj)
        if company is None:
            return False
        return CompanyUser.objects.filter(company=company, user=request.user, role__in=["owner", "admin"]).exists()


class IsAnyCompanyAdmin(BasePermission):
    """
    Allow access if the user is an admin or owner of ANY active company,
    or if they are a superuser. This is useful for global actions like searching 
    for users to invite, where a specific company context might not be in the URL.
    """
    message = "You must be a company admin or owner to perform this action."

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        if request.user.is_superuser:
            return True
        return CompanyUser.objects.filter(
            user=request.user, 
            role__in=["owner", "admin"],
            is_active=True
        ).exists()


class IsCompanyStaff(BasePermission):
    """
    Allow access for 'owner', 'admin', 'staff', or superuser.
    SAFE_METHODS (GET) also allowed for 'viewer'.
    """
    message = "You must be company staff to perform this action."

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        if request.user.is_superuser:
            return True
        company = _get_company_from_view_or_obj(view, request)
        if company is None:
            return False
        
        roles = ["owner", "admin", "staff"]
        if request.method in SAFE_METHODS:
            roles.append("viewer")
            
        return CompanyUser.objects.filter(company=company, user=request.user, role__in=roles).exists()

    def has_object_permission(self, request, view, obj):
        if request.user.is_superuser:
            return True
        company = _get_company_from_view_or_obj(view, request, obj=obj)
        if company is None:
            return False
        
        roles = ["owner", "admin", "staff"]
        if request.method in SAFE_METHODS:
            roles.append("viewer")
            
        return CompanyUser.objects.filter(company=company, user=request.user, role__in=roles).exists()


class IsCompanyAdminOrReadOnly(BasePermission):
    """Read: everyone. Write: Company Admin/Owner or Superuser."""
    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        return IsCompanyAdmin().has_permission(request, view)

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return True
        return IsCompanyAdmin().has_object_permission(request, view, obj)


class IsCompanyStaffOrReadOnly(BasePermission):
    """Read: everyone. Write: Any company staff (Staff/Admin/Owner) or Superuser."""
    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        return IsCompanyStaff().has_permission(request, view)

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return True
        return IsCompanyStaff().has_object_permission(request, view, obj)


class IsVendorStaff(IsCompanyStaff):
    """Alias for IsCompanyStaff to keep compatibility with existing views."""
    pass


class IsOrderOwnerOrCompanyStaff(BasePermission):
    """
    Allow access to a VendorOrder if:
    a) You are the customer who placed the master order.
    b) You are a staff member of the company selling the product.
    """
    def has_object_permission(self, request, view, obj):
        if request.user.is_superuser:
            return True
        if not (request.user and request.user.is_authenticated):
            return False

        # If it's a VendorOrder, check buyer or company membership
        if isinstance(obj, VendorOrder):
            is_buyer = obj.master.user == request.user
            roles = ["owner", "admin", "staff"]
            if request.method in SAFE_METHODS:
                roles.append("viewer")
            is_staff = CompanyUser.objects.filter(
                company=obj.company,
                user=request.user,
                role__in=roles,
                is_active=True,
            ).exists()
            return is_buyer or is_staff
            
        return False


class IsOrderOwner(BasePermission):
    """Strict: only the customer who placed the MasterOrder (or superuser)."""
    def has_object_permission(self, request, view, obj):
        if request.user.is_superuser:
            return True
        if isinstance(obj, MasterOrder):
            return obj.user == request.user
        if isinstance(obj, VendorOrder):
            return obj.master.user == request.user
        return False


class IsAuthenticatedCustomer(BasePermission):
    def has_permission(self, request, view):
        return request.user and request.user.is_authenticated


class IsCompanyStaffOrDriver(BasePermission):
    """
    Allow access to Company Staff (for all deliveries in their company)
    or the assigned Driver (only for their specific delivery).
    """
    def has_permission(self, request, view):
        return request.user and request.user.is_authenticated

    def has_object_permission(self, request, view, obj):
        if request.user.is_superuser:
            return True
            
        # If user is the assigned delivery person
        if getattr(obj, "delivery_person", None) == request.user:
            return True
            
        # Bypass global helper entirely to avoid generic PK bugs
        # Since this permission is ONLY used for DeliveryAssignment, we know the object structure
        vo = getattr(obj, "vendor_order", None)
        if not vo:
            return False
            
        company = vo.company
        if not company:
            return False
            
        return CompanyUser.objects.filter(
            company=company, 
            user=request.user, 
            role__in=["owner", "admin", "staff"]
        ).exists()


class IsSuperUser(BasePermission):
    """Access strictly limited to Django superusers."""
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_superuser)


class IsSuperUserOrReadOnly(BasePermission):
    """Read: Anyone. Write: Only Superusers."""
    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        return bool(request.user and request.user.is_superuser)


class IsSuperUserOrCompanyViewerReadOnly(BasePermission):
    """
    Platform-wide resources (e.g. advertisements):
    - Superuser: full access (list, create, update, delete)
    - Company role 'viewer': read-only (GET, HEAD, OPTIONS)
    - Other roles: denied
    """
    message = "Only superadmins can modify platform ads. Viewers have read-only access."

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        if request.user.is_superuser:
            return True
        if request.method in SAFE_METHODS:
            return CompanyUser.objects.filter(
                user=request.user,
                role="viewer",
                is_active=True,
            ).exists()
        return False

    def has_object_permission(self, request, view, obj):
        return self.has_permission(request, view)


class IsReceiptStaff(BasePermission):
    """
    Allow access to a BankTransferReceipt if:
    a) You are a superuser.
    b) You are staff of the vendor company associated with the order.
    """
    def has_permission(self, request, view):
        return request.user and request.user.is_authenticated

    def has_object_permission(self, request, view, obj):
        if request.user.is_superuser:
            return True
        
        from payments.models import BankTransferReceipt
        if not isinstance(obj, BankTransferReceipt):
            return False
            
        # Get all companies involved in the master order
        master = obj.master_order
        company_ids = master.vendor_orders.values_list("company_id", flat=True)
        
        return CompanyUser.objects.filter(
            user=request.user, 
            company_id__in=company_ids, 
            role__in=["owner", "admin", "staff"]
        ).exists()

