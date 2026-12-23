"""Whose page a pilot may open."""

from __future__ import annotations

from achievements.models import PilotDeployment
from eveonline.models import EvePlayer
from groups.helpers.feature_access import is_community_member, require_feature

# Names and portraits of our pilots: the same right as a tribe's roster.
VIEW_FEATURE = "tribes.roster.view"


def can_see_pilots(viewer) -> bool:
    """The names of other pilots. Somebody who left still has their own page,
    without them."""
    return require_feature(viewer, VIEW_FEATURE) is None


def _flies_with_us(user) -> bool:
    """Ours now, on leave, or fought in a deployment before they left. Any
    other login answers like an unknown one."""
    return (
        is_community_member(user, include_away=True)
        or PilotDeployment.objects.filter(user=user).exists()
    )


def pilot_by_main(viewer, character_id: int):
    """``(player, None)``, or ``(None, (status, body))``.

    Found by their main only. An alt answers like a character nobody knows,
    so a page never says whose alt it is.
    """
    player = (
        EvePlayer.objects.filter(
            primary_character__character_id=character_id, user__is_active=True
        )
        .select_related("user", "primary_character")
        .first()
    )
    if player and player.user_id == viewer.id:
        return player, None
    denied = require_feature(viewer, VIEW_FEATURE)
    if denied:
        return None, denied
    if player is None or not _flies_with_us(player.user):
        return None, (404, {"detail": "No pilot with that main character."})
    return player, None
