"""A chief's decision on a membership: approve with a welcome note, decline
with a reason, a message and a wait before the pilot may apply again, and
the Discord DM that tells the pilot.

See docs/tribes/membership-review.md.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Optional

from django.utils import timezone

from notifications.service import notify_user
from notifications.types.tribes import (
    TRIBE_MEMBERSHIP_APPROVED_KEY,
    TRIBE_MEMBERSHIP_DECLINED_KEY,
)
from tribes.models import TribeGroupMembership

logger = logging.getLogger(__name__)

# The reasons a chief picks from, in the order the dialog lists them.
DECISION_REASONS = {
    "missing_asset": "Missing a required ship or asset",
    "missing_skills": "Missing required skills",
    "needs_activity": "Needs more alliance activity",
    "on_trial": "Still on trial",
    "other": "Other",
}
# Days a declined pilot waits before applying again. 0 is "right away".
COOLDOWN_DAYS = (0, 7, 14, 30, 90)
MESSAGE_MAX = 1000


def locked_membership(tribe_group, membership_id: int):
    """The membership row, locked until the transaction ends, so two people
    can't decide it at once. Call inside atomic()."""
    return (
        TribeGroupMembership.objects.select_for_update()
        .filter(pk=membership_id, tribe_group=tribe_group)
        .first()
    )


def reason_label(code: str) -> str:
    return DECISION_REASONS.get(code or "", "")


def short_date(when: Optional[datetime]) -> str:
    """19 Jan 2027, the way the DM and the group page write it."""
    if when is None:
        return ""
    return f"{when.day} {when:%b %Y}"


def reapply_blocked_until(
    membership: TribeGroupMembership, now: Optional[datetime] = None
) -> Optional[datetime]:
    """When the pilot may apply again, or None if they may now."""
    until = membership.reapply_after
    if until and until > (now or timezone.now()):
        return until
    return None


def chief_name(user) -> str:
    # pylint: disable-next=import-outside-toplevel
    from eveonline.helpers.characters import user_primary_character

    primary = user_primary_character(user) if user else None
    if primary and primary.character_name:
        return primary.character_name
    return getattr(user, "username", "") or "A chief"


def _group_url(membership: TribeGroupMembership) -> str:
    # pylint: disable-next=import-outside-toplevel
    from tribes.helpers.invitations import group_page_url

    return group_page_url(membership.tribe_group)


def _notify(membership, key: str, context: dict) -> None:
    """Queue the pilot's DM. A failure to queue never undoes the decision."""
    try:
        notify_user(
            membership.user,
            key,
            {
                "group_name": membership.tribe_group.name,
                "url": _group_url(membership),
                **context,
            },
        )
    except Exception:  # pylint: disable=broad-except
        logger.warning(
            "Failed to queue decision DM for membership %s",
            membership.pk,
            exc_info=True,
        )


def notify_approved(membership, chief, note: str) -> None:
    _notify(
        membership,
        TRIBE_MEMBERSHIP_APPROVED_KEY,
        {"chief": chief_name(chief), "note": note},
    )


def notify_declined(membership, chief) -> None:
    _notify(
        membership,
        TRIBE_MEMBERSHIP_DECLINED_KEY,
        {
            "chief": chief_name(chief),
            "reason": reason_label(membership.history_decision_reason),
            "message": membership.history_message,
            "reapply_after": short_date(reapply_blocked_until(membership)),
        },
    )


def decline_fields(
    membership: TribeGroupMembership,
    *,
    reason: str,
    message: str,
    cooldown_days: int,
    now: Optional[datetime] = None,
) -> Optional[str]:
    """Set the decline's reason, message and wait on the membership before
    its save. Returns an error message for a bad value."""
    if reason and reason not in DECISION_REASONS:
        return f"Unknown reason '{reason}'."
    if cooldown_days not in COOLDOWN_DAYS:
        return f"The wait must be one of {list(COOLDOWN_DAYS)} days."
    message = (message or "").strip()
    if len(message) > MESSAGE_MAX:
        return f"The message must be at most {MESSAGE_MAX} characters."
    membership.history_decision_reason = reason or ""
    membership.history_message = message
    membership.reapply_after = (
        (now or timezone.now()) + timedelta(days=cooldown_days)
        if cooldown_days
        else None
    )
    return None
