"""Who refines the ore of a build: the pilot's characters, or a member who
offered to. A yield is shown to others only for a character whose pilot
switched "Refine for others" on (`RefiningHelper`)."""

from __future__ import annotations

import hashlib
from collections import defaultdict
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional

from django.contrib.auth.models import User
from django.db.models import F
from django.utils import timezone

from eveonline.helpers.characters import user_primary_character
from eveonline.models import EveCharacter, EveCharacterClone, EveCharacterSkill
from groups.helpers.feature_access import is_community_member
from industry.helpers.build_options import Refiner
from industry.helpers.reprocessing_skills import (
    SKILL_REPROCESSING,
    SKILL_REPROCESSING_EFFICIENCY,
    SKILL_SIMPLE_ORE_PROCESSING,
    SKILL_UBIQUITOUS_MOON_ORE_PROCESSING,
    implant_type_ids_from_raw,
    reprocessing_implant_from_type_ids,
)
from industry.models import RefiningHelper
from notifications.models import NotificationDelivery
from notifications.service import notify_user
from notifications.types.industry import REFINING_ASKED

# People who can help, the best yield first.
MAX_HELPERS = 10

SKILL_IDS = (
    SKILL_REPROCESSING,
    SKILL_REPROCESSING_EFFICIENCY,
    SKILL_SIMPLE_ORE_PROCESSING,
    SKILL_UBIQUITOUS_MOON_ORE_PROCESSING,
)


@dataclass(frozen=True)
class RefiningCharacter:
    character: EveCharacter
    # Skill level by type id.
    levels: Dict[int, int]
    implant: float
    helps_others: bool = False

    @property
    def refiner(self) -> Refiner:
        return Refiner(
            reprocessing=self.levels[SKILL_REPROCESSING],
            efficiency=self.levels[SKILL_REPROCESSING_EFFICIENCY],
            ore=min(
                self.levels[SKILL_SIMPLE_ORE_PROCESSING],
                self.levels[SKILL_UBIQUITOUS_MOON_ORE_PROCESSING],
            ),
            implant=self.implant,
        )


def skill_factor(refiner: Refiner) -> float:
    """What skills and implant multiply a refinery's yield by. The same
    everywhere, so it ranks refiners without picking a location."""
    return (
        (1 + 0.03 * refiner.reprocessing)
        * (1 + 0.02 * refiner.efficiency)
        * (1 + 0.02 * refiner.ore)
        * (1 + refiner.implant)
    )


def _with_skills(
    characters: Iterable[EveCharacter], helping: Iterable[int] = ()
) -> List[RefiningCharacter]:
    """The characters whose skills we have, the best refiner first."""
    characters = list(characters)
    helping = set(helping)
    pks = [character.pk for character in characters]
    known = set(
        EveCharacterSkill.objects.filter(character_id__in=pks)
        .values_list("character_id", flat=True)
        .distinct()
    )
    levels: Dict[int, Dict[int, int]] = defaultdict(
        lambda: dict.fromkeys(SKILL_IDS, 0)
    )
    for pk, skill_id, level in EveCharacterSkill.objects.filter(
        character_id__in=known, skill_id__in=SKILL_IDS
    ).values_list("character_id", "skill_id", "skill_level"):
        levels[pk][skill_id] = level
    implants: Dict[int, List[int]] = defaultdict(list)
    for pk, raw in EveCharacterClone.objects.filter(
        character_id__in=known
    ).values_list("character_id", "implants"):
        implants[pk] += implant_type_ids_from_raw(raw)
    rows = [
        RefiningCharacter(
            character=character,
            levels=levels[character.pk],
            implant=reprocessing_implant_from_type_ids(
                implants[character.pk]
                + implant_type_ids_from_raw(character.active_implants)
            )[0],
            helps_others=character.pk in helping,
        )
        for character in characters
        if character.pk in known
    ]
    rows.sort(
        key=lambda row: (
            -skill_factor(row.refiner),
            row.character.character_name,
        )
    )
    return rows


def own_refiners(user) -> List[RefiningCharacter]:
    if not getattr(user, "is_authenticated", False):
        return []
    return _with_skills(
        EveCharacter.objects.filter(user=user, esi_deleted=False),
        RefiningHelper.objects.filter(user=user).values_list(
            "character_id", flat=True
        ),
    )


def _offers():
    """Characters offered by the account that still has them, which Discord
    can reach."""
    return EveCharacter.objects.filter(
        refining_helper__user_id=F("user_id"),
        esi_deleted=False,
        user__is_active=True,
        user__discord_user__isnull=False,
    ).select_related("user")


def helper_refiners(user) -> List[RefiningCharacter]:
    """Members who refine for others, for a member to ask."""
    if not is_community_member(user):
        return []
    found: List[RefiningCharacter] = []
    members: Dict[int, bool] = {}
    for row in _with_skills(_offers().exclude(user=user)):
        owner = row.character.user
        if owner.pk not in members:
            members[owner.pk] = is_community_member(owner)
        if members[owner.pk]:
            found.append(row)
        if len(found) == MAX_HELPERS:
            break
    return found


def find_helper(user, character_id: int) -> Optional[RefiningCharacter]:
    """One helper ``user`` may ask, or None."""
    if not is_community_member(user):
        return None
    character = (
        _offers().exclude(user=user).filter(character_id=character_id).first()
    )
    if character is None or not is_community_member(character.user):
        return None
    return next(iter(_with_skills([character])), None)


def pick_refiner(
    user, own: List[RefiningCharacter], character_id: Optional[int]
) -> Optional[RefiningCharacter]:
    """The character asked for, else the pilot's best; None assumes the best
    skills."""
    if character_id is not None:
        for row in own:
            if row.character.character_id == character_id:
                return row
        helper = find_helper(user, character_id)
        if helper is not None:
            return helper
    return own[0] if own else None


def set_helping(user: User, character: EveCharacter, helps: bool) -> None:
    if helps:
        RefiningHelper.objects.update_or_create(
            character=character, defaults={"user": user}
        )
    else:
        RefiningHelper.objects.filter(character=character).delete()


def ask_refiner(user: User, helper: RefiningCharacter, message: str) -> bool:
    """DM a helper the pilot's message. False when they turned these off.
    The same words to the same helper go once a day, so a double click or a
    retry sends nothing more."""
    owner = helper.character.user
    main = user_primary_character(user)
    words = hashlib.sha256(message.encode()).hexdigest()[:16]
    key = (
        f"{REFINING_ASKED.key}:{user.pk}:{helper.character.character_id}:"
        f"{timezone.now():%Y%m%d}:{words}"
    )
    discord = getattr(user, "discord_user", None)
    sent = notify_user(
        owner,
        REFINING_ASKED.key,
        {
            "asked_by": main.character_name if main else user.username,
            "discord_id": discord.id if discord else None,
            "helper": helper.character.character_name,
            "message": message,
        },
        idempotency_key=key,
    )
    return (
        bool(sent)
        or NotificationDelivery.objects.filter(
            user=owner, idempotency_key__startswith=key
        ).exists()
    )
