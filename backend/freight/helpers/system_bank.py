"""The delivery system bank and blocked station models: adding and syncing.

Only this module reaches ESI (through eveuniverse), and only from the
manage endpoints and ``manage.py sync_freight_systems``. Quotes never do.
"""

from __future__ import annotations

import logging
from collections import deque
from dataclasses import dataclass, field
from typing import Optional

from eveuniverse.models import EveSolarSystem, EveStation, EveType

from django.utils import timezone

from eveonline.client import EsiClient, live_esi_allowed
from eveonline.esi_budget import ERROR_BUDGET_FLOOR, error_budget
from freight.models import FreightBlockedStationType, FreightSystem

logger = logging.getLogger(__name__)

STATION_GROUP_ID = 15
# Hubs farther than this from lowsec by gate aren't worth a gate exit.
MAX_GATE_SEARCH = 8
# A gate exit with an alliance structure wins over the nearest lowsec system
# when it is at most this many gates further from the hub.
PREFERRED_EXTRA_GATES = 3


@dataclass
class AddSystemsResult:
    added: list[FreightSystem] = field(default_factory=list)
    already: list[FreightSystem] = field(default_factory=list)
    unknown: list[str] = field(default_factory=list)


# One paste adds at most this many names: each unknown one is an ESI call
# inside the request.
MAX_NAMES_PER_ADD = 100


class TooManyNames(ValueError):
    pass


def _clean_names(names) -> list[str]:
    seen = {}
    for raw in names:
        for part in str(raw).replace(",", "\n").splitlines():
            name = part.strip()
            if name and name.lower() not in seen:
                seen[name.lower()] = name
    if len(seen) > MAX_NAMES_PER_ADD:
        raise TooManyNames(
            f"Paste at most {MAX_NAMES_PER_ADD} systems at a time."
        )
    return list(seen.values())


def _esi_system_ids(names: list[str]) -> dict[str, int]:
    """Lower-cased name -> system id, from ESI. {} when ESI can't answer."""
    if not names or not live_esi_allowed():
        return {}
    try:
        response = EsiClient(None).resolve_universe_ids(names)
        if not response.success():
            return {}
        found = response.results() or {}
    except Exception:  # pylint: disable=broad-exception-caught
        logger.warning("ESI name lookup failed for %s", names, exc_info=True)
        return {}
    return {
        str(row.get("name", "")).lower(): int(row["id"])
        for row in found.get("systems") or []
    }


def _load_system(solar_system_id: int) -> Optional[EveSolarSystem]:
    system = (
        EveSolarSystem.objects.filter(id=solar_system_id)
        .select_related("eve_constellation__eve_region")
        .first()
    )
    if system is not None or not live_esi_allowed():
        return system
    try:
        system, _ = EveSolarSystem.objects.get_or_create_esi(
            id=solar_system_id
        )
    except Exception:  # pylint: disable=broad-exception-caught
        logger.warning("Could not load system %s", solar_system_id)
        return None
    return system


def fill_details(row: FreightSystem, system: EveSolarSystem) -> list[str]:
    """Copy name, security, region and position. Returns changed fields."""
    values = {
        "name": system.name,
        "security": system.security_status,
        "x": system.position_x,
        "y": system.position_y,
        "z": system.position_z,
    }
    region = getattr(
        getattr(system, "eve_constellation", None), "eve_region", None
    )
    if region is not None:
        values["region_name"] = region.name
    changed = []
    for name, value in values.items():
        if value is not None and getattr(row, name) != value:
            setattr(row, name, value)
            changed.append(name)
    return changed


def add_systems(names, user=None) -> AddSystemsResult:
    """Add pasted system names to the bank. Unknown names come back."""
    result = AddSystemsResult()
    names = _clean_names(names)
    banked = {
        row.name.lower(): row
        for row in FreightSystem.objects.filter(active=True)
    }
    for name in [n for n in names if n.lower() in banked]:
        result.already.append(banked[name.lower()])
    names = [name for name in names if name.lower() not in banked]
    local = {
        system.name.lower(): system
        for system in EveSolarSystem.objects.filter(
            name__in=names
        ).select_related("eve_constellation__eve_region")
    }
    missing = [name for name in names if name.lower() not in local]
    esi_ids = _esi_system_ids(missing)
    for name in names:
        system = local.get(name.lower())
        if system is None and name.lower() in esi_ids:
            system = _load_system(esi_ids[name.lower()])
        if system is None:
            result.unknown.append(name)
            continue
        row = FreightSystem.objects.filter(solar_system_id=system.id).first()
        if row is not None and row.active:
            result.already.append(row)
            continue
        if row is None:
            row = FreightSystem(
                solar_system_id=system.id,
                source=FreightSystem.Source.MANUAL,
                added_by=user,
            )
        row.active = True
        fill_details(row, system)
        row.save()
        result.added.append(row)
    return result


def block_station_type(name: str, note: str = "", user=None):
    """Block a station model by name. Returns (row, created) or None."""
    eve_type = EveType.objects.filter(
        name__iexact=name.strip(), eve_group_id=STATION_GROUP_ID
    ).first()
    row = FreightBlockedStationType.objects.filter(
        name__iexact=name.strip()
    ).first()
    if row is None and eve_type is None:
        return None
    created = row is None
    if row is None:
        row = FreightBlockedStationType(
            name=eve_type.name, note=note, added_by=user
        )
    if eve_type is not None:
        row.type_id = eve_type.id
    if note:
        row.note = note
    row.active = True
    row.save()
    return row, created


# --- Sync (ESI) -------------------------------------------------------------


def _neighbours(system_id: int) -> list[int]:
    """Gate neighbours. Stargates don't change: ESI only for a system
    whose stargates aren't stored yet."""
    system = EveSolarSystem.objects.filter(id=system_id).first()
    if system is None or not system.eve_stargates.exists():
        system, _ = EveSolarSystem.objects.update_or_create_esi(
            id=system_id,
            include_children=True,
            enabled_sections=[EveSolarSystem.Section.STARGATES],
        )
    return [
        gate.destination_eve_solar_system_id
        for gate in system.eve_stargates.all()
        if gate.destination_eve_solar_system_id
    ]


# Upwell structures a freighter can dock at: large and extra large only
# (Astrahus, Raitaru and Athanor are medium and refuse freighters).
FREIGHTER_DOCKABLE_STRUCTURE_TYPES = frozenset(
    {
        35826,  # Azbel
        35827,  # Sotiyo
        35833,  # Fortizar
        35834,  # Keepstar
        35836,  # Tatara
        40340,  # Upwell Palatine Keepstar
        47512,  # 'Moreau' Fortizar
        47513,  # 'Draccous' Fortizar
        47514,  # 'Horizon' Fortizar
        47515,  # 'Marginis' Fortizar
        47516,  # 'Prometheus' Fortizar
    }
)
# Not up yet, or going away: no landing there.
NOT_DOCKABLE_STATES = (
    "anchoring",
    "deploy_vulnerable",
    "onlining_vulnerable",
    "unanchored",
)


def alliance_structure_system_ids() -> set[int]:
    """Systems with an alliance structure a freighter can dock at.

    Large and extra large Upwell structures owned by a FL33T or BUILD
    corporation (the universe page's list), anchored and online. A hub's
    gate exit prefers one: the haulers can dock there instead of sitting
    on the undock.
    """
    # pylint: disable=import-outside-toplevel
    from eveonline.helpers.alliances import member_corporations
    from structures.models import EveStructure

    return set(
        EveStructure.objects.filter(
            corporation__in=member_corporations(),
            type_id__in=FREIGHTER_DOCKABLE_STRUCTURE_TYPES,
        )
        .exclude(state__in=NOT_DOCKABLE_STATES)
        .values_list("system_id", flat=True)
    )


def nearest_gate_exit(
    hub_id: int, preferred: Optional[set[int]] = None
) -> Optional[tuple[int, int]]:
    """(lowsec system id, gate jumps) where a hub's haul leaves highsec.

    The lowsec system nearest the hub by gate, through highsec only. A
    system in ``preferred`` (alliance structures) wins when it is at most
    PREFERRED_EXTRA_GATES further.
    """
    preferred = preferred or set()
    seen = {hub_id: 0}
    queue = deque([hub_id])
    nearest: Optional[tuple[int, int]] = None
    # Search this deep for an alliance exit once the nearest one is found.
    deepest = MAX_GATE_SEARCH
    while queue:
        current = queue.popleft()
        jumps = seen[current]
        if jumps >= deepest:
            continue
        for neighbour in sorted(_neighbours(current)):
            if neighbour in seen:
                continue
            seen[neighbour] = jumps + 1
            system = _load_system(neighbour)
            if system is None:
                continue
            if system.security_status < 0.45:
                if neighbour in preferred:
                    return neighbour, jumps + 1
                if nearest is None:
                    nearest = (neighbour, jumps + 1)
                    deepest = min(
                        MAX_GATE_SEARCH, jumps + 1 + PREFERRED_EXTRA_GATES
                    )
                # The freighter lands here: don't route through lowsec.
                continue
            queue.append(neighbour)
    return nearest


def _sync_hub(row: FreightSystem, preferred: set[int]) -> bool:
    """Set the hub's gate exit. True when it changed."""
    found = nearest_gate_exit(row.solar_system_id, preferred)
    if found is None:
        return False
    exit_id, jumps = found
    changed = (row.gate_exit_system_id, row.gate_jumps) != (exit_id, jumps)
    if changed:
        row.gate_exit_system_id, row.gate_jumps = exit_id, jumps
        row.save(update_fields=["gate_exit_system_id", "gate_jumps"])
    # The freighter lands there, so it has to be a bank system.
    if not FreightSystem.objects.filter(solar_system_id=exit_id).exists():
        system = _load_system(exit_id)
        if system is not None:
            exit_row = FreightSystem(
                solar_system_id=exit_id, source=FreightSystem.Source.MANUAL
            )
            fill_details(exit_row, system)
            exit_row.save()
    return changed


def _sync_stations(row: FreightSystem) -> None:
    """Load a system's NPC stations once. A system without any is asked
    once too, not every day."""
    if row.stations_synced_at is not None:
        return
    if not EveStation.objects.filter(
        eve_solar_system_id=row.solar_system_id
    ).exists():
        EveSolarSystem.objects.update_or_create_esi(
            id=row.solar_system_id,
            include_children=True,
            enabled_sections=[EveSolarSystem.Section.STATIONS],
        )
    row.stations_synced_at = timezone.now()
    row.save(update_fields=["stations_synced_at"])


def sync_freight_systems() -> dict[str, int]:
    """Fill missing system details, hub gate exits, stations and type ids.

    Each step runs only while it is missing, so a settled bank makes no ESI
    calls. A hub is searched again while its gate exit has no alliance
    structure, so a new Keepstar near a hub becomes its exit; stargates are
    stored after a search, so a repeat costs no ESI calls. The run stops at
    the first failure, or when the app-wide ESI error budget is low, and the
    next day's run carries on.
    """
    counts = {"systems": 0, "hubs": 0, "stations": 0, "types": 0}
    if not live_esi_allowed():
        return counts
    preferred = alliance_structure_system_ids()
    for row in FreightSystem.objects.filter(active=True):
        if error_budget() < ERROR_BUDGET_FLOOR:
            logger.warning("Freight system sync stopped: ESI error budget low")
            break
        try:
            if not row.has_position or row.security is None:
                system = _load_system(row.solar_system_id)
                if system is not None and fill_details(row, system):
                    row.save()
                    counts["systems"] += 1
            if row.source == FreightSystem.Source.HUB and (
                row.gate_exit_system_id is None
                or (preferred and row.gate_exit_system_id not in preferred)
            ):
                if _sync_hub(row, preferred):
                    counts["hubs"] += 1
            if row.stations_synced_at is None:
                _sync_stations(row)
                counts["stations"] += 1
        except Exception:  # pylint: disable=broad-exception-caught
            logger.warning(
                "Freight system sync stopped at %s", row, exc_info=True
            )
            break
    for blocked in FreightBlockedStationType.objects.filter(
        type_id__isnull=True
    ):
        eve_type = EveType.objects.filter(
            name=blocked.name, eve_group_id=STATION_GROUP_ID
        ).first()
        if eve_type is not None:
            blocked.type_id = eve_type.id
            blocked.save(update_fields=["type_id"])
            counts["types"] += 1
    return counts
