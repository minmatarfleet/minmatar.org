"""The EVE login that links a dual citizen character, as the add-character
callback asks for it. Each answer is what the account page reads from its
address afterwards.
"""

from django.contrib.auth.models import User
from esi.models import Token

from dual_citizens.helpers import (
    DualCitizenError,
    active_flag,
    is_only_their_main,
    is_ours,
    link_character,
)
from eveonline.helpers.characters import user_primary_character
from eveonline.client import esi_public, live_esi_allowed
from eveonline.models import EveCharacter

OURS = "dual_citizen_ours"
MAIN = "dual_citizen_main"
NOT_CHECKED = "dual_citizen_not_checked"


def refuse_login(user: User | None, token: Token) -> dict[str, str]:
    """Why this login can't be the dual citizen character, or nothing.

    Asked before anything is saved, so a character of ours isn't added to
    the account, or left with public scopes only, by mistake.
    """
    if active_flag(user) is None:
        return {"dual_citizen": "off"}
    where = _flies_in(token.character_id)
    if where is None:
        return {"error": NOT_CHECKED}
    if is_ours(*where):
        return {"error": OURS, "character": token.character_name}
    if is_only_their_main(user, token.character_id):
        return {"error": MAIN, "character": token.character_name}
    return {}


def _flies_in(character_id: int) -> tuple[int | None, int | None] | None:
    """Corporation and alliance now, asked of EVE: our own row can be hours
    old, or not exist yet. None when EVE didn't answer."""
    if live_esi_allowed():
        # An hour old at most: EVE keeps a character's public data a day.
        response = esi_public().get_character_affiliations([character_id])
        if not response.success() or not response.data:
            return None
        return (
            response.data[0].get("corporation_id"),
            response.data[0].get("alliance_id"),
        )
    return EveCharacter.objects.filter(character_id=character_id).values_list(
        "corporation_id", "alliance_id"
    ).first() or (None, None)


def forget_dead_login(user: User, character: EveCharacter) -> None:
    """A character whose old, wider login stopped working starts over with
    public scopes: the callback would otherwise keep the dead one, because it
    never swaps a login for a narrower one. Saved by the caller.

    Not their main, which needs its full login back, nor a character that
    moves here from another account: the new login wins there already."""
    if character.user_id != user.pk or user_primary_character(user) == (
        character
    ):
        return
    if character.esi_suspended or character.token_id is None:
        character.token = None
        character.esi_scope_groups = []


def link_logged_in(user: User, character: EveCharacter) -> dict[str, str]:
    try:
        link_character(user, character, known_elsewhere=True)
    except DualCitizenError:
        # Lifted, or the character moved, while they were logging in.
        return {"dual_citizen": "off"}
    return {"dual_citizen": "linked"}
