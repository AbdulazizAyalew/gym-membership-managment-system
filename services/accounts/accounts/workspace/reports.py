from datetime import date, datetime, time, timedelta, timezone as dt_timezone
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from django import forms
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import DatabaseError
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from ..approval_client import ApprovalUnavailable, membership_list
from ..models import CheckIn, User
from .report_pdf import DATE_FILTER_RULE, EXPIRED_STATUS_RULE, render_membership_report_pdf

GYM_TZ = ZoneInfo("Africa/Addis_Ababa")
WEEKDAY_SHORT = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
WEEKDAY_FULL = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
HOURS = tuple(range(24))

PLAN_CHOICES = (
    ("", "All plans"),
    ("monthly", "Monthly"),
    ("quarterly", "Quarterly"),
    ("yearly", "Yearly"),
)
STATUS_CHOICES = (
    ("", "All statuses"),
    ("active", "Active"),
    ("suspended", "Suspended"),
    ("expired", "Expired"),
    ("exited", "Exited"),
    ("awaiting_payment", "Awaiting payment"),
    ("rejected", "Rejected"),
)
PLAN_LABELS = dict(PLAN_CHOICES)
STATUS_LABELS = dict(STATUS_CHOICES)


class ReportFilters(forms.Form):
    start = forms.DateField(required=False, label="From", widget=forms.DateInput(attrs={"type": "date"}))
    end = forms.DateField(required=False, label="To", widget=forms.DateInput(attrs={"type": "date"}))
    plan = forms.ChoiceField(required=False, choices=PLAN_CHOICES)
    status = forms.ChoiceField(required=False, label="Membership status", choices=STATUS_CHOICES)

    def clean(self):
        cleaned = super().clean()
        start, end = cleaned.get("start"), cleaned.get("end")
        if start and end and start > end:
            self.add_error("end", "Choose an end date on or after the start date.")
        return cleaned


def _parse_filters(query_params):
    if query_params:
        form = ReportFilters(query_params)
        if not form.is_valid():
            return form, False, {"start": None, "end": None, "plan": "", "status": ""}
        return form, True, form.cleaned_data
    return ReportFilters(), True, {"start": None, "end": None, "plan": "", "status": ""}


def _parse_expires_on(raw_value):
    if raw_value in (None, ""):
        return None
    if isinstance(raw_value, date) and not isinstance(raw_value, datetime):
        return raw_value
    if isinstance(raw_value, str):
        try:
            return date.fromisoformat(raw_value)
        except ValueError as exc:
            raise ApprovalUnavailable() from exc
    raise ApprovalUnavailable()


def effective_status(raw_status, expires_on, today):
    if raw_status == "active" and expires_on is not None and expires_on <= today:
        return "expired"
    return raw_status


def filter_memberships(records, criteria, today=None):
    if today is None:
        today = timezone.localtime(timezone.now(), GYM_TZ).date()
    start = criteria.get("start")
    end = criteria.get("end")
    selected_plan = criteria.get("plan") or ""
    selected_status = criteria.get("status") or ""

    rows = []
    for record in records:
        plan = record.get("plan") or ""
        raw_status = record.get("status") or ""
        expires_on = _parse_expires_on(record.get("expires_on"))
        status = effective_status(raw_status, expires_on, today)

        if selected_plan and plan != selected_plan:
            continue
        if selected_status and status != selected_status:
            continue
        if (start or end) and expires_on is None:
            continue
        if start and expires_on < start:
            continue
        if end and expires_on > end:
            continue

        rows.append({
            "id": str(record.get("id") or ""),
            "full_name": str(record.get("full_name") or ""),
            "plan": plan,
            "plan_label": PLAN_LABELS.get(plan, plan.replace("_", " ").title() or "Unknown"),
            "raw_status": raw_status,
            "status": status,
            "status_label": STATUS_LABELS.get(status, status.replace("_", " ").title() or "Unknown"),
            "derived_expired": raw_status == "active" and status == "expired",
            "expires_on": expires_on,
            "expires_on_display": expires_on.isoformat() if expires_on else "None",
        })

    rows.sort(key=lambda row: (row["full_name"].lower(), row["expires_on"] is None, row["expires_on"] or date.max, row["id"]))
    return rows


def criteria_summary(criteria):
    start = criteria.get("start")
    end = criteria.get("end")
    if start and end:
        date_range = f"{start.isoformat()} to {end.isoformat()} (inclusive)"
    elif start:
        date_range = f"From {start.isoformat()} onward (inclusive)"
    elif end:
        date_range = f"Up to {end.isoformat()} (inclusive)"
    else:
        date_range = "All dates"

    return {
        "date_range": date_range,
        "plan": PLAN_LABELS.get(criteria.get("plan") or "", "All plans"),
        "status": STATUS_LABELS.get(criteria.get("status") or "", "All statuses"),
        "date_filter_rule": DATE_FILTER_RULE,
        "expired_status_rule": EXPIRED_STATUS_RULE,
    }


def _export_query(criteria):
    params = {}
    if criteria.get("start"):
        params["start"] = criteria["start"].isoformat()
    if criteria.get("end"):
        params["end"] = criteria["end"].isoformat()
    if criteria.get("plan"):
        params["plan"] = criteria["plan"]
    if criteria.get("status"):
        params["status"] = criteria["status"]
    return urlencode(params)


def _heat_level(count, max_count):
    if count <= 0 or max_count <= 0:
        return 0
    ratio = count / max_count
    if ratio <= 0.25:
        return 1
    if ratio <= 0.50:
        return 2
    if ratio <= 0.75:
        return 3
    return 4


def _visit_word(count):
    return "visit" if count == 1 else "visits"


def build_usage_heatmap(start=None, end=None, tz=GYM_TZ):
    qs = CheckIn.objects.all()
    if start:
        start_dt = datetime.combine(start, time.min, tzinfo=tz)
        qs = qs.filter(checked_in_at__gte=start_dt)
    if end:
        end_exclusive = datetime.combine(end + timedelta(days=1), time.min, tzinfo=tz)
        qs = qs.filter(checked_in_at__lt=end_exclusive)

    matrix = [[0] * 24 for _ in range(7)]
    total_visits = 0
    for checked_in_at in qs.values_list("checked_in_at", flat=True):
        if timezone.is_naive(checked_in_at):
            local_dt = timezone.make_aware(checked_in_at, dt_timezone.utc).astimezone(tz)
        else:
            local_dt = checked_in_at.astimezone(tz)
        matrix[local_dt.weekday()][local_dt.hour] += 1
        total_visits += 1

    max_cell = max((count for row in matrix for count in row), default=0)
    weekday_rows = []
    weekday_totals = []
    for day_idx in range(7):
        day_counts = matrix[day_idx]
        day_total = sum(day_counts)
        weekday_totals.append({"label": WEEKDAY_FULL[day_idx], "short": WEEKDAY_SHORT[day_idx], "count": day_total})
        cells = [
            {
                "hour": hour,
                "count": count,
                "level": _heat_level(count, max_cell),
                "title": f"{WEEKDAY_FULL[day_idx]} {hour:02d}:00-{hour:02d}:59: {count} {_visit_word(count)}",
            }
            for hour, count in enumerate(day_counts)
        ]
        weekday_rows.append({
            "label": WEEKDAY_SHORT[day_idx],
            "full_label": WEEKDAY_FULL[day_idx],
            "cells": cells,
            "total": day_total,
        })

    hour_totals = [
        {"hour": hour, "label": f"{hour:02d}:00-{hour:02d}:59", "short": f"{hour:02d}", "count": sum(matrix[d][hour] for d in range(7))}
        for hour in HOURS
    ]

    max_weekday = max((item["count"] for item in weekday_totals), default=0)
    max_hour = max((item["count"] for item in hour_totals), default=0)
    busiest_weekdays = (
        [item for item in weekday_totals if item["count"] == max_weekday]
        if total_visits > 0
        else []
    )
    busiest_hours = (
        [item for item in hour_totals if item["count"] == max_hour]
        if total_visits > 0
        else []
    )

    return {
        "hours": [f"{hour:02d}" for hour in HOURS],
        "rows": weekday_rows,
        "hour_totals": hour_totals,
        "total_visits": total_visits,
        "max_cell": max_cell,
        "busiest_weekdays": busiest_weekdays,
        "busiest_hours": busiest_hours,
        "busiest_weekday_count": max_weekday,
        "busiest_hour_count": max_hour,
    }


def _load_memberships(request, criteria):
    records = membership_list(request.session.session_key)
    today = timezone.localtime(timezone.now(), GYM_TZ).date()
    return filter_memberships(records, criteria, today=today)


@login_required
@require_GET
@never_cache
def reports(request):
    if request.user.role != User.Role.ADMIN:
        raise PermissionDenied

    form, filters_valid, criteria = _parse_filters(request.GET)
    summary = criteria_summary(criteria)
    memberships = []
    memberships_unavailable = False
    usage = None
    attendance_unavailable = False

    if filters_valid:
        try:
            memberships = _load_memberships(request, criteria)
        except ApprovalUnavailable:
            memberships_unavailable = True

        try:
            usage = build_usage_heatmap(start=criteria.get("start"), end=criteria.get("end"))
        except DatabaseError:
            attendance_unavailable = True

    return render(request, "workspace/reports.html", {
        "component": "reports",
        "page_title": "Reports",
        "is_admin": True,
        "filters": form,
        "filters_valid": filters_valid,
        "criteria_summary": summary,
        "export_query": _export_query(criteria) if filters_valid else "",
        "memberships": memberships,
        "membership_count": len(memberships),
        "memberships_unavailable": memberships_unavailable,
        "usage": usage,
        "attendance_unavailable": attendance_unavailable,
    }, status=200 if filters_valid else 400)


@login_required
@require_GET
@never_cache
def export_pdf(request):
    if request.user.role != User.Role.ADMIN:
        raise PermissionDenied

    form, filters_valid, criteria = _parse_filters(request.GET)
    if not filters_valid:
        return HttpResponse(
            "Invalid report filters. Fix the selected criteria and try again.",
            status=400,
            content_type="text/plain; charset=utf-8",
        )

    try:
        rows = _load_memberships(request, criteria)
    except ApprovalUnavailable:
        return HttpResponse(
            "Membership data is currently unavailable. Try again shortly.",
            status=503,
            content_type="text/plain; charset=utf-8",
        )

    generated_at = timezone.localtime(timezone.now(), GYM_TZ)
    pdf_bytes = render_membership_report_pdf(rows, criteria_summary(criteria), generated_at)
    response = HttpResponse(pdf_bytes, content_type="application/pdf")
    response["Content-Disposition"] = 'attachment; filename="membership-report.pdf"'
    response["Cache-Control"] = "private, no-store"
    return response
