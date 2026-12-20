"""Permission-check helpers for the tribes app."""

from groups.helpers.feature_access import (
    can_use_feature,
    leads_chiefless_tribe,
)
from tribes.helpers.chief_regions import REGIONS
from tribes.helpers.executor import is_interim_executor
from tribes.models import TribeGroup, TribeGroupMembership

# Same feature the site's roster gate checks.
ROSTER_VIEW_FEATURE = "tribes.roster.view"


def user_can_view_alliance_rosters(user) -> bool:
    """Return True if the user may see alliance-visible rosters.

    This checks the tribes.roster.view feature, not alliance affiliation.
    """
    if not getattr(user, "is_authenticated", False) or not user.pk:
        return False
    return can_use_feature(user, ROSTER_VIEW_FEATURE)


# Old name; it never checked alliance membership. Prefer the name above.
user_is_alliance_member = user_can_view_alliance_rosters


def user_is_tribe_chief(user, tribe) -> bool:
    """Return True if user is the tribe chief or has superuser/perm override.

    A tribe without a chief is led by the alliance executor as interim chief.
    """
    if user.is_superuser:
        return True
    if tribe.chief_id and tribe.chief_id == user.pk:
        return True
    if is_interim_executor(user, tribe):
        return True
    return can_use_feature(user, "tribes.manage_memberships", tribe=tribe)


def user_can_manage_group(user, tribe_group: TribeGroup) -> bool:
    """
    Return True if the user can approve/deny memberships for a TribeGroup.
    Covers: tribe chief, any of the group's timezone chiefs, superuser, or
    explicit perm. A
    chiefless group is run by its tribe chief; a chiefless tribe by the
    alliance executor (docs/tribes/interim-chiefs.md).
    """
    if user.is_superuser:
        return True
    if can_use_feature(
        user, "tribes.manage_memberships", tribe_group=tribe_group
    ):
        return True
    tribe = tribe_group.tribe
    if tribe.chief_id and tribe.chief_id == user.pk:
        return True
    # .all() so a prefetch of chief_seats saves the query. A seat in a
    # retired region (AU, from old code during a deploy) doesn't count.
    if any(
        seat.user_id == user.pk and seat.region in REGIONS
        for seat in tribe_group.chief_seats.all()
    ):
        return True
    if not getattr(user, "is_authenticated", False) or not user.pk:
        return False
    # is_interim_executor, with the executor looked up once per
    # feature_batch (visible_group_ids checks every group).
    return leads_chiefless_tribe(user, tribe)


def user_can_view_group_roster(user, tribe_group: TribeGroup) -> bool:
    """
    Return True if the user may see roster names and portraits.

    A hidden roster is limited to active members of that group and people
    who can manage it. Otherwise the roster stays alliance-visible.
    """
    if not getattr(user, "is_authenticated", False) or not user.pk:
        return False
    if tribe_group.roster_hidden:
        if user_can_manage_group(user, tribe_group):
            return True
        return user_in_tribe_group(user, tribe_group)
    return user_can_view_alliance_rosters(user)


def user_in_tribe_group(user, tribe_group: TribeGroup) -> bool:
    """Return True if the user has an active TribeGroupMembership in tribe_group."""
    return TribeGroupMembership.objects.filter(
        user=user,
        tribe_group=tribe_group,
        status=TribeGroupMembership.STATUS_ACTIVE,
    ).exists()


def user_is_active_tribe_member(user, tribe_id: int) -> bool:
    """Return True if the user has an active membership in any group of the tribe."""
    if not getattr(user, "is_authenticated", False) or not user.pk:
        return False
    return TribeGroupMembership.objects.filter(
        tribe_group__tribe_id=tribe_id,
        user_id=user.pk,
        status=TribeGroupMembership.STATUS_ACTIVE,
    ).exists()


def load_managed_group(
    user,
    group_id: int,
    refused: str,
    queryset=None,
    allow_structure: bool = False,
):
    """``(group, None)`` when the user may manage the group, else
    ``(None, (status, body))``: 404 for an unknown group, 403 with
    ``refused`` otherwise. Shared by the Chiefs-tab endpoints (#3001).

    ``allow_structure`` also lets structure managers (the People Team, who
    needn't lead the group) in, for sections where they have a part."""
    # Local: structure imports the groups app, which imports tribes.
    # pylint: disable-next=import-outside-toplevel
    from tribes.helpers.structure import can_manage_structure

    rows = queryset if queryset is not None else TribeGroup.objects.all()
    group = rows.filter(pk=group_id).first()
    if group is None:
        return None, (404, {"detail": "Group not found."})
    if not (
        user_can_manage_group(user, group)
        or (allow_structure and can_manage_structure(user))
    ):
        return None, (403, {"detail": refused})
    return group, None
