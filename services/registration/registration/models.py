import uuid
from django.db import models

class Application(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    account_id = models.UUIDField(unique=True)
    full_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=30)
    plan = models.CharField(max_length=9, choices=[("monthly", "Monthly"), ("quarterly", "Quarterly"), ("yearly", "Yearly")])
    submitted_at = models.DateTimeField(auto_now_add=True)
    notification_acked_at = models.DateTimeField(null=True, editable=False)
