from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from ..models import GymIssue, User


class IssueForm(forms.ModelForm):
    class Meta:
        model = GymIssue
        fields = ("category", "subject", "description")
        widgets = {"description": forms.Textarea(attrs={"rows": 4})}


class IssueStatusForm(forms.Form):
    status = forms.ChoiceField(choices=GymIssue.Status.choices)


@login_required
@require_http_methods(["GET", "POST"])
def issues(request):
    is_admin = request.user.role == User.Role.ADMIN
    form = IssueForm(request.POST if request.method == "POST" else None)
    if request.method == "POST":
        if is_admin:
            raise PermissionDenied
        if form.is_valid():
            issue = form.save(commit=False)
            issue.reporter = request.user
            issue.save()
            messages.success(request, "Report submitted.")
            return redirect("issues")
    records = GymIssue.objects.all() if is_admin else GymIssue.objects.filter(reporter=request.user)
    pages = Paginator(records, 15)
    return render(request, "workspace/issues.html", {
        "component": "issues", "page_title": "Issues", "is_admin": is_admin,
        "issue_form": form, "issue_page": pages.get_page(request.GET.get("page")),
        "statuses": GymIssue.Status.choices,
    }, status=400 if request.method == "POST" else 200)


@login_required
@require_POST
def update_issue(request, issue_id):
    if request.user.role != User.Role.ADMIN:
        raise PermissionDenied
    issue = get_object_or_404(GymIssue, pk=issue_id)
    form = IssueStatusForm(request.POST)
    if form.is_valid():
        issue.status = form.cleaned_data["status"]
        issue.save(update_fields=["status"])
        messages.success(request, "Issue status updated.")
    else:
        messages.error(request, "Choose a valid issue status.")
    return redirect("issues")
