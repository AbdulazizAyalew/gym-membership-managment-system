import uuid
from django.db import models

class Membership(models.Model):
    class Status(models.TextChoices):
        AWAITING_PAYMENT = "awaiting_payment", "Awaiting payment"
        REJECTED = "rejected", "Rejected"
        ACTIVE = "active", "Active"
        SUSPENDED = "suspended", "Suspended"
        EXITED = "exited", "Exited"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    application_id = models.UUIDField(unique=True)
    account_id = models.UUIDField(unique=True)
    full_name = models.CharField(max_length=150)
    plan = models.CharField(max_length=9)
    status = models.CharField(max_length=16, choices=Status.choices)
    expires_on = models.DateField(null=True, blank=True)
    reviewed_by = models.UUIDField()
    reason = models.CharField(max_length=300, blank=True)
    qr_token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)

class UsedPayment(models.Model):
    # A verified transaction must never buy two membership periods.
    payment_id = models.UUIDField(unique=True)
    membership = models.ForeignKey(Membership, on_delete=models.PROTECT)

class NotificationEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    kind = models.CharField(max_length=40)
    membership_id = models.UUIDField()
    created_at = models.DateTimeField(auto_now_add=True)
    expires_on = models.DateField(null=True)
    acknowledged_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["membership_id", "expires_on", "kind"],
                condition=models.Q(kind__in=["reminder_7", "reminder_1", "membership_expired"]),
                name="unique_scheduled_notification",
            )
        ]
