"""Write audit entries for staff actions and config changes on the site."""

from contextlib import contextmanager
from contextvars import ContextVar

from audit.models import AuditEntry

SUMMARY_MAX = 255

_assisted: ContextVar[dict] = ContextVar("assisted", default={})


@contextmanager
def with_assistant(assistant: str, asked_by=None):
    """Entries written in this block say an assistant was used, and who
    asked when that isn't the person saving."""
    token = _assisted.set({"assistant": assistant[:100], "asked_by": asked_by})
    try:
        yield
    finally:
        _assisted.reset(token)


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
        **{**_assisted.get(), **setting},
    )


def record_change(user, summary: str, **setting) -> AuditEntry:
    """Log who changed a setting. Config edits use the ``other`` category."""
    return record_audit(user, summary, "other", **setting)
