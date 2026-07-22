from rest_framework import generics, status
from rest_framework.views import APIView
from rest_framework.permissions import AllowAny
from .models import CustomUser
from .serializers import UserSerializer, UserDiscoverySerializer, AdminUserSerializer, StaffProfileSerializer
from companies.permissions import IsSuperUser, IsCompanyAdmin, IsAnyCompanyAdmin
from django.db.models import Q
from qine_backend.mixins import SafeDeleteMixin
from rest_framework.response import Response


class AdminUserListView(generics.ListAPIView):
    """Global list of all users for platform admins."""
    queryset = CustomUser.objects.all().order_by("-date_joined")
    serializer_class = AdminUserSerializer
    permission_classes = [IsSuperUser]


class AdminUserDetailView(SafeDeleteMixin, generics.RetrieveUpdateDestroyAPIView):
    """Admin-only view to manage a specific user account."""
    queryset = CustomUser.objects.all()
    serializer_class = AdminUserSerializer
    permission_classes = [IsSuperUser]


class CompanyStaffProfileView(generics.RetrieveUpdateDestroyAPIView):
    """
    View for Superadmins or Company Admins to manage staff profiles and roles 
    within a specific company.
    
    DELETE: Removes the user from the company (does not delete the user account).
    PATCH: Updates basic profile info and/or company-specific role.
    """
    serializer_class = StaffProfileSerializer
    permission_classes = [IsCompanyAdmin]

    def get_queryset(self):
        company_slug = self.kwargs.get("company_slug")
        return CustomUser.objects.filter(company_memberships__company__slug=company_slug).distinct()

    def perform_update(self, serializer):
        role = serializer.validated_data.pop("role", None)
        user = serializer.save()
        
        if role:
            from companies.models import CompanyUser
            company_slug = self.kwargs.get("company_slug")
            # Update the specific role for THIS company
            CompanyUser.objects.filter(
                user=user, 
                company__slug=company_slug
            ).update(role=role)

    def perform_destroy(self, instance):
        """
        Custom delete logic: Remove the membership for the specified company,
        instead of deleting the user record entirely.
        """
        from companies.models import CompanyUser
        company_slug = self.kwargs.get("company_slug")
        membership = CompanyUser.objects.filter(
            user=instance, 
            company__slug=company_slug
        ).first()
        
        if membership:
            membership.delete()

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = self.get_serializer(instance)
        data = serializer.data
        
        # Inject the current role for THIS specific company context into the flat 'role' field
        from companies.models import CompanyUser
        membership = CompanyUser.objects.filter(
            user=instance, 
            company__slug=self.kwargs.get("company_slug")
        ).first()
        if membership:
            data["role"] = membership.role
            
        return Response(data)


class UserDiscoveryView(generics.ListAPIView):
    """
    Limited search for Company Admins to find users by Email or Phone.
    Returns empty if no query 'q' is provided.
    """
    serializer_class = UserDiscoverySerializer
    permission_classes = [IsAnyCompanyAdmin]

    def get_queryset(self):
        query = self.request.query_params.get("q", "").strip()
        if not query or len(query) < 3:
            return CustomUser.objects.none()
        
        return CustomUser.objects.filter(
            Q(email__icontains=query) | Q(phone_number__icontains=query)
        ).distinct().order_by("username")[:10]  # Limit to top 10 results for privacy/perf


class PasswordResetOTPRequestView(APIView):
    permission_classes = [AllowAny]

    def post(self, request, *args, **kwargs):
        from django.utils import timezone
        from datetime import timedelta
        from django.core.mail import send_mail
        from django.conf import settings
        from .models import EmailOTP
        from .serializers import PasswordResetOTPRequestSerializer

        serializer = PasswordResetOTPRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"].lower().strip()

        # 1. Throttling check (Rate limit: 1 OTP request per 60 seconds per email)
        one_minute_ago = timezone.now() - timedelta(seconds=60)
        recent_otp = EmailOTP.objects.filter(email=email, created_at__gte=one_minute_ago).first()
        if recent_otp:
            return Response(
                {"detail": "Please wait 60 seconds before requesting another code."},
                status=status.HTTP_429_TOO_MANY_REQUESTS
            )

        # 2. Invalidate all previous active OTPs for this email to prevent reuse
        EmailOTP.objects.filter(email=email, is_used=False).update(is_used=True)

        # 3. Check if user exists
        user = CustomUser.objects.filter(email=email).first()
        
        # Security design: If user does not exist, return generic success
        # to prevent email enumeration, but do not actually generate/send anything.
        if not user:
            return Response(
                {"detail": "If this email is registered, a password reset code has been sent."},
                status=status.HTTP_200_OK
            )

        # 4. Generate and save OTP
        otp_code = EmailOTP.generate_code()
        expires_at = timezone.now() + timedelta(minutes=10) # Valid for 10 minutes

        otp_record = EmailOTP.objects.create(
            user=user,
            email=email,
            otp_code=otp_code,
            expires_at=expires_at
        )

        # 5. Send verification email
        try:
            subject = "Qine — Password Reset Code"
            message = f"Hello {user.username},\n\nYour password reset verification code is: {otp_code}\n\nThis code is valid for 10 minutes. If you did not request this, please ignore this email."
            send_mail(
                subject=subject,
                message=message,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[email],
                fail_silently=False,
            )
        except Exception as e:
            # We log the error, but in dev or staging it's good to know if SMTP fails.
            # However, we still return success to the API client.
            import logging
            logger = logging.getLogger(__name__)
            logger.error(f"Failed to send password reset OTP email: {str(e)}")

        return Response(
            {"detail": "If this email is registered, a password reset code has been sent."},
            status=status.HTTP_200_OK
        )


class PasswordResetOTPValidateView(APIView):
    permission_classes = [AllowAny]

    def post(self, request, *args, **kwargs):
        from .models import EmailOTP
        from .serializers import PasswordResetOTPValidateSerializer

        serializer = PasswordResetOTPValidateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"].lower().strip()
        otp_code = serializer.validated_data["otp"].strip()

        # Find the latest active OTP for this email
        otp_record = EmailOTP.objects.filter(email=email, is_used=False).order_by("-created_at").first()

        if not otp_record or otp_record.is_expired:
            return Response(
                {"detail": "No valid verification code found. Please request a new code."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Check brute force limit
        if otp_record.failed_attempts >= 3:
            return Response(
                {"detail": "This verification code has been invalidated due to too many failed attempts. Please request a new one."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Validate OTP code
        if otp_record.otp_code != otp_code:
            otp_record.failed_attempts += 1
            otp_record.save(update_fields=["failed_attempts"])
            remaining = 3 - otp_record.failed_attempts
            
            if remaining <= 0:
                # Mark as used (invalidated)
                otp_record.is_used = True
                otp_record.save(update_fields=["is_used"])
                return Response(
                    {"detail": "Invalid code. This verification code has now been invalidated."},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            return Response(
                {"detail": f"Invalid code. {remaining} attempt(s) remaining."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Valid OTP! Do not consume it yet.
        return Response(
            {"detail": "Verification code is valid."},
            status=status.HTTP_200_OK
        )


class PasswordResetOTPConfirmView(APIView):
    permission_classes = [AllowAny]

    def post(self, request, *args, **kwargs):
        from django.utils import timezone
        from .models import EmailOTP
        from .serializers import PasswordResetOTPConfirmSerializer

        serializer = PasswordResetOTPConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"].lower().strip()
        otp_code = serializer.validated_data["otp"].strip()
        new_password = serializer.validated_data["new_password"]

        # Find the latest active OTP for this email
        otp_record = EmailOTP.objects.filter(email=email, is_used=False).order_by("-created_at").first()

        if not otp_record or otp_record.is_expired:
            return Response(
                {"detail": "No valid verification code found. Please request a new code."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Check brute force limit
        if otp_record.failed_attempts >= 3:
            return Response(
                {"detail": "This verification code has been invalidated due to too many failed attempts. Please request a new one."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Validate OTP code
        if otp_record.otp_code != otp_code:
            otp_record.failed_attempts += 1
            otp_record.save(update_fields=["failed_attempts"])
            remaining = 3 - otp_record.failed_attempts
            
            if remaining <= 0:
                # Mark as used (invalidated)
                otp_record.is_used = True
                otp_record.save(update_fields=["is_used"])
                return Response(
                    {"detail": "Invalid code. This verification code has now been invalidated."},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            return Response(
                {"detail": f"Invalid code. {remaining} attempt(s) remaining."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # OTP is valid! Reset password
        user = otp_record.user
        if not user:
            # Fallback check
            user = CustomUser.objects.filter(email=email).first()

        if not user:
            return Response(
                {"detail": "User not found."},
                status=status.HTTP_404_NOT_FOUND
            )

        # Set new password
        user.set_password(new_password)
        user.save()

        # Invalidate all OTPs for this email now that reset is complete
        EmailOTP.objects.filter(email=email).update(is_used=True)

        return Response(
            {"detail": "Password has been reset successfully."},
            status=status.HTTP_200_OK
        )

