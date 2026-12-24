"""End tribe memberships and chief seats a pilot no longer qualifies for."""

import logging

from django.db import transaction
from django.utils import timezone

from groups.helpers.feature_access import (
    can_use_feature,
    tribe_group_effective_affiliation_ids,
    user_affiliation,
    user_community_status,
)
from groups.models import UserCommunityStatus
from tribes.helpers.chiefs import display_name
from tribes.helpers.config_log import log_change
from tribes.models import (
    Tribe,
    TribeGroup,
    TribeGroupChief,
    TribeGroupMembership,
)

logger = logging.getLogger(__name__)

_OPEN_STATUSES = (
    TribeGroupMembership.STATUS_ACTIVE,
    TribeGroupMembership.STATUS_PENDING,
)


def inactivate_tribe_membership(
    membership: TribeGroupMembership,
    *,
    reason: str = "removed",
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
        if can_use_feature(
            user, "tribes.apply", tribe_group=membership.tribe_group
        ):
            continue
        logger.info(
            "User %s lost tribes.apply for %s; inactivating membership",
            user,
            membership.tribe_group,
        )
        inactivate_tribe_membership(membership)
        count += 1
    return count


def may_lead_group(user, tribe_group: TribeGroup) -> bool:
    """A group's chief must be able to join the group."""
    return can_use_feature(user, "tribes.apply", tribe_group=tribe_group)


def _keeps_group_seat(user, tribe_group: TribeGroup) -> bool:
    """Leave is temporary, so a chief On Leave keeps the seat while their
    affiliation may join the group, though they can't apply meanwhile."""
    if may_lead_group(user, tribe_group):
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
            tribe_group, feature_code="tribes.apply"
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
