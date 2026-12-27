from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone


@override_settings(SESSION_COOKIE_AGE=120)
class SessionLifecycleTests(TestCase):
    def setUp(self):
        get_user_model().objects.create_user("member@example.test", "Strong!Pass234")
        self.credentials = {"username": "member@example.test", "password": "Strong!Pass234"}

    def sign_in(self, client, **extra):
        response = client.post(reverse("login"), {**self.credentials, **extra})
        self.assertEqual(response.status_code, 302)
        cookie = response.cookies[settings.SESSION_COOKIE_NAME]
        self.assertTrue(cookie["httponly"])
        self.assertEqual(cookie["samesite"], "Lax")
        return cookie.value, response

    def test_fixed_expiry_and_rejection_of_expired_cookie(self):
        before = timezone.now()
        key, _ = self.sign_in(self.client)
        session = Session.objects.get(session_key=key)
        self.assertGreaterEqual(session.expire_date, before + timedelta(seconds=120))
        self.assertLessEqual(session.expire_date, timezone.now() + timedelta(seconds=120))

        original_expiry = session.expire_date
        self.assertEqual(self.client.get(reverse("session-user")).status_code, 200)
        session.refresh_from_db()
        self.assertEqual(session.expire_date, original_expiry)
        Session.objects.filter(session_key=key).update(expire_date=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.client.get(reverse("session-user")).status_code, 401)
        self.assertRedirects(self.client.get(reverse("profile")), "/login/?next=/profile/", fetch_redirect_response=False)

    def test_sign_out_revokes_only_that_session_on_the_server(self):
        key, _ = self.sign_in(self.client)
        other = Client()
        self.sign_in(other)
        self.assertEqual(self.client.post(reverse("logout")).status_code, 302)
        self.assertFalse(Session.objects.filter(session_key=key).exists())

        replay = Client()
        replay.cookies[settings.SESSION_COOKIE_NAME] = key
        self.assertEqual(replay.get(reverse("session-user")).status_code, 401)
        self.assertEqual(other.get(reverse("session-user")).status_code, 200)

    def test_login_resumes_local_service_page_and_rejects_unknown_host(self):
        requested_page = "http://localhost:8003/payments/"
        login_page = self.client.get(reverse("login"), {"next": requested_page})
        self.assertContains(login_page, f'name="next" value="{requested_page}"')
        _, response = self.sign_in(self.client, next=requested_page)
        self.assertEqual(response["Location"], requested_page)

        _, response = self.sign_in(Client(), next="https://untrusted.example/payments/")
        self.assertEqual(response["Location"], reverse("home"))
