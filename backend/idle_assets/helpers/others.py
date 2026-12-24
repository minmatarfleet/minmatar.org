"""Other pilots' idle capitals, doctrine ships and fitting items, inside what
the viewer may see (`Scope`)."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Iterable

from django.contrib.auth.models import User
from django.db.models import F, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone
from eveuniverse.models import EveType

from eveonline.helpers.characters.identity import (
    owned_by_q,
    owner_user_ids,
    primary_refs_for_users,
)
from eveonline.models import EveCharacter, EveCharacterAsset
from idle_assets.helpers.places import Place, Stagings, places
from idle_assets.helpers.scopes import Scope
from idle_assets.helpers.ships import (
    CAPITAL_GROUP_IDS,
    IDLE_AFTER,
    SUPER_GROUP_IDS,
    doctrine_hulls,
    last_flown,
)
from idle_assets.models import AssetAsk
from industry.models import CharacterStock
from market.helpers.fitting_buy_needs import order_needs
from market.helpers.pricing import get_prices_by_type_id

# An answer, or none, is out of date after this, and we may ask again.
ASK_LASTS = timedelta(days=30)
SHIP_CATEGORY_ID = 6


@dataclass(frozen=True)
class Pile:
    """What one pilot has of one kind in one place, over their characters."""

    user_id: int
    type_id: int
    location_id: int
    count: int

    @property
    def key(self) -> tuple[int, int, int]:
        return (self.user_id, self.type_id, self.location_id)


@dataclass(frozen=True)
class PilotRow:
    pile: Pile
    pilot_id: int
    pilot_name: str
    type_name: str
    place: Place
    last_flown: datetime | None
    # None when nobody asked lately, "" while there is no answer.
    answer: str | None


def _piles(rows, location: str, units: str, scope: Scope) -> list[Pile]:
    """One row per owner, type and place. The database adds them up."""
    grouped = (
        rows.filter(
            scope.characters_q("character__"), character__esi_deleted=False
        )
        .annotate(
            owner=Coalesce(
                F("character__user_id"), F("character__token__user_id")
            ),
            place=(
                Coalesce(F(location), F("location_id"))
                if location != "location_id"
                else F("location_id")
            ),
        )
        .filter(owner__isnull=False)
        .order_by()
        .values_list("owner", "type_id", "place")
        .annotate(units=Sum(units))
    )
    piles = [
        Pile(*row)
        for row in grouped
        if row[0] not in scope.hidden_user_ids
        and row[2] not in scope.hidden_location_ids
    ]
    if not scope.hidden_system_ids:
        return piles
    found = places({pile.location_id for pile in piles})
    return [
        pile
        for pile in piles
        if found[pile.location_id].system_id not in scope.hidden_system_ids
    ]


def _ship_piles(type_ids: Iterable[int], scope: Scope) -> list[Pile]:
    return _piles(
        # Ships in asset safety can't be flown or moved before they are freed.
        EveCharacterAsset.objects.filter(
            type_id__in=list(type_ids), in_asset_safety=False
        ),
        "root_location_id",
        "quantity",
        scope,
    )


def flown_by_users(
    type_ids: Iterable[int],
    since: datetime | None = None,
    user_id: int | None = None,
) -> dict[tuple[int, int], datetime]:
    """(user, hull) -> when any of their characters last flew it with us."""
    characters = None
    if user_id is not None:
        characters = EveCharacter.objects.filter(
            owned_by_q(user_id)
        ).values_list("character_id", flat=True)
    by_character = last_flown(characters, type_ids, since)
    owners = owner_user_ids({character for character, _ in by_character})
    out: dict[tuple[int, int], datetime] = {}
    for (character_id, type_id), at in by_character.items():
        user_id = owners.get(character_id)
        if user_id:
            key = (user_id, type_id)
            out[key] = max(at, out.get(key, at))
    return out


def _latest_answers(piles: list[Pile]) -> dict[tuple[int, int, int], str]:
    asks = AssetAsk.objects.filter(
        pilot_id__in={pile.user_id for pile in piles},
        created_at__gte=timezone.now() - ASK_LASTS,
    ).order_by("created_at", "id")
    return {
        (ask.pilot_id, ask.type_id, ask.from_location_id): ask.answer
        for ask in asks
    }


def pilot_rows(
    piles: list[Pile], flown: dict[tuple[int, int], datetime] | None = None
) -> list[PilotRow]:
    """With names, the biggest pile first."""
    user_ids = {pile.user_id for pile in piles}
    # Somebody without a main is still somebody: they are in the totals.
    mains = {
        user_id: (0, username)
        for user_id, username in User.objects.filter(
            id__in=user_ids
        ).values_list("id", "username")
    } | primary_refs_for_users(user_ids)
    names = dict(
        EveType.objects.filter(
            id__in={pile.type_id for pile in piles}
        ).values_list("id", "name")
    )
    found = places({pile.location_id for pile in piles})
    answers = _latest_answers(piles)
    rows = [
        PilotRow(
            pile=pile,
            pilot_id=mains[pile.user_id][0],
            pilot_name=mains[pile.user_id][1],
            type_name=names.get(pile.type_id, str(pile.type_id)),
            place=found[pile.location_id],
            last_flown=(flown or {}).get((pile.user_id, pile.type_id)),
            answer=answers.get(pile.key),
        )
        for pile in piles
        if pile.user_id in mains
    ]
    rows.sort(key=lambda row: (-row.pile.count, row.pilot_name))
    return rows


# Capitals -------------------------------------------------------------------


@dataclass(frozen=True)
class CapitalPlace:
    place: Place
    # Group -> how many.
    groups: Counter
    idle: int

    @property
    def total(self) -> int:
        return sum(self.groups.values())


@dataclass(frozen=True)
class Capitals:
    piles: list[Pile]
    idle: list[Pile]
    flown: dict[tuple[int, int], datetime]
    groups: dict[int, int]

    def places(self) -> list[CapitalPlace]:
        """By place, the most capitals first."""
        groups: dict[int, Counter] = defaultdict(Counter)
        idle: Counter = Counter()
        for pile in self.piles:
            groups[pile.location_id][self.groups[pile.type_id]] += pile.count
        for pile in self.idle:
            idle[pile.location_id] += pile.count
        found = places(groups)
        out = [
            CapitalPlace(found[location_id], counts, idle[location_id])
            for location_id, counts in groups.items()
        ]
        out.sort(key=lambda row: (-row.total, row.place.system_name or "~"))
        return out


def capitals(scope: Scope) -> Capitals:
    wanted = CAPITAL_GROUP_IDS | (
        SUPER_GROUP_IDS if scope.sees_supers else frozenset()
    )
    groups = dict(
        EveType.objects.filter(eve_group_id__in=wanted).values_list(
            "id", "eve_group_id"
        )
    )
    piles = _ship_piles(groups, scope)
    flown = flown_by_users({pile.type_id for pile in piles})
    since = timezone.now() - IDLE_AFTER
    return Capitals(
        piles=piles,
        idle=[
            pile
            for pile in piles
            if not (at := flown.get((pile.user_id, pile.type_id)))
            or at < since
        ],
        flown=flown,
        groups=groups,
    )


# Doctrine ships -------------------------------------------------------------


@dataclass(frozen=True)
class DoctrineShip:
    type_id: int
    type_name: str
    # One per staging the viewer may know about, in their order.
    at: list[int]
    elsewhere: int


@dataclass(frozen=True)
class DoctrineShips:
    ships: list[DoctrineShip]
    # Ships nobody flies, away from where we fly.
    far: list[Pile]


def doctrine_ships(
    scope: Scope, stagings: Stagings, type_id: int | None = None
) -> DoctrineShips:
    """Subcapital doctrine hulls; `type_id` for one of them."""
    hulls = dict(
        EveType.objects.filter(id__in=list(doctrine_hulls().at))
        .exclude(eve_group_id__in=CAPITAL_GROUP_IDS | SUPER_GROUP_IDS)
        .values_list("id", "name")
    )
    if type_id is not None:
        hulls = {key: name for key, name in hulls.items() if key == type_id}
    piles = _ship_piles(hulls, scope)
    found = places({pile.location_id for pile in piles})
    flown = flown_by_users(
        {pile.type_id for pile in piles}, timezone.now() - IDLE_AFTER
    )
    at: dict[int, Counter] = defaultdict(Counter)
    far = []
    for pile in piles:
        place = found[pile.location_id]
        staging = next(
            (row for row in stagings.all if row.has(place)),
            None,
        )
        if staging:
            at[pile.type_id][staging.location_id] += pile.count
        elif (pile.user_id, pile.type_id) not in flown:
            far.append(pile)
    elsewhere: Counter = Counter()
    for pile in far:
        elsewhere[pile.type_id] += pile.count
    ships = [
        DoctrineShip(
            type_id=key,
            type_name=name,
            at=[at[key][staging.location_id] for staging in stagings.all],
            elsewhere=elsewhere[key],
        )
        for key, name in hulls.items()
        if elsewhere[key]
    ]
    ships.sort(key=lambda ship: (-ship.elsewhere, ship.type_name))
    return DoctrineShips(ships=ships, far=far)


# Fitting items --------------------------------------------------------------


@dataclass(frozen=True)
class NeededFromPilots:
    type_id: int
    type_name: str
    need: int
    have: int
    # At Jita's price, for all the pilots have.
    worth: int


def needed_from_pilots(
    scope: Scope, type_id: int | None = None
) -> tuple[list[NeededFromPilots], list[Pile]]:
    need: Counter = Counter()
    own: dict[int, Counter] = defaultdict(Counter)
    for order in order_needs():
        need.update(order.units)
        own[order.owner_id].update(order.units)
    if type_id is not None:
        need = Counter({type_id: need[type_id]} if need[type_id] else {})
    # An order can want the hull too. Whose hulls lie where is for the other
    # lists, which know which ones to leave out.
    hulls = EveType.objects.filter(
        id__in=list(need), eve_group__eve_category_id=SHIP_CATEGORY_ID
    ).values_list("id", flat=True)
    for hull in hulls:
        del need[hull]
    piles = _piles(
        CharacterStock.objects.filter(type_id__in=list(need)),
        "location_id",
        "quantity",
        scope,
    )
    # Nobody sells to their own order.
    piles = [
        pile
        for pile in piles
        if need[pile.type_id] > own[pile.user_id][pile.type_id]
    ]
    have: Counter = Counter()
    for pile in piles:
        have[pile.type_id] += pile.count
    names = dict(
        EveType.objects.filter(id__in=list(have)).values_list("id", "name")
    )
    prices = get_prices_by_type_id(sorted(have))
    items = [
        NeededFromPilots(
            type_id=key,
            type_name=names.get(key, str(key)),
            need=need[key],
            have=units,
            worth=units * prices.get(key, 0),
        )
        for key, units in have.items()
    ]
    items.sort(key=lambda item: (-item.worth, item.type_name))
    return items, piles
