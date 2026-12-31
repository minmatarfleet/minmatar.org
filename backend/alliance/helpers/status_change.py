"""Promote, put on leave, make alumni, or restore: one path for every screen.

The corp Members tab changes a member's community status through here, so
every change gets the same permission checks
(``can_put_on_leave`` for leave and alumni, ``can_promote_pilot`` for
promote, ``can_mutate_status`` otherwise), the same allowed transitions and the same snapshot patch.
Nobody but a superuser promotes their own account off trial.

Taking someone off leave returns them to the status they had before the
leave (#3512): a pilot put on leave from trial comes back on trial, so
pausing a failing trial doesn't promote them. That comes from the status
history; with no history, or any other earlier status, they come back
active. Promoting stays its own action.

Alumni are pilots who aren't coming back. The CEO writes why (an
achievement, what they did for the alliance); that write-up is required,
is kept in the status history, and is sent to the pilot on Discord.
"""

import logging
from dataclasses import dataclass

from django.contrib.auth.models import User

from alliance.helpers.access import (
    can_mutate_status,
    can_promote_pilot,
    can_put_on_leave,
)
from alliance.helpers.health_snapshot_patch import (
    apply_status_change_to_latest_snapshot,
)
from alliance.helpers.status_notice import notify_status_change
from discord.models import DiscordUser
from discord.outbox import queue_dm
from eveonline.helpers.characters import user_primary_character
from groups.helpers import (
    SELF_PROMOTE_ERROR,
    is_self_promotion,
    process_bulk_community_status_row,
)
from groups.models import UserCommunityStatus, UserCommunityStatusHistory

logger = logging.getLogger(__name__)

ACTIONS = {
    "promote": UserCommunityStatus.STATUS_ACTIVE,
    "leave": UserCommunityStatus.STATUS_ON_LEAVE,
    "alumni": UserCommunityStatus.STATUS_ALUMNI,
    "restore": UserCommunityStatus.STATUS_ACTIVE,
}

DEFAULT_REASONS = {
    "promote": "Promoted from trial",
    "leave": "Put on leave",
    "restore": "Restored to active",
}
RESTORE_TO_TRIAL_REASON = "Taken off leave, back on trial"

# The CEO's write-up is the point of alumni status: no default.
ALUMNI_REASON_MAX = 1000

# Which current statuses each action may start from (leave: any).
_FROM_STATUSES = {
    "promote": {UserCommunityStatus.STATUS_TRIAL},
    "alumni": {
        UserCommunityStatus.STATUS_ACTIVE,
        UserCommunityStatus.STATUS_TRIAL,
        UserCommunityStatus.STATUS_ON_LEAVE,
    },
    "restore": {
        UserCommunityStatus.STATUS_ON_LEAVE,
        UserCommunityStatus.STATUS_ALUMNI,
    },
}

_TRANSITION_ERRORS = {
    "promote": "Promote is only valid for members currently on trial",
    "alumni": "This member is already alumni",
    "restore": "Restore is only valid for members on leave or alumni",
}

# Statuses a list offers "Put on leave" for.
_OFFER_LEAVE_FROM = {
    UserCommunityStatus.STATUS_ACTIVE,
    UserCommunityStatus.STATUS_TRIAL,
}


@dataclass
class StatusChangeResult:
    code: int
    status: str | None = None
    error: str | None = None


def current_status(user: User) -> str | None:
    return (
        UserCommunityStatus.objects.filter(user=user)
        .values_list("status", flat=True)
        .first()
    )


def status_before_leave(user: User) -> str | None:
    """The status the pilot had when their current leave started: the
    ``from_status`` of their latest move onto leave, or None without one."""
    return (
        UserCommunityStatusHistory.objects.filter(
            user=user, to_status=UserCommunityStatus.STATUS_ON_LEAVE
        )
        .exclude(from_status=UserCommunityStatus.STATUS_ON_LEAVE)
        .order_by("-changed_at", "-pk")
        .values_list("from_status", flat=True)
        .first()
    )


def restore_status(user: User, status: str | None) -> str:
    """Where "Take off leave" puts the pilot (#3512): back on trial when the
    leave started from trial, otherwise active. Alumni come back active."""
    if (
        status == UserCommunityStatus.STATUS_ON_LEAVE
        and status_before_leave(user) == UserCommunityStatus.STATUS_TRIAL
    ):
        return UserCommunityStatus.STATUS_TRIAL
    return UserCommunityStatus.STATUS_ACTIVE


def can_change_status(
    actor: User, target: User, action: str, status: str | None = None
) -> bool:
    """What ``needs_ceo`` names is the CEO's call, and promoting follows
    ``can_promote_pilot``. Everything else: officers and the People team."""
    if action == "promote":
        return can_promote_pilot(actor, target)
    if needs_ceo(action, status):
        return can_put_on_leave(actor, target)
    return can_mutate_status(actor, target)


def available_actions(
    actor: User, target: User, status: str | None
) -> list[str]:
    """Leave/alumni/restore actions the actor may take on the target now.

    A pilot with no status row reads as active for alumni, but is still not
    offered leave (as before alumni existed)."""
    offered = {
        "restore": status in _FROM_STATUSES["restore"],
        "leave": status in _OFFER_LEAVE_FROM,
        "alumni": (status or UserCommunityStatus.STATUS_ACTIVE)
        in _FROM_STATUSES["alumni"],
    }
    return [
        action
        for action, offer in offered.items()
        if offer and can_change_status(actor, target, action, status)
    ]


def members_tab_reason(action: str, ticker: str) -> str:
    done = {
        "promote": "Promoted from trial",
        "leave": "Put on leave",
        "restore": "Restored",
    }[action]
    return f"{done} on the {ticker} Members tab"


def needs_ceo(action: str, status: str | None) -> bool:
    """Leave and alumni are the CEO's call (or a superuser's); so is taking
    someone off alumni."""
    return action in ("leave", "alumni") or (
        action == "restore" and status == UserCommunityStatus.STATUS_ALUMNI
    )


def offer_error(action: str, status: str | None) -> str | None:
    """Why the lists offer no ``action`` button for ``status``, or None.
    Stricter than ``transition_error`` for leave: an alumni isn't put on
    leave in bulk."""
    if action == "promote" and status != UserCommunityStatus.STATUS_TRIAL:
        return "Not on trial"
    if action == "leave" and status not in _OFFER_LEAVE_FROM:
        if status == UserCommunityStatus.STATUS_ON_LEAVE:
            return "Already on leave"
        return "Not active or on trial"
    return transition_error(action, status)


def transition_error(action: str, status: str | None) -> str | None:
    """Why ``action`` can't start from ``status``, or None when it can."""
    # Going through anyway would rewrite the reason on the pilot's last
    # history row.
    if action == "leave" and status == UserCommunityStatus.STATUS_ON_LEAVE:
        return "Already on leave"
    allowed_from = _FROM_STATUSES.get(action)
    effective = status or UserCommunityStatus.STATUS_ACTIVE
    if allowed_from is not None and effective not in allowed_from:
        return _TRANSITION_ERRORS[action]
    return None


def change_community_status(
    actor: User,
    target: User,
    action: str,
    reason: str = "",
    corporation=None,
) -> StatusChangeResult:
    """Apply ``action`` to ``target`` and tell them. ``corporation`` is the
    corp whose Members tab made the change; the pilot's notice names their
    own alliance corp and CEO, and falls back to it only when their main
    isn't in an alliance corp."""
    if action not in ACTIONS:
        return StatusChangeResult(
            400, error="action must be promote, leave, alumni, or restore"
        )
    if action == "promote" and is_self_promotion(actor, target):
        return StatusChangeResult(403, error=SELF_PROMOTE_ERROR)
    current = current_status(target)
    if not can_change_status(actor, target, action, current):
        return StatusChangeResult(
            403,
            error="Not allowed to change this member's community status",
        )
    error = transition_error(action, current)
    if error:
        return StatusChangeResult(400, error=error)
    new_status = ACTIONS[action]
    if action == "restore":
        new_status = restore_status(target, current)
    reason = (reason or "").strip()
    if action == "alumni":
        if not reason:
            return StatusChangeResult(
                400, error="Write why this member is becoming alumni"
            )
        if len(reason) > ALUMNI_REASON_MAX:
            return StatusChangeResult(
                400,
                error=f"Keep the write-up under {ALUMNI_REASON_MAX} characters",
            )
    if not reason and new_status == UserCommunityStatus.STATUS_TRIAL:
        reason = RESTORE_TO_TRIAL_REASON
    reason = reason or DEFAULT_REASONS[action]
    applied, _, error = process_bulk_community_status_row(
        {
            "username": target.username,
            "community_status": new_status,
            "reason": reason,
        },
        1,
        reason,
        changed_by_user_id=actor.id,
    )[:3]
    if error:
        return StatusChangeResult(400, error=error)
    if not applied:
        return StatusChangeResult(400, error="Status was not applied")
    apply_status_change_to_latest_snapshot(
        target.id, action, current, new_status
    )
    if action == "alumni":
        notify_alumni(actor, target, reason)
    else:
        notify_status_change(target, current, new_status, corporation)
    return StatusChangeResult(200, status=new_status)


def _pilot_name(user: User) -> str:
    primary = user_primary_character(user)
    if primary is not None and primary.character_name:
        return primary.character_name
    return user.username


def alumni_message(actor: User, target: User, reason: str) -> str:
    quoted = "\n".join(f"> {line}" for line in reason.splitlines() if line)
    return (
        f"**{_pilot_name(target)}, you are now Minmatar Fleet Alumni.**\n\n"
        f"{_pilot_name(actor)} wrote:\n{quoted}\n\n"
        "Thank you for everything you did for the alliance. Alumni keep "
        "their place in our history: you won't be removed in activity "
        "cleanups and you no longer count toward alliance activity. "
        "Fly safe, and you're always welcome to say hello."
    )


def notify_alumni(actor: User, target: User, reason: str) -> bool:
    """Queue the alumni DM. False when the pilot has no Discord linked."""
    discord_id = (
        DiscordUser.objects.filter(user=target)
        .values_list("id", flat=True)
        .first()
    )
    if not discord_id:
        logger.info("No alumni DM for %s (no Discord link)", target.username)
        return False
    queue_dm(
        discord_id,
        message=alumni_message(actor, target, reason),
        context=f"alumni status for {target.username}",
    )
    return True
