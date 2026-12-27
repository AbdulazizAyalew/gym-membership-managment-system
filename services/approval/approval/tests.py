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

    @patch("approval.views.caller")
    def test_qr_download_and_check_in_require_current_roles_and_membership(self, caller):
        from datetime import timedelta
        from django.utils import timezone

        membership = self.approve()
        membership.status = "active"
        membership.expires_on = timezone.localdate() + timedelta(days=1)
        membership.save()
        caller.return_value = {"id": str(membership.account_id), "role": "member"}
        response = self.client.get("/approval/card/qr.svg?download=1")
        self.assertEqual(response.status_code, 200)
        self.assertIn("attachment", response["Content-Disposition"])
        self.assertIn("no-store", response["Cache-Control"])
        scan = "/approval/api/v1/check-in/"
        header = {"HTTP_X_MEMBERSHIP_CODE": str(membership.qr_token)}
        self.assertEqual(self.client.get(scan, **header).status_code, 403)
        caller.return_value = {"id": str(self.admin_id), "role": "admin"}
        self.assertEqual(self.client.get(scan, **header).json()["account_id"], str(membership.account_id))
        self.assertEqual(self.client.get("/approval/card/qr.svg?download=1").status_code, 403)
        membership.expires_on = timezone.localdate()
        membership.save()
        self.assertEqual(self.client.get(scan, **header).status_code, 404)


    @patch("approval.views.caller")
    @patch("approval.views.clients.own_application")
    def test_membership_page_shows_application_state_before_review(self, lookup, caller):
        from .clients import DependencyUnavailable

        caller.return_value = {"id": self.application["account_id"], "role": "member"}
        self.client.cookies["sessionid"] = "test-session"
        url = "/approval/card/"
        lookup.return_value = None
        self.assertContains(self.client.get(url), "No application submitted")
        lookup.return_value = self.application
        self.assertContains(self.client.get(url), "Awaiting admin review")
        lookup.assert_called_with("sessionid=test-session")
        lookup.side_effect = DependencyUnavailable()
        response = self.client.get(url)
        self.assertContains(response, "Status temporarily unavailable")
        self.assertNotContains(response, "No application submitted")

    @patch("approval.views.caller")
    @patch("approval.views.clients.verified_payments")
    def test_verified_initial_payment_moves_member_to_activation(self, lookup, caller):
        from .clients import DependencyUnavailable

        membership = self.approve()
        caller.return_value = {"id": str(membership.account_id), "role": "member"}
        payment_id = uuid.uuid4()
        unrelated_payment = {"id": str(uuid.uuid4()), "application_id": str(uuid.uuid4()), "purpose": "initial"}
        renewal = {"id": str(uuid.uuid4()), "application_id": str(membership.application_id), "purpose": "renewal"}
        lookup.return_value = [unrelated_payment, renewal]
        pending = self.client.get("/approval/card/")
        self.assertContains(pending, "Awaiting payment")
        self.assertEqual(pending.context["progress_steps"][2]["state"], "current")

        lookup.return_value.append({
            "id": str(payment_id), "application_id": str(membership.application_id), "purpose": "initial",
        })
        received = self.client.get("/approval/card/")
        self.assertContains(received, "Awaiting activation")
        self.assertContains(received, f"/payments/orders/{payment_id}/")
        self.assertNotContains(received, "Open payments")
        self.assertEqual([step["state"] for step in received.context["progress_steps"]],
                         ["done", "done", "done", "current"])
        membership.refresh_from_db()
        lookup.assert_called_with(membership.account_id)
        self.assertEqual(membership.status, "awaiting_payment")

        lookup.side_effect = DependencyUnavailable()
        unavailable = self.client.get("/approval/card/")
        self.assertContains(unavailable, "Payment status unavailable")
        self.assertNotContains(unavailable, "Open payments")
        self.assertEqual(unavailable.context["progress_steps"][2]["state"], "unavailable")

    @patch("approval.views.caller")
    def test_memberships_list_requires_admin_and_derives_expired_status(self, caller):
        from datetime import timedelta
        from django.utils import timezone

        today = timezone.localdate()
        active_future = Membership.objects.create(
            application_id=uuid.uuid4(), account_id=uuid.uuid4(), full_name="Active Member",
            plan="monthly", status=Membership.Status.ACTIVE, expires_on=today + timedelta(days=1),
            reviewed_by=self.admin_id,
        )
        expired_today = Membership.objects.create(
            application_id=uuid.uuid4(), account_id=uuid.uuid4(), full_name="Boundary Expired",
            plan="quarterly", status=Membership.Status.ACTIVE, expires_on=today,
            reviewed_by=self.admin_id,
        )
        suspended = Membership.objects.create(
            application_id=uuid.uuid4(), account_id=uuid.uuid4(), full_name="Suspended Member",
            plan="yearly", status=Membership.Status.SUSPENDED, expires_on=today - timedelta(days=5),
            reviewed_by=self.admin_id,
        )
        awaiting = Membership.objects.create(
            application_id=uuid.uuid4(), account_id=uuid.uuid4(), full_name="Pending Member",
            plan="monthly", status=Membership.Status.AWAITING_PAYMENT, expires_on=None,
            reviewed_by=self.admin_id,
        )

        url = "/approval/api/v1/memberships/"
        caller.return_value = None
        self.assertEqual(self.client.get(url).status_code, 401)
        caller.return_value = {"id": str(active_future.account_id), "role": "member"}
        self.assertEqual(self.client.get(url).status_code, 403)

        caller.return_value = {"id": str(self.admin_id), "role": "admin"}
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response["Cache-Control"])
        by_id = {item["id"]: item for item in response.json()["memberships"]}
        self.assertEqual(by_id[str(active_future.id)]["effective_status"], "active")
        self.assertEqual(by_id[str(expired_today.id)]["status"], "active")
        self.assertEqual(by_id[str(expired_today.id)]["effective_status"], "expired")
        self.assertEqual(by_id[str(expired_today.id)]["expires_on"], today.isoformat())
        self.assertEqual(by_id[str(suspended.id)]["effective_status"], "suspended")
        self.assertIsNone(by_id[str(awaiting.id)]["expires_on"])
        self.assertEqual(by_id[str(awaiting.id)]["effective_status"], "awaiting_payment")
        self.assertNotIn("qr_token", by_id[str(active_future.id)])
        self.assertNotIn("reviewed_by", by_id[str(active_future.id)])
