import uuid

from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.utils import timezone


class UserManager(BaseUserManager):
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("Email is required")
        email = self.normalize_email(email).strip().lower()
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password, **extra_fields):
        extra_fields.setdefault("role", User.Role.ADMIN)
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        if extra_fields["role"] != User.Role.ADMIN or not extra_fields["is_staff"] or not extra_fields["is_superuser"]:
            raise ValueError("Superuser must be an admin with staff and superuser flags")
        return self.create_user(email, password, **extra_fields)


class User(AbstractUser):
    class Role(models.TextChoices):
        ADMIN = "admin", "Admin"
        MEMBER = "member", "Member"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    username = None
    email = models.EmailField(unique=True)
    role = models.CharField(max_length=6, choices=Role.choices, default=Role.MEMBER)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []
    objects = UserManager()


class GymIssue(models.Model):
    class Category(models.TextChoices):
        WEBSITE = "website", "Website issue"
        EQUIPMENT = "equipment", "Equipment issue"
        RECOMMENDATION = "recommendation", "Recommendation"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        REVIEWING = "reviewing", "In review"
        RESOLVED = "resolved", "Resolved"
        UNDER_MAINTENANCE = "under_maintenance", "Under maintenance"
        REPAIRED = "repaired", "Repaired"

    reporter = models.ForeignKey(User, on_delete=models.CASCADE)
    category = models.CharField(max_length=14, choices=Category.choices)
    subject = models.CharField(max_length=120)
    description = models.TextField(max_length=2000)
    equipment_name = models.CharField(max_length=120, blank=True)
    affected_page = models.TextField(max_length=1000, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at", "-pk")


class IssueStatusChange(models.Model):
    issue = models.ForeignKey(GymIssue, on_delete=models.CASCADE, related_name="status_changes")
    from_status = models.CharField(max_length=20, choices=GymIssue.Status.choices)
    to_status = models.CharField(max_length=20, choices=GymIssue.Status.choices)
    changed_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL)
    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-changed_at", "-pk")


class CheckIn(models.Model):
    member = models.ForeignKey(User, on_delete=models.CASCADE)
    checked_in_at = models.DateTimeField(auto_now_add=True)
    checked_out_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=("member", "-checked_in_at"), name="checkin_member_time_idx")]
        constraints = [models.UniqueConstraint(
            fields=("member",), condition=models.Q(checked_out_at__isnull=True), name="one_open_visit_per_member",
        )]


ADMIN_APPLICATION_EVENTS = {
    "application_submitted": "submitted",
    "application_approve": "approved",
    "application_reject": "rejected",
}
ADMIN_INBOX_KINDS = (*ADMIN_APPLICATION_EVENTS, "issue_submitted")


class Notification(models.Model):
    class EmailStatus(models.TextChoices):
        PENDING = "pending"
        SENDING = "sending"
        SENT = "sent"
        FAILED = "failed"
        CANCELLED = "cancelled"

    recipient = models.ForeignKey(User, on_delete=models.CASCADE, related_name="notifications")
    recipient_role = models.CharField(max_length=6, choices=User.Role.choices)
    event_id = models.UUIDField()
    kind = models.CharField(max_length=40)
    title = models.CharField(max_length=150)
    message = models.TextField()
    created_at = models.DateTimeField()
    read_at = models.DateTimeField(null=True)

    # Each inbox row is also its own durable email job.
    email_status = models.CharField(max_length=10, choices=EmailStatus.choices, default=EmailStatus.PENDING)
    email_attempts = models.PositiveIntegerField(default=0)
    next_attempt_at = models.DateTimeField(default=timezone.now, null=True, db_index=True)
    emailed_at = models.DateTimeField(null=True)

    class Meta:
        ordering = ("-created_at", "-pk")
        constraints = [
            models.UniqueConstraint(fields=("recipient", "event_id"), name="one_notice_per_event_recipient"),
        ]
        indexes = [
            models.Index(fields=("recipient", "-created_at"), name="notification_inbox_idx"),
        ]
