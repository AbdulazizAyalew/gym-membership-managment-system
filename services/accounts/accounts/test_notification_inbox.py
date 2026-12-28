import uuid
from unittest.mock import patch

from django.db import DatabaseError
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from .models import User


class InboxTests(TestCase):
    def setUp(self):
        self.member = User.objects.create_user("member@example.test")
        self.other = User.objects.create_user("other@example.test")
        self.admin = User.objects.create_user("admin@example.test", role="admin")
        self.url = reverse("notifications")
        self.all_url = reverse("notifications-read-all")

    def notice(self, user, title, kind=None):
        return user.notifications.create(
            recipient_role=user.role, event_id=uuid.uuid4(),
            kind=kind or ("application_submitted" if user.role == "admin" else "application_approve"),
            title=title, message="Your application was approved.", created_at=timezone.now(),
        )

    def test_authentication_post_and_csrf(self):
        self.assertEqual(self.client.get(self.url).status_code, 302)
        self.assertEqual(self.client.post(self.all_url).status_code, 302)
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.member)
        notice = self.notice(self.member, "Private title")
        for url in [self.all_url, reverse("notification-read", args=[notice.pk])]:
            self.assertEqual(client.get(url).status_code, 405)
            self.assertEqual(client.post(url).status_code, 403)

    def test_private_inbox_newest_first_and_idempotent_writes(self):
        first = self.notice(self.member, "First decision")
        last = self.notice(self.member, "Second decision")
        other = self.notice(self.other, "Other private message")
        self.client.force_login(self.member)
        response = self.client.get(self.url)
        self.assertContains(response, "2 unread")
        self.assertContains(response, "<time datetime=")
        self.assertNotContains(response, "Mark as read")
        self.assertNotContains(response, "Mark all as read")
        self.assertContains(response, 'aria-label="2 unread"')
        self.assertIn("no-store", response["Cache-Control"])
        self.assertNotContains(response, other.title)
        self.assertEqual(list(response.context["page"]), [last, first])
        self.assertEqual(self.client.post(reverse("notification-read", args=[other.pk])).status_code, 404)
        url = reverse("notification-read", args=[last.pk])
        detail = reverse("notification-detail", args=[last.pk])
        self.assertEqual(self.client.post(reverse("notification-detail", args=[other.pk])).status_code, 404)
        opened = self.client.post(detail, follow=True)
        self.assertContains(opened, last.message)
        self.assertContains(opened, "View membership")
        self.assertContains(opened, 'aria-label="1 unread"')
        last.refresh_from_db()
        self.assertIsNotNone(last.read_at)
        self.assertContains(self.client.get(self.url), "1 unread")
        self.client.post(url)
        self.client.post(self.all_url)
        self.client.post(self.all_url)
        self.assertEqual(self.member.notifications.get(pk=last.pk).read_at, last.read_at)
        self.assertNotContains(self.client.get(self.url), "Mark all as read")
        other.refresh_from_db()
        self.assertIsNone(other.read_at)

    def test_admin_inbox_and_role_change(self):
        member = self.notice(self.member, "Private member alert")
        admin = self.notice(self.admin, "Review submission")
        self.client.force_login(self.admin)
        response = self.client.get(self.url)
        self.assertContains(response, "Admin inbox")
        self.assertContains(response, admin.title)
        self.assertContains(response, reverse("notification-detail", args=[admin.pk]))
        self.assertNotContains(response, "Mark as read")
        self.assertNotContains(response, "Mark all as read")
        self.assertNotContains(response, member.title)
        self.assertEqual(self.client.post(reverse("notification-read", args=[member.pk])).status_code, 404)
        self.admin.role = "member"
        self.admin.save()
        self.assertNotContains(self.client.get(self.url), admin.title)
        self.client.post(self.all_url)
        admin.refresh_from_db()
        self.assertIsNone(admin.read_at)

    def test_opening_admin_notification_marks_only_that_notice_read(self):
        notice = self.notice(self.admin, "Review submission")
        other = self.notice(self.admin, "Second submission")
        hidden = self.notice(self.admin, "Member-only update", kind="membership_initial")
        private = self.notice(self.other, "Private notice")
        self.client.force_login(self.admin)
        url = reverse("notification-detail", args=[notice.pk])
        inbox_page = self.client.get(self.url)
        self.assertContains(inbox_page, 'aria-label="2 unread"')
        self.assertNotContains(inbox_page, hidden.title)
        self.assertEqual(self.client.post(reverse("notification-detail", args=[hidden.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("notification-detail", args=[private.pk])).status_code, 404)
        self.client.get(url)
        notice.refresh_from_db()
        self.assertIsNone(notice.read_at)
        response = self.client.post(url, follow=True)
        self.assertContains(response, notice.message)
        self.assertContains(response, "Manage members")
        self.assertContains(response, 'aria-label="1 unread"')
        self.assertEqual(self.client.get(reverse("session-user")).json()["notification_unread_count"], 1)
        notice.refresh_from_db()
        other.refresh_from_db()
        self.assertIsNotNone(notice.read_at)
        self.assertIsNone(other.read_at)

    def test_admin_decisions_count_toward_unread_and_stay_private(self):
        second = User.objects.create_user("second@example.test", role="admin")
        approved = self.notice(self.admin, "Application approved", "application_approve")
        rejected = self.notice(self.admin, "Application rejected", "application_reject")
        private = self.notice(second, "Another decision", "application_reject")
        self.client.force_login(self.admin)
        page = self.client.get(self.url)
        self.assertContains(page, approved.title)
        self.assertContains(page, rejected.title)
        self.assertNotContains(page, private.title)
        self.assertContains(page, 'aria-label="2 unread"')
        self.assertEqual(self.client.post(reverse("notification-detail", args=[private.pk])).status_code, 404)
        detail = self.client.post(reverse("notification-detail", args=[rejected.pk]), follow=True)
        self.assertContains(detail, "Manage members")
        self.assertEqual(self.client.get(reverse("session-user")).json()["notification_unread_count"], 1)
        self.client.post(self.all_url)
        self.assertFalse(self.admin.notifications.filter(read_at=None).exists())
        private.refresh_from_db()
        self.assertIsNone(private.read_at)

    def test_empty_and_unavailable_are_distinct(self):
        self.client.force_login(self.member)
        self.assertContains(self.client.get(self.url), "No notifications yet")
        with patch("accounts.workspace.notifications.inbox", side_effect=DatabaseError), self.assertLogs(
            "accounts.workspace.notifications", level="ERROR"
        ):
            response = self.client.get(self.url)
            self.assertContains(response, "temporarily unavailable", status_code=503)
            self.assertNotContains(response, "No notifications yet", status_code=503)


    def test_issue_submission_creates_admin_inbox_notification(self):
        self.client.force_login(self.member)
        self.assertRedirects(self.client.post(reverse("issues"), {
            "category": "recommendation", "subject": "Extend gym hours",
            "description": "Please open earlier on Saturdays.",
        }), reverse("issues"))
        self.assertFalse(self.member.notifications.exists())
        notice = self.admin.notifications.get(kind="issue_submitted")
        self.assertIsNone(notice.next_attempt_at)
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(self.url), "New report: Extend gym hours")
        self.assertContains(self.client.get(self.url), 'aria-label="1 unread"')
        response = self.client.post(reverse("notification-detail", args=[notice.pk]), follow=True)
        self.assertContains(response, "Please open earlier on Saturdays.")
        self.assertContains(response, "Open issues")
