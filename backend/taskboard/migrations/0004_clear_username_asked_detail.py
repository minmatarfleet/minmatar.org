"""Clear "<site username> asked" from assigned tasks (#3458).

The row names the author's main character instead (tasks.asked_by).
"""

from django.db import migrations


def clear_username_details(apps, schema_editor):
    Task = apps.get_model("taskboard", "Task")
    rows = Task.objects.filter(
        kind="assigned", detail__endswith=" asked", created_by__isnull=False
    ).select_related("created_by")
    for task in rows.iterator():
        if task.detail == f"{task.created_by.username} asked":
            Task.objects.filter(pk=task.pk).update(detail="")


class Migration(migrations.Migration):

    dependencies = [
        ("taskboard", "0003_discord_messages"),
    ]

    operations = [
        migrations.RunPython(
            clear_username_details, migrations.RunPython.noop
        ),
    ]
