# orders/tests.py
from decimal import Decimal
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from users.models import CustomUser
from companies.models import Company, Category, SubCategory, CompanyUser
from orders.models import MasterOrder, VendorOrder

class SelfPickupTests(APITestCase):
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

        # Customer who placed the order
        self.customer = CustomUser.objects.create_user(
            email="customer@qine.com", username="customer", password="password123"
        )

        # Other unrelated user
        self.other_user = CustomUser.objects.create_user(
            email="other@qine.com", username="otheruser", password="password123"
        )

    def test_customer_confirm_self_pickup_wrong_fulfillment_type(self):
        """Should fail if fulfillment type is delivery."""
        master_order = MasterOrder.objects.create(
            user=self.customer,
            payment_method="chapa",
            fulfillment_type="delivery",
            total_amount=Decimal("150.00"),
            status="paid"
        )
        vendor_order = VendorOrder.objects.create(
            master=master_order,
            company=self.company,
            subtotal=Decimal("150.00"),
            amount=Decimal("150.00"),
            status="confirmed"
        )
        url = reverse("customer-vendor-order-confirm-selfpickup", kwargs={"pk": vendor_order.pk})
        
        self.client.force_authenticate(user=self.customer)
        response = self.client.post(url)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["detail"], "Order is not a pickup order.")

    def test_customer_confirm_self_pickup_unpaid_chapa(self):
        """Should fail if payment method is chapa and status is not paid."""
        master_order = MasterOrder.objects.create(
            user=self.customer,
            payment_method="chapa",
            fulfillment_type="pickup",
            total_amount=Decimal("150.00"),
            status="pending"
        )
        vendor_order = VendorOrder.objects.create(
            master=master_order,
            company=self.company,
            subtotal=Decimal("150.00"),
            amount=Decimal("150.00"),
            status="confirmed"
        )
        url = reverse("customer-vendor-order-confirm-selfpickup", kwargs={"pk": vendor_order.pk})
        
        self.client.force_authenticate(user=self.customer)
        response = self.client.post(url)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("Payment must be completed before self-pickup", response.data["detail"])

    def test_customer_confirm_self_pickup_paid_chapa(self):
        """Should succeed if payment method is chapa and status is paid."""
        master_order = MasterOrder.objects.create(
            user=self.customer,
            payment_method="chapa",
            fulfillment_type="pickup",
            total_amount=Decimal("150.00"),
            status="paid"
        )
        vendor_order = VendorOrder.objects.create(
            master=master_order,
            company=self.company,
            subtotal=Decimal("150.00"),
            amount=Decimal("150.00"),
            status="confirmed"
        )
        url = reverse("customer-vendor-order-confirm-selfpickup", kwargs={"pk": vendor_order.pk})
        
        self.client.force_authenticate(user=self.customer)
        response = self.client.post(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        vendor_order.refresh_from_db()
        self.assertEqual(vendor_order.status, "fulfilled")

    def test_customer_confirm_self_pickup_cod_pending_payment(self):
        """Should succeed for COD order even if payment status is pending."""
        master_order = MasterOrder.objects.create(
            user=self.customer,
            payment_method="cod",
            fulfillment_type="pickup",
            total_amount=Decimal("150.00"),
            status="pending"
        )
        vendor_order = VendorOrder.objects.create(
            master=master_order,
            company=self.company,
            subtotal=Decimal("150.00"),
            amount=Decimal("150.00"),
            status="confirmed"
        )
        url = reverse("customer-vendor-order-confirm-selfpickup", kwargs={"pk": vendor_order.pk})
        
        self.client.force_authenticate(user=self.customer)
        response = self.client.post(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        vendor_order.refresh_from_db()
        self.assertEqual(vendor_order.status, "fulfilled")

    def test_non_owner_customer_confirm_self_pickup_gets_404(self):
        """Should return 404 if accessed by a customer who does not own the order."""
        master_order = MasterOrder.objects.create(
            user=self.customer,
            payment_method="cod",
            fulfillment_type="pickup",
            total_amount=Decimal("150.00"),
            status="pending"
        )
        vendor_order = VendorOrder.objects.create(
            master=master_order,
            company=self.company,
            subtotal=Decimal("150.00"),
            amount=Decimal("150.00"),
            status="confirmed"
        )
        url = reverse("customer-vendor-order-confirm-selfpickup", kwargs={"pk": vendor_order.pk})
        
        self.client.force_authenticate(user=self.other_user)
        response = self.client.post(url)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_vendor_confirm_pickup_payment_unauthorized(self):
        """Should deny access for non-vendor staff."""
        master_order = MasterOrder.objects.create(
            user=self.customer,
            payment_method="cod",
            fulfillment_type="pickup",
            total_amount=Decimal("150.00"),
            status="pending"
        )
        vendor_order = VendorOrder.objects.create(
            master=master_order,
            company=self.company,
            subtotal=Decimal("150.00"),
            amount=Decimal("150.00"),
            status="confirmed"
        )
        url = reverse("vendor-order-confirm-pickup-payment", kwargs={
            "company_slug": self.company.slug,
            "pk": vendor_order.pk
        })
        
        self.client.force_authenticate(user=self.customer)
        response = self.client.post(url)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_vendor_confirm_pickup_payment_success(self):
        """Should mark master order as paid when vendor staff confirms COD payment."""
        master_order = MasterOrder.objects.create(
            user=self.customer,
            payment_method="cod",
            fulfillment_type="pickup",
            total_amount=Decimal("150.00"),
            status="pending"
        )
        vendor_order = VendorOrder.objects.create(
            master=master_order,
            company=self.company,
            subtotal=Decimal("150.00"),
            amount=Decimal("150.00"),
            status="confirmed"
        )
        url = reverse("vendor-order-confirm-pickup-payment", kwargs={
            "company_slug": self.company.slug,
            "pk": vendor_order.pk
        })
        
        self.client.force_authenticate(user=self.staff_user)
        response = self.client.post(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        master_order.refresh_from_db()
        self.assertEqual(master_order.status, "paid")

    def test_vendor_confirm_pickup_payment_wrong_fulfillment(self):
        """Should fail if order is not self-pickup."""
        master_order = MasterOrder.objects.create(
            user=self.customer,
            payment_method="cod",
            fulfillment_type="delivery",
            total_amount=Decimal("150.00"),
            status="pending"
        )
        vendor_order = VendorOrder.objects.create(
            master=master_order,
            company=self.company,
            subtotal=Decimal("150.00"),
            amount=Decimal("150.00"),
            status="confirmed"
        )
        url = reverse("vendor-order-confirm-pickup-payment", kwargs={
            "company_slug": self.company.slug,
            "pk": vendor_order.pk
        })
        
        self.client.force_authenticate(user=self.staff_user)
        response = self.client.post(url)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("Only self-pickup orders can have payment confirmed", response.data["detail"])


class BankTransferReceiptUploadCycleTests(APITestCase):
    def setUp(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from payments.models import BankPaymentInfo

        self.category = Category.objects.create(name="Food", slug="food", code="2")
        self.subcategory = SubCategory.objects.create(category=self.category, name="Meals", slug="meals", item_code="02")
        self.company = Company.objects.create(
            name="Test Restaurant", slug="test-restaurant", 
            category=self.category, sub_category=self.subcategory,
            minimum_order_total=Decimal("0.00"),
            tax_type="none"
        )
        
        self.customer = CustomUser.objects.create_user(
            email="customer@qine.com", username="customer", password="password123"
        )

        self.master_order = MasterOrder.objects.create(
            user=self.customer,
            payment_method="bank_transfer",
            total_amount=Decimal("150.00"),
            status="payment_failed"
        )
        self.vendor_order = VendorOrder.objects.create(
            master=self.master_order,
            company=self.company,
            subtotal=Decimal("150.00"),
            amount=Decimal("150.00"),
            status="cancelled"
        )

        self.bank_info = BankPaymentInfo.objects.create(
            bank_name="Test Bank",
            account_name="Test Account",
            account_number="123456789",
            is_active=True
        )

        self.dummy_image = SimpleUploadedFile(
            name="receipt.jpg",
            content=b"dummycontent",
            content_type="image/jpeg"
        )

        from payments.models import BankTransferReceipt
        # Create an old rejected receipt to test history
        self.old_receipt = BankTransferReceipt.objects.create(
            master_order=self.master_order,
            bank_info=self.bank_info,
            bank_name="Old Bank",
            receipt_image=self.dummy_image,
            amount=Decimal("150.00"),
            status="rejected"
        )

        self.upload_url = reverse("upload-receipt", kwargs={"pk": self.master_order.pk})

    def test_upload_on_payment_failed_order_resets_status(self):
        """Uploading a new receipt on a failed order should reset both Master and Vendor order status to pending."""
        self.assertEqual(self.master_order.status, "payment_failed")
        self.assertEqual(self.vendor_order.status, "cancelled")

        self.client.force_authenticate(user=self.customer)
        data = {
            "bank_info": self.bank_info.id,
            "receipt_image": self.dummy_image,
            "amount": "150.00"
        }
        response = self.client.post(self.upload_url, data, format="multipart")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        # Reload from DB and assert statuses reset to pending
        self.master_order.refresh_from_db()
        self.vendor_order.refresh_from_db()

        self.assertEqual(self.master_order.status, "pending")
        self.assertEqual(self.vendor_order.status, "pending")

        # Verify receipt history matches expected structure
        self.assertIn("receipt_history", response.data)
        self.assertEqual(len(response.data["receipt_history"]), 1)

    def test_upload_blocked_when_already_paid(self):
        """Should fail to upload a receipt if the order is already marked as paid."""
        self.master_order.status = "paid"
        self.master_order.save()

        self.client.force_authenticate(user=self.customer)
        data = {
            "bank_info": self.bank_info.id,
            "receipt_image": self.dummy_image,
            "amount": "150.00"
        }
        response = self.client.post(self.upload_url, data, format="multipart")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["detail"], "This order is already paid.")


class VendorOrderReportIssueTests(APITestCase):
    def setUp(self):
        self.category = Category.objects.create(name="Food", slug="food", code="2")
        self.subcategory = SubCategory.objects.create(category=self.category, name="Meals", slug="meals", item_code="02")
        self.company = Company.objects.create(
            name="Test Restaurant", slug="test-restaurant", 
            category=self.category, sub_category=self.subcategory,
            minimum_order_total=Decimal("0.00"),
            tax_type="none"
        )
        self.customer = CustomUser.objects.create_user(
            email="customer@qine.com", username="customer", password="password123"
        )

    def test_report_issue_updates_delivery_assignment_status(self):
        from delivery.models import DeliveryAssignment

        master_order = MasterOrder.objects.create(
            user=self.customer,
            payment_method="chapa",
            fulfillment_type="delivery",
            total_amount=Decimal("150.00"),
            status="paid"
        )
        vendor_order = VendorOrder.objects.create(
            master=master_order,
            company=self.company,
            subtotal=Decimal("150.00"),
            amount=Decimal("150.00"),
            status="confirmed",
            delivery_status="delivered"
        )
        delivery = DeliveryAssignment.objects.create(
            vendor_order=vendor_order,
            status="delivered"
        )

        url = reverse("customer-vendor-order-report-issue", kwargs={"pk": vendor_order.pk})

        self.client.force_authenticate(user=self.customer)
        response = self.client.post(url, {"reason": "Delivered cold"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        vendor_order.refresh_from_db()
        delivery.refresh_from_db()

        self.assertEqual(vendor_order.status, "cancelled")
        self.assertEqual(vendor_order.delivery_status, "failed")
        self.assertEqual(delivery.status, "failed")


