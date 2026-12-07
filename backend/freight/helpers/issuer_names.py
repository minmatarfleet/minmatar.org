"""Store the EVE character name of each freight contract's issuer (#3511).

A courier contract's issuer may have no character on the site; the list
then had only the ESI id. Names come from our own character table first,
then ESI ``POST /universe/names/`` (public, up to 1,000 ids a call), as the
buyback ledger resolves counterparties (``buyback/helpers/counterparty.py``).

It runs from the freight contract sync, never from a page request. Every
freight contract still without a name is picked up, so the first run also
fills the contracts synced before this existed.
"""

from __future__ import annotations

import logging

from eveonline import esi_budget as esi_gate
from eveonline.client import EsiClient
from eveonline.models import EveCharacter
from freight.models import FreightContract

logger = logging.getLogger(__name__)

# POST /universe/names/ takes at most 1000 ids.
UNIVERSE_NAMES_CHUNK = 1000
# "Ensure all IDs are valid before resolving": one unknown id fails the
# whole call with a 404.
NOT_FOUND = 404
# 404s spent per run while isolating unknown ids. Splitting goes depth
# first, so isolating one id in a full batch takes at most 11 (1000 -> 1),
# and every run stores at least one; the rest wait for the next sync. A
# backlog of deleted ids never spends a large share of the 100-a-minute
# error limit at once.
MAX_NOT_FOUND_PER_RUN = 25


def _esi_available() -> bool:
    """False while ESI is error-limiting us, or close to it."""
    return (
        esi_gate.pause_remaining() == 0
        and esi_gate.error_budget() > esi_gate.ERROR_BUDGET_FLOOR
    )


def _local_names(issuer_ids: set[int]) -> dict[int, str]:
    return dict(
        EveCharacter.objects.filter(character_id__in=issuer_ids)
        .exclude(character_name="")
        .values_list("character_id", "character_name")
    )


def _esi_names(issuer_ids: list[int]) -> dict[int, str]:
    """Names ESI knows, and "" for ids it has no character name for.

    Stops at the first failure other than a 404, when the error budget runs
    low, or after MAX_NOT_FOUND_PER_RUN 404s; the next sync goes on. A 404
    batch is split in half until the unknown id is alone, so one bad id
    never blanks the others and is not asked about again.
    """
    client = EsiClient(None)
    found: dict[int, str] = {}
    not_found = 0
    pending = [
        issuer_ids[start : start + UNIVERSE_NAMES_CHUNK]
        for start in range(0, len(issuer_ids), UNIVERSE_NAMES_CHUNK)
    ]
    while pending and not_found < MAX_NOT_FOUND_PER_RUN and _esi_available():
        chunk = pending.pop()
        response = client.resolve_universe_names(chunk)
        if response.success():
            for row in response.results() or []:
                if row.get("category") == "character" and row.get("name"):
                    found[int(row["id"])] = str(row["name"])
            for issuer_id in chunk:
                found.setdefault(issuer_id, "")
            continue
        if response.response_code != NOT_FOUND:
            logger.info(
                "Freight issuer names stopped: %s", response.error_text()
            )
            break
        not_found += 1
        if len(chunk) == 1:
            found[chunk[0]] = ""
            continue
        middle = len(chunk) // 2
        pending.extend([chunk[:middle], chunk[middle:]])
    return found


def fill_issuer_names() -> int:
    """Name the issuers of freight contracts that have no name yet.

    Returns how many contracts were updated.
    """
    issuer_ids = set(
        FreightContract.objects.filter(issuer_name__isnull=True)
        .exclude(issuer_id=0)
        .values_list("issuer_id", flat=True)
        .distinct()
    )
    if not issuer_ids:
        return 0
    names = _local_names(issuer_ids)
    missing = sorted(issuer_ids - names.keys())
    if missing:
        names.update(_esi_names(missing))
    updated = 0
    for issuer_id, name in names.items():
        updated += FreightContract.objects.filter(
            issuer_id=issuer_id, issuer_name__isnull=True
        ).update(issuer_name=name)
    if updated:
        logger.info("Named the issuers of %s freight contract(s)", updated)
    return updated
