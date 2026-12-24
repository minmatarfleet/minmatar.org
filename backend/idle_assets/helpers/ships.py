"""Pilots' ships, what they are worth, and when each hull last flew with us.

A ship is idle when its pilot hasn't flown that hull in one of our fleets for
90 days. ESI doesn't say when a ship was last flown, or which of two Typhoons
was.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Iterable

from django.db.models import Max, Q
from django.db.models.functions import Coalesce, Greatest
from django.utils import timezone
from eveuniverse.models import EveType

from eveonline.helpers.characters.identity import owned_by_q
from eveonline.models import EveCharacter, EveCharacterAsset
from fittings.models import EveDoctrine, EveDoctrineFitting
from fleets.models import (
    EveFleetInstanceMember,
    EveFleetInstanceMemberShipSnapshot,
)
from idle_assets.helpers.places import Place, Stagings, places
from intel.capitals.constants import (
    CAPITAL_GROUP_IDS as ALL_CAPITAL_GROUP_IDS,
)
from market.helpers.pricing import get_prices_by_type_id

IDLE_AFTER = timedelta(days=90)
DREADNOUGHT_GROUP_IDS = frozenset({485, 4594})
CARRIER_GROUP_ID, FORCE_AUXILIARY_GROUP_ID = 547, 1538
# Supercarriers and titans: only their pilot and superusers see where one is.
SUPER_GROUP_IDS = frozenset({659, 30})
# Dreadnoughts, lancers too, carriers and force auxiliaries.
CAPITAL_GROUP_IDS = frozenset(ALL_CAPITAL_GROUP_IDS) - SUPER_GROUP_IDS
# Corvettes, capsules and shuttles: nothing to move or to sell.
WORTHLESS_GROUP_IDS = frozenset({237, 29, 31})


@dataclass(frozen=True)
class Ship:
    item_id: int | None
    type_id: int
    type_name: str
    group_id: int | None
    character_id: int
    character_name: str
    place: Place
    in_asset_safety: bool
    here_since: datetime | None
    # Packaged ships of a kind stack.
    quantity: int
    # Jita's price of one hull alone: assets don't say how it is fitted.
    worth: int

    @property
    def is_capital(self) -> bool:
        return self.group_id in CAPITAL_GROUP_IDS

    @property
    def is_super(self) -> bool:
        return self.group_id in SUPER_GROUP_IDS

    @property
    def is_worthless(self) -> bool:
        return self.group_id in WORTHLESS_GROUP_IDS


def pilot_ships(user) -> list[Ship]:
    """Every ship on the pilot's characters, dearest first."""
    rows = list(
        EveCharacterAsset.objects.filter(
            owned_by_q(user.id, "character__"),
            character__esi_deleted=False,
        ).values_list(
            "item_id",
            "type_id",
            "type_name",
            "character__character_id",
            "character__character_name",
            "root_location_id",
            "location_id",
            "in_asset_safety",
            "here_since",
            "quantity",
        )
    )
    type_ids = {row[1] for row in rows}
    groups = dict(
        EveType.objects.filter(id__in=type_ids).values_list(
            "id", "eve_group_id"
        )
    )
    prices = get_prices_by_type_id(sorted(type_ids))
    found = places({row[5] or row[6] for row in rows})
    ships = [
        Ship(
            item_id=row[0],
            type_id=row[1],
            type_name=row[2],
            group_id=groups.get(row[1]),
            character_id=row[3],
            character_name=row[4],
            place=found[row[5] or row[6]],
            in_asset_safety=row[7],
            here_since=row[8],
            quantity=row[9],
            worth=prices.get(row[1], 0),
        )
        for row in rows
    ]
    ships.sort(key=lambda ship: (-ship.worth, ship.type_name))
    return ships


def last_flown(
    character_ids: Iterable[int] | None,
    type_ids: Iterable[int] | None = None,
    since: datetime | None = None,
) -> dict[tuple[int, int], datetime]:
    """(character, hull) -> when it was last seen in one of our fleets.
    None for every character."""
    members = EveFleetInstanceMember.objects.all()
    changes = EveFleetInstanceMemberShipSnapshot.objects.all()
    if character_ids is not None:
        ids = list(character_ids)
        members = members.filter(character_id__in=ids)
        changes = changes.filter(member__character_id__in=ids)
    if since is not None:
        members = members.filter(
            Q(join_time__gte=since) | Q(last_seen_at__gte=since)
        )
        changes = changes.filter(created_at__gte=since)
    if type_ids is not None:
        wanted = list(type_ids)
        members = members.filter(ship_type_id__in=wanted)
        changes = changes.filter(ship_type_id__in=wanted)
    out: dict[tuple[int, int], datetime] = {}
    for rows in (
        members.values_list("character_id", "ship_type_id").annotate(
            at=Max(
                Greatest("join_time", Coalesce("last_seen_at", "join_time"))
            )
        ),
        changes.values_list("member__character_id", "ship_type_id").annotate(
            at=Max("created_at")
        ),
    ):
        for character_id, type_id, at in rows:
            key = (character_id, type_id)
            out[key] = max(at, out.get(key, at))
    return out


def flown_lately(user, ships: list[Ship]) -> set[int]:
    """The hulls among one pilot's ships that any of their characters flew
    with us lately."""
    if not ships:
        return set()
    flown = last_flown(
        EveCharacter.objects.filter(owned_by_q(user.id)).values_list(
            "character_id", flat=True
        ),
        {ship.type_id for ship in ships},
        since=timezone.now() - IDLE_AFTER,
    )
    return {type_id for _, type_id in flown}


@dataclass(frozen=True)
class DoctrineHulls:
    """The hulls of our doctrines, and which of them we fly at a location."""

    at: dict[int, frozenset[int]]

    def __contains__(self, type_id: int) -> bool:
        return type_id in self.at


def doctrine_hulls() -> DoctrineHulls:
    rows = list(
        EveDoctrineFitting.objects.filter(
            doctrine__deleted__isnull=True, fitting__deleted__isnull=True
        ).values_list("doctrine_id", "fitting__ship_id")
    )
    locations: dict[int, set[int]] = defaultdict(set)
    for (
        doctrine_id,
        location_id,
    ) in EveDoctrine.locations.through.objects.filter(
        evedoctrine_id__in={doctrine_id for doctrine_id, _ in rows}
    ).values_list(
        "evedoctrine_id", "evelocation_id"
    ):
        locations[doctrine_id].add(location_id)
    at: dict[int, set[int]] = defaultdict(set)
    for doctrine_id, type_id in rows:
        at[type_id] |= locations[doctrine_id]
    return DoctrineHulls(
        {type_id: frozenset(ids) for type_id, ids in at.items()}
    )


def destination(type_id: int, hulls: DoctrineHulls, stagings: Stagings):
    """Where we want this hull: the deployment its doctrine is flown at,
    else the home staging."""
    wanted = hulls.at.get(type_id, frozenset())
    for staging in stagings.deployments:
        if staging.location_id in wanted:
            return staging
    return stagings.home
