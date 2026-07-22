# payments/services.py
from decimal import Decimal
from datetime import timedelta
from django.utils import timezone
from django.conf import settings
from .models import Payout


def create_payouts_for_master_order(master_order):
    """
    Schedule payouts for each vendor order in a master order.
    Deducts platform fee (configured in settings.PLATFORM_FEE_PERCENT).
    """
    payouts = []
    scheduled_at = timezone.now() + timedelta(days=3)
    fee_percent = Decimal(str(getattr(settings, "PLATFORM_FEE_PERCENT", "2.50")))

    for vendor_order in master_order.vendor_orders.select_related("company").all():
        # Skip if payout already exists (idempotent)
        if Payout.objects.filter(vendor_order=vendor_order).exists():
            continue

        gross = vendor_order.amount
        platform_fee = (gross * fee_percent / Decimal("100")).quantize(Decimal("0.01"))
        net = gross - platform_fee

        payout = Payout.objects.create(
            vendor_order=vendor_order,
            company=vendor_order.company,
            gross_amount=gross,
            platform_fee=platform_fee,
            net_amount=net,
            scheduled_at=scheduled_at,
            metadata={
                "fee_percent": str(fee_percent),
                "master_order_id": master_order.id,
            },
        )
        payouts.append(payout)
    return payouts
