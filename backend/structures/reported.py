"""Structures pilots report, and how a report finds the row it describes.

A report never knows the structure's ESI id, so it is matched on what a
pilot can see in space: the system, the type and the name. Reported rows
get ids from a far-negative range (EveStructure.REPORTED_ID_BASE) and are
always alliance-wide. When the hourly ESI sync later meets the same
structure, the reported row is folded into the ESI row.

A Metenox Moon Drill reported from a moon row stores that moon, so the
moons tab can show who holds the drill.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Iterable, Optional

from django.db import IntegrityError, transaction
from django.db.models import F, Min
from django.utils import timezone

from campaigns.constants import FACTION_HULLS, hull_type_id
from eveonline.models import EveCorporation
from groups.helpers.feature_access import can_use_feature
from intel.models import IntelTask, IntelTaskDelivery
from moons.metenox import METENOX_TYPE_ID
from moons.models import EveMoon
from structures.models import EveStructure, EveStructureTimer
from universe.access import MOONS_FEATURE

logger = logging.getLogger(__name__)

# Types a pilot can report, by type id.
REPORTABLE_TYPES = {
    35832: "Astrahus",
    35833: "Fortizar",
    35834: "Keepstar",
    35825: "Raitaru",
    35826: "Azbel",
    35827: "Sotiyo",
    35835: "Athanor",
    35836: "Tatara",
    35841: "Ansiblex Jump Gate",
    35840: "Pharolux Cyno Beacon",
    37534: "Tenebrex Cyno Jammer",
    METENOX_TYPE_ID: "Metenox Moon Drill",
    # Faction variants: the same hull with a different look and bonuses.
    47512: "'Moreau' Fortizar",
    47513: "'Draccous' Fortizar",
    47514: "'Horizon' Fortizar",
    47515: "'Marginis' Fortizar",
    47516: "'Prometheus' Fortizar",
    40340: "Upwell Palatine Keepstar",
}


def same_hull(a: Optional[int], b: Optional[int]) -> bool:
    """The same type, or a plain hull and one of its faction variants. Two
    different variants ('Moreau' and 'Draccous') are different structures."""
    if a == b:
        return True
    if a in FACTION_HULLS and b in FACTION_HULLS:
        return False
    return hull_type_id(a) == hull_type_id(b)


class ReportError(ValueError):
    pass


def normalise_name(name: str, system_name: str = "") -> str:
    """Lower case, single spaces, without a leading "<system> - "."""
    value = re.sub(r"\s+", " ", (name or "").strip()).lower()
    if system_name:
        prefix = f"{system_name.strip().lower()} - "
        if value.startswith(prefix):
            value = value[len(prefix) :]
    return value


def _esi_ids(names: list[str]) -> dict:
    """ESI's exact name lookup, or {} when ESI cannot answer."""
    # pylint: disable=import-outside-toplevel
    from eveonline.client import EsiClient

    names = [name.strip() for name in names if name and name.strip()]
    if not names:
        return {}
    try:
        response = EsiClient(None).resolve_universe_ids(names)
        if not response.success():
            return {}
        return response.results() or {}
    except Exception:  # pylint: disable=broad-exception-caught
        logger.warning("ESI name lookup failed for %s", names, exc_info=True)
        return {}


def _esi_id(found: dict, key: str, name: str) -> Optional[int]:
    for row in found.get(key) or []:
        if str(row.get("name", "")).lower() == name.strip().lower():
            return int(row["id"])
    return None


def solar_system_id(name: str) -> Optional[int]:
    """
    The system's id. The local universe table only holds the systems
    something has loaded, which leaves out most of null-sec (where jump
    gates are), so an unknown name is looked up in ESI and loaded.
    """
    if not name or not name.strip():
        return None
    # pylint: disable=import-outside-toplevel
    from eveuniverse.models import EveSolarSystem

    system = EveSolarSystem.objects.filter(name__iexact=name.strip()).first()
    if system:
        return system.id
    system_id = _esi_id(_esi_ids([name]), "systems", name)
    if system_id is None:
        return None
    try:
        EveSolarSystem.objects.get_or_create_esi(id=system_id)
    except Exception:  # pylint: disable=broad-exception-caught
        logger.warning("Could not load solar system %s", system_id)
    return system_id


def default_name(system_name: str, type_id: int) -> str:
    """The name a report without one gets: "<system> - <type>"."""
    return f"{system_name} - {REPORTABLE_TYPES[type_id]}"


def _has_default_name(structure: EveStructure) -> bool:
    """A reported row still named after its type, so the reporter left
    the name empty and it may hold the wrong type."""
    return (
        structure.source == EveStructure.SOURCE_REPORTED
        and normalise_name(structure.name, structure.system_name)
        == (structure.type_name or "").strip().lower()
    )


def candidates(
    structures: Iterable[EveStructure], type_id: int, name: str, system_name
) -> list[EveStructure]:
    """Rows in the system worth offering: same type, a similar name, or a
    reported row with no name of its own (its type may be the mistake the
    reporter is correcting)."""
    wanted = normalise_name(name, system_name)
    picked = []
    for structure in structures:
        same_type = same_hull(structure.type_id, type_id)
        theirs = normalise_name(structure.name, structure.system_name)
        similar = bool(wanted) and (wanted in theirs or theirs in wanted)
        if same_type or similar or _has_default_name(structure):
            picked.append(structure)
    picked.sort(
        key=lambda s: (
            normalise_name(s.name, s.system_name) != wanted,
            not same_hull(s.type_id, type_id),
            s.type_id != type_id,
            s.name,
        )
    )
    return picked


@dataclass
class Match:
    structure: Optional[EveStructure]
    ambiguous: bool = False


def match_structure(
    structures: Iterable[EveStructure],
    type_id: int,
    name: str,
    system_name: str,
    corporation_name: str = "",
) -> Match:
    """
    The first rule with exactly one hit wins:
    1. the same normalised name;
    2. the same type and owning corporation;
    3. with no name given, the only structure of that type.
    More than one hit on a rule is ambiguous.
    """
    rows = list(structures)
    wanted = normalise_name(name, system_name)
    if wanted:
        named = [
            s for s in rows if normalise_name(s.name, s.system_name) == wanted
        ]
        if len(named) == 1:
            return Match(named[0])
        if len(named) > 1:
            return Match(None, ambiguous=True)
    if corporation_name:
        owned = [
            s
            for s in rows
            if same_hull(s.type_id, type_id)
            and s.owner_name.strip().lower()
            == corporation_name.strip().lower()
        ]
        if len(owned) == 1:
            return Match(owned[0])
        if len(owned) > 1:
            return Match(None, ambiguous=True)
    if not wanted:
        same_type = [s for s in rows if same_hull(s.type_id, type_id)]
        if len(same_type) == 1:
            return Match(same_type[0])
        if len(same_type) > 1:
            return Match(None, ambiguous=True)
    return Match(None)


@dataclass
class ReportDetails:
    system_name: str
    type_id: int
    name: str = ""
    corporation_name: str = ""
    alliance_name: str = ""
    reinforce_hour: Optional[int] = None
    fitting: str = ""


def _clean(details: ReportDetails) -> ReportDetails:
    if details.type_id not in REPORTABLE_TYPES:
        raise ReportError("Pick a structure type from the list.")
    if details.reinforce_hour is not None and not (
        0 <= details.reinforce_hour <= 23
    ):
        raise ReportError("The reinforcement hour is 0 to 23, in EVE time.")
    details.name = re.sub(r"\s+", " ", details.name or "").strip()[:255]
    details.corporation_name = (details.corporation_name or "").strip()[:255]
    details.alliance_name = (details.alliance_name or "").strip()[:255]
    details.fitting = (details.fitting or "").strip()
    if details.corporation_name and not details.alliance_name:
        details.alliance_name = owner_alliance_name(details.corporation_name)
    return details


def _next_reported_id() -> int:
    lowest = EveStructure.all_objects.filter(
        id__lte=EveStructure.REPORTED_ID_BASE
    ).aggregate(lowest=Min("id"))["lowest"]
    return (
        (lowest - 1) if lowest is not None else EveStructure.REPORTED_ID_BASE
    )


def _corporation(name: str) -> Optional[EveCorporation]:
    if not name:
        return None
    return EveCorporation.objects.filter(name__iexact=name).first()


def owner_alliance_name(corporation_name: str) -> str:
    """
    The alliance the owning corporation is in, so a reporter only types the
    corporation from Show Info: from our own records when we know the
    corporation, else from ESI. Empty when it has none or ESI cannot say.
    """
    if not corporation_name:
        return ""
    corporation = _corporation(corporation_name)
    if corporation is not None and corporation.alliance_id:
        return corporation.alliance.name or ""
    # pylint: disable=import-outside-toplevel
    from eveonline.client import EsiClient
    from eveonline.models import EveAlliance

    corporation_id = _esi_id(
        _esi_ids([corporation_name]), "corporations", corporation_name
    )
    if corporation_id is None:
        return ""
    client = EsiClient(None)
    try:
        info = client.get_corporation(corporation_id)
        if not info.success():
            return ""
        alliance_id = (info.results() or {}).get("alliance_id")
        if not alliance_id:
            return ""
        known = EveAlliance.objects.filter(alliance_id=alliance_id).first()
        if known is not None and known.name:
            return known.name
        alliance = client.get_alliance(alliance_id)
        if not alliance.success():
            return ""
        return str((alliance.results() or {}).get("name") or "")
    except Exception:  # pylint: disable=broad-exception-caught
        logger.warning(
            "ESI alliance lookup failed for %s",
            corporation_name,
            exc_info=True,
        )
        return ""


def apply_report(structure: EveStructure, details: ReportDetails, user):
    """
    Update a row from a report. On an ESI row a report only fills what ESI
    leaves empty (fitting, reinforcement hour) and never
    touches ESI-owned fields (type included). On a reported row it also
    corrects the type. It never changes visibility or source.
    """
    now = timezone.now()
    if structure.source == EveStructure.SOURCE_ESI:
        if details.fitting and not structure.fitting:
            structure.fitting = details.fitting
        if (
            details.reinforce_hour is not None
            and structure.reinforce_hour is None
        ):
            structure.reinforce_hour = details.reinforce_hour
    else:
        if details.type_id != structure.type_id:
            # A reported row's type is only what a pilot picked, so a
            # later report on the same row corrects it.
            if not details.name and _has_default_name(structure):
                structure.name = default_name(
                    structure.system_name, details.type_id
                )
            structure.type_id = details.type_id
            structure.type_name = REPORTABLE_TYPES[details.type_id]
        if details.name:
            structure.name = details.name
        if details.corporation_name:
            corporation = _corporation(details.corporation_name)
            structure.corporation = corporation
            structure.owner_corporation_name = (
                "" if corporation else details.corporation_name
            )
        if details.alliance_name:
            structure.owner_alliance_name = details.alliance_name
        if details.reinforce_hour is not None:
            structure.reinforce_hour = details.reinforce_hour
        if details.fitting:
            structure.fitting = details.fitting
    structure.last_confirmed_at = now
    structure.last_confirmed_by = user
    structure.save()
    return structure


def create_reported(
    details: ReportDetails, system_id: int, user, possible_duplicate=False
) -> EveStructure:
    corporation = _corporation(details.corporation_name)
    now = timezone.now()
    for _ in range(5):
        try:
            with transaction.atomic():
                return EveStructure.objects.create(
                    id=_next_reported_id(),
                    system_id=system_id,
                    system_name=details.system_name,
                    type_id=details.type_id,
                    type_name=REPORTABLE_TYPES[details.type_id],
                    name=details.name
                    or default_name(details.system_name, details.type_id),
                    reinforce_hour=details.reinforce_hour,
                    fitting=details.fitting or None,
                    corporation=corporation,
                    owner_corporation_name=(
                        "" if corporation else details.corporation_name
                    ),
                    owner_alliance_name=details.alliance_name,
                    visibility=EveStructure.VISIBILITY_ALLIANCE,
                    source=EveStructure.SOURCE_REPORTED,
                    reported_by=user,
                    reported_at=now,
                    last_confirmed_at=now,
                    last_confirmed_by=user,
                    possible_duplicate=possible_duplicate,
                )
        except IntegrityError:
            continue
    raise ReportError("Could not save the report. Try again.")


_PLANET_ROMAN = re.compile(r"^[IVXLC]+$")


def _roman_to_int(roman: str) -> int:
    values = {
        "I": 1,
        "V": 5,
        "X": 10,
        "L": 50,
        "IV": 4,
        "IX": 9,
        "XL": 40,
    }
    total, index = 0, 0
    while index < len(roman):
        if index + 1 < len(roman) and roman[index : index + 2] in values:
            total += values[roman[index : index + 2]]
            index += 2
        elif roman[index] in values:
            total += values[roman[index]]
            index += 1
        else:
            raise KeyError(roman[index])
    return total


def _int_to_roman(number: int) -> str:
    pairs = (
        (40, "XL"),
        (10, "X"),
        (9, "IX"),
        (5, "V"),
        (4, "IV"),
        (1, "I"),
    )
    roman = ""
    for value, numeral in pairs:
        while number >= value:
            roman += numeral
            number -= value
    return roman


def _normalize_moon_planet(planet: str) -> str:
    roman = (planet or "").strip().upper()
    if not roman or not _PLANET_ROMAN.fullmatch(roman):
        raise ReportError(
            "Planet must be a Roman numeral from I to XL (for example VII)."
        )
    try:
        number = _roman_to_int(roman)
    except KeyError as exc:
        raise ReportError(
            "Planet must be a Roman numeral from I to XL (for example VII)."
        ) from exc
    if number < 1 or number > 40:
        raise ReportError(
            "Planet must be a Roman numeral from I to XL (for example VII)."
        )
    return _int_to_roman(number)


def _require_moons_view(user) -> None:
    if not can_use_feature(user, MOONS_FEATURE):
        raise ReportError("You cannot link a moon to this report.")


def _catalog_moon_exists(
    system_name: str, planet: str, moon_number: int, system_id: int | None
) -> bool:
    """True when SDE knows this moon in the system (DB only, no ESI)."""
    # pylint: disable=import-outside-toplevel
    from eveuniverse.models import EveMoon as CatalogMoon, EveSolarSystem

    system = None
    if system_id:
        system = EveSolarSystem.objects.filter(id=system_id).first()
    if system is None:
        system = EveSolarSystem.objects.filter(
            name__iexact=system_name.strip()
        ).first()
    if system is None:
        return False
    moon_label = f"{system.name} {planet} - Moon {moon_number}"
    return CatalogMoon.objects.filter(
        name=moon_label,
        eve_planet__eve_solar_system_id=system.id,
    ).exists()


def _get_or_create_moon_record(
    user,
    system_key: str,
    planet: str,
    moon_number: int,
    system_id: int | None,
) -> EveMoon:
    """Our moon row for a system/planet/number the SDE lists."""
    moon = EveMoon.objects.filter(
        system__iexact=system_key,
        planet=planet,
        moon=moon_number,
    ).first()
    if moon is not None:
        return moon
    # pylint: disable=import-outside-toplevel
    from eveuniverse.models import EveSolarSystem

    system_name = system_key
    if system_id:
        canonical = EveSolarSystem.objects.filter(id=system_id).first()
        if canonical:
            system_name = canonical.name
    try:
        with transaction.atomic():
            return EveMoon.objects.create(
                system=system_name,
                planet=planet,
                moon=moon_number,
                reported_by=user,
            )
    except IntegrityError:
        return EveMoon.objects.get(
            system__iexact=system_key,
            planet=planet,
            moon=moon_number,
        )


def _resolve_target_moon(
    user,
    system_name: str,
    system_id: int | None,
    moon_id: Optional[int],
    moon_planet: Optional[str],
    moon_number: Optional[int],
) -> Optional[EveMoon]:
    """The moon a Metenox report names, if any."""
    system_key = system_name.strip()
    if moon_id is not None:
        _require_moons_view(user)
        moon = EveMoon.objects.filter(pk=moon_id).first()
        if moon is None or moon.system.strip().lower() != system_key.lower():
            raise ReportError("We cannot link that moon.")
        return moon
    if moon_planet is None and moon_number is None:
        return None
    _require_moons_view(user)
    if not moon_planet or moon_number is None:
        raise ReportError(
            "Pick a planet and moon number, or leave both empty."
        )
    planet = _normalize_moon_planet(moon_planet)
    if moon_number < 1 or moon_number > 200:
        raise ReportError("The moon number is 1 to 200.")
    moon = EveMoon.objects.filter(
        system__iexact=system_key,
        planet=planet,
        moon=moon_number,
    ).first()
    if moon is not None:
        return moon
    if not _catalog_moon_exists(system_key, planet, moon_number, system_id):
        raise ReportError("We do not know that moon in this system.")
    return _get_or_create_moon_record(
        user, system_key, planet, moon_number, system_id
    )


def _active_metenox_on_moon(moon_id: int) -> Optional[EveStructure]:
    return (
        EveStructure.objects.filter(
            moon_id=moon_id,
            type_id=METENOX_TYPE_ID,
        )
        .order_by(
            F("last_confirmed_at").desc(nulls_last=True),
            F("reported_at").desc(nulls_last=True),
            "-id",
        )
        .first()
    )


def _attach_moon(structure: EveStructure, moon: EveMoon) -> EveStructure:
    if structure.moon_id != moon.id:
        structure.moon = moon
        structure.save(update_fields=["moon"])
    return structure


def clear_moon_drill(moon: EveMoon, visible) -> bool:
    """Remove this moon's drill entry. ESI rows are unlinked, not deleted.
    `visible` is the caller's visible structures: a drill outside it is
    left alone and reads as no drill, so the caller cannot act on it. The
    moon is locked like a report, so a concurrent report or move cannot
    bring the drill back or lose it."""
    with transaction.atomic():
        _lock_moons(moon)
        drill = _active_metenox_on_moon(moon.id)
        if drill is None or not visible.filter(pk=drill.pk).exists():
            return False
        if drill.source == EveStructure.SOURCE_ESI:
            drill.moon = None
            drill.save(update_fields=["moon"])
        else:
            drill.delete()
    return True


def _moon_label(moon: EveMoon) -> str:
    """The same label the moons tab and report picker use: 'Amamake VII-3'."""
    return f"{moon.system} {moon.planet}-{moon.moon}"


def _store_metenox_on_moon(
    user,
    details: ReportDetails,
    picked: Optional[EveStructure],
    visible,
    system_id: int,
    target_moon: EveMoon,
    move_confirmed: bool = False,
) -> EveStructure:
    """One Metenox per moon: update the row already on it, or attach or create.

    A picked drill already on another moon is moved here when the target is
    free and the reporter confirmed the move. If the target already has a
    different drill, the report is refused.
    """
    existing = _active_metenox_on_moon(target_moon.id)
    if (
        picked is not None
        and picked.moon_id
        and picked.moon_id != target_moon.id
    ):
        if existing is not None and existing.id != picked.id:
            raise ReportError(
                f"{_moon_label(target_moon)} already has a drill. Clear it first."
            )
        source = picked.moon
        if source is None:
            source = EveMoon.objects.filter(pk=picked.moon_id).first()
        source_label = _moon_label(source) if source else "another moon"
        if not move_confirmed:
            raise ReportError(
                f"This drill is listed on {source_label}. "
                f"Reporting it here moves it to {_moon_label(target_moon)}. "
                "Confirm the move to continue."
            )
        structure = apply_report(picked, details, user)
        return _attach_moon(structure, target_moon)
    if existing is not None:
        structure = apply_report(existing, details, user)
        return _attach_moon(structure, target_moon)
    if picked is not None:
        structure = apply_report(picked, details, user)
        return _attach_moon(structure, target_moon)
    in_system = EveStructure.objects.filter(system_id=system_id)
    hidden = in_system.exclude(id__in=visible.values("id"))
    match = match_structure(
        hidden,
        details.type_id,
        details.name,
        details.system_name,
        details.corporation_name,
    )
    if match.structure is not None and match.structure.moon_id in (
        None,
        target_moon.id,
    ):
        structure = apply_report(match.structure, details, user)
    else:
        structure = create_reported(
            details,
            system_id,
            user,
            possible_duplicate=match.ambiguous,
        )
    return _attach_moon(structure, target_moon)


def record_report(
    user,
    details: ReportDetails,
    picked: Optional[EveStructure],
    visible,
    moon_id: Optional[int] = None,
    moon_planet: Optional[str] = None,
    moon_number: Optional[int] = None,
    move_confirmed: bool = False,
) -> EveStructure:
    """
    Store a report. `picked` is the row the reporter chose from the
    structures they can see, or None for "it is new". `visible` is the
    reporter's visible queryset. A new report still checks the rows the
    reporter cannot see, and the answer to the reporter is the same either
    way, so a report never tells them a hidden structure exists.

    A Metenox report that names a moon upserts the single drill on that
    moon, or moves a picked drill here when the reporter confirmed.
    Other types ignore moon fields. Bad moon data is an error and the
    report is not stored.
    """
    # Name lookup (ESI) stays outside the transaction.
    details = _clean(details)
    system_id = solar_system_id(details.system_name)
    if system_id is None:
        raise ReportError("We do not know that system. Check its spelling.")
    names_a_moon = details.type_id == METENOX_TYPE_ID and (
        moon_id is not None
        or moon_planet is not None
        or moon_number is not None
    )
    if names_a_moon:
        return _record_metenox_on_moon(
            user,
            details,
            picked,
            visible,
            system_id,
            moon_id,
            moon_planet,
            moon_number,
            move_confirmed,
        )
    with transaction.atomic():
        return _store_report(user, details, picked, visible, system_id)


def _lock_moons(*moons: Optional[EveMoon]) -> dict[int, EveMoon]:
    """Lock moons in id order so a move cannot deadlock with another report."""
    ids = sorted({moon.id for moon in moons if moon is not None})
    if not ids:
        return {}
    return {
        moon.id: moon
        for moon in EveMoon.objects.select_for_update().filter(pk__in=ids)
    }


def _record_metenox_on_moon(
    user,
    details: ReportDetails,
    picked: Optional[EveStructure],
    visible,
    system_id: int,
    moon_id: Optional[int],
    moon_planet: Optional[str],
    moon_number: Optional[int],
    move_confirmed: bool = False,
) -> EveStructure:
    """Upsert the one drill on a named moon, or move a confirmed pick.

    Production is MariaDB, which ignores the partial unique constraint
    in migration 0027, so two reports can both see no drill and create
    two rows. Lock the target moon — and the picked drill's moon, when
    moving — before the lookup, and if a concurrent insert still
    collides, retry as an update.
    """
    for _ in range(2):
        try:
            with transaction.atomic():
                target_moon = _resolve_target_moon(
                    user,
                    details.system_name,
                    system_id,
                    moon_id,
                    moon_planet,
                    moon_number,
                )
                if target_moon is None:
                    return _store_report(
                        user, details, picked, visible, system_id
                    )
                source_moon = None
                if (
                    picked is not None
                    and picked.moon_id
                    and picked.moon_id != target_moon.id
                ):
                    source_moon = picked.moon
                    if source_moon is None or source_moon.id != picked.moon_id:
                        source_moon = EveMoon.objects.filter(
                            pk=picked.moon_id
                        ).first()
                locked = _lock_moons(target_moon, source_moon)
                target_moon = locked[target_moon.id]
                if picked is not None:
                    locked_picked = (
                        EveStructure.objects.select_for_update()
                        .select_related("moon")
                        .filter(pk=picked.id)
                        .first()
                    )
                    if locked_picked is not None:
                        picked = locked_picked
                return _store_metenox_on_moon(
                    user,
                    details,
                    picked,
                    visible,
                    system_id,
                    target_moon,
                    move_confirmed,
                )
        except IntegrityError:
            continue
    raise ReportError("Could not save the report. Try again.")


def _store_report(
    user,
    details: ReportDetails,
    picked: Optional[EveStructure],
    visible,
    system_id: int,
) -> EveStructure:
    if picked is not None:
        return apply_report(picked, details, user)

    in_system = EveStructure.objects.filter(system_id=system_id)
    hidden = in_system.exclude(id__in=visible.values("id"))
    match = match_structure(
        hidden,
        details.type_id,
        details.name,
        details.system_name,
        details.corporation_name,
    )
    if match.structure is not None:
        return apply_report(match.structure, details, user)
    return create_reported(
        details, system_id, user, possible_duplicate=match.ambiguous
    )


def absorb_reported_structure(esi_structure: EveStructure) -> int:
    """
    The ESI sync met a structure for the first time. A reported row for it
    hands over its timers and intel tasks and becomes the ESI row's history: the ESI row
    keeps the reporter and alliance-wide visibility, since pilots already
    saw it. Returns how many reported rows were folded in.
    """
    reported = EveStructure.objects.filter(
        source=EveStructure.SOURCE_REPORTED, system_id=esi_structure.system_id
    )
    match = match_structure(
        reported,
        esi_structure.type_id,
        esi_structure.name,
        esi_structure.system_name,
    )
    if match.structure is None:
        return 0
    row = match.structure
    with transaction.atomic():
        EveStructureTimer.objects.filter(structure=row).update(
            structure=esi_structure
        )
        for model in (IntelTask, IntelTaskDelivery):
            model.objects.filter(structure=row).update(structure=esi_structure)
        esi_structure.visibility = EveStructure.VISIBILITY_ALLIANCE
        esi_structure.reported_by = row.reported_by
        esi_structure.reported_at = row.reported_at
        esi_structure.last_confirmed_at = row.last_confirmed_at
        esi_structure.last_confirmed_by = row.last_confirmed_by
        for field in (
            "is_target",
            "target_note",
            "targeted_by",
            "targeted_at",
            "condition",
            "condition_by",
            "condition_at",
        ):
            setattr(esi_structure, field, getattr(row, field))
        if not esi_structure.affiliated_alliance_name:
            esi_structure.affiliated_alliance_name = (
                row.affiliated_alliance_name
            )
        moon_id = row.moon_id
        if moon_id:
            # Same lock as a report on this moon (one drill per moon).
            EveMoon.objects.select_for_update().filter(pk=moon_id).first()
        # Delete the reported row first: while it is active, a Metenox on
        # the same moon would break the one-drill-per-moon constraint.
        row.delete()
        if moon_id:
            esi_structure.moon_id = moon_id
        esi_structure.save()
    logger.info(
        "Folded reported structure %s into ESI structure %s",
        row.id,
        esi_structure.id,
    )
    return 1
