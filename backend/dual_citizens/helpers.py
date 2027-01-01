"""Flag a dual citizen, link their character, and end the flag.

The flag only asks: nothing on the site locks while it is on, and linking a
character never touches the account's main.
"""

from collections.abc import Iterable
from dataclasses import dataclass

from django.contrib.auth.models import User
from django.db import transaction
from django.utils import timezone

from dual_citizens.models import DualCitizenFlag
from dual_citizens.notices import notify_ceo, notify_flagged
from eveonline.constants import FL33T_MEMBER_ALLIANCE_IDS
from eveonline.helpers.alliances import member_corporations
from eveonline.helpers.characters import user_primary_character
from eveonline.helpers.characters.identity import (
    primary_characters_for_users,
)
from eveonline.models import EveCharacter
from eveonline.scopes import TokenType

# EVE's own corporations, where characters without a group sit.
NPC_CORPORATION_ID_LIMIT = 2_000_000


@dataclass
class DualCitizenError(Exception):
    """Refused, with the words to show."""

    detail: str

    def __str__(self):
        return self.detail


def active_flag(user: User | None) -> DualCitizenFlag | None:
    if user is None or not user.pk:
        return None
    return active_flags([user.pk]).get(user.pk)


def active_flags(user_ids: Iterable[int]) -> dict[int, DualCitizenFlag]:
    """user id -> the flag that is on, in one query."""
    return {
        flag.user_id: flag
        for flag in DualCitizenFlag.objects.filter(
            user_id__in=set(user_ids), ended_at__isnull=True
        ).select_related(
            "character", "flagged_by__eveplayer__primary_character"
        )
    }


def dual_citizen_character_id(user: User) -> int | None:
    """EVE id of the character this pilot has linked, if any."""
    flag = active_flag(user)
    character = flag.linked_character if flag else None
    return character.character_id if character else None


def linked_character_ids(user_ids: Iterable[int]) -> set[int]:
    """EVE ids of these pilots' dual citizen characters."""
    linked = (
        flag.linked_character for flag in active_flags(user_ids).values()
    )
    return {c.character_id for c in linked if c is not None}


def asks_public_only(character: EveCharacter | None) -> bool:
    """A linked character that gave public scopes only is never asked for
    more, also when its login stopped working. Their main is."""
    return (
        character is not None
        and character.user_id is not None
        and character.esi_token_level == TokenType.PUBLIC.value
        and dual_citizen_character_id(character.user) == character.character_id
        and user_primary_character(character.user) != character
    )


def stays_public(character: EveCharacter | None) -> bool:
    """Its public login works, so a wider one they chose elsewhere on the
    site isn't kept. Once it is dead, whatever they give next counts."""
    return (
        character is not None
        and not character.esi_suspended
        and character.token_id is not None
        and asks_public_only(character)
    )


def is_ours(corporation_id: int | None, alliance_id: int | None) -> bool:
    if alliance_id in FL33T_MEMBER_ALLIANCE_IDS:
        return True
    return bool(corporation_id) and (
        member_corporations().filter(corporation_id=corporation_id).exists()
    )


def _with_us(characters: list[EveCharacter]) -> set[int]:
    """Primary keys of those that fly with us."""
    our_corporations = set(
        member_corporations()
        .filter(corporation_id__in=[c.corporation_id for c in characters])
        .values_list("corporation_id", flat=True)
    )
    return {
        character.pk
        for character in characters
        if character.corporation_id in our_corporations
        or character.alliance_id in FL33T_MEMBER_ALLIANCE_IDS
    }


def is_only_their_main(user: User, character_id: int) -> bool:
    """The main of a pilot with no other character with us, such as an
    applicant: linking it would tell us nothing we don't know."""
    main = user_primary_character(user)
    if main is None or main.character_id != character_id:
        return False
    others = EveCharacter.objects.filter(user=user).exclude(pk=main.pk)
    return not _with_us(list(others))


def suggested_character(user: User) -> EveCharacter | None:
    """A character already on the account that flies in another group."""
    return suggested_characters([user.pk]).get(user.pk)


def suggested_characters(user_ids: Iterable[int]) -> dict[int, EveCharacter]:
    """User id to that character, for pilots who have one.

    An applicant's main is usually still in the corporation they are leaving,
    so the main is only offered once another character is with us.
    """
    ids = list(user_ids)
    characters = list(
        EveCharacter.objects.filter(user_id__in=ids).order_by("character_name")
    )
    mains = primary_characters_for_users(ids)
    with_us = _with_us(characters)
    has_ours = {c.user_id for c in characters if c.pk in with_us}
    others: dict[int, list[EveCharacter]] = {}
    for character in characters:
        if (
            character.pk not in with_us
            and (character.corporation_id or 0) >= NPC_CORPORATION_ID_LIMIT
            and (
                character.user_id in has_ours
                or character != mains.get(character.user_id)
            )
        ):
            others.setdefault(character.user_id, []).append(character)
    # One in an alliance is the likelier second citizenship.
    return {
        user_id: min(found, key=lambda c: c.alliance_id is None)
        for user_id, found in others.items()
    }


def known_character(user: User) -> EveCharacter | None:
    """The suggested character, when it is sure enough to link without
    asking: one in an alliance. A small corporation of their own isn't."""
    character = suggested_character(user)
    return character if character and character.alliance_id else None


def flag_pilot(
    user: User,
    source: str,
    *,
    reason: str = "",
    by: User | None = None,
    assistant: str = "",
    link_known: bool = False,
) -> DualCitizenFlag | None:
    """Turn the flag on and tell the pilot. None when it was already on.

    ``link_known``: link their character in another alliance right away, if
    they have one on their account. The message then says which."""
    with transaction.atomic():
        User.objects.select_for_update().get(pk=user.pk)
        if active_flag(user) is not None:
            return None
        known = known_character(user) if link_known else None
        flag = DualCitizenFlag.objects.create(
            user=user,
            source=source,
            reason=reason,
            flagged_by=by,
            assistant=assistant,
            character=known,
            linked_at=timezone.now() if known else None,
        )
    notify_flagged(flag)
    return flag


def link_character(
    user: User, character: EveCharacter, *, known_elsewhere: bool = False
) -> DualCitizenFlag:
    """Make this the pilot's dual citizen character, in place of any other.

    ``known_elsewhere``: EVE just said it isn't with us, and our own row may
    not have caught up.
    """
    if character.user_id != user.pk:
        raise DualCitizenError("That character isn't on your account.")
    if not known_elsewhere and is_ours(
        character.corporation_id, character.alliance_id
    ):
        raise DualCitizenError(
            f"{character.character_name} is in Minmatar Fleet. Link the "
            "character you fly in your other group."
        )
    if is_only_their_main(user, character.character_id):
        raise DualCitizenError(
            f"{character.character_name} is your main. Link the character "
            "you fly in your other group."
        )
    with transaction.atomic():
        flag = _locked_flag(user)
        flag.character = character
        flag.linked_at = timezone.now()
        flag.save(update_fields=["character", "linked_at"])
    return flag


def answer_not_one(user: User, answer: str) -> DualCitizenFlag:
    """The pilot says they aren't a dual citizen. Their CEO decides, so the
    flag stays on until a leader removes it."""
    answer = answer.strip()
    if not answer:
        raise DualCitizenError("Write what we got wrong.")
    with transaction.atomic():
        flag = _locked_flag(user)
        if flag.answered_at is not None:
            raise DualCitizenError("Your CEO already has your answer.")
        flag.answer = answer
        flag.answered_at = timezone.now()
        flag.save(update_fields=["answer", "answered_at"])
    notify_ceo(flag)
    return flag


def end_flag(
    flag: DualCitizenFlag, ending: str, by: User | None = None
) -> bool:
    """False when somebody else ended it first."""
    return bool(
        DualCitizenFlag.objects.filter(
            pk=flag.pk, ended_at__isnull=True
        ).update(ended_at=timezone.now(), ended_by=by, ending=ending)
    )


def end_if_joined(character: EveCharacter) -> None:
    """Called when ESI says a character changed corporation or alliance: one
    that flies with us now isn't a second citizenship any more."""
    flag = DualCitizenFlag.objects.filter(
        character=character,
        user_id=character.user_id,
        ended_at__isnull=True,
    ).first()
    if flag and is_ours(character.corporation_id, character.alliance_id):
        end_flag(flag, DualCitizenFlag.Ending.JOINED)


def _locked_flag(user: User) -> DualCitizenFlag:
    flag = (
        DualCitizenFlag.objects.select_for_update()
        .filter(user=user, ended_at__isnull=True)
        .first()
    )
    if flag is None:
        raise DualCitizenError("Your account isn't asking for a character.")
    return flag
