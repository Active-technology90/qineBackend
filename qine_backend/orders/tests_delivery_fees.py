# orders/tests_delivery_fees.py
import math
from decimal import Decimal
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from users.models import CustomUser
from companies.models import Company, Category, SubCategory, CompanyUser
from catalog.models import CompanyProduct
from cart.models import Cart, CartItem
from orders.models import ShippingAddress, MasterOrder, VendorOrder
from orders.services import calculate_haversine_distance, perform_checkout


class DeliveryFeeTests(APITestCase):
    def setUp(self):
        # 1. Setup category/subcategory
        self.category = Category.objects.create(name="Food", slug="food", code="2")
        self.subcategory = SubCategory.objects.create(category=self.category, name="Meals", slug="meals", item_code="02")
        
        # 2. Setup Companies
        # Company A: rate 10 ETB/km, located at Bole, Addis Ababa (9.003, 38.789)
        self.company_a = Company.objects.create(
            name="Restaurant A", slug="restaurant-a",
            category=self.category, sub_category=self.subcategory,
            minimum_order_total=Decimal("0.00"),
            tax_type="none",
            latitude=Decimal("9.003000"),
            longitude=Decimal("38.789000"),
            delivery_fee_per_km=Decimal("10.00")
        )
        # Company B: rate 15 ETB/km, located at Piazza, Addis Ababa (9.035, 38.752)
        self.company_b = Company.objects.create(
            name="Restaurant B", slug="restaurant-b",
            category=self.category, sub_category=self.subcategory,
            minimum_order_total=Decimal("0.00"),
            tax_type="none",
            latitude=Decimal("9.035000"),
            longitude=Decimal("38.752000"),
            delivery_fee_per_km=Decimal("15.00")
        )

        # 3. Setup Products
        self.product_a = CompanyProduct.objects.create(
            company=self.company_a, title="Burger", price=Decimal("100.00"), stock=50, is_active=True
        )
        self.product_b = CompanyProduct.objects.create(
            company=self.company_b, title="Pizza", price=Decimal("200.00"), stock=30, is_active=True
        )

        # 4. Setup Users
        self.customer = CustomUser.objects.create_user(
            email="customer@qine.com", username="customer", password="password123"
        )
        self.superadmin = CustomUser.objects.create_superuser(
            email="admin@qine.com", username="superadmin", password="password123"
        )
        self.owner_a = CustomUser.objects.create_user(
            email="owner_a@qine.com", username="owner_a", password="password123"
        )
        CompanyUser.objects.create(
            company=self.company_a, user=self.owner_a, role="owner"
        )
        self.staff_a = CustomUser.objects.create_user(
            email="staff_a@qine.com", username="staff_a", password="password123"
        )
        CompanyUser.objects.create(
            company=self.company_a, user=self.staff_a, role="staff"
        )

        # 5. Setup Customer Shipping Address
        # Located at Saris, Addis Ababa (8.972, 38.753)
        self.shipping_address = ShippingAddress.objects.create(
            user=self.customer, recipient_name="Kaleb", phone_number="0911223344",
            city="Addis Ababa", sub_city="Nifas Silk", woreda="01", house_number="123",
            latitude=Decimal("8.972000"), longitude=Decimal("38.753000"),
            is_default=True
        )

        # 6. Setup Cart
        self.cart = Cart.objects.create(user=self.customer)

    def test_haversine_formula_math(self):
        # Haversine distance between Bole (9.003, 38.789) and Saris (8.972, 38.753)
        # Manually: lat diff ~0.031 deg, lon diff ~0.036 deg. Great-circle distance is approx ~5.38 km
        dist = calculate_haversine_distance(
            Decimal("9.003000"), Decimal("38.789000"),
            Decimal("8.972000"), Decimal("38.753000")
        )
        self.assertAlmostEqual(dist, 5.38, delta=0.5)

        # Test with None values
        self.assertEqual(calculate_haversine_distance(None, 38.789, 9.003, None), 0.0)

    def test_single_vendor_delivery_fee_checkout(self):
        # Add product A to cart
        CartItem.objects.create(cart=self.cart, company_product=self.product_a, qty=2, unit_price=self.product_a.price)

        shipping_data = {
            "recipient_name": self.shipping_address.recipient_name,
            "recipient_phone": self.shipping_address.phone_number,
            "shipping_address_id": self.shipping_address.id
        }

        master_order, _ = perform_checkout(
            self.customer, self.cart.id,
            shipping_data=shipping_data,
            payment_method="chapa",
            fulfillment_type="delivery"
        )

        # Distance Bole (9.003, 38.789) to Saris (8.972, 38.753) is ~5.38 km
        # Delivery fee = 5.38 * 10.00 = ~53.80 ETB
        # Subtotal = 2 * 100 = 200.00 ETB
        # Total amount = 200.00 + 53.80 = ~253.80 ETB

        self.assertEqual(master_order.vendor_orders.count(), 1)
        vo = master_order.vendor_orders.first()
        
        self.assertGreater(vo.delivery_fee, Decimal("0.00"))
        self.assertAlmostEqual(float(vo.delivery_fee), 53.8, delta=5.0)
        self.assertEqual(master_order.delivery_fee, vo.delivery_fee)
        self.assertEqual(master_order.total_amount, vo.amount)
        self.assertEqual(vo.amount, vo.subtotal + vo.tax_amount + vo.delivery_fee)

    def test_multi_vendor_delivery_fee_checkout(self):
        # Add products A and B to cart
        CartItem.objects.create(cart=self.cart, company_product=self.product_a, qty=1, unit_price=self.product_a.price)
        CartItem.objects.create(cart=self.cart, company_product=self.product_b, qty=1, unit_price=self.product_b.price)

        shipping_data = {
            "recipient_name": self.shipping_address.recipient_name,
            "recipient_phone": self.shipping_address.phone_number,
            "shipping_address_id": self.shipping_address.id
        }

        master_order, _ = perform_checkout(
            self.customer, self.cart.id,
            shipping_data=shipping_data,
            payment_method="chapa",
            fulfillment_type="delivery"
        )

        self.assertEqual(master_order.vendor_orders.count(), 2)
        vo_a = master_order.vendor_orders.get(company=self.company_a)
        vo_b = master_order.vendor_orders.get(company=self.company_b)

        # Company A delivery fee: Bole -> Saris = ~5.38 km * 10.00 = ~53.80 ETB
        # Company B delivery fee: Piazza -> Saris = ~6.98 km * 15.00 = ~104.70 ETB
        # Total delivery fee = 53.80 + 104.70 = ~158.50 ETB

        self.assertGreater(vo_a.delivery_fee, Decimal("0.00"))
        self.assertGreater(vo_b.delivery_fee, Decimal("0.00"))
        
        expected_total_fee = vo_a.delivery_fee + vo_b.delivery_fee
        self.assertEqual(master_order.delivery_fee, expected_total_fee)
        
        expected_total_amount = Decimal("300.00") + expected_total_fee # Items subtotal = 100 + 200 = 300
        self.assertEqual(master_order.total_amount, expected_total_amount)

    def test_pickup_incurs_no_delivery_fee(self):
        CartItem.objects.create(cart=self.cart, company_product=self.product_a, qty=2, unit_price=self.product_a.price)

        master_order, _ = perform_checkout(
            self.customer, self.cart.id,
            shipping_data={},
            payment_method="chapa",
            fulfillment_type="pickup"
        )

        self.assertEqual(master_order.delivery_fee, Decimal("0.00"))
        self.assertEqual(master_order.total_amount, Decimal("200.00"))
        self.assertEqual(master_order.vendor_orders.first().delivery_fee, Decimal("0.00"))

    def test_missing_coordinates_incurs_no_delivery_fee(self):
        # Set company coordinate to None
        self.company_a.latitude = None
        self.company_a.longitude = None
        self.company_a.save()

        CartItem.objects.create(cart=self.cart, company_product=self.product_a, qty=2, unit_price=self.product_a.price)

        shipping_data = {
            "recipient_name": self.shipping_address.recipient_name,
            "recipient_phone": self.shipping_address.phone_number,
            "shipping_address_id": self.shipping_address.id
        }

        master_order, _ = perform_checkout(
            self.customer, self.cart.id,
            shipping_data=shipping_data,
            payment_method="chapa",
            fulfillment_type="delivery"
        )

        self.assertEqual(master_order.delivery_fee, Decimal("0.00"))
        self.assertEqual(master_order.total_amount, Decimal("200.00"))

    def test_security_delivery_settings_read_only_rules(self):
        # Get url for company update
        url = reverse("company-detail", kwargs={"slug": self.company_a.slug})
        
        payload = {
            "latitude": 8.0,
            "longitude": 38.0,
            "delivery_fee_per_km": 50.00
        }

        # 1. Standard customer cannot edit delivery settings (gets 403 Forbidden)
        self.client.force_authenticate(user=self.customer)
        response = self.client.patch(url, payload)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        # Fields should remain unchanged
        self.company_a.refresh_from_db()
        self.assertNotEqual(self.company_a.delivery_fee_per_km, Decimal("50.00"))

        # 2. Company Staff (non-owner/non-admin) cannot edit delivery settings (gets 403 Forbidden)
        self.client.force_authenticate(user=self.staff_a)
        response = self.client.patch(url, payload)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.company_a.refresh_from_db()
        self.assertNotEqual(self.company_a.delivery_fee_per_km, Decimal("50.00"))

        # 3. Company Owner CAN edit delivery settings
        self.client.force_authenticate(user=self.owner_a)
        response = self.client.patch(url, payload)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.company_a.refresh_from_db()
        self.assertEqual(self.company_a.delivery_fee_per_km, Decimal("50.00"))
        self.assertEqual(self.company_a.latitude, Decimal("8.000000"))

        # 4. Superadmin CAN edit delivery settings
        self.client.force_authenticate(user=self.superadmin)
        response = self.client.patch(url, {"delivery_fee_per_km": 99.00})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.company_a.refresh_from_db()
        self.assertEqual(self.company_a.delivery_fee_per_km, Decimal("99.00"))
