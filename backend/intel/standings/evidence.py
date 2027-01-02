"""What a group probably owns, worked out from its kills.

Each rule reads the kept killmails (``IntelGroupKillmail``), the timer
board, shared D-scans or who holds which system, and answers findings. They
are stored on ``IntelGroupRead`` after each read; what a viewer gets of them
is decided in ``intel.standings.recommendations``. ``docs/intel/
affiliations.md`` lists the rules for people.
"""

from __future__ import annotations

import logging
from bisect import bisect_right
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from functools import cached_property
from typing import NamedTuple

from django.db.models import Count
from django.utils import timezone

from eveonline.client import EsiClient
from eveonline.helpers.locations import resolve_location_name
from intel.affiliations.names import names_for
from intel.models import (
    IntelEntity,
    IntelGroupKillmail,
    IntelGroupRead,
    IntelRecord,
    IntelReport,
)
from intel.services.fixtures import load_map
from intel.services.paste import PasteError, parse_dscan
from intel.services.ships import type_info
from intel.standings.members import alliances_in, coalition_of
from intel.standings.records import system_name
from intel.standings.structures import (
    CUSTOMS_OFFICE,
    MERCENARY_DEN,
    SKYHOOK,
    STRUCTURE_TYPES,
)
from moons.metenox import METENOX_TYPE_ID
from structures.models import EveStructure, EveStructureTimer
from structures.reported import REPORTABLE_TYPES, normalise_name

logger = logging.getLogger(__name__)

ANSIBLEX = 35841
# What pilots can live in: the reportable hulls but the three that only
# jump, beacon or jam, and the drill.
DOCKABLE = set(REPORTABLE_TYPES) - {ANSIBLEX, 35840, 37534, METENOX_TYPE_ID}
NOT_SHIPS = {0, 670, 33328, METENOX_TYPE_ID, CUSTOMS_OFFICE, SKYHOOK}
# Everybody dies in the trade hubs: Jita, Amarr, Dodixie, Rens, Hek.
TRADE_HUBS = {30000142, 30002187, 30002659, 30002510, 30002053}
GATES = range(50_000_000, 60_000_000)
STATIONS = range(60_000_000, 65_000_000)

FIGHTS_DAYS = 30
FIGHTS_SHOWN = 5
STAGING_PILOTS, STAGING_DAYS = 5, 5
STAGING_SPAN = timedelta(days=14)
# A place where this many other groups keep dying is a fight spot.
BUSY_GROUPS, BUSY_LOSSES = 3, 5
NEW_SHIP_WITHIN = timedelta(minutes=25)
# A ship can still get on a kill it shot at before it died.
OLD_SHOTS = timedelta(minutes=10)
CACHE_PILOTS, CACHE_DAYS = 5, 3
TIMERS_BACK = timedelta(days=90)
TIMER_FIGHT = timedelta(minutes=45)
TIMER_PILOTS = 8
SCANS_BACK = timedelta(days=90)
HELD_SHOWN = 5
EVIDENCE_SHOWN = 10

TIMER_TYPES = {
    "astrahus": 35832,
    "fortizar": 35833,
    "keepstar": 35834,
    "raitaru": 35825,
    "azbel": 35826,
    "sotiyo": 35827,
    "athanor": 35835,
    "tatara": 35836,
    "tenebrex_cyno_jammer": 37534,
    "pharolux_cyno_beacon": 35840,
    "ansiblex_jump_gate": ANSIBLEX,
    "orbital_skyhook": SKYHOOK,
    "metenox_moon_drill": METENOX_TYPE_ID,
    "player_owned_customs_office": CUSTOMS_OFFICE,
    "mercenary_den": MERCENARY_DEN,
}
# Words too common to tell whose a structure is.
SMALL_WORDS = {"a", "an", "and", "at", "for", "in", "of", "on", "the", "to"}


@dataclass
class Proof:
    """One event behind a finding. ``killmail_id`` is None for the rest."""

    at: str
    type_id: int
    place: str = ""
    location_id: int | None = None
    killmail_id: int | None = None
    other_kind: str = ""
    other_id: int | None = None
    type_name: str = ""
    other_name: str = ""


@dataclass
class Finding:
    """One thing they probably own, and why we think so."""

    key: str
    kind: str
    reason: str
    score: int
    system_id: int
    system_name: str
    type_id: int | None = None
    place: str = ""
    pilots: int = 0
    days: int = 0
    # A D-scan: the structure's name and who shared it.
    name: str = ""
    who: str = ""
    proof: list[Proof] = field(default_factory=list)


class Shared:
    """What every group read in one run is checked against, loaded once."""

    @cached_property
    def held(self) -> dict[int, list[int]]:
        """alliance id -> the systems it holds; empty when ESI is down."""
        response = EsiClient(None).get_sovereignty_systems()
        if not response.success():
            return {}
        held = defaultdict(list)
        for row in (response.results() or {}).get("solar_systems") or []:
            alliance = (row.get("claim") or {}).get("alliance") or {}
            if alliance.get("alliance_id"):
                held[alliance["alliance_id"]].append(row["solar_system_id"])
        return dict(held)

    @cached_property
    def scanned(self) -> list[tuple[IntelReport, int, str]]:
        """(report, type id, name) of the structures on shared D-scans."""
        rows = []
        reports = IntelReport.objects.filter(
            kind=IntelReport.Kind.DSCAN,
            created_at__gte=timezone.now() - SCANS_BACK,
            solar_system_id__isnull=False,
        ).defer("summary")
        for report in reports.order_by("-created_at").iterator():
            try:
                lines = parse_dscan(report.raw)
            except PasteError:
                continue
            rows += [
                (report, line.type_id, line.name)
                for line in lines
                if line.type_id in STRUCTURE_TYPES
            ]
        return rows

    @cached_property
    def timers(self) -> list[EveStructureTimer]:
        """The timer board, without structures only some pilots may see."""
        return list(
            EveStructureTimer.objects.filter(
                timer__gte=timezone.now() - TIMERS_BACK, type__in=TIMER_TYPES
            )
            .exclude(
                structure__visibility__in=[
                    EveStructure.VISIBILITY_CORPORATION,
                    EveStructure.VISIBILITY_PRIVATE,
                ]
            )
            .order_by("-timer")
        )

    @cached_property
    def system_ids(self) -> dict[str, int]:
        return {
            name.lower(): int(system_id)
            for system_id, name in load_map()["systems"].items()
        }


class Mail(NamedTuple):
    """A kept killmail, without the weight of a model: there are thousands."""

    killmail_id: int
    lost: bool
    killed_at: datetime
    solar_system_id: int
    location_id: int | None
    victim_type_id: int
    pilots: list[list[int]]
    led: bool
    other_kind: str
    other_id: int | None


def _proof(row: Mail, place: str = "") -> Proof:
    return Proof(
        at=row.killed_at.isoformat(),
        type_id=row.victim_type_id,
        place=place,
        location_id=row.location_id,
        killmail_id=row.killmail_id,
        other_kind=row.other_kind,
        other_id=row.other_id,
    )


def _place(name: str, system: str) -> str:
    """ "Huola VII - Moon 4" in Huola -> "VII, moon 4"."""
    if system and name.startswith(f"{system} "):
        name = name[len(system) + 1 :]
    return name.replace(" - Moon ", ", moon ")


def _structure_name(name: str, system: str) -> str:
    """ "Huola - Lamp Room" in Huola -> "Lamp Room"."""
    name = " ".join(name.split())
    if name.lower().startswith(f"{system.lower()} - "):
        name = name[len(system) + 3 :]
    return name[:100]


class _Case:
    """One group's kept killmails, and the names of the places on them."""

    def __init__(self, read: IntelGroupRead, shared: Shared):
        self.read = read
        self.entity: IntelEntity = read.entity
        self.shared = shared
        kept = IntelGroupKillmail.objects.filter(entity=self.entity)
        self.rows = [
            Mail(*row)
            for row in kept.order_by("killed_at").values_list(*Mail._fields)
        ]
        self.ships_lost = [
            row
            for row in self.rows
            if row.lost and row.pilots and row.victim_type_id not in NOT_SHIPS
        ]
        self.systems: dict[int, str] = {}
        self.places: dict[int, str] = {}

    def system(self, system_id: int) -> str:
        if system_id not in self.systems:
            self.systems[system_id] = system_name(system_id)
        return self.systems[system_id]

    def place(self, location_id: int | None, lookup) -> str:
        """The place's name; empty when unknown."""
        if location_id and location_id not in self.places:
            self.places[location_id] = lookup(location_id)
        return self.places.get(location_id, "")

    @cached_property
    def by_system(self) -> dict[int, list[Mail]]:
        found = defaultdict(list)
        for row in self.rows:
            found[row.solar_system_id].append(row)
        return found

    @cached_property
    def homes(self) -> dict[int, list[tuple[int, str]]]:
        """system id -> (type, name) of what they can dock in there, as far
        as every FC may know of it."""
        found = defaultdict(list)
        if self.entity.name and self.entity.kind == "alliance":
            for row in EveStructure.objects.filter(
                source=EveStructure.SOURCE_REPORTED,
                visibility=EveStructure.VISIBILITY_ALLIANCE,
                owner_alliance_name__iexact=self.entity.name,
                type_id__in=DOCKABLE,
            ):
                found[row.system_id].append((row.type_id, row.type_name))
        for record in IntelRecord.objects.filter(
            entity=self.entity,
            kind=IntelRecord.Kind.STRUCTURE,
            type_id__in=DOCKABLE,
        ).exclude(audience=IntelRecord.Audience.DIPLOMATS):
            found[record.solar_system_id].append(
                (record.type_id, STRUCTURE_TYPES.get(record.type_id, ""))
            )
        return found


def _celestial(get, location_id: int) -> str:
    """Its name, from eveuniverse, which asks ESI about each once."""
    try:
        return get(location_id).name or ""
    except Exception:  # a planet's id can turn out to be a moon's
        logger.info("No name for location %s", location_id)
        return ""


def _moon(location_id: int) -> str:
    return _celestial(EsiClient(None).get_moon, location_id)


def _planet(location_id: int) -> str:
    return _celestial(EsiClient(None).get_planet, location_id)


def _structure_finding(case, rows, *, key, reason, score, lookup) -> Finding:
    """Structures destroyed at one spot, or several in one system."""
    last = rows[-1]
    system = case.system(last.solar_system_id)
    proof = [
        _proof(row, _place(case.place(row.location_id, lookup), system))
        for row in reversed(rows)
    ]
    return Finding(
        key=key,
        kind=IntelRecord.Kind.STRUCTURE.value,
        reason=reason,
        score=score,
        system_id=last.solar_system_id,
        system_name=system,
        type_id=last.victim_type_id,
        place=proof[0].place,
        proof=proof,
    )


def replaced(case: _Case) -> list[Finding]:
    """A moon drill or skyhook they lost: they probably put it back."""
    spots = defaultdict(list)
    for row in case.rows:
        if row.lost and row.victim_type_id in (METENOX_TYPE_ID, SKYHOOK):
            spot = row.location_id or row.solar_system_id
            spots[(row.victim_type_id, spot)].append(row)
    found = []
    for (type_id, spot), rows in spots.items():
        drill = type_id == METENOX_TYPE_ID
        once = 70 if drill else 65
        found.append(
            _structure_finding(
                case,
                rows,
                key=f"{'drill' if drill else 'skyhook'}:{spot}",
                reason="drill_lost" if drill else "skyhook_lost",
                score=95 if len(rows) > 1 else once,
                lookup=_moon if drill else _planet,
            )
        )
    return found


def taken(case: _Case) -> list[Finding]:
    """A customs office or drill they destroyed: the winner takes the spot."""
    offices, drills = defaultdict(dict), {}
    for row in case.rows:
        spot = row.location_id or row.solar_system_id
        if row.victim_type_id == CUSTOMS_OFFICE:
            planets = offices[row.solar_system_id]
            # The latest fight for the planet decides.
            planets.pop(spot, None)
            if row.led and not row.lost:
                planets[spot] = row
        elif row.victim_type_id == METENOX_TYPE_ID:
            drills.pop(spot, None)
            if row.led and not row.lost:
                drills[spot] = row
    found = [
        _structure_finding(
            case,
            sorted(planets.values(), key=lambda row: row.killed_at),
            key=f"offices:{system_id}",
            reason="offices_destroyed",
            score=80,
            lookup=_planet,
        )
        for system_id, planets in offices.items()
        if planets
    ]
    return found + [
        _structure_finding(
            case,
            [row],
            key=f"drill:{spot}",
            reason="drill_destroyed",
            score=60,
            lookup=_moon,
        )
        for spot, row in drills.items()
    ]


def _busy(entity: IntelEntity, location_ids: set[int]) -> set[int]:
    """Places where several other groups keep dying too. The alliances of
    its coalition aren't others: they stage together."""
    coalition = coalition_of(entity)
    mates = alliances_in(coalition) if coalition else [entity]
    groups = (
        IntelGroupKillmail.objects.filter(
            location_id__in=location_ids, lost=True
        )
        .exclude(entity__in=mates)
        .values("location_id", "entity_id")
        .annotate(losses=Count("id"))
        .filter(losses__gte=BUSY_LOSSES)
    )
    counts = Counter(row["location_id"] for row in groups)
    return {place for place, n in counts.items() if n >= BUSY_GROUPS}


def stagings(case: _Case) -> list[Finding]:
    """Their pilots die at one station, week after week."""
    spots = defaultdict(list)
    for row in case.ships_lost:
        if (
            row.location_id
            and row.location_id not in GATES
            and row.solar_system_id not in TRADE_HUBS
            # Near a moon or planet says little, unless they live there.
            and (
                row.location_id in STATIONS
                or row.solar_system_id in case.homes
            )
        ):
            spots[row.location_id].append(row)
    busy = _busy(case.entity, set(spots))
    best: dict[int, Finding] = {}
    for spot, rows in spots.items():
        pilots = len({row.pilots[0][0] for row in rows})
        days = len({row.killed_at.date() for row in rows})
        if (
            spot in busy
            or pilots < STAGING_PILOTS
            or days < STAGING_DAYS
            or rows[-1].killed_at - rows[0].killed_at < STAGING_SPAN
        ):
            continue
        system_id = rows[0].solar_system_id
        system = case.system(system_id)
        type_id, place = None, ""
        if spot in STATIONS:
            place = _place(case.place(spot, resolve_location_name), system)
        else:
            type_id, type_name = max(case.homes[system_id])
            place = f"Their {type_name}"
        finding = Finding(
            key=f"staging:{system_id}",
            kind=IntelRecord.Kind.STAGING.value,
            reason="deaths",
            score=60 + min(30, days * 2),
            system_id=system_id,
            system_name=system,
            type_id=type_id,
            place=place[:100],
            pilots=pilots,
            days=days,
            proof=[_proof(row) for row in rows[: -EVIDENCE_SHOWN - 1 : -1]],
        )
        if system_id not in best or finding.days > best[system_id].days:
            best[system_id] = finding
    return list(best.values())


def _new_ship(row, later: list[tuple[datetime, int, bool]]) -> bool:
    """Whether the pilot was in a new ship there within 25 minutes."""
    start = bisect_right(later, (row.killed_at, float("inf"), True))
    for at, ship, lost in later[start:]:
        gap = at - row.killed_at
        if gap > NEW_SHIP_WITHIN:
            return False
        # The old ship can still show on kills it had shot at.
        if lost or ship != row.victim_type_id or gap >= OLD_SHOTS:
            return True
    return False


def ship_caches(case: _Case) -> list[Finding]:
    """Pilots die, then fly a new ship in the same system soon after."""
    seen = defaultdict(list)
    for row in case.rows:
        for character_id, ship in row.pilots:
            if ship not in NOT_SHIPS:
                seen[(character_id, row.solar_system_id)].append(
                    (row.killed_at, ship, row.lost)
                )
    systems = defaultdict(list)
    for row in case.ships_lost:
        later = seen[(row.pilots[0][0], row.solar_system_id)]
        if row.solar_system_id not in TRADE_HUBS and _new_ship(row, later):
            systems[row.solar_system_id].append(row)
    found = []
    for system_id, rows in systems.items():
        pilots = len({row.pilots[0][0] for row in rows})
        days = len({row.killed_at.date() for row in rows})
        if pilots < CACHE_PILOTS or days < CACHE_DAYS:
            continue
        found.append(
            Finding(
                key=f"cache:{system_id}",
                kind=IntelRecord.Kind.SHIP_CACHE.value,
                reason="new_ship",
                score=55 + min(30, pilots * 2),
                system_id=system_id,
                system_name=case.system(system_id),
                pilots=pilots,
                days=days,
                proof=[
                    _proof(row) for row in rows[: -EVIDENCE_SHOWN - 1 : -1]
                ],
            )
        )
    return found


def _defenders(case: _Case, system_id: int, at: datetime) -> int:
    """How many of their pilots fought there around the timer."""
    return len(
        {
            pilot[0]
            for row in case.by_system.get(system_id, [])
            if abs(row.killed_at - at) <= TIMER_FIGHT
            for pilot in row.pilots
        }
    )


def timers(case: _Case) -> list[Finding]:
    """On the timer board as theirs, or with nobody's name and they came."""
    own_name = " ".join(case.entity.name.split()).lower()
    found = {}
    for timer in case.shared.timers:
        owners = {
            " ".join(name.split()).lower()
            for name in (timer.alliance_name, timer.corporation_name)
            if name and name.strip()
        }
        system_id = case.shared.system_ids.get(timer.system_name.lower())
        if not system_id or not own_name:
            continue
        pilots = 0
        if owners:
            if own_name not in owners:
                continue
        else:
            pilots = _defenders(case, system_id, timer.timer)
            if pilots < TIMER_PILOTS:
                continue
        name = normalise_name(timer.name, timer.system_name)
        key = f"timer:{system_id}:{timer.type}:{name}"[:200]
        if key in found:
            continue
        type_id = TIMER_TYPES[timer.type]
        found[key] = Finding(
            key=key,
            kind=IntelRecord.Kind.STRUCTURE.value,
            reason="timer_defended" if pilots else "timer_owner",
            score=50 if pilots else 90,
            system_id=system_id,
            system_name=timer.system_name,
            type_id=type_id,
            place=_structure_name(timer.name, timer.system_name),
            pilots=pilots,
            proof=[Proof(at=timer.timer.isoformat(), type_id=type_id)],
        )
    return list(found.values())


def _words(text: str) -> list[str]:
    clean = "".join(c if c.isalnum() else " " for c in text.lower())
    return clean.split()


def names_group(structure_name: str, group_name: str) -> bool:
    """Whether a structure's name carries the group's name.

    The whole name, or two words of it side by side that aren't small ones:
    "Hollow Crown forward base" for "Order of the Hollow Crown".
    """
    ours, theirs = _words(group_name), _words(structure_name)
    if not ours:
        return False
    if len(ours) == 1:
        return len(ours[0]) > 3 and ours[0] in theirs
    pairs = {
        pair for pair in zip(ours, ours[1:]) if not SMALL_WORDS & set(pair)
    }
    if not pairs:
        size = len(ours)
        return any(
            theirs[i : i + size] == ours for i in range(len(theirs) - size + 1)
        )
    return bool(pairs & set(zip(theirs, theirs[1:])))


def scans(case: _Case) -> list[Finding]:
    """A structure on a shared D-scan with their name in its name."""
    found = {}
    for report, type_id, full_name in case.shared.scanned:
        system = report.system_name or case.system(report.solar_system_id)
        name = _structure_name(full_name, system)
        key = f"scan:{report.solar_system_id}:{type_id}:{name.lower()}"[:200]
        if key in found or not names_group(name, case.entity.name):
            continue
        found[key] = Finding(
            key=key,
            kind=IntelRecord.Kind.STRUCTURE.value,
            reason="scan",
            score=75,
            system_id=report.solar_system_id,
            system_name=system,
            type_id=type_id,
            place=name,
            name=name,
            who=report.reporter_name,
            proof=[Proof(at=report.created_at.isoformat(), type_id=type_id)],
        )
    return list(found.values())


def _active_systems(case: _Case) -> Counter:
    since = timezone.now() - timedelta(days=FIGHTS_DAYS)
    return Counter(
        row.solar_system_id for row in case.rows if row.killed_at >= since
    )


def bridges(case: _Case) -> list[Finding]:
    """They hold the system, so the jump bridge is likely theirs."""
    if case.entity.kind != "alliance":
        return []
    held = set(case.shared.held.get(case.entity.eve_id, []))
    # A big alliance holds hundreds: only where they are active.
    active = [s for s, _ in _active_systems(case).most_common() if s in held]
    return [
        Finding(
            key=f"bridge:{system_id}",
            kind=IntelRecord.Kind.STRUCTURE.value,
            reason="holds",
            score=30,
            system_id=system_id,
            system_name=case.system(system_id),
            type_id=ANSIBLEX,
        )
        for system_id in active[:HELD_SHOWN]
    ]


RULES = (replaced, taken, stagings, ship_caches, timers, scans, bridges)


def _fights_in(case: _Case) -> list[dict]:
    since = timezone.now() - timedelta(days=FIGHTS_DAYS)
    # Older ones than the read got to are only some of them.
    since = max(since, case.read.covered_from or since)
    counts = Counter(
        row.solar_system_id
        for row in case.rows
        if not row.lost and row.killed_at >= since
    )
    return [
        {"system_id": s, "name": case.system(s), "kills": kills}
        for s, kills in counts.most_common(FIGHTS_SHOWN)
        if case.system(s)
    ]


def _name_proof(findings: list[Finding]) -> None:
    """Names now, so that the page never waits for ESI."""
    proof = [p for finding in findings for p in finding.proof]
    names = names_for({p.other_id for p in proof if p.other_id})
    types = type_info({p.type_id for p in proof})
    for p in proof:
        p.type_name = STRUCTURE_TYPES.get(p.type_id) or types[p.type_id].name
        p.other_name = names.get(p.other_id, "")


def work_out(read: IntelGroupRead, shared: Shared) -> None:
    """Put the findings and where they fight on ``read``; it isn't saved."""
    case = _Case(read, shared)
    best: dict[str, Finding] = {}
    for rule in RULES:
        for finding in rule(case):
            if not finding.system_name:
                continue
            known = best.get(finding.key)
            if known is None or finding.score > known.score:
                best[finding.key] = finding
    ranked = sorted(best.values(), key=lambda f: (-f.score, f.key))
    _name_proof(ranked)
    read.findings = [asdict(finding) for finding in ranked]
    read.fights_in = _fights_in(case)
