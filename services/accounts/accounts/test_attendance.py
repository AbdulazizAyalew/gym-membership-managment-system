import uuid
from datetime import timedelta
from importlib import import_module
from unittest.mock import patch

from django.apps import apps
from django.db import IntegrityError, transaction
from django.test import Client, TestCase
from django.urls import reverse, reverse_lazy
from django.utils import timezone

from .approval_client import ApprovalUnavailable
from .models import CheckIn, User


@patch("accounts.workspace.attendance.membership_data")
class AttendanceTests(TestCase):
    url = reverse_lazy("attendance")
    occupancy_url = reverse_lazy("attendance-occupancy")

    def checkout_url(self, visit):
        return reverse("attendance-checkout", args=[visit.pk])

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
        self.assertEqual(response.context["occupancy"], 1)

    def test_member_can_return_after_checkout(self, membership_data):
        self.scan(membership_data, self.member)
        self.client.force_login(self.member)
        self.client.post(self.checkout_url(CheckIn.objects.get(member=self.member)))
        self.scan(membership_data, self.member)
        self.assertEqual(CheckIn.objects.filter(member=self.member).count(), 2)
        self.assertEqual(CheckIn.objects.filter(checked_out_at=None).count(), 1)

    def test_rejected_or_unverified_code_records_nothing(self, membership_data):
        self.client.force_login(self.admin)
        payload = {"membership_code": str(uuid.uuid4())}
        membership_data.return_value = None
        self.assertContains(self.client.post(self.url, payload), "active, unexpired membership", status_code=400)
        membership_data.side_effect = ApprovalUnavailable
        self.assertContains(self.client.post(self.url, payload), "verification is unavailable", status_code=503)
        self.assertFalse(CheckIn.objects.exists())

    def test_checkout_closes_only_own_visit_and_keeps_first_time(self, membership_data):
        # Approval being down must not stop a member from leaving.
        membership_data.side_effect = ApprovalUnavailable
        mine = CheckIn.objects.create(member=self.member)
        theirs = CheckIn.objects.create(member=self.other)
        self.client.force_login(self.member)
        checkout = self.checkout_url(mine)
        page = self.client.get(self.url)
        self.assertContains(page, '<span class="badge active">Checked in</span>', html=True)
        self.assertContains(page, checkout)

        page = self.client.post(checkout, follow=True)
        self.assertContains(page, "checked out")
        self.assertNotContains(page, checkout)
        self.assertNotContains(page, '<span class="badge active">Checked in</span>', html=True)
        mine.refresh_from_db()
        theirs.refresh_from_db()
        self.assertIsNotNone(mine.checked_out_at)
        self.assertIsNone(theirs.checked_out_at)

        first_time = mine.checked_out_at
        newer = CheckIn.objects.create(member=self.member)
        self.assertRedirects(self.client.post(self.checkout_url(theirs)), self.url)
        self.assertContains(self.client.post(checkout, follow=True), "no longer available for checkout")
        mine.refresh_from_db()
        self.assertEqual(mine.checked_out_at, first_time)
        newer.refresh_from_db()
        theirs.refresh_from_db()
        self.assertIsNone(newer.checked_out_at)
        self.assertIsNone(theirs.checked_out_at)

    def test_checkout_access(self, membership_data):
        checkout = self.checkout_url(CheckIn.objects.create(member=self.member))
        self.assertEqual(self.client.post(checkout).status_code, 302)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.post(checkout).status_code, 403)
        self.client.force_login(self.member)
        self.assertEqual(self.client.get(checkout).status_code, 405)
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.member)
        self.assertEqual(strict.post(checkout).status_code, 403)

    def test_admin_can_check_out_a_member_after_a_repeat_scan(self, membership_data):
        self.assertNotContains(self.scan(membership_data, self.member), "has an open visit")
        visit = CheckIn.objects.get()
        checkout = reverse("attendance-admin-checkout", args=[visit.pk])
        self.assertContains(self.scan(membership_data, self.member), checkout)
        # The button belongs to that scan only.
        self.assertNotContains(self.client.get(self.url), checkout)

        response = self.client.post(checkout, follow=True)
        self.assertContains(response, "Demo Member is checked out.")
        self.assertEqual(response.context["occupancy"], 0)
        visit.refresh_from_db()
        first_time = visit.checked_out_at
        self.assertIsNotNone(first_time)

        # A stale page must not change that visit or close the member's next one.
        self.scan(membership_data, self.member)
        self.assertContains(self.client.post(checkout, follow=True), "already checked out")
        visit.refresh_from_db()
        self.assertEqual(visit.checked_out_at, first_time)
        self.assertEqual(CheckIn.objects.filter(checked_out_at=None).count(), 1)

    def test_admin_checkout_access(self, membership_data):
        visit = CheckIn.objects.create(member=self.member)
        checkout = reverse("attendance-admin-checkout", args=[visit.pk])
        self.assertEqual(self.client.post(checkout).status_code, 302)
        for user in (self.member, self.other):
            self.client.force_login(user)
            self.assertEqual(self.client.post(checkout).status_code, 403)
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.admin)
        self.assertEqual(strict.post(checkout).status_code, 403)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(checkout).status_code, 405)
        missing = reverse("attendance-admin-checkout", args=[visit.pk + 1])
        self.assertEqual(self.client.post(missing).status_code, 404)
        visit.refresh_from_db()
        self.assertIsNone(visit.checked_out_at)

    def test_occupancy_counts_open_visits_and_requires_sign_in(self, membership_data):
        self.assertEqual(self.client.get(self.occupancy_url).status_code, 401)
        CheckIn.objects.create(member=self.member)
        CheckIn.objects.create(member=self.other)
        self.client.force_login(self.member)
        self.assertEqual(self.client.get(self.occupancy_url).json(), {"occupancy": 2})
        self.client.post(self.checkout_url(CheckIn.objects.get(member=self.member)))
        self.assertEqual(self.client.get(self.occupancy_url).json(), {"occupancy": 1})

    def test_database_rejects_a_second_open_visit(self, membership_data):
        CheckIn.objects.create(member=self.member)
        with self.assertRaises(IntegrityError), transaction.atomic():
            CheckIn.objects.create(member=self.member)

    def test_migration_closes_visits_recorded_before_checkout(self, membership_data):
        visit = CheckIn.objects.create(member=self.member)
        import_module("accounts.migrations.0005_checkin_checkout").close_existing_visits(apps, None)
        visit.refresh_from_db()
        self.assertEqual(visit.checked_out_at, visit.checked_in_at)
