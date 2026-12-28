from uuid import uuid4

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from ..models import GymIssue, IssueStatusChange, Notification, User


class IssueForm(forms.ModelForm):
    class Meta:
        model = GymIssue
        fields = ("category", "subject", "equipment_name", "affected_page", "description")
        widgets = {"description": forms.Textarea(attrs={"rows": 4})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].label = "Report type"
        self.fields["subject"].label = "Summary"
        self.fields["equipment_name"].label = "Equipment"
        self.fields["equipment_name"].help_text = "Required for equipment issues."
        self.fields["affected_page"].label = "Affected page or steps to reproduce"
        self.fields["affected_page"].help_text = "Required for website issues."
        self.fields["affected_page"].widget = forms.Textarea(attrs={"rows": 2})
        category = self.data.get("category", self.initial.get("category"))
        self.fields["description"].label = {
            GymIssue.Category.WEBSITE: "Problem and steps to reproduce",
            GymIssue.Category.EQUIPMENT: "Describe what's broken",
            GymIssue.Category.RECOMMENDATION: "Describe your recommendation",
        }.get(category, "Description")

    def clean(self):
        cleaned = super().clean()
        category = cleaned.get("category")
        if category == GymIssue.Category.EQUIPMENT and not cleaned.get("equipment_name", "").strip():
            self.add_error("equipment_name", "Identify the equipment.")
        if category == GymIssue.Category.WEBSITE and not cleaned.get("affected_page", "").strip():
            self.add_error("affected_page", "Include the affected page or steps to reproduce the problem.")
        if category != GymIssue.Category.EQUIPMENT:
            cleaned["equipment_name"] = ""
        if category != GymIssue.Category.WEBSITE:
            cleaned["affected_page"] = ""
        return cleaned


class IssueStatusForm(forms.Form):
    status = forms.ChoiceField(choices=())

    def __init__(self, *args, category, **kwargs):
        super().__init__(*args, **kwargs)
        if category == GymIssue.Category.EQUIPMENT:
            self.fields["status"].choices = (
                (GymIssue.Status.UNDER_MAINTENANCE, GymIssue.Status.UNDER_MAINTENANCE.label),
                (GymIssue.Status.REPAIRED, GymIssue.Status.REPAIRED.label),
            )
        else:
            self.fields["status"].choices = (
                (GymIssue.Status.OPEN, GymIssue.Status.OPEN.label),
                (GymIssue.Status.REVIEWING, GymIssue.Status.REVIEWING.label),
                (GymIssue.Status.RESOLVED, GymIssue.Status.RESOLVED.label),
            )


class IssueFilters(forms.Form):
    category = forms.ChoiceField(
        required=False,
        label="Type",
        choices=(("", "All types"), *GymIssue.Category.choices),
    )
    status = forms.ChoiceField(
        required=False,
        choices=(("", "All statuses"), *GymIssue.Status.choices),
    )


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
            with transaction.atomic():
                issue.save()
                event_id = uuid4()
                reporter = request.user.get_full_name() or request.user.email
                admins = User.objects.filter(role=User.Role.ADMIN, is_active=True).values_list("pk", flat=True)
                Notification.objects.bulk_create([
                    Notification(
                        recipient_id=admin_id,
                        recipient_role=User.Role.ADMIN,
                        event_id=event_id,
                        kind="issue_submitted",
                        title=f"New report: {issue.subject}",
                        message=f"{reporter} submitted a report of type {issue.get_category_display()}.\n\n{issue.description}",
                        created_at=issue.created_at,
                        email_status=Notification.EmailStatus.CANCELLED,
                        next_attempt_at=None,
                    )
                    for admin_id in admins
                ])
            messages.success(request, "Report submitted.")
            return redirect("issues")
    records = (
        GymIssue.objects.all().select_related("reporter").prefetch_related("status_changes")
        if is_admin else GymIssue.objects.filter(reporter=request.user).prefetch_related("status_changes")
    )
    filters = IssueFilters(request.GET or None) if is_admin else None
    if is_admin and filters.is_valid():
        if filters.cleaned_data["category"]:
            records = records.filter(category=filters.cleaned_data["category"])
        if filters.cleaned_data["status"]:
            records = records.filter(status=filters.cleaned_data["status"])
    pages = Paginator(records, 15)
    return render(request, "workspace/issues.html", {
        "component": "issues", "page_title": "Issues", "is_admin": is_admin,
        "issue_form": form, "issue_page": pages.get_page(request.GET.get("page")),
        "filters": filters,
    }, status=400 if request.method == "POST" else 200)


@login_required
@require_POST
def update_issue(request, issue_id):
    if request.user.role != User.Role.ADMIN:
        raise PermissionDenied
    issue = get_object_or_404(GymIssue, pk=issue_id)
    form = IssueStatusForm(request.POST, category=issue.category)
    if form.is_valid():
        new_status = form.cleaned_data["status"]
        with transaction.atomic():
            issue = get_object_or_404(GymIssue.objects.select_for_update(), pk=issue_id)
            if issue.status != new_status:
                old_status = issue.status
                issue.status = new_status
                issue.save(update_fields=["status"])
                IssueStatusChange.objects.create(
                    issue=issue,
                    from_status=old_status,
                    to_status=new_status,
                    changed_by=request.user,
                )
                messages.success(request, "Issue status updated.")
            else:
                messages.info(request, "Issue already has that status.")
    else:
        messages.error(request, "Choose a valid issue status.")
    return redirect("issues")
