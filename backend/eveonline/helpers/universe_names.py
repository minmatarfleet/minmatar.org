"""Names for EVE ids from ESI ``POST /universe/names/``, safe against its
whole-batch 404.

ESI answers 404 for a whole call when one id in it is unknown ("Ensure all
IDs are valid before resolving"). ``resolve_names`` splits such a batch in
half until the unknown id is alone, so one bad id never blanks the others,
and reports it so the caller can stop asking about it
(docs/architecture/external-limits.md).

Call it from a task or a sync, never from a page request.
"""

from __future__ import annotations

import logging
from typing import Iterable, Optional

from eveonline import esi_budget as esi_gate

logger = logging.getLogger(__name__)

# POST /universe/names/ takes at most 1000 ids.
UNIVERSE_NAMES_CHUNK = 1000
NOT_FOUND = 404
# 404s spent per call while isolating unknown ids. Splitting goes depth
# first, so isolating one id in a full batch takes at most 11 (1000 -> 1),
# and every call isolates at least one; the rest wait for the caller's next
# run. A backlog of deleted ids never spends a large share of the
# 100-a-minute error limit at once.
MAX_NOT_FOUND = 25


def esi_available() -> bool:
    """False while ESI is error-limiting us, or close to it."""
    return (
        esi_gate.pause_remaining() == 0
        and esi_gate.error_budget() > esi_gate.ERROR_BUDGET_FLOOR
    )


def resolve_names(
    ids: Iterable[int], client, *, max_not_found: int = MAX_NOT_FOUND
) -> dict[int, Optional[dict]]:
    """Each id ESI answered for: its row (``id``, ``name``, ``category``),
    or None when ESI has no name for it.

    ``ids`` are read as ints, without repeats and without zero or negative
    ids (never valid, and one would 404 its whole batch). They are asked
    about in the order given, a split batch's first half first.

    Ids left out were not answered; ask again on the next run. It stops at
    the first failure other than a 404, at a 200 without rows, when the
    error budget runs low, or after ``max_not_found`` 404s. A batch of up
    to 1,000 ids takes one call when ESI knows them all, and at most
    ``2 * max_not_found - 1`` calls when it doesn't: each 404 but the last
    adds two half batches. ``client`` is an ``EsiClient``; the caller passes
    it so its tests can fake ESI where they already do.
    """
    wanted = list(
        dict.fromkeys(
            entity_id for entity_id in map(int, ids) if entity_id > 0
        )
    )
    answered: dict[int, Optional[dict]] = {}
    not_found = 0
    # A stack: the last batch is asked next, so the batches go on reversed.
    pending = [
        wanted[start : start + UNIVERSE_NAMES_CHUNK]
        for start in range(0, len(wanted), UNIVERSE_NAMES_CHUNK)
    ][::-1]
    while pending and not_found < max_not_found and esi_available():
        chunk = pending.pop()
        response = client.resolve_universe_names(chunk)
        if response.success():
            rows = response.results()
            # ESI names every id of a 200. Without rows nothing was
            # answered: stop, so no id is taken for unknown by mistake.
            if not isinstance(rows, list) or not rows:
                logger.info("universe/names answered without rows")
                break
            for row in rows:
                answered[int(row["id"])] = row
            for entity_id in chunk:
                answered.setdefault(entity_id, None)
            continue
        if response.response_code != NOT_FOUND:
            logger.info("universe/names stopped: %s", response.error_text())
            break
        not_found += 1
        if len(chunk) == 1:
            answered[chunk[0]] = None
            continue
        middle = len(chunk) // 2
        pending.extend([chunk[middle:], chunk[:middle]])
    return answered
