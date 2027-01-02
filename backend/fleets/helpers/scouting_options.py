"""What an FC can ask Recon to watch: the timers and targets near the fleet,
where it forms up, the groups most seen fighting, or any name they type."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from datetime import timedelta

from django.utils import timezone

from campaigns.services.timers import TYPE_NAMES
from eveonline.client import EsiClient
from eveonline.constants import MINMATAR_FACTION_ID, MINMATAR_FLEET_ALLIANCE_ID
from eveonline.models import EveAlliance
from fleets.models import EveFleet, EveFleetScoutRequest
from groups.helpers.feature_access import can_use_feature
from intel.models import CapitalTarget, IntelBloc, IntelEntity
from intel.services.fixtures import load_map
from intel.services.local import esi_available
from intel.services.systems import resolve_system
from structures.models import EveStructure, EveStructureTimer
from structures.reported import REPORTABLE_TYPES
from universe.access import can_see_structure, visible_structures

CAPITALS_FEATURE = "intel.capitals"
TIMERS_FEATURE = "structures.timers.view"
STRUCTURES_FEATURE = "structures.view"

BEFORE, AFTER = timedelta(hours=2), timedelta(hours=6)
TARGET_JUMPS = 10
MAX_LOCATIONS = 6
MAX_GROUPS = 4
SEEN = timedelta(days=60)

TYPE_IDS = {name.lower(): pk for pk, name in REPORTABLE_TYPES.items()}


@dataclass
class Option:
    """Something to watch. ``key`` is what the form sends back."""

    key: str
    name: str
    solar_system_id: int | None = None
    alliance_id: int | None = None
    timer: EveStructureTimer | None = None
    structure: EveStructure | None = None
    form_up: bool = False
    count_capitals: bool = False

    @property
    def target(self) -> tuple[int | None, int | None, bool]:
        """What a fleet can ask for once."""
        return self.solar_system_id, self.alliance_id, self.count_capitals


def sees_capitals(user) -> bool:
    return can_use_feature(user, CAPITALS_FEATURE)


def sees_timer(user, timer: EveStructureTimer) -> bool:
    return can_use_feature(user, TIMERS_FEATURE) and (
        timer.structure is None or can_see_structure(user, timer.structure)
    )


def sees_target(user, structure: EveStructure) -> bool:
    return can_use_feature(user, STRUCTURES_FEATURE) and can_see_structure(
        user, structure
    )


def reason(user, option) -> dict:
    """Why this system (a request or an option), as far as the viewer may
    know: the timer or the target there."""
    timer, structure = option.timer, option.structure
    if timer is not None and sees_timer(user, timer):
        name = str(TYPE_NAMES.get(timer.type, timer.type))
        return {
            "type_id": TYPE_IDS.get(name.lower()),
            "type_name": name,
            "timer_state": timer.state,
            "timer_at": timer.timer,
        }
    if structure is not None and sees_target(user, structure):
        return {
            "type_id": structure.type_id,
            "type_name": structure.type_name,
        }
    return {}


def _timer_option(timer: EveStructureTimer) -> Option | None:
    # A skyhook's location is its planet: "Siseide VII".
    name = timer.system_name.strip()
    system = resolve_system(name) or resolve_system(name.rpartition(" ")[0])
    if system is None:
        return None
    return Option(f"timer:{timer.pk}", system[1], system[0], timer=timer)


def _target_option(structure: EveStructure) -> Option:
    return Option(
        f"target:{structure.pk}",
        structure.system_name,
        structure.system_id,
        structure=structure,
    )


def _timers(fleet: EveFleet):
    return EveStructureTimer.objects.filter(
        timer__gte=max(fleet.start_time - BEFORE, timezone.now()),
        timer__lte=fleet.start_time + AFTER,
    ).select_related("structure", "structure__corporation")


def _targets(user):
    if not can_use_feature(user, STRUCTURES_FEATURE):
        return EveStructure.objects.none()
    return visible_structures(user).filter(is_target=True)


def _form_up(fleet: EveFleet) -> Option | None:
    location = fleet.location
    if location is None or not location.solar_system_id:
        return None
    return Option(
        "form_up",
        location.solar_system_name,
        location.solar_system_id,
        form_up=True,
    )


def _jumps_from(system_id: int, limit: int) -> dict[int, int]:
    """System id -> jumps, for every system within ``limit``."""
    edges = load_map().get("edges", {})
    found = {system_id: 0}
    waiting = deque([system_id])
    while waiting:
        system = waiting.popleft()
        if found[system] == limit:
            continue
        for near in edges.get(str(system), []):
            if near not in found:
                found[near] = found[system] + 1
                waiting.append(near)
    return found


def locations(user, fleet: EveFleet) -> list[Option]:
    """The timers nearest the form-up time, the nearest targets, and where
    the fleet forms up; one for each system."""
    form_up = _form_up(fleet)
    timers = sorted(
        (timer for timer in _timers(fleet) if sees_timer(user, timer)),
        key=lambda timer: abs(timer.timer - fleet.start_time),
    )
    found = [_timer_option(timer) for timer in timers[:MAX_LOCATIONS]]
    if form_up:
        near = _jumps_from(form_up.solar_system_id, TARGET_JUMPS)
        targets = [t for t in _targets(user) if t.system_id in near]
        targets.sort(key=lambda target: (near[target.system_id], target.pk))
        found += [_target_option(target) for target in targets]
    by_system: dict[int, Option] = {}
    for option in found:
        if option is not None:
            by_system.setdefault(option.solar_system_id, option)
    picked = list(by_system.values())[: MAX_LOCATIONS - bool(form_up)]
    if form_up and form_up.solar_system_id not in {
        option.solar_system_id for option in picked
    }:
        picked.append(form_up)
    return picked


def _owners(places: list[Option]) -> set[str]:
    """The alliances that own the timers and targets offered."""
    return {
        place.timer.alliance_name or ""
        for place in places
        if place.timer is not None
    } | {
        place.structure.owner_alliance_name or ""
        for place in places
        if place.structure is not None
    } - {
        ""
    }


def groups(places: list[Option]) -> list[Option]:
    """The alliances that own the timers and targets offered, then the ones
    intel sees most. Never ours or the Minmatar militia's."""
    entities = IntelEntity.objects.filter(
        kind=IntelEntity.Kind.ALLIANCE
    ).exclude(eve_id=MINMATAR_FLEET_ALLIANCE_ID)
    owning = list(entities.filter(name__in=_owners(places)).order_by("name"))
    seen = (
        entities.filter(
            pk__in=IntelBloc.objects.values("anchor"),
            last_seen_at__gte=timezone.now() - SEEN,
        )
        .exclude(faction_id=MINMATAR_FACTION_ID)
        .exclude(name="")
        .order_by("-sightings")[: MAX_GROUPS * 2]
    )
    rows = {entity.eve_id: entity for entity in [*owning, *seen]}
    return [
        _alliance(entity.eve_id, entity.name)
        for entity in list(rows.values())[:MAX_GROUPS]
    ]


def capital_groups(
    user, places: list[Option], asked: set[int]
) -> list[Option]:
    """The alliances whose capital pilots we track, without the ones already
    ``asked`` for: the owners of what is offered, then the ones counted last,
    then the ones intel sees most."""
    if not sees_capitals(user):
        return []
    targets = list(
        CapitalTarget.objects.filter(is_active=True).exclude(
            alliance_id__in=asked
        )
    )
    ids = [target.alliance_id for target in targets]
    owners = _owners(places)
    counted = dict(
        EveFleetScoutRequest.objects.filter(
            count_capitals=True, alliance_id__in=ids
        )
        .order_by("pk")
        .values_list("alliance_id", "pk")
    )
    sightings = dict(
        IntelEntity.objects.filter(
            kind=IntelEntity.Kind.ALLIANCE, eve_id__in=ids
        ).values_list("eve_id", "sightings")
    )
    targets.sort(
        key=lambda target: (
            target.name not in owners,
            -counted.get(target.alliance_id, 0),
            -sightings.get(target.alliance_id, 0),
            target.name,
        )
    )
    return [_capitals(target) for target in targets[:MAX_GROUPS]]


def _capitals(target: CapitalTarget) -> Option:
    return Option(
        f"capitals:{target.alliance_id}",
        target.name,
        alliance_id=target.alliance_id,
        count_capitals=True,
    )


def _alliance(alliance_id: int, name: str) -> Option:
    return Option(f"alliance:{alliance_id}", name, alliance_id=alliance_id)


def option_for_key(user, fleet: EveFleet, key: str) -> Option | None:
    """The option a form sent back, checked again for this pilot."""
    if key == "form_up":
        return _form_up(fleet)
    kind, _, raw = key.partition(":")
    if not raw.isdecimal() or len(raw) > 18:
        return None
    pk = int(raw)
    if kind == "timer":
        timer = _timers(fleet).filter(pk=pk).first()
        if timer is None or not sees_timer(user, timer):
            return None
        return _timer_option(timer)
    if kind == "target":
        target = _targets(user).filter(pk=pk).first()
        return _target_option(target) if target else None
    if kind == "capitals":
        tracked = CapitalTarget.objects.filter(alliance_id=pk, is_active=True)
        target = tracked.first() if sees_capitals(user) else None
        return _capitals(target) if target else None
    if kind == "alliance":
        entity = (
            IntelEntity.objects.filter(
                kind=IntelEntity.Kind.ALLIANCE, eve_id=pk
            )
            .exclude(name="")
            .first()
        )
        return _alliance(entity.eve_id, entity.name) if entity else None
    return None


class NoAnswer(Exception):
    """ESI couldn't say whether there is an alliance with that name."""


def find(name: str) -> Option | None:
    """The system or alliance with this exact name, in any case. Raises
    ``NoAnswer`` when only ESI could tell and it didn't."""
    name = " ".join(name.split())
    if not name:
        return None
    system = resolve_system(name)
    if system:
        return Option(f"system:{system[0]}", system[1], system[0])
    entity = IntelEntity.objects.filter(
        kind=IntelEntity.Kind.ALLIANCE, name__iexact=name
    ).first()
    if entity:
        return _alliance(entity.eve_id, entity.name)
    alliance = EveAlliance.objects.filter(name__iexact=name).first()
    if alliance:
        return _alliance(alliance.alliance_id, alliance.name)
    if not esi_available():
        raise NoAnswer
    response = EsiClient(None).resolve_universe_ids([name])
    if not response.success():
        raise NoAnswer
    rows = response.results() or {}
    for row in rows.get("alliances") or []:
        return _alliance(int(row["id"]), row["name"])
    return None
