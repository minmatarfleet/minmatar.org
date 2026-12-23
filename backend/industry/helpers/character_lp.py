"""LP on a pilot's own characters, read from EVE when they ask to sell.

Read for the pilot in front of the page, so kept in the cache for a few
minutes rather than synced for everyone. A character whose LP can't be read is
still listed: the pilot types the amount.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from app.cache import cache_get, cache_set
from eveonline.client import (
    CHAR_ESI_SUSPENDED,
    NO_VALID_ACCESS_TOKEN,
    NO_VALID_ESI_TOKEN,
    EsiClient,
    live_esi_allowed,
)
from eveonline.helpers.characters import user_primary_character
from eveonline.helpers.characters.identity import owned_by_q
from eveonline.models import EveCharacter

logger = logging.getLogger(__name__)

CACHE_SECONDS = 10 * 60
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


def _read(character_id: int) -> tuple[dict[int, int] | None, bool]:
    """(LP by corporation, needs access). LP is None when it isn't known."""
    response = EsiClient(character_id).get_character_loyalty_points()
    if response.success():
        return {
            int(row["corporation_id"]): int(row["loyalty_points"])
            for row in response.results()
        }, False
    return None, response.response_code in NEEDS_ACCESS


def characters_lp(user, corporation_id: int) -> list[CharacterLp]:
    """The user's characters with this corporation's LP, main first."""
    primary = user_primary_character(user)
    main_id = primary.character_id if primary else None
    characters = sorted(
        EveCharacter.objects.filter(owned_by_q(user.id), esi_deleted=False),
        key=lambda c: (c.character_id != main_id, c.character_name),
    )
    reads_left = MAX_READS if live_esi_allowed() else 0
    rows = []
    for character in characters:
        key = _cache_key(character.character_id)
        balances = cache_get(key)
        needs_access = False
        if balances is None and reads_left > 0:
            reads_left -= 1
            balances, needs_access = _read(character.character_id)
            if balances is not None:
                cache_set(key, balances, CACHE_SECONDS)
        rows.append(
            CharacterLp(
                character_id=character.character_id,
                character_name=character.character_name,
                lp=(
                    balances.get(corporation_id, 0)
                    if balances is not None
                    else None
                ),
                needs_access=needs_access,
            )
        )
    return rows
