# orders/tests_minimum_order.py
from decimal import Decimal
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from users.models import CustomUser
from companies.models import Company, Category, SubCategory
from catalog.models import CompanyProduct
from cart.models import Cart, CartItem
from orders.models import ShippingAddress

class MinimumOrderTotalTests(APITestCase):
    def setUp(self):
        # Setup category/subcategory
        self.category = Category.objects.create(name="Tech", slug="tech", code="1")
        self.subcategory = SubCategory.objects.create(category=self.category, name="Hardware", slug="hw", item_code="01")
        
        # Setup Company A (High minimum: 1000 ETB)
        self.company_a = Company.objects.create(
            name="Company A", slug="company-a", 
            category=self.category, sub_category=self.subcategory,
            minimum_order_total=Decimal("1000.00"),
            tax_type="none" # 0% tax for simplicity
        )
        
        # Setup Company B (Low minimum: 100 ETB)
        self.company_b = Company.objects.create(
            name="Company B", slug="company-b",
            category=self.category, sub_category=self.subcategory,
            minimum_order_total=Decimal("100.00"),
            tax_type="none"
        )

        # Products
        self.product_a = CompanyProduct.objects.create(
            company=self.company_a, title="A Item", sku="A1", price=Decimal("200.00"), stock=10
        )
        self.product_b = CompanyProduct.objects.create(
            company=self.company_b, title="B Item", sku="B1", price=Decimal("50.00"), stock=10
        )

        # User and Auth
        self.user = CustomUser.objects.create_user(email="buyer@qine.com", username="buyer", password="password123")
        self.client.force_authenticate(user=self.user)
        
        # Address
        self.address = ShippingAddress.objects.create(
            user=self.user, recipient_name="John", phone_number="0911",
            city="Addis", sub_city="Bole", woreda="01", house_number="123"
        )

        self.checkout_url = reverse("checkout")

    def test_single_vendor_below_minimum_fails(self):
        """Order fails if Company A total (200) < minimum (1000)."""
        cart = Cart.objects.create(user=self.user)
        CartItem.objects.create(cart=cart, company_product=self.product_a, qty=1, unit_price=self.product_a.price)

        payload = {
            "cart_id": cart.id,
            "payment_method": "cod",
            "shipping_address_id": self.address.id
        }
        
        response = self.client.post(self.checkout_url, payload)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("minimum_order_violations", response.data)
        self.assertTrue(any("Company A" in v for v in response.data["minimum_order_violations"]))

    def test_multi_vendor_one_below_minimum_fails(self):
        """
        Company A: 1 item (200) < 1000 (FAIL)
        Company B: 3 items (150) > 100 (PASS)
        The whole order should fail because Company A's rule is violated.
        """
        cart = Cart.objects.create(user=self.user)
        # Company A (Violation)
        CartItem.objects.create(cart=cart, company_product=self.product_a, qty=1, unit_price=self.product_a.price)
        # Company B (Satisfied)
        CartItem.objects.create(cart=cart, company_product=self.product_b, qty=3, unit_price=self.product_b.price)

        payload = {
            "cart_id": cart.id,
            "payment_method": "chapa", # Multi-vendor requires chapa
            "shipping_address_id": self.address.id
        }
        
        response = self.client.post(self.checkout_url, payload)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("Company A", str(response.data["minimum_order_violations"]))
        self.assertNotIn("Company B", str(response.data["minimum_order_violations"]))

    def test_minimum_met_succeeds(self):
        """Order succeeds if Company A total (1200) >= minimum (1000)."""
        cart = Cart.objects.create(user=self.user)
        CartItem.objects.create(cart=cart, company_product=self.product_a, qty=6, unit_price=self.product_a.price)

        payload = {
            "cart_id": cart.id,
            "payment_method": "chapa",
            "shipping_address_id": self.address.id
        }
        
        response = self.client.post(self.checkout_url, payload)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
