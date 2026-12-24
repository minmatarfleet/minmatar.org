"""When a pilot last used a hull, and whether they can fly it.

Used means that any of their characters flew that kind of ship in one of our
fleets, or was on a killmail in it. Which of two Typhoons it was, nobody
knows.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from typing import Iterable

from django.db.models import F, Max
from django.db.models.functions import Coalesce
from eveuniverse.models import EveTypeDogmaAttribute

from capabilities.engine.sde import REQUIRED_SKILL_ATTRS
from eveonline.constants import FL33T_MEMBER_ALLIANCE_IDS
from eveonline.helpers.characters.identity import owned_by_q
from eveonline.helpers.db_sync import replace_with_bulk_create
from eveonline.models import (
    EveCharacter,
    EveCharacterAsset,
    EveCharacterKillmail,
    EveCharacterKillmailAttacker,
    EveCharacterSkill,
)
from idle_assets.helpers.ships import last_flown
from idle_assets.models import HullUse

# Dogma attributes: the skill a hull asks for, and its level.
REQUIRED_SKILL_ATTRIBUTES = dict(REQUIRED_SKILL_ATTRS)
USERS_AT_A_TIME = 50


@dataclass(frozen=True)
class Use:
    last_used: datetime | None
    # None when we can't tell.
    can_fly: bool | None


Uses = dict[tuple[int, int], Use]


def required_skills(type_ids: Iterable[int]) -> dict[int, dict[int, int]]:
    """Hull -> skill -> level. A hull we know nothing about is left out."""
    values: dict[int, dict[int, int]] = defaultdict(dict)
    for type_id, attribute_id, value in EveTypeDogmaAttribute.objects.filter(
        eve_type_id__in=list(type_ids),
        eve_dogma_attribute_id__in=[
            *REQUIRED_SKILL_ATTRIBUTES,
            *REQUIRED_SKILL_ATTRIBUTES.values(),
        ],
    ).values_list("eve_type_id", "eve_dogma_attribute_id", "value"):
        values[type_id][attribute_id] = int(value or 0)
    out: dict[int, dict[int, int]] = {}
    for type_id, attributes in values.items():
        skills = {
            attributes[skill]: attributes.get(level, 0)
            for skill, level in REQUIRED_SKILL_ATTRIBUTES.items()
            if attributes.get(skill)
        }
        if skills:
            out[type_id] = skills
    return out


def _on_killmails(
    character_ids: list[int], type_ids: list[int]
) -> list[tuple[int, int, datetime]]:
    """(character, hull, when) for the kills they were on and the ships they
    lost. A loss to one of our own can be saved under the other pilot and is
    missed: the victim has no index."""
    return [
        *EveCharacterKillmailAttacker.objects.filter(
            character_id__in=character_ids, ship_type_id__in=type_ids
        )
        .order_by()
        .values_list("character_id", "ship_type_id")
        .annotate(at=Max("killmail__killmail_time")),
        *EveCharacterKillmail.objects.filter(
            character__character_id__in=character_ids,
            victim_character_id=F("character__character_id"),
            ship_type_id__in=type_ids,
        )
        .order_by()
        .values_list("victim_character_id", "ship_type_id")
        .annotate(at=Max("killmail_time")),
    ]


def hull_uses(user_ids: Iterable[int]) -> Uses:
    """For every hull these pilots own, over all of their characters."""
    owners = dict(
        EveCharacter.objects.filter(owned_by_q(user_ids))
        .annotate(owner=Coalesce(F("user_id"), F("token__user_id")))
        .values_list("character_id", "owner")
    )
    characters = list(owners)
    owned = {
        (owners[character_id], type_id)
        for character_id, type_id in EveCharacterAsset.objects.filter(
            character__character_id__in=characters
        )
        .order_by()
        .values_list("character__character_id", "type_id")
        .distinct()
    }
    type_ids = sorted({type_id for _, type_id in owned})
    used: dict[tuple[int, int], datetime] = {}
    for character_id, type_id, at in (
        *((*key, at) for key, at in last_flown(characters, type_ids).items()),
        *_on_killmails(characters, type_ids),
    ):
        key = (owners[character_id], type_id)
        used[key] = max(at, used.get(key, at))

    needs = required_skills(type_ids)
    trained: dict[int, dict[int, int]] = defaultdict(dict)
    skills = EveCharacterSkill.objects.filter(
        character__character_id__in=characters
    ).order_by()
    for character_id, skill_id, level in skills.filter(
        skill_id__in={skill for hull in needs.values() for skill in hull}
    ).values_list("character__character_id", "skill_id", "skill_level"):
        trained[character_id][skill_id] = level
    read = set(
        skills.values_list("character__character_id", flat=True).distinct()
    )
    by_user: dict[int, list[int]] = defaultdict(list)
    for character_id, user_id in owners.items():
        by_user[user_id].append(character_id)

    def can_fly(user_id: int, type_id: int) -> bool | None:
        if type_id not in needs:
            return None
        if any(
            all(
                trained[character_id].get(skill, 0) >= level
                for skill, level in needs[type_id].items()
            )
            for character_id in by_user[user_id]
        ):
            return True
        # One whose skills we haven't read may well be able to.
        return False if read.issuperset(by_user[user_id]) else None

    return {
        key: Use(last_used=used.get(key), can_fly=can_fly(*key))
        for key in owned
    }


def refresh_hull_uses() -> int:
    """Rebuild the table for every pilot in the alliance, a few at a time."""
    user_ids = sorted(
        EveCharacter.objects.filter(
            alliance_id__in=sorted(FL33T_MEMBER_ALLIANCE_IDS),
            esi_deleted=False,
        )
        .annotate(owner=Coalesce(F("user_id"), F("token__user_id")))
        .filter(owner__isnull=False)
        .order_by()
        .values_list("owner", flat=True)
        .distinct()
    )
    saved = 0
    for start in range(0, len(user_ids), USERS_AT_A_TIME):
        batch = user_ids[start : start + USERS_AT_A_TIME]
        saved += replace_with_bulk_create(
            delete_queryset=HullUse.objects.filter(user_id__in=batch),
            instances=[
                HullUse(
                    user_id=user_id,
                    type_id=type_id,
                    last_used=use.last_used,
                    can_fly=use.can_fly,
                )
                for (user_id, type_id), use in hull_uses(batch).items()
            ],
        )
    HullUse.objects.exclude(user_id__in=user_ids).delete()
    return saved


def saved_hull_uses(user_ids: Iterable[int]) -> Uses:
    """What the last rebuild found: up to a few hours old."""
    return {
        (user_id, type_id): Use(last_used, can_fly)
        for user_id, type_id, last_used, can_fly in HullUse.objects.filter(
            user_id__in=list(user_ids)
        ).values_list("user_id", "type_id", "last_used", "can_fly")
    }
