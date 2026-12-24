"""Positions a pilot holds: the administration cards and the line above
their name."""

from __future__ import annotations

from achievements.constants import ROLE_FLEET_COMMAND
from achievements.models import PilotRoleCount
from fleets.helpers.private_fleet_discord import strategic_fc_user_ids
from groups.helpers.feature_access import can_use_feature
from tribes.models import Tribe, TribeGroupChief


def positions_for(user) -> list[dict]:
    """Highest first. ``tribe`` picks the picture on a chief's card."""
    positions = []
    if user.id in strategic_fc_user_ids():
        positions.append({"kind": "strategic_fc", "name": "", "tribe": ""})
    for tribe in Tribe.objects.filter(chief=user, is_active=True).order_by(
        "name"
    ):
        positions.append(
            {"kind": "tribe_chief", "name": tribe.name, "tribe": tribe.slug}
        )
    for seat in (
        TribeGroupChief.objects.filter(
            user=user,
            tribe_group__is_active=True,
            tribe_group__tribe__is_active=True,
        )
        .select_related("tribe_group__tribe")
        .order_by("tribe_group__name")
    ):
        group = seat.tribe_group
        positions.append(
            {
                "kind": "group_chief",
                "name": group.name,
                "tribe": group.tribe.slug,
            }
        )
    return positions


def is_fleet_commander(user) -> bool:
    """Holds the right to run fleets, and has led one."""
    return (
        can_use_feature(user, "fleets.create")
        and PilotRoleCount.objects.filter(
            user=user, role=ROLE_FLEET_COMMAND
        ).exists()
    )
