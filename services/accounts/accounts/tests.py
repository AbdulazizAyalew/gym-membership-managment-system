import json
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse


class AccountsTests(TestCase):
    def setUp(self):
        self.member = get_user_model().objects.create_user(email="member@example.test", password="Strong!Pass234", role="member")
        self.admin = get_user_model().objects.create_superuser(email="admin@example.test", password="Strong!Pass234")

    def test_roles_and_passwords(self):
        self.assertEqual(self.admin.role, "admin")
        self.assertEqual(self.member.role, "member")
        self.assertNotEqual(self.member.password, "Strong!Pass234")
        self.assertTrue(self.member.check_password("Strong!Pass234"))
        with self.assertRaises(ValueError):
            get_user_model().objects.create_superuser(email="no@example.test", password="Strong!Pass234", role="member")

    def test_login_profile_and_logout(self):
        self.assertEqual(self.client.get(reverse("home")).status_code, 302)
        response = self.client.post(reverse("login"), {"username": "member@example.test", "password": "Strong!Pass234"})
        self.assertRedirects(response, reverse("home"))
        self.assertEqual(self.client.get(reverse("session-user")).json()["role"], "member")
        self.assertContains(self.client.get(reverse("home")), "member@example.test")
        self.assertRedirects(self.client.post(reverse("logout")), reverse("login"))
        self.assertEqual(self.client.get(reverse("session-user")).status_code, 401)

    def test_wrong_password_and_inactive_account(self):
        self.assertEqual(self.client.post(reverse("login"), {"username": "member@example.test", "password": "wrong"}).status_code, 200)
        self.assertEqual(self.client.get(reverse("session-user")).status_code, 401)
        self.member.is_active = False
        self.member.save()
        self.client.post(reverse("login"), {"username": "member@example.test", "password": "Strong!Pass234"})
        self.assertEqual(self.client.get(reverse("session-user")).status_code, 401)

    def test_browser_posts_require_csrf(self):
        browser = Client(enforce_csrf_checks=True)
        self.assertEqual(browser.post(reverse("login"), {"username": "member@example.test", "password": "Strong!Pass234"}).status_code, 403)
        browser.get(reverse("login"))
        token = browser.cookies["csrftoken"].value
        self.assertEqual(browser.post(reverse("login"), {"username": "member@example.test", "password": "Strong!Pass234"}, HTTP_X_CSRFTOKEN=token).status_code, 302)
        token = browser.cookies["csrftoken"].value  # Django rotates this on login.
        self.assertEqual(browser.get(reverse("logout")).status_code, 405)
        self.assertEqual(browser.post(reverse("logout")).status_code, 403)
        self.assertEqual(browser.post(reverse("logout"), HTTP_X_CSRFTOKEN=token).status_code, 302)

    @patch.dict("os.environ", {"ACCOUNTS_SERVICE_KEY": "test-only-internal-key"})
    def test_internal_create_and_lookup(self):
        path = reverse("create-member")
        payload = {"email": "New@Example.Test", "password": "Another!Pass234", "first_name": "New"}
        self.assertEqual(self.client.post(path, data=json.dumps(payload), content_type="application/json").status_code, 403)
        self.assertEqual(self.client.post(path, data=json.dumps(payload), content_type="application/json", HTTP_X_SERVICE_KEY="wrong").status_code, 403)
        response = self.client.post(path, data=json.dumps(payload), content_type="application/json", HTTP_X_SERVICE_KEY="test-only-internal-key")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["role"], "member")
        self.assertEqual(response.json()["email"], "new@example.test")
        self.assertTrue(get_user_model().objects.get(pk=response.json()["id"]).check_password(payload["password"]))
        identity_path = reverse("member-identity", args=[response.json()["id"]])
        self.assertEqual(self.client.get(identity_path).status_code, 403)
        self.assertEqual(self.client.get(identity_path, HTTP_X_SERVICE_KEY="test-only-internal-key").json()["role"], "member")
        self.assertEqual(self.client.post(path, data=json.dumps(payload), content_type="application/json", HTTP_X_SERVICE_KEY="test-only-internal-key").status_code, 409)
        self.assertEqual(self.client.post(path, data="{bad", content_type="application/json", HTTP_X_SERVICE_KEY="test-only-internal-key").status_code, 400)
        # This is a server-side call: it uses a service key and needs no browser CSRF cookie.
        service_client = Client(enforce_csrf_checks=True)
        new_payload = {"email": "other@example.test", "password": "Another!Pass234"}
        self.assertEqual(service_client.post(path, data=json.dumps(new_payload), content_type="application/json", HTTP_X_SERVICE_KEY="test-only-internal-key").status_code, 201)

    @patch.dict("os.environ", {"ACCOUNTS_SERVICE_KEY": "test-only-internal-key"})
    def test_internal_invalid_data_cannot_create_admin(self):
        path = reverse("create-member")
        for payload in ({"email": "bad", "password": "Password!123"}, {"email": "bad@example.test", "password": "123", "role": "admin"}, {"email": "invalid@example.test", "password": "fine!Password234", "first_name": []}):
            self.assertEqual(self.client.post(path, data=json.dumps(payload), content_type="application/json", HTTP_X_SERVICE_KEY="test-only-internal-key").status_code, 400)
        self.assertEqual(get_user_model().objects.filter(role="admin").count(), 1)

    @patch.dict("os.environ", {"ACCOUNTS_SERVICE_KEY": ""})
    def test_internal_endpoint_disabled_without_key(self):
        self.assertEqual(self.client.post(reverse("create-member"), data="{}", content_type="application/json", HTTP_X_SERVICE_KEY="anything").status_code, 403)
