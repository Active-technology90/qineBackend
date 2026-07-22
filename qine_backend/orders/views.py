# orders/views.py
import uuid
import logging
from decimal import Decimal
from datetime import date, datetime, timedelta

from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.db.models import Count, DecimalField, ExpressionWrapper, F, Q, Sum, Value
from django.db.models.functions import Coalesce, TruncDate, TruncMonth
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.parsers import MultiPartParser, FormParser
from django.conf import settings
from rest_framework import viewsets
from rest_framework.exceptions import PermissionDenied

from .models import MasterOrder, VendorOrder, ShippingAddress, OrderItem
from .serializers import (
    CheckoutSerializer, MasterOrderSerializer, VendorOrderSerializer,
    ShippingAddressSerializer
)
from .services import perform_checkout
from .utils import rollback_reservations_for_master
from companies.permissions import (
    IsOrderOwner,
    IsOrderOwnerOrCompanyStaff,
    IsVendorStaff,
    IsSuperUser,
    IsSuperUserOrCompanyViewerReadOnly,
)
from companies.models import Company, CompanyUser
from catalog.models import CompanyProduct
from payments.models import PaymentAttempt
from payments.chapa import initialize_chapa_payment
from payments.services import create_payouts_for_master_order

logger = logging.getLogger(__name__)

# ── Reservation TTL per payment method (in minutes) ──
RESERVATION_TTL = {
    "chapa": 15,
    "bank_transfer": 2880,  # 48 hours — bank transfers can take time (weekends/holidays)
    "cod": 1440,            # 24 hours
}


class CheckoutView(generics.GenericAPIView):
    serializer_class = CheckoutSerializer
    permission_classes = [IsAuthenticated]

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)

        cart_id = serializer.validated_data.get("cart_id")
        payment_method = serializer.validated_data.get("payment_method", "chapa")
        fulfillment_type = serializer.validated_data.get("fulfillment_type", "delivery")
        shipping_data = serializer.validated_data

        ttl = RESERVATION_TTL.get(payment_method, 15)

        try:
            master_order, reservation_uuids = perform_checkout(
                request.user, cart_id,
                shipping_data=shipping_data,
                reservation_ttl_minutes=ttl,
                payment_method=payment_method,
                fulfillment_type=fulfillment_type,
            )
        except ValueError as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            logger.exception("Checkout failed unexpectedly")
            return Response({"detail": "Checkout failed. Please try again."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        tx_ref = str(uuid.uuid4())

        # ── CHAPA PAYMENT ──
        if payment_method == "chapa":
            return self._handle_chapa(request, master_order, reservation_uuids, tx_ref)

        # ── BANK TRANSFER ──
        elif payment_method == "bank_transfer":
            PaymentAttempt.objects.create(
                master_order=master_order,
                gateway="bank_transfer",
                reference=tx_ref,
                amount=master_order.total_amount,
                status="initiated",
                metadata={
                    "reservations": reservation_uuids,
                    "payment_mode": "bank_transfer",
                },
            )
            return Response({
                "master_order_id": master_order.id,
                "payment_url": None,
                "payment_mode": "bank_transfer",
            }, status=status.HTTP_201_CREATED)

        # ── CASH ON DELIVERY (COD) ──
        elif payment_method == "cod":
            PaymentAttempt.objects.create(
                master_order=master_order,
                gateway="cod",
                reference=tx_ref,
                amount=master_order.total_amount,
                status="initiated",
                metadata={
                    "reservations": reservation_uuids,
                    "payment_mode": "cod",
                },
            )
            return Response({
                "master_order_id": master_order.id,
                "payment_url": None,
                "payment_mode": "cod",
            }, status=status.HTTP_201_CREATED)

        return Response({"detail": "Invalid payment method."}, status=status.HTTP_400_BAD_REQUEST)

    def _handle_chapa(self, request, master_order, reservation_uuids, tx_ref):
        """Initialize Chapa payment."""
        vendor_orders = list(master_order.vendor_orders.select_related("company").all())
        is_single_vendor = len(vendor_orders) == 1

        chapa_kwargs = dict(
            amount=master_order.total_amount,
            email=request.user.email,
            phone_number=getattr(request.user, "phone_number", "") or "",
            tx_ref=tx_ref,
            first_name=request.user.first_name or "",
            last_name=request.user.last_name or "",
        )

        payment_mode = "direct"

        if is_single_vendor:
            company = vendor_orders[0].company
            if company.chapa_sub_account_id:
                fee_percent = Decimal(str(getattr(settings, "PLATFORM_FEE_PERCENT", "2.50")))
                chapa_kwargs["subaccount_id"] = company.chapa_sub_account_id
                chapa_kwargs["split_type"] = "percentage"
                chapa_kwargs["split_value"] = float(fee_percent / Decimal("100"))
                payment_mode = "split"

        attempt = PaymentAttempt.objects.create(
            master_order=master_order,
            gateway="chapa",
            reference=tx_ref,
            amount=master_order.total_amount,
            status="initiated",
            metadata={
                "reservations": reservation_uuids,
                "payment_mode": payment_mode,
                "vendor_count": len(vendor_orders),
            },
        )

        try:
            chapa_resp = initialize_chapa_payment(**chapa_kwargs)
        except Exception as e:
            logger.exception("Chapa initialization failed")
            rollback_reservations_for_master(master_order)
            attempt.status = "failed"
            attempt.metadata.update({"error": str(e)})
            attempt.save(update_fields=["status", "metadata"])
            master_order.status = "cancelled"
            master_order.save(update_fields=["status"])
            return Response({"detail": "Payment initialization failed"}, status=status.HTTP_502_BAD_GATEWAY)

        if chapa_resp.get("status") == "success":
            payment_url = chapa_resp["data"].get("checkout_url")
            attempt.metadata.update({"chapa_response": chapa_resp.get("data")})
            attempt.save(update_fields=["metadata"])
            return Response(
                {
                    "master_order_id": master_order.id,
                    "payment_url": payment_url,
                    "payment_mode": payment_mode,
                },
                status=status.HTTP_201_CREATED,
            )
        else:
            logger.warning("Chapa init returned error: %s", chapa_resp)
            rollback_reservations_for_master(master_order)
            attempt.status = "failed"
            attempt.metadata.update({"chapa_response": chapa_resp})
            attempt.save(update_fields=["status", "metadata"])
            master_order.status = "cancelled"
            master_order.save(update_fields=["status"])
            return Response(
                {"detail": "Payment initialization failed", "details": chapa_resp},
                status=status.HTTP_400_BAD_REQUEST,
            )


class ReceiptUploadView(generics.CreateAPIView):
    """Upload a bank transfer receipt for a pending or payment_failed order."""
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request, pk):
        from payments.models import BankTransferReceipt, BankPaymentInfo
        from payments.serializers import BankTransferReceiptSerializer
        from django.db import transaction

        master_order = get_object_or_404(MasterOrder, pk=pk, user=request.user)

        if master_order.payment_method != "bank_transfer":
            return Response(
                {"detail": "This order does not use bank transfer."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if master_order.status == "paid":
            return Response(
                {"detail": "This order is already paid."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if master_order.status == "cancelled":
            return Response(
                {"detail": "This order has been cancelled and cannot accept payment receipts."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        
        # Guard: Ensure it's single vendor (though serializer also blocks multi-vendor bank transfer)
        if master_order.vendor_orders.count() > 1:
            return Response(
                {"detail": "Multi-vendor orders cannot use bank transfer."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        receipt_image = request.FILES.get("receipt_image")
        if not receipt_image:
            return Response({"detail": "Receipt image is required."}, status=status.HTTP_400_BAD_REQUEST)

        bank_info_id = request.data.get("bank_info")
        bank_name = request.data.get("bank_name", "")
        amount = request.data.get("amount", master_order.total_amount)

        bank_info = None
        if bank_info_id:
            bank_info = BankPaymentInfo.objects.filter(id=bank_info_id, is_active=True).first()
            if bank_info:
                bank_name = bank_info.bank_name

        with transaction.atomic():
            receipt = BankTransferReceipt.objects.create(
                master_order=master_order,
                bank_info=bank_info,
                bank_name=bank_name,
                receipt_image=receipt_image,
                amount=amount,
            )

            # Reset the master order and vendor order status to pending for review cycle
            if master_order.status in ["pending", "payment_failed"]:
                master_order.status = "pending"
                master_order.save(update_fields=["status"])

                for vendor_order in master_order.vendor_orders.all():
                    if vendor_order.status in ["pending", "cancelled"]:
                        vendor_order.status = "pending"
                        vendor_order.save(update_fields=["status"])

        serializer = BankTransferReceiptSerializer(receipt, context={"request": request})
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class MyOrdersListView(generics.ListAPIView):
    """Customer's order history."""
    serializer_class = MasterOrderSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return MasterOrder.objects.filter(
            user=self.request.user
        ).select_related(
            "shipping_address_ref"
        ).prefetch_related(
            "vendor_orders__company", 
            "vendor_orders__items__product_reference__images",
            "vendor_orders__delivery__delivery_person",
        ).order_by("-created_at")



class OrderDetailView(generics.RetrieveAPIView):
    serializer_class = MasterOrderSerializer
    permission_classes = [IsOrderOwner]

    def get_queryset(self):
        return MasterOrder.objects.all().select_related(
            "shipping_address_ref"
        ).prefetch_related(
            "vendor_orders__company", 
            "vendor_orders__items__product_reference__images",
            "vendor_orders__delivery__delivery_person",
        )


class OrderPaymentMethodUpdateView(generics.GenericAPIView):
    """
    Allow customers to change the payment method of a pending order.
    Re-evaluates multi-vendor rules, updates reservation TTLs, and creates a new PaymentAttempt.
    """
    permission_classes = [IsAuthenticated, IsOrderOwner]

    def patch(self, request, pk, *args, **kwargs):
        master_order = get_object_or_404(MasterOrder, pk=pk, user=request.user)

        if master_order.status != "pending":
            return Response(
                {"detail": "Payment method can only be changed for pending orders."},
                status=status.HTTP_400_BAD_REQUEST
            )

        new_payment_method = request.data.get("payment_method")
        if new_payment_method not in ["chapa", "bank_transfer", "cod"]:
            return Response(
                {"detail": "Invalid payment method."},
                status=status.HTTP_400_BAD_REQUEST
            )

        vendor_orders = list(master_order.vendor_orders.select_related("company").all())
        if len(vendor_orders) > 1 and new_payment_method in ["bank_transfer", "cod"]:
            return Response(
                {"detail": "Multi-vendor orders must use Chapa payment."},
                status=status.HTTP_400_BAD_REQUEST
            )

        master_order.payment_method = new_payment_method
        master_order.save(update_fields=["payment_method"])

        ttl = RESERVATION_TTL.get(new_payment_method, 15)
        new_expires_at = timezone.now() + timedelta(minutes=ttl)

        reservation_uuids = []
        for vo in vendor_orders:
            for item in vo.items.select_related("reservation").all():
                if item.reservation_id and not item.reservation.committed:
                    res = item.reservation
                    res.expires_at = new_expires_at
                    res.save(update_fields=["expires_at"])
                    reservation_uuids.append(str(res.reservation_uuid))

        tx_ref = str(uuid.uuid4())

        if new_payment_method == "chapa":
            return self._handle_chapa(request, master_order, reservation_uuids, tx_ref, vendor_orders)
        elif new_payment_method == "bank_transfer":
            PaymentAttempt.objects.create(
                master_order=master_order,
                gateway="bank_transfer",
                reference=tx_ref,
                amount=master_order.total_amount,
                status="initiated",
                metadata={
                    "reservations": reservation_uuids,
                    "payment_mode": "bank_transfer",
                },
            )
            return Response({
                "master_order_id": master_order.id,
                "payment_url": None,
                "payment_mode": "bank_transfer",
            }, status=status.HTTP_200_OK)
        elif new_payment_method == "cod":
            PaymentAttempt.objects.create(
                master_order=master_order,
                gateway="cod",
                reference=tx_ref,
                amount=master_order.total_amount,
                status="initiated",
                metadata={
                    "reservations": reservation_uuids,
                    "payment_mode": "cod",
                },
            )
            return Response({
                "master_order_id": master_order.id,
                "payment_url": None,
                "payment_mode": "cod",
            }, status=status.HTTP_200_OK)

    def _handle_chapa(self, request, master_order, reservation_uuids, tx_ref, vendor_orders):
        is_single_vendor = len(vendor_orders) == 1

        chapa_kwargs = dict(
            amount=master_order.total_amount,
            email=request.user.email,
            phone_number=getattr(request.user, "phone_number", "") or "",
            tx_ref=tx_ref,
            first_name=request.user.first_name or "",
            last_name=request.user.last_name or "",
        )

        payment_mode = "direct"

        if is_single_vendor:
            company = vendor_orders[0].company
            if company.chapa_sub_account_id:
                fee_percent = Decimal(str(getattr(settings, "PLATFORM_FEE_PERCENT", "2.50")))
                chapa_kwargs["subaccount_id"] = company.chapa_sub_account_id
                chapa_kwargs["split_type"] = "percentage"
                chapa_kwargs["split_value"] = float(fee_percent / Decimal("100"))
                payment_mode = "split"

        attempt = PaymentAttempt.objects.create(
            master_order=master_order,
            gateway="chapa",
            reference=tx_ref,
            amount=master_order.total_amount,
            status="initiated",
            metadata={
                "reservations": reservation_uuids,
                "payment_mode": payment_mode,
                "vendor_count": len(vendor_orders),
            },
        )

        try:
            chapa_resp = initialize_chapa_payment(**chapa_kwargs)
        except Exception as e:
            logger.exception("Chapa initialization failed")
            rollback_reservations_for_master(master_order)
            attempt.status = "failed"
            attempt.metadata.update({"error": str(e)})
            attempt.save(update_fields=["status", "metadata"])
            master_order.status = "cancelled"
            master_order.save(update_fields=["status"])
            return Response({"detail": "Payment initialization failed"}, status=status.HTTP_502_BAD_GATEWAY)

        if chapa_resp.get("status") == "success":
            payment_url = chapa_resp["data"].get("checkout_url")
            attempt.metadata.update({"chapa_response": chapa_resp.get("data")})
            attempt.save(update_fields=["metadata"])
            return Response(
                {
                    "master_order_id": master_order.id,
                    "payment_url": payment_url,
                    "payment_mode": payment_mode,
                },
                status=status.HTTP_200_OK,
            )
        else:
            logger.warning("Chapa init returned error: %s", chapa_resp)
            rollback_reservations_for_master(master_order)
            attempt.status = "failed"
            attempt.metadata.update({"chapa_response": chapa_resp})
            attempt.save(update_fields=["status", "metadata"])
            master_order.status = "cancelled"
            master_order.save(update_fields=["status"])
            return Response(
                {"detail": "Payment initialization failed", "details": chapa_resp},
                status=status.HTTP_400_BAD_REQUEST,
            )


class CustomerVendorOrderConfirmReceiptView(generics.GenericAPIView):
    """
    Customer confirms receipt of a VendorOrder that has been marked as delivered by the driver.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request, pk, *args, **kwargs):
        vendor_order = get_object_or_404(VendorOrder, pk=pk, master__user=request.user)

        if vendor_order.delivery_status != "delivered":
            return Response(
                {"detail": "Order has not been delivered by the driver yet."},
                status=status.HTTP_400_BAD_REQUEST
            )

        if vendor_order.status == "fulfilled":
            return Response(
                {"detail": "Order is already fulfilled."},
                status=status.HTTP_400_BAD_REQUEST
            )

        vendor_order.status = "fulfilled"
        vendor_order.save(update_fields=["status"])
        
        # We need to trigger the save method hook for statistics update
        # Since update_fields skips some signals or custom save logic if not careful,
        # we explicitly call save() without update_fields just to be safe,
        # but wait, the override uses super().save(*args, **kwargs), which works with update_fields.
        # But wait, in models.py:
        # if old.status != 'fulfilled' and self.status == 'fulfilled':
        # This hook runs even if update_fields is passed. Let's just call save().
        vendor_order.save()

        return Response({"detail": "Order confirmed as received."}, status=status.HTTP_200_OK)

class CustomerSelfPickupVendorOrderConfirmReceiptView(generics.GenericAPIView):
    """
    Customer collects their order from the vendor.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request, pk, *args, **kwargs):
        vendor_order = get_object_or_404(VendorOrder, pk=pk, master__user=request.user)

        # Ensure the order fulfillment type is self pickup
        if vendor_order.master.fulfillment_type != "pickup":
            return Response(
                {"detail": "Order is not a pickup order."},
                status=status.HTTP_400_BAD_REQUEST
            )

        if vendor_order.status == "fulfilled":
            return Response(
                {"detail": "Order is already fulfilled."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Enforce payment completion check for online/bank payments
        payment_method = vendor_order.master.payment_method
        if payment_method in ["chapa", "bank_transfer"]:
            if vendor_order.master.status != "paid":
                return Response(
                    {"detail": f"Payment must be completed before self-pickup. Current payment status is '{vendor_order.master.status}'."},
                    status=status.HTTP_400_BAD_REQUEST
                )
        elif payment_method == "cod":
            # For COD, the customer collects the items and marks the order as fulfilled.
            # Vendor admin will collect the payment and mark the master order paid separately.
            pass
        else:
            return Response(
                {"detail": "Unsupported payment method."},
                status=status.HTTP_400_BAD_REQUEST
            )

        vendor_order.status = "fulfilled"
        vendor_order.save()

        return Response({"detail": "Order confirmed as received."}, status=status.HTTP_200_OK)


class CustomerVendorOrderReportIssueView(generics.GenericAPIView):
    """
    Customer reports an issue with a VendorOrder that has been marked as delivered.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request, pk, *args, **kwargs):
        vendor_order = get_object_or_404(VendorOrder, pk=pk, master__user=request.user)

        # Enforce correct status check based on fulfillment type
        fulfillment_type = vendor_order.master.fulfillment_type
        if fulfillment_type == "delivery":
            if vendor_order.delivery_status != "delivered" and vendor_order.delivery_status != "failed":
                return Response(
                    {"detail": "Order has not been delivered by the driver yet."},
                    status=status.HTTP_400_BAD_REQUEST
                )
            elif vendor_order.delivery_status == "failed":
                    return Response(
                        {"detail": "Order has already failed to be delivered."},
                        status=status.HTTP_400_BAD_REQUEST
                    )
        elif fulfillment_type == "pickup":
            if vendor_order.status != "processing":
                return Response(
                    {"detail": "Order is not prepared by the store yet."},
                    status=status.HTTP_400_BAD_REQUEST
                )

        if vendor_order.status == "fulfilled":
            return Response(
                {"detail": "Order is already fulfilled and cannot be disputed."},
                status=status.HTTP_400_BAD_REQUEST
            )

        issue_reason = request.data.get("reason", "No reason provided")
        vendor_order.status = "cancelled"
        vendor_order.delivery_status = "failed"
        vendor_order.delivery_notes = f"Dispute: {issue_reason}"
        vendor_order.save()

        # Update delivery assignment status to failed if it exists
        if hasattr(vendor_order, "delivery"):
            delivery = vendor_order.delivery
            delivery.status = "failed"
            delivery.save()

        return Response({"detail": "Issue reported successfully."}, status=status.HTTP_200_OK)



class ShippingAddressViewSet(viewsets.ModelViewSet):
    """CRUD for customer shipping addresses."""
    serializer_class = ShippingAddressSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = None  # Return simple list for checkout

    def get_queryset(self):
        return ShippingAddress.objects.filter(user=self.request.user).order_by("-is_default", "-id")

    def perform_create(self, serializer):
        is_default = serializer.validated_data.get("is_default", False)
        if not self.get_queryset().exists():
            is_default = True
            
        if is_default:
            self.get_queryset().update(is_default=False)
            
        serializer.save(user=self.request.user, is_default=is_default)

    def perform_update(self, serializer):
        is_default = serializer.validated_data.get("is_default")
        if is_default is True:
            self.get_queryset().exclude(pk=serializer.instance.pk).update(is_default=False)
            
        serializer.save()


# ── Vendor Orders (staff dashboard) ──

class VendorOrderListView(generics.ListAPIView):
    serializer_class = VendorOrderSerializer
    permission_classes = [IsVendorStaff]

    def get_queryset(self):
        return VendorOrder.objects.filter(
            company__slug=self.kwargs["company_slug"]
        ).select_related("company", "delivery__delivery_person").prefetch_related(
            "items__product_reference__images"
        ).order_by("-created_at")


class VendorOrderDetailView(generics.RetrieveUpdateAPIView):
    serializer_class = VendorOrderSerializer

    def get_permissions(self):
        if self.request.method in ["PATCH", "PUT"]:
            return [IsVendorStaff()]
        return [IsOrderOwnerOrCompanyStaff()]

    def get_queryset(self):
        return VendorOrder.objects.filter(
            company__slug=self.kwargs["company_slug"]
        ).select_related("company", "delivery__delivery_person").prefetch_related(
            "items__product_reference__images"
        )

    def perform_update(self, serializer):
        old_status = self.get_object().status
        instance = serializer.save()
        new_status = instance.status

        # If transitioning to 'confirmed' (manual confirmation for COD/Bank), 
        # trigger inventory commitment and invoice generation.
        if old_status != "confirmed" and new_status == "confirmed":
            from .services import confirm_vendor_order
            confirm_vendor_order(instance)


# ── Superadmin Admin Views ──

class AdminMasterOrderListView(generics.ListAPIView):
    """Global list of all master orders for platform admins."""
    queryset = MasterOrder.objects.all().select_related(
        "shipping_address_ref", "user"
    ).prefetch_related(
        "vendor_orders__company",
        "vendor_orders__items",
    ).order_by("-created_at")
    serializer_class = MasterOrderSerializer
    permission_classes = [IsSuperUser]


class AdminVendorOrderListView(generics.ListAPIView):
    """
    Vendor orders for platform admins (all companies) and company viewers (read-only,
    scoped to companies where they have the viewer role).
    Company admin/staff should use /orders/company/<slug>/ instead.
    """
    serializer_class = VendorOrderSerializer
    permission_classes = [IsSuperUserOrCompanyViewerReadOnly]

    def get_queryset(self):
        queryset = (
            VendorOrder.objects.select_related("company", "master__user")
            .prefetch_related("items", "delivery__delivery_person")
            .order_by("-created_at")
        )
        user = self.request.user
        if user.is_superuser:
            return queryset
        viewer_company_ids = CompanyUser.objects.filter(
            user=user,
            role="viewer",
            is_active=True,
        ).values_list("company_id", flat=True)
        return queryset.filter(company_id__in=viewer_company_ids)


class AdminAnalyticsOverviewView(generics.GenericAPIView):
    """
    Role-aware analytics endpoint:
    - Superuser: platform-wide analytics
    - Company members (owner/admin/staff/viewer): only their companies
    """
    permission_classes = [IsAuthenticated]

    def get(self, request, *args, **kwargs):
        period = request.query_params.get("period", "week")
        if period not in ["week", "month", "year"]:
            return Response({"detail": "Invalid period. Use week|month|year."}, status=status.HTTP_400_BAD_REQUEST)

        user = request.user
        is_super = bool(user and user.is_superuser)

        memberships = CompanyUser.objects.filter(
            user=user,
            is_active=True,
            role__in=["owner", "admin", "staff", "viewer"],
        ).select_related("company")

        if not is_super and not memberships.exists():
            raise PermissionDenied("You do not have access to company analytics.")

        requested_slug = request.query_params.get("company_slug")
        allowed_company_ids = set(memberships.values_list("company_id", flat=True))

        selected_company = None
        if requested_slug:
            selected_company = Company.objects.filter(slug=requested_slug).first()
            if not selected_company:
                return Response({"detail": "Company not found."}, status=status.HTTP_404_NOT_FOUND)
            if not is_super and selected_company.id not in allowed_company_ids:
                raise PermissionDenied("You are not allowed to view this company analytics.")
        elif not is_super:
            selected_company = memberships.first().company

        scope = "platform" if is_super and selected_company is None else "company"
        company_filter_id = selected_company.id if selected_company else None

        now = timezone.now()
        current_start, previous_start, previous_end = self._period_windows(now, period)

        amount_expr = ExpressionWrapper(
            F("unit_price") * F("qty") + F("tax_amount"),
            output_field=DecimalField(max_digits=14, decimal_places=2),
        )

        if scope == "platform":
            paid_orders = MasterOrder.objects.filter(status="paid")
            orders_qs = MasterOrder.objects.all()
            order_status_data = [
                {"name": name.title(), "value": count}
                for name, count in orders_qs.values_list("status").annotate(count=Count("id"))
            ]
            company_total_count = Company.objects.count()
            company_active_count = Company.objects.filter(is_active=True).count()
            products_count = CompanyProduct.objects.filter(is_active=True, company__is_active=True).count()
            users_count = CompanyUser.objects.filter(is_active=True).values("user_id").distinct().count()
            revenue_series = self._build_revenue_series(
                MasterOrder.objects.filter(status="paid"),
                "created_at",
                "total_amount",
                period,
                current_start,
                previous_start,
                previous_end,
            )
            recent_orders_qs = MasterOrder.objects.select_related("user").prefetch_related("vendor_orders").order_by("-created_at")[:8]
            recent_orders = [
                {
                    "id": f"#{o.id}",
                    "customer": (f"{o.user.first_name} {o.user.last_name}".strip() or o.user.username or o.user.email),
                    "amount": float(o.total_amount or 0),
                    "status": o.status,
                    "paymentStatus": o.payment_status,
                    "date": o.created_at,
                    "vendors": o.vendor_orders.count(),
                }
                for o in recent_orders_qs
            ]
            order_item_base = OrderItem.objects.filter(vendor_order__master__status="paid")
        else:
            paid_orders = VendorOrder.objects.filter(master__status="paid", company_id=company_filter_id)
            orders_qs = VendorOrder.objects.filter(company_id=company_filter_id)
            order_status_data = [
                {"name": name.title(), "value": count}
                for name, count in orders_qs.values_list("status").annotate(count=Count("id"))
            ]
            products_count = CompanyProduct.objects.filter(
                is_active=True,
                company_id=company_filter_id,
                company__is_active=True,
            ).count()
            users_count = CompanyUser.objects.filter(is_active=True, company_id=company_filter_id).values("user_id").distinct().count()
            revenue_series = self._build_revenue_series(
                VendorOrder.objects.filter(master__status="paid", company_id=company_filter_id),
                "created_at",
                "amount",
                period,
                current_start,
                previous_start,
                previous_end,
            )
            recent_orders_qs = VendorOrder.objects.select_related("master__user").filter(company_id=company_filter_id).order_by("-created_at")[:8]
            recent_orders = [
                {
                    "id": f"#{o.master_id}-{o.id}",
                    "customer": (f"{o.master.user.first_name} {o.master.user.last_name}".strip() or o.master.user.username or o.master.user.email),
                    "amount": float(o.amount or 0),
                    "status": o.status,
                    "paymentStatus": o.master.payment_status,
                    "date": o.created_at,
                    "vendors": 1,
                }
                for o in recent_orders_qs
            ]
            order_item_base = OrderItem.objects.filter(
                vendor_order__master__status="paid",
                vendor_order__company_id=company_filter_id,
            )

        total_orders = orders_qs.count()
        paid_count = paid_orders.count()
        paid_revenue = paid_orders.aggregate(total=Coalesce(Sum("total_amount" if scope == "platform" else "amount"), Decimal("0.00")))["total"]
        avg_order_value = (paid_revenue / paid_count) if paid_count else Decimal("0.00")

        current_attempts = PaymentAttempt.objects.filter(created_at__gte=current_start)
        if scope == "company":
            current_attempts = current_attempts.filter(master_order__vendor_orders__company_id=company_filter_id).distinct()
        initiated_count = current_attempts.count()
        success_count = current_attempts.filter(status="success").count()
        success_rate = round((success_count / initiated_count) * 100, 2) if initiated_count else 0

        active_categories = order_item_base.values("title").distinct().count()

        top_products_rows = (
            order_item_base
            .values("title", "vendor_order__company__name")
            .annotate(sales=Coalesce(Sum(amount_expr), Decimal("0.00")))
            .order_by("-sales")[:6]
        )
        top_products = [
            {
                "name": (
                    f'{row["title"] or "Unknown Product"} ({row["vendor_order__company__name"]})'
                    if row.get("vendor_order__company__name")
                    else (row["title"] or "Unknown Product")
                ),
                "product_name": row["title"] or "Unknown Product",
                "company_name": row.get("vendor_order__company__name") or "",
                "sales": float(row["sales"] or 0),
            }
            for row in top_products_rows
        ]

        product_sales_trend = self._build_product_trend(order_item_base, amount_expr)

        available_companies = []
        if is_super:
            available_companies = list(
                Company.objects.filter(is_active=True).values("id", "name", "slug").order_by("name")
            )
        else:
            available_companies = [
                {"id": m.company_id, "name": m.company.name, "slug": m.company.slug}
                for m in memberships
            ]
        summary = {}
        if scope == "platform":
            summary = {
                "company_total_count": company_total_count,
                "company_active_count": company_active_count,
                "products": products_count,
                "users": users_count,
                "orders": total_orders,
                "payments_total": float(paid_revenue),
                "avg_order_value": float(avg_order_value),
                "success_rate": success_rate,
                "active_categories": active_categories,
            }
        else:
            summary = {
                "products": products_count,
                "users": users_count,
                "orders": total_orders,
                "payments_total": float(paid_revenue),
                "avg_order_value": float(avg_order_value),
                "success_rate": success_rate,
                "active_categories": active_categories,
            }
        data = {
            "scope": scope,
            "selected_company": (
                {"id": selected_company.id, "name": selected_company.name, "slug": selected_company.slug}
                if selected_company else None
            ),
            "available_companies": available_companies,
            "summary": summary,
            "revenue_series": revenue_series,
            "order_status": order_status_data,
            "top_products": top_products,
            "product_sales_trend": product_sales_trend,
            "recent_orders": recent_orders,
        }
        return Response(data, status=status.HTTP_200_OK)

    def _period_windows(self, now, period):
        if period == "week":
            current_start = now - timedelta(days=6)
            previous_start = current_start - timedelta(days=7)
            previous_end = current_start
        elif period == "month":
            current_start = now - timedelta(days=27)
            previous_start = current_start - timedelta(days=28)
            previous_end = current_start
        else:
            current_start = now - timedelta(days=364)
            previous_start = current_start - timedelta(days=365)
            previous_end = current_start
        return current_start, previous_start, previous_end

    def _build_revenue_series(self, queryset, date_field, amount_field, period, current_start, previous_start, previous_end):
        if period == "week":
            current_rows = (
                queryset.filter(**{f"{date_field}__gte": current_start})
                .annotate(bucket=TruncDate(date_field))
                .values("bucket")
                .annotate(total=Coalesce(Sum(amount_field), Decimal("0.00")))
                .order_by("bucket")
            )
            previous_rows = (
                queryset.filter(**{f"{date_field}__gte": previous_start, f"{date_field}__lt": previous_end})
                .annotate(bucket=TruncDate(date_field))
                .values("bucket")
                .annotate(total=Coalesce(Sum(amount_field), Decimal("0.00")))
                .order_by("bucket")
            )
            current_map = {self._to_date(row["bucket"]): float(row["total"]) for row in current_rows}
            previous_map = {self._to_date(row["bucket"]): float(row["total"]) for row in previous_rows}
            labels = []
            for i in range(7):
                day = (current_start + timedelta(days=i)).date()
                prev_day = day - timedelta(days=7)
                labels.append({
                    "label": day.strftime("%a"),
                    "revenue": current_map.get(day, 0),
                    "prevRevenue": previous_map.get(prev_day, 0),
                })
            return labels

        month_rows = (
            queryset.filter(**{f"{date_field}__gte": previous_start})
            .annotate(bucket=TruncMonth(date_field))
            .values("bucket")
            .annotate(total=Coalesce(Sum(amount_field), Decimal("0.00")))
            .order_by("bucket")
        )
        month_map = {f"{row['bucket'].year}-{row['bucket'].month:02d}": float(row["total"]) for row in month_rows}

        if period == "month":
            labels = []
            for i in range(4):
                curr_point = previous_end - timedelta(days=28 - i * 7)
                prev_point = curr_point - timedelta(days=28)
                curr_key = f"{curr_point.year}-{curr_point.month:02d}"
                prev_key = f"{prev_point.year}-{prev_point.month:02d}"
                labels.append({
                    "label": f"W{i + 1}",
                    "revenue": month_map.get(curr_key, 0),
                    "prevRevenue": month_map.get(prev_key, 0),
                })
            return labels

        labels = []
        base = current_start.replace(day=1)
        for i in range(12):
            month_point = self._add_months(base, i)
            prev_month = self._add_months(month_point, -12)
            curr_key = f"{month_point.year}-{month_point.month:02d}"
            prev_key = f"{prev_month.year}-{prev_month.month:02d}"
            labels.append({
                "label": month_point.strftime("%b"),
                "revenue": month_map.get(curr_key, 0),
                "prevRevenue": month_map.get(prev_key, 0),
            })
        return labels

    def _to_date(self, value):
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        return value

    def _add_months(self, dt, months):
        month_index = (dt.month - 1) + months
        year = dt.year + (month_index // 12)
        month = (month_index % 12) + 1
        return dt.replace(year=year, month=month, day=1)

    def _build_product_trend(self, order_item_base, amount_expr):
        last_six_months_start = (timezone.now() - timedelta(days=180)).replace(day=1)
        top3 = list(
            order_item_base
            .values("title")
            .annotate(sales=Coalesce(Sum(amount_expr), Decimal("0.00")))
            .order_by("-sales")[:3]
        )
        top_names = [row["title"] for row in top3 if row["title"]]
        if not top_names:
            return []

        trend_rows = (
            order_item_base
            .filter(vendor_order__created_at__gte=last_six_months_start, title__in=top_names)
            .annotate(bucket=TruncMonth("vendor_order__created_at"))
            .values("bucket", "title")
            .annotate(sales=Coalesce(Sum(amount_expr), Decimal("0.00")))
            .order_by("bucket")
        )

        matrix = {}
        for row in trend_rows:
            key = row["bucket"].strftime("%Y-%m")
            if key not in matrix:
                matrix[key] = {}
            matrix[key][row["title"]] = float(row["sales"])

        out = []
        for i in range(6):
            dt = (last_six_months_start + timedelta(days=32 * i)).replace(day=1)
            key = dt.strftime("%Y-%m")
            row = {"month": dt.strftime("%b")}
            for name in top_names:
                row[name] = matrix.get(key, {}).get(name, 0)
            out.append(row)
        return out


class VendorOrderPrepareView(generics.GenericAPIView):
    """
    Transition a VendorOrder status from 'confirmed' to 'processing' (Prepared).
    Restricted to superadmins, company admins (owner/admin), and company staff.
    """
    permission_classes = [IsVendorStaff]

    def post(self, request, company_slug, pk, *args, **kwargs):
        vendor_order = get_object_or_404(
            VendorOrder, 
            pk=pk, 
            company__slug=company_slug
        )
        
        # Validation: Order must be in 'confirmed' or ('pending' if COD)
        is_cod = vendor_order.master.payment_method == "cod"
        if vendor_order.status != "confirmed" and not (is_cod and vendor_order.status == "pending"):
            return Response(
                {"detail": f"Only orders in 'confirmed' status can be prepared. Current status is '{vendor_order.status}'."},
                status=status.HTTP_400_BAD_REQUEST
            )
            
        from django.db import transaction
        with transaction.atomic():
            if vendor_order.status == "pending" and is_cod:
                # Commit reservations
                for item in vendor_order.items.select_related("reservation").all():
                    if item.reservation and not item.reservation.committed:
                        item.reservation.mark_committed()
                # Generate tax invoices
                from .services import generate_tax_invoices
                generate_tax_invoices(vendor_order.master)

            vendor_order.status = "processing"
            vendor_order.save(update_fields=["status"])

            # Tell the customer this vendor is now preparing their items.
            from notifications.services import notify_on_commit
            notify_on_commit(
                "vendororder.preparing", vendor_order.master.user,
                context={
                    "company": vendor_order.company.name,
                    "order_id": vendor_order.id,
                    "master_order_id": vendor_order.master.id,
                },
                dedup_key=f"vendororder.preparing:{vendor_order.id}",                                                                  
            )

        serializer = VendorOrderSerializer(vendor_order, context={"request": request})
        return Response(serializer.data, status=status.HTTP_200_OK)



class VendorOrderConfirmCODView(generics.GenericAPIView):
    """
    Confirm receipt of Cash on Delivery payment for a VendorOrder.
    Sets the MasterOrder status to 'paid', immediately reducing the driver's Cash on Hand.
    Restricted to superadmins, company admins, and company staff.
    """
    permission_classes = [IsVendorStaff]

    def post(self, request, company_slug, pk, *args, **kwargs):
        vendor_order = get_object_or_404(
            VendorOrder,
            pk=pk,
            company__slug=company_slug
        )

        # Validation: Payment method must be COD
        if vendor_order.master.payment_method != "cod":
            return Response(
                {"detail": "Only Cash on Delivery (COD) orders can be confirmed via this endpoint."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Update MasterOrder status to paid
        master_order = vendor_order.master
        if master_order.status != "paid":
            master_order.status = "paid"
            master_order.save(update_fields=["status"])

        serializer = VendorOrderSerializer(vendor_order, context={"request": request})
        return Response(serializer.data, status=status.HTTP_200_OK)


class VendorOrderConfirmPickupPaymentView(generics.GenericAPIView):
    """
    Vendor staff confirms payment for a self-pickup order (payment_method='cod').
    Sets MasterOrder status to 'paid'.
    Restricted to company staff.
    """
    permission_classes = [IsVendorStaff]

    def post(self, request, company_slug, pk, *args, **kwargs):
        vendor_order = get_object_or_404(
            VendorOrder,
            pk=pk,
            company__slug=company_slug
        )

        if vendor_order.master.fulfillment_type != "pickup":
            return Response(
                {"detail": "Only self-pickup orders can have payment confirmed via this endpoint."},
                status=status.HTTP_400_BAD_REQUEST
            )

        if vendor_order.master.payment_method != "cod":
            return Response(
                {"detail": "Only Cash on Delivery (COD) pickup orders require manual payment confirmation."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Update MasterOrder status to paid
        master_order = vendor_order.master
        if master_order.status != "paid":
            master_order.status = "paid"
            master_order.save(update_fields=["status"])

        serializer = VendorOrderSerializer(vendor_order, context={"request": request})
        return Response(serializer.data, status=status.HTTP_200_OK)


