import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def resolve_closed_issues(apps, schema_editor):
    GymIssue = apps.get_model("accounts", "GymIssue")
    GymIssue.objects.filter(status="closed", category="equipment").update(status="repaired")
    GymIssue.objects.filter(status="closed").update(status="resolved")


def restore_closed_issues(apps, schema_editor):
    GymIssue = apps.get_model("accounts", "GymIssue")
    GymIssue.objects.filter(status__in=("resolved", "repaired")).update(status="closed")


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0002_gymissue_checkin"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="gymissue",
            name="equipment_name",
            field=models.CharField(blank=True, max_length=120),
        ),
        migrations.AddField(
            model_name="gymissue",
            name="affected_page",
            field=models.TextField(blank=True, max_length=1000),
        ),
        migrations.RunPython(resolve_closed_issues, restore_closed_issues),
        migrations.AlterField(
            model_name="gymissue",
            name="status",
            field=models.CharField(
                choices=[
                    ("open", "Open"),
                    ("reviewing", "In review"),
                    ("resolved", "Resolved"),
                    ("under_maintenance", "Under maintenance"),
                    ("repaired", "Repaired"),
                ],
                default="open",
                max_length=20,
            ),
        ),
        migrations.CreateModel(
            name="IssueStatusChange",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("from_status", models.CharField(choices=[("open", "Open"), ("reviewing", "In review"), ("resolved", "Resolved"), ("under_maintenance", "Under maintenance"), ("repaired", "Repaired")], max_length=20)),
                ("to_status", models.CharField(choices=[("open", "Open"), ("reviewing", "In review"), ("resolved", "Resolved"), ("under_maintenance", "Under maintenance"), ("repaired", "Repaired")], max_length=20)),
                ("changed_at", models.DateTimeField(auto_now_add=True)),
                ("changed_by", models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, to=settings.AUTH_USER_MODEL)),
                ("issue", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="status_changes", to="accounts.gymissue")),
            ],
            options={"ordering": ("-changed_at", "-pk")},
        ),
    ]
