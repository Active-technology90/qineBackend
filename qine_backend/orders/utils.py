# orders/utils.py
from inventory.models import InventoryReservation
from django.db import transaction

def rollback_reservations_for_master(master_order):
    """
    Release reservations associated with a master order.
    Uses reservation UUIDs recorded in PaymentAttempt.metadata, if available.
    Otherwise makes a best-effort release by product + qty.
    """
    # Try to pull reservation UUIDs from payment attempt if exists
    attempts = master_order.payments.all().order_by("-created_at")
    uuids = None
    if attempts.exists():
        uuids = attempts[0].metadata.get("reservations", None)

    with transaction.atomic():
        if uuids:
            for uid in uuids:
                try:
                    res = InventoryReservation.objects.get(reservation_uuid=uid, committed=False)
                except InventoryReservation.DoesNotExist:
                    continue
                prod = res.company_product
                prod.stock += res.qty
                prod.save(update_fields=["stock"])
                res.delete()
        else:
            # fallback: best-effort release matching product_reference & qty
            for vo in master_order.vendor_orders.all():
                for oi in vo.items.all():
                    needed = oi.qty
                    # find uncommitted reservations for the same product, oldest-first
                    q = InventoryReservation.objects.filter(company_product=oi.product_reference, committed=False).order_by("-reserved_at")
                    for res in q:
                        if needed <= 0:
                            break
                        if res.qty <= needed:
                            prod = res.company_product
                            prod.stock += res.qty
                            prod.save(update_fields=["stock"])
                            needed -= res.qty
                            res.delete()
                        else:
                            prod = res.company_product
                            prod.stock += needed
                            prod.save(update_fields=["stock"])
                            res.qty = res.qty - needed
                            res.save(update_fields=["qty"])
                            needed = 0
