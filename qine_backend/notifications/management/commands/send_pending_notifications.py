# notifications/management/commands/send_pending_notifications.py
"""
Drain the notification outbox and send pending notifications via FCM.

This is the command cPanel cron runs (every minute):

    */1 * * * * /home/USER/virtualenv/<app>/<pyver>/bin/python \
        /home/USER/<app>/manage.py send_pending_notifications \
        >> /home/USER/notif_cron.log 2>&1
"""
from django.core.management.base import BaseCommand

from notifications.services import DEFAULT_BATCH_SIZE, drain_pending_notifications


class Command(BaseCommand):
    help = "Send pending (outbox) notifications via FCM. Intended to be run by cron."

    def add_arguments(self, parser):
        parser.add_argument(
            "--batch-size", type=int, default=DEFAULT_BATCH_SIZE,
            help="Max notifications to process in this run.",
        )

    def handle(self, *args, **options):
        summary = drain_pending_notifications(batch_size=options["batch_size"])
        self.stdout.write(self.style.SUCCESS(f"Notification drain: {summary}"))
