from django.core.management.base import BaseCommand
from django.utils import timezone
from subscriptions.models import CompanySubscription, SubscriptionPlan
import logging

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Deactivate expired subscriptions and provision the free tier."

    def handle(self, *args, **options):
        now = timezone.now()

        expired = CompanySubscription.objects.filter(
            is_active=True,
            end_date__isnull=False,
            end_date__lt=now,
        )
        count = expired.count()

        if count == 0:
            self.stdout.write(self.style.SUCCESS("No expired subscriptions found."))
            return

        free_plan = SubscriptionPlan.objects.filter(price=0, is_active=True).first()

        for sub in expired:
            sub.is_active = False
            sub.save(update_fields=["is_active"])

            # Provision free tier if one exists and the company has no other active sub
            if free_plan and not sub.company.subscriptions.filter(is_active=True).exists():
                CompanySubscription.objects.create(
                    company=sub.company,
                    plan=free_plan,
                    is_active=True,
                    start_date=now,
                )
                logger.info(
                    "Expired: %s (%s). Provisioned free tier.",
                    sub.company.name,
                    sub.plan.name,
                )
            else:
                logger.info(
                    "Expired: %s (%s). No free plan available.",
                    sub.company.name,
                    sub.plan.name,
                )

        self.stdout.write(
            self.style.SUCCESS(f"Processed {count} expired subscription(s).")
        )
