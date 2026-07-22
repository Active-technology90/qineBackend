# notifications/tests_phase1_wiring.py
"""
Phase 1: verify the order/delivery lifecycle creates the right Notification rows
for the right recipients on the right target app.

Notifications are fired via transaction.on_commit, which Django's TestCase does
NOT run automatically — so each triggering action is wrapped in
self.captureOnCommitCallbacks(execute=True). No FCM is involved here: notify()
only writes outbox rows, so nothing needs mocking.
"""
from decimal import Decimal

from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from users.models import CustomUser
from companies.models import Company, Category, SubCategory, CompanyUser
from catalog.models import CompanyProduct
from cart.models import Cart, CartItem
from orders.models import MasterOrder, VendorOrder
from orders.services import perform_checkout, confirm_vendor_order
from delivery.models import DeliveryAssignment
from notifications.models import Notification


class Phase1WiringTests(APITestCase):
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

        self.customer = CustomUser.objects.create_user(
            email="cust@qine.com", username="cust", password="pw"
        )
        self.staff = CustomUser.objects.create_user(
            email="staff@qine.com", username="staff", password="pw"
        )
        CompanyUser.objects.create(company=self.company, user=self.staff, role="admin")

        self.driver = CustomUser.objects.create_user(
            email="driver@qine.com", username="driver", password="pw"
        )
        CompanyUser.objects.create(
            company=self.company, user=self.driver, role="delivery", is_active=True
        )

        self.superadmin = CustomUser.objects.create_superuser(
            email="admin@qine.com", username="super", password="pw"
        )

    # ── helpers ──────────────────────────────────────────────────
    def _master(self, status_="paid", payment_method="chapa"):
        return MasterOrder.objects.create(
            user=self.customer, payment_method=payment_method,
            total_amount=Decimal("150.00"), status=status_,
        )

    def _vendor_order(self, master, status_="confirmed"):
        return VendorOrder.objects.create(
            master=master, company=self.company,
            subtotal=Decimal("150.00"), amount=Decimal("150.00"), status=status_,
        )

    # ── vendor: new (paid) order ─────────────────────────────────
    def test_confirm_vendor_order_notifies_company_staff(self):
        master = self._master(status_="paid")
        vo = self._vendor_order(master, status_="pending")

        with self.captureOnCommitCallbacks(execute=True):
            confirm_vendor_order(vo)

        n = Notification.objects.get(event="vendororder.new")
        self.assertEqual(n.recipient, self.staff)
        self.assertEqual(n.target_app, "admin")
        self.assertIn(str(vo.id), n.body)

    def test_confirm_vendor_order_is_idempotent(self):
        master = self._master(status_="paid")
        vo = self._vendor_order(master, status_="pending")
        with self.captureOnCommitCallbacks(execute=True):
            confirm_vendor_order(vo)
            confirm_vendor_order(vo)  # second call is a no-op
        self.assertEqual(Notification.objects.filter(event="vendororder.new").count(), 1)

    # ── customer: payment received ───────────────────────────────
    def test_cod_checkout_notifies_vendor_only(self):
        product = CompanyProduct.objects.create(
            company=self.company, sku="SKU1", title="Burger",
            price=Decimal("75.00"), stock=10,
        )
        cart = Cart.objects.create(user=self.customer)
        CartItem.objects.create(cart=cart, company_product=product, qty=2, unit_price=Decimal("75.00"))

        with self.captureOnCommitCallbacks(execute=True):
            perform_checkout(self.customer, cart.id, payment_method="cod", fulfillment_type="pickup")

        n = Notification.objects.get(event="vendororder.new")
        self.assertEqual(n.recipient, self.staff)
        self.assertEqual(n.target_app, "admin")
        # COD does not produce a customer "paid" notification at checkout.
        self.assertFalse(Notification.objects.filter(event="order.paid").exists())

    # ── customer: preparing ──────────────────────────────────────
    def test_prepare_notifies_customer(self):
        master = self._master(status_="paid")
        vo = self._vendor_order(master, status_="confirmed")
        self.client.force_authenticate(self.superadmin)
        url = reverse("vendor-order-prepare", kwargs={"company_slug": self.company.slug, "pk": vo.pk})

        with self.captureOnCommitCallbacks(execute=True):
            resp = self.client.post(url)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

        n = Notification.objects.get(event="vendororder.preparing")
        self.assertEqual(n.recipient, self.customer)
        self.assertEqual(n.target_app, "customer")

    # ── delivery: assigned ───────────────────────────────────────
    def test_delivery_assignment_notifies_driver(self):
        master = self._master(status_="paid")
        vo = self._vendor_order(master)
        self.client.force_authenticate(self.superadmin)
        url = reverse("delivery-list-create")

        with self.captureOnCommitCallbacks(execute=True):
            resp = self.client.post(
                url, {"vendor_order": vo.id, "delivery_person": self.driver.id, "status": "pending"},
                format="json",
            )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)

        n = Notification.objects.get(event="delivery.assigned")
        self.assertEqual(n.recipient, self.driver)
        self.assertEqual(n.target_app, "delivery")

    # ── delivery: progress to customer ───────────────────────────
    def test_out_for_delivery_notifies_customer(self):
        master = self._master(status_="paid")
        vo = self._vendor_order(master)
        delivery = DeliveryAssignment.objects.create(
            vendor_order=vo, delivery_person=self.driver, status="picked_up"
        )
        self.client.force_authenticate(self.driver)
        url = reverse("delivery-status-update", kwargs={"pk": delivery.pk})

        with self.captureOnCommitCallbacks(execute=True):
            resp = self.client.patch(url, {"status": "out_for_delivery"}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

        n = Notification.objects.get(event="delivery.out_for_delivery")
        self.assertEqual(n.recipient, self.customer)
        self.assertEqual(n.target_app, "customer")

    def test_delivered_notifies_customer(self):
        master = self._master(status_="paid")
        vo = self._vendor_order(master)
        delivery = DeliveryAssignment.objects.create(
            vendor_order=vo, delivery_person=self.driver, status="out_for_delivery"
        )
        self.client.force_authenticate(self.driver)
        url = reverse("delivery-status-update", kwargs={"pk": delivery.pk})

        with self.captureOnCommitCallbacks(execute=True):
            resp = self.client.patch(url, {"status": "delivered"}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

        n = Notification.objects.get(event="delivery.delivered")
        self.assertEqual(n.recipient, self.customer)
        self.assertEqual(n.target_app, "customer")
