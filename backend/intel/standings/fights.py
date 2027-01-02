"""Where a coalition fights: the kills of its alliances, each counted once."""

from __future__ import annotations

import hashlib
from datetime import timedelta

from django.db.models import Count
from django.utils import timezone

from app.cache import CachedRollup
from intel.models import IntelEntity, IntelGroupKillmail, IntelGroupRead
from intel.standings.evidence import FIGHTS_DAYS, FIGHTS_SHOWN
from intel.standings.records import system_name

# Read from up to a month of kills of every alliance, which are themselves
# read once a day.
TOGETHER = CachedRollup(
    key="intel:coalition_fights:v1:{digest}",
    ttl=60 * 60,
    lock_key="intel:coalition_fights:computing:{digest}",
    lock_ttl=60,
)


def _count(ids: list[int], since) -> list[dict]:
    rows = (
        IntelGroupKillmail.objects.filter(
            entity_id__in=ids, lost=False, killed_at__gte=since
        )
        .values("solar_system_id")
        .annotate(kills=Count("killmail_id", distinct=True))
        .order_by("-kills", "solar_system_id")[: FIGHTS_SHOWN * 2]
    )
    found = [
        {
            "system_id": row["solar_system_id"],
            "name": system_name(row["solar_system_id"]),
            "kills": row["kills"],
        }
        for row in rows
    ]
    return [row for row in found if row["name"]][:FIGHTS_SHOWN]


def fights_together(alliances: list[IntelEntity]) -> dict | None:
    """Over the days that every alliance read so far was read for. One that
    just joined counts once its kills are in."""
    now = timezone.now()
    reads = list(
        IntelGroupRead.objects.filter(
            entity__in=alliances,
            read_at__isnull=False,
            covered_from__isnull=False,
        ).values_list("entity_id", "covered_from")
    )
    if not reads:
        return None
    since = max(
        now - timedelta(days=FIGHTS_DAYS), *(covered for _, covered in reads)
    )
    ids = sorted(entity_id for entity_id, _ in reads)
    digest = hashlib.sha256(repr(ids).encode()).hexdigest()[:24]
    found = TOGETHER.get_or_compute(
        lambda: {
            "days": max(1, (now - since).days),
            "systems": _count(ids, since),
        },
        digest=digest,
    )
    return found if found["systems"] else None
