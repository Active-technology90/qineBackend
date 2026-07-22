# notifications/tests_notifications.py
"""
Phase 0 tests for the notifications app.

FCM is mocked everywhere (we patch notifications.fcm.send_to_tokens), so no
network calls are made — exactly like the Chapa tests mock the payment gateway.
"""
from datetime import timedelta
from unittest.mock import patch

from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from users.models import CustomUser
from notifications.fcm import FCMResult
from notifications.models import Device, Notification
from notifications import services
from notifications.registry import UnknownEvent


def _result(success=None, invalid=None, failed=None):
    r = FCMResult()
    r.success_tokens = list(success or [])
    r.invalid_tokens = list(invalid or [])
    r.failed_tokens = list(failed or [])
    return r


class DeviceRegistrationTests(APITestCase):
    def setUp(self):
        self.user = CustomUser.objects.create_user(
            email="u@qine.com", username="u", password="pw"
        )
        self.url = reverse("device-register")

    def test_requires_auth(self):
        resp = self.client.post(self.url, {"fcm_token": "t1", "platform": "android", "app": "customer"}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_register_creates_active_device(self):
        self.client.force_authenticate(self.user)
        resp = self.client.post(self.url, {"fcm_token": "t1", "platform": "android", "app": "customer"}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        d = Device.objects.get(fcm_token="t1")
        self.assertEqual(d.user, self.user)
        self.assertTrue(d.is_active)

    def test_reregister_is_idempotent_and_reclaims_token(self):
        self.client.force_authenticate(self.user)
        self.client.post(self.url, {"fcm_token": "t1", "platform": "android", "app": "customer"}, format="json")
        # Same token, different app -> updates, does not duplicate.
        self.client.post(self.url, {"fcm_token": "t1", "platform": "android", "app": "delivery"}, format="json")
        self.assertEqual(Device.objects.filter(fcm_token="t1").count(), 1)
        self.assertEqual(Device.objects.get(fcm_token="t1").app, "delivery")

    def test_unregister_deactivates(self):
        self.client.force_authenticate(self.user)
        self.client.post(self.url, {"fcm_token": "t1", "platform": "android", "app": "customer"}, format="json")
        resp = self.client.delete(self.url, {"fcm_token": "t1"}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Device.objects.get(fcm_token="t1").is_active)


class NotifyServiceTests(APITestCase):
    def setUp(self):
        self.user = CustomUser.objects.create_user(email="a@qine.com", username="a", password="pw")
        self.user2 = CustomUser.objects.create_user(email="b@qine.com", username="b", password="pw")

    def test_notify_creates_pending_row(self):
        n = services.notify("test.ping", self.user, context={"name": "Abebe"})
        self.assertEqual(n.delivery_status, "pending")
        self.assertEqual(n.target_app, "customer")
        self.assertIn("Abebe", n.body)

    def test_notify_amharic(self):
        n = services.notify("test.ping", self.user, context={"name": "አበበ"}, language="am")
        self.assertIn("አበበ", n.body)
        self.assertEqual(n.title, "የሙከራ ማሳወቂያ")

    def test_unknown_event_raises(self):
        with self.assertRaises(UnknownEvent):
            services.notify("does.not.exist", self.user, context={})

    def test_none_recipient_is_noop(self):
        self.assertIsNone(services.notify("test.ping", None, context={"name": "x"}))

    def test_dedup_key_prevents_duplicate(self):
        first = services.notify("test.ping", self.user, context={"name": "x"}, dedup_key="order-27-paid")
        second = services.notify("test.ping", self.user, context={"name": "x"}, dedup_key="order-27-paid")
        self.assertIsNotNone(first)
        self.assertIsNone(second)
        self.assertEqual(Notification.objects.filter(dedup_key="order-27-paid").count(), 1)

    def test_notify_many_fans_out_one_per_recipient(self):
        created = services.notify_many("test.ping", [self.user, self.user2, self.user], context={"name": "x"})
        # Duplicate recipient in the list is collapsed.
        self.assertEqual(len(created), 2)


class DrainTests(APITestCase):
    def setUp(self):
        self.user = CustomUser.objects.create_user(email="c@qine.com", username="c", password="pw")

    def _make_pending(self):
        return services.notify("test.ping", self.user, context={"name": "x"})

    @patch("notifications.fcm.send_to_tokens")
    def test_drain_sends_and_marks_sent(self, mock_send):
        Device.objects.create(user=self.user, fcm_token="tok", platform="android", app="customer")
        mock_send.return_value = _result(success=["tok"])
        n = self._make_pending()

        summary = services.drain_pending_notifications()

        mock_send.assert_called_once()
        n.refresh_from_db()
        self.assertEqual(n.delivery_status, "sent")
        self.assertIsNotNone(n.sent_at)
        self.assertEqual(summary["sent"], 1)

    @patch("notifications.fcm.send_to_tokens")
    def test_drain_without_device_marks_sent_no_call(self, mock_send):
        n = self._make_pending()  # no device registered
        summary = services.drain_pending_notifications()
        mock_send.assert_not_called()
        n.refresh_from_db()
        self.assertEqual(n.delivery_status, "sent")
        self.assertEqual(summary["no_device"], 1)

    @patch("notifications.fcm.send_to_tokens")
    def test_drain_deactivates_invalid_token(self, mock_send):
        d = Device.objects.create(user=self.user, fcm_token="dead", platform="ios", app="customer")
        mock_send.return_value = _result(invalid=["dead"])
        n = self._make_pending()

        services.drain_pending_notifications()

        d.refresh_from_db()
        self.assertFalse(d.is_active)
        n.refresh_from_db()
        # Only failure was a dead token -> treated as terminally delivered, not retried.
        self.assertEqual(n.delivery_status, "sent")

    @patch("notifications.fcm.send_to_tokens")
    def test_drain_transient_failure_retries_with_backoff(self, mock_send):
        Device.objects.create(user=self.user, fcm_token="tok", platform="android", app="customer")
        mock_send.return_value = _result(failed=["tok"])
        n = self._make_pending()

        before = timezone.now()
        services.drain_pending_notifications()

        n.refresh_from_db()
        self.assertEqual(n.delivery_status, "pending")
        self.assertEqual(n.attempts, 1)
        self.assertGreater(n.next_attempt_at, before)

    @patch("notifications.fcm.send_to_tokens")
    def test_drain_gives_up_after_max_attempts(self, mock_send):
        Device.objects.create(user=self.user, fcm_token="tok", platform="android", app="customer")
        mock_send.return_value = _result(failed=["tok"])
        n = self._make_pending()
        # Simulate prior attempts so this run is the last allowed one.
        Notification.objects.filter(pk=n.pk).update(
            attempts=services.MAX_ATTEMPTS - 1, next_attempt_at=timezone.now()
        )

        services.drain_pending_notifications()

        n.refresh_from_db()
        self.assertEqual(n.delivery_status, "failed")

    @patch("notifications.fcm.send_to_tokens")
    def test_drain_skips_not_yet_due(self, mock_send):
        n = self._make_pending()
        Notification.objects.filter(pk=n.pk).update(next_attempt_at=timezone.now() + timedelta(hours=1))
        summary = services.drain_pending_notifications()
        self.assertEqual(summary["processed"], 0)
        mock_send.assert_not_called()

    @patch("notifications.fcm.send_to_tokens")
    def test_drain_only_targets_matching_app(self, mock_send):
        # Notification targets the customer app; user only has a delivery device.
        Device.objects.create(user=self.user, fcm_token="deliv", platform="android", app="delivery")
        mock_send.return_value = _result(success=["deliv"])
        self._make_pending()

        summary = services.drain_pending_notifications()
        # No customer device -> no_device path, FCM never called.
        mock_send.assert_not_called()
        self.assertEqual(summary["no_device"], 1)


class NotificationCenterTests(APITestCase):
    def setUp(self):
        self.user = CustomUser.objects.create_user(email="d@qine.com", username="d", password="pw")
        self.other = CustomUser.objects.create_user(email="e@qine.com", username="e", password="pw")
        services.notify("test.ping", self.user, context={"name": "x"})
        services.notify("test.ping", self.user, context={"name": "y"})
        services.notify("test.ping", self.other, context={"name": "z"})

    def test_list_only_my_notifications(self):
        self.client.force_authenticate(self.user)
        resp = self.client.get(reverse("notification-list"))
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data["count"], 2)

    def test_unread_count(self):
        self.client.force_authenticate(self.user)
        resp = self.client.get(reverse("notification-unread-count"))
        self.assertEqual(resp.data["unread"], 2)

    def test_mark_all_read(self):
        self.client.force_authenticate(self.user)
        resp = self.client.post(reverse("notification-mark-read"), {}, format="json")
        self.assertEqual(resp.data["marked_read"], 2)
        self.assertEqual(
            Notification.objects.filter(recipient=self.user, read_at__isnull=True).count(), 0
        )


@override_settings(FCM_CONFIG={"INTERNAL_CRON_TOKEN": "test-secret"})
class InternalDrainEndpointTests(APITestCase):
    def setUp(self):
        self.url = reverse("notification-drain")

    def test_rejects_without_token(self):
        resp = self.client.post(self.url)
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

    @patch("notifications.fcm.send_to_tokens")
    def test_accepts_with_token(self, mock_send):
        resp = self.client.post(self.url, **{"HTTP_X_INTERNAL_TOKEN": "test-secret"})
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertIn("processed", resp.data)
