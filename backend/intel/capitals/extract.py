"""Capital pilots read out of zKill's full killmails."""

from __future__ import annotations

import logging
from collections import Counter, defaultdict

from django.db import transaction
from django.utils.dateparse import parse_datetime
from eveuniverse.models import EveType

from eveonline.client import live_esi_allowed
from intel.capitals.constants import CAPITAL_GROUP_IDS
from intel.models import CapitalPilot, CapitalSighting

logger = logging.getLogger(__name__)


def capital_groups(type_ids: set[int]) -> dict[int, int]:
    """type id -> capital group id, for the ids that are capitals."""
    known = dict(
        EveType.objects.filter(id__in=type_ids).values_list(
            "id", "eve_group_id"
        )
    )
    if live_esi_allowed():
        for type_id in type_ids - known.keys():
            try:
                # A savepoint: record_mails' transaction survives a failure.
                with transaction.atomic():
                    ship, _ = EveType.objects.get_or_create_esi(id=type_id)
            except Exception:  # one unreadable type must not end the run
                logger.warning(
                    "ESI could not give type %s", type_id, exc_info=True
                )
                continue
            known[type_id] = ship.eve_group_id
    return {k: v for k, v in known.items() if v in CAPITAL_GROUP_IDS}


def time_zone(hour: int) -> str:
    if 15 <= hour <= 22:
        return "EU"
    if 7 <= hour <= 14:
        return "AU"
    return "US"


def summarize(pilot_ids: set[int]) -> None:
    """Write each pilot's hulls, last capital kill and usual time zone."""
    hulls, zones, last = defaultdict(set), defaultdict(Counter), {}
    for pilot_id, group_id, killed_at in CapitalSighting.objects.filter(
        pilot_id__in=pilot_ids
    ).values_list("pilot_id", "group_id", "killed_at"):
        hulls[pilot_id].add(group_id)
        zones[pilot_id][time_zone(killed_at.hour)] += 1
        last[pilot_id] = max(killed_at, last.get(pilot_id, killed_at))
    pilots = list(CapitalPilot.objects.filter(pk__in=hulls))
    for pilot in pilots:
        pilot.hull_groups = sorted(hulls[pilot.pk])
        pilot.last_capital_at = last[pilot.pk]
        pilot.time_zone = zones[pilot.pk].most_common(1)[0][0]
    CapitalPilot.objects.bulk_update(
        pilots, ["hull_groups", "last_capital_at", "time_zone"]
    )


@transaction.atomic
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
    changed = set()
    for mail, entry, is_loss in found:
        group_id = groups.get(entry["ship_type_id"])
        if group_id is None:
            continue
        pilot, _ = CapitalPilot.objects.get_or_create(
            character_id=entry["character_id"],
            defaults={
                "alliance_id": entry.get("alliance_id"),
                "corporation_id": entry.get("corporation_id"),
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
        if created:
            changed.add(pilot.pk)
    summarize(changed)
    return added
