# orders/tests_cod.py
from decimal import Decimal
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from users.models import CustomUser
from companies.models import Company, Category, SubCategory, CompanyUser
from catalog.models import CompanyProduct
from orders.models import MasterOrder, VendorOrder

class CODPaymentTests(APITestCase):
    def setUp(self):
        # Setup category/subcategory
        self.category = Category.objects.create(name="Food", slug="food", code="2")
        self.subcategory = SubCategory.objects.create(category=self.category, name="Meals", slug="meals", item_code="02")
        
        # Setup Company
        self.company = Company.objects.create(
            name="Test Restaurant", slug="test-restaurant", 
            category=self.category, sub_category=self.subcategory,
            minimum_order_total=Decimal("0.00"),
            tax_type="none"
        )
        
        # Admin user (superadmin)
        self.superadmin = CustomUser.objects.create_superuser(
            email="admin@qine.com", username="superadmin", password="password123"
        )

        # Company staff user
        self.staff_user = CustomUser.objects.create_user(
            email="staff@qine.com", username="staffuser", password="password123"
        )
        CompanyUser.objects.create(
            company=self.company, user=self.staff_user, role="staff"
        )

        # Unauthorized user
        self.other_user = CustomUser.objects.create_user(
            email="other@qine.com", username="otheruser", password="password123"
        )

        # Create MasterOrder and VendorOrder
        self.master_order = MasterOrder.objects.create(
            user=self.other_user,
            payment_method="cod",
            total_amount=Decimal("150.00"),
            status="pending"
        )
        self.vendor_order = VendorOrder.objects.create(
            master=self.master_order,
            company=self.company,
            subtotal=Decimal("150.00"),
            amount=Decimal("150.00"),
            status="confirmed"
        )

        self.confirm_url = reverse(
            "vendor-order-confirm-cod", 
            kwargs={"company_slug": self.company.slug, "pk": self.vendor_order.pk}
        )

    def test_unauthorized_user_cannot_confirm_cod(self):
        self.client.force_authenticate(user=self.other_user)
        response = self.client.post(self.confirm_url)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_company_staff_can_confirm_cod(self):
        self.client.force_authenticate(user=self.staff_user)
        self.assertEqual(self.master_order.status, "pending")
        self.assertEqual(self.master_order.payment_status, "Pay on Delivery")

        response = self.client.post(self.confirm_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # Reload from DB
        self.master_order.refresh_from_db()
        self.assertEqual(self.master_order.status, "paid")
        self.assertEqual(self.master_order.payment_status, "Paid")

    def test_superadmin_can_confirm_cod(self):
        self.client.force_authenticate(user=self.superadmin)
        response = self.client.post(self.confirm_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # Reload from DB
        self.master_order.refresh_from_db()
        self.assertEqual(self.master_order.status, "paid")

    def test_non_cod_order_cannot_be_confirmed(self):
        self.master_order.payment_method = "chapa"
        self.master_order.save()

        self.client.force_authenticate(user=self.superadmin)
        response = self.client.post(self.confirm_url)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("Only Cash on Delivery (COD) orders can be confirmed", response.data["detail"])
