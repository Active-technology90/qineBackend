from django.test import TestCase
from django.core.exceptions import ValidationError
from django.utils import timezone
from datetime import timedelta
from unittest.mock import patch
from companies.models import Company, Category, SubCategory
from catalog.models import CompanyProduct
from ads.models import Advertisement
from .models import SubscriptionPlan, CompanySubscription, SubscriptionPayment


class SubscriptionValidationTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(name="Retail", slug="retail", code="1")
        self.sub_category = SubCategory.objects.create(category=self.category, name="Groceries", slug="groceries", item_code="01")
        
        self.company = Company.objects.create(
            name="Test Store",
            slug="test-store",
            category=self.category,
            sub_category=self.sub_category,
        )

        self.plan_basic = SubscriptionPlan.objects.create(
            name="Basic", price=100.00,
            can_ad_home_page=False,
            max_featured_products=0
        )
        self.plan_pro = SubscriptionPlan.objects.create(
            name="Pro", price=500.00,
            can_ad_home_page=True,
            max_featured_products=2
        )

    def test_ad_creation_without_subscription_fails(self):
        ad = Advertisement(
            title="Test Ad",
            company=self.company,
            target_pages=["home"]
        )
        with self.assertRaises(ValidationError) as context:
            ad.clean()
        self.assertIn("must have an active subscription", str(context.exception))

    def test_ad_creation_with_basic_plan_fails_on_home(self):
        CompanySubscription.objects.create(company=self.company, plan=self.plan_basic)
        ad = Advertisement(
            title="Test Ad",
            company=self.company,
            target_pages=["home"]
        )
        with self.assertRaises(ValidationError) as context:
            ad.clean()
        self.assertIn("does not allow ads on the home page", str(context.exception))

    def test_ad_creation_with_pro_plan_succeeds_on_home(self):
        CompanySubscription.objects.create(company=self.company, plan=self.plan_pro)
        ad = Advertisement(
            title="Test Ad",
            company=self.company,
            target_pages=["home"]
        )
        ad.clean()
        self.assertTrue(True)

    def test_featured_product_without_subscription_fails(self):
        product = CompanyProduct(
            company=self.company,
            sku="SKU1",
            title="Prod 1",
            price=10.00,
            is_featured=True
        )
        with self.assertRaises(ValidationError) as context:
            product.clean()
        self.assertIn("must have an active subscription", str(context.exception))

    def test_featured_product_limit_enforced(self):
        CompanySubscription.objects.create(company=self.company, plan=self.plan_pro)
        
        for i in range(2):
            prod = CompanyProduct.objects.create(
                company=self.company, sku=f"SKU{i}", title=f"Prod {i}", price=10.00, is_featured=True
            )
            prod.clean()
            
        prod3 = CompanyProduct(company=self.company, sku="SKU3", title="Prod 3", price=10.00, is_featured=True)
        with self.assertRaises(ValidationError) as context:
            prod3.clean()
        self.assertIn("Subscription limit reached", str(context.exception))


class SubscriptionPaymentTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(name="Retail", slug="retail", code="1")
        self.sub_category = SubCategory.objects.create(category=self.category, name="Groceries", slug="groceries", item_code="01")
        
        # Create plans BEFORE company so post_save signal can provision free tier
        self.plan_basic = SubscriptionPlan.objects.create(name="Basic", price=100.00)
        self.plan_free = SubscriptionPlan.objects.create(name="Free", price=0.00)
        self.plan_pro = SubscriptionPlan.objects.create(name="Pro", price=500.00)

        self.company = Company.objects.create(name="Test Store", slug="test-store", category=self.category, sub_category=self.sub_category)

    @patch('subscriptions.views.verify_chapa_payment')
    def test_webhook_verification_updates_subscription(self, mock_verify):
        self.assertEqual(self.company.subscriptions.count(), 1)
        self.assertEqual(self.company.subscriptions.first().plan.price, 0)
        
        payment = SubscriptionPayment.objects.create(
            company=self.company, plan=self.plan_pro,
            amount=self.plan_pro.price, tx_ref="test_tx_ref_123", status="pending"
        )
        
        mock_verify.return_value = {"status": "success", "data": {"status": "success"}}
        
        from django.test import RequestFactory
        from subscriptions.views import SubscriptionChapaWebhookView
        
        factory = RequestFactory()
        request = factory.get('/api/v1/subscriptions/webhook/chapa/', {'tx_ref': 'test_tx_ref_123'})
        response = SubscriptionChapaWebhookView.as_view()(request)
        
        self.assertEqual(response.status_code, 200)
        
        payment.refresh_from_db()
        self.assertEqual(payment.status, "success")
        
        active_sub = self.company.subscriptions.filter(is_active=True).first()
        self.assertEqual(active_sub.plan, self.plan_pro)
        
        inactive_subs = self.company.subscriptions.filter(is_active=False)
        self.assertEqual(inactive_subs.count(), 1)
        self.assertEqual(inactive_subs.first().plan, self.plan_free)

    @patch('subscriptions.views.verify_chapa_payment')
    def test_pending_payment_not_marked_as_failed(self, mock_verify):
        """If Chapa returns pending, we should NOT mark the payment as failed."""
        payment = SubscriptionPayment.objects.create(
            company=self.company, plan=self.plan_pro,
            amount=self.plan_pro.price, tx_ref="test_pending_ref", status="pending"
        )
        
        mock_verify.return_value = {"status": "success", "data": {"status": "pending"}}
        
        from django.test import RequestFactory
        from subscriptions.views import SubscriptionChapaWebhookView
        
        factory = RequestFactory()
        request = factory.get('/api/v1/subscriptions/webhook/chapa/', {'tx_ref': 'test_pending_ref'})
        response = SubscriptionChapaWebhookView.as_view()(request)
        
        self.assertEqual(response.status_code, 400)
        payment.refresh_from_db()
        self.assertEqual(payment.status, "pending")

    @patch('subscriptions.views.initialize_chapa_payment')
    def test_initialize_embeds_tx_ref_in_return_url(self, mock_chapa_init):
        """The return_url sent to Chapa must contain our sub_tx_ref."""
        mock_chapa_init.return_value = {
            "status": "success",
            "data": {"checkout_url": "https://checkout.chapa.co/test"}
        }
        
        from django.contrib.auth import get_user_model
        User = get_user_model()
        user = User.objects.create_user(
            username="testvendor", email="test@test.com", password="pass123",
            first_name="Test", last_name="Vendor"
        )
        from companies.models import CompanyUser
        CompanyUser.objects.create(user=user, company=self.company, role="admin")
        
        from rest_framework.test import APIRequestFactory, force_authenticate
        from subscriptions.views import InitializeSubscriptionPaymentView
        
        factory = APIRequestFactory()
        request = factory.post('/api/v1/subscriptions/initialize/', {
            "plan_id": self.plan_pro.id,
            "company_slug": self.company.slug,
            "return_url": "http://localhost:5173/dashboard"
        }, format='json')
        force_authenticate(request, user=user)
        
        response = InitializeSubscriptionPaymentView.as_view()(request)
        
        self.assertEqual(response.status_code, 200)
        
        call_args = mock_chapa_init.call_args
        called_return_url = call_args.kwargs.get("return_url") or call_args[1].get("return_url", "")
        self.assertIn("sub_tx_ref=sub_txn_", called_return_url)
        self.assertIn("http://localhost:5173/dashboard", called_return_url)


class SubscriptionLifecycleTests(TestCase):
    """Tests for the professional subscription lifecycle: expiry, upgrades, downgrades."""
    
    def setUp(self):
        self.category = Category.objects.create(name="Retail", slug="retail", code="1")
        self.sub_category = SubCategory.objects.create(category=self.category, name="Groceries", slug="groceries", item_code="01")
        
        self.plan_free = SubscriptionPlan.objects.create(name="Free", price=0.00)
        self.plan_basic = SubscriptionPlan.objects.create(name="Basic", price=500.00)
        self.plan_pro = SubscriptionPlan.objects.create(name="Pro", price=1000.00)
        
        self.company = Company.objects.create(name="Lifecycle Co", slug="lifecycle-co", category=self.category, sub_category=self.sub_category)
        
        from django.contrib.auth import get_user_model
        User = get_user_model()
        self.user = User.objects.create_user(
            username="lcuser", email="lc@test.com", password="pass123",
            first_name="LC", last_name="User"
        )
        from companies.models import CompanyUser
        CompanyUser.objects.create(user=self.user, company=self.company, role="admin")

    @patch('subscriptions.views.verify_chapa_payment')
    def test_end_date_set_on_paid_subscription(self, mock_verify):
        """Paid subscriptions must have end_date = start_date + 30 days."""
        payment = SubscriptionPayment.objects.create(
            company=self.company, plan=self.plan_basic,
            amount=self.plan_basic.price, tx_ref="lifecycle_1", status="pending"
        )
        
        mock_verify.return_value = {"status": "success", "data": {"status": "success"}}
        
        from django.test import RequestFactory
        from subscriptions.views import SubscriptionChapaWebhookView
        
        factory = RequestFactory()
        request = factory.get('/api/v1/subscriptions/webhook/chapa/', {'tx_ref': 'lifecycle_1'})
        SubscriptionChapaWebhookView.as_view()(request)
        
        active_sub = self.company.subscriptions.filter(is_active=True).first()
        self.assertIsNotNone(active_sub.end_date)
        
        expected_end = active_sub.start_date + timedelta(days=30)
        delta = abs((active_sub.end_date - expected_end).total_seconds())
        self.assertLess(delta, 5)  # Within 5 seconds tolerance

    @patch('subscriptions.views.verify_chapa_payment')
    def test_upgrade_deactivates_old_plan(self, mock_verify):
        """Upgrading from Basic to Pro should deactivate Basic and activate Pro."""
        # First activate Basic
        SubscriptionPayment.objects.create(
            company=self.company, plan=self.plan_basic,
            amount=self.plan_basic.price, tx_ref="upgrade_1", status="pending"
        )
        mock_verify.return_value = {"status": "success", "data": {"status": "success"}}
        
        from django.test import RequestFactory
        from subscriptions.views import SubscriptionChapaWebhookView
        
        factory = RequestFactory()
        request = factory.get('/api/v1/subscriptions/webhook/chapa/', {'tx_ref': 'upgrade_1'})
        SubscriptionChapaWebhookView.as_view()(request)
        
        basic_sub = self.company.subscriptions.filter(is_active=True).first()
        self.assertEqual(basic_sub.plan, self.plan_basic)
        
        # Now upgrade to Pro
        SubscriptionPayment.objects.create(
            company=self.company, plan=self.plan_pro,
            amount=self.plan_pro.price, tx_ref="upgrade_2", status="pending"
        )
        
        request = factory.get('/api/v1/subscriptions/webhook/chapa/', {'tx_ref': 'upgrade_2'})
        SubscriptionChapaWebhookView.as_view()(request)
        
        # Pro should be active
        active_sub = self.company.subscriptions.filter(is_active=True).first()
        self.assertEqual(active_sub.plan, self.plan_pro)
        
        # Basic should be deactivated
        basic_sub.refresh_from_db()
        self.assertFalse(basic_sub.is_active)

    def test_cannot_subscribe_to_same_plan(self):
        """Should reject subscribing to the same plan you're already on."""
        # Give company an active Basic subscription
        CompanySubscription.objects.filter(company=self.company).update(is_active=False)
        CompanySubscription.objects.create(
            company=self.company, plan=self.plan_basic, is_active=True,
            start_date=timezone.now(), end_date=timezone.now() + timedelta(days=30)
        )
        
        from rest_framework.test import APIRequestFactory, force_authenticate
        from subscriptions.views import InitializeSubscriptionPaymentView
        
        factory = APIRequestFactory()
        request = factory.post('/api/v1/subscriptions/initialize/', {
            "plan_id": self.plan_basic.id,
            "company_slug": self.company.slug,
        }, format='json')
        force_authenticate(request, user=self.user)
        
        response = InitializeSubscriptionPaymentView.as_view()(request)
        
        self.assertEqual(response.status_code, 400)
        self.assertIn("already on this plan", response.data["error"])

    def test_free_plan_has_null_end_date(self):
        """Free plans should have end_date = None (never expire)."""
        free_sub = self.company.subscriptions.filter(is_active=True, plan=self.plan_free).first()
        self.assertIsNotNone(free_sub)
        self.assertIsNone(free_sub.end_date)
        self.assertFalse(free_sub.is_expired)
        self.assertIsNone(free_sub.days_remaining)

    def test_expired_subscription_command(self):
        """The management command should deactivate expired subs and provision free tier."""
        # Create an expired paid subscription
        CompanySubscription.objects.filter(company=self.company).update(is_active=False)
        CompanySubscription.objects.create(
            company=self.company, plan=self.plan_pro, is_active=True,
            start_date=timezone.now() - timedelta(days=31),
            end_date=timezone.now() - timedelta(days=1),  # Expired yesterday
        )
        
        from django.core.management import call_command
        from io import StringIO
        
        out = StringIO()
        call_command('check_expired_subscriptions', stdout=out)
        
        # The expired Pro subscription should be deactivated
        expired = self.company.subscriptions.filter(plan=self.plan_pro, is_active=True)
        self.assertEqual(expired.count(), 0)
        
        # A new free tier should be provisioned
        active = self.company.subscriptions.filter(is_active=True).first()
        self.assertIsNotNone(active)
        self.assertEqual(active.plan, self.plan_free)
        
        self.assertIn("1 expired subscription", out.getvalue())

    def test_is_expired_property(self):
        """Test the is_expired model property."""
        # Active, not expired
        sub = CompanySubscription.objects.create(
            company=self.company, plan=self.plan_basic, is_active=True,
            start_date=timezone.now(), end_date=timezone.now() + timedelta(days=30)
        )
        self.assertFalse(sub.is_expired)
        self.assertGreater(sub.days_remaining, 0)
        
        # Expired
        sub.end_date = timezone.now() - timedelta(days=1)
        sub.save()
        self.assertTrue(sub.is_expired)
        self.assertEqual(sub.days_remaining, 0)

    def test_cannot_downgrade_to_free_while_paid_active(self):
        """Should reject downgrading to free tier while a paid plan is active."""
        CompanySubscription.objects.filter(company=self.company).update(is_active=False)
        CompanySubscription.objects.create(
            company=self.company, plan=self.plan_basic, is_active=True,
            start_date=timezone.now(), end_date=timezone.now() + timedelta(days=30)
        )
        
        from rest_framework.test import APIRequestFactory, force_authenticate
        from subscriptions.views import InitializeSubscriptionPaymentView
        
        factory = APIRequestFactory()
        request = factory.post('/api/v1/subscriptions/initialize/', {
            "plan_id": self.plan_free.id,
            "company_slug": self.company.slug,
        }, format='json')
        force_authenticate(request, user=self.user)
        
        response = InitializeSubscriptionPaymentView.as_view()(request)
        
        self.assertEqual(response.status_code, 400)
        self.assertIn("Cannot downgrade to the free plan", response.data["error"])

    def test_unauthorized_role_cannot_initialize_payment(self):
        """Should reject initializing payment for non-owner and non-admin roles (e.g., staff, viewer)."""
        from django.contrib.auth import get_user_model
        User = get_user_model()
        staff_user = User.objects.create_user(
            username="staffuser", email="staff@test.com", password="pass123"
        )
        from companies.models import CompanyUser
        CompanyUser.objects.create(user=staff_user, company=self.company, role="staff")
        
        from rest_framework.test import APIRequestFactory, force_authenticate
        from subscriptions.views import InitializeSubscriptionPaymentView
        
        factory = APIRequestFactory()
        request = factory.post('/api/v1/subscriptions/initialize/', {
            "plan_id": self.plan_basic.id,
            "company_slug": self.company.slug,
        }, format='json')
        force_authenticate(request, user=staff_user)
        
        response = InitializeSubscriptionPaymentView.as_view()(request)
        
        self.assertEqual(response.status_code, 403)
        self.assertIn("Only company owners and admins", response.data["error"])

