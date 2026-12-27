import uuid
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse

from .models import CheckIn, GymIssue, User


class WorkspaceTests(TestCase):
    def setUp(self):
        self.member = User.objects.create_user("member@example.test")
        self.other = User.objects.create_user("other@example.test")
        self.admin = User.objects.create_superuser("admin@example.test")

    def test_issue_is_private_and_only_admin_can_change_status(self):
        self.client.force_login(self.member)
        url = reverse("issues")
        response = self.client.post(url, {
            "category": "recommendation", "subject": "Extend hours", "description": "Open earlier on Fridays.",
            "status": "closed",
        })
        self.assertRedirects(response, url)
        issue = GymIssue.objects.get(reporter=self.member)
        self.assertEqual(issue.status, GymIssue.Status.OPEN)
        status_url = reverse("issue-status", args=[issue.pk])
        self.assertEqual(self.client.post(status_url, {"status": "closed"}).status_code, 403)
        self.client.force_login(self.other)
        self.assertNotContains(self.client.get(url), "Extend hours")
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(url), "Extend hours")
        self.assertRedirects(self.client.post(status_url, {"status": "closed"}), url)
        issue.refresh_from_db()
        self.assertEqual(issue.status, GymIssue.Status.CLOSED)

    @patch("accounts.workspace.attendance.membership_data")
    def test_check_in_requires_admin_and_records_only_one_visit(self, membership_data):
        url = reverse("attendance")
        code = uuid.uuid4()
        payload = {"membership_code": str(code)}
        self.client.force_login(self.member)
        self.assertEqual(self.client.post(url, payload).status_code, 403)
        membership_data.assert_not_called()

        self.client.force_login(self.admin)
        membership_data.return_value = None
        self.assertEqual(self.client.post(url, payload).status_code, 400)
        self.assertFalse(CheckIn.objects.exists())
        membership_data.return_value = {"account_id": str(self.member.pk)}
        self.assertRedirects(self.client.post(url, payload), url)
        self.assertRedirects(self.client.post(url, payload), url)
        self.assertEqual(CheckIn.objects.filter(member=self.member).count(), 1)

        self.client.force_login(self.member)
        membership_data.return_value = {"qr_available": True}
        response = self.client.get(url)
        self.assertContains(response, "Download QR code")
        self.assertEqual(len(response.context["visits"]), 1)
        self.client.force_login(self.other)
        membership_data.return_value = None
        response = self.client.get(url)
        self.assertNotContains(response, "Download QR code")
        self.assertEqual(len(response.context["visits"]), 0)
