"""End tribe memberships and chief seats a pilot no longer qualifies for.

Switching ``tribes.apply`` off only pauses new applications: who keeps a
place is decided as if it were on. Leave pauses memberships: they end while
the pilot is away and come back with them.
"""

import logging

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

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
    TribeGroupMembershipHistory,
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
        logger.info(
            "User %s lost tribes.apply for %s; inactivating membership",
            user,
            membership.tribe_group,
        )
        inactivate_tribe_membership(membership)
        count += 1
    return count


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
    the pilot may no longer hold.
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
        .select_related("user", "rank", "tribe_group__tribe")
        .prefetch_related("tribe_group__allowed_affiliations")
    )
    count = 0
    for membership in memberships:
        ended = (
            TribeGroupMembershipHistory.objects.filter(membership=membership)
            .order_by("-changed_at", "-pk")
            .first()
        )
        if (
            ended is None
            or ended.changed_at < leave_started
            or ended.changed_by_id is not None
            or ended.reason != REASON_REMOVED
            or ended.from_status not in _OPEN_STATUSES
            or not may_belong_to_group(user, membership.tribe_group)
        ):
            continue
        membership.status = ended.from_status
        membership.left_at = None
        try:
            membership.save(update_fields=["status", "left_at"])
        except Exception:  # pylint: disable=broad-except
            # The status is saved before the roles are given, so the hourly
            # ensure_tribe_discord_roles gives what Discord refused here.
            logger.exception(
                "Could not fully restore membership %s after leave",
                membership.pk,
            )
        count += 1
    return count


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
