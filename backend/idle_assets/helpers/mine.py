"""What the Assets page shows a pilot of their own."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime

from django.utils import timezone

from eveonline.helpers.characters.identity import owned_by_q
from eveonline.models import (
    EveCharacter,
    EveCharacterSyncState,
    EveCorporation,
)
from freight.ships.rules import ASSETS, ASSETS_STALE_AFTER
from idle_assets.helpers.overview import Holding, holdings
from idle_assets.helpers.places import Place, Staging, viewer_stagings
from idle_assets.helpers.scopes import own_scope
from idle_assets.helpers.ships import destination, doctrine_hulls


@dataclass(frozen=True)
class ToBring:
    """The same hull, on one character, in one place."""

    ship: Holding
    to: Staging


@dataclass(frozen=True)
class Hangar:
    """The idle ships in one place."""

    place: Place
    ships: tuple[Holding, ...]

    @property
    def worth(self) -> int:
        return sum(ship.worth for ship in self.ships)

    @property
    def count(self) -> int:
        return sum(ship.count for ship in self.ships)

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


def idle_ships(user) -> tuple[list[ToBring], dict[int, Hangar]]:
    """What to bring to staging, dearest first, and by location what else
    could be sold there."""
    stagings, hulls = viewer_stagings(user), doctrine_hulls()
    bring = []
    by_place: dict[int, list[Holding]] = defaultdict(list)
    for row in holdings(user, own_scope(user)):
        if row.reason == "wrong_place":
            to = destination(row.kind.type_id, hulls, stagings)
            bring.append(ToBring(row, to))
        elif row.reason and row.reason != "in_safety":
            by_place[row.place.location_id].append(row)
    return bring, {
        location_id: Hangar(rows[0].place, tuple(rows))
        for location_id, rows in by_place.items()
    }


@dataclass(frozen=True)
class OwnCharacter:
    character_id: int
    name: str
    corporation_name: str
    # None when we can't read its assets, or haven't lately.
    read_at: datetime | None


def own_characters(user) -> list[OwnCharacter]:
    characters = list(
        EveCharacter.objects.filter(
            owned_by_q(user.id), esi_deleted=False
        ).order_by("character_name")
    )
    read = dict(
        EveCharacterSyncState.objects.filter(
            character__in=characters,
            section=ASSETS,
            synced_at__gte=timezone.now() - ASSETS_STALE_AFTER,
        ).values_list("character_id", "synced_at")
    )
    corporations = dict(
        EveCorporation.objects.filter(
            corporation_id__in={row.corporation_id for row in characters}
        ).values_list("corporation_id", "name")
    )
    return [
        OwnCharacter(
            character_id=row.character_id,
            name=row.character_name or "",
            corporation_name=corporations.get(row.corporation_id, ""),
            read_at=read.get(row.pk),
        )
        for row in characters
    ]
