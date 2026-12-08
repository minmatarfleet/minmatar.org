"""Which of the FC's characters runs the fleet in game.

An FC usually forms the fleet on their main. When they form it on another
of their characters, starting the fleet finds that character (main first),
and the site shows the FC as their main, "in game as" the other character.
Public pages show only the in-game character (docs/fleets/fleet-on-alt.md).
"""

import logging

from django.contrib.auth.models import User

from eveonline.client import EsiClient
from eveonline.helpers.characters import (
    user_characters,
    user_primary_character,
)
from eveonline.models import EveCharacter

logger = logging.getLogger(__name__)

NOT_IN_FLEET = "not in a fleet"
NOT_BOSS = "not the fleet commander"
NO_BOSS = "None of your characters is the fleet boss"
ESI_UNANSWERED = "ESI didn't answer for"
NO_FLEET_TOKEN = "has no usable fleet token"
# EsiClient's codes for a character without a usable token: retrying won't help.
TOKEN_CODES = (902, 903, 904, 905)


class EsiUnanswered(RuntimeError):
    """ESI failed (an outage, error limit or network failure): try again."""


def _esi_failed(code: int) -> bool:
    return (code >= 500 and code not in TOKEN_CODES) or code in (420, 429)


def active_fleet_as_boss(character: EveCharacter, fleet_id: int) -> dict:
    """ESI's active fleet for ``character``, who must be its boss.

    Raises RuntimeError naming why not (NOT_IN_FLEET, NOT_BOSS,
    NO_FLEET_TOKEN, an ESI error), or EsiUnanswered when ESI itself failed.
    """
    esi_response = EsiClient(character).get_active_fleet()
    if not esi_response.success():
        code = esi_response.response_code
        if code in TOKEN_CODES:
            raise RuntimeError(
                f"Character {character.character_name} {NO_FLEET_TOKEN} "
                f"(ESI {code}, starting fleet {fleet_id})"
            )
        data = esi_response.data
        if isinstance(data, dict) and "Character is not in a fleet" in str(
            data.get("error", "")
        ):
            raise RuntimeError(
                f"Character {character.character_name} {NOT_IN_FLEET} "
                f"(starting fleet {fleet_id})"
            )
        error_class = EsiUnanswered if _esi_failed(code) else RuntimeError
        detail = f", {data}" if data else ""
        raise error_class(
            f"ESI error {code} starting fleet {fleet_id}{detail}"
        )

    response = esi_response.data
    # Only the in-game fleet boss may link/start tracking.
    # Otherwise a member can "steal" an existing EveFleetInstance.
    if response.get("fleet_boss_id") != character.character_id:
        raise RuntimeError(
            f"Character {character.character_name} is {NOT_BOSS} "
            f"(starting fleet {fleet_id})"
        )
    return response


def find_fleet_boss(user: User, fleet_id: int) -> tuple[EveCharacter, dict]:
    """The user's character that is fleet boss in game, and its ESI fleet.

    Tries the main first, then the user's other characters by name. When
    ESI itself failed for any of them (EsiUnanswered), that is raised,
    naming those characters: the boss may be one ESI didn't answer for, so
    "none of your characters is the boss" would send the FC to recreate a
    fleet that exists. A character without a usable token counts as
    checked. Otherwise, with only a main, its own error is raised; with
    more, NO_BOSS, naming the characters checked.
    """
    primary = user_primary_character(user)
    characters = list(
        character
        for character in user_characters(user).order_by("character_name")
        if not primary or character.character_id != primary.character_id
    )
    if primary:
        characters.insert(0, primary)

    errors: list[tuple[str, RuntimeError]] = []
    for character in characters:
        try:
            return character, active_fleet_as_boss(character, fleet_id)
        except RuntimeError as error:
            errors.append((character.character_name, error))

    unanswered = [
        (name, error)
        for name, error in errors
        if isinstance(error, EsiUnanswered)
    ]
    if unanswered:
        names = ", ".join(name for name, _ in unanswered)
        raise EsiUnanswered(
            f"{ESI_UNANSWERED} {names} ({unanswered[0][1]}). "
            "Try again in a minute: the fleet may already exist in game."
        )
    if len(errors) == 1:
        raise errors[0][1]
    checked = ", ".join(name for name, _ in errors)
    raise RuntimeError(f"{NO_BOSS} (checked {checked})")


def fleet_boss_alt(fleet) -> EveCharacter | None:
    """The FC's other character that is boss in game, or None.

    None when the fleet isn't tracked, the boss is the FC's main, or the
    boss isn't one of the FC's characters (boss passed to someone else).
    """
    # pylint: disable=import-outside-toplevel
    from fleets.models import EveFleetInstance

    boss_id = (
        EveFleetInstance.objects.filter(eve_fleet=fleet)
        .order_by("-start_time")
        .values_list("boss_id", flat=True)
        .first()
    )
    return alt_for_boss(fleet, boss_id, fleet.fleet_commander)


def alt_for_boss(
    fleet,
    boss_id: int | None,
    primary: EveCharacter | None,
    bosses: dict[int, EveCharacter] | None = None,
) -> EveCharacter | None:
    """``boss_id`` as one of the FC's other characters, or None.

    For callers that already hold the boss id and the FC's main: no query
    when the boss is the main. A list passes ``bosses`` (``boss_characters``)
    so the other bosses are not looked up one fleet at a time.
    """
    if not boss_id or not fleet.created_by_id:
        return None
    if primary and primary.character_id == boss_id:
        return None
    if bosses is not None:
        boss = bosses.get(boss_id)
        if boss is None or boss.user_id != fleet.created_by_id:
            return None
        return boss
    return EveCharacter.objects.filter(
        character_id=boss_id, user_id=fleet.created_by_id
    ).first()


def boss_characters(boss_ids) -> dict[int, EveCharacter]:
    """{character id: character} for in-game fleet bosses, in one query (none
    when there are no ids), for ``alt_for_boss`` over a list of fleets."""
    boss_ids = {boss_id for boss_id in boss_ids if boss_id}
    if not boss_ids:
        return {}
    return {
        character.character_id: character
        for character in EveCharacter.objects.filter(character_id__in=boss_ids)
    }


def in_game_fleet_commander(fleet) -> EveCharacter | None:
    """The character pilots see running the fleet: the alt, else the main."""
    return fleet_boss_alt(fleet) or fleet.fleet_commander
