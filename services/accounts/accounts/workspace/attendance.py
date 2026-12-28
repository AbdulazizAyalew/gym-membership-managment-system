from datetime import timedelta
import uuid

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models.functions import TruncWeek
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.formats import date_format
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from ..approval_client import ApprovalUnavailable, membership_data
from ..models import CheckIn, User


class CheckInForm(forms.Form):
    membership_code = forms.UUIDField(label="Membership code", widget=forms.TextInput(attrs={
        "autocomplete": "off", "autocapitalize": "none", "spellcheck": "false",
    }))


def current_occupancy():
    return CheckIn.objects.filter(checked_out_at__isnull=True).count()


@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def attendance(request):
    is_admin = request.user.role == User.Role.ADMIN
    context = {
        "component": "attendance", "page_title": "Attendance", "is_admin": is_admin,
        "occupancy": current_occupancy(),
    }
    session = request.session.session_key
    if is_admin:
        form = CheckInForm(request.POST if request.method == "POST" else None)
        if request.method == "POST" and form.is_valid():
            try:
                membership = membership_data(session, code=form.cleaned_data["membership_code"])
            except ApprovalUnavailable:
                form.add_error(None, "Membership verification is unavailable. Try again shortly.")
                return render(request, "workspace/attendance.html", {**context, "scan_form": form}, status=503)
            member_id = membership.get("account_id") if membership else None
            if not record_check_in(request, member_id):
                form.add_error(None, "This code does not belong to an active, unexpired membership.")
            else:
                return redirect("attendance")
        context["scan_form"] = form
        # Offered once, straight after a scan finds that the member is already checked in.
        context["scanned_visit"] = CheckIn.objects.select_related("member").filter(
            pk=request.session.pop("scanned_visit", None), checked_out_at__isnull=True,
        ).first()
    else:
        if request.method == "POST":
            raise PermissionDenied
        try:
            membership = membership_data(session)
            context["qr_available"] = bool(membership and membership.get("qr_available"))
        except ApprovalUnavailable:
            context["qr_unavailable"] = True
        visits = CheckIn.objects.filter(member=request.user)
        context["visits"] = visits.order_by("-checked_in_at")[:10]
        context["open_visit"] = visits.filter(checked_out_at__isnull=True).first()
        context["tenth_visit"] = visits.count() >= 10
        weeks = visits.annotate(week=TruncWeek("checked_in_at")).values_list("week", flat=True).order_by("week").distinct()
        context["three_week_streak"] = has_three_week_streak(weeks)
    return render(request, "workspace/attendance.html", context, status=400 if request.method == "POST" else 200)


@login_required
@require_POST
def check_out(request, visit_id):
    if request.user.role != User.Role.MEMBER:
        raise PermissionDenied
    # One conditional update, so a repeated submit cannot overwrite the first checkout time.
    # Membership isn't checked: a member whose plan has just expired must still be able to leave.
    closed = CheckIn.objects.filter(
        pk=visit_id, member=request.user, checked_out_at__isnull=True,
    ).update(checked_out_at=timezone.now())
    if closed:
        messages.success(request, "You’re checked out. See you next time.")
    else:
        messages.info(request, "That visit is no longer available for checkout.")
    return redirect("attendance")


@login_required
@require_POST
def admin_check_out(request, visit_id):
    """Close the scanned visit for a member who forgot to check out."""
    if request.user.role != User.Role.ADMIN:
        raise PermissionDenied
    # The visit is named explicitly so an old page cannot close a newer visit.
    visit = get_object_or_404(CheckIn.objects.select_related("member"), pk=visit_id)
    name = visit.member.get_full_name() or visit.member.email
    if CheckIn.objects.filter(pk=visit.pk, checked_out_at__isnull=True).update(checked_out_at=timezone.now()):
        messages.success(request, f"{name} is checked out.")
    else:
        messages.info(request, f"{name} had already checked out of that visit.")
    return redirect("attendance")


@require_GET
@never_cache
def occupancy(request):
    """Current count for the Attendance page to poll. Never includes who is checked in."""
    if not request.user.is_authenticated:
        return JsonResponse({"error": "authentication_required"}, status=401)
    return JsonResponse({"occupancy": current_occupancy()})


def has_three_week_streak(weeks):
    previous_week = None
    consecutive = 0
    for week in weeks:
        current_week = week.date()
        if previous_week and current_week - previous_week == timedelta(weeks=1):
            consecutive += 1
        else:
            consecutive = 1
        if consecutive >= 3:
            return True
        previous_week = current_week
    return False


def record_check_in(request, member_id):
    if not member_id:
        return False
    try:
        member_id = uuid.UUID(member_id)
    except (ValueError, TypeError, AttributeError):
        return False
    with transaction.atomic():
        # Lock the member row so simultaneous scans cannot both create a visit.
        member = User.objects.select_for_update().filter(
            pk=member_id, role=User.Role.MEMBER, is_active=True,
        ).first()
        if not member:
            return False
        name = member.get_full_name() or member.email
        visit, created = CheckIn.objects.get_or_create(member=member, checked_out_at=None)
        if created:
            messages.success(request, f"{name} is checked in.")
        else:
            request.session["scanned_visit"] = visit.pk
            since = date_format(timezone.localtime(visit.checked_in_at), "j M Y, H:i")
            messages.warning(
                request, f"{name} is already checked in since {since}. No new visit was recorded.",
            )
    return True
