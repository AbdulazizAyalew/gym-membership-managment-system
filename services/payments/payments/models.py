import uuid
import secrets


def merchant_reference():
    return secrets.token_hex(10)

from django.db import models

class Payment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    account_id = models.UUIDField()
    application_id = models.UUIDField()
    request_id = models.UUIDField()
    plan = models.CharField(max_length=9)
    purpose = models.CharField(max_length=7, choices=[("initial", "Initial"), ("renewal", "Renewal")])
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3, default="ETB")
    provider = models.CharField(max_length=5)
    provider_api = models.CharField(max_length=2, default="v1")
    merchant_reference = models.CharField(max_length=20, unique=True, default=merchant_reference)
    status = models.CharField(max_length=8, default="pending", choices=[("pending", "Pending"), ("verified", "Verified")])
    checkout_url = models.URLField(max_length=1000, blank=True)
    mock_paid = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    verified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["account_id", "request_id"], name="unique_payment_request")]

    @property
    def reference(self):
        return "gym-" + str(self.id)
