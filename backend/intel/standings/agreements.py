"""Agreements with other groups, and whether EVE knows about them.

An agreement is an ``IntelRecord`` with one or more groups. ``entity`` is one
of them and ``parties`` the others; find it with ``access.about`` so that it
shows on the page of each. It ends when someone ends it or when its last
day is over, and is kept. What it says is in ``promises``.
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta

from django.utils import timezone

from eveonline.client import EsiClient
from eveonline.constants import MINMATAR_FLEET_ALLIANCE_ID
from eveonline.helpers.characters.tokens import character_ids_with_scopes
from eveonline.models import EveAlliance, EveCharacter
from intel.models import (
    IntelContactList,
    IntelEntity,
    IntelRecord,
    IntelStanding,
)
from intel.standings.access import about
from intel.standings.members import alliances_in, is_coalition, standing_of

logger = logging.getLogger(__name__)

CONTACTS_SCOPE = "esi-alliances.read_contacts.v1"
# Older contacts say nothing about who is blue now.
CONTACTS_AGE = timedelta(hours=6)
# Tokens tried in one run when EVE refuses the first.
MAX_TOKENS = 3


def ended_on(record: IntelRecord, today: date | None = None) -> date | None:
    """The day it ended, in EVE time; None while it holds."""
    today = today or timezone.now().date()
    if record.ended_at:
        return record.ended_at.date()
    if record.until and record.until < today:
        return record.until
    return None


def groups_in(record: IntelRecord) -> list[IntelEntity]:
    others = sorted(record.parties.all(), key=lambda e: e.name.lower())
    return [record.entity, *others]


def blue_warning(
    entity: IntelEntity, agreements: list[IntelRecord]
) -> dict | None:
    """Where our alliance contacts disagree with what we agreed.

    ``agreements`` are those the pilot may see: a warning must not tell
    them about another one. For a coalition it names the alliances that
    differ.
    """
    contacts = IntelContactList.objects.filter(
        alliance_id=MINMATAR_FLEET_ALLIANCE_ID,
        read_at__gte=timezone.now() - CONTACTS_AGE,
    ).first()
    if contacts is None:
        return None
    groups = alliances_in(entity) if is_coalition(entity) else [entity]
    wanted = [r for r in agreements if r.blue]
    ended = [day for r in wanted if (day := ended_on(r))]
    if len(ended) < len(wanted):
        state, day = "not_blue", None
        differ = [g for g in groups if _is_blue(g, contacts) is False]
    elif ended and not _blue_anyway(entity):
        state, day = "still_blue", max(ended)
        # Blue through its alliance isn't left over from this agreement.
        differ = [
            g
            for g in groups
            if contacts.standings.get(f"{g.kind}:{g.eve_id}", 0) > 0
        ]
    else:
        return None
    if not differ:
        return None
    return {
        "state": state,
        "ended_on": day,
        "alliances": [g.name for g in differ] if is_coalition(entity) else [],
    }


def _is_blue(entity: IntelEntity, contacts: IntelContactList) -> bool | None:
    """Blue by its own contact, else by its alliance's; None when we don't
    know which alliance it is in."""
    own = contacts.standings.get(f"{entity.kind}:{entity.eve_id}")
    if own is None and entity.kind == IntelEntity.Kind.CORPORATION:
        if str(entity.eve_id) not in contacts.alliances:
            return None
        alliance_id = contacts.alliances[str(entity.eve_id)]
        own = contacts.standings.get(f"alliance:{alliance_id}")
    return (own or 0) > 0


def _alliances_of(records) -> dict[str, int | None]:
    """The alliance each corporation in ``records`` is in now. One that EVE
    doesn't answer for is left out."""
    found = {}
    corporations = {
        group.eve_id
        for record in records
        if ended_on(record) is None
        for group in groups_in(record)
        if group.kind == IntelEntity.Kind.CORPORATION
    }
    for corporation_id in sorted(corporations):
        response = EsiClient(None).get_corporation(corporation_id)
        if response.success():
            found[str(corporation_id)] = response.results().get("alliance_id")
    return found


def _blue_anyway(entity: IntelEntity) -> bool:
    """A friend, or a group with a blue agreement this pilot can't see."""
    standing = standing_of(entity)
    if standing and standing.standing == IntelStanding.Standing.FRIEND:
        return True
    others = IntelRecord.objects.filter(
        about(entity), kind=IntelRecord.Kind.AGREEMENT, blue=True
    )
    return any(ended_on(r) is None for r in others)


def _contact_readers() -> list[int]:
    """Our pilots whose token reads the alliance's contacts, those of the
    executor corporation first."""
    executor = (
        EveAlliance.objects.filter(alliance_id=MINMATAR_FLEET_ALLIANCE_ID)
        .values_list("executor_corporation_id", flat=True)
        .first()
    )
    ours = dict(
        EveCharacter.objects.filter(
            alliance_id=MINMATAR_FLEET_ALLIANCE_ID,
            esi_suspended=False,
            token__isnull=False,
        ).values_list("character_id", "corporation_id")
    )
    holders = character_ids_with_scopes(ours, [CONTACTS_SCOPE])
    return sorted(holders, key=lambda c: (ours[c] != executor, c))[:MAX_TOKENS]


def read_contacts(now: datetime | None = None) -> str:
    """Store who the alliance has set blue. Asks EVE for nothing while no
    agreement says that anyone should be."""
    wanted = list(
        IntelRecord.objects.filter(kind=IntelRecord.Kind.AGREEMENT, blue=True)
        .select_related("entity")
        .prefetch_related("parties")
    )
    if not wanted:
        return "not needed"
    readers = _contact_readers()
    if not readers:
        return "no token"
    for character_id in readers:
        response = EsiClient(character_id).get_alliance_contacts(
            MINMATAR_FLEET_ALLIANCE_ID
        )
        if response.success():
            IntelContactList.objects.update_or_create(
                alliance_id=MINMATAR_FLEET_ALLIANCE_ID,
                defaults={
                    "read_at": now or timezone.now(),
                    "alliances": _alliances_of(wanted),
                    "standings": {
                        f"{row['contact_type']}:{row['contact_id']}": row[
                            "standing"
                        ]
                        for row in response.results() or []
                        if row["contact_type"] in ("alliance", "corporation")
                    },
                },
            )
            return "read"
        if response.response_code not in (401, 403) and (
            response.response_code < 900
        ):
            break
    logger.warning("Alliance contacts: EVE didn't answer")
    return "failed"
