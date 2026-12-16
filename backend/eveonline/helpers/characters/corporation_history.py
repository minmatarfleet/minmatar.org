"""Sync ESI character corporation history with join-time alliance/faction enrichment.

The history holds corporation ids only. ``store_corporation_names`` keeps a
name for each corporation the site has none for (any corporation outside our
alliances, NPC corporations included) as an untracked ``EveCorporation``
(``tracked=False``): a row read by ``corporation_id`` for its name, which is
never synced, listed or given a page. The applicant page reads it
(``applications/applicants.py``). The names are fetched here, each time a
character's history is synced, and by the operator-run backfill
(``backfill_corporation_history_names``), never by a page request.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Iterable, Optional

from django.db import transaction
from django.utils import timezone

from eveonline.client import esi_public, live_esi_allowed
from eveonline.helpers.esi import parse_esi_date, raise_if_esi_error_limited
from eveonline.helpers.universe_names import resolve_names
from eveonline.models import (
    EveCharacter,
    EveCharacterCorporationHistory,
    EveCorporation,
    EveCorporationAllianceHistory,
    EveCorporationAllianceHistorySync,
)

logger = logging.getLogger(__name__)

CORPORATION_HISTORY_TTL = timedelta(hours=24)
ALLIANCE_HISTORY_TTL = timedelta(hours=1)
# 404s spent per sync while isolating ids ESI doesn't know: enough to isolate
# one id in a full batch of 1,000 (11), so every sync makes progress. A sync
# makes at most 23 names calls (see resolve_names), normally one or none.
CORPORATION_NAMES_MAX_NOT_FOUND = 12
# EveCorporation.corporation_id is a signed 32-bit IntegerField; history ids
# are BigIntegerField. An id outside it can't be stored, so it isn't asked.
CORPORATION_ID_MAX = 2_147_483_647
_NAME_MAX_LENGTH = EveCorporation._meta.get_field("name").max_length


def _militia_corporation_ids() -> set[int]:
    """The militia corporations, named by MILITIA_DEFAULT_NAMES."""
    # industry imports eveonline's models: import it when called.
    # pylint: disable-next=import-outside-toplevel
    from industry.helpers.loyalty_store import MILITIA_DEFAULT_NAMES

    return set(MILITIA_DEFAULT_NAMES)


def _corporation_name(row: Optional[dict]) -> str:
    """ESI's name for a corporation, or "" when ESI gave none, or the id is
    not a corporation (a character or an alliance under the same id)."""
    if row and row.get("category") == "corporation":
        return str(row.get("name") or "").strip()[:_NAME_MAX_LENGTH]
    return ""


def corporation_ids_without_a_name(corporation_ids: Iterable) -> list[int]:
    """The ids, sorted, that could be stored as an ``EveCorporation`` and
    have no name there: not zero, negative or past 32 bits, not a militia
    corporation, and no ``EveCorporation`` with a name."""
    wanted = {
        corporation_id
        for corporation_id in (int(i) for i in corporation_ids if i)
        if 1 <= corporation_id <= CORPORATION_ID_MAX
    }
    wanted -= _militia_corporation_ids()
    if wanted:
        wanted -= set(
            EveCorporation.objects.filter(corporation_id__in=wanted)
            .exclude(name="")
            .values_list("corporation_id", flat=True)
        )
    return sorted(wanted)


def _save_corporation_names(names: dict[int, str]) -> None:
    """A new untracked row for each id without one; a name for each row of
    ours that has none. Nothing else on an existing row changes."""
    existing = set(
        EveCorporation.objects.filter(corporation_id__in=names).values_list(
            "corporation_id", flat=True
        )
    )
    for corporation_id in sorted(existing):
        # name="" again: another worker may have named it meanwhile.
        EveCorporation.objects.filter(
            corporation_id=corporation_id, name=""
        ).update(name=names[corporation_id])
    # ignore_conflicts covers another worker storing the same id first.
    EveCorporation.objects.bulk_create(
        [
            EveCorporation(
                corporation_id=corporation_id,
                name=name,
                tracked=False,
                recruitment_active=False,
            )
            for corporation_id, name in sorted(names.items())
            if corporation_id not in existing
        ],
        batch_size=500,
        ignore_conflicts=True,
    )


def store_corporation_names(corporation_ids: Iterable[int]) -> int:
    """Store ESI's name for each corporation the site has no name for.

    A corporation with no row is stored untracked (``tracked=False``,
    ``recruitment_active=False``); one of ours with a blank name gets the
    name only, and stays as tracked as it was. See
    ``corporation_ids_without_a_name`` for the ids that are skipped.

    Nothing is stored for an id ESI has no corporation name for: a 404
    (``resolve_names`` spends at most ``CORPORATION_NAMES_MAX_NOT_FOUND`` of
    them a call), an answer without a name, or an id that is a character or
    an alliance. Such an id, and any ESI didn't answer for (a timeout, a
    5xx, the error limit), is asked about again only when a history holding
    it is synced again. Returns how many ids ESI named.
    """
    return store_corporation_names_answered(corporation_ids)[0]


def store_corporation_names_answered(
    corporation_ids: Iterable[int],
) -> tuple[int, Optional[int]]:
    """store_corporation_names, also returning the highest id ESI answered
    for (named or not), or None when it answered none. ``resolve_names``
    asks in id order and stops at its 404 cap or a failure, so every id
    above that one is still unasked: the backfill's cursor."""
    wanted = corporation_ids_without_a_name(corporation_ids)
    if not wanted or not live_esi_allowed():
        return 0, None
    answered = resolve_names(
        wanted, esi_public(), max_not_found=CORPORATION_NAMES_MAX_NOT_FOUND
    )
    asked = set(wanted)
    answered_ids = [i for i in answered if i in asked]
    highest = max(answered_ids) if answered_ids else None
    names = {
        corporation_id: name
        for corporation_id, name in (
            (corporation_id, _corporation_name(row))
            for corporation_id, row in answered.items()
        )
        # Only the ids asked about, whatever else an answer holds.
        if name and corporation_id in asked
    }
    if not names:
        return 0, highest
    # A savepoint, so a database error caught by
    # store_corporation_names_quietly never leaves a surrounding
    # transaction unusable, and nothing half-stored is kept.
    with transaction.atomic():
        _save_corporation_names(names)
    return len(names), highest


def store_corporation_names_quietly(corporation_ids: Iterable[int]) -> int:
    """store_corporation_names for a caller that must not fail on it: the
    names are an extra, and whatever went wrong (ESI or the database) is
    tried again on the next sync."""
    try:
        return store_corporation_names(corporation_ids)
    except Exception:  # pylint: disable=broad-exception-caught
        logger.warning("Storing corporation names failed", exc_info=True)
        return 0


def _history_ids_without_a_name(after: int = 0):
    """Distinct corporation ids above ``after`` that some stored history
    holds (a row not marked deleted) and that have no name, in order."""
    return (
        EveCharacterCorporationHistory.objects.filter(
            is_deleted=False,
            corporation_id__gt=max(after, 0),
            corporation_id__lte=CORPORATION_ID_MAX,
        )
        .exclude(
            corporation_id__in=EveCorporation.objects.exclude(name="").values(
                "corporation_id"
            )
        )
        .exclude(corporation_id__in=_militia_corporation_ids())
        .order_by("corporation_id")
        .values_list("corporation_id", flat=True)
        .distinct()
    )


def corporation_history_ids_without_a_name(
    *, after: int = 0, limit: int = 1000
) -> list[int]:
    """Up to ``limit`` of those ids: the backfill's next batch."""
    return list(_history_ids_without_a_name(after)[:limit])


def count_corporation_history_ids_without_a_name() -> int:
    """How many there are, for the backfill's --dry-run."""
    return _history_ids_without_a_name().count()


def character_corporation_history_is_stale(
    character: EveCharacter,
    *,
    force: bool = False,
    include_never_synced: bool = True,
) -> bool:
    """True when we should hit ESI for this character's corporation history."""
    if force:
        return True
    if character.corporation_history_synced_at is None:
        return include_never_synced
    if (
        timezone.now() - character.corporation_history_synced_at
        >= CORPORATION_HISTORY_TTL
    ):
        return True
    latest = (
        character.corporation_history.order_by("-start_date", "-record_id")
        .only("corporation_id")
        .first()
    )
    if (
        latest
        and character.corporation_id
        and latest.corporation_id != character.corporation_id
    ):
        return True
    return False


def alliance_id_at(
    rows: list[EveCorporationAllianceHistory], join_date: datetime
) -> Optional[int]:
    """Alliance the corp was in at join_date. rows should be newest-first."""
    for row in rows:
        if row.start_date <= join_date:
            return row.alliance_id
    return None


def _alliance_history_qs(corporation_id: int):
    return EveCorporationAllianceHistory.objects.filter(
        corporation_id=corporation_id
    ).order_by("-start_date", "-record_id")


def ensure_corporation_alliance_history(
    corporation_id: int, *, force: bool = False
) -> list[EveCorporationAllianceHistory]:
    """Return cached alliance-history rows, refreshing from ESI when stale."""
    sync = EveCorporationAllianceHistorySync.objects.filter(
        corporation_id=corporation_id
    ).first()
    if (
        sync
        and not force
        and timezone.now() - sync.synced_at < ALLIANCE_HISTORY_TTL
    ):
        return list(_alliance_history_qs(corporation_id))

    response = esi_public().get_corporation_alliance_history(corporation_id)
    if not response.success():
        raise_if_esi_error_limited(response)
        logger.warning(
            "ESI error %s fetching alliance history for corp %s",
            response.response_code,
            corporation_id,
        )
        return list(_alliance_history_qs(corporation_id))

    seen_record_ids: set[int] = set()
    for item in response.results() or []:
        record_id = item.get("record_id")
        start_date = parse_esi_date(item.get("start_date"))
        if record_id is None or start_date is None:
            continue
        seen_record_ids.add(record_id)
        EveCorporationAllianceHistory.objects.update_or_create(
            corporation_id=corporation_id,
            record_id=record_id,
            defaults={
                "alliance_id": item.get("alliance_id"),
                "start_date": start_date,
                "is_deleted": bool(item.get("is_deleted", False)),
            },
        )
    qs = EveCorporationAllianceHistory.objects.filter(
        corporation_id=corporation_id
    )
    if seen_record_ids:
        qs.exclude(record_id__in=seen_record_ids).delete()
    else:
        qs.delete()

    EveCorporationAllianceHistorySync.objects.update_or_create(
        corporation_id=corporation_id,
        defaults={"synced_at": timezone.now()},
    )
    return list(_alliance_history_qs(corporation_id))


def _faction_for_join(
    character: EveCharacter,
    *,
    corporation_id: int,
    resolved_alliance_id: Optional[int],
    is_current_membership: bool,
    existing_faction_id: Optional[int],
) -> Optional[int]:
    """Best-effort faction at join; never overwrites a stored non-null."""
    if existing_faction_id is not None:
        return existing_faction_id
    if is_current_membership and character.faction_id:
        return character.faction_id

    local_corp = (
        EveCorporation.objects.filter(corporation_id=corporation_id)
        .select_related("alliance", "faction")
        .first()
    )
    if not local_corp or not local_corp.faction_id:
        return None
    local_alliance_id = (
        local_corp.alliance.alliance_id if local_corp.alliance else None
    )
    if resolved_alliance_id == local_alliance_id:
        return local_corp.faction_id
    return None


def sync_character_corporation_history(
    character: EveCharacter,
    *,
    force: bool = False,
    include_never_synced: bool = True,
) -> bool:
    """
    Fetch and upsert corporation history when TTL / policy says so.

    Returns True when a sync ran. Raises ESIErrorLimitException for bulk abort.
    Other ESI failures log and return False (does not mark character deleted).
    """
    if character.esi_deleted:
        return False
    if not live_esi_allowed():
        logger.info(
            "Skipping corporation history ESI for %s during tests",
            character.character_id,
        )
        return False
    if not character_corporation_history_is_stale(
        character,
        force=force,
        include_never_synced=include_never_synced,
    ):
        return False

    response = esi_public().get_character_corporation_history(
        character.character_id
    )
    if not response.success():
        raise_if_esi_error_limited(response)
        logger.warning(
            "ESI error %s fetching corporation history for character %s",
            response.response_code,
            character.character_id,
        )
        return False

    parsed: list[dict] = []
    for item in response.results() or []:
        record_id = item.get("record_id")
        corporation_id = item.get("corporation_id")
        start_date = parse_esi_date(item.get("start_date"))
        if record_id is None or corporation_id is None or start_date is None:
            continue
        parsed.append(
            {
                "record_id": record_id,
                "corporation_id": corporation_id,
                "start_date": start_date,
                "is_deleted": bool(item.get("is_deleted", False)),
            }
        )
    parsed.sort(key=lambda r: (r["start_date"], r["record_id"]), reverse=True)

    alliance_cache: dict[int, list[EveCorporationAllianceHistory]] = {}
    seen_record_ids: set[int] = set()
    existing_by_record = {
        row.record_id: row
        for row in EveCharacterCorporationHistory.objects.filter(
            character=character
        )
    }

    for index, row in enumerate(parsed):
        record_id = row["record_id"]
        corporation_id = row["corporation_id"]
        start_date = row["start_date"]
        seen_record_ids.add(record_id)

        if corporation_id not in alliance_cache:
            alliance_cache[corporation_id] = (
                ensure_corporation_alliance_history(corporation_id)
            )
        resolved_alliance_id = alliance_id_at(
            alliance_cache[corporation_id], start_date
        )
        existing = existing_by_record.get(record_id)
        EveCharacterCorporationHistory.objects.update_or_create(
            character=character,
            record_id=record_id,
            defaults={
                "corporation_id": corporation_id,
                "start_date": start_date,
                "is_deleted": row["is_deleted"],
                "alliance_id": resolved_alliance_id,
                "faction_id": _faction_for_join(
                    character,
                    corporation_id=corporation_id,
                    resolved_alliance_id=resolved_alliance_id,
                    is_current_membership=index == 0,
                    existing_faction_id=(
                        existing.faction_id if existing else None
                    ),
                ),
            },
        )

    EveCharacterCorporationHistory.objects.filter(character=character).exclude(
        record_id__in=seen_record_ids
    ).delete()

    character.corporation_history_synced_at = timezone.now()
    character.save(update_fields=["corporation_history_synced_at"])
    logger.info(
        "Synced corporation history for %s (%d row(s))",
        character.summary(),
        len(seen_record_ids),
    )
    # After the history is saved: a failed name lookup never fails the sync.
    # A corporation whose every row is marked deleted is not asked about.
    store_corporation_names_quietly(
        {row["corporation_id"] for row in parsed if not row["is_deleted"]}
    )
    return True
