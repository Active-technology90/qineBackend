from django.test import TestCase
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient
from companies.models import Company, Category, SubCategory
from subscriptions.models import SubscriptionPlan, CompanySubscription
from .models import Advertisement

class PublicAdvertisementFilterTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        
        # Setup company category & subcategory
        self.category = Category.objects.create(name="Retail", slug="retail", code="1")
        self.sub_category = SubCategory.objects.create(category=self.category, name="Groceries", slug="groceries", item_code="01")
        
        # Setup company
        self.company = Company.objects.create(
            name="Test Store", slug="test-store",
            category=self.category, sub_category=self.sub_category
        )
        
        # Setup subscription plan that allows ads everywhere
        self.plan = SubscriptionPlan.objects.create(
            name="Premium", price=500.00,
            can_ad_home_page=True,
            can_ad_companies_list=True,
            can_ad_company_detail=True,
            max_featured_products=10
        )
        
        # Active subscription
        CompanySubscription.objects.create(company=self.company, plan=self.plan, is_active=True)

        # Mock image
        image_content = b'\x47\x49\x46\x38\x39\x61\x01\x00\x01\x00\x00\x00\x00\x21\xf9\x04\x01\x00\x00\x00\x00\x2c\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02\x4c\x01\x00\x3b'
        mock_image = SimpleUploadedFile("small.gif", image_content, content_type="image/gif")

        # Create active ad targeting home
        self.ad_home = Advertisement.objects.create(
            company=self.company, title="Home Ad", image=mock_image,
            target_pages=["home"], is_active=True
        )

        # Create active ad targeting companies_list
        self.ad_list = Advertisement.objects.create(
            company=self.company, title="List Ad", image=mock_image,
            target_pages=["companies_list"], is_active=True
        )

        # Create inactive ad
        self.ad_inactive = Advertisement.objects.create(
            company=self.company, title="Inactive Ad", image=mock_image,
            target_pages=["home"], is_active=False
        )

    def test_list_all_active_ads_by_default(self):
        response = self.client.get('/api/v1/ads/')
        self.assertEqual(response.status_code, 200)
        # Should return only the 2 active ads
        self.assertEqual(len(response.data), 2)
        # Verify target_pages is present in serialized output
        self.assertIn("target_pages", response.data[0])

    def test_filter_ads_by_home_page_type(self):
        response = self.client.get('/api/v1/ads/', {'page_type': 'home'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]['title'], "Home Ad")

    def test_filter_ads_by_list_page_type(self):
        response = self.client.get('/api/v1/ads/', {'page_type': 'companies_list'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]['title'], "List Ad")
