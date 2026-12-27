import uuid
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse

from .models import CheckIn, GymIssue, IssueStatusChange, User


class WorkspaceTests(TestCase):
    def setUp(self):
        self.member = User.objects.create_user("member@example.test")
        self.other = User.objects.create_user("other@example.test")
        self.admin = User.objects.create_superuser("admin@example.test", "test-password")

    def test_issue_is_private_and_only_admin_can_change_status(self):
        self.client.force_login(self.member)
        url = reverse("issues")
        response = self.client.post(url, {
            "category": "recommendation", "subject": "Extend hours", "description": "Open earlier on Fridays.",
            "status": "resolved",
        })
        self.assertRedirects(response, url)
        issue = GymIssue.objects.get(reporter=self.member)
        self.assertEqual(issue.status, GymIssue.Status.OPEN)
        status_url = reverse("issue-status", args=[issue.pk])
        self.assertEqual(self.client.post(status_url, {"status": "resolved"}).status_code, 403)
        self.client.force_login(self.other)
        self.assertNotContains(self.client.get(url), "Extend hours")
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(url), "Extend hours")
        self.assertRedirects(self.client.post(status_url, {"status": "resolved"}), url)
        issue.refresh_from_db()
        self.assertEqual(issue.status, GymIssue.Status.RESOLVED)
        change = IssueStatusChange.objects.get(issue=issue)
        self.assertEqual(change.from_status, GymIssue.Status.OPEN)
        self.assertEqual(change.to_status, GymIssue.Status.RESOLVED)
        self.assertEqual(change.changed_by, self.admin)

    def test_equipment_report_requires_equipment_and_tracks_status_history(self):
        self.client.force_login(self.member)
        url = reverse("issues")
        payload = {
            "category": "equipment",
            "subject": "Loose cable",
            "description": "The cable is frayed near the handle.",
        }
        self.assertEqual(self.client.post(url, payload).status_code, 400)
        self.assertFalse(GymIssue.objects.exists())

        payload["equipment_name"] = "Cable machine"
        self.assertRedirects(self.client.post(url, payload), url)
        issue = GymIssue.objects.get(reporter=self.member)
        self.assertEqual(issue.equipment_name, "Cable machine")

        self.client.force_login(self.admin)
        status_url = reverse("issue-status", args=[issue.pk])
        self.assertRedirects(self.client.post(status_url, {"status": "under_maintenance"}), url)
        self.assertRedirects(self.client.post(status_url, {"status": "repaired"}), url)
        self.assertEqual(IssueStatusChange.objects.filter(issue=issue).count(), 2)
        latest_change = IssueStatusChange.objects.filter(issue=issue).first()
        self.assertEqual(latest_change.to_status, GymIssue.Status.REPAIRED)
        self.assertEqual(latest_change.changed_by, self.admin)
        self.assertIsNotNone(latest_change.changed_at)

        self.client.force_login(self.member)
        response = self.client.get(url)
        self.assertContains(response, "Cable machine")
        self.assertContains(response, "Repaired")
        self.assertContains(response, "Under maintenance to Repaired")

    def test_website_report_requires_page_or_reproduction_steps(self):
        self.client.force_login(self.member)
        url = reverse("issues")
        payload = {
            "category": "website",
            "subject": "Membership page",
            "description": "The page does not load.",
        }
        response = self.client.post(url, payload)
        self.assertEqual(response.status_code, 400)
        self.assertFalse(GymIssue.objects.exists())

        payload["affected_page"] = "/membership/ then select Apply"
        self.assertRedirects(self.client.post(url, payload), url)
        issue = GymIssue.objects.get(reporter=self.member)
        self.assertEqual(issue.affected_page, payload["affected_page"])

    def test_admin_issue_queue_can_filter_by_type_and_status(self):
        equipment_issue = GymIssue.objects.create(
            reporter=self.member,
            category=GymIssue.Category.EQUIPMENT,
            subject="Treadmill",
            equipment_name="Treadmill 2",
            description="The belt slips.",
            status=GymIssue.Status.UNDER_MAINTENANCE,
        )
        GymIssue.objects.create(
            reporter=self.other,
            category=GymIssue.Category.WEBSITE,
            subject="Broken link",
            description="The membership page link is broken.",
        )
        self.client.force_login(self.admin)
        response = self.client.get(reverse("issues"), {"category": "equipment", "status": "under_maintenance"})
        self.assertContains(response, equipment_issue.subject)
        self.assertContains(response, self.member.email)
        self.assertNotContains(response, "Broken link")
        self.assertContains(response, "Under maintenance")

    def test_equipment_status_cannot_be_updated_to_report_status(self):
        issue = GymIssue.objects.create(
            reporter=self.member,
            category=GymIssue.Category.EQUIPMENT,
            subject="Bike",
            equipment_name="Bike 1",
            description="Pedal is loose.",
        )
        self.client.force_login(self.admin)
        response = self.client.post(reverse("issue-status", args=[issue.pk]), {"status": "resolved"})
        self.assertRedirects(response, reverse("issues"))
        issue.refresh_from_db()
        self.assertEqual(issue.status, GymIssue.Status.OPEN)
        self.assertFalse(IssueStatusChange.objects.filter(issue=issue).exists())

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
