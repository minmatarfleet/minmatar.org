"""LP on a pilot's own characters, read from EVE when they ask to sell.

Read for the pilot in front of the page, so kept in the cache for a few
minutes rather than synced for everyone. A character whose LP can't be read is
still listed: the pilot types the amount.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass

from app.cache import cache_get, cache_set
from eveonline.client import (
    CHAR_ESI_SUSPENDED,
    NO_VALID_ACCESS_TOKEN,
    NO_VALID_ESI_TOKEN,
    EsiClient,
    live_esi_allowed,
)
from eveonline.esi_budget import pause_remaining
from eveonline.helpers.characters import user_primary_character
from eveonline.helpers.characters.identity import owned_by_q
from eveonline.models import EveCharacter

logger = logging.getLogger(__name__)

CACHE_SECONDS = 10 * 60
# A character that couldn't be read isn't asked again on every load.
FAILED_CACHE_SECONDS = 60
# No new call after this long: the pilot can type the amount.
DEADLINE_SECONDS = 8
# One ESI call each while the pilot waits; the rest say nothing this time.
MAX_READS = 12
NEEDS_ACCESS = (CHAR_ESI_SUSPENDED, NO_VALID_ACCESS_TOKEN, NO_VALID_ESI_TOKEN)


@dataclass(frozen=True)
class CharacterLp:
    character_id: int
    character_name: str
    lp: int | None
    needs_access: bool


def _cache_key(character_id: int) -> str:
    return f"industry:character-lp:{character_id}"


def _read(character_id: int) -> tuple[dict, bool]:
    """What the cache keeps, and whether to ask EVE for another character.
    ``lp`` (by corporation) is None when it isn't known."""
    response = EsiClient(character_id).get_character_loyalty_points()
    if response.success():
        balances = {
            int(row["corporation_id"]): int(row["loyalty_points"])
            for row in response.results()
        }
        return {"lp": balances, "needs_access": False}, True
    answer = {
        "lp": None,
        "needs_access": response.response_code in NEEDS_ACCESS,
    }
    down = 500 <= response.response_code < 600
    return answer, not (response.rate_limited() or down)


def characters_lp(user, corporation_id: int) -> list[CharacterLp]:
    """The user's characters with this corporation's LP, main first."""
    primary = user_primary_character(user)
    main_id = primary.character_id if primary else None
    characters = sorted(
        EveCharacter.objects.filter(owned_by_q(user.id), esi_deleted=False),
        key=lambda c: (c.character_id != main_id, c.character_name),
    )
    asking = live_esi_allowed() and not pause_remaining()
    reads_left = MAX_READS
    deadline = time.monotonic() + DEADLINE_SECONDS
    rows = []
    for character in characters:
        key = _cache_key(character.character_id)
        known = cache_get(key)
        if (
            known is None
            and asking
            and reads_left > 0
            and time.monotonic() < deadline
        ):
            reads_left -= 1
            known, asking = _read(character.character_id)
            cache_set(
                key,
                known,
                (
                    CACHE_SECONDS
                    if known["lp"] is not None
                    else FAILED_CACHE_SECONDS
                ),
            )
        balances = known["lp"] if known else None
        rows.append(
            CharacterLp(
                character_id=character.character_id,
                character_name=character.character_name,
                lp=(
                    balances.get(corporation_id, 0)
                    if balances is not None
                    else None
                ),
                needs_access=bool(known and known["needs_access"]),
            )
        )
    return rows
