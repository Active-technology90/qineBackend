from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from django.core import mail
from django.utils import timezone
from datetime import timedelta
from django.contrib.auth import authenticate
from users.models import CustomUser, EmailOTP

class PasswordResetOTPTests(APITestCase):
    def setUp(self):
        self.email = "testuser@example.com"
        self.username = "testuser"
        self.password = "OldSecurePass123!"
        self.user = CustomUser.objects.create_user(
            username=self.username,
            email=self.email,
            password=self.password
        )
        self.request_url = reverse("password-reset-otp-request")
        self.confirm_url = reverse("password-reset-otp-confirm")

    def test_request_otp_success_sends_email(self):
        # 1. Request OTP
        response = self.client.post(self.request_url, {"email": self.email})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.data["detail"],
            "If this email is registered, a password reset code has been sent."
        )

        # 2. Check that the EmailOTP record is created
        otp_record = EmailOTP.objects.filter(email=self.email, is_used=False).first()
        self.assertIsNotNone(otp_record)
        self.assertEqual(len(otp_record.otp_code), 6)
        self.assertTrue(otp_record.otp_code.isdigit())

        # 3. Check that email was sent to Django's test outbox
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.email])
        self.assertIn(otp_record.otp_code, mail.outbox[0].body)

    def test_request_otp_throttling(self):
        # First request
        response = self.client.post(self.request_url, {"email": self.email})
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # Immediate second request
        response = self.client.post(self.request_url, {"email": self.email})
        self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(response.data["detail"], "Please wait 60 seconds before requesting another code.")

    def test_request_otp_nonexistent_user_returns_success_but_no_email(self):
        non_existent_email = "notarealuser@example.com"
        response = self.client.post(self.request_url, {"email": non_existent_email})
        
        # Returns 200 for user enumeration prevention
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.data["detail"],
            "If this email is registered, a password reset code has been sent."
        )

        # Verify no OTP created and no mail sent for this email
        self.assertFalse(EmailOTP.objects.filter(email=non_existent_email).exists())
        self.assertEqual(len(mail.outbox), 0)

    def test_confirm_otp_success_resets_password(self):
        # 1. Request OTP
        self.client.post(self.request_url, {"email": self.email})
        otp_record = EmailOTP.objects.filter(email=self.email, is_used=False).first()

        # 2. Confirm OTP with new valid password
        new_password = "NewSecurePass987!"
        response = self.client.post(self.confirm_url, {
            "email": self.email,
            "otp": otp_record.otp_code,
            "new_password": new_password
        })

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["detail"], "Password has been reset successfully.")

        # 3. Verify OTP is marked as used
        otp_record.refresh_from_db()
        self.assertTrue(otp_record.is_used)

        # 4. Verify user can authenticate with the new password
        authenticated_user = authenticate(username=self.username, password=new_password)
        self.assertIsNotNone(authenticated_user)
        self.assertEqual(authenticated_user.email, self.email)

    def test_confirm_otp_brute_force_protection(self):
        # 1. Request OTP
        self.client.post(self.request_url, {"email": self.email})
        otp_record = EmailOTP.objects.filter(email=self.email, is_used=False).first()

        # 2. Enter wrong code 3 times
        wrong_payload = {
            "email": self.email,
            "otp": "000000",
            "new_password": "NewSecurePass987!"
        }

        # Attempt 1
        response = self.client.post(self.confirm_url, wrong_payload)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["detail"], "Invalid code. 2 attempt(s) remaining.")

        # Attempt 2
        response = self.client.post(self.confirm_url, wrong_payload)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["detail"], "Invalid code. 1 attempt(s) remaining.")

        # Attempt 3 - invalidates the token
        response = self.client.post(self.confirm_url, wrong_payload)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["detail"], "Invalid code. This verification code has now been invalidated.")

        # 3. Check OTP state in database
        otp_record.refresh_from_db()
        self.assertTrue(otp_record.is_used)
        self.assertEqual(otp_record.failed_attempts, 3)

        # 4. Attempting with the CORRECT code on 4th try should fail
        response = self.client.post(self.confirm_url, {
            "email": self.email,
            "otp": otp_record.otp_code,
            "new_password": "NewSecurePass987!"
        })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("No valid verification code", response.data["detail"])


    def test_confirm_otp_expired(self):
        # 1. Request OTP
        self.client.post(self.request_url, {"email": self.email})
        otp_record = EmailOTP.objects.filter(email=self.email, is_used=False).first()

        # 2. Manually expire the OTP (simulate time passage)
        otp_record.expires_at = timezone.now() - timedelta(seconds=1)
        otp_record.save()

        # 3. Try to confirm expired OTP
        response = self.client.post(self.confirm_url, {
            "email": self.email,
            "otp": otp_record.otp_code,
            "new_password": "NewSecurePass987!"
        })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["detail"], "No valid verification code found. Please request a new code.")

    def test_confirm_otp_weak_password_validation(self):
        # 1. Request OTP
        self.client.post(self.request_url, {"email": self.email})
        otp_record = EmailOTP.objects.filter(email=self.email, is_used=False).first()

        # 2. Confirm OTP with a weak password
        response = self.client.post(self.confirm_url, {
            "email": self.email,
            "otp": otp_record.otp_code,
            "new_password": "123"
        })
        # Expect HTTP 400 validation error (usually due to MinimumLengthValidator)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("new_password", response.data)
