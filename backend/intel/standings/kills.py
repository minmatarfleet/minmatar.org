"""Reading the kills of the groups we have a standing with.

A group an FC opened without giving it a standing is read too, for a week.
Every group is read once a day, newest killmail first, back to the last
read. zKill answers with whole killmails, so no ESI call is needed for each;
only what the recommendations use is kept (``IntelGroupKillmail``).
"""

from __future__ import annotations

import logging
import time
from collections import Counter
from datetime import datetime, timedelta

from django.db.models import F, Q
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from intel.affiliations.investigate import group_of, is_subject
from intel.capitals.zkill import (
    ZkillRejected,
    ZkillThrottled,
    ZkillUnavailable,
    fetch_page,
)
from intel.models import IntelEntity, IntelGroupKillmail, IntelGroupRead
from intel.standings import evidence
from intel.standings.structures import CUSTOMS_OFFICE, SKYHOOK
from moons.metenox import METENOX_TYPE_ID

logger = logging.getLogger(__name__)

READ_EVERY = timedelta(hours=24)
RETRY_AFTER = timedelta(hours=1)
# No new group is started after this; the next run carries on.
RUN_BUDGET_SECONDS = 240
KEEP_WANTED = timedelta(days=7)
KEEP_SHIPS = timedelta(days=35)
KEEP_STRUCTURES = timedelta(days=180)
# 4,000 killmails a side: weeks for most groups, days for the biggest.
MAX_FEED_PAGES = 20
# A killmail can reach zKill hours after the kill.
LATE_MAILS = timedelta(hours=6)
STRUCTURE_TYPE_IDS = (METENOX_TYPE_ID, CUSTOMS_OFFICE, SKYHOOK)
# zKill's group ids of the structures a group is likely to put back.
REPLACED_GROUP_IDS = (4744, 4736)


def _row(
    entity: IntelEntity, mail: dict, lost: bool
) -> IntelGroupKillmail | None:
    """The killmail as we keep it; None when the group isn't on it."""
    subject = (entity.kind, entity.eve_id)
    victim = mail["victim"]
    attackers = mail.get("attackers") or []
    if lost:
        if not is_subject(victim, subject):
            return None
        ours = [victim]
        last = [a for a in attackers if a.get("final_blow")]
        other = next(filter(None, map(group_of, last + attackers)), None)
        led = False
    else:
        ours = [a for a in attackers if is_subject(a, subject)]
        if not ours:
            return None
        other = group_of(victim)
        groups = Counter(
            subject if is_subject(a, subject) else group_of(a)
            for a in attackers
        )
        groups.pop(None, None)
        led = groups[subject] == max(groups.values())
    return IntelGroupKillmail(
        entity=entity,
        killmail_id=mail["killmail_id"],
        lost=lost,
        killed_at=parse_datetime(mail["killmail_time"]),
        solar_system_id=mail["solar_system_id"],
        location_id=(mail.get("zkb") or {}).get("locationID"),
        victim_type_id=victim.get("ship_type_id") or 0,
        pilots=[
            [p["character_id"], p.get("ship_type_id") or 0]
            for p in ours
            if p.get("character_id")
        ],
        led=led,
        other_kind=other[0] if other else "",
        other_id=other[1] if other else None,
    )


def _save(entity: IntelEntity, mails: list[dict], lost: bool) -> None:
    rows = [_row(entity, mail, lost) for mail in mails]
    IntelGroupKillmail.objects.bulk_create(
        [row for row in rows if row], ignore_conflicts=True
    )


def _read_side(entity: IntelEntity, lost: bool, since: datetime) -> datetime:
    """Every killmail back to ``since``; answers how far it really got."""
    side = "losses" if lost else "kills"
    path = f"{side}/{entity.kind}ID/{entity.eve_id}"
    oldest = timezone.now()
    for page in range(1, MAX_FEED_PAGES + 1):
        mails = fetch_page(f"{path}/page/{page}")
        if mails:
            _save(entity, mails, lost)
            oldest = min(parse_datetime(m["killmail_time"]) for m in mails)
        # A page can be a few short of 200 with more behind it.
        if not mails or oldest <= since:
            return since
    logger.info("%s has more than %d pages of kills", entity, page)
    return oldest


def _prune(entity: IntelEntity) -> None:
    now = timezone.now()
    rows = IntelGroupKillmail.objects.filter(entity=entity)
    rows.filter(killed_at__lt=now - KEEP_STRUCTURES).delete()
    rows.filter(killed_at__lt=now - KEEP_SHIPS).exclude(
        victim_type_id__in=STRUCTURE_TYPE_IDS
    ).delete()


def read_group(entity: IntelEntity, shared: evidence.Shared) -> None:
    """Read what is new, then work out again what they probably own."""
    now = timezone.now()
    read, _ = IntelGroupRead.objects.get_or_create(entity=entity)
    read.tried_at = now
    read.save(update_fields=["tried_at"])
    first = read.read_at is None
    oldest = now - KEEP_SHIPS
    since = oldest if first else max(oldest, read.read_at - LATE_MAILS)
    _read_side(entity, True, since)
    reached = _read_side(entity, False, since)
    if first:
        for group_id in REPLACED_GROUP_IDS:
            path = f"losses/{entity.kind}ID/{entity.eve_id}/groupID/{group_id}"
            _save(entity, fetch_page(f"{path}/page/1"), True)
    if first or reached > since:
        read.covered_from = reached
    _prune(entity)
    evidence.work_out(read, shared)
    read.read_at = now
    # Not wanted_at: an FC may have opened the page during the read.
    read.save(
        update_fields=["read_at", "covered_from", "fights_in", "findings"]
    )


def want(entity: IntelEntity) -> None:
    """An FC opened a group without a standing: read its kills as well."""
    now = timezone.now()
    read, created = IntelGroupRead.objects.get_or_create(
        entity=entity, defaults={"wanted_at": now}
    )
    if not created and (
        read.wanted_at is None or now - read.wanted_at > RETRY_AFTER
    ):
        read.wanted_at = now
        read.save(update_fields=["wanted_at"])


def _forget() -> None:
    """Drop what was read of groups nobody has a use for any more."""
    since = timezone.now() - KEEP_WANTED
    # A group with killmails always has a row here, and this table is small.
    unused = list(
        IntelGroupRead.objects.filter(
            Q(wanted_at__isnull=True) | Q(wanted_at__lt=since),
            entity__standing__isnull=True,
            entity__coalition_membership__isnull=True,
        ).values_list("entity_id", flat=True)
    )
    if unused:
        IntelGroupKillmail.objects.filter(entity_id__in=unused).delete()
        IntelGroupRead.objects.filter(entity_id__in=unused).delete()


def due_groups() -> list[IntelEntity]:
    """Groups whose kills are a day old, longest ago first.

    Those never read come last: a first read can take minutes, and a new
    coalition brings dozens of them.
    """
    now = timezone.now()
    unfinished = Q(group_read__read_at__isnull=True) | Q(
        group_read__read_at__lt=F("group_read__tried_at")
    )
    return list(
        IntelEntity.objects.filter(
            Q(standing__isnull=False)
            | Q(group_read__isnull=False)
            | Q(coalition_membership__isnull=False)
        )
        .exclude(kind=IntelEntity.Kind.COALITION)
        .filter(
            Q(group_read__tried_at__isnull=True)
            | Q(group_read__tried_at__lt=now - READ_EVERY)
            | (unfinished & Q(group_read__tried_at__lt=now - RETRY_AFTER))
        )
        .order_by(F("group_read__tried_at").asc(nulls_last=True), "pk")
    )


def run(budget_seconds: int = RUN_BUDGET_SECONDS) -> dict:
    _forget()
    stats = {"read": 0, "failed": 0}
    shared = evidence.Shared()
    deadline = time.monotonic() + budget_seconds
    for entity in due_groups():
        if time.monotonic() >= deadline:
            break
        try:
            read_group(entity, shared)
        except ZkillRejected as error:
            logger.warning("zKill refused %s", error)
            stats["failed"] += 1
        except (ZkillThrottled, ZkillUnavailable) as error:
            logger.warning("zKill unavailable reading groups: %s", error)
            stats["failed"] += 1
            break
        else:
            stats["read"] += 1
    return stats
