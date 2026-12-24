import uuid
from django.http import JsonResponse, HttpResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET, require_POST
from django.utils import timezone
from django.db import IntegrityError
from accounts_client import current_identity, AccountsUnavailable
from . import clients, services
from .models import Membership

def caller(request):
    session = request.COOKIES.get("sessionid", "")
    return current_identity("sessionid=" + session) if session else None

def admin_action(function):
    def wrapped(request, *args, **kwargs):
        try:
            user = caller(request)
            if not user:
                return JsonResponse({"error": "authentication_required"}, status=401)
            if user["role"] != "admin":
                return JsonResponse({"error": "admin_required"}, status=403)
            return function(request, user, *args, **kwargs)
        except (AccountsUnavailable, clients.DependencyUnavailable):
            return JsonResponse({"error": "dependency_unavailable"}, status=503)
        except Membership.DoesNotExist:
            return JsonResponse({"error": "not_found"}, status=404)
        except (services.InvalidTransition, IntegrityError) as exc:
            return JsonResponse({"error": "invalid_transition"}, status=409)
        except (ValueError, KeyError, TypeError):
            return JsonResponse({"error": "invalid_input"}, status=400)
    return wrapped

@require_POST
@admin_action
def review(request, user, application_id=None):
    application_id = application_id or uuid.UUID(request.POST.get("application_id", ""))
    reason = request.POST.get("reason", "").strip()
    if len(reason) > 300:
        return JsonResponse({"error": "reason_too_long"}, status=400)
    application = clients.application_details(application_id, "sessionid=" + request.COOKIES["sessionid"])
    membership = services.review(application, user["id"], request.POST.get("decision"), reason)
    return JsonResponse({"id": str(membership.id), "status": membership.status}, status=201)

@require_POST
@admin_action
def action(request, user, membership_id):
    action = request.POST.get("action")
    if action in ("activate", "renew"):
        payment_id = uuid.UUID(request.POST.get("payment_id", ""))
        payment = clients.verified_payment(payment_id)
        if payment.get("id") != str(payment_id):
            return JsonResponse({"error": "payment_reference_mismatch"}, status=409)
        membership = services.apply_payment(membership_id, payment, "initial" if action == "activate" else "renewal")
    else:
        reason = request.POST.get("reason", "").strip()
        if len(reason) > 300:
            return JsonResponse({"error": "reason_too_long"}, status=400)
        membership = services.change_status(membership_id, action, reason)
    return JsonResponse({"id": str(membership.id), "status": membership.status, "expires_on": membership.expires_on})

@require_GET
def card(request):
    try:
        user = caller(request)
    except AccountsUnavailable:
        return JsonResponse({"error": "accounts_unavailable"}, status=503)
    if not user:
        return JsonResponse({"error": "authentication_required"}, status=401)
    membership = Membership.objects.filter(account_id=user["id"]).first()
    if not membership:
        return JsonResponse({"error": "not_found"}, status=404)
    valid = membership.status == "active" and membership.expires_on and membership.expires_on > timezone.localdate()
    return render(request, "approval/card.html", {"membership": membership, "valid": valid})

@require_GET
def qr_image(request):
    try:
        user = caller(request)
    except AccountsUnavailable:
        return JsonResponse({"error": "accounts_unavailable"}, status=503)
    if not user:
        return JsonResponse({"error": "authentication_required"}, status=401)
    membership = Membership.objects.filter(account_id=user["id"], status="active", expires_on__gt=timezone.localdate()).first()
    if not membership:
        return JsonResponse({"error": "active_membership_required"}, status=403)
    try:
        import qrcode
        from qrcode.image.svg import SvgPathImage
    except ImportError:
        return JsonResponse({"error": "qr_library_not_installed"}, status=503)
    # QR contains an opaque identifier, never names or payment details.
    image = qrcode.make(str(membership.qr_token), image_factory=SvgPathImage)
    return HttpResponse(image.to_string(), content_type="image/svg+xml")

@require_GET
@admin_action
def dashboard(request, user):
    return render(request, "approval/dashboard.html", {"memberships": Membership.objects.all().order_by("full_name")})
