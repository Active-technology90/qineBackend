# seed_data.py
import os
import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "qine_backend.settings")
django.setup()

from users.models import CustomUser
from companies.models import Company, CompanyUser
from catalog.models import GlobalProduct, CompanyProduct


def run():
    # 1. Create a test customer
    customer, created = CustomUser.objects.get_or_create(
        email="customer@example.com",
        defaults={
            "username": "customer1",
            "first_name": "Test",
            "last_name": "Customer",
            "phone_number": "0911111111",
        },
    )
    if created:
        customer.set_password("pass1234")
        customer.save()

    # 2. Create a vendor/admin user
    vendor_admin, created = CustomUser.objects.get_or_create(
        email="vendor@example.com",
        defaults={
            "username": "vendor1",
            "first_name": "Vendor",
            "last_name": "Admin",
            "phone_number": "0922222222",
        },
    )
    if created:
        vendor_admin.set_password("pass1234")
        vendor_admin.save()

    # 3. Create a company
    company, _ = Company.objects.get_or_create(
        slug="test-company",
        defaults={
            "name": "Test Company",
            "business_type": "Store",
        },
    )

    # Link vendor_admin as company admin
    CompanyUser.objects.get_or_create(company=company, user=vendor_admin, role="admin")

    # 4. Create a global product
    gprod, _ = GlobalProduct.objects.get_or_create(
        canonical_title="Test Bread",
        defaults={
            "family": "Food",
            "canonical_description": "Fresh baked bread",
            "canonical_images": [],
        },
    )

    # 5. Create a company product linked to company + global product
    cprod, _ = CompanyProduct.objects.get_or_create(
        company=company,
        sku="SKU123",
        defaults={
            "global_product": gprod,
            "title": "Test Bread (Local)",
            "description": "Our own version of fresh bread",
            "price": "100.00",
            "currency": "ETB",
            "stock": 50,
            "active": True,
            "attributes": {"size": "1 loaf"},
        },
    )

    print("✅ Seed data created successfully:")
    print(f"Customer login: customer@example.com / pass1234")
    print(f"Vendor login: vendor@example.com / pass1234")
    print(f"Company slug: {company.slug}")
    print(f"Global Product ID: {gprod.id}")
    print(f"Company Product ID: {cprod.id}")


if __name__ == "__main__":
    run()
