"""The roles a pilot gives each character, and the first guess at them.

A character nobody has set roles for gets them from its skills when the
skills sync. Once a person changes one, the roles are theirs: nothing here
touches them again, even when they clear every role.
"""

from collections.abc import Iterable, Mapping

from django.db import transaction

from eveonline.models import (
    EveCharacter,
    EveCharacterSkill,
    EveCharacterTag,
    EveTag,
)

# One way of earning a role: every (skill ids, level) pair in it is met by
# at least one of the skills named.
SkillRule = list[tuple[set[int], int]]

T2_MEDIUM_WEAPONS = {
    12202,  # Medium Artillery Specialization
    12204,  # Medium Beam Laser Specialization
    12206,  # Medium Railgun Specialization
    12208,  # Medium Autocannon Specialization
    12211,  # Medium Blaster Specialization
    12214,  # Medium Pulse Laser Specialization
    20211,  # Heavy Missile Specialization
    25718,  # Heavy Assault Missile Specialization
    47874,  # Medium Disintegrator Specialization
    54828,  # Medium Vorton Specialization
}
T2_LARGE_WEAPONS = {
    12203,  # Large Artillery Specialization
    12205,  # Large Beam Laser Specialization
    12207,  # Large Railgun Specialization
    12209,  # Large Autocannon Specialization
    12212,  # Large Blaster Specialization
    12215,  # Large Pulse Laser Specialization
    20212,  # Cruise Missile Specialization
    20213,  # Torpedo Specialization
    47875,  # Large Disintegrator Specialization
    54829,  # Large Vorton Specialization
}
LOGISTICS_HULLS = {12096, 40328}  # Logistics Cruisers, Logistics Frigates
SUPPORT_HULLS = {
    12098,  # Interdictors
    22761,  # Recon Ships
    23950,  # Command Ships
    28609,  # Heavy Interdiction Cruisers
}
# Amarr, Caldari, Gallente, Minmatar, Precursor
DREADNOUGHTS = {20525, 20530, 20531, 20532, 52997}
# Amarr, Caldari, Gallente, Minmatar. Force auxiliaries use the same skill.
CARRIERS = {24311, 24312, 24313, 24314}
FIGHTERS = {23069}
TACTICAL_LOGISTICS_RECONFIGURATION = {27906}  # the FAX's Triage module
# Amarr, Caldari, Gallente, Minmatar, ORE
FREIGHTERS = {20524, 20526, 20527, 20528, 34327}
JUMP_FREIGHTERS = {29029}
EXHUMERS = {22551}
ADVANCED_INDUSTRY = {3388}
ADVANCED_MASS_PRODUCTION = {24625}
MASS_REACTIONS = {45748}

# Role (``EveTag.description``) -> the ways a character's skills earn it.
# Levels were picked against the roles pilots had set themselves; the numbers
# are in docs/eveonline/character-roles.md.
ROLE_SKILLS: dict[str, list[SkillRule]] = {
    "dps": [[(T2_MEDIUM_WEAPONS | T2_LARGE_WEAPONS, 3)]],
    "logistics": [[(LOGISTICS_HULLS, 4)]],
    "support": [[(SUPPORT_HULLS, 5)]],
    "dread": [[(DREADNOUGHTS, 3)]],
    "carrier": [[(CARRIERS, 3), (FIGHTERS, 4)]],
    "fax": [[(CARRIERS, 3), (TACTICAL_LOGISTICS_RECONFIGURATION, 4)]],
    "hauler": [[(FREIGHTERS, 3)], [(JUMP_FREIGHTERS, 1)]],
    "industry": [
        [(EXHUMERS, 1)],
        [(ADVANCED_INDUSTRY, 4)],
        [(ADVANCED_MASS_PRODUCTION, 1)],
        [(MASS_REACTIONS, 3)],
    ],
}


def roles_for_skills(levels: Mapping[int, int]) -> set[str]:
    """The roles (``EveTag.description``) these skill levels earn."""
    return {
        role
        for role, rules in ROLE_SKILLS.items()
        if any(
            all(
                any(levels.get(skill_id, 0) >= level for skill_id in skill_ids)
                for skill_ids, level in rule
            )
            for rule in rules
        )
    }


def fill_roles_from_skills(
    character: EveCharacter, skills: Iterable[EveCharacterSkill]
) -> bool:
    """Give a character with no roles the ones its skills earn.

    True when roles were added. A character whose skills earn none is tried
    again on the next sync.
    """
    if character.roles_set_by != EveCharacter.RolesSetBy.NOBODY:
        return False
    earned = roles_for_skills({s.skill_id: s.skill_level for s in skills})
    if not earned:
        return False
    with transaction.atomic():
        # The pilot may be setting roles right now: whoever has the row wins.
        locked = EveCharacter.objects.select_for_update().get(pk=character.pk)
        if (
            locked.roles_set_by != EveCharacter.RolesSetBy.NOBODY
            or EveCharacterTag.objects.filter(character=locked).exists()
        ):
            return False
        tags = list(EveTag.objects.filter(description__in=earned))
        if not tags:
            return False
        EveCharacterTag.objects.bulk_create(
            EveCharacterTag(character=locked, tag=tag) for tag in tags
        )
        locked.roles_set_by = EveCharacter.RolesSetBy.SKILLS
        locked.save(update_fields=["roles_set_by", "updated_at"])
    return True


def set_roles_by_hand(
    character: EveCharacter,
    *,
    add: Iterable[int] = (),
    remove: Iterable[int] | None = (),
) -> None:
    """Add and remove roles for a person; ``remove=None`` clears the rest.

    From here on the roles are the person's, not filled in from skills.
    """
    add = set(add)
    with transaction.atomic():
        locked = EveCharacter.objects.select_for_update().get(pk=character.pk)
        dropped = EveCharacterTag.objects.filter(character=locked).exclude(
            tag_id__in=add
        )
        if remove is not None:
            dropped = dropped.filter(tag_id__in=remove)
        dropped.delete()
        for tag_id in add:
            EveCharacterTag.objects.get_or_create(
                character=locked, tag_id=tag_id
            )
        if locked.roles_set_by != EveCharacter.RolesSetBy.PERSON:
            locked.roles_set_by = EveCharacter.RolesSetBy.PERSON
            locked.save(update_fields=["roles_set_by", "updated_at"])
