from unittest.mock import patch
from django.test import TestCase, Client
from .models import Application
from .accounts_client import AccountsUnavailable

class RegistrationTests(TestCase):
    def setUp(self):
        self.client.cookies["sessionid"] = "test-session"
        self.data = {"full_name": "Demo Member", "phone": "0900000000", "plan": "monthly"}

    @patch("registration.views.own_review", return_value=None)
    @patch("registration.views.current_identity")
    def test_submission_validation_and_duplicate(self, lookup, _review):
        lookup.return_value = {"id": "12345678-1234-1234-1234-123456789abc", "role": "member"}
        self.assertEqual(self.client.post("/registration/apply/", {**self.data, "plan": "invalid"}).status_code, 400)
        self.assertEqual(self.client.post("/registration/apply/", self.data).status_code, 201)
        self.assertEqual(self.client.post("/registration/apply/", self.data).status_code, 200)
        self.assertEqual(Application.objects.count(), 1)
        self.assertEqual(self.client.get("/registration/api/v1/applications/").status_code, 403)
        lookup.return_value["role"] = "admin"
        self.assertEqual(len(self.client.get("/registration/api/v1/applications/").json()["applications"]), 1)
        application = Application.objects.get()
        detail = self.client.get(f"/registration/api/v1/applications/{application.id}/")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json()["account_id"], str(application.account_id))
        self.assertEqual(self.client.post("/registration/apply/", self.data).status_code, 403)

    @patch("registration.views.current_identity")
    def test_unauthorized_and_provider_failure(self, lookup):
        lookup.return_value = None
        self.assertEqual(self.client.get("/registration/apply/").status_code, 401)
        lookup.side_effect = AccountsUnavailable()
        self.assertEqual(self.client.get("/registration/apply/").status_code, 503)

    def test_csrf(self):
        self.assertEqual(Client(enforce_csrf_checks=True).post("/registration/apply/", self.data).status_code, 403)

    @patch("registration.views.current_identity")
    def test_other_service_does_not_delete_accounts_session_cookie(self, lookup):
        lookup.return_value = {"id": "12345678-1234-1234-1234-123456789abc", "role": "member"}
        response = self.client.get("/registration/apply/")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("sessionid", response.cookies)

    @patch("registration.views.current_identity", side_effect=AccountsUnavailable())
    def test_identity_failure_renders_error_page_without_second_lookup(self, lookup):
        response = self.client.get("/registration/apply/", HTTP_ACCEPT="text/html")
        self.assertEqual(response.status_code, 503)
        self.assertContains(response, "Sign in", status_code=503)
        lookup.assert_called_once()

    @patch("registration.views.plan_options")
    @patch("registration.views.current_identity")
    def test_application_displays_payment_service_prices(self, identity, prices):
        identity.return_value = {"id": "12345678-1234-1234-1234-123456789abc", "role": "member"}
        prices.return_value = [{"code": "monthly", "name": "Monthly", "months": 1, "amount": "777.00", "currency": "ETB"}]
        response = self.client.get("/registration/apply/")
        self.assertContains(response, "777.00")
        self.assertContains(response, "Membership plan prices")


    @patch("registration.views.current_identity")
    def test_own_application_does_not_expose_another_members_submission(self, lookup):
        import uuid

        application = Application.objects.create(account_id=uuid.uuid4(), **self.data)
        url = "/registration/api/v1/me/"
        lookup.return_value = {"id": str(application.account_id), "role": "member"}
        self.assertEqual(self.client.get(url).json()["id"], str(application.id))
        lookup.return_value = {"id": str(uuid.uuid4()), "role": "member"}
        self.assertEqual(self.client.get(url).status_code, 404)
        lookup.return_value = {"id": str(application.account_id), "role": "admin"}
        self.assertEqual(self.client.get(url).status_code, 403)

    @patch("registration.views.current_identity")
    @patch("registration.views.own_review")
    def test_existing_application_shows_real_review_outcome(self, review, lookup):
        import uuid
        from .approval_client import ReviewUnavailable

        application = Application.objects.create(account_id=uuid.uuid4(), **self.data)
        lookup.return_value = {"id": str(application.account_id), "role": "member"}
        url = "/registration/apply/"
        review.return_value = None
        self.assertContains(self.client.get(url), "Awaiting admin review")
        review.return_value = {"status": "awaiting_payment"}
        self.assertContains(self.client.get(url), "Go to payments")
        review.return_value = {"status": "rejected"}
        self.assertContains(self.client.get(url), "Rejected")
        review.side_effect = ReviewUnavailable()
        response = self.client.get(url)
        self.assertContains(response, "Status temporarily unavailable")
        self.assertNotContains(response, "Awaiting admin review")
