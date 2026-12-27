from django.db import migrations, models


def close_existing_visits(apps, schema_editor):
    # Visits recorded before checkout existed have no known checkout time. Close them at
    # their check-in time so they don't count towards occupancy or block the next check-in.
    CheckIn = apps.get_model("accounts", "CheckIn")
    CheckIn.objects.filter(checked_out_at=None).update(checked_out_at=models.F("checked_in_at"))


class Migration(migrations.Migration):
    dependencies = [("accounts", "0003_issue_details_and_status_history")]

    operations = [
        migrations.AddField(
            model_name="checkin",
            name="checked_out_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.RunPython(close_existing_visits, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name="checkin",
            constraint=models.UniqueConstraint(
                condition=models.Q(("checked_out_at__isnull", True)),
                fields=("member",),
                name="one_open_visit_per_member",
            ),
        ),
    ]
