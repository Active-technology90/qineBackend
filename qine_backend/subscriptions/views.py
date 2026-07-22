from rest_framework import generics
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from .models import SubscriptionPlan, CompanySubscription
from .serializers import SubscriptionPlanSerializer, CompanySubscriptionSerializer

class SubscriptionPlanListView(generics.ListAPIView):
    """
    Publicly available endpoint to list all active subscription plans.
    """
    queryset = SubscriptionPlan.objects.filter(is_active=True).order_by('price')
    serializer_class = SubscriptionPlanSerializer
    permission_classes = [AllowAny]
    pagination_class = None

class MyCompanySubscriptionView(generics.RetrieveAPIView):
    """
    Returns the active subscription for the currently authenticated user's company.
    Assumes the user is a company staff/admin (vendor dashboard).
    """
    serializer_class = CompanySubscriptionSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        company_slug = self.request.query_params.get("company")
        
        if company_slug:
             # Validate user belongs to this specific company
             company_user = self.request.user.company_memberships.filter(company__slug=company_slug, is_active=True).first()
        else:
             # Just grab the first active membership
             company_user = self.request.user.company_memberships.filter(is_active=True).first()
             
        if not company_user:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("You do not belong to any active company.")
            
        company = company_user.company
        
        sub = company.subscriptions.filter(is_active=True).first()
        
        # If active sub exists but is expired, deactivate it and fall through
        if sub and sub.is_expired:
            sub.is_active = False
            sub.save(update_fields=['is_active'])
            sub = None
        
        if not sub:
            # Fallback: Auto-provision free tier if they somehow don't have one
            free_plan = SubscriptionPlan.objects.filter(price=0, is_active=True).first()
            if free_plan:
                sub, _ = CompanySubscription.objects.get_or_create(
                    company=company,
                    is_active=True,
                    defaults={"plan": free_plan}
                )
            else:
                from rest_framework.exceptions import NotFound
                raise NotFound("No active subscription found for your company.")
            
        return sub
        
    def retrieve(self, request, *args, **kwargs):
        try:
            instance = self.get_object()
            serializer = self.get_serializer(instance)
            
            data = serializer.data
            data['current_featured_products'] = instance.company.products.filter(is_featured=True).count()
            
            return Response(data)
        except Exception as e:
            from rest_framework.exceptions import NotFound
            if isinstance(e, NotFound):
                return Response(None)
            raise e

from rest_framework import viewsets
from rest_framework.permissions import IsAdminUser
from .serializers import AdminCompanySubscriptionSerializer

class AdminSubscriptionPlanViewSet(viewsets.ModelViewSet):
    """
    Superadmin API for CRUD operations on Subscription Plans.
    """
    queryset = SubscriptionPlan.objects.all().order_by('price')
    serializer_class = SubscriptionPlanSerializer
    permission_classes = [IsAdminUser]
    pagination_class = None

class AdminCompanySubscriptionViewSet(viewsets.ModelViewSet):
    """
    Superadmin API for CRUD operations on Company Subscriptions.
    """
    queryset = CompanySubscription.objects.select_related('company', 'plan').all().order_by('-created_at')
    serializer_class = AdminCompanySubscriptionSerializer
    permission_classes = [IsAdminUser]


import uuid
import logging
from django.conf import settings
from rest_framework.views import APIView
from rest_framework import status
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from .models import SubscriptionPayment
from payments.chapa import initialize_chapa_payment, verify_chapa_payment

logger = logging.getLogger(__name__)

class InitializeSubscriptionPaymentView(APIView):
    """
    Initializes a subscription payment and returns a Chapa checkout URL.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request):
        plan_id = request.data.get("plan_id")
        company_slug = request.data.get("company_slug")

        if not plan_id or not company_slug:
            return Response({"error": "plan_id and company_slug are required"}, status=status.HTTP_400_BAD_REQUEST)

        # Validate user belongs to company
        company_user = request.user.company_memberships.filter(company__slug=company_slug, is_active=True).first()
        if not company_user:
            return Response({"error": "You do not belong to this company."}, status=status.HTTP_403_FORBIDDEN)

        # Restrict to owner or admin
        if company_user.role not in ["owner", "admin"]:
            return Response({"error": "Only company owners and admins can manage or edit subscriptions."}, status=status.HTTP_403_FORBIDDEN)

        company = company_user.company
        plan = get_object_or_404(SubscriptionPlan, id=plan_id, is_active=True)

        # Check current active subscription
        current_sub = company.subscriptions.filter(is_active=True).first()
        
        if current_sub and not current_sub.is_expired:
            # Prevent subscribing to the same plan
            if current_sub.plan_id == plan.id:
                return Response(
                    {"error": "You are already on this plan."},
                    status=status.HTTP_400_BAD_REQUEST
                )
            # Prevent downgrading to free while a paid plan is active
            if plan.price == 0 and current_sub.plan.price > 0:
                return Response(
                    {"error": "Cannot downgrade to the free plan while your current paid plan is active. It will revert automatically when your plan expires."},
                    status=status.HTTP_400_BAD_REQUEST
                )

        if plan.price == 0:
            # Handle free tier immediately
            CompanySubscription.objects.filter(company=company).update(is_active=False)
            CompanySubscription.objects.create(
                company=company, plan=plan, is_active=True, start_date=timezone.now()
            )
            return Response({"message": "Free plan activated successfully."})

        # Generate unique transaction reference
        tx_ref = f"sub_txn_{uuid.uuid4().hex[:16]}"

        # Save pending payment
        SubscriptionPayment.objects.create(
            company=company,
            plan=plan,
            amount=plan.price,
            tx_ref=tx_ref,
            status="pending"
        )

        # Using backend URL for webhook server-to-server callback
        callback_url = request.build_absolute_uri('/api/v1/subscriptions/webhook/chapa/')
        
        # Build return URL with our tx_ref embedded so the frontend can verify after redirect.
        # Chapa appends their own trx_ref, but we need OUR tx_ref to look up the payment.
        base_return_url = request.data.get("return_url") or settings.CHAPA_CONFIG["RETURN_URL"]
        separator = "&" if "?" in base_return_url else "?"
        return_url = f"{base_return_url}{separator}sub_tx_ref={tx_ref}"
        
        # Initialize Chapa
        try:
            chapa_res = initialize_chapa_payment(
                amount=plan.price,
                email=request.user.email,
                tx_ref=tx_ref,
                first_name=request.user.first_name,
                last_name=request.user.last_name,
                callback_url=callback_url,
                return_url=return_url,
            )
            
            if chapa_res.get("status") == "success":
                return Response({"checkout_url": chapa_res["data"]["checkout_url"]})
            else:
                logger.error("Chapa initialization failed: %s", chapa_res)
                return Response({"error": "Payment gateway error"}, status=status.HTTP_502_BAD_GATEWAY)

        except Exception as e:
            logger.exception("Error initializing subscription payment")
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class SubscriptionChapaWebhookView(APIView):
    """
    Handles server-to-server POST webhooks from Chapa for subscriptions.
    """
    authentication_classes = []
    permission_classes = []

    def get(self, request):
        tx_ref = request.query_params.get("tx_ref") or request.query_params.get("trx_ref")
        if not tx_ref:
            return Response({"error": "tx_ref is required"}, status=status.HTTP_400_BAD_REQUEST)
        
        success, message = self._process_verification(tx_ref)
        if success:
            return Response({"message": message})
        return Response({"error": message}, status=status.HTTP_400_BAD_REQUEST)

    def post(self, request):
        tx_ref = request.data.get("tx_ref")
        if not tx_ref:
            return Response({"error": "tx_ref is required"}, status=status.HTTP_400_BAD_REQUEST)

        success, message = self._process_verification(tx_ref)
        if success:
            return Response({"message": message})
        return Response({"error": message}, status=status.HTTP_400_BAD_REQUEST)

    def _process_verification(self, tx_ref):
        try:
            payment = SubscriptionPayment.objects.get(tx_ref=tx_ref)
        except SubscriptionPayment.DoesNotExist:
            logger.warning("SubscriptionPayment not found for tx_ref: %s", tx_ref)
            return False, "Payment not found"

        if payment.status == "success":
            return True, "Already processed"

        verify_resp = verify_chapa_payment(tx_ref)
        chapa_status = verify_resp.get("status")
        data_status = verify_resp.get("data", {}).get("status")

        if chapa_status == "success" and data_status == "success":
            with transaction.atomic():
                payment.status = "success"
                payment.save(update_fields=["status"])

                # Deactivate old subscriptions to keep a history
                CompanySubscription.objects.filter(company=payment.company).update(is_active=False)

                # Provision the new subscription plan with 30-day billing cycle
                from datetime import timedelta
                start = timezone.now()
                CompanySubscription.objects.create(
                    company=payment.company,
                    plan=payment.plan,
                    is_active=True,
                    start_date=start,
                    end_date=start + timedelta(days=30)
                )
            logger.info("Subscription payment successful for tx_ref: %s", tx_ref)
            return True, "Subscription activated successfully"
        
        if data_status == "failed":
            payment.status = "failed"
            payment.save(update_fields=["status"])
            logger.warning("Subscription verification failed for tx_ref: %s", tx_ref)
            return False, "Payment failed"

        # If it's pending or something else, just let it be and return false
        logger.warning("Subscription verification pending/unknown for tx_ref: %s. Status: %s", tx_ref, verify_resp)
        return False, f"Payment status: {data_status or chapa_status}"
