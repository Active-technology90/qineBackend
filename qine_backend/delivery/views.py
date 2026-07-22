from rest_framework import generics, permissions, status
from rest_framework.response import Response
from django.utils import timezone
from django.db import models
from .models import DeliveryAssignment
from .serializers import DeliveryAssignmentSerializer
from django_filters.rest_framework import DjangoFilterBackend
from companies.permissions import IsCompanyStaffOrDriver
from companies.models import CompanyUser

class DeliveryListCreateView(generics.ListCreateAPIView):
    """
    GET: List deliveries.
      - Drivers see their assigned deliveries.
      - Company Staff see all deliveries for their company.
    POST: Assign a delivery (Staff only).
    """
    serializer_class = DeliveryAssignmentSerializer
    permission_classes = [permissions.IsAuthenticated, IsCompanyStaffOrDriver]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['status']
    # Drivers typically have <50 active deliveries — pagination causes the app
    # to miss new assignments that land on later pages.
    pagination_class = None

    def get_queryset(self):
        user = self.request.user
        
        if user.is_superuser:
            return DeliveryAssignment.objects.all().order_by('-assigned_at')
            
        # Find companies where the user is staff/admin/owner
        staff_company_ids = CompanyUser.objects.filter(
            user=user, 
            role__in=['owner', 'admin', 'staff']
        ).values_list('company_id', flat=True)
        
        if staff_company_ids:
            # Staff/Admin path: all deliveries for managed companies + own assignments
            return DeliveryAssignment.objects.filter(
                models.Q(vendor_order__company_id__in=staff_company_ids) | 
                models.Q(delivery_person=user)
            ).order_by('-assigned_at').distinct()
            
        # Driver-only path: only deliveries explicitly assigned to this user
        return DeliveryAssignment.objects.filter(
            delivery_person=user
        ).order_by('-assigned_at')

    def perform_create(self, serializer):
        delivery = serializer.save()
        _notify_driver_assigned(delivery)


def _notify_driver_assigned(delivery):
    """Notify the delivery person that an order has been assigned to them."""
    if not delivery.delivery_person_id:
        return
    from notifications.services import notify_on_commit
    vo = delivery.vendor_order
    notify_on_commit(
        "delivery.assigned", delivery.delivery_person,
        context={
            "order_id": vo.id,
            "company": vo.company.name,
            "tracking_id": str(delivery.tracking_id),
        },
        dedup_key=f"delivery.assigned:{delivery.id}:{delivery.delivery_person_id}",
    )


class DeliveryDetailView(generics.RetrieveUpdateAPIView):
    """
    GET: Retrieve specific delivery.
    PATCH/PUT: Update delivery details (e.g. reassign driver — staff only).
    """
    serializer_class = DeliveryAssignmentSerializer
    permission_classes = [permissions.IsAuthenticated, IsCompanyStaffOrDriver]
    
    def get_queryset(self):
        user = self.request.user
        
        if user.is_superuser:
            return DeliveryAssignment.objects.all()
            
        # Staff/Admin can view & update any delivery in their companies
        staff_company_ids = CompanyUser.objects.filter(
            user=user,
            role__in=['owner', 'admin', 'staff']
        ).values_list('company_id', flat=True)
        
        if staff_company_ids:
            return DeliveryAssignment.objects.filter(
                models.Q(vendor_order__company_id__in=staff_company_ids) |
                models.Q(delivery_person=user)
            ).distinct()
        
        # Drivers can only view deliveries assigned to them
        return DeliveryAssignment.objects.filter(delivery_person=user)

    def perform_update(self, serializer):
        old_person_id = serializer.instance.delivery_person_id
        delivery = serializer.save()
        # Notify only when the driver actually changed (reassignment / first assign).
        if delivery.delivery_person_id and delivery.delivery_person_id != old_person_id:
            _notify_driver_assigned(delivery)

class DeliveryStatusUpdateView(generics.UpdateAPIView):
    """
    PATCH: Driver updates the status of the delivery.
    Scoped to the requesting driver's own assignments only.
    Returns 404 (not 403) if the delivery is not assigned to the requesting user.
    """
    serializer_class = DeliveryAssignmentSerializer
    permission_classes = [permissions.IsAuthenticated]
    
    def get_queryset(self):
        # Only the assigned driver can access their deliveries for status updates.
        # This returns 404 if the delivery isn't assigned to the requesting user,
        # which is clearer than the old 403 "Only the assigned driver" message.
        return DeliveryAssignment.objects.filter(delivery_person=self.request.user)

    def update(self, request, *args, **kwargs):
        delivery = self.get_object()
        new_status = request.data.get('status')
        
        if new_status not in dict(DeliveryAssignment.STATUS_CHOICES):
            return Response({'error': 'Invalid status'}, status=status.HTTP_400_BAD_REQUEST)
            
        # Enforce that only the assigned driver can update the status
        if delivery.delivery_person != request.user:
            return Response(
                {'error': 'Only the assigned driver can update the status.'}, 
                status=status.HTTP_403_FORBIDDEN
            )
            
        delivery.status = new_status
        
        # Cross-model status synchronization
        if new_status == 'out_for_delivery':
            delivery.vendor_order.delivery_status = 'shipped'
            delivery.vendor_order.status = 'shipped'
            delivery.vendor_order.save()
            
        elif new_status == 'delivered':
            delivery.completed_at = timezone.now()
            delivery.vendor_order.delivery_status = 'delivered'
            # Note: We deliberately do NOT set vendor_order.status = 'fulfilled' here.
            # The customer must confirm receipt on the frontend to fulfill the order.
            delivery.vendor_order.save()
            
        delivery.save()

        # Keep the customer informed of delivery progress.
        if new_status in ("out_for_delivery", "delivered"):
            from notifications.services import notify_on_commit
            vo = delivery.vendor_order
            event = "delivery.out_for_delivery" if new_status == "out_for_delivery" else "delivery.delivered"
            notify_on_commit(
                event, vo.master.user,
                context={
                    "company": vo.company.name,
                    "order_id": vo.id,
                    "master_order_id": vo.master.id,
                },
                dedup_key=f"{event}:{delivery.id}",
            )

        return Response(self.get_serializer(delivery).data)


class DeliveryToggleStatusView(generics.GenericAPIView):
    """
    POST: Driver toggles their availability (is_active) across all companies.
    """
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, *args, **kwargs):
        user = request.user
        # Toggle is_active for all 'delivery' roles this user has
        memberships = CompanyUser.objects.filter(user=user, role='delivery')
        
        if not memberships.exists():
            return Response({"error": "No delivery memberships found for this user."}, status=status.HTTP_400_BAD_REQUEST)
        
        # We'll use the state of the first membership to determine the new state (flipped)
        new_state = not memberships.first().is_active
        memberships.update(is_active=new_state)
        
        return Response({
            "is_online": new_state,
            "message": f"Driver is now {'Online' if new_state else 'Offline'}"
        }, status=status.HTTP_200_OK)


class DeliveryCashOnHandView(generics.ListAPIView):
    """
    GET: List the COD orders this driver has delivered but not yet remitted
    to the company/admin (the cash still physically in the driver's hand).

    These are exactly the deliveries that make up the `cash_on_hand` figure
    in DeliveryDriverStatsView: status='delivered', the MasterOrder was paid
    Cash on Delivery, and it has NOT yet been marked 'paid' (settled).
    """
    serializer_class = DeliveryAssignmentSerializer
    permission_classes = [permissions.IsAuthenticated]
    pagination_class = None

    def get_queryset(self):
        return (
            DeliveryAssignment.objects.filter(
                delivery_person=self.request.user,
                status='delivered',
                vendor_order__master__payment_method='cod',
            )
            .exclude(vendor_order__master__status='paid')
            .order_by('-completed_at')
        )


class DeliveryDriverStatsView(generics.GenericAPIView):
    """
    GET: Retrieve performance stats for the authenticated driver.
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, *args, **kwargs):
        user = request.user
        
        # Base queryset for this driver
        driver_deliveries = DeliveryAssignment.objects.filter(delivery_person=user)
        
        # Total Orders
        total_orders = driver_deliveries.count()
        
        # Assigned Orders (Active)
        active_statuses = ['pending', 'accepted', 'picked_up', 'out_for_delivery']
        assigned_orders = driver_deliveries.filter(status__in=active_statuses).count()
        
        # Pending Orders (Specific status 'pending')
        pending_orders = driver_deliveries.filter(status='pending').count()

        # Earnings (Placeholder: Assuming 50 ETB per delivered order until a delivery_fee field is added)
        delivered_count = driver_deliveries.filter(status='delivered').count()
        earnings = delivered_count * 50.00  # 50 ETB fixed rate

        from decimal import Decimal
        from django.db.models import Sum

        cash_on_hand_query = driver_deliveries.filter(
            status='delivered',
            vendor_order__master__payment_method='cod'
        ).exclude(
            vendor_order__master__status='paid'
        ).aggregate(total=Sum('vendor_order__amount'))

        cash_on_hand = cash_on_hand_query['total'] or Decimal('0.00')
        
        return Response({
            "earnings": f"{earnings:.2f}",
            "cash_on_hand": f"{cash_on_hand:.2f}",
            "assigned_orders": assigned_orders,
            "pending_orders": pending_orders,
            "total_orders": total_orders
        }, status=status.HTTP_200_OK)
