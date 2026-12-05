import json
import logging
from collections import defaultdict
from typing import List

import pydantic
from eveonline.client import EsiClient

from eveonline.models import (
    EveCharacter,
    EveCharacterSkill,
    EveCharacterSkillset,
    EveSkillset,
)

logger = logging.getLogger(__name__)


class EveCharacterSkillResponse(pydantic.BaseModel):
    skill_id: int
    skill_name: str
    skillpoints_in_skill: int
    trained_skill_level: int


def upsert_character_skills(character_id: int) -> bool:
    """Populate skills from eve and save them to the character.

    Returns True when a skill was added or changed level. Reads the stored
    skills once and writes only the rows that changed.
    """
    logger.debug("Upserting skills for character %s", character_id)
    character = EveCharacter.objects.get(character_id=character_id)
    response = EsiClient(character).get_character_skills()
    if not response.success():
        log = (
            logger.warning
            if response.response_code in (902, 904, 905, 906)
            else logger.error
        )
        log(
            "Error %s getting skills for %s",
            response.error_text(),
            character.summary(),
        )
        return False
    stored = defaultdict(list)
    for row in EveCharacterSkill.objects.filter(character=character).order_by(
        "-skill_points"
    ):
        stored[row.skill_id].append(row)
    changed = False
    for skill in response.results():
        rows = stored.get(skill["skill_id"], [])
        changed = upsert_character_skill(character, skill, rows) or changed
    return changed


def upsert_character_skill(
    character: EveCharacter,
    esi_skill,
    stored: list[EveCharacterSkill] | None = None,
) -> bool:
    """Save one skill. True when it is new or its trained level changed.

    ``stored`` is the character's rows for this skill, most skill points
    first; it is read from the database when not given.
    """
    if stored is None:
        stored = list(
            EveCharacterSkill.objects.filter(
                character=character, skill_id=esi_skill["skill_id"]
            ).order_by("-skill_points")
        )
    points = esi_skill["skillpoints_in_skill"]
    level = esi_skill["trained_skill_level"]
    if not stored:
        skill_type = EsiClient(None).get_eve_type(esi_skill["skill_id"])
        EveCharacterSkill.objects.create(
            character=character,
            skill_id=esi_skill["skill_id"],
            skill_name=skill_type.name,
            skill_points=points,
            skill_level=level,
        )
        return True
    skill = stored[0]
    changed = skill.skill_level != level
    if changed or skill.skill_points != points:
        skill.skill_points = points
        skill.skill_level = level
        skill.save()
    if len(stored) > 1:
        logger.error(
            "Duplicate skill %d for character %d, deleting one",
            esi_skill["skill_id"],
            character.character_id,
        )
        stored[-1].delete()
    return changed


def compare_skills_to_skillset(
    character_id: int,
    skillset: EveSkillset,
    character_skills: list[EveCharacterSkill] | None = None,
):
    """Compare a character's skills to a skillset.

    Pass ``character_skills`` to compare several skillsets against one read.
    """
    if character_skills is None:
        character_skills = EveCharacterSkill.objects.filter(
            character__character_id=character_id
        )
    skills: List[EveCharacterSkillResponse] = []
    for skill in character_skills:
        skills.append(
            EveCharacterSkillResponse(
                skill_id=skill.skill_id,
                skill_name=skill.skill_name,
                skillpoints_in_skill=skill.skill_points,
                trained_skill_level=skill.skill_level,
            )
        )
    skillset_lookup = {}
    for skill in skillset.skills.split("\n"):
        skill = skill.strip()
        skillset_lookup[skill] = True
    hydrated_skills = {}
    for skill in skills:
        hydrated_skills[skill.skill_name] = skill.model_dump()
    missing_skills = []
    player_skill_count = 0
    total_skill_count = 0
    for skill in skillset_lookup:
        logger.debug("Checking skill %s", skill)
        skill_name = skill[:-1].strip()
        skill_level = int(skill[-1])
        if skill_name not in hydrated_skills:
            missing_skills.append(skill)
            total_skill_count += skill_level * 12
        else:
            logger.debug(
                "Player has skill %s at level %s",
                skill_name,
                hydrated_skills[skill_name]["trained_skill_level"],
            )
            if (
                hydrated_skills[skill_name]["trained_skill_level"]
                < skill_level
            ):
                missing_skills.append(skill)
                total_skill_count += skill_level * 12
            player_skill_count += skill_level * 12
    if missing_skills:
        progress = player_skill_count / total_skill_count
    else:
        progress = 100
    return missing_skills, int(progress)


def create_eve_character_skillset(
    character_id: int,
    skillset: EveSkillset,
    character: EveCharacter | None = None,
    character_skills: list[EveCharacterSkill] | None = None,
):
    """Create a skillset for a character"""
    logger.debug(
        "Creating skillset for character %s and skillset %s",
        character_id,
        skillset.name,
    )
    if character is None:
        character = EveCharacter.objects.get(character_id=character_id)
    EveCharacterSkillset.objects.filter(
        character=character, eve_skillset=skillset
    ).delete()
    missing_skills, progress = compare_skills_to_skillset(
        character_id, skillset, character_skills
    )
    logger.debug(
        "Character %s has %s missing skills for skillset %s",
        character.character_id,
        len(missing_skills),
        skillset.name,
    )
    return EveCharacterSkillset.objects.create(
        character=character,
        eve_skillset=skillset,
        progress=progress,
        missing_skills=json.dumps(missing_skills),
    )
