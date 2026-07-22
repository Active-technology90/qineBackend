# notifications/services.py
"""
The notification dispatch + delivery layer.

  notify()                     -> create a pending outbox row (does NOT send)
  notify_many()                -> fan-out helper, one row per recipient
  drain_pending_notifications()-> claim a batch and send via FCM (run by cron)

Domain code (orders/payments/delivery) only ever calls notify()/notify_many(),
and should wrap the call in transaction.on_commit so a notification is never
created for a transaction that later rolls back.
"""
import logging
from datetime import timedelta

from django.db import IntegrityError, connection, transaction
from django.db.models import Q
from django.utils import timezone

from . import fcm
from .models import Device, Notification
from .registry import render

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 5
DEFAULT_BATCH_SIZE = 100
# A row stuck in "sending" longer than this is treated as orphaned (the process
# that claimed it crashed) and re-claimed on the next drain.
STALE_SENDING_MINUTES = 10


def notify(event, recipient, context=None, language=None, dedup_key=None, target_app=None):
    """
    Create a single pending Notification (outbox row).

    Returns the Notification, or None if `recipient` is None or `dedup_key`
    was already used (idempotent no-op).
    """
    if recipient is None:
        return None

    context = context or {}
    language = language or "en"
    rendered_app, title, body, data = render(event, context, language=language)

    if dedup_key and Notification.objects.filter(dedup_key=dedup_key).exists():
        return None

    try:
        return Notification.objects.create(
            recipient=recipient,
            event=event,
            target_app=target_app or rendered_app,
            title=title,
            body=body,
            data=data,
            language=language,
            dedup_key=dedup_key,
        )
    except IntegrityError:
        # Lost a race on the unique dedup_key — another process already created it.
        return None


def notify_on_commit(event, recipient, **kwargs):
    """
    Schedule a notify() to run only after the current DB transaction commits.

    This is the call domain code (orders/payments/delivery) should use, so a
    notification is never created for a change that later rolls back. If there
    is no active transaction the callback runs immediately (Django behaviour).
    """
    transaction.on_commit(lambda: notify(event, recipient, **kwargs))


def notify_many_on_commit(event, recipients, **kwargs):
    """Transaction-safe fan-out: notify_many() after the transaction commits."""
    recipients = list(recipients)
    transaction.on_commit(lambda: notify_many(event, recipients, **kwargs))


def notify_many(event, recipients, dedup_key=None, **kwargs):
    """
    Fan-out: create one Notification per recipient.

    If dedup_key is given it is suffixed per-recipient so each recipient still
    gets exactly one notification while the whole fan-out stays idempotent.
    """
    created = []
    seen = set()
    for r in recipients:
        if r is None or r.pk in seen:
            continue
        seen.add(r.pk)
        dk = f"{dedup_key}:{r.pk}" if dedup_key else None
        n = notify(event, r, dedup_key=dk, **kwargs)
        if n:
            created.append(n)
    return created


def _claim_batch(batch_size, now):
    """
    Atomically claim a batch of due notifications and mark them 'sending'.

    On PostgreSQL this uses SELECT ... FOR UPDATE SKIP LOCKED so overlapping
    cron runs never grab the same rows. On backends without that support
    (e.g. SQLite in dev/tests) it degrades to a plain claim, which is safe
    because those backends serialize writes anyway.
    """
    stale_cutoff = now - timedelta(minutes=STALE_SENDING_MINUTES)
    due = (
        Q(delivery_status="pending", next_attempt_at__lte=now)
        | Q(delivery_status="sending", updated_at__lt=stale_cutoff)
    )

    with transaction.atomic():
        qs = Notification.objects.filter(due).order_by("created_at")
        if connection.features.has_select_for_update:
            lock = {}
            if connection.features.has_select_for_update_skip_locked:
                lock["skip_locked"] = True
            qs = qs.select_for_update(**lock)
        rows = list(qs[:batch_size])
        ids = [r.pk for r in rows]
        if ids:
            # Explicit updated_at so the stale-reclaim window is measured from
            # claim time (QuerySet.update bypasses auto_now).
            Notification.objects.filter(pk__in=ids).update(
                delivery_status="sending", updated_at=now
            )
    return rows


def drain_pending_notifications(batch_size=DEFAULT_BATCH_SIZE, now=None):
    """
    Claim a batch of pending notifications and send them via FCM.

    Returns a summary dict. Network sends happen OUTSIDE the claim transaction
    so we never hold row locks across slow HTTP calls.
    """
    now = now or timezone.now()
    summary = {"processed": 0, "sent": 0, "failed": 0, "no_device": 0}

    rows = _claim_batch(batch_size, now)

    for n in rows:
        summary["processed"] += 1
        tokens = list(
            Device.objects.filter(
                user_id=n.recipient_id, app=n.target_app, is_active=True
            ).values_list("fcm_token", flat=True)
        )

        n.attempts += 1

        if not tokens:
            # No registered device yet — the notification still lives in the
            # in-app center, so we don't keep retrying forever.
            n.delivery_status = "sent"
            n.sent_at = now
            n.save(update_fields=["delivery_status", "sent_at", "attempts", "updated_at"])
            summary["no_device"] += 1
            continue

        result = fcm.send_to_tokens(tokens, n.title, n.body, n.data)

        if result.invalid_tokens:
            Device.objects.filter(fcm_token__in=result.invalid_tokens).update(is_active=False)

        if result.any_success or (result.invalid_tokens and not result.failed_tokens):
            # Delivered to at least one device, or the only failures were dead tokens.
            n.delivery_status = "sent"
            n.sent_at = now
            summary["sent"] += 1
            n.save(update_fields=["delivery_status", "sent_at", "attempts", "updated_at"])
        elif n.attempts >= MAX_ATTEMPTS:
            n.delivery_status = "failed"
            summary["failed"] += 1
            n.save(update_fields=["delivery_status", "attempts", "updated_at"])
        else:
            # Transient failure — exponential backoff, try again on a later drain.
            n.delivery_status = "pending"
            n.next_attempt_at = now + timedelta(minutes=2 ** n.attempts)
            n.save(update_fields=["delivery_status", "attempts", "next_attempt_at", "updated_at"])

    return summary
