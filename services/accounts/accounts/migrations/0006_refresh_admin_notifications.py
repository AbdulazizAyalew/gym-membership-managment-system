import re
from uuid import NAMESPACE_URL, uuid5

from django.db import migrations


APPLICATION_MESSAGE = re.compile(r"^(.+) · (Monthly|Quarterly|Yearly) plan\. Application ", re.DOTALL)


def refresh_admin_notifications(apps, schema_editor):
    Notification = apps.get_model("accounts", "Notification")
    User = apps.get_model("accounts", "User")
    GymIssue = apps.get_model("accounts", "GymIssue")
    alias = schema_editor.connection.alias
    notices = Notification.objects.using(alias)

    old_applications = notices.filter(
        recipient_role="admin", kind="application_submitted", title="Application submitted",
    )
    for notice in old_applications.iterator():
        match = APPLICATION_MESSAGE.match(notice.message)
        if not match:
            continue
        name, plan = match.groups()
        suffix = f" applied for a {plan.lower()} subscription"
        limit = 150 - len(suffix)
        if len(name) > limit:
            name = name[:limit - 1].rstrip() + "…"
        notices.filter(pk=notice.pk).update(title=name + suffix)

    admin_ids = list(User.objects.using(alias).filter(role="admin", is_active=True).values_list("pk", flat=True))
    for issue in GymIssue.objects.using(alias).select_related("reporter").iterator():
        title = f"New report: {issue.subject}"
        # Earlier live alerts had random event IDs. Match their original submission timestamp.
        existing_admins = set(notices.filter(
            recipient_role="admin", kind="issue_submitted", created_at=issue.created_at, title=title,
        ).values_list("recipient_id", flat=True))
        event_id = uuid5(NAMESPACE_URL, f"gym-membership:issue:{issue.pk}:submitted")
        reporter = f"{issue.reporter.first_name} {issue.reporter.last_name}".strip() or issue.reporter.email
        message = f"{reporter} submitted a report of type {issue.get_category_display()}.\n\n{issue.description}"
        notices.bulk_create([
            Notification(
                recipient_id=admin_id, recipient_role="admin", event_id=event_id,
                kind="issue_submitted", title=title, message=message, created_at=issue.created_at,
                email_status="cancelled", next_attempt_at=None,
            )
            for admin_id in admin_ids if admin_id not in existing_admins
        ], ignore_conflicts=True)


class Migration(migrations.Migration):
    dependencies = [("accounts", "0005_checkin_checkout")]
    operations = [migrations.RunPython(refresh_admin_notifications, migrations.RunPython.noop)]
