# users/tests_admin_staff.py
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from users.models import CustomUser
from companies.models import Company, CompanyUser, Category, SubCategory

class AdminStaffManagementTests(APITestCase):
    def setUp(self):
        # Setup Category and SubCategory
        self.category = Category.objects.create(name="Tech", slug="tech", code="1")
        self.subcategory = SubCategory.objects.create(category=self.category, name="Software", slug="software", item_code="01")
        
        # Setup Companies
        self.company_a = Company.objects.create(
            name="Company A", slug="company-a", 
            category=self.category, sub_category=self.subcategory
        )
        self.company_b = Company.objects.create(
            name="Company B", slug="company-b",
            category=self.category, sub_category=self.subcategory
        )

        # Setup Users
        self.superadmin = CustomUser.objects.create_superuser(
            email="super@qine.com", username="super", password="password123"
        )
        self.comp_admin = CustomUser.objects.create_user(
            email="admin@a.com", username="admin_a", password="password123"
        )
        self.staff_user = CustomUser.objects.create_user(
            email="staff@a.com", username="staff_a", password="password123",
            first_name="John", last_name="Doe"
        )

        # Memberships
        CompanyUser.objects.create(user=self.comp_admin, company=self.company_a, role="admin")
        self.staff_membership = CompanyUser.objects.create(user=self.staff_user, company=self.company_a, role="staff")
        CompanyUser.objects.create(user=self.staff_user, company=self.company_b, role="viewer")

        self.url = reverse("company-staff-profile", kwargs={
            "company_slug": self.company_a.slug,
            "pk": self.staff_user.pk
        })

    def test_superadmin_can_retrieve_staff_profile(self):
        self.client.force_authenticate(user=self.superadmin)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["role"], "staff")
        self.assertEqual(len(response.data["memberships"]), 2)

    def test_superadmin_can_update_role(self):
        self.client.force_authenticate(user=self.superadmin)
        response = self.client.patch(self.url, {"role": "admin"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        # Verify in DB
        self.staff_membership.refresh_from_db()
        self.assertEqual(self.staff_membership.role, "admin")
        
        # Verify other company membership is unchanged
        other_m = CompanyUser.objects.get(user=self.staff_user, company=self.company_b)
        self.assertEqual(other_m.role, "viewer")

    def test_superadmin_can_remove_from_company(self):
        self.client.force_authenticate(user=self.superadmin)
        response = self.client.delete(self.url)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        
        # Verify membership is gone
        self.assertFalse(CompanyUser.objects.filter(user=self.staff_user, company=self.company_a).exists())
        # Verify user still exists
        self.assertTrue(CustomUser.objects.filter(pk=self.staff_user.pk).exists())
        # Verify other membership still exists
        self.assertTrue(CompanyUser.objects.filter(user=self.staff_user, company=self.company_b).exists())

    def test_company_admin_access(self):
        self.client.force_authenticate(user=self.comp_admin)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        # Try to access profile in company B (where they are not admin)
        url_b = reverse("company-staff-profile", kwargs={
            "company_slug": self.company_b.slug,
            "pk": self.staff_user.pk
        })
        response = self.client.get(url_b)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_response_format_includes_memberships(self):
        self.client.force_authenticate(user=self.superadmin)
        response = self.client.get(self.url)
        self.assertIn("memberships", response.data)
        self.assertIn("role", response.data)
        self.assertEqual(response.data["first_name"], "John")
