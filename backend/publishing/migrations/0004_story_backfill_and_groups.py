"""Every existing submission becomes a one-channel story, and the two
publishing groups exist so sync_pilot_features can wire them
(docs/media/README.md, "Who does what")."""

from django.db import migrations

DECIDED = {
    "scheduled",
    "publishing",
    "private",
    "drafted",
    "published",
    "discarded",
    "failed",
}
EDITORS = "Media Editors"
SUBMITTERS = "Media Submitters"


def _title(submission) -> str:
    return (
        submission.title
        or str(submission.caption)[:80]
        or f"Submission {submission.pk}"
    )[:200]


def forwards(apps, schema_editor):
    Submission = apps.get_model("publishing", "Submission")
    Story = apps.get_model("publishing", "Story")
    for submission in Submission.objects.filter(story__isnull=True):
        if submission.status in DECIDED:
            status, approved_by, approved_at = (
                "approved",
                submission.decided_by_id,
                submission.decided_at,
            )
        elif submission.status == "denied":
            status, approved_by, approved_at = "sent_back", None, None
        else:
            status, approved_by, approved_at = "open", None, None
        story = Story.objects.create(
            title=_title(submission),
            source=submission.source,
            created_by_id=submission.submitter_id,
            agent_key_id=submission.agent_key_id,
            status=status,
            approved_by_id=approved_by,
            approved_at=approved_at,
            sent_back_note=(
                submission.decision_note if status == "sent_back" else ""
            ),
            sent_back_at=(
                submission.decided_at if status == "sent_back" else None
            ),
            created_at=submission.created_at,
        )
        Submission.objects.filter(pk=submission.pk).update(story=story)

    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    ContentType = apps.get_model("contenttypes", "ContentType")
    Group.objects.get_or_create(name=SUBMITTERS)
    editors, _ = Group.objects.get_or_create(name=EDITORS)
    content_type, _ = ContentType.objects.get_or_create(
        app_label="publishing", model="submission"
    )
    permission, _ = Permission.objects.get_or_create(
        content_type=content_type,
        codename="approve_submission",
        defaults={"name": "Approve, deny and publish media submissions"},
    )
    editors.permissions.add(permission)


def backwards(apps, schema_editor):
    Submission = apps.get_model("publishing", "Submission")
    Submission.objects.update(story=None)
    apps.get_model("publishing", "Story").objects.all().delete()


class Migration(migrations.Migration):
    dependencies = [
        ("publishing", "0003_stories"),
        ("auth", "0012_alter_user_first_name_max_length"),
        ("contenttypes", "0002_remove_content_type_name"),
    ]

    operations = [migrations.RunPython(forwards, backwards)]
