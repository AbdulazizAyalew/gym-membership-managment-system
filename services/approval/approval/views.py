from config.ui import problem
import uuid
from django.http import JsonResponse, HttpResponse
from django.shortcuts import render, redirect
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST
from django.utils import timezone
from django.db import IntegrityError
from accounts_client import current_identity, AccountsUnavailable
from . import clients, services
from .models import Membership, UsedPayment
from .progress import membership_steps

def caller(request):
    session = request.COOKIES.get("sessionid", "")
    request.ui_identity = current_identity("sessionid=" + session) if session else None
    return request.ui_identity

def admin_action(function):
    def wrapped(request, *args, **kwargs):
        try:
            user = caller(request)
            request.ui_identity = user
            if not user:
                return problem(request, "authentication_required", 401)
            if user["role"] != "admin":
                return problem(request, "admin_required", 403)
            return function(request, user, *args, **kwargs)
        except AccountsUnavailable:
            return problem(request, "accounts_unavailable", 503)
        except clients.DependencyUnavailable:
            return problem(request, "dependency_unavailable", 503)
        except Membership.DoesNotExist:
            return problem(request, "not_found", 404)
        except (services.InvalidTransition, IntegrityError) as exc:
            return problem(request, "invalid_transition", 409)
        except (ValueError, KeyError, TypeError):
            return problem(request, "invalid_input", 400)
    return wrapped

@require_POST
@admin_action
def review(request, user, application_id=None):
    application_id = application_id or uuid.UUID(request.POST.get("application_id", ""))
    reason = request.POST.get("reason", "").strip()
    if len(reason) > 300:
        return problem(request, "reason_too_long", 400)
    application = clients.application_details(application_id, "sessionid=" + request.COOKIES["sessionid"])
    membership = services.review(application, user["id"], request.POST.get("decision"), reason)
    if request.POST.get("ui"):
        return redirect("dashboard")
    return JsonResponse({"id": str(membership.id), "status": membership.status}, status=201)

@require_POST
@admin_action
def action(request, user, membership_id):
    action = request.POST.get("action")
    if action in ("activate", "renew"):
        payment_id = uuid.UUID(request.POST.get("payment_id", ""))
        payment = clients.verified_payment(payment_id)
        if payment.get("id") != str(payment_id):
            return problem(request, "payment_reference_mismatch", 409)
        membership = services.apply_payment(membership_id, payment, "initial" if action == "activate" else "renewal")
    else:
        reason = request.POST.get("reason", "").strip()
        if len(reason) > 300:
            return problem(request, "reason_too_long", 400)
        membership = services.change_status(membership_id, action, reason)
    if request.POST.get("ui"):
        return redirect("dashboard")
    return JsonResponse({"id": str(membership.id), "status": membership.status, "expires_on": membership.expires_on})

@require_GET
@never_cache
def card(request):
    try:
        user = caller(request)
    except AccountsUnavailable:
        return problem(request, "accounts_unavailable", 503)
    if not user:
        return problem(request, "authentication_required", 401)
    if user["role"] != "member":
        return problem(request, "member_required", 403)
    membership = Membership.objects.filter(account_id=user["id"]).first()
    if not membership:
        try:
            application = clients.own_application("sessionid=" + request.COOKIES["sessionid"])
        except clients.DependencyUnavailable:
            return render(request, "approval/application_status.html", {"status_unavailable": True})
        return render(request, "approval/application_status.html", {
            "application": application,
            "progress_steps": membership_steps(application_submitted=application is not None),
        })
    verified_payment = None
    payment_status_unavailable = False
    if membership.status == Membership.Status.AWAITING_PAYMENT:
        try:
            verified_payment = next((
                payment for payment in clients.verified_payments(membership.account_id)
                if payment["application_id"] == str(membership.application_id)
                and payment["purpose"] == "initial"
            ), None)
        except clients.DependencyUnavailable:
            payment_status_unavailable = True
    valid = membership.status == "active" and membership.expires_on and membership.expires_on > timezone.localdate()
    return render(request, "approval/card.html", {
        "membership": membership,
        "valid": valid,
        "verified_payment": verified_payment,
        "payment_status_unavailable": payment_status_unavailable,
        "progress_steps": membership_steps(
            membership=membership,
            payment_verified=verified_payment is not None,
            payment_status_unavailable=payment_status_unavailable,
        ),
    })

@require_GET
def qr_image(request):
    try:
        user = caller(request)
    except AccountsUnavailable:
        return problem(request, "accounts_unavailable", 503)
    if not user:
        return problem(request, "authentication_required", 401)
    if user["role"] != "member":
        return problem(request, "member_required", 403)
    membership = Membership.objects.filter(account_id=user["id"], status="active", expires_on__gt=timezone.localdate()).first()
    if not membership:
        return problem(request, "active_membership_required", 403)
    try:
        import qrcode
        from qrcode.image.svg import SvgPathFillImage
    except ImportError:
        return problem(request, "qr_library_not_installed", 503)
    # The filled background keeps a downloaded code scannable in dark image viewers.
    # QR contains an opaque identifier, never names or payment details.
    image = qrcode.make(str(membership.qr_token), image_factory=SvgPathFillImage)
    response = HttpResponse(image.to_string(), content_type="image/svg+xml")
    response["Cache-Control"] = "private, no-store"
    if request.GET.get("download") == "1":
        response["Content-Disposition"] = 'attachment; filename="gym-membership-qr.svg"'
    return response

@require_GET
@admin_action
def dashboard(request, user):
    memberships = list(Membership.objects.all().order_by("full_name"))
    reviewed = {str(m.application_id) for m in memberships}
    used = {str(payment_id) for payment_id in UsedPayment.objects.values_list("payment_id", flat=True)}
    applications_error = False
    try:
        applications = [a for a in clients.application_list("sessionid=" + request.COOKIES.get("sessionid", "")) if a["id"] not in reviewed]
    except clients.DependencyUnavailable:
        applications = []
        applications_error = True
    payments_available = True
    for membership in memberships:
        membership.payment_choices = []
        membership.payments_error = False
        if membership.status in ("awaiting_payment", "active"):
            if not payments_available:
                membership.payments_error = True
                continue
            try:
                membership.payment_choices = [p for p in clients.verified_payments(membership.account_id)
                    if p["application_id"] == str(membership.application_id) and p["id"] not in used
                    and p["purpose"] == ("initial" if membership.status == "awaiting_payment" else "renewal")]
            except clients.DependencyUnavailable:
                payments_available = False
                membership.payments_error = True
    return render(request, "approval/dashboard.html", {"memberships": memberships,
        "applications": applications, "applications_error": applications_error})

@require_GET
def own_membership(request):
    try:
        user = caller(request)
    except AccountsUnavailable:
        return problem(request, "accounts_unavailable", 503)
    if not user:
        return problem(request, "authentication_required", 401)
    membership = Membership.objects.filter(account_id=user["id"]).first()
    if not membership:
        return problem(request, "not_found", 404)
    return JsonResponse({"id": str(membership.id), "application_id": str(membership.application_id),
        "account_id": str(membership.account_id), "full_name": membership.full_name, "plan": membership.plan, "status": membership.status,
        "used_payment_ids": [str(pk) for pk in UsedPayment.objects.filter(membership=membership).values_list("payment_id", flat=True)],
        "qr_available": bool(membership.status == "active" and membership.expires_on and membership.expires_on > timezone.localdate())})


@require_GET
@never_cache
@admin_action
def memberships(request, user):
    today = timezone.localdate()
    records = [
        {
            "id": str(membership.id),
            "application_id": str(membership.application_id),
            "account_id": str(membership.account_id),
            "full_name": membership.full_name,
            "plan": membership.plan,
            "status": membership.status,
            "expires_on": membership.expires_on.isoformat() if membership.expires_on else None,
            "effective_status": (
                "expired"
                if membership.status == Membership.Status.ACTIVE
                and membership.expires_on
                and membership.expires_on <= today
                else membership.status
            ),
        }
        for membership in Membership.objects.order_by("full_name", "id")
    ]
    return JsonResponse({"memberships": records}, headers={"Cache-Control": "private, no-store"})


@require_GET
def check_in_membership(request):
    try:
        user = caller(request)
    except AccountsUnavailable:
        return problem(request, "accounts_unavailable", 503)
    if not user:
        return problem(request, "authentication_required", 401)
    if user["role"] != "admin":
        return problem(request, "admin_required", 403)
    try:
        token = uuid.UUID(request.headers.get("X-Membership-Code", ""))
    except ValueError:
        return problem(request, "not_found", 404)
    membership = Membership.objects.filter(qr_token=token, status="active", expires_on__gt=timezone.localdate()).first()
    if not membership:
        return problem(request, "not_found", 404)
    return JsonResponse({"account_id": str(membership.account_id)}, headers={"Cache-Control": "no-store"})
