import os
import django
from django.test import Client
from django.urls import reverse
from rest_framework import status

# Setup Django
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "qine_backend.settings")
django.setup()

from users.models import CustomUser
from companies.models import Company
from catalog.models import GlobalProduct, CompanyProduct
from cart.models import Cart, CartItem

def reproduce():
    client = Client()
    
    # 1. Create a test customer
    email = "testuser@example.com"
    password = "password123"
    user, created = CustomUser.objects.get_or_create(
        email=email,
        defaults={"username": "testuser", "phone_number": "0911223344"}
    )
    if created:
        user.set_password(password)
        user.save()
    
    # 2. Create a test company and product
    company, _ = Company.objects.get_or_create(
        slug="test-comp",
        defaults={"name": "Test Comp"}
    )
    
    product, _ = CompanyProduct.objects.get_or_create(
        company=company,
        sku="TEST-SKU-1",
        defaults={"title": "Test Product", "price": "100.00", "stock": 10, "is_active": True}
    )
    
    # 3. Log in (using force_authenticate if possible, but Client.login is easier)
    client.login(email=email, password=password)
    
    # 4. Attempt to add item to cart
    url = "/api/v1/cart/items/"
    data = {
        "company_product": product.id,
        "qty": 2
    }
    
    print(f"Adding product {product.id} to cart...")
    try:
        response = client.post(url, data=data, content_type="application/json")
        if response.status_code == 201:
            print("✅ Successfully added to cart (unexpected, should have failed according to user)")
        else:
            print(f"❌ Failed with status code {response.status_code}")
            print(f"Response data: {response.data}")
    except Exception as e:
        print(f"🔥 Caught exception: {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    reproduce()
