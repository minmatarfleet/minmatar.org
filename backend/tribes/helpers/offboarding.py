"""End tribe memberships and chief seats a pilot no longer qualifies for.

Switching ``tribes.apply`` off only pauses new applications: who keeps a
place is decided as if it were on. Leave pauses memberships: they end while
the pilot is away and come back with them.
"""

import logging

from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from discord.exceptions import DiscordRoleAssignmentError
from groups.helpers.feature_access import (
    can_use_feature,
    tribe_group_effective_affiliation_ids,
    user_affiliation,
    user_community_status,
)
from groups.models import UserCommunityStatus, UserCommunityStatusHistory
from tribes.helpers.chiefs import display_name
from tribes.helpers.config_log import log_change
from tribes.models import (
    Tribe,
    TribeGroup,
    TribeGroupChief,
    TribeGroupMembership,
)

logger = logging.getLogger(__name__)

# In the history, with nobody as changed_by, when the clean-up did it.
REASON_REMOVED = "removed"

_OPEN_STATUSES = (
    TribeGroupMembership.STATUS_ACTIVE,
    TribeGroupMembership.STATUS_PENDING,
)


def inactivate_tribe_membership(
    membership: TribeGroupMembership,
    *,
    reason: str = REASON_REMOVED,
) -> None:
    membership.status = TribeGroupMembership.STATUS_INACTIVE
    membership.left_at = timezone.now()
    membership.history_inactive_reason = reason
    membership.save(update_fields=["status", "left_at"])


def offboard_tribe_memberships_without_feature(user) -> int:
    """Inactivate pending/active memberships the user can no longer apply to."""
    open_memberships = (
        TribeGroupMembership.objects.filter(
            user=user,
            status__in=_OPEN_STATUSES,
        )
        .select_related("tribe_group__tribe")
        .prefetch_related("tribe_group__allowed_affiliations")
    )
    count = 0
    for membership in open_memberships:
        if may_belong_to_group(user, membership.tribe_group):
            continue
        count += _end_membership(membership)
    return count


def _end_membership(membership: TribeGroupMembership) -> bool:
    """End it if, read again under a lock, it still should: the pilot may
    have come back from leave since the clean-up read them."""
    with transaction.atomic():
        locked = _locked(membership)
        if locked is None or locked.status not in _OPEN_STATUSES:
            return False
        # A new object, so nothing about the pilot comes from a cache.
        user = User.objects.get(pk=membership.user_id)
        if may_belong_to_group(user, membership.tribe_group):
            return False
        logger.info(
            "User %s lost tribes.apply for %s; inactivating membership",
            user,
            membership.tribe_group,
        )
        inactivate_tribe_membership(locked)
    return True


def _locked(membership: TribeGroupMembership) -> TribeGroupMembership | None:
    return (
        TribeGroupMembership.objects.select_for_update()
        .filter(pk=membership.pk)
        .first()
    )


def may_belong_to_group(user, tribe_group: TribeGroup) -> bool:
    """Whether a member or chief may keep their place in the group: they
    could apply to it, were applications not switched off."""
    return can_use_feature(
        user, "tribes.apply", tribe_group=tribe_group, ignore_switch=True
    )


def restore_memberships_after_leave(user) -> int:
    """Give back the memberships and applications that leave ended.

    Those are the ones the clean-up ended by itself since the latest leave
    started. One a chief ended, or the pilot left, stays ended, as does one
    the pilot may no longer hold. Safe to run twice. Raises
    DiscordRoleAssignmentError, after doing the rest, when Discord refused
    a role: that membership stays ended until the next try.
    """
    status = user_community_status(user)
    if status in UserCommunityStatus.AWAY_STATUSES:
        return 0
    leave_started = (
        UserCommunityStatusHistory.objects.filter(
            user=user, to_status=UserCommunityStatus.STATUS_ON_LEAVE
        )
        # Not exclude(from_status=...): a first status has no from_status.
        .filter(
            Q(from_status__isnull=True)
            | ~Q(from_status=UserCommunityStatus.STATUS_ON_LEAVE)
        )
        .order_by("-changed_at", "-pk")
        .values_list("changed_at", flat=True)
        .first()
    )
    if leave_started is None:
        return 0
    memberships = (
        TribeGroupMembership.objects.filter(
            user=user,
            status=TribeGroupMembership.STATUS_INACTIVE,
            tribe_group__is_active=True,
            tribe_group__tribe__is_active=True,
        )
        .select_related("tribe_group__tribe")
        .prefetch_related("tribe_group__allowed_affiliations")
    )
    count = 0
    refused: DiscordRoleAssignmentError | None = None
    for membership in memberships:
        if not may_belong_to_group(user, membership.tribe_group):
            continue
        try:
            count += _restore_membership(membership, leave_started)
        except DiscordRoleAssignmentError as exc:
            # Rolled back. Do the rest, then let the task try again.
            refused = exc
    if refused is not None:
        raise refused
    return count


def _restore_membership(
    membership: TribeGroupMembership, leave_started
) -> bool:
    with transaction.atomic():
        locked = _locked(membership)
        if (
            locked is None
            or locked.status != TribeGroupMembership.STATUS_INACTIVE
        ):
            return False
        ended = locked.history.order_by("-changed_at", "-pk").first()
        if (
            ended is None
            or ended.changed_at < leave_started
            or ended.changed_by_id is not None
            or ended.reason != REASON_REMOVED
            or ended.from_status not in _OPEN_STATUSES
        ):
            return False
        # Leaving, or being removed, after the clean-up had already ended it
        # adds no history, but moves left_at.
        if locked.left_at is None or locked.left_at > ended.changed_at:
            return False
        locked.status = ended.from_status
        locked.left_at = None
        locked.save(update_fields=["status", "left_at"])
    return True


def _keeps_group_seat(user, tribe_group: TribeGroup) -> bool:
    """Leave is temporary, so a chief On Leave keeps the seat while their
    affiliation may join the group, though they can't apply meanwhile."""
    if may_belong_to_group(user, tribe_group):
        return True
    if (
        not user.is_active
        or user_community_status(user) != UserCommunityStatus.STATUS_ON_LEAVE
    ):
        return False
    affiliation = user_affiliation(user)
    return (
        affiliation is not None
        and affiliation.pk
        in tribe_group_effective_affiliation_ids(
            tribe_group, feature_code="tribes.apply", ignore_switch=True
        )
    )


def _keeps_tribe_seat(user, tribe: Tribe) -> bool:
    """A tribe's chief must be able to join one of its active groups. A tribe
    without any keeps its chief: there is no group to ask."""
    groups = list(
        TribeGroup.objects.filter(
            tribe=tribe, is_active=True
        ).prefetch_related("allowed_affiliations")
    )
    return not groups or any(
        _keeps_group_seat(user, group) for group in groups
    )


def empty_chief_seats_without_feature(user) -> int:
    """Empty the seats of a pilot who can no longer join what they lead."""
    count = 0
    seats = TribeGroupChief.objects.filter(user=user).select_related(
        "tribe_group__tribe"
    )
    for seat in seats:
        group = seat.tribe_group
        if _keeps_group_seat(user, group):
            continue
        with transaction.atomic():
            seat.delete()
            _log_emptied(user, group.tribe, group)
        count += 1
    for tribe in Tribe.objects.filter(chief=user):
        if _keeps_tribe_seat(user, tribe):
            continue
        with transaction.atomic():
            # Only while they still hold it: someone may have been seated.
            emptied = Tribe.objects.filter(pk=tribe.pk, chief=user).update(
                chief=None, updated_at=timezone.now()
            )
            if emptied:
                _log_emptied(user, tribe, None)
        count += emptied
    return count


def _log_emptied(user, tribe: Tribe, group: TribeGroup | None) -> None:
    label = f"{tribe.name} / {group.name}" if group else tribe.name
    log_change(
        None,
        "chief_left",
        f"{display_name(user)} can no longer join {label}; "
        "their chief seat was emptied",
        tribe=tribe,
        group=group,
        before={"chief_user_id": user.pk},
    )


def offboard_from_tribes(user) -> int:
    """End every seat and membership the user no longer qualifies for."""
    return empty_chief_seats_without_feature(
        user
    ) + offboard_tribe_memberships_without_feature(user)


def users_to_check() -> set[int]:
    """Everyone with an open membership or a chief seat."""
    return {
        *TribeGroupMembership.objects.filter(
            status__in=_OPEN_STATUSES
        ).values_list("user_id", flat=True),
        *TribeGroupChief.objects.values_list("user_id", flat=True),
        *Tribe.objects.filter(chief_id__isnull=False).values_list(
            "chief_id", flat=True
        ),
    }
