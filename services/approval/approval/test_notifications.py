import os
import uuid
from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone

from . import services
from .models import NotificationEvent


@patch.dict(os.environ, NOTIFICATIONS_SERVICE_KEY="test-key")
class ApprovalFeedTests(TestCase):
    url = "/approval/internal/v1/notifications/"

    def setUp(self):
        self.membership = services.review({
            "id": uuid.uuid4(), "account_id": uuid.uuid4(), "full_name": "Demo", "plan": "monthly",
        }, uuid.uuid4(), "approve")

    def post(self, action="poll", **data):
        return self.client.post(self.url, {"action": action, **data}, HTTP_X_SERVICE_KEY="test-key").json()

    def test_private_replay_and_ack(self):
        self.assertEqual(self.client.post(self.url, {"action": "poll"}).status_code, 403)
        event, = self.post()["events"]
        self.assertEqual(event["id"], str(NotificationEvent.objects.get().pk))
        self.assertEqual(event["kind"], "application_approve")
        self.assertEqual(event["account_id"], str(self.membership.account_id))
        self.assertEqual(self.post()["events"], [event])
        self.post("ack", id=event["id"])
        self.post("ack", id=event["id"])
        self.assertEqual(self.post()["events"], [])

    def test_reminders_follow_renewal_and_ignore_stale_dates(self):
        self.post("ack", id=NotificationEvent.objects.get().pk)
        member = self.membership
        member.status = "active"
        today = timezone.localdate()
        member.expires_on = today + timedelta(days=8)
        member.save()
        self.assertEqual(self.post()["events"], [])
        member.expires_on -= timedelta(days=1)
        member.save()
        first, = self.post()["events"]
        self.assertEqual(first["kind"], "reminder_7")
        self.assertEqual(self.post()["events"], [first])
        self.post("ack", id=first["id"])
        self.assertEqual(self.post()["events"], [])
        services.apply_payment(member.pk, {
            "id": uuid.uuid4(), "verified": True, "purpose": "renewal", "plan": member.plan,
            "account_id": str(member.account_id), "application_id": str(member.application_id),
        }, "renewal")
        member.refresh_from_db()
        self.assertFalse(self.post("eligible", id=first["id"])["eligible"])
        renewal, = self.post()["events"]
        self.assertEqual(renewal["kind"], "membership_renewal")
        self.post("ack", id=renewal["id"])
        with patch("approval.notifications.timezone.localdate", return_value=member.expires_on - timedelta(days=7)):
            second, = self.post()["events"]
            self.assertNotEqual(second["id"], first["id"])
            self.assertEqual(second["expires_on"], member.expires_on.isoformat())
        with patch("approval.notifications.timezone.localdate", return_value=member.expires_on - timedelta(days=1)):
            last, = self.post()["events"]
            self.assertEqual(last["kind"], "reminder_1")
        with patch("approval.notifications.timezone.localdate", return_value=member.expires_on):
            expired, = self.post()["events"]
            self.assertEqual(expired["kind"], "membership_expired")
            self.post("ack", id=expired["id"])
            self.assertEqual(self.post()["events"], [])

    def test_suspension_invalidates_pending_reminder(self):
        member = self.membership
        member.status = "active"
        member.expires_on = timezone.localdate() + timedelta(days=1)
        member.save()
        self.assertIn("reminder_1", [e["kind"] for e in self.post()["events"]])
        services.change_status(member.pk, "suspend")
        self.assertEqual([e["kind"] for e in self.post()["events"]], ["application_approve", "membership_suspend"])
