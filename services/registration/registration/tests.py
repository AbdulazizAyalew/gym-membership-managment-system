from unittest.mock import patch
from django.test import TestCase, Client
from .models import Application
from .accounts_client import AccountsUnavailable

class RegistrationTests(TestCase):
    def setUp(self):
        self.client.cookies["sessionid"] = "test-session"
        self.data = {"full_name": "Demo Member", "phone": "0900000000", "plan": "monthly"}

    @patch("registration.views.current_identity")
    def test_submission_validation_and_duplicate(self, lookup):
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
