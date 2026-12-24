"""Where a ship lies, by what pilots call it, and where we fly."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from eveuniverse.models import EveSolarSystem, EveStation

from eveonline.models import EveLocation
from structures.models import EveStructure
from structures.stagings import stagings_for

NPC_STATIONS = range(60_000_000, 70_000_000)


@dataclass(frozen=True)
class Place:
    location_id: int
    # None for a structure we can't read the name of.
    system_id: int | None = None
    system_name: str | None = None
    # What the station is called without its system: "Brutor Tribe Treasury".
    station: str | None = None
    # As in the EVE client, which is what a contract asks for.
    full_name: str | None = None

    @property
    def is_npc_station(self) -> bool:
        return self.location_id in NPC_STATIONS


def _short(name: str) -> str:
    return name.rsplit(" - ", 1)[-1]


def places(location_ids: Iterable[int]) -> dict[int, Place]:
    """Every one of these locations, in four queries at most."""
    ids = {int(location_id) for location_id in location_ids}
    named: dict[int, tuple[int, str]] = {}
    ours = list(
        EveLocation.objects.filter(location_id__in=ids).values_list(
            "location_id",
            "solar_system_id",
            "location_name",
            "solar_system_name",
        )
    )
    for rows in (
        EveStructure.objects.filter(id__in=ids).values_list(
            "id", "system_id", "name"
        ),
        EveStation.objects.filter(id__in=ids).values_list(
            "id", "eve_solar_system_id", "name"
        ),
        (row[:3] for row in ours),
    ):
        named.update(
            (location_id, (system_id, name))
            for location_id, system_id, name in rows
        )
    systems = {row[1]: row[3] for row in ours} | dict(
        EveSolarSystem.objects.filter(
            id__in={system_id for system_id, _ in named.values()}
        ).values_list("id", "name")
    )
    out = {}
    for location_id in ids:
        if location_id not in named:
            out[location_id] = Place(location_id)
            continue
        system_id, name = named[location_id]
        out[location_id] = Place(
            location_id=location_id,
            system_id=system_id,
            # Players' structures start with their system.
            system_name=systems.get(system_id, name.split(" - ")[0]),
            station=_short(name),
            full_name=name,
        )
    return out


def security_of(found: Iterable[Place]) -> dict[int, float]:
    """System -> its security status."""
    return dict(
        EveSolarSystem.objects.filter(
            id__in={place.system_id for place in found if place.system_id}
        ).values_list("id", "security_status")
    )


@dataclass(frozen=True)
class Staging:
    location_id: int
    system_id: int | None
    name: str

    def has(self, place: Place) -> bool:
        """In its system, whichever station it is."""
        return self.location_id == place.location_id or (
            place.system_id is not None and self.system_id == place.system_id
        )


@dataclass(frozen=True)
class Stagings:
    """Where we fly, as far as this viewer may be told."""

    home: Staging | None
    deployments: tuple[Staging, ...]

    @property
    def all(self) -> tuple[Staging, ...]:
        return ((self.home,) if self.home else ()) + self.deployments

    def holds(self, place: Place) -> bool:
        """In a system we fly from, whichever station it is."""
        return any(staging.has(place) for staging in self.all)


def undisclosed(user) -> tuple[frozenset[int], frozenset[int]]:
    """Locations and systems of deployments this user may not know about.
    Ships anywhere in those systems are left out of what they see: many of
    ours in one odd place would give it away."""
    seen = viewer_stagings(user)
    known = {staging.location_id for staging in seen.all}
    rows = [
        row
        for row in EveLocation.objects.filter(
            deployment_active=True, staging_active=False
        ).values_list("location_id", "solar_system_id")
        if row[0] not in known
    ]
    return (
        frozenset(location_id for location_id, _ in rows),
        frozenset(system_id for _, system_id in rows if system_id)
        - {staging.system_id for staging in seen.all},
    )


def viewer_stagings(user) -> Stagings:
    """The home staging and the deployments this user may know about."""
    seen = stagings_for(user)
    rows = ([seen.home] if seen.home else []) + seen.deployments
    systems = dict(
        EveLocation.objects.filter(
            location_id__in=[row["location_id"] for row in rows]
        ).values_list("location_id", "solar_system_id")
    )
    found = [
        Staging(
            location_id=row["location_id"],
            system_id=systems.get(row["location_id"]),
            name=row["solar_system_name"],
        )
        for row in rows
    ]
    return Stagings(
        home=found[0] if seen.home else None,
        deployments=tuple(found[1:] if seen.home else found),
    )
