"""The tribe configuration log: who changed what, when, before and after."""

from __future__ import annotations

from audit.helpers import record_audit
from tribes.models import Tribe, TribeConfigChange, TribeGroup


def _user_name(user) -> str:
    return (getattr(user, "username", "") or "")[:150]


def log_change(
    by,
    action: str,
    summary: str,
    *,
    tribe: Tribe | None = None,
    group: TribeGroup | None = None,
    before: dict | None = None,
    after: dict | None = None,
) -> TribeConfigChange:
    """Write the configuration log row and the site-wide audit entry."""
    if group is not None and tribe is None:
        tribe = group.tribe
    record_audit(
        by,
        summary,
        screen="tribe_group_settings" if group is not None else "tribes",
        tribe_group_id=group.pk if group is not None else None,
        title=(group or tribe).name if group or tribe else "",
    )
    return TribeConfigChange.objects.create(
        user=by,
        user_name=_user_name(by),
        tribe=tribe,
        tribe_group=group,
        action=action[:40],
        summary=summary[:255],
        before=before or {},
        after=after or {},
    )
