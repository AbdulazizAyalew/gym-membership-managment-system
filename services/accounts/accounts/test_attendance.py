import uuid
from datetime import timedelta
from importlib import import_module
from unittest.mock import patch

from django.apps import apps
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse_lazy
from django.utils import timezone

from .approval_client import ApprovalUnavailable
from .models import CheckIn, User


@patch("accounts.workspace.attendance.membership_data")
class AttendanceTests(TestCase):
    url = reverse_lazy("attendance")

    @classmethod
    def setUpTestData(cls):
        cls.member = User.objects.create_user("member@example.test", first_name="Demo", last_name="Member")
        cls.other = User.objects.create_user("other@example.test")
        cls.admin = User.objects.create_user("admin@example.test", role=User.Role.ADMIN)

    def scan(self, membership_data, member):
        membership_data.return_value = {"account_id": str(member.pk)}
        self.client.force_login(self.admin)
        return self.client.post(self.url, {"membership_code": str(uuid.uuid4())}, follow=True)

    def test_repeat_scan_reports_open_visit_however_old(self, membership_data):
        self.assertContains(self.scan(membership_data, self.member), "Demo Member is checked in.")
        CheckIn.objects.update(checked_in_at=timezone.now() - timedelta(hours=3))
        response = self.scan(membership_data, self.member)
        self.assertContains(response, "Demo Member is already checked in since")
        self.assertEqual(CheckIn.objects.count(), 1)

    def test_rejected_or_unverified_code_records_nothing(self, membership_data):
        self.client.force_login(self.admin)
        payload = {"membership_code": str(uuid.uuid4())}
        membership_data.return_value = None
        self.assertContains(self.client.post(self.url, payload), "active, unexpired membership", status_code=400)
        membership_data.side_effect = ApprovalUnavailable
        self.assertContains(self.client.post(self.url, payload), "verification is unavailable", status_code=503)
        self.assertFalse(CheckIn.objects.exists())

    def test_database_rejects_a_second_open_visit(self, membership_data):
        CheckIn.objects.create(member=self.member)
        with self.assertRaises(IntegrityError), transaction.atomic():
            CheckIn.objects.create(member=self.member)

    def test_migration_closes_visits_recorded_before_checkout(self, membership_data):
        visit = CheckIn.objects.create(member=self.member)
        import_module("accounts.migrations.0004_checkin_checkout").close_existing_visits(apps, None)
        visit.refresh_from_db()
        self.assertEqual(visit.checked_out_at, visit.checked_in_at)
