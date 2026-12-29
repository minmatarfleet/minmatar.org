import json
import logging
from collections import defaultdict
from typing import Iterable

from eveonline.client import EsiClient
from eveonline.helpers.db_sync import replace_with_bulk_create
from eveonline.models import (
    EveCharacter,
    EveCharacterSkill,
    EveCharacterSkillset,
    EveSkillset,
)

logger = logging.getLogger(__name__)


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


def _levels_by_name(skills: Iterable[EveCharacterSkill]) -> dict[str, int]:
    return {skill.skill_name: skill.skill_level for skill in skills}


def _compare_levels(
    levels: dict[str, int], skillset: EveSkillset
) -> tuple[list[str], int]:
    """(missing skills, progress) of a skillset at these trained levels."""
    missing_skills = []
    player_skill_count = 0
    total_skill_count = 0
    wanted = dict.fromkeys(
        line.strip() for line in skillset.skills.split("\n")
    )
    for skill in wanted:
        skill_level = int(skill[-1])
        trained = levels.get(skill[:-1].strip())
        if trained is None or trained < skill_level:
            missing_skills.append(skill)
            total_skill_count += skill_level * 12
        if trained is not None:
            player_skill_count += skill_level * 12
    if missing_skills:
        progress = player_skill_count / total_skill_count
    else:
        progress = 100
    return missing_skills, int(progress)


def compare_skills_to_skillset(
    character_id: int,
    skillset: EveSkillset,
    character_skills: list[EveCharacterSkill] | None = None,
):
    """Compare a character's skills to a skillset."""
    if character_skills is None:
        character_skills = EveCharacterSkill.objects.filter(
            character__character_id=character_id
        )
    return _compare_levels(_levels_by_name(character_skills), skillset)


def rebuild_character_skillsets(
    character: EveCharacter,
    skillsets: Iterable[EveSkillset],
    character_skills: Iterable[EveCharacterSkill],
) -> int:
    """Replace the character's progress on these skillsets, in one
    transaction: a commit per skillset is a disk flush per skillset."""
    levels = _levels_by_name(character_skills)
    rows = []
    for skillset in skillsets:
        missing_skills, progress = _compare_levels(levels, skillset)
        rows.append(
            EveCharacterSkillset(
                character=character,
                eve_skillset=skillset,
                progress=progress,
                missing_skills=json.dumps(missing_skills),
            )
        )
    return replace_with_bulk_create(
        delete_queryset=EveCharacterSkillset.objects.filter(
            character=character,
            eve_skillset__in=[row.eve_skillset_id for row in rows],
        ),
        instances=rows,
    )
