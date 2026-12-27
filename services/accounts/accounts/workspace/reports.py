from django import forms
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import render
from django.views.decorators.http import require_GET

from ..models import User


class ReportFilters(forms.Form):
    start = forms.DateField(required=False, label="From", widget=forms.DateInput(attrs={"type": "date"}))
    end = forms.DateField(required=False, label="To", widget=forms.DateInput(attrs={"type": "date"}))
    plan = forms.ChoiceField(required=False, choices=[
        ("", "All plans"), ("monthly", "Monthly"), ("quarterly", "Quarterly"), ("yearly", "Yearly"),
    ])
    status = forms.ChoiceField(required=False, label="Membership status", choices=[
        ("", "All statuses"), ("active", "Active"), ("suspended", "Suspended"),
        ("expired", "Expired"), ("exited", "Exited"),
        ("awaiting_payment", "Awaiting payment"), ("rejected", "Rejected"),
    ])

    def clean(self):
        cleaned = super().clean()
        start, end = cleaned.get("start"), cleaned.get("end")
        if start and end and start > end:
            self.add_error("end", "Choose an end date on or after the start date.")
        return cleaned


@login_required
@require_GET
def reports(request):
    if request.user.role != User.Role.ADMIN:
        raise PermissionDenied
    return render(request, "workspace/reports.html", {
        "component": "reports", "page_title": "Reports", "is_admin": True,
        "filters": ReportFilters(request.GET or None),
    })
