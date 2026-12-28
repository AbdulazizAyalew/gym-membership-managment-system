import logging
import os
from datetime import timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.db.models import F, Q
from django.utils import timezone

from .models import ADMIN_APPLICATION_EVENTS, Notification, User
from .notification_events import SCHEDULED, feed


logger = logging.getLogger(__name__)
Status = Notification.EmailStatus


def deliver(notice):
    user = notice.recipient
    if not user.is_active or user.role != notice.recipient_role:
        return Status.CANCELLED
    if user.role == User.Role.ADMIN and notice.kind not in ADMIN_APPLICATION_EVENTS:
        return Status.CANCELLED
    if notice.kind in SCHEDULED:
        eligible = feed("approval", "eligible", id=notice.event_id)["eligible"]
        if eligible is False:
            return Status.CANCELLED
        if eligible is not True:
            raise ValueError("Invalid eligibility response")

    base = os.getenv("APPROVAL_BROWSER_URL", "http://localhost:8002").rstrip("/")
    if user.role == User.Role.ADMIN:
        link = f"Manage members: {base}/approval/"
    else:
        link = f"View membership: {base}/approval/card/"
    sent = send_mail(
        notice.title, f"{notice.message}\n\n{link}", settings.DEFAULT_FROM_EMAIL, [user.email],
    )
    if sent != 1:
        raise RuntimeError("Email backend did not accept the message")
    return Status.SENT


def send_pending(retry_failed=False):
    due = Q(next_attempt_at__lte=timezone.now())
    if retry_failed:
        due |= Q(email_status=Status.FAILED)
    queue = Notification.objects.filter(due).order_by("next_attempt_at", "pk")
    sent = 0
    for pk in list(queue.values_list("pk", flat=True)[:100]):
        # Claim with a single conditional update. A stopped worker's lease expires.
        lease = timezone.now() + timedelta(minutes=5)
        if not queue.filter(pk=pk).update(
            email_status=Status.SENDING, next_attempt_at=lease, email_attempts=F("email_attempts") + 1,
        ):
            continue
        notice = Notification.objects.select_related("recipient").get(pk=pk)
        retry_at = None
        try:
            status = deliver(notice)
        except Exception as exc:
            # SMTP, network and backend failures are isolated per recipient.
            logger.warning("Notification %s delivery failed (%s)", pk, type(exc).__name__)
            status = Status.FAILED
            retry_at = timezone.now() + timedelta(minutes=min(60, 2 ** min(notice.email_attempts - 1, 6)))
        Notification.objects.filter(pk=pk, next_attempt_at=lease).update(
            email_status=status, next_attempt_at=retry_at,
            emailed_at=timezone.now() if status == Status.SENT else None,
        )
        sent += status == Status.SENT
    return sent
