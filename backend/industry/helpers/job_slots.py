"""Who starts a stage's jobs: the pilot's characters by job slots, and how
long everything takes. Slots already in use by other jobs aren't known."""

from __future__ import annotations

import heapq
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from eveonline.models import EveCharacter, EveCharacterSkill
from industry.helpers.build_work import BUILD, INVENT, REACT

INDUSTRY = 3380
MASS_PRODUCTION = 3387
ADVANCED_MASS_PRODUCTION = 24625
SCIENCE = 3402
LABORATORY_OPERATION = 3406
ADVANCED_LABORATORY_OPERATION = 24624
REACTIONS = 45746
MASS_REACTIONS = 45748
ADVANCED_MASS_REACTIONS = 45749

# Stage -> the skill it takes, and the two that add a slot per level.
SLOT_SKILLS = {
    INVENT: (SCIENCE, LABORATORY_OPERATION, ADVANCED_LABORATORY_OPERATION),
    REACT: (REACTIONS, MASS_REACTIONS, ADVANCED_MASS_REACTIONS),
    BUILD: (INDUSTRY, MASS_PRODUCTION, ADVANCED_MASS_PRODUCTION),
}
# A character with both slot skills at 4 and 5, for a pilot whose skills we
# don't have.
ASSUMED_SLOTS = 10


@dataclass
class Worker:
    """A character, or None for the pilot whoever they use."""

    character_id: Optional[int]
    name: str
    slots: int


@dataclass
class Share:
    worker: Worker
    jobs: List[dict] = field(default_factory=list)
    seconds: int = 0

    @property
    def job_count(self) -> int:
        return sum(row["jobs"] for row in self.jobs)


def workers(user) -> Dict[str, List[Worker]]:
    """The pilot's characters that can start each stage's jobs, most slots
    first; one nameless worker when we know of none."""
    wanted = {skill for skills in SLOT_SKILLS.values() for skill in skills}
    characters = EveCharacter.objects.filter(user=user, esi_deleted=False)
    levels: Dict[int, Dict[int, int]] = defaultdict(dict)
    for pk, skill_id, level in EveCharacterSkill.objects.filter(
        character__in=characters, skill_id__in=wanted
    ).values_list("character_id", "skill_id", "skill_level"):
        levels[pk][skill_id] = level
    found: Dict[str, List[Worker]] = {}
    for kind, (gate, *extra) in SLOT_SKILLS.items():
        able = [
            Worker(
                character.character_id,
                character.character_name,
                1 + sum(levels[character.pk].get(skill, 0) for skill in extra),
            )
            for character in characters
            if levels[character.pk].get(gate, 0) > 0
        ]
        able.sort(key=lambda worker: (-worker.slots, worker.name))
        found[kind] = able or [Worker(None, "", ASSUMED_SLOTS)]
    return found


def _split(count: int, able: List[Worker]) -> List[int]:
    """How many of ``count`` jobs each worker starts: every slot as often as
    the others, and what is left over to the first workers."""
    rounds, left = divmod(count, sum(worker.slots for worker in able))
    split = []
    for worker in able:
        extra = min(left, worker.slots)
        left -= extra
        split.append(rounds * worker.slots + extra)
    return split


def _seconds(jobs: List[dict], slots: int) -> int:
    """Until the last job ends, when the longest start first and each next one
    goes in the slot that is free first."""
    busy = [0] * slots
    for row in sorted(jobs, key=lambda row: -row["seconds"]):
        rounds, left = divmod(row["jobs"], slots)
        busy = [until + rounds * row["seconds"] for until in busy]
        heapq.heapify(busy)
        for _ in range(left):
            heapq.heapreplace(busy, busy[0] + row["seconds"])
    return max(busy)


def share_jobs(jobs: List[dict], able: List[Worker]) -> List[Share]:
    """The jobs split over the characters: each fills its slots before the
    next one starts. More jobs than slots go round again. Rows of an earlier
    activity (copying before inventing) finish first."""
    shares = [Share(worker) for worker in able]
    for activity in dict.fromkeys(row["activity_id"] for row in jobs):
        rows = [dict(row) for row in jobs if row["activity_id"] == activity]
        split = _split(sum(row["jobs"] for row in rows), able)
        for share, left in zip(shares, split):
            own = []
            for row in rows:
                count = min(left, row["jobs"])
                if not count:
                    continue
                row["jobs"] -= count
                left -= count
                own.append({**row, "jobs": count})
            share.jobs += own
            share.seconds += _seconds(own, share.worker.slots)
    return [share for share in shares if share.jobs]


def stage_seconds(jobs: List[dict], able: List[Worker]) -> int:
    return max((share.seconds for share in share_jobs(jobs, able)), default=0)
