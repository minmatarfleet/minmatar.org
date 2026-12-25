"""Whose assets a person may see besides their own, worked out per request.

A CEO or director: characters in the corporations they lead. An organizer:
characters in the alliance. Both only while they are in the alliance
themselves. Pilots who keep theirs private, supercarriers and titans are left
out for everyone. A superuser sees no more than anybody else: they edit the
list of organizers, and can put themselves on it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from django.db.models import F, Q

from eveonline.constants import FL33T_MEMBER_ALLIANCE_IDS
from eveonline.helpers.characters.identity import (
    owned_by_q,
    primary_characters_for_users,
)
from eveonline.helpers.corporations.permissions import led_member_corporations
from groups.helpers.feature_access import can_use_feature
from idle_assets.helpers.access import FEATURE
from idle_assets.helpers.places import undisclosed
from idle_assets.models import AssetOrganizer, AssetsRecord, PrivateAssets

ScopeName = Literal["corporation", "alliance"]
TabName = Literal["mine", "corporation", "alliance"]


@dataclass(frozen=True)
class Scope:
    name: TabName
    # Empty for the whole alliance.
    corporation_ids: frozenset[int] = frozenset()
    # Only for a pilot's own.
    user_id: int | None = None
    hidden_user_ids: frozenset[int] = field(default=frozenset(), repr=False)
    hidden_location_ids: frozenset[int] = field(
        default=frozenset(), repr=False
    )
    hidden_system_ids: frozenset[int] = field(default=frozenset(), repr=False)

    def characters_q(self, prefix: str = "") -> Q:
        if self.name == "mine":
            return owned_by_q(self.user_id, prefix)
        members = Q(
            **{f"{prefix}alliance_id__in": sorted(FL33T_MEMBER_ALLIANCE_IDS)}
        )
        if self.name == "alliance":
            return members
        return members & Q(
            **{f"{prefix}corporation_id__in": sorted(self.corporation_ids)}
        )


def in_alliance(user) -> bool:
    main = primary_characters_for_users([user.id]).get(user.id)
    return bool(main and main.alliance_id in FL33T_MEMBER_ALLIANCE_IDS)


def is_organizer(user) -> bool:
    """On the list, and still a pilot who may use the pages: leaving or going
    on leave ends it on the next request."""
    return (
        AssetOrganizer.objects.filter(user=user).exists()
        and can_use_feature(user, FEATURE)
        and in_alliance(user)
    )


def _led_corporation_ids(user) -> frozenset[int]:
    """Where a character of theirs is CEO or director and still a member:
    the roles are read from ESI now and then, so someone who left can stay on
    a corporation's list for a while."""
    member = F("corporation_id")
    return frozenset(
        led_member_corporations(user)
        .filter(
            (owned_by_q(user.id, "ceo__") & Q(ceo__corporation_id=member))
            | (
                owned_by_q(user.id, "directors__")
                & Q(directors__corporation_id=member)
            )
        )
        .values_list("corporation_id", flat=True)
    )


def own_scope(user) -> Scope:
    """A pilot's own characters, wherever they are, with nothing left out."""
    return Scope(name="mine", user_id=user.id)


def scope_for(user, name: str) -> Scope | None:
    """What this person may see under that tab, or None."""
    if not can_use_feature(user, FEATURE):
        return None
    corporation_ids: frozenset[int] = frozenset()
    if name == "corporation":
        corporation_ids = _led_corporation_ids(user)
        if not corporation_ids:
            return None
    elif name != "alliance" or not is_organizer(user):
        return None
    hidden_location_ids, hidden_system_ids = undisclosed(user)
    return Scope(
        name=name,
        corporation_ids=corporation_ids,
        hidden_user_ids=frozenset(
            PrivateAssets.objects.values_list("user_id", flat=True)
        ),
        hidden_location_ids=hidden_location_ids,
        hidden_system_ids=hidden_system_ids,
    )


def tab_scope(user, tab: TabName) -> Scope | None:
    return own_scope(user) if tab == "mine" else scope_for(user, tab)


def record(user, action: str, what: str) -> None:
    AssetsRecord.objects.create(by=user, action=action, what=what[:255])
