"""What the Assets page shows a pilot of their own."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime

from django.utils import timezone

from eveonline.helpers.characters.identity import owned_by_q
from eveonline.models import EveCharacter, EveCharacterSyncState
from freight.ships.rules import ASSETS, ASSETS_STALE_AFTER
from idle_assets.helpers.overview import Holding, holdings
from idle_assets.helpers.places import Place, Staging, viewer_stagings
from idle_assets.helpers.scopes import own_scope
from idle_assets.helpers.ships import destination, doctrine_hulls

# What EVE charges for sending a wrap on to a station, of its value.
ASSET_SAFETY_PERCENT = 15


@dataclass(frozen=True)
class ToBring:
    """The same hull, on one character, in one place."""

    ship: Holding
    to: Staging


@dataclass(frozen=True)
class Hangar:
    place: Place
    in_asset_safety: bool
    ships: tuple[Holding, ...]

    @property
    def worth(self) -> int:
        return sum(ship.worth for ship in self.ships)

    @property
    def count(self) -> int:
        return sum(ship.count for ship in self.ships)

    @property
    def to_free(self) -> int:
        """What getting the ships out of asset safety costs, about."""
        if not self.in_asset_safety:
            return 0
        return self.worth * ASSET_SAFETY_PERCENT // 100

    def kinds(self) -> list[tuple[int, str, int]]:
        """(type, name, how many), dearest kind first."""
        counts: Counter = Counter()
        for ship in self.ships:
            counts[ship.kind] += ship.count
        worth = {ship.kind: ship.worth / ship.count for ship in self.ships}
        return [
            (kind.type_id, kind.name, counts[kind])
            for kind in sorted(
                counts, key=lambda kind: (-worth[kind], kind.name)
            )
        ]


def hangars(ships: list[Holding]) -> list[Hangar]:
    """The ships by place, the dearest place first. What is in asset safety
    is a place of its own."""
    by_place: dict[tuple[bool, int], list[Holding]] = defaultdict(list)
    for ship in ships:
        by_place[ship.in_asset_safety, ship.place.location_id].append(ship)
    out = [
        Hangar(rows[0].place, in_safety, tuple(rows))
        for (in_safety, _), rows in by_place.items()
    ]
    out.sort(key=lambda hangar: (-hangar.worth, hangar.place.full_name or ""))
    return out


def idle_ships(
    user, reason: str | None = None
) -> tuple[list[ToBring], list[Hangar]]:
    """What to bring to staging, dearest first, and the rest by place."""
    stagings, hulls = viewer_stagings(user), doctrine_hulls()
    idle = [
        row
        for row in holdings(user, own_scope(user))
        if row.reason and reason in (None, row.reason)
    ]
    bring = [
        ToBring(row, destination(row.kind.type_id, hulls, stagings))
        for row in idle
        if row.reason == "wrong_place"
    ]
    return bring, hangars([row for row in idle if row.reason != "wrong_place"])


@dataclass(frozen=True)
class AssetsRead:
    """How fresh what we know of a pilot's characters is."""

    # The oldest of them. None when we read nobody's.
    at: datetime | None
    # (character id, name) of those we can't read, or not lately.
    unread: list[tuple[int, str]]


def assets_read(user) -> AssetsRead:
    characters = dict(
        EveCharacter.objects.filter(owned_by_q(user.id), esi_deleted=False)
        .order_by("character_name")
        .values_list("character_id", "character_name")
    )
    read = dict(
        EveCharacterSyncState.objects.filter(
            character__character_id__in=list(characters),
            section=ASSETS,
            synced_at__gte=timezone.now() - ASSETS_STALE_AFTER,
        ).values_list("character__character_id", "synced_at")
    )
    return AssetsRead(
        at=min(read.values(), default=None),
        unread=[
            (character_id, name or "")
            for character_id, name in characters.items()
            if character_id not in read
        ],
    )
