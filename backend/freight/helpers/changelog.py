"""The freight change log: who changed a route or a setting, and what it was.

Written beside the site-wide audit entry (``audit.helpers.record_change``),
because the log shows the field-by-field before and after to the chiefs.
Never put a secret in a value: routes and settings hold none.
"""

from freight.models import FreightChangeLog

Change = tuple  # (field, old, new)


def _text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def log_changes(
    user, target: str, label: str, changes, target_id=None
) -> list[FreightChangeLog]:
    """One row per ``(field, old, new)``."""
    return FreightChangeLog.objects.bulk_create(
        FreightChangeLog(
            user=user,
            target=target,
            target_id=target_id,
            target_label=label[:255],
            action=FreightChangeLog.Action.CHANGED,
            field=field,
            old_value=_text(old),
            new_value=_text(new),
        )
        for field, old, new in changes
    )


def log_event(
    user, target: str, label: str, action: str, target_id=None
) -> FreightChangeLog:
    """A route added or removed: one row, no field."""
    return FreightChangeLog.objects.create(
        user=user,
        target=target,
        target_id=target_id,
        target_label=label[:255],
        action=action,
    )
