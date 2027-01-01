"""Members who are probably dual citizens and aren't flagged yet, with why.

It only suggests: a leader decides (docs/dual-citizens.md).
"""

import re
from dataclasses import dataclass

from django.db.models import Max

from applications.models import EveCorporationApplication
from dual_citizens.helpers import active_flags, suggested_characters
from dual_citizens.models import DualCitizenFlag
from eveonline.helpers.characters.identity import (
    primary_characters_for_users,
)
from eveonline.models import EveAlliance, EveCharacter, EveCorporation

# What the application asked before it had its own question. People can have
# answered it long before the flag existed.
_SAID_YES = re.compile(
    r"^- Member of another alliance: Yes(?: \((.*)\))?\s*$", re.MULTILINE
)


@dataclass
class LikelyDualCitizen:
    """The character names the pilot among the corporation's members."""

    character_id: int
    character_name: str
    # Their character in another group, if it is on their account.
    other: EveCharacter | None
    other_group: str
    said_yes: bool
    # What they wrote as their other alliance.
    they_wrote: str

    @property
    def why(self) -> list[str]:
        reasons = []
        if self.other:
            reasons.append(
                f"{self.other.character_name} on their account is in "
                f"{self.other_group}."
            )
        if self.said_yes:
            reasons.append(
                "Said yes on their application."
                if self.other
                else "Said yes on their application, but has no character in "
                "another group."
            )
        return reasons


def likely_dual_citizens(
    corporation: EveCorporation, *, leave_out: int
) -> list[LikelyDualCitizen]:
    """By name, without whoever is flagged, whoever a leader said isn't one,
    and ``leave_out``: nobody flags themselves."""
    members: dict[int, EveCharacter] = {}
    for character in (
        EveCharacter.objects.filter(
            corporation_id=corporation.corporation_id, user__isnull=False
        )
        .exclude(user_id=leave_out)
        .order_by("character_name")
    ):
        members.setdefault(character.user_id, character)
    decided = set(active_flags(members)) | set(
        DualCitizenFlag.objects.filter(
            user_id__in=members, ending=DualCitizenFlag.Ending.REMOVED
        ).values_list("user_id", flat=True)
    )
    open_ids = set(members) - decided
    others = suggested_characters(open_ids)
    answers = _said_yes(open_ids, corporation)
    groups = _group_names(others.values())
    mains = primary_characters_for_users(open_ids)
    found = []
    for user_id in open_ids & (set(others) | set(answers)):
        named = members[user_id]
        main = mains.get(user_id)
        if main and main.corporation_id == corporation.corporation_id:
            named = main
        other = others.get(user_id)
        found.append(
            LikelyDualCitizen(
                character_id=named.character_id,
                character_name=named.character_name,
                other=other,
                other_group=groups[other.pk] if other else "",
                said_yes=user_id in answers,
                they_wrote=answers.get(user_id, ""),
            )
        )
    return sorted(found, key=lambda pilot: pilot.character_name.lower())


def _said_yes(
    user_ids: set[int], corporation: EveCorporation
) -> dict[int, str]:
    """Pilots whose last application says yes, and the alliance they wrote,
    if they wrote it to this corporation: others don't read it on the site.

    Today's form asks its own question, and a yes there flags them. So only
    the last application counts, and not one older than a flag that ended."""
    last = {
        application.user_id: application
        for application in EveCorporationApplication.objects.filter(
            user_id__in=user_ids
        ).order_by("created_at", "pk")
    }
    settled = dict(
        DualCitizenFlag.objects.filter(
            user_id__in=user_ids, ended_at__isnull=False
        )
        .values("user_id")
        .annotate(at=Max("ended_at"))
        .values_list("user_id", "at")
    )
    answers = {}
    for user_id, application in last.items():
        if user_id in settled and application.created_at < settled[user_id]:
            continue
        match = _SAID_YES.search(application.description)
        if match:
            ours = application.corporation_id == corporation.corporation_id
            answers[user_id] = (match.group(1) or "") if ours else ""
    return answers


def _group_names(characters) -> dict[int, str]:
    """Character primary key to the alliance it is in, or its corporation."""
    characters = list(characters)
    alliances = dict(
        EveAlliance.objects.filter(
            alliance_id__in=[c.alliance_id for c in characters]
        ).values_list("alliance_id", "name")
    )
    corporations = dict(
        EveCorporation.objects.filter(
            corporation_id__in=[c.corporation_id for c in characters]
        ).values_list("corporation_id", "name")
    )
    return {
        c.pk: alliances.get(c.alliance_id)
        or corporations.get(c.corporation_id)
        or "another group"
        for c in characters
    }
