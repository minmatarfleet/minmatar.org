"""What a battle report is built from, checked before anything is queued.

A report takes any mix of:

- fights: systems and a time window each (up to ``MAX_FIGHTS``, each up to
  ``MAX_SYSTEMS`` systems and ``MAX_WINDOW`` long, inside ``MAX_AGE``, and
  ``MAX_SYSTEM_WINDOWS`` systems across all fights);
- a zKillboard related link or a br.evetools report link;
- killmail ids or links, one or more per line (up to ``MAX_KILLMAILS``).

``clean`` returns the stored ``sources`` dict or raises ``SourceError``
with a message for the pilot.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta

from django.utils import timezone
from eveuniverse.models import EveSolarSystem

from campaigns.services.battle_reports import ReportError, check_url

MAX_FIGHTS = 10
MAX_SYSTEMS = 5
# Each system of each fight is one zKill walk in the build.
MAX_SYSTEM_WINDOWS = 10
MAX_WINDOW = timedelta(hours=6)
MAX_AGE = timedelta(days=90)
MAX_KILLMAILS = 2000

# A bare id, or the id in a zKillboard or ESI killmail link.
KILLMAIL_LINK = re.compile(r"(?:/kill/|/killmails/)(\d{6,12})(?:/|$)")
KILLMAIL_ID = re.compile(r"^\d{6,12}$")


class SourceError(ValueError):
    """A source this feature can't use; the message is for the pilot."""


def _aware(moment: datetime) -> datetime:
    if timezone.is_naive(moment):
        return timezone.make_aware(moment, timezone.utc)
    return moment


def clean_fight(fight: dict, *, now: datetime) -> dict:
    systems = list(dict.fromkeys(int(s) for s in fight.get("systems") or []))
    if not systems:
        raise SourceError("Pick at least one system for each fight.")
    if len(systems) > MAX_SYSTEMS:
        raise SourceError(f"A fight can have {MAX_SYSTEMS} systems at most.")
    known = set(
        EveSolarSystem.objects.filter(id__in=systems).values_list(
            "id", flat=True
        )
    )
    if len(known) != len(systems):
        raise SourceError("One of the systems doesn't exist.")
    start, end = _aware(fight["start"]), _aware(fight["end"])
    if end <= start:
        raise SourceError("A fight has to end after it starts.")
    if end - start > MAX_WINDOW:
        raise SourceError("A window can be 6 hours at most.")
    if start < now - MAX_AGE:
        raise SourceError(
            "Battle reports reach back 90 days. For an older fight, "
            "paste its killmail ids."
        )
    if start > now:
        raise SourceError("That fight hasn't started yet.")
    return {
        "systems": systems,
        "start": start.isoformat(),
        "end": min(end, now).isoformat(),
    }


def parse_killmails(text: str) -> list[int]:
    """Killmail ids from pasted lines: bare ids, zKillboard or ESI links.

    Raises ``SourceError`` naming the first line it can't read.
    """
    found: list[int] = []
    for number, line in enumerate((text or "").splitlines(), start=1):
        line = line.strip()
        if not line:
            continue
        ids = [int(m) for m in KILLMAIL_LINK.findall(line)]
        if not ids:
            ids = [
                int(part)
                for part in line.replace(",", " ").split()
                if KILLMAIL_ID.match(part)
            ]
            if not ids or len(ids) != len(line.replace(",", " ").split()):
                raise SourceError(
                    f"Line {number} isn't a killmail id or link."
                )
        found += ids
    return list(dict.fromkeys(found))


def clean(
    *,
    fights: list[dict] | None = None,
    url: str | None = None,
    killmails: str | None = None,
    now: datetime | None = None,
) -> dict:
    now = now or timezone.now()
    fights = fights or []
    if len(fights) > MAX_FIGHTS:
        raise SourceError(f"A report can hold {MAX_FIGHTS} fights at most.")
    sources: dict = {
        "fights": [clean_fight(fight, now=now) for fight in fights]
    }
    if sum(len(f["systems"]) for f in sources["fights"]) > MAX_SYSTEM_WINDOWS:
        raise SourceError(
            f"A report can cover {MAX_SYSTEM_WINDOWS} systems across its "
            "fights at most."
        )
    if url and url.strip():
        try:
            sources["url"] = check_url(url)
        except ReportError as error:
            raise SourceError(str(error)) from error
    ids = parse_killmails(killmails or "")
    if len(ids) > MAX_KILLMAILS:
        raise SourceError(
            f"A report can hold {MAX_KILLMAILS} killmails at most."
        )
    if ids:
        sources["killmail_ids"] = ids
    if not (sources["fights"] or sources.get("url") or ids):
        raise SourceError(
            "Add a fight, a link or some killmails to build a report from."
        )
    return sources
