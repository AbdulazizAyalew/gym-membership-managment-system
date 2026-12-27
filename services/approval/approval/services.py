import calendar
from datetime import date
from django.db import transaction
from django.utils import timezone
from .models import Membership, UsedPayment, NotificationEvent

class InvalidTransition(Exception):
    pass

def emit(membership, kind):
    NotificationEvent.objects.create(
        membership_id=membership.id, kind=kind, expires_on=membership.expires_on,
    )

def add_months(day, months):
    month_index = day.year * 12 + day.month - 1 + months
    year, month = divmod(month_index, 12)
    month += 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))

@transaction.atomic
def review(application, reviewer_id, decision, reason=""):
    if decision not in ("approve", "reject"):
        raise InvalidTransition("Choose approve or reject")
    if application["plan"] not in ("monthly", "quarterly", "yearly"):
        raise InvalidTransition("Unknown plan")
    if Membership.objects.filter(application_id=application["id"]).exists():
        raise InvalidTransition("Application already reviewed")
    membership = Membership.objects.create(
        application_id=application["id"], account_id=application["account_id"],
        full_name=application["full_name"], plan=application["plan"],
        reviewed_by=reviewer_id, reason=reason,
        status=Membership.Status.AWAITING_PAYMENT if decision == "approve" else Membership.Status.REJECTED,
    )
    emit(membership, "application_" + decision)
    return membership

@transaction.atomic
def change_status(membership_id, action, reason=""):
    membership = Membership.objects.select_for_update().get(pk=membership_id)
    allowed = {
        "suspend": ([Membership.Status.ACTIVE], Membership.Status.SUSPENDED),
        "exit": ([Membership.Status.ACTIVE, Membership.Status.SUSPENDED, Membership.Status.AWAITING_PAYMENT], Membership.Status.EXITED),
    }
    if action not in allowed or membership.status not in allowed[action][0]:
        raise InvalidTransition("This action is not allowed for the current status")
    membership.status = allowed[action][1]
    membership.reason = reason
    membership.save()
    emit(membership, "membership_" + action)
    return membership

@transaction.atomic
def apply_payment(membership_id, payment, purpose):
    membership = Membership.objects.select_for_update().get(pk=membership_id)
    required_status = Membership.Status.AWAITING_PAYMENT if purpose == "initial" else Membership.Status.ACTIVE
    if purpose not in ("initial", "renewal") or membership.status != required_status:
        raise InvalidTransition("Membership cannot accept this payment")
    expected = {"verified": True, "application_id": str(membership.application_id),
                "account_id": str(membership.account_id), "plan": membership.plan, "purpose": purpose}
    if any(payment.get(key) != value for key, value in expected.items()):
        raise InvalidTransition("Verified payment does not match this membership")
    if UsedPayment.objects.filter(payment_id=payment["id"]).exists():
        raise InvalidTransition("Payment already used")
    UsedPayment.objects.create(payment_id=payment["id"], membership=membership)
    today = timezone.localdate()
    start = max(today, membership.expires_on) if membership.expires_on else today
    membership.expires_on = add_months(start, {"monthly": 1, "quarterly": 3, "yearly": 12}[membership.plan])
    membership.status = Membership.Status.ACTIVE
    membership.save()
    emit(membership, "membership_" + purpose)
    return membership
