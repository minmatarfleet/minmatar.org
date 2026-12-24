"""Whether a pilot still has an FC's rights on a fleet they created.

An allied FC has no affiliation of ours: their campaign decides
(fleets.helpers.ally_fleets).
"""

from __future__ import annotations


def is_fleet_fc(user, fleet) -> bool:
    """True for the fleet's creator while they are in the community. On
    leave and alumni pilots are; a pilot without an affiliation isn't."""
    # Imported here: the feature registry imports fleet models.
    # pylint: disable=import-outside-toplevel
    from groups.helpers.feature_access import (
        COMMUNITY_FEATURE,
        feature_configured,
        is_community_member,
    )

    if not getattr(user, "is_authenticated", False) or not user.pk:
        return False
    if not fleet.created_by_id or fleet.created_by_id != user.pk:
        return False
    # Nobody is limited until the feature is wired to an affiliation.
    if fleet.ally_fleet or not feature_configured(COMMUNITY_FEATURE):
        return True
    return is_community_member(user, include_away=True)
