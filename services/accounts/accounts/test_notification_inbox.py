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

    def notice(self, user, title):
        return user.notifications.create(
            recipient_role=user.role, event_id=uuid.uuid4(), kind="application_approve",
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
        self.assertContains(response, last.message)
        self.assertIn("no-store", response["Cache-Control"])
        self.assertNotContains(response, other.title)
        self.assertEqual(list(response.context["page"]), [last, first])
        self.assertEqual(self.client.post(reverse("notification-read", args=[other.pk])).status_code, 404)
        url = reverse("notification-read", args=[last.pk])
        self.assertRedirects(self.client.post(url), self.url)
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
        self.assertContains(response, '/approval/">Manage members</a>')
        self.assertNotContains(response, member.title)
        self.assertEqual(self.client.post(reverse("notification-read", args=[member.pk])).status_code, 404)
        self.admin.role = "member"
        self.admin.save()
        self.assertNotContains(self.client.get(self.url), admin.title)
        self.client.post(self.all_url)
        admin.refresh_from_db()
        self.assertIsNone(admin.read_at)

    def test_empty_and_unavailable_are_distinct(self):
        self.client.force_login(self.member)
        self.assertContains(self.client.get(self.url), "No notifications yet")
        with patch("accounts.workspace.notifications.inbox", side_effect=DatabaseError), self.assertLogs(
            "accounts.workspace.notifications", level="ERROR"
        ):
            response = self.client.get(self.url)
            self.assertContains(response, "temporarily unavailable", status_code=503)
            self.assertNotContains(response, "No notifications yet", status_code=503)
