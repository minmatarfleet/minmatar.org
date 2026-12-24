"""Whether a pilot is ready for a doctrine, and the one thing to fix if not.

Ready: one of the pilot's characters can fly one of its ships, and one of
them has that hull where the doctrine is flown from. Capitals and alts don't
count, and Academy ships only for Academy pilots. A pilot whose skills or
ships the site can't see has no state (None), which is not "not ready"."""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Literal

from django.utils import timezone

from applications.l3arn import is_academy
from capabilities.models import CharacterFittingReadiness
from eveonline.character_sync import ASSETS, SKILLS
from eveonline.helpers.characters import user_primary_character
from eveonline.models import (
    EveCharacter,
    EveCharacterAsset,
    EveCharacterSyncState,
    EveLocation,
)
from fittings.helpers.doctrine_places import place_name
from fittings.models import ACADEMY_ROLE, EveDoctrine
from market.helpers.contract_stock import outstanding_stock_q
from market.models import EveMarketContract
from structures.stagings import ViewerStagings

GapKind = Literal["elsewhere", "no_ship", "skills"]

# Who counts toward being ready for a doctrine.
COUNTED_ROLES = frozenset({"primary", "support", "utility"})
# Assets and skills sync at least every three days, on leave included
# (eveonline.character_sync). Older than this, the site lost sight of them.
STALE_AFTER = timedelta(days=7)


@dataclass
class PilotShips:
    """What the site knows of one pilot's skills and ships."""

    academy: bool = False
    # Fittings one of their characters can fly.
    flyable: set[int] = field(default_factory=set)
    # {fitting: days of training to fly it}, for their closest character.
    days: dict[int, float] = field(default_factory=dict)
    # {hull: the locations it is at}
    parked: dict[int, set[int]] = field(
        default_factory=lambda: defaultdict(set)
    )
    # {location: what pilots call it}, for the places above the site can name.
    place_names: dict[int, str] = field(default_factory=dict)


@dataclass
class Gap:
    """Why a pilot isn't ready, and what the page needs to say it."""

    kind: GapKind
    # The ships to name or picture, the best first.
    fitting_ids: list[int]
    # elsewhere: where they are. None when the site can't name it.
    from_name: str | None = None
    # no_ship: one is for sale where it is flown, or at home. Only ships
    # they can fly, when there are any.
    on_contract: bool = False
    # no_ship: they own one of its hulls, but can't fly it.
    owns_other: bool = False
    # skills: days of training left.
    days: int | None = None


@dataclass
class ShipAway:
    """A ship of the doctrine the pilot owns, but not where it is flown."""

    fitting_id: int
    from_name: str | None


@dataclass
class Readiness:
    # None: the site can't see enough to say.
    ready: bool | None
    ready_fitting_ids: list[int] = field(default_factory=list)
    gap: Gap | None = None
    away: list[ShipAway] = field(default_factory=list)
    # Where they should be; None when the viewer may not be told.
    to_name: str | None = None
    to_location_id: int | None = None


def _seen_lately(user) -> dict[str, set[int]] | None:
    """{section: the characters whose skills or ships the site has read
    lately}, or None when it lost sight of the main (without a main, of
    everyone). An alt it lost sight of may have sold what it last had."""
    sections: dict[str, set[int]] = {ASSETS: set(), SKILLS: set()}
    for pk, section in EveCharacterSyncState.objects.filter(
        character__in=EveCharacter.objects.filter(user=user),
        section__in=(ASSETS, SKILLS),
        synced_at__gte=timezone.now() - STALE_AFTER,
    ).values_list("character_id", "section"):
        sections[section].add(pk)
    both = sections[ASSETS] & sections[SKILLS]
    main = user_primary_character(user)
    return sections if (main.pk in both if main else both) else None


def pilot_ships(user, doctrines: list[EveDoctrine]) -> PilotShips | None:
    """The pilot's skills and hulls for these doctrines, or None when the
    site can't see them. The same few queries for one doctrine or all."""
    seen = _seen_lately(user)
    if seen is None:
        return None
    fittings = {
        placement.fitting_id: placement.fitting.ship_id
        for doctrine in doctrines
        for placement in doctrine.evedoctrinefitting_set.all()
    }
    ships = PilotShips(academy=is_academy(user))
    rows = CharacterFittingReadiness.objects.filter(
        character_id__in=seen[SKILLS], fitting_id__in=list(fittings)
    ).values_list(
        "fitting_id",
        "doctrine_ready",
        "requirement_set__strategic",
        "days_to_core",
        "days_to_hard",
    )
    for fitting_id, ready, strategic, core, hard in rows:
        if ready:
            ships.flyable.add(fitting_id)
        days = core if strategic else hard
        ships.days[fitting_id] = min(days, ships.days.get(fitting_id, days))
    asset_names: dict[int, str] = {}
    for type_id, location_id, name in EveCharacterAsset.objects.filter(
        character_id__in=seen[ASSETS], type_id__in=set(fittings.values())
    ).values_list("type_id", "location_id", "location_name"):
        ships.parked[type_id].add(location_id)
        asset_names[location_id] = name
    ships.place_names = _place_names(asset_names)
    return ships


def _place_names(asset_names: dict[int, str]) -> dict[int, str]:
    """What pilots call each place: the site's name for it, or the one read
    with the ship. A place neither knows is left out."""
    names = {
        location_id: name
        for location_id, name in asset_names.items()
        if not name.startswith("Unknown Location")
    }
    for location_id, short_name, name in EveLocation.objects.filter(
        location_id__in=list(asset_names)
    ).values_list("location_id", "short_name", "location_name"):
        names[location_id] = short_name or name
    return {
        location_id: called
        for location_id, name in names.items()
        if (called := place_name(name))
    }


def _counted(doctrine: EveDoctrine, academy: bool) -> dict[int, int]:
    """{fitting: hull} for the ships that count, the core ones first."""
    roles = COUNTED_ROLES | ({ACADEMY_ROLE} if academy else set())
    placements = [
        placement
        for placement in doctrine.evedoctrinefitting_set.all()
        if placement.role in roles
    ]
    placements.sort(key=lambda placement: placement.role != "primary")
    return {
        placement.fitting_id: placement.fitting.ship_id
        for placement in placements
    }


def _location_ids(doctrine: EveDoctrine) -> set[int]:
    return {location.location_id for location in doctrine.locations.all()}


def ready_fittings(doctrine: EveDoctrine, ships: PilotShips) -> list[int]:
    """The ships the pilot is ready for. A doctrine with no location is
    flown from anywhere."""
    places = _location_ids(doctrine)
    return [
        fitting_id
        for fitting_id, hull in _counted(doctrine, ships.academy).items()
        if fitting_id in ships.flyable
        and (
            ships.parked.get(hull, set()) & places
            if places
            else ships.parked.get(hull)
        )
    ]


def _can_say(doctrine: EveDoctrine, ships: PilotShips | None) -> bool:
    """The site has seen the pilot, and the capability engine has rated them
    for a ship that counts. A doctrine without one has no state."""
    return ships is not None and any(
        fitting_id in ships.days
        for fitting_id in _counted(doctrine, ships.academy)
    )


def doctrine_states(
    doctrines: list[EveDoctrine], ships: PilotShips | None
) -> dict[int, bool | None]:
    """{doctrine: ready, not ready, or None when the site can't say}."""
    return {
        doctrine.pk: (
            bool(ready_fittings(doctrine, ships))
            if ships and _can_say(doctrine, ships)
            else None
        )
        for doctrine in doctrines
    }


def _destination(
    doctrine: EveDoctrine, stagings: ViewerStagings
) -> tuple[str | None, int | None]:
    """Where to bring a ship: the deployment first, then home. Nothing when
    the viewer may not be told where the deployment is."""
    places = _location_ids(doctrine)
    named = {row["location_id"] for row in stagings.deployments}
    rows = list(stagings.deployments)
    if stagings.home and not (places & stagings.deployed_ids) - named:
        rows.append(stagings.home)
    for row in rows:
        if row["location_id"] in places:
            return (
                place_name(row["short_name"] or row["name"]),
                row["location_id"],
            )
    return None, None


def _best_place(
    at: dict[int, int], ships: PilotShips, stagings: ViewerStagings
) -> int:
    """Of the places that hold ships ({location: how many}), the one to
    name: one the site can name, then the one with the most, then home."""
    home_id = stagings.home["location_id"] if stagings.home else None
    return max(
        at,
        key=lambda location_id: (
            location_id in ships.place_names,
            at[location_id],
            location_id == home_id,
            location_id,
        ),
    )


def _from_name(
    location_id: int, ships: PilotShips, to_name: str | None
) -> str | None:
    """Two stations in one system: "in Amamake, not Amamake" says nothing."""
    name = ships.place_names.get(location_id)
    return None if name == to_name else name


def _ships_away(
    doctrine: EveDoctrine,
    ships: PilotShips,
    stagings: ViewerStagings,
    to_name: str | None,
) -> list[ShipAway]:
    places = _location_ids(doctrine)
    away = {}
    for placement in doctrine.evedoctrinefitting_set.all():
        parked = ships.parked.get(placement.fitting.ship_id, set())
        if places and parked and not parked & places:
            best = _best_place(dict.fromkeys(parked, 1), ships, stagings)
            away[placement.fitting_id] = ShipAway(
                fitting_id=placement.fitting_id,
                from_name=_from_name(best, ships, to_name),
            )
    return list(away.values())


def _elsewhere(
    ships: PilotShips,
    stagings: ViewerStagings,
    flyable: dict[int, int],
    to_name: str | None,
) -> Gap | None:
    """Ships they can fly, parked somewhere else: the place with the most."""
    at: dict[int, list[int]] = defaultdict(list)
    for fitting_id, hull in flyable.items():
        for location_id in ships.parked.get(hull, ()):
            at[location_id].append(fitting_id)
    if not at:
        return None
    best = _best_place(
        {location_id: len(ids) for location_id, ids in at.items()},
        ships,
        stagings,
    )
    return Gap(
        kind="elsewhere",
        fitting_ids=at[best],
        from_name=_from_name(best, ships, to_name),
    )


def _for_sale(
    doctrine: EveDoctrine, stagings: ViewerStagings, fitting_ids
) -> list[int]:
    places = _location_ids(doctrine)
    if stagings.home:
        places.add(stagings.home["location_id"])
    stocked = set(
        EveMarketContract.objects.filter(
            outstanding_stock_q(),
            fitting_id__in=list(fitting_ids),
            location_id__in=places,
        ).values_list("fitting_id", flat=True)
    )
    return [fitting_id for fitting_id in fitting_ids if fitting_id in stocked]


def readiness(
    doctrine: EveDoctrine, ships: PilotShips | None, stagings: ViewerStagings
) -> Readiness:
    """Ready or not, and the one gap to close first: a ship somewhere else,
    then no ship, then skills."""
    if ships is None or not _can_say(doctrine, ships):
        return Readiness(ready=None)
    to_name, to_location_id = _destination(doctrine, stagings)
    ready = ready_fittings(doctrine, ships)
    return Readiness(
        ready=bool(ready),
        ready_fitting_ids=ready,
        gap=None if ready else _gap(doctrine, ships, stagings, to_name),
        away=_ships_away(doctrine, ships, stagings, to_name),
        to_name=to_name,
        to_location_id=to_location_id,
    )


def _gap(
    doctrine: EveDoctrine,
    ships: PilotShips,
    stagings: ViewerStagings,
    to_name: str | None,
) -> Gap:
    counted = _counted(doctrine, ships.academy)
    flyable = {
        fitting_id: hull
        for fitting_id, hull in counted.items()
        if fitting_id in ships.flyable
    }
    gap = _elsewhere(ships, stagings, flyable, to_name)
    if gap:
        return gap
    owned = [
        fitting_id
        for fitting_id, hull in counted.items()
        if ships.parked.get(hull)
    ]
    trained = [fitting_id for fitting_id in owned if fitting_id in ships.days]
    if trained and not flyable:
        closest = min(trained, key=lambda fitting_id: ships.days[fitting_id])
        return Gap(
            kind="skills",
            fitting_ids=[closest],
            days=max(1, math.ceil(ships.days[closest])),
        )
    # Nothing they can fly yet: the one they are closest to.
    wanted = list(flyable) or sorted(
        counted, key=lambda fitting_id: ships.days.get(fitting_id, math.inf)
    )
    for_sale = _for_sale(doctrine, stagings, wanted)
    return Gap(
        kind="no_ship",
        fitting_ids=(for_sale or wanted)[:1],
        on_contract=bool(for_sale),
        owns_other=bool(owned),
    )
