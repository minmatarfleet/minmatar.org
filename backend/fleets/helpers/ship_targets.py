"""Ship targets beyond the line list itself: lines to start from, ships on
no line, who could fill a short line and what a pilot's hangar can bring.

The line list, progress and saving live in fleets.helpers.private_fleets.
See docs/fleets/private-fleets.md.
"""

from __future__ import annotations

from collections import defaultdict

from django.db.models.functions import Coalesce

from eveonline.constants import MINMATAR_FLEET_ALLIANCE_ID
from eveonline.helpers.characters.identity import primary_refs_for_users
from eveonline.models import EveCharacter, EveCharacterAsset, EveLocation
from fleets.helpers.composition import fleet_composition
from fleets.helpers.invite_chance import (
    CHANCES,
    GROUPS_FROM,
    fleets_flown,
    group_from,
    in_ten,
)
from fleets.helpers.private_fleets import (
    _group_ids_by_type,
    _line_matches,
    invite_blocks,
    volunteer_hulls,
)
from fleets.models import (
    EveFleet,
    EveFleetComing,
    EveFleetInvite,
    EveFleetShipTarget,
    EveFleetShipVolunteer,
)

# Copy from lists the creator's last few fleets that had targets.
MAX_PAST_FLEETS = 5


def doctrine_target_lines(fleet: EveFleet) -> list[dict]:
    """One line per EVE group in the fleet's composition, in role order,
    listing the composition's hulls in that group. The FC types the counts."""
    lines: dict[str, list[int]] = {}
    for entry in fleet_composition(fleet):
        if not entry.ship_id:
            continue
        name = entry.ship_group or entry.ship_name or entry.name
        hulls = lines.setdefault(name, [])
        if entry.ship_id not in hulls:
            hulls.append(entry.ship_id)
    return [
        {"name": name[:64], "ship_type_ids": hulls}
        for name, hulls in lines.items()
    ]


def past_target_fleets(user, exclude_fleet_id: int) -> list[dict]:
    """The user's own recent fleets that had targets, to copy lines from.
    Only fleets they created, so a private fleet never leaks to someone
    else."""
    fleets = (
        EveFleet.objects.filter(created_by=user, ship_targets__isnull=False)
        .exclude(id=exclude_fleet_id)
        .distinct()
        .order_by("-start_time")[:MAX_PAST_FLEETS]
    )
    out = []
    for fleet in fleets:
        out.append(
            {
                "fleet_id": fleet.id,
                "title": fleet.objective or fleet.description or "Fleet",
                "start_time": fleet.start_time,
                "lines": [
                    {
                        "name": target.name,
                        "target": target.target,
                        "ship_type_ids": list(target.ship_type_ids or []),
                        "group_ids": list(target.group_ids or []),
                    }
                    for target in fleet.ship_targets.all()
                ],
            }
        )
    return out


def unmatched_hulls(fleet: EveFleet) -> list[dict]:
    """Hulls signed up that no target line counts, with how many
    characters fly each. Empty when the fleet has no targets."""
    targets = list(EveFleetShipTarget.objects.filter(eve_fleet=fleet))
    if not targets:
        return []
    hulls = volunteer_hulls(fleet)
    groups = _group_ids_by_type({type_id for _, type_id in hulls})
    characters: dict[int, set[int]] = defaultdict(set)
    for character_id, type_id in hulls:
        if not any(
            _line_matches(target, type_id, groups.get(type_id))
            for target in targets
        ):
            characters[type_id].add(character_id)
    names = _type_names(characters.keys())
    return [
        {
            "ship_type_id": type_id,
            "ship_name": names.get(type_id, f"Ship {type_id}"),
            "characters": len(ids),
        }
        for type_id, ids in sorted(
            characters.items(), key=lambda item: (-len(item[1]), item[0])
        )
    ]


def line_owners(fleet: EveFleet, target: EveFleetShipTarget) -> dict:
    """Alliance players not yet invited who own a hull this line counts and
    can fly it, the most likely to come first. One row per player, with the
    hull that suits best: at the form-up, then flown last. Pilots who can't
    be invited now come last, with why."""
    # Imported here: hull_use reads the fleet models.
    # pylint: disable=import-outside-toplevel
    from idle_assets.models import HullUse

    type_ids = line_type_ids(target)
    invited = set(
        EveFleetInvite.objects.filter(eve_fleet=fleet).values_list(
            "user_id", flat=True
        )
    )
    if fleet.created_by_id:
        invited.add(fleet.created_by_id)
    assets = list(
        EveCharacterAsset.objects.filter(
            type_id__in=type_ids,
            character__alliance_id=MINMATAR_FLEET_ALLIANCE_ID,
            character__user__is_active=True,
        )
        # Its pilot has to free it in game first.
        .exclude(in_asset_safety=True)
        .exclude(character__user_id__in=invited)
        # They keep where their ships are to themselves.
        .exclude(character__user__private_assets__isnull=False)
        .values_list(
            "character__user_id",
            "character__character_id",
            "character__character_name",
            "type_id",
            "type_name",
            Coalesce("root_location_id", "location_id"),
            "location_name",
        )
        .order_by("character__user_id", "id")
    )
    uses = {
        (user_id, type_id): (last_used, can_fly)
        for user_id, type_id, last_used, can_fly in HullUse.objects.filter(
            user_id__in={asset[0] for asset in assets}, type_id__in=type_ids
        ).values_list("user_id", "type_id", "last_used", "can_fly")
    }
    systems = _system_names(asset[5] for asset in assets)
    formup = _formup_name(fleet)
    best: dict[int, dict] = {}
    for user_id, character_id, name, type_id, hull, place, station in assets:
        last_used, can_fly = uses.get((user_id, type_id), (None, None))
        # None is a pilot whose skills we haven't read: they stay.
        if can_fly is False:
            continue
        row = {
            "user_id": user_id,
            "character_id": character_id,
            "character_name": name,
            "ship_type_id": type_id,
            "ship_name": hull,
            "location_name": systems.get(place)
            or (station or "").split(" - ")[0],
            "at_formup": bool(formup) and formup in (station or ""),
            "last_flown": last_used,
        }
        if user_id not in best or _ship_order(row) < _ship_order(
            best[user_id]
        ):
            best[user_id] = row
    return {
        **_with_chances(fleet, best),
        "formup": formup,
        "pilots": _in_order(best.values()),
    }


def _ship_order(row: dict) -> tuple:
    """At the form-up first, then flown last."""
    flown = row["last_flown"]
    return (not row["at_formup"], -flown.timestamp() if flown else 0)


def _in_order(rows) -> list[dict]:
    return sorted(
        rows,
        key=lambda row: (
            row["blocked"] is not None,
            -(row["chance"] or 0),
            # Only tells pilots apart while we have no chances.
            0 if row["chance"] else -row["fleets_flown"],
            *_ship_order(row),
            row["character_name"].lower(),
        ),
    )


def _with_chances(fleet: EveFleet, best: dict[int, dict]) -> dict:
    """Fill in who each pilot is, how likely they are to come and why they
    can't be invited. Returns what the whole list shares."""
    fleets, flown = fleets_flown(best, fleet.start_time)
    chances = CHANCES.get_or_queue() or {}
    mains = primary_refs_for_users(best)
    blocks = invite_blocks(fleet, best)
    signed_up = _signed_up_user_ids(fleet, best)
    for user_id, row in best.items():
        if user_id in mains:
            row["character_id"], row["character_name"] = mains[user_id]
        count = flown.get(user_id, 0)
        blocked, week = blocks.get(user_id, (None, None))
        row.update(
            fleets_flown=count,
            chance=chances.get(group_from(count)),
            blocked="signed_up" if user_id in signed_up else blocked,
            free_at=week["free_at"] if week else None,
        )
        row["in_ten"] = in_ten(row["chance"]) if row["chance"] else None
    return {
        "fleets": fleets,
        "chances": [
            {
                "fleets_from": low,
                "fleets_to": above - 1 if above else None,
                "in_ten": in_ten(chances[low]),
            }
            for low, above in zip(GROUPS_FROM, (None, *GROUPS_FROM))
            if low in chances
        ],
    }


def _signed_up_user_ids(fleet: EveFleet, user_ids) -> set[int]:
    """Who is coming already, so an invite would be wasted on them."""
    return set(
        EveFleetComing.objects.filter(
            eve_fleet=fleet, user_id__in=list(user_ids)
        ).values_list("user_id", flat=True)
    ) | set(
        EveCharacter.objects.filter(
            user_id__in=list(user_ids),
            character_id__in=EveFleetShipVolunteer.objects.filter(
                eve_fleet=fleet
            ).values("character_id"),
        ).values_list("user_id", flat=True)
    )


def _system_names(location_ids) -> dict[int, str]:
    # Imported here: places reads the structures app.
    # pylint: disable=import-outside-toplevel
    from idle_assets.helpers.places import places

    return {
        location_id: place.system_name
        for location_id, place in places(location_ids).items()
        if place.system_name
    }


def my_target_hangar(fleet: EveFleet, user) -> dict:
    """For the ship picker: which target line each composition hull counts
    toward, and which composition hulls each of the user's characters
    owns (from ESI assets).

    While the alliance is deployed (a location has deployment_active) and
    the fleet has a form-up location, each character also says where each
    hull is parked, and ``formup_ship_type_ids`` keeps only the hulls at the
    form-up. Otherwise it repeats ``ship_type_ids`` and ``parked`` is empty.
    """
    composition_hulls = {
        entry.ship_id for entry in fleet_composition(fleet) if entry.ship_id
    }
    targets = list(EveFleetShipTarget.objects.filter(eve_fleet=fleet))
    groups = _group_ids_by_type(composition_hulls)
    lines = []
    for type_id in sorted(composition_hulls):
        for target in targets:
            if _line_matches(target, type_id, groups.get(type_id)):
                lines.append({"ship_type_id": type_id, "target_id": target.id})
                break
    assets = []
    if composition_hulls:
        assets = list(
            EveCharacterAsset.objects.filter(
                character__user=user, type_id__in=composition_hulls
            )
            .values_list(
                "character__character_id",
                "type_id",
                "location_id",
                "location_name",
            )
            .order_by("character__character_id", "id")
        )
    owned: dict[int, set[int]] = defaultdict(set)
    for character_id, type_id, _, _ in assets:
        owned[character_id].add(type_id)
    parked = _parked_hulls(fleet, assets)
    return {
        "lines_by_ship": lines,
        "hangars": [
            {
                "character_id": character_id,
                "ship_type_ids": sorted(types),
                "formup_ship_type_ids": (
                    sorted(
                        row["ship_type_id"]
                        for row in parked[character_id]
                        if row["at_formup"]
                    )
                    if parked is not None
                    else sorted(types)
                ),
                "parked": parked[character_id] if parked is not None else [],
            }
            for character_id, types in sorted(owned.items())
        ],
    }


def _parked_hulls(fleet: EveFleet, assets: list) -> dict | None:
    """Per character, one row per hull: where it is parked, at the form-up
    when one is there. None when there is no deployment or no form-up."""
    formup = fleet.formup_location
    if (
        formup is None
        or not EveLocation.objects.filter(deployment_active=True).exists()
    ):
        return None
    short_names = dict(
        EveLocation.objects.filter(
            location_id__in={row[2] for row in assets}
        ).values_list("location_id", "short_name")
    )
    best: dict[int, dict[int, dict]] = defaultdict(dict)
    for character_id, type_id, location_id, location_name in assets:
        here = location_id == formup.location_id
        current = best[character_id].get(type_id)
        if current and (current["at_formup"] or not here):
            continue
        best[character_id][type_id] = {
            "ship_type_id": type_id,
            "location_id": location_id,
            "location_name": short_names.get(location_id)
            or (location_name or "").split(" - ")[0],
            "at_formup": here,
        }
    return defaultdict(
        list,
        {
            character_id: [rows[type_id] for type_id in sorted(rows)]
            for character_id, rows in best.items()
        },
    )


def line_type_ids(target: EveFleetShipTarget) -> set[int]:
    """Every hull a line counts: its hulls plus each hull in its groups."""
    # pylint: disable=import-outside-toplevel
    from eveuniverse.models import EveType

    type_ids = set(target.ship_type_ids or [])
    if target.group_ids:
        type_ids |= set(
            EveType.objects.filter(
                eve_group_id__in=list(target.group_ids)
            ).values_list("id", flat=True)
        )
    return type_ids


def _type_names(type_ids) -> dict[int, str]:
    # pylint: disable=import-outside-toplevel
    from eveuniverse.models import EveType

    return dict(
        EveType.objects.filter(id__in=list(type_ids)).values_list("id", "name")
    )


def _formup_name(fleet: EveFleet) -> str:
    location = fleet.formup_location or fleet.location
    if not location:
        return ""
    return location.solar_system_name or location.location_name or ""
