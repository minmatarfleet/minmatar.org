"""Names of corporations our own table lacks, asked from EVE.

Read for the pilot in front of the page, so each name is cached on its own:
when EVE doesn't answer, the names already known still show.
"""

from __future__ import annotations

from typing import Iterable

from app.cache import cache_get, cache_set
from eveonline.client import EsiClient

CACHE_SECONDS = 24 * 60 * 60
# One EVE couldn't name isn't asked again on every load.
FAILED_CACHE_SECONDS = 60


def eve_corporation_names(ids: Iterable[int]) -> dict[int, str]:
    """Corporation id -> name; one EVE can't name now is left out."""
    names = {}
    missing = []
    for pk in sorted(ids):
        known = cache_get(_key(pk))
        if known is None:
            missing.append(pk)
        elif known:
            names[pk] = known
    if not missing:
        return names
    response = EsiClient(None).resolve_universe_names(missing)
    rows = response.results() if response.success() else []
    found = {int(row["id"]): row["name"] for row in rows}
    for pk in missing:
        name = found.get(pk, "")
        cache_set(
            _key(pk), name, CACHE_SECONDS if name else FAILED_CACHE_SECONDS
        )
    return names | found


def _key(corporation_id: int) -> str:
    return f"industry:corporation-name:{corporation_id}"
