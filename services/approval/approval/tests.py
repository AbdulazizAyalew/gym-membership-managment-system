import uuid
from datetime import date
from unittest.mock import patch
from django.test import TestCase, Client
from . import services
from .models import Membership, NotificationEvent, UsedPayment

class ApprovalTests(TestCase):
    def setUp(self):
        self.admin_id = uuid.uuid4()
        self.application = {"id": str(uuid.uuid4()), "account_id": str(uuid.uuid4()), "full_name": "Demo Member", "plan": "monthly"}

    def approve(self):
        return services.review(self.application, self.admin_id, "approve")

    def payment(self, membership, purpose="initial"):
        return {"id": str(uuid.uuid4()), "verified": True, "application_id": str(membership.application_id), "account_id": str(membership.account_id), "plan": "monthly", "purpose": purpose}

    def test_review_and_duplicate(self):
        membership = self.approve()
        self.assertEqual(membership.status, "awaiting_payment")
        self.assertIsNone(membership.expires_on)
        self.assertEqual(NotificationEvent.objects.count(), 1)
        with self.assertRaises(services.InvalidTransition):
            self.approve()

    def test_rejection_cannot_activate(self):
        membership = services.review(self.application, self.admin_id, "reject", "Incomplete details")
        with self.assertRaises(services.InvalidTransition):
            services.apply_payment(membership.id, self.payment(membership), "initial")

    @patch("approval.services.timezone.localdate", return_value=date(2026, 1, 31))
    def test_verified_activation_renewal_and_payment_replay(self, today):
        membership = self.approve()
        initial = self.payment(membership)
        membership = services.apply_payment(membership.id, initial, "initial")
        self.assertEqual(membership.expires_on, date(2026, 2, 28))
        renewal = self.payment(membership, "renewal")
        membership = services.apply_payment(membership.id, renewal, "renewal")
        self.assertEqual(membership.expires_on, date(2026, 3, 28))
        with self.assertRaises(services.InvalidTransition):
            services.apply_payment(membership.id, renewal, "renewal")
        self.assertEqual(UsedPayment.objects.count(), 2)

    def test_unverified_or_wrong_owner_payment(self):
        membership = self.approve()
        for field, value in [("verified", False), ("account_id", str(uuid.uuid4())), ("plan", "yearly")]:
            payment = self.payment(membership)
            payment[field] = value
            with self.assertRaises(services.InvalidTransition):
                services.apply_payment(membership.id, payment, "initial")
        self.assertEqual(UsedPayment.objects.count(), 0)

    def test_suspend_exit_and_invalid_transitions(self):
        membership = self.approve()
        with self.assertRaises(services.InvalidTransition):
            services.change_status(membership.id, "suspend")
        services.apply_payment(membership.id, self.payment(membership), "initial")
        self.assertEqual(services.change_status(membership.id, "suspend").status, "suspended")
        self.assertEqual(services.change_status(membership.id, "exit").status, "exited")
        with self.assertRaises(services.InvalidTransition):
            services.change_status(membership.id, "exit")

    @patch("approval.views.caller")
    def test_http_roles_and_dependency_failure(self, caller):
        caller.return_value = None
        self.assertEqual(self.client.get("/approval/").status_code, 401)
        caller.return_value = {"id": self.application["account_id"], "role": "member"}
        self.assertEqual(self.client.get("/approval/").status_code, 403)
        membership = self.approve()
        caller.return_value = {"id": str(self.admin_id), "role": "admin"}
        self.assertEqual(self.client.post(f"/approval/memberships/{membership.id}/actions/", {"action": "activate", "payment_id": str(uuid.uuid4())}).status_code, 503)
        self.assertEqual(Client(enforce_csrf_checks=True).post("/approval/applications/review/", {}).status_code, 403)

    def test_calendar_year_and_quarter(self):
        self.assertEqual(services.add_months(date(2024, 2, 29), 12), date(2025, 2, 28))
        self.assertEqual(services.add_months(date(2026, 11, 30), 3), date(2027, 2, 28))

    @patch("approval.views.caller")
    def test_payment_eligibility_interface_returns_only_own_membership(self, caller):
        membership = self.approve()
        caller.return_value = {"id": str(membership.account_id), "role": "member"}
        response = self.client.get("/approval/api/v1/me/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["application_id"], str(membership.application_id))
        self.assertEqual(response.json()["full_name"], "Demo Member")
        caller.return_value = {"id": str(uuid.uuid4()), "role": "member"}
        self.assertEqual(self.client.get("/approval/api/v1/me/").status_code, 404)
        caller.return_value = None
        self.assertEqual(self.client.get("/approval/api/v1/me/").status_code, 401)

    @patch("approval.views.clients.verified_payments")
    @patch("approval.views.clients.application_list")
    @patch("approval.views.caller")
    def test_dashboard_shows_application_and_payment_choices(self, caller, applications, payments):
        caller.return_value = {"id": str(self.admin_id), "role": "admin"}
        applications.return_value = [{**self.application, "phone": "0900000000"}]
        payments.return_value = []
        response = self.client.get("/approval/")
        self.assertContains(response, "Demo Member")
        self.assertContains(response, 'name="application_id"')
        membership = self.approve()
        payments.return_value = [{"id": str(uuid.uuid4()), "application_id": self.application["id"], "purpose": "initial", "amount": "500.00", "currency": "ETB"}]
        response = self.client.get("/approval/")
        self.assertContains(response, "Activate membership")
        self.assertNotContains(response, 'name="application_id"')
