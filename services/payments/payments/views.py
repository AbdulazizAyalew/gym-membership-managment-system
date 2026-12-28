from config.ui import problem
from datetime import date
import os
import secrets
import uuid
from functools import wraps
from django.db import IntegrityError
from django.db.models import Count, Sum
from django.http import JsonResponse
from django.shortcuts import render, redirect
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST
from accounts_client import current_identity, AccountsUnavailable
from . import clients, services
from .adapters import ProviderUnavailable
from .models import Payment


def member_only(function):
    @wraps(function)
    def wrapped(request, *args, **kwargs):
        try:
            session = request.COOKIES.get("sessionid", "")
            user = current_identity("sessionid=" + session) if session else None
            request.ui_identity = user
            if not user:
                return problem(request, "authentication_required", 401)
            if user["role"] != "member":
                return problem(request, "member_required", 403)
            return function(request, user, *args, **kwargs)
        except AccountsUnavailable:
            return problem(request, "accounts_unavailable", 503)
        except clients.ApprovalUnavailable:
            return problem(request, "dependency_unavailable", 503)
        except ProviderUnavailable:
            return problem(request, "provider_unavailable_retry_later", 503)
        except Payment.DoesNotExist:
            return problem(request, "not_found", 404)
        except (services.InvalidPayment, IntegrityError):
            return problem(request, "payment_conflict", 409)
        except (ValueError, KeyError, TypeError):
            return problem(request, "invalid_input", 400)
    return wrapped

def owned_payment(user, payment_id):
    return Payment.objects.get(pk=payment_id, account_id=user["id"])

@require_GET
@never_cache
@member_only
def home(request, user):
    approval_unavailable = False
    try:
        membership = clients.own_membership(request.COOKIES["sessionid"])
    except clients.ApprovalUnavailable:
        membership = None
        approval_unavailable = True
    eligible = bool(membership and membership.get("status") in ("awaiting_payment", "active"))
    purpose = "renewal" if eligible and membership["status"] == "active" else "initial"
    outstanding = services.outstanding_payment(user["id"], membership, purpose) if eligible else None
    return render(request, "payments/home.html", {"plans": services.plan_prices(), "request_id": uuid.uuid4(), "eligible": eligible, "membership": membership, "chapa_enabled": os.getenv("PAYMENT_PROVIDER", "mock") == "chapa",
        "payments": Payment.objects.filter(account_id=user["id"]).order_by("-created_at"),
        "approval_unavailable": approval_unavailable, "outstanding": outstanding})

@require_POST
@member_only
def create(request, user):
    membership = clients.own_membership(request.COOKIES["sessionid"])
    if not membership:
        return problem(request, "membership_not_ready", 409)
    purpose = request.POST.get("purpose") or ("initial" if membership["status"] == "awaiting_payment" else "renewal")
    payment = services.create_payment(user, membership, purpose, uuid.UUID(request.POST.get("request_id", "")))
    if request.POST.get("checkout") == "1" and payment.provider == "chapa":
        payment = services.start_payment(payment.id, {"email": user["email"], "full_name": membership["full_name"]})
        return redirect(reverse("payment-detail", args=[payment.id]) + "?checkout=1")
    return redirect("payment-detail", payment_id=payment.id)

def payment_page(request, payment, *, check=False, redirect_on_success=False):
    check_message = None
    if check and payment.status != "verified":
        try:
            payment = services.verify_payment(payment.id)
        except services.VerificationNotConfirmed as exc:
            if exc.reason == "not_confirmed":
                check_message = "The provider hasn’t confirmed this order yet. If you’ve already paid, check the existing order again."
            else:
                check_message = "The provider reported a payment, but its details don’t match this order. Compare the merchant reference below with your Chapa dashboard before retrying."
        except ProviderUnavailable:
            check_message = "We couldn’t verify this payment right now. Try checking again shortly."
    if redirect_on_success and payment.status == "verified":
        return redirect("payment-detail", payment_id=payment.id)
    return render(request, "payments/detail.html", {"payment": payment, "check_message": check_message})


@require_GET
@never_cache
@member_only
def detail(request, user, payment_id):
    payment = owned_payment(user, payment_id)
    check = payment.provider == "chapa" and bool(payment.checkout_url) and request.GET.get("checkout") != "1"
    return payment_page(request, payment, check=check)

@require_POST
@member_only
def start(request, user, payment_id):
    existing = owned_payment(user, payment_id)
    membership = clients.own_membership(request.COOKIES["sessionid"])
    expected_status = "awaiting_payment" if existing.purpose == "initial" else "active"
    if not membership or membership.get("status") != expected_status or membership.get("application_id") != str(existing.application_id):
        return redirect("payment-detail", payment_id=existing.id)
    outstanding = services.outstanding_payment(user["id"], membership, existing.purpose)
    if outstanding is None or outstanding.id != existing.id:
        return redirect("payment-detail", payment_id=outstanding.id if outstanding else existing.id)
    payment = services.start_payment(payment_id, {"email": user["email"], "full_name": membership["full_name"]})
    if payment.provider == "chapa" and payment.status != "verified":
        return redirect(reverse("payment-detail", args=[payment.id]) + "?checkout=1")
    return redirect("payment-detail", payment_id=payment_id)

@require_POST
@member_only
def verify(request, user, payment_id):
    return payment_page(request, owned_payment(user, payment_id), check=True, redirect_on_success=True)

@require_POST
@member_only
def mock_complete(request, user, payment_id):
    payment = owned_payment(user, payment_id)
    if payment.provider != "mock" or os.getenv("PAYMENT_PROVIDER", "mock") != "mock":
        return problem(request, "mock_disabled", 403)
    Payment.objects.filter(pk=payment.id).update(mock_paid=True)
    services.verify_payment(payment.id)
    return redirect("payment-detail", payment_id=payment_id)

@require_GET
def verified(request, payment_id):
    expected = os.getenv("PAYMENTS_SERVICE_KEY", "")
    supplied = request.headers.get("X-Service-Key", "")
    if not expected or not secrets.compare_digest(expected, supplied):
        return problem(request, "forbidden", 403)
    payment = Payment.objects.filter(pk=payment_id, status="verified").first()
    if not payment:
        return problem(request, "verified_payment_not_found", 404)
    return JsonResponse({"id": str(payment.id), "verified": True, "account_id": str(payment.account_id),
        "application_id": str(payment.application_id), "plan": payment.plan, "purpose": payment.purpose,
        "amount": str(payment.amount), "currency": payment.currency, "provider": payment.provider})


@require_GET
def verified_list(request):
    expected = os.getenv("PAYMENTS_SERVICE_KEY", "")
    supplied = request.headers.get("X-Service-Key", "")
    if not expected or not secrets.compare_digest(expected, supplied):
        return problem(request, "forbidden", 403)
    try:
        account_id = uuid.UUID(request.GET.get("account_id", ""))
    except ValueError:
        return problem(request, "invalid_account_id", 400)
    payments = Payment.objects.filter(account_id=account_id, status="verified").order_by("-created_at")
    return JsonResponse({"payments": [{"id": str(p.id), "application_id": str(p.application_id),
        "purpose": p.purpose, "amount": str(p.amount), "currency": p.currency} for p in payments]})


@require_GET
@never_cache
def fee_summary(request):
    session = request.COOKIES.get("sessionid")
    try:
        user = current_identity(f"sessionid={session}") if session else None
    except AccountsUnavailable:
        return JsonResponse({"error": "accounts_unavailable"}, status=503)
    if not user:
        return JsonResponse({"error": "authentication_required"}, status=401)
    if user["role"] != "admin":
        return JsonResponse({"error": "admin_required"}, status=403)

    plan = request.GET.get("plan", "")
    try:
        start, end = (date.fromisoformat(request.GET[key]) if request.GET.get(key) else None
                      for key in ("start", "end"))
        if (start and end and start > end) or plan not in ("", "monthly", "quarterly", "yearly"):
            raise ValueError
    except ValueError:
        return JsonResponse({"error": "invalid_fee_filters"}, status=400)

    orders = Payment.objects.filter(status="verified", verified_at__isnull=False)
    if start:
        orders = orders.filter(verified_at__date__gte=start)
    if end:
        orders = orders.filter(verified_at__date__lte=end)
    if plan:
        orders = orders.filter(plan=plan)
    rows = orders.values("plan", "purpose", "provider", "currency").annotate(
        count=Count("id"), total=Sum("amount"),
    ).order_by("currency", "provider", "plan", "purpose")
    # SQLite can drop trailing zeros when summing DecimalField values.
    return JsonResponse({"fees": [{**row, "total": format(row["total"], ".2f")} for row in rows]})


@require_GET
def plans(request):
    prices = services.plan_prices()
    return JsonResponse({"plans": [
        {"code": code, "name": name, "months": months, "amount": str(prices[code]), "currency": "ETB"}
        for code, name, months in (("monthly", "Monthly", 1), ("quarterly", "Quarterly", 3), ("yearly", "Yearly", 12))
    ]})
