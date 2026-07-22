# inventory/tasks.py
import logging
from celery import shared_task
from django.utils import timezone
from django.db import transaction
from django.db.models import F

from inventory.models import InventoryReservation
from catalog.models import CompanyProduct

logger = logging.getLogger(__name__)

@shared_task(bind=True, acks_late=True, default_retry_delay=60, max_retries=3)
def expire_reservations_task(self, batch_size: int = 200):
    """
    Expire uncommitted reservations that have passed expires_at, and restore stock.
    - Processes 'batch_size' reservations at a time.
    - Idempotent: if reservation is already committed it is skipped.
    """
    now = timezone.now()
    total_released = 0

    try:
        while True:
            # Grab a small batch of expired, uncommitted reservations
            expired_qs = InventoryReservation.objects.filter(expires_at__lt=now, committed=False).order_by("expires_at")[:batch_size]
            expired_ids = list(expired_qs.values_list("pk", flat=True))
            if not expired_ids:
                break

            for res_id in expired_ids:
                try:
                    with transaction.atomic():
                        # Lock the reservation row to avoid races with webhook committing it
                        res = InventoryReservation.objects.select_for_update().get(pk=res_id)

                        # If another process already committed it, skip
                        if res.committed:
                            continue

                        # Lock & update product stock atomically
                        CompanyProduct.objects.select_for_update().filter(pk=res.company_product_id).update(stock=F("stock") + res.qty)

                        # Decide whether to keep reservation as a record or delete it.
                        # Prefer marking released if model has 'released_at' or 'released' fields; otherwise delete.
                        now_local = timezone.now()
                        if hasattr(res, "released_at") or hasattr(res, "released"):
                            # set attributes if they exist
                            if hasattr(res, "released"):
                                setattr(res, "released", True)
                            if hasattr(res, "released_at"):
                                setattr(res, "released_at", now_local)
                            res.save(update_fields=[f for f in ("released", "released_at") if hasattr(res, f)])
                        else:
                            # No released-tracking fields: delete to free DB space
                            res.delete()

                        total_released += 1

                except InventoryReservation.DoesNotExist:
                    # already processed by another worker
                    continue

            # loop to next batch
        logger.info("expire_reservations_task completed: released=%d", total_released)
        return {"released": total_released}

    except Exception as exc:
        logger.exception("expire_reservations_task failed")
        # Retry with backoff
        raise self.retry(exc=exc)
