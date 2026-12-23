"""Who in the alliance flies a hull: kills and losses in it over 90 days
(GET /api/fittings/{id}/pilots).

One pass counts every hull, under half a second on production, and is kept
for six hours. Killmails are matched by id because the rows are large
(eveonline/helpers/corporations/kills.py)."""

from __future__ import annotations

from collections import defaultdict
from datetime import timedelta

from django.db.models import Count
from django.utils import timezone

from app.cache import CachedRollup
from eveonline.constants import MINMATAR_FLEET_ALLIANCE_ID
from eveonline.models import (
    EveCharacter,
    EveCharacterKillmail,
    EveCharacterKillmailAttacker,
)

WINDOW_DAYS = 90
TOP = 5

PILOTS = CachedRollup(
    key="fittings:hull_pilots:v1",
    ttl=6 * 60 * 60,
    lock_key="fittings:hull_pilots:computing",
    lock_ttl=60,
)


def _count() -> dict[int, list[tuple[int, int, int]]]:
    """{hull: [(character id, kills, losses)]}, the most kills first."""
    since = timezone.now() - timedelta(days=WINDOW_DAYS)
    recent = EveCharacterKillmail.objects.filter(killmail_time__gte=since)
    members = set(
        EveCharacter.objects.filter(
            alliance_id=MINMATAR_FLEET_ALLIANCE_ID
        ).values_list("character_id", flat=True)
    )
    tally: dict[int, dict[int, list[int]]] = defaultdict(
        lambda: defaultdict(lambda: [0, 0])
    )
    kills = (
        EveCharacterKillmailAttacker.objects.filter(
            killmail_id__in=recent.values("pk"),
            alliance_id=MINMATAR_FLEET_ALLIANCE_ID,
        )
        .values_list("ship_type_id", "character_id")
        .annotate(count=Count("pk"))
        .order_by()
    )
    losses = (
        recent.filter(victim_alliance_id=MINMATAR_FLEET_ALLIANCE_ID)
        .values_list("ship_type_id", "victim_character_id")
        .annotate(count=Count("pk"))
        .order_by()
    )
    for column, rows in enumerate((kills, losses)):
        for hull, character_id, count in rows:
            if hull and character_id in members:
                tally[hull][character_id][column] += count
    return {
        hull: sorted(
            ((cid, *counts) for cid, counts in pilots.items()),
            key=lambda row: (-row[1], row[2], row[0]),
        )[:TOP]
        for hull, pilots in tally.items()
    }


def hull_pilots(ship_id: int) -> list[dict]:
    rows = PILOTS.get_or_compute(_count).get(ship_id, [])
    names = dict(
        EveCharacter.objects.filter(
            character_id__in=[row[0] for row in rows]
        ).values_list("character_id", "character_name")
    )
    return [
        {
            "character_id": character_id,
            "name": names[character_id],
            "kills": kills,
            "losses": losses,
        }
        for character_id, kills, losses in rows
        if names.get(character_id)
    ]
