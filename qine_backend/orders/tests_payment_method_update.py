# orders/tests_payment_method_update.py
"""
Tests for PATCH /api/v1/orders/<pk>/payment-method/  (OrderPaymentMethodUpdateView).

The key behaviour under test is the 404 the user hit in Insomnia:
the view fetches the order with `get_object_or_404(MasterOrder, pk=pk, user=request.user)`,
so an order that exists but belongs to a DIFFERENT user is invisible and returns
404 "No MasterOrder matches the given query." — exactly the reported error.
"""
from decimal import Decimal
from unittest.mock import patch

from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from users.models import CustomUser
from companies.models import Company, Category, SubCategory
from orders.models import MasterOrder, VendorOrder


class OrderPaymentMethodUpdateTests(APITestCase):
    def setUp(self):
        self.category = Category.objects.create(name="Food", slug="food", code="2")
        self.subcategory = SubCategory.objects.create(
            category=self.category, name="Meals", slug="meals", item_code="02"
        )
        self.company = Company.objects.create(
            name="Test Restaurant", slug="test-restaurant",
            category=self.category, sub_category=self.subcategory,
            minimum_order_total=Decimal("0.00"), tax_type="none",
        )

        # The order owner
        self.owner = CustomUser.objects.create_user(
            email="owner@qine.com", username="owner", password="password123",
            first_name="Test", last_name="User",
        )
        # A different, unrelated customer
        self.other_user = CustomUser.objects.create_user(
            email="other@qine.com", username="otheruser", password="password123"
        )

        # A pending, single-vendor order owned by `owner`
        self.master_order = MasterOrder.objects.create(
            user=self.owner,
            payment_method="chapa",
            total_amount=Decimal("150.00"),
            status="pending",
        )
        self.vendor_order = VendorOrder.objects.create(
            master=self.master_order,
            company=self.company,
            subtotal=Decimal("150.00"),
            amount=Decimal("150.00"),
            status="pending",
        )

        self.url = reverse(
            "order-update-payment-method", kwargs={"pk": self.master_order.pk}
        )

    # ------------------------------------------------------------------ #
    # Reproduces the reported bug
    # ------------------------------------------------------------------ #
    def test_other_user_gets_404(self):
        """An authenticated user who does NOT own the order gets the exact
        404 the user saw in Insomnia."""
        self.client.force_authenticate(user=self.other_user)
        response = self.client.patch(self.url, {"payment_method": "cod"}, format="json")

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(response.data["detail"], "No MasterOrder matches the given query.")

    def test_unauthenticated_gets_401(self):
        response = self.client.patch(self.url, {"payment_method": "cod"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    # ------------------------------------------------------------------ #
    # The happy paths — proving the endpoint works for the real owner
    # ------------------------------------------------------------------ #
    def test_owner_can_switch_to_cod(self):
        self.client.force_authenticate(user=self.owner)
        response = self.client.patch(self.url, {"payment_method": "cod"}, format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["payment_mode"], "cod")
        self.master_order.refresh_from_db()
        self.assertEqual(self.master_order.payment_method, "cod")

    def test_owner_can_switch_to_bank_transfer(self):
        self.client.force_authenticate(user=self.owner)
        response = self.client.patch(
            self.url, {"payment_method": "bank_transfer"}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["payment_mode"], "bank_transfer")
        self.master_order.refresh_from_db()
        self.assertEqual(self.master_order.payment_method, "bank_transfer")

    @patch("orders.views.initialize_chapa_payment")
    def test_owner_can_switch_to_chapa(self, mock_chapa):
        """The exact request the user sent in Insomnia ({"payment_method": "chapa"}),
        but as the order owner. Chapa's network call is mocked."""
        mock_chapa.return_value = {
            "status": "success",
            "data": {"checkout_url": "https://checkout.chapa.test/abc123"},
        }
        self.client.force_authenticate(user=self.owner)
        response = self.client.patch(self.url, {"payment_method": "chapa"}, format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["payment_url"], "https://checkout.chapa.test/abc123")
        mock_chapa.assert_called_once()
        self.master_order.refresh_from_db()
        self.assertEqual(self.master_order.payment_method, "chapa")

    # ------------------------------------------------------------------ #
    # Guard rails
    # ------------------------------------------------------------------ #
    def test_invalid_payment_method_rejected(self):
        self.client.force_authenticate(user=self.owner)
        response = self.client.patch(
            self.url, {"payment_method": "bitcoin"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["detail"], "Invalid payment method.")

    def test_non_pending_order_rejected(self):
        self.master_order.status = "paid"
        self.master_order.save(update_fields=["status"])

        self.client.force_authenticate(user=self.owner)
        response = self.client.patch(self.url, {"payment_method": "cod"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("pending orders", response.data["detail"])

    def test_post_method_not_allowed(self):
        """The endpoint only implements PATCH. Sending POST (a common Insomnia
        mistake) returns 405, not 404 — useful to distinguish the two."""
        self.client.force_authenticate(user=self.owner)
        response = self.client.post(self.url, {"payment_method": "cod"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)
