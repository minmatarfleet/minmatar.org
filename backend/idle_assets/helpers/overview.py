"""Every ship a person may see, who has it, and why it is idle, for the three
Assets tabs: a pilot's own, their corporation's and the alliance's."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Callable, Iterable, Literal

from django.contrib.auth.models import User
from django.db.models import F, Q, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone
from eveuniverse.models import EveType

from eveonline.helpers.characters.identity import (
    owned_by_q,
    primary_refs_for_users,
)
from eveonline.models import EveCharacter, EveCharacterAsset, EveCorporation
from idle_assets.helpers.hull_use import Use, hull_uses, saved_hull_uses
from idle_assets.helpers.others import SHIP_CATEGORY_ID, Pile
from idle_assets.helpers.places import (
    Place,
    Stagings,
    places,
    viewer_stagings,
)
from idle_assets.helpers.scopes import Scope
from idle_assets.helpers.ships import (
    CAPITAL_GROUP_IDS,
    IDLE_AFTER,
    SUPER_GROUP_IDS,
    WORTHLESS_GROUP_IDS,
    DoctrineHulls,
    destination,
    doctrine_hulls,
)
from market.helpers.pricing import get_prices_by_type_id

GroupBy = Literal["corporation", "pilot", "character", "place", "ship"]
Reason = Literal[
    "wrong_place", "never_used", "not_used_lately", "cannot_fly", "in_safety"
]
# In the order the pages show them.
REASONS: tuple[Reason, ...] = (
    "wrong_place",
    "never_used",
    "not_used_lately",
    "cannot_fly",
    "in_safety",
)


@dataclass(frozen=True)
class Kind:
    type_id: int
    name: str
    group_id: int
    group_name: str


@dataclass(frozen=True)
class Holding:
    """What one character has of one kind of ship in one place."""

    kind: Kind
    count: int
    worth: int
    place: Place
    in_asset_safety: bool
    character_id: int
    character_name: str
    corporation_id: int
    corporation_name: str
    user_id: int
    # The pilot's main.
    pilot_id: int
    pilot_name: str
    # None while we haven't looked yet.
    use: Use | None
    # None for a ship that isn't idle.
    reason: Reason | None = None

    @property
    def words(self) -> str:
        """What the search looks in."""
        return " ".join(
            filter(
                None,
                (
                    self.kind.name,
                    self.kind.group_name,
                    self.place.system_name,
                    self.place.station,
                    self.character_name,
                    self.pilot_name,
                    self.corporation_name,
                ),
            )
        ).lower()


def why_idle(
    type_id: int,
    group_id: int | None,
    place: Place,
    in_asset_safety: bool,
    use: Use | None,
    hulls: DoctrineHulls,
    stagings: Stagings,
    since: datetime,
) -> Reason | None:
    """The first reason that fits, by what the pilot would have to do first:
    get it out, train for it, move it."""
    if in_asset_safety:
        return "in_safety"
    if group_id in SUPER_GROUP_IDS or group_id in WORTHLESS_GROUP_IDS:
        return None
    if use is None or (use.last_used and use.last_used >= since):
        return None
    if use.can_fly is False:
        return "cannot_fly"
    if (
        place.system_id is not None
        and not stagings.holds(place)
        and (group_id in CAPITAL_GROUP_IDS or type_id in hulls)
        and destination(type_id, hulls, stagings)
    ):
        return "wrong_place"
    return "not_used_lately" if use.last_used else "never_used"


def _kinds() -> dict[int, Kind]:
    return {
        row[0]: Kind(*row)
        for row in EveType.objects.filter(
            eve_group__eve_category_id=SHIP_CATEGORY_ID
        ).values_list("id", "name", "eve_group_id", "eve_group__name")
    }


def holdings(
    user,
    scope: Scope,
    corporation_id: int | None = None,
    only: dict[str, int] | None = None,
) -> list[Holding]:
    """Every ship in the scope, dearest first. `only` is one group, by what
    the page groups by: it saves reading the rest of the alliance."""
    only = only or {}
    mine = scope.name == "mine"
    who = scope.characters_q()
    if corporation_id is not None:
        who &= Q(corporation_id=corporation_id)
    if "corporation" in only:
        who &= Q(corporation_id=only["corporation"])
    if "character" in only:
        who &= Q(character_id=only["character"])
    if "pilot" in only:
        who &= owned_by_q(only["pilot"])
    characters = {
        row[0]: row[1:]
        for row in EveCharacter.objects.filter(who, esi_deleted=False)
        .annotate(owner=Coalesce(F("user_id"), F("token__user_id")))
        .filter(owner__isnull=False)
        .values_list(
            "pk", "character_id", "character_name", "corporation_id", "owner"
        )
        if row[4] not in scope.hidden_user_ids
    }
    kinds = _kinds()
    if not mine:
        kinds = {
            type_id: kind
            for type_id, kind in kinds.items()
            if kind.group_id not in SUPER_GROUP_IDS
        }
    rows = [
        row
        for row in EveCharacterAsset.objects.filter(
            character__in=EveCharacter.objects.filter(who)
        )
        .annotate(place=Coalesce(F("root_location_id"), F("location_id")))
        .filter(
            **({"type_id": only["ship"]} if "ship" in only else {}),
            **({"place": only["place"]} if "place" in only else {}),
        )
        .order_by()
        .values_list("character_id", "type_id", "place", "in_asset_safety")
        .annotate(units=Sum("quantity"))
        if row[0] in characters
        and row[1] in kinds
        and row[2] not in scope.hidden_location_ids
    ]
    found = places({row[2] for row in rows})
    user_ids = {characters[row[0]][3] for row in rows}
    names = dict(
        User.objects.filter(id__in=user_ids).values_list("id", "username")
    )
    mains = primary_refs_for_users(user_ids)
    corporations = dict(
        EveCorporation.objects.filter(
            corporation_id__in={row[2] for row in characters.values()}
        ).values_list("corporation_id", "name")
    )
    uses = (hull_uses if mine else saved_hull_uses)(user_ids)
    prices = get_prices_by_type_id(sorted({row[1] for row in rows}))
    hulls, stagings = doctrine_hulls(), viewer_stagings(user)
    since = timezone.now() - IDLE_AFTER
    out = []
    for pk, type_id, location_id, in_asset_safety, units in rows:
        place = found[location_id]
        if place.system_id in scope.hidden_system_ids:
            continue
        character_id, character_name, corporation, owner = characters[pk]
        pilot_id, pilot_name = mains.get(owner, (0, names.get(owner, "")))
        use = uses.get((owner, type_id))
        out.append(
            Holding(
                kind=kinds[type_id],
                count=units,
                worth=units * int(prices.get(type_id, 0)),
                place=place,
                in_asset_safety=in_asset_safety,
                character_id=character_id,
                character_name=character_name or "",
                corporation_id=corporation or 0,
                corporation_name=corporations.get(corporation, ""),
                user_id=owner,
                pilot_id=pilot_id,
                pilot_name=pilot_name,
                use=use,
                reason=why_idle(
                    type_id,
                    kinds[type_id].group_id,
                    place,
                    in_asset_safety,
                    use,
                    hulls,
                    stagings,
                    since,
                ),
            )
        )
    out.sort(key=lambda row: (-row.worth, row.kind.name, row.character_name))
    return out


def filtered(
    rows: Iterable[Holding], reason: str | None = None, find: str = ""
) -> list[Holding]:
    words = find.lower().split()
    return [
        row
        for row in rows
        if (not reason or row.reason == reason)
        and all(word in row.words for word in words)
    ]


# What a row is listed under, per grouping.
KEYS: dict[str, Callable[[Holding], int]] = {
    "corporation": lambda row: row.corporation_id,
    "pilot": lambda row: row.user_id,
    "character": lambda row: row.character_id,
    "place": lambda row: row.place.location_id,
    "ship": lambda row: row.kind.type_id,
}


@dataclass(frozen=True)
class Group:
    key: int
    first: Holding
    ships: int
    worth: int
    pilots: int
    characters: int
    corporation_ids: frozenset[int]
    # The dearest kinds.
    best: list[Kind]


def groups(rows: Iterable[Holding], by: str) -> list[Group]:
    """The rows under what they are grouped by, the dearest group first."""
    key = KEYS[by]
    lists: dict[int, list[Holding]] = defaultdict(list)
    for row in rows:
        lists[key(row)].append(row)
    out = [
        Group(
            key=group_key,
            first=held[0],
            ships=sum(row.count for row in held),
            worth=sum(row.worth for row in held),
            pilots=len({row.user_id for row in held}),
            characters=len({row.character_id for row in held}),
            corporation_ids=frozenset(row.corporation_id for row in held),
            best=_best(held),
        )
        for group_key, held in lists.items()
    ]
    out.sort(key=lambda group: (-group.worth, -group.ships, group.key))
    return out


def _best(held: list[Holding], shown: int = 4) -> list[Kind]:
    each = {row.kind: row.worth / max(row.count, 1) for row in held}
    return sorted(each, key=lambda kind: (-each[kind], kind.name))[:shown]


def by_reason(rows: Iterable[Holding]) -> list[tuple[Reason, int, int]]:
    """(reason, ships, worth), every reason."""
    ships: Counter = Counter()
    worth: Counter = Counter()
    for row in rows:
        if row.reason:
            ships[row.reason] += row.count
            worth[row.reason] += row.worth
    return [(reason, ships[reason], worth[reason]) for reason in REASONS]


def askable(
    rows: Iterable[Holding], stagings: Stagings
) -> dict[tuple[int, int, int], Pile]:
    """The idle ships a pilot can be asked to bring: not from asset safety,
    and not those that lie where we fly."""
    piles: dict[tuple[int, int, int], Pile] = {}
    for row in rows:
        if row.reason in (None, "in_safety") or stagings.holds(row.place):
            continue
        pile = Pile(
            row.user_id, row.kind.type_id, row.place.location_id, row.count
        )
        seen = piles.get(pile.key)
        piles[pile.key] = (
            replace(pile, count=pile.count + seen.count) if seen else pile
        )
    return piles
