import os
import uuid
from unittest.mock import patch

from django.test import TestCase

from .models import Application


class SubmissionFeedTests(TestCase):
    @patch.dict(os.environ, NOTIFICATIONS_SERVICE_KEY="test-key")
    def test_submission_replays_until_ack_and_excludes_phone(self):
        url = "/registration/internal/v1/notifications/"
        application = Application.objects.create(
            account_id=uuid.uuid4(), full_name="Demo", phone="0900000000", plan="monthly"
        )
        self.assertEqual(self.client.post(url, {"action": "poll"}).status_code, 403)
        self.client.defaults["HTTP_X_SERVICE_KEY"] = "test-key"
        event, = self.client.post(url, {"action": "poll"}).json()["events"]
        self.assertNotIn("phone", event)
        self.assertEqual(event["id"], str(application.pk))
        self.assertEqual(event["kind"], "application_submitted")
        self.assertEqual(self.client.post(url, {"action": "poll"}).json()["events"], [event])
        self.client.post(url, {"action": "ack", "id": event["id"]})
        self.assertEqual(self.client.post(url, {"action": "poll"}).json()["events"], [])
