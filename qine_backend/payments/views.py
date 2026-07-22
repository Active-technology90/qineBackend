# payments/views.py
import logging
from django.http import HttpResponse
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from payments.models import PaymentAttempt
from payments.chapa import verify_chapa_payment
from payments.services import create_payouts_for_master_order
from orders.services import confirm_vendor_order, generate_tax_invoices
from django.db import transaction
from django.utils import timezone

logger = logging.getLogger(__name__)                                                                  




class ChapaWebhookView(APIView):
    """
    Handles Chapa webhooks (POST) and success redirects (GET).
    """
    authentication_classes = []
    permission_classes = []

    def get(self, request):
        """Handle success redirect from Chapa."""
        tx_ref = request.query_params.get("trx_ref") or request.query_params.get("tx_ref")
        if not tx_ref:
            # Fallback to the success page anyway if no ref is found
            view = PaymentSuccessView()
            return view.get(request)

        self._process_confirmation(tx_ref)
        
        # Redirect to the success landing page
        view = PaymentSuccessView()
        return view.get(request)

    def post(self, request):
        """Handle server-to-server webhook from Chapa."""
        tx_ref = request.data.get("tx_ref")
        if not tx_ref:
            return Response({"error": "tx_ref is required"}, status=status.HTTP_400_BAD_REQUEST)
        
        success = self._process_confirmation(tx_ref)
        if success:
            return Response({"message": "Payment confirmed"}, status=status.HTTP_200_OK)
        return Response({"message": "Payment verification failed"}, status=status.HTTP_400_BAD_REQUEST)

    def _process_confirmation(self, tx_ref):
        """Core logic to verify and confirm payment."""
        try:
            attempt = PaymentAttempt.objects.get(reference=tx_ref)
        except PaymentAttempt.DoesNotExist:
            logger.warning("PaymentAttempt not found for tx_ref: %s", tx_ref)
            return False

        # Idempotent: already processed
        if attempt.status == "success":
            return True

        verify_resp = verify_chapa_payment(tx_ref)
        chapa_status = verify_resp.get("status")
        data_status = verify_resp.get("data", {}).get("status")

        if chapa_status == "success" and data_status == "success":
            with transaction.atomic():
                # Mark payment as successful
                attempt.status = "success"
                attempt.metadata.update({"chapa_verify": verify_resp})
                attempt.save(update_fields=["status", "metadata"])

                # Mark master order as paid
                master = attempt.master_order
                master.status = "paid"
                master.save(update_fields=["status"])

                # Create payout records per vendor
                create_payouts_for_master_order(master)

                # Commit inventory reservations and update vendor orders
                for vendor_order in master.vendor_orders.all():
                    confirm_vendor_order(vendor_order)

                # Notify the customer their payment landed.
                from notifications.services import notify_on_commit
                notify_on_commit(
                    "order.paid", master.user,
                    context={
                        "order_id": master.id,
                        "total": f"{master.total_amount:.2f}",
                        "currency": master.currency,
                    },
                    dedup_key=f"order.paid:{master.id}",
                )

            logger.info("Payment confirmed: tx_ref=%s, master_order=%s", tx_ref, master.id)
            return True

        # Payment failed
        attempt.status = "failed"
        attempt.metadata.update({"chapa_verify": verify_resp})
        attempt.save(update_fields=["status", "metadata"])
        logger.warning("Payment verification failed for tx_ref=%s: %s", tx_ref, verify_resp)
        return False


from rest_framework import generics
from .models import Payout
from .serializers import PayoutSerializer
from companies.permissions import IsCompanyAdmin, IsSuperUser, IsReceiptStaff, IsCompanyAdminOrReadOnly


class PayoutListView(generics.ListAPIView):
    """
    List all payouts for a company.
    """
    serializer_class = PayoutSerializer
    permission_classes = [IsCompanyAdminOrReadOnly]

    def get_queryset(self):
        return Payout.objects.filter(
            company__slug=self.kwargs["company_slug"]
        ).select_related("company", "vendor_order").order_by("-scheduled_at")


class BankPaymentInfoListView(generics.ListAPIView):
    """
    Public endpoint listing active bank accounts for the payment screen.
    Managed by the superadmin via Django Admin.
    """
    from .serializers import BankPaymentInfoSerializer
    serializer_class = BankPaymentInfoSerializer
    authentication_classes = []
    permission_classes = []

    def get_queryset(self):
        from .models import BankPaymentInfo
        return BankPaymentInfo.objects.filter(is_active=True)

class PaymentSuccessView(APIView):
    """
    A premium landing page for Chapa's return_url.
    Synchronized with the mobile app's indigo theme for a seamless transition.
    """
    authentication_classes = []
    permission_classes = []

    def get(self, request):
        html_content = """
        <!DOCTYPE html>
        <html>
        <head>
            <title>Transaction Confirmed</title>
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <style>
                body { 
                    font-family: -apple-system, system-ui, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif; 
                    display: flex; flex-direction: column; align-items: center; justify-content: center; 
                    height: 100vh; margin: 0; background-color: #f9fafb; color: #111827; 
                }
                .card { 
                    background: white; padding: 3rem; border-radius: 2rem; 
                    box-shadow: 0 25px 50px -12px rgba(0, 0, 0, 0.08); 
                    text-align: center; max-width: 420px; width: 90%; 
                    border: 1px solid #f3f4f6;
                }
                .icon-container { 
                    background: #eef2ff; color: #6366f1; width: 80px; height: 80px; 
                    border-radius: 50%; display: flex; align-items: center; justify-content: center; 
                    margin: 0 auto 2rem; font-size: 40px; 
                }
                h1 { margin: 0 0 0.75rem; font-size: 1.75rem; font-weight: 800; color: #111827; letter-spacing: -0.025em; }
                p { color: #6b7280; line-height: 1.6; margin-bottom: 2.5rem; font-size: 1.05rem; }
                .button { 
                    background: #6366f1; color: white; border: none; 
                    padding: 1rem 2rem; border-radius: 1rem; font-weight: 700; 
                    text-decoration: none; cursor: pointer; display: inline-block; 
                    transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1);
                    box-shadow: 0 10px 15px -3px rgba(99, 102, 241, 0.3);
                }
                .button:hover { background: #4f46e5; transform: translateY(-2px); }
                .loader {
                    border: 3px solid #f3f4f6; border-top: 3px solid #6366f1;
                    border-radius: 50%; width: 20px; height: 20px;
                    animation: spin 1s linear infinite; display: inline-block;
                    vertical-align: middle; margin-right: 10px;
                }
                @keyframes spin { 0% { transform: rotate(0deg); } 100% { transform: rotate(360deg); } }
            </style>
        </head>
        <body>
            <div class="card">
                <div class="icon-container">✓</div>
                <h1>Transaction Confirmed!</h1>
                <p>We are returning you to the Qine Mart app to finalize your order details...</p>
                <a href="qineapp://payment-redirect" class="button">
                    <span class="loader"></span>Return to Qine Mart
                </a>
            </div>
            <script>
                // Automatically redirect to the app after 1.5 seconds for a smooth transition
                setTimeout(function() {
                    window.location.href = "qineapp://payment-redirect";
                }, 1500);
            </script>
        </body>
        </html>
        """

        return HttpResponse(html_content)


class AdminPayoutListView(generics.ListAPIView):
    """Global list of all payouts for platform admins."""
    queryset = Payout.objects.all().select_related(
        "company", "vendor_order"
    ).order_by("-scheduled_at")
    serializer_class = PayoutSerializer
    permission_classes = [IsSuperUser]


# ── Manual Payment Approval Views (Decentralized) ──

from .models import BankTransferReceipt
from .serializers import BankTransferReceiptSerializer

class AdminReceiptListView(generics.ListAPIView):
    """Global list of all pending manual receipts for platform admins."""
    queryset = BankTransferReceipt.objects.all().select_related(
        "master_order__user", "bank_info"
    ).order_by("-uploaded_at")
    serializer_class = BankTransferReceiptSerializer
    permission_classes = [IsSuperUser]


class CompanyReceiptListView(generics.ListAPIView):
    """List of manual receipts for a specific company's orders."""
    serializer_class = BankTransferReceiptSerializer
    permission_classes = [IsCompanyAdminOrReadOnly]

    def get_queryset(self):
        return BankTransferReceipt.objects.filter(
            master_order__vendor_orders__company__slug=self.kwargs["company_slug"]
        ).distinct().select_related(
            "master_order__user", "bank_info"
        ).order_by("-uploaded_at")


class ReceiptReviewView(generics.RetrieveUpdateAPIView):
    """
    Approve or Reject a manual receipt.
    Accessible to Superadmins or the Vendor's staff.
    """
    queryset = BankTransferReceipt.objects.all()
    serializer_class = BankTransferReceiptSerializer
    permission_classes = [IsReceiptStaff]

    def perform_update(self, serializer):
        from orders.utils import rollback_reservations_for_master
        
        status = self.request.data.get("status")
        instance = serializer.save(
            reviewed_at=timezone.now(),
            reviewed_by=self.request.user
        )

        master = instance.master_order

        if status == "approved":
            with transaction.atomic():
                # Update master order
                master.status = "paid"
                master.save(update_fields=["status"])

                # Create/Complete payouts
                create_payouts_for_master_order(master)

                # Commit reservations and update vendor orders
                for vendor_order in master.vendor_orders.all():
                    confirm_vendor_order(vendor_order)

                # Notify the customer their bank transfer was approved.
                from notifications.services import notify_on_commit
                notify_on_commit(
                    "order.paid", master.user,
                    context={
                        "order_id": master.id,
                        "total": f"{master.total_amount:.2f}",
                        "currency": master.currency,
                    },
                    dedup_key=f"order.paid:{master.id}",
                )

            logger.info("Receipt %s approved by %s. Order %s marked as paid and confirmed.", instance.id, self.request.user, master.id)

        elif status == "rejected":
            with transaction.atomic():
                master.status = "payment_failed"
                master.save(update_fields=["status"])

                # Update vendor orders to cancelled
                for vendor_order in master.vendor_orders.all():
                    vendor_order.status = "cancelled"
                    vendor_order.save(update_fields=["status"])

                # Notify the customer their receipt was rejected.
                from notifications.services import notify_on_commit
                notify_on_commit(
                    "order.payment_failed", master.user,
                    context={"order_id": master.id},
                    dedup_key=f"order.payment_failed:{master.id}",
                )

            logger.info("Receipt %s rejected by %s. MasterOrder %s marked as payment_failed.", instance.id, self.request.user, master.id)
