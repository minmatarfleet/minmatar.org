"""Whose assets a person may see besides their own, worked out per request.

A CEO or director: characters in the corporations they lead. An organizer:
characters in the alliance. Both only while they are in the alliance
themselves. Pilots who keep theirs private, supercarriers and titans are left
out for everyone but superusers.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from django.db.models import Q

from eveonline.constants import FL33T_MEMBER_ALLIANCE_IDS
from eveonline.helpers.characters.identity import primary_characters_for_users
from eveonline.helpers.corporations.permissions import led_member_corporations
from groups.helpers.feature_access import can_use_feature
from idle_assets.helpers.access import FEATURE
from idle_assets.helpers.places import undisclosed_ids
from idle_assets.models import AssetOrganizer, AssetsRecord, PrivateAssets

ScopeName = Literal["corporation", "alliance"]


@dataclass(frozen=True)
class Scope:
    name: ScopeName
    # Empty for the whole alliance.
    corporation_ids: frozenset[int] = frozenset()
    sees_supers: bool = False
    hidden_user_ids: frozenset[int] = field(default=frozenset(), repr=False)
    hidden_location_ids: frozenset[int] = field(
        default=frozenset(), repr=False
    )

    def characters_q(self, prefix: str = "") -> Q:
        members = Q(
            **{f"{prefix}alliance_id__in": sorted(FL33T_MEMBER_ALLIANCE_IDS)}
        )
        if self.name == "alliance":
            return members
        return members & Q(
            **{f"{prefix}corporation_id__in": sorted(self.corporation_ids)}
        )


def _in_alliance(user) -> bool:
    main = primary_characters_for_users([user.id]).get(user.id)
    return bool(main and main.alliance_id in FL33T_MEMBER_ALLIANCE_IDS)


def is_organizer(user) -> bool:
    """On the list, and still a pilot who may use the pages: leaving or going
    on leave ends it on the next request."""
    return (
        AssetOrganizer.objects.filter(user=user).exists()
        and can_use_feature(user, FEATURE)
        and _in_alliance(user)
    )


def scope_for(user, name: str) -> Scope | None:
    """What this person may see under that tab, or None."""
    if not can_use_feature(user, FEATURE):
        return None
    corporation_ids: frozenset[int] = frozenset()
    if name == "corporation":
        corporation_ids = frozenset(
            led_member_corporations(user).values_list(
                "corporation_id", flat=True
            )
        )
        if not corporation_ids:
            return None
    elif name != "alliance" or not (user.is_superuser or is_organizer(user)):
        return None
    return Scope(
        name=name,
        corporation_ids=corporation_ids,
        sees_supers=user.is_superuser,
        hidden_user_ids=(
            frozenset()
            if user.is_superuser
            else frozenset(
                PrivateAssets.objects.values_list("user_id", flat=True)
            )
        ),
        hidden_location_ids=frozenset(undisclosed_ids(user)),
    )


def record(user, action: str, what: str) -> None:
    AssetsRecord.objects.create(by=user, action=action, what=what[:255])
