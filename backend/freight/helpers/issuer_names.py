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

from eveonline.client import EsiClient
from eveonline.helpers.universe_names import resolve_names
from eveonline.models import EveCharacter
from freight.models import FreightContract

logger = logging.getLogger(__name__)

# 404s spent per run while isolating unknown ids (see resolve_names): every
# run stores at least one, and the rest wait for the next sync.
MAX_NOT_FOUND_PER_RUN = 25


def _local_names(issuer_ids: set[int]) -> dict[int, str]:
    return dict(
        EveCharacter.objects.filter(character_id__in=issuer_ids)
        .exclude(character_name="")
        .values_list("character_id", "character_name")
    )


def _character_name(row: dict | None) -> str:
    if row and row.get("category") == "character" and row.get("name"):
        return str(row["name"])
    return ""


def _esi_names(issuer_ids: list[int]) -> dict[int, str]:
    """Names ESI knows, and "" for ids it has no character name for.

    ``resolve_names`` stops at the first failure other than a 404, when the
    error budget runs low, or after MAX_NOT_FOUND_PER_RUN 404s; the next
    sync goes on. It splits a 404 batch until the unknown id is alone, so
    one bad id never blanks the others and is not asked about again.
    """
    answered = resolve_names(
        issuer_ids, EsiClient(None), max_not_found=MAX_NOT_FOUND_PER_RUN
    )
    return {
        issuer_id: _character_name(row) for issuer_id, row in answered.items()
    }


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
