import logging
from typing import List, Sequence

from django.contrib.auth.models import User
from django.db import models, transaction
from django.db.models import Q
from django.utils import timezone
from pydantic import BaseModel

from audit.models import AuditEntry
from esi.models import Token
from eveonline.models import EvePlayer, EveCharacter
from eveonline.helpers.characters.identity import primary_character_for_user
from eveonline.scopes import (
    REQUIRED_SCOPE_GROUPS,
    TokenType,
    scope_names,
    scopes_for_groups,
    token_satisfies_type,
    token_type_str,
)
from tribes.models import (
    TribeGroupMembershipCharacter,
    TribeGroupMembershipCharacterHistory,
)

logger = logging.getLogger(__name__)


class CharacterResponse(BaseModel):
    character_id: int
    character_name: str
    type: str = "Public"
    scopes: List[str]
    is_primary: bool = False


def user_primary_character(user: User) -> EveCharacter | None:
    """Returns the primary character for a particular User.

    One query per call; for many users use
    :func:`eveonline.helpers.characters.identity.primary_characters_for_users`.
    """
    return primary_character_for_user(user)


def user_characters(user: User) -> List[EveCharacter]:
    """Returns all the EveCharacters for a particular User.

    Only characters whose ``EveCharacter.user`` is this user: legacy
    characters linked through their token alone are not listed here (they
    still count as the user's in the batch helpers in ``identity``).
    """
    return EveCharacter.objects.filter(user=user).all()


def related_characters(character: EveCharacter) -> List[EveCharacter]:
    """Returns all EveCharacters belonging to the same user as the given character."""
    if not character or not character.user_id:
        return []
    return list(
        EveCharacter.objects.filter(user_id=character.user_id).order_by(
            "character_name"
        )
    )


def character_primary(character: EveCharacter) -> EveCharacter | None:
    """Returns the primary character for a character"""
    if not character:
        return None
    if character.user_id:
        return user_primary_character(character.user)
    token = character.token
    if token is not None and token.user_id:
        return user_primary_character(token.user)
    return None


@transaction.atomic
def set_primary_character(user: User, character: EveCharacter):
    """Sets the primary character for a user"""
    current_primary = user_primary_character(user)
    if current_primary and (current_primary != character):
        AuditEntry.objects.create(
            user=user,
            character=character,
            old_character_id=current_primary.character_id,
            category="primary_char",
            summary=f"User {user.username} set primary character to {character.character_name}",
        )
        old_player = user_player(user)
        if old_player and old_player.primary_character == current_primary:
            old_player.primary_character = None
            old_player.save()

    character.user = user
    character.save()

    player = user_player(user)
    _release_character_from_other_players(character, player)
    if player:
        player.primary_character = character
        player.nickname = character.character_name
        player.save()
    else:
        EvePlayer.objects.create(
            user=user,
            primary_character=character,
            nickname=character.character_name,
        )


def _release_character_from_other_players(
    character: EveCharacter, player: EvePlayer | None
) -> None:
    """Free the character's name and primary slot from any other player.

    The caller owns the character, so another player holding its name as a
    nickname (a stale row, or a nickname typed by hand) or as primary loses it.
    That player's nickname falls back to a unique placeholder.
    """
    others = EvePlayer.objects.filter(
        models.Q(nickname=character.character_name)
        | models.Q(primary_character=character)
    )
    if player:
        others = others.exclude(pk=player.pk)
    for other in others:
        logger.warning(
            "Releasing character %s from player %s (nickname %r)",
            character.character_id,
            other.pk,
            other.nickname,
        )
        if other.primary_character_id == character.pk:
            other.primary_character = None
        if other.nickname == character.character_name:
            other.nickname = f"player-{other.pk}"
        other.save(update_fields=["nickname", "primary_character"])


def user_player(user: User) -> EvePlayer | None:
    return EvePlayer.objects.filter(user=user).first()


def orphan_character(
    character: EveCharacter, *, acting_user: User | None = None
) -> None:
    """Detach a character from its user and ESI tokens; keep synced EVE data."""
    for mc in TribeGroupMembershipCharacter.objects.filter(
        character=character
    ).select_related("membership"):
        TribeGroupMembershipCharacterHistory.objects.create(
            membership=mc.membership,
            character=character,
            action=TribeGroupMembershipCharacterHistory.ACTION_REMOVED,
            at=timezone.now(),
            by=acting_user,
            leave_reason=TribeGroupMembershipCharacterHistory.LEAVE_REASON_VOLUNTARY,
        )
        mc.delete()

    character.user = None
    character.token = None
    character.save(update_fields=["user", "token"])
    Token.objects.filter(character_id=character.character_id).delete()


def _normalize_token_level(level: str) -> str:
    """Map legacy token level names to current TokenType values."""
    legacy = {
        "CEO": "Director",
        "Freight": "Market",
        "Advanced": "Industry",
        "Campaign": "FactionWarfare",
    }
    return legacy.get(level, level)


def merge_scope_groups(
    existing: List[str] | None, *groups: str | None
) -> List[str]:
    """Return scope groups with duplicates removed, preserving order."""
    result = list(existing or [])
    for group in groups:
        normalized = _normalize_token_level((group or "").strip())
        if normalized and normalized not in result:
            result.append(normalized)
    return result


def character_configured_scope_groups(character: EveCharacter) -> List[str]:
    """Scope groups explicitly configured for a character."""
    groups = merge_scope_groups(getattr(character, "esi_scope_groups", None))
    if not groups and character.esi_token_level:
        return merge_scope_groups([], character.esi_token_level)
    if character.esi_token_level:
        groups = merge_scope_groups(
            groups, _normalize_token_level(character.esi_token_level)
        )
    return groups


def character_desired_scopes(character: EveCharacter) -> List[str]:
    """Union of scopes for all of the character's scope groups."""
    groups = character_configured_scope_groups(character)
    if not groups:
        return []
    return scopes_for_groups(groups)


def scope_groups_for_token_add(
    character: EveCharacter | None,
    token_type: TokenType,
    extra_groups: Sequence[TokenType] = (),
) -> List[str]:
    """Scope groups to request in SSO when adding token_type to a character.

    extra_groups are the ones picked in the add-character dialog. Every add
    and re-login also asks for the required groups, so a character added
    before one became required can catch up. Public is the guest login and
    never widens.
    """
    if token_type == TokenType.PUBLIC:
        return merge_scope_groups([], token_type_str(token_type))
    existing: List[str] = []
    if character is not None:
        existing = character_configured_scope_groups(character)
    return merge_scope_groups(
        existing,
        token_type_str(token_type),
        *(group.value for group in extra_groups),
        *(group.value for group in REQUIRED_SCOPE_GROUPS),
    )


def scope_groups_granted(
    token: Token,
    token_type: TokenType,
    extra_groups: Sequence[TokenType] = (),
) -> List[str]:
    """The group that was asked for, plus every other one the token holds.

    The callback reads the extra and required groups off the token
    rather than assuming the SSO request carried them.
    """
    groups = merge_scope_groups([], token_type_str(token_type))
    if token_type == TokenType.PUBLIC:
        return groups
    for group in [*extra_groups, *REQUIRED_SCOPE_GROUPS]:
        if token_satisfies_type(token, group):
            groups = merge_scope_groups(groups, group.value)
    return groups


def scopes_for_token_add(
    character: EveCharacter | None,
    token_type: TokenType,
    extra_groups: Sequence[TokenType] = (),
) -> List[str]:
    """Scopes to request so a re-auth cannot come back narrower than today.

    The callback keeps a new token only when it has at least as many scopes as
    the one it would replace. Asking for the configured groups alone drops
    scopes the pilot already granted, the new token is discarded, and the
    page they returned to looks unchanged.
    """
    scopes = set(
        scopes_for_groups(
            scope_groups_for_token_add(character, token_type, extra_groups)
        )
    )
    token = (
        getattr(character, "token", None) if character is not None else None
    )
    if token is not None:
        scopes.update(scope_names(token))
    return sorted(scopes)


def character_has_market_scopes(character: EveCharacter) -> bool:
    """True if the character is configured with Market or Executor scopes."""
    groups = character_configured_scope_groups(character)
    return (
        TokenType.MARKET.value in groups or TokenType.EXECUTOR.value in groups
    )


def user_ids_with_market_scopes() -> set[int]:
    """User IDs that own at least one non-suspended Market/Executor character."""
    user_ids = set()
    for character in (
        EveCharacter.objects.filter(user_id__isnull=False)
        .exclude(esi_suspended=True)
        .only("user_id", "esi_scope_groups", "esi_token_level")
    ):
        if character_has_market_scopes(character):
            user_ids.add(character.user_id)
    return user_ids


def market_scope_character_ids(
    *, user_ids: set[int] | None = None
) -> list[int]:
    """
    Character IDs with Market/Executor scopes.
    When user_ids is set, only characters owned by those users are considered.
    """
    qs = EveCharacter.objects.filter(user__isnull=False).exclude(
        esi_suspended=True
    )
    if user_ids is not None:
        qs = qs.filter(user_id__in=user_ids)
    ids = []
    for character in qs.only(
        "character_id", "esi_scope_groups", "esi_token_level"
    ):
        if character_has_market_scopes(character):
            ids.append(character.character_id)
    return ids


def main_characters_only(characters):
    """Restrict a character search to each pilot's main (or, for a pilot with
    no main set, any character): a search never shows which alt belongs to
    which main."""
    with_main = EvePlayer.objects.filter(primary_character__isnull=False)
    return characters.filter(
        Q(pk__in=with_main.values("primary_character_id"))
        | ~Q(user_id__in=with_main.values("user_id"))
    )
