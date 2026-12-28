"""Consume the Registration and Approval feeds without borrowing browser credentials."""

import json
import logging
import os
from datetime import date
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from .models import ADMIN_APPLICATION_EVENTS, Notification, User


logger = logging.getLogger(__name__)
SCHEDULED = {"reminder_7", "reminder_1", "membership_expired"}


def feed(source, action, **fields):
    base = os.getenv(f"{source.upper()}_URL", f"http://{source}:8000").rstrip("/")
    request = Request(
        f"{base}/{source}/internal/v1/notifications/",
        data=urlencode({"action": action, **fields}, doseq=True).encode(),
        headers={"X-Service-Key": os.environ["NOTIFICATIONS_SERVICE_KEY"]},
    )
    with urlopen(request, timeout=5) as response:
        payload = json.load(response)
    if not isinstance(payload, dict):
        raise ValueError("Invalid notification response")
    return payload


def member_message(event):
    kind = event["kind"]
    plan = event["plan"]
    expiry = event.get("expires_on")
    until = f" It expires on {expiry}." if expiry else ""
    if kind == "application_approve":
        return "Application approved", f"Your {plan} plan was approved. Complete payment to start your membership."
    if kind == "application_reject":
        return "Application rejected", f"Your application for the {plan} plan was rejected. Contact the gym for details."
    if kind == "membership_initial":
        return "Membership activated", f"Your {plan} membership is active.{until}"
    if kind == "membership_renewal":
        return "Membership renewed", f"Your {plan} membership was renewed.{until}"
    if kind == "membership_suspend":
        return "Membership suspended", "Your membership has been suspended. Contact the gym before your next visit."
    if kind == "membership_exit":
        return "Membership ended", "Your membership has ended. You can no longer check in."
    if kind in SCHEDULED:
        expiry = date.fromisoformat(expiry)
        if kind == "membership_expired":
            return "Membership expired", f"Your membership expired on {expiry}. Renew it to resume check-ins."
        when = "in 7 days" if kind == "reminder_7" else "in 1 day"
        return f"Membership expires {when}", f"Your membership expires on {expiry}. Renew before then to keep access."
    raise ValueError("Unknown notification kind")


def admin_application_message(event):
    status = ADMIN_APPLICATION_EVENTS[event["kind"]]
    name, plan = event["full_name"], event["plan"]
    message = (
        f"{name} · {plan.title()} plan. "
        f"Application {UUID(event['application_id'])} was {status}."
    )
    if event["kind"] != "application_submitted":
        return f"Application {status}", message

    article = "an" if plan[:1].lower() in "aeiou" else "a"
    suffix = f" applied for {article} {plan} subscription"
    limit = Notification._meta.get_field("title").max_length - len(suffix)
    title_name = name if len(name) <= limit else name[:limit - 1].rstrip() + "…"
    return title_name + suffix, message


@transaction.atomic
def record_event(source, event):
    kind = event["kind"]
    if (source == "registration") != (kind == "application_submitted"):
        raise ValueError("Unexpected event source")
    event_id = UUID(event["id"])
    created_at = parse_datetime(event["created_at"])
    if not created_at or timezone.is_naive(created_at):
        raise ValueError("Missing event time zone")

    def notify(user, title, message):
        Notification.objects.get_or_create(
            recipient=user, event_id=event_id,
            defaults={
                "kind": kind, "created_at": created_at, "recipient_role": user.role,
                "title": title, "message": message,
            },
        )

    if kind != "application_submitted":
        title, message = member_message(event)
        member = User.objects.filter(pk=UUID(event["account_id"]), role=User.Role.MEMBER).first()
        if member:
            notify(member, title, message)

    if kind in ADMIN_APPLICATION_EVENTS:
        title, message = admin_application_message(event)
        for admin in User.objects.filter(role=User.Role.ADMIN, is_active=True):
            notify(admin, title, message)


def collect_events(source):
    events = feed(source, "poll")["events"]
    if not isinstance(events, list):
        raise ValueError("Invalid event list")
    accepted = []
    for event in events:
        try:
            record_event(source, event)
        except (KeyError, ValueError, TypeError, AttributeError, ValidationError):
            logger.exception("Skipping malformed %s notification event", source)
            continue
        accepted.append(event["id"])
    if accepted:
        feed(source, "ack", id=accepted)
    return len(accepted)
