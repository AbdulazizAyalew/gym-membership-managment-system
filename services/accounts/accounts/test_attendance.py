import uuid
from importlib import import_module

from django.apps import apps
from django.db import IntegrityError, transaction
from django.test import TestCase

from .models import CheckIn, User


class AttendanceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.member = User.objects.create_user("member@example.test", first_name="Demo", last_name="Member")

    def test_database_rejects_a_second_open_visit(self):
        CheckIn.objects.create(member=self.member)
        with self.assertRaises(IntegrityError), transaction.atomic():
            CheckIn.objects.create(member=self.member)

    def test_migration_closes_visits_recorded_before_checkout(self):
        visit = CheckIn.objects.create(member=self.member)
        import_module("accounts.migrations.0004_checkin_checkout").close_existing_visits(apps, None)
        visit.refresh_from_db()
        self.assertEqual(visit.checked_out_at, visit.checked_in_at)
