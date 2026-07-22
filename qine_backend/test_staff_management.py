import os
import django
import json

# Set up Django environment
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'qine_backend.settings')
django.setup()

from django.test import RequestFactory
from users.views import CompanyStaffProfileView
from users.models import CustomUser
from companies.models import Company, CompanyUser
from rest_framework.test import force_authenticate

def test_unified_staff_update():
    # 1. Setup Data
    user = CustomUser.objects.filter(is_superuser=False).first()
    company = Company.objects.first()
    admin_user = CustomUser.objects.filter(is_superuser=True).first()

    if not user or not company or not admin_user:
        print("Required test data missing.")
        return

    # Ensure user is a member of the company
    membership, created = CompanyUser.objects.get_or_create(
        user=user, 
        company=company, 
        defaults={"role": "staff"}
    )
    
    print(f"Testing with User: {user.username}, Company: {company.slug}")
    print(f"Current Role: {membership.role}, Phone: {user.phone_number}")

    # 2. Prepare Request
    factory = RequestFactory()
    view = CompanyStaffProfileView.as_view()
    
    new_phone = "+251911000000"
    new_role = "delivery"
    
    data = {
        "phone_number": new_phone,
        "role": new_role
    }
    
    request = factory.patch(
        f'/api/v1/users/admin/companies/{company.slug}/staff/{user.id}/profile/',
        data=json.dumps(data),
        content_type='application/json'
    )
    
    # Authenticate as superadmin for testing ease (or a company admin)
    force_authenticate(request, user=admin_user)
    
    # 3. Execute
    response = view(request, company_slug=company.slug, pk=user.id)
    
    # 4. Verify
    if response.status_code == 200:
        user.refresh_from_db()
        membership.refresh_from_db()
        
        print("\n--- Test Successful ---")
        print(f"New Phone in DB: {user.phone_number}")
        print(f"New Role in DB: {membership.role}")
        print(f"API Response Data: {response.data}")
        
        assert user.phone_number == new_phone
        assert membership.role == new_role
        assert response.data["role"] == new_role
    else:
        print(f"\n--- Test Failed ---")
        print(f"Status Code: {response.status_code}")
        print(f"Response: {response.data}")

if __name__ == "__main__":
    test_unified_staff_update()
