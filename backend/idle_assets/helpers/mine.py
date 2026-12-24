"""What the Assets page shows a pilot of their own."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass

from idle_assets.helpers.places import Place, Staging, viewer_stagings
from idle_assets.helpers.ships import (
    Ship,
    destination,
    doctrine_hulls,
    flown_lately,
    pilot_ships,
)

# What EVE charges for sending a wrap on to a station, of its value.
ASSET_SAFETY_PERCENT = 15


@dataclass(frozen=True)
class ToBring:
    """The same hull, on one character, in one place."""

    ship: Ship
    count: int
    to: Staging


@dataclass(frozen=True)
class Hangar:
    place: Place
    in_asset_safety: bool
    ships: tuple[Ship, ...]

    @property
    def worth(self) -> int:
        return sum(ship.worth * ship.quantity for ship in self.ships)

    @property
    def count(self) -> int:
        return sum(ship.quantity for ship in self.ships)

    @property
    def to_free(self) -> int:
        """What getting the ships out of asset safety costs, about."""
        if not self.in_asset_safety:
            return 0
        return self.worth * ASSET_SAFETY_PERCENT // 100

    def kinds(self) -> list[tuple[int, str, int]]:
        """(type, name, how many), dearest kind first."""
        counts: Counter = Counter()
        first = {}
        for ship in self.ships:
            counts[ship.type_id] += ship.quantity
            first.setdefault(ship.type_id, ship)
        rows = sorted(
            first.values(),
            key=lambda ship: (-ship.worth, ship.type_name),
        )
        return [
            (ship.type_id, ship.type_name, counts[ship.type_id])
            for ship in rows
        ]


def hangars(ships: list[Ship]) -> list[Hangar]:
    """The ships by place, the dearest place first. What is in asset safety
    is a place of its own."""
    by_place: dict[tuple[bool, int], list[Ship]] = defaultdict(list)
    for ship in ships:
        by_place[ship.in_asset_safety, ship.place.location_id].append(ship)
    out = [
        Hangar(rows[0].place, in_safety, tuple(rows))
        for (in_safety, _), rows in by_place.items()
    ]
    out.sort(key=lambda hangar: (-hangar.worth, hangar.place.full_name or ""))
    return out


def idle_ships(user) -> tuple[list[ToBring], list[Hangar]]:
    """What to bring to staging, dearest first, and what is left by place."""
    stagings = viewer_stagings(user)
    ships = [ship for ship in pilot_ships(user) if not ship.is_worthless]
    lately = flown_lately(user, ships)
    idle = [
        ship
        for ship in ships
        # Where a super sits is nothing to act on here, or to sell.
        if not ship.is_super
        and ship.type_id not in lately
        and not (stagings.holds(ship.place) and not ship.in_asset_safety)
    ]
    hulls = doctrine_hulls()
    bring: dict[tuple, list[Ship]] = defaultdict(list)
    rest = []
    for ship in idle:
        if (
            not ship.in_asset_safety
            and ship.place.system_id is not None
            and (ship.is_capital or ship.type_id in hulls)
            and destination(ship.type_id, hulls, stagings)
        ):
            bring[
                ship.type_id, ship.character_id, ship.place.location_id
            ].append(ship)
        else:
            rest.append(ship)
    cards = [
        ToBring(
            rows[0],
            sum(ship.quantity for ship in rows),
            destination(rows[0].type_id, hulls, stagings),
        )
        for rows in bring.values()
    ]
    cards.sort(key=lambda card: -card.ship.worth * card.count)
    return cards, hangars(rest)
