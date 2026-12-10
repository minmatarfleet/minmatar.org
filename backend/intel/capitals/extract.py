"""Capital pilots read out of zKill's full killmails."""

from __future__ import annotations

from django.utils.dateparse import parse_datetime
from eveuniverse.models import EveType

from eveonline.client import live_esi_allowed
from intel.capitals.constants import CAPITAL_GROUP_IDS
from intel.models import CapitalPilot, CapitalSighting


def capital_groups(type_ids: set[int]) -> dict[int, int]:
    """type id -> capital group id, for the ids that are capitals."""
    known = dict(
        EveType.objects.filter(id__in=type_ids).values_list(
            "id", "eve_group_id"
        )
    )
    if live_esi_allowed():
        for type_id in type_ids - known.keys():
            ship, _ = EveType.objects.get_or_create_esi(id=type_id)
            known[type_id] = ship.eve_group_id
    return {k: v for k, v in known.items() if v in CAPITAL_GROUP_IDS}


def record_mails(
    mails: list[dict],
    *,
    alliance_id: int | None = None,
    character_id: int | None = None,
) -> int:
    """Store the matching pilots who flew a capital; returns new sightings."""
    found = []
    for mail in mails:
        entries = [(a, False) for a in mail.get("attackers") or []]
        entries.append((mail.get("victim") or {}, True))
        for entry, is_loss in entries:
            if not entry.get("character_id") or not entry.get("ship_type_id"):
                continue
            if alliance_id and entry.get("alliance_id") != alliance_id:
                continue
            if character_id and entry["character_id"] != character_id:
                continue
            found.append((mail, entry, is_loss))
    groups = capital_groups({entry["ship_type_id"] for _, entry, _ in found})

    added = 0
    for mail, entry, is_loss in found:
        group_id = groups.get(entry["ship_type_id"])
        if group_id is None:
            continue
        pilot, _ = CapitalPilot.objects.get_or_create(
            character_id=entry["character_id"],
            defaults={
                "alliance_id": entry.get("alliance_id"),
                "corporation_id": entry.get("corporation_id"),
                "first_alliance_id": entry.get("alliance_id"),
            },
        )
        _, created = CapitalSighting.objects.get_or_create(
            pilot=pilot,
            killmail_id=mail["killmail_id"],
            defaults={
                "ship_type_id": entry["ship_type_id"],
                "group_id": group_id,
                "killed_at": parse_datetime(mail["killmail_time"]),
                "is_loss": is_loss,
                "alliance_id": entry.get("alliance_id"),
            },
        )
        added += created
    return added
