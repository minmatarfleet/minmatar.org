from datetime import timedelta

from django.db.models import Q

from eveonline.helpers.characters import user_primary_character
from eveonline.models import EveCorporation, EveCharacter
from fleets.models import EveFleet, EveFleetInstanceMember


def get_candidate_fleets_queryset(kill_time):
    """
    Fleets whose scheduled start or any EveFleetInstance activity overlaps
    [kill_time - 6h, kill_time + 6h]. Excludes cancelled fleets, and an
    allied FC's fleets unless their campaign covers them
    (fleets.helpers.ally_fleets.srp_denied).
    """
    window_start = kill_time - timedelta(hours=6)
    window_end = kill_time + timedelta(hours=6)

    scheduled_in_window = Q(
        start_time__gte=window_start,
        start_time__lte=window_end,
    )
    instance_overlaps = Q(
        evefleetinstance__start_time__lte=window_end,
    ) & (
        Q(evefleetinstance__end_time__isnull=True)
        | Q(evefleetinstance__end_time__gte=window_start)
    )

    return (
        EveFleet.objects.filter(scheduled_in_window | instance_overlaps)
        .exclude(status="cancelled")
        .exclude(Q(ally_fleet=True) & ~Q(campaign__ally_fleet_srp=True))
        .distinct()
        .select_related("created_by")
        .order_by("-start_time")
    )


def _fleet_commander_from_pc(
    pc: EveCharacter | None, corp_names: dict[int, str]
) -> dict:
    if not pc:
        return {
            "character_id": 0,
            "character_name": "",
            "corporation_id": 0,
            "corporation_name": "",
        }
    corp_id = int(pc.corporation_id) if pc.corporation_id is not None else 0
    corp_name = corp_names.get(corp_id, "") if corp_id else ""
    return {
        "character_id": pc.character_id,
        "character_name": pc.character_name or "",
        "corporation_id": corp_id,
        "corporation_name": corp_name,
    }


def fleets_pilot_was_in(fleet_ids, victim: EveCharacter) -> set[int]:
    """
    The fleets among fleet_ids where the victim, or another character on
    the victim's account, was tracked in the member list. SRP's submit
    check accepts the same characters (srp.helpers.account_tracked_in_fleet).
    """
    account = EveCharacter.objects.filter(
        user__isnull=False, user_id=victim.user_id
    ).values("character_id")
    return set(
        EveFleetInstanceMember.objects.filter(
            Q(character_id=victim.character_id) | Q(character_id__in=account),
            eve_fleet_instance__eve_fleet_id__in=fleet_ids,
        ).values_list("eve_fleet_instance__eve_fleet_id", flat=True)
    )


def serialize_candidate_fleets(fleets_qs, victim: EveCharacter) -> list[dict]:
    """
    Build API dicts for resolve-killmail candidate fleets.

    Fleets the victim's account was tracked in come first and carry
    in_fleet=True, so the pilot doesn't pick a nearby fleet they weren't in
    and get refused as "Character not in fleet". Order is otherwise kept.
    """
    fleets = list(fleets_qs)
    in_fleet_ids = fleets_pilot_was_in([fleet.id for fleet in fleets], victim)
    # list.sort is stable: newest first within each group.
    fleets.sort(key=lambda fleet: fleet.id not in in_fleet_ids)
    corp_ids: set[int] = set()
    commanders: list[EveCharacter | None] = []
    for fleet in fleets:
        if not fleet.created_by:
            commanders.append(None)
            continue
        pc = user_primary_character(fleet.created_by)
        commanders.append(pc)
        if pc and pc.corporation_id is not None:
            corp_ids.add(int(pc.corporation_id))

    corp_names: dict[int, str] = {}
    if corp_ids:
        corp_names = {
            row["corporation_id"]: row["name"] or ""
            for row in EveCorporation.objects.filter(
                corporation_id__in=corp_ids
            ).values("corporation_id", "name")
        }

    return [
        {
            "id": fleet.id,
            "type": fleet.type,
            "start_time": fleet.start_time,
            "objective": fleet.objective or "",
            "fleet_commander": _fleet_commander_from_pc(pc, corp_names),
            "in_fleet": fleet.id in in_fleet_ids,
        }
        for fleet, pc in zip(fleets, commanders)
    ]
