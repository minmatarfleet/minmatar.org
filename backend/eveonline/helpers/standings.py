"""Standings toward the Minmatar Republic, for characters and corporations.

ESI lists only the NPC entities a character or corporation has a standing
with; the Minmatar Republic missing from the list means a standing of 0.
Corporation Health shows them red below 0, yellow at 0 and green above
(#3191).
"""

from __future__ import annotations

import logging

from django.utils import timezone

from eveonline.client import EsiClient
from eveonline.constants import MINMATAR_FACTION_ID
from eveonline.models import EveCharacter, EveCorporation

logger = logging.getLogger(__name__)

SCOPE_CHARACTER_STANDINGS = ["esi-characters.read_standings.v1"]
SCOPE_CORPORATION_STANDINGS = ["esi-corporations.read_standings.v1"]


def minmatar_standing(rows) -> float:
    """The Minmatar Republic's standing in an ESI standings list."""
    for row in rows or []:
        if (
            row.get("from_type") == "faction"
            and int(row.get("from_id") or 0) == MINMATAR_FACTION_ID
        ):
            return round(float(row.get("standing") or 0), 2)
    return 0.0


def update_character_standings(character_id: int) -> float | None:
    """Read one character's standings; returns the Minmatar one, or None
    when ESI could not be read (the stored value is kept)."""
    character = EveCharacter.objects.filter(character_id=character_id).first()
    if character is None or character.esi_suspended:
        return None
    response = EsiClient(character).get_character_standings()
    if not response.success():
        logger.debug(
            "Standings for character %s not read: %s",
            character_id,
            response.response_code,
        )
        return None
    standing = minmatar_standing(response.results())
    EveCharacter.objects.filter(pk=character.pk).update(
        minmatar_standing=standing, standings_synced_at=timezone.now()
    )
    return standing


def update_corporation_standings(
    corporation: EveCorporation, director: EveCharacter
) -> float | None:
    """Read a corporation's standings with a director's token."""
    response = EsiClient(director).get_corporation_standings(
        corporation.corporation_id
    )
    if not response.success():
        logger.warning(
            "Standings for corporation %s not read: %s",
            corporation.corporation_id,
            response.response_code,
        )
        return None
    standing = minmatar_standing(response.results())
    EveCorporation.objects.filter(pk=corporation.pk).update(
        minmatar_standing=standing, standings_synced_at=timezone.now()
    )
    return standing
