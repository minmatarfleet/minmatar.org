"""Write audit entries for staff actions and config changes on the site."""

from audit.models import AuditEntry

SUMMARY_MAX = 255


def record_audit(
    user, summary: str, category: str = "other", **setting
) -> AuditEntry:
    """Log who did what. The summary is cut to the column length.

    ``setting`` fills the columns that list it under Admin › Changes, at
    least ``screen``. Settings that keep their old value, and can be taken
    back, go through manage_hub/changes.py instead.
    """
    return AuditEntry.objects.create(
        user=user,
        category=category,
        summary=summary[:SUMMARY_MAX],
        **setting,
    )


def record_change(user, summary: str, **setting) -> AuditEntry:
    """Log who changed a setting. Config edits use the ``other`` category."""
    return record_audit(user, summary, "other", **setting)
