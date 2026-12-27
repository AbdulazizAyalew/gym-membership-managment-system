import os
import secrets
from datetime import timedelta
from uuid import UUID

from django.db.models import Exists, OuterRef
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from .models import Membership, NotificationEvent


REMINDERS = {"reminder_7": 7, "reminder_1": 1}
EXPIRY = "membership_expired"


def schedule(today):
    # Compare against the current term every time. Never pre-schedule a future term.
    active = Membership.objects.filter(status=Membership.Status.ACTIVE)
    for kind, offset in {**REMINDERS, EXPIRY: 0}.items():
        due = (active.filter(expires_on=today + timedelta(days=offset)) if offset
               else active.filter(expires_on__lte=today))
        existing = NotificationEvent.objects.filter(
            membership_id=OuterRef("pk"), expires_on=OuterRef("expires_on"), kind=kind,
        )
        NotificationEvent.objects.bulk_create([
            NotificationEvent(kind=kind, membership_id=pk, expires_on=expiry)
            for pk, expiry in due.filter(~Exists(existing)).values_list("pk", "expires_on")[:100]
        ], ignore_conflicts=True)


def eligible(event, membership, today):
    if event.kind not in REMINDERS and event.kind != EXPIRY:
        return True
    if membership.status != Membership.Status.ACTIVE or event.expires_on != membership.expires_on:
        return False
    if event.kind == EXPIRY:
        return event.expires_on <= today
    return event.expires_on == today + timedelta(days=REMINDERS[event.kind])


def pending_events():
    today = timezone.localdate()
    schedule(today)
    pending = list(NotificationEvent.objects.filter(acknowledged_at=None).order_by("created_at", "pk")[:100])
    memberships = Membership.objects.in_bulk(event.membership_id for event in pending)
    stale = []
    events = []
    for event in pending:
        membership = memberships.get(event.membership_id)
        if not membership or not eligible(event, membership, today):
            stale.append(event.pk)
            continue
        events.append({
            "id": event.pk,
            "kind": event.kind,
            "created_at": event.created_at,
            "membership_id": membership.pk,
            "account_id": membership.account_id,
            "application_id": membership.application_id,
            "full_name": membership.full_name,
            "plan": membership.plan,
            "expires_on": event.expires_on,
        })
    NotificationEvent.objects.filter(pk__in=stale).update(acknowledged_at=timezone.now())
    return events


@csrf_exempt  # Machine requests only. Browser sessions grant no access.
@require_POST
@never_cache
def notification_events(request):
    key = os.getenv("NOTIFICATIONS_SERVICE_KEY", "")
    supplied = request.headers.get("X-Service-Key", "")
    if not key or not secrets.compare_digest(key.encode(), supplied.encode()):
        return JsonResponse({"error": "forbidden"}, status=403)

    action = request.POST.get("action")
    if action == "ack":
        try:
            ids = [UUID(value) for value in request.POST.getlist("id")]
        except ValueError:
            return JsonResponse({"error": "invalid_id"}, status=400)
        NotificationEvent.objects.filter(pk__in=ids, acknowledged_at=None).update(acknowledged_at=timezone.now())
        return JsonResponse({"ok": True})
    if action == "poll":
        return JsonResponse({"events": pending_events()})
    if action == "eligible":
        try:
            event = NotificationEvent.objects.get(pk=UUID(request.POST.get("id", "")))
            member = Membership.objects.get(pk=event.membership_id)
        except (ValueError, NotificationEvent.DoesNotExist, Membership.DoesNotExist):
            return JsonResponse({"error": "unknown_event"}, status=404)
        return JsonResponse({"eligible": eligible(event, member, timezone.localdate())})
    return JsonResponse({"error": "invalid_action"}, status=400)
