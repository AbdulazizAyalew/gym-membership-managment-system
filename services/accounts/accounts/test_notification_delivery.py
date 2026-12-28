import uuid
from datetime import timedelta
from unittest.mock import patch

from django.core import mail
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from .models import Notification, User
from .notification_email import send_pending
from .notification_events import collect_events, record_event


class NotificationDeliveryTests(TestCase):
    def setUp(self):
        self.member = User.objects.create_user("member@example.test")
        self.admin = User.objects.create_user("admin@example.test", role="admin")
        self.other = User.objects.create_user("other@example.test")
        self.event = {
            "id": str(uuid.uuid4()), "kind": "application_approve",
            "account_id": str(self.member.pk), "full_name": "Amina Ali", "plan": "monthly",
            "application_id": str(uuid.uuid4()), "created_at": timezone.now().isoformat(),
        }

    def test_all_active_admins_receive_submissions_and_approvals(self):
        second = User.objects.create_user("second@example.test", role="admin")
        disabled = User.objects.create_user("disabled@example.test", role="admin", is_active=False)
        submission = dict(self.event, kind="application_submitted", id=self.event["application_id"])
        record_event("registration", submission)
        record_event("approval", self.event)
        self.assertEqual(send_pending(), 5)
        self.assertFalse(disabled.notifications.exists())
        self.assertEqual(self.member.notifications.count(), 1)
        self.assertEqual(self.other.notifications.count(), 0)
        for admin in (self.admin, second):
            self.assertEqual(admin.notifications.count(), 2)
            self.assertEqual(admin.notifications.get(kind="application_submitted").title,
                             "Amina Ali applied for a monthly subscription")
            self.assertEqual(admin.notifications.get(kind="application_approve").title, "Application approved")
            for notice in admin.notifications.all():
                self.assertIn("Amina Ali", notice.message)
                self.assertIn("Monthly plan", notice.message)
                self.assertIn(self.event["application_id"], notice.message)
            emails = [email for email in mail.outbox if email.to == [admin.email]]
            self.assertCountEqual(
                [m.subject for m in emails], admin.notifications.values_list("title", flat=True),
            )
            for email in emails:
                self.assertIn("Manage members:", email.body)
                self.assertIn("/approval/", email.body)
                self.assertIn(self.event["application_id"], email.body)

    def test_invalid_decision_does_not_commit_partial_delivery(self):
        with self.assertRaises(ValueError):
            record_event("approval", dict(self.event, application_id="invalid"))
        self.assertFalse(Notification.objects.exists())
        record_event("approval", self.event)
        self.assertCountEqual(
            Notification.objects.values_list("recipient_id", flat=True), [self.member.pk, self.admin.pk],
        )

    @patch("accounts.notification_events.feed")
    def test_lost_ack_does_not_resend_or_reset_read_state(self, feed):
        batch = {"events": [self.event]}
        feed.side_effect = [batch, TimeoutError(), batch, {"ok": True}]
        with self.assertRaises(TimeoutError):
            collect_events("approval")
        self.assertEqual(send_pending(), 2)
        self.member.notifications.update(read_at=timezone.now())
        self.admin.notifications.update(read_at=timezone.now())
        collect_events("approval")
        self.assertEqual(send_pending(), 0)
        self.assertEqual(len(mail.outbox), 2)
        self.assertIsNotNone(self.member.notifications.get().read_at)
        self.assertIsNotNone(self.admin.notifications.get().read_at)
        feed.assert_called_with("approval", "ack", id=[self.event["id"]])

    def test_rejection_and_all_membership_changes(self):
        for kind, word in [
            ("application_reject", "rejected"), ("membership_initial", "activated"),
            ("membership_renewal", "renewed"), ("membership_suspend", "suspended"),
            ("membership_exit", "ended"), ("membership_expired", "expired"),
            ("reminder_7", "7 days"), ("reminder_1", "1 day"),
        ]:
            event = dict(self.event, id=str(uuid.uuid4()), kind=kind, expires_on="2027-01-01")
            record_event("approval", event)
            self.assertIn(word, self.member.notifications.get(kind=kind).title)
        self.assertEqual(self.admin.notifications.get().kind, "application_reject")
        with patch("accounts.notification_email.feed", return_value={"eligible": True}):
            self.assertEqual(send_pending(), 9)
        self.assertEqual(len([m for m in mail.outbox if m.to == [self.member.email]]), 8)
        admin_email, = [m for m in mail.outbox if m.to == [self.admin.email]]
        self.assertEqual(admin_email.subject, "Application rejected")
        self.assertIn(f"Application {self.event['application_id']} was rejected.", admin_email.body)
        self.assertIn("Manage members:", admin_email.body)

    def test_failed_email_is_independently_retryable(self):
        record_event("approval", self.event)

        def fail_admin_only(subject, message, sender, recipients):
            if recipients == [self.admin.email]:
                raise OSError()
            return mail.send_mail(subject, message, sender, recipients)

        with patch("accounts.notification_email.send_mail", side_effect=fail_admin_only):
            self.assertEqual(send_pending(), 1)
        failed = self.admin.notifications.get(email_status="failed")
        self.assertIsNone(failed.emailed_at)
        self.assertEqual(self.member.notifications.get().email_status, "sent")
        self.assertEqual(send_pending(), 0)
        with patch("accounts.management.commands.process_notifications.collect_events") as collect:
            call_command("process_notifications", "--email-only", "--retry-failed")
            collect.assert_not_called()
        self.assertEqual([m.to for m in mail.outbox], [[self.member.email], [self.admin.email]])
        failed.refresh_from_db()
        self.assertEqual(failed.email_attempts, 2)
        self.assertIsNotNone(failed.emailed_at)
        self.assertEqual(Notification.objects.count(), 2)
        self.assertEqual(send_pending(retry_failed=True), 0)

    @patch("accounts.notification_email.feed")
    def test_cancel_stale_reminder_after_smtp_failure(self, feed):
        record_event("approval", dict(self.event, kind="reminder_1", expires_on="2027-01-01"))
        feed.side_effect = [{"eligible": True}, {"eligible": False}]
        with patch("accounts.notification_email.send_mail", return_value=0):
            send_pending()
        send_pending(retry_failed=True)
        self.assertEqual(self.member.notifications.get().email_status, "cancelled")
        self.assertEqual(len(mail.outbox), 0)

    def test_crashed_worker_lease_and_role_change(self):
        record_event("registration", dict(self.event, id=self.event["application_id"], kind="application_submitted"))
        record_event("approval", self.event)
        self.member.notifications.update(email_status="sending", next_attempt_at=timezone.now() + timedelta(minutes=1))
        self.admin.role = "member"
        self.admin.save()
        self.assertEqual(send_pending(retry_failed=True), 0)
        self.assertEqual(self.admin.notifications.filter(email_status="cancelled").count(), 2)
        self.member.notifications.update(next_attempt_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(send_pending(), 1)
        self.assertEqual(mail.outbox[0].to, [self.member.email])

    def test_admin_issue_alert_does_not_send_email(self):
        notice = self.admin.notifications.create(
            recipient_role="admin", event_id=uuid.uuid4(), kind="issue_submitted",
            title="New report", message="Broken equipment", created_at=timezone.now(),
        )
        self.assertEqual(send_pending(), 0)
        notice.refresh_from_db()
        self.assertEqual(notice.email_status, "cancelled")
