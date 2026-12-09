"""What a recruiter and the applicant see about the applicant's characters:
each character's age and skill points, and the person's kills and losses
over the last 90 days.

Every query is keyed by the applicant's character ids, so the count stays
the same however many alts they have. Applicants are synced once, when they
add a character (docs/architecture/character-sync.md), so the figures carry
the time their killmails were last fetched.
"""

from typing import Any

from django.utils import timezone

from alliance.helpers.trial_report import (
    WINDOW_DAYS,
    _type_name,
    kill_breakdown,
)
from applications.requirements.evaluate import _first_seen, _skill_points
from eveonline.character_sync import KILLMAILS
from eveonline.helpers.characters.identity import primary_character_for_user
from eveonline.models import EveCharacter
from eveonline.models.character_sync import EveCharacterSyncState


def applicant_characters(user):
    """The applicant's characters, as the application detail lists them:
    those added with an ESI token."""
    return EveCharacter.objects.filter(token__user=user)


def applicant_activity(user, days: int = WINDOW_DAYS) -> dict[str, Any]:
    """Per character, main first: name, age and skill points; for the
    person: kills, losses, most flown hull, last activity and when kills
    were fetched."""
    # As the application page lists them: the main (the pilot's profile),
    # then the detail's characters without it.
    main = primary_character_for_user(user)
    characters = ([main] if main else []) + [
        character
        for character in applicant_characters(user)
        if not (main and character.pk == main.pk)
    ]
    pks = [character.pk for character in characters]
    breakdown = kill_breakdown(characters, days)
    skill_points = _skill_points(pks)
    born = _first_seen(pks)
    # The oldest fetch, when every character has one: every figure is at
    # least this fresh. Unknown when any character was never fetched.
    fetched = list(
        EveCharacterSyncState.objects.filter(
            character__in=pks, section=KILLMAILS
        ).values_list("synced_at", flat=True)
    )
    synced_at = (
        min(fetched)
        if pks and len(fetched) == len(pks) and None not in fetched
        else None
    )
    now = timezone.now()
    return {
        "characters": [
            {
                "character_id": character.character_id,
                "character_name": character.character_name,
                "is_main": bool(main and character.pk == main.pk),
                "days_old": (
                    (now - born[character.pk]).days
                    if born.get(character.pk)
                    else None
                ),
                "skill_points": skill_points.get(character.pk),
            }
            for character in characters
        ],
        "kills": breakdown["solo"]
        + breakdown["small_gang"]
        + breakdown["fleet"],
        "losses": breakdown["losses"],
        "top_ship_name": _type_name(breakdown["top_ship_type_id"]),
        "last_active_at": max(
            (
                at
                for at in (
                    breakdown["last_kill_at"],
                    breakdown["last_loss_at"],
                )
                if at
            ),
            default=None,
        ),
        "synced_at": synced_at,
    }
