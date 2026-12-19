"""What a corporation's recruiters see about an applicant's characters:
each character's age, skill points, standings, security status and cyno
capabilities, the person's kills and losses over the last 90 days (with
weekly activity, gang-size split, top space and active timezone), the main's
latest militia and Minmatar Fleet stints, and application thread metadata.

Every query is keyed by the applicant's character ids, so the count stays
the same however many alts they have. Applicants are synced once, when they
add a character (docs/architecture/character-sync.md), so the figures carry
the time their killmails were last fetched.
"""

from datetime import datetime, timedelta, timezone as dt_timezone
from typing import Any, Optional

from django.utils import timezone

from alliance.helpers.trial_report import (
    WINDOW_DAYS,
    kill_breakdown,
    type_name,
)
from applications.requirements.evaluate import (
    character_first_seen,
    character_skill_points,
)
from discord.forum_threads import discord_thread_url
from eveonline.character_sync import KILLMAILS
from eveonline.constants import (
    AMARR_FACTION_ID,
    CALDARI_FACTION_ID,
    FL33T_MEMBER_ALLIANCE_IDS,
    GALLENTE_FACTION_ID,
    MINMATAR_FACTION_ID,
)
from eveonline.helpers.characters.identity import (
    owned_by_q,
    primary_character_for_user,
)
from eveonline.models import (
    EveCharacter,
    EveCharacterCorporationHistory,
    EveCharacterSkill,
)
from eveonline.models.character_sync import EveCharacterSyncState
from industry.helpers.loyalty_store import (
    AMARR_MILITIA_CORPORATION_ID,
    CALDARI_MILITIA_CORPORATION_ID,
    GALLENTE_MILITIA_CORPORATION_ID,
    MINMATAR_MILITIA_CORPORATION_ID,
)
from timezones.brackets import PRIME, bracket_for
from timezones.inference import CONFIDENT as TZ_CONFIDENT
from timezones.inference import assess as assess_timezone
from timezones.services import timezone_for, timezone_tag

CORP_HISTORY_WINDOW_DAYS = 365
POCHVEN_REGION_ID = 10_000_070
WORMHOLE_SYSTEM_ID_MIN = 31_000_000
TZ_WINDOW_HOURS = 4
MIN_TZ_EVENTS = 2
MIN_TZ_BRACKET_EVENTS = 5
# Systems that round to 0.5 or above are high security.
HIGHSEC_SECURITY_THRESHOLD = 0.45

_FACTION_CODES = {
    AMARR_FACTION_ID: "amarr_militia",
    MINMATAR_FACTION_ID: "minmatar_militia",
    CALDARI_FACTION_ID: "caldari_militia",
    GALLENTE_FACTION_ID: "gallente_militia",
}
# The militias' own NPC corporations: an old stint there often has no
# faction stored with it.
_MILITIA_CORPORATION_CODES = {
    CALDARI_MILITIA_CORPORATION_ID: "caldari_militia",
    GALLENTE_MILITIA_CORPORATION_ID: "gallente_militia",
}

_SKILL_CYNOSURAL_FIELD_THEORY = 21603
_SKILL_CLOAKING = 11579
_SKILL_COVERT_OPS = 12093
# Transport Ships unlocks Blockade Runners, which can fit Covert Cynosural Field Generators.
_SKILL_TRANSPORT_SHIPS = 19719
_SKILL_RECON_SHIPS = 22761
_SKILL_BLACK_OPS = 28656
_SKILL_AMARR_STRATEGIC_CRUISER = 30650
_SKILL_CALDARI_STRATEGIC_CRUISER = 30651
_SKILL_GALLENTE_STRATEGIC_CRUISER = 30652
_SKILL_MINMATAR_STRATEGIC_CRUISER = 30653
_SKILL_EXPEDITION_FRIGATES = 33856

_HARD_CYNO_HULL_SKILLS = frozenset(
    (
        _SKILL_RECON_SHIPS,
        _SKILL_BLACK_OPS,
    )
)
_COVERT_CYNO_HULL_SKILLS = frozenset(
    (
        _SKILL_COVERT_OPS,
        _SKILL_TRANSPORT_SHIPS,
        _SKILL_RECON_SHIPS,
        _SKILL_BLACK_OPS,
        _SKILL_EXPEDITION_FRIGATES,
        _SKILL_AMARR_STRATEGIC_CRUISER,
        _SKILL_CALDARI_STRATEGIC_CRUISER,
        _SKILL_GALLENTE_STRATEGIC_CRUISER,
        _SKILL_MINMATAR_STRATEGIC_CRUISER,
    )
)
_CYNO_SKILL_IDS = (
    frozenset((_SKILL_CYNOSURAL_FIELD_THEORY, _SKILL_CLOAKING))
    | _HARD_CYNO_HULL_SKILLS
    | _COVERT_CYNO_HULL_SKILLS
)


def applicant_characters(user):
    """The applicant's characters, using the repo's ownership rule
    (EveCharacter.user, falling back to token__user when user is unset)."""
    return EveCharacter.objects.filter(owned_by_q(user.id))


def _space_summary(solar_system_id: Optional[int]) -> Optional[dict[str, Any]]:
    if not solar_system_id:
        return None
    from eveuniverse.models import (  # pylint: disable=import-outside-toplevel
        EveSolarSystem,
    )

    row = (
        EveSolarSystem.objects.filter(id=solar_system_id)
        .values_list(
            "security_status",
            "eve_constellation__eve_region_id",
            "eve_constellation__eve_region__name",
        )
        .first()
    )
    if row is None:
        return None
    security_status, region_id, region_name = row
    if region_id == POCHVEN_REGION_ID:
        return {"region_name": None, "space_type": "pochven"}
    if solar_system_id >= WORMHOLE_SYSTEM_ID_MIN:
        space = "wormhole"
    elif security_status >= HIGHSEC_SECURITY_THRESHOLD:
        space = "highsec"
    elif security_status > 0.0:
        space = "lowsec"
    else:
        space = "nullsec"
    return {"region_name": region_name or None, "space_type": space}


def _active_tz(event_times: list[datetime]) -> Optional[dict[str, Any]]:
    if len(event_times) < MIN_TZ_EVENTS:
        return None
    hour_counts = [0] * 24
    for event_time in event_times:
        hour_counts[event_time.astimezone(dt_timezone.utc).hour] += 1
    best_start = max(
        range(24),
        key=lambda start: sum(
            hour_counts[(start + offset) % 24]
            for offset in range(TZ_WINDOW_HOURS)
        ),
    )
    end_hour = (best_start + TZ_WINDOW_HOURS) % 24
    bracket: Optional[str] = None
    if len(event_times) >= MIN_TZ_BRACKET_EVENTS:
        assessment = assess_timezone(event_times)
        confident = (
            assessment.inferred_confidence is None
            or assessment.inferred_confidence >= TZ_CONFIDENT
        )
        if assessment.home and confident:
            bracket = bracket_for(assessment.home, PRIME).code
    return {
        "start_hour": best_start,
        "end_hour": end_hour,
        "bracket": bracket,
    }


def _cyno_capabilities(pks: list[int]) -> dict[int, list[str]]:
    if not pks:
        return {}
    by_char: dict[int, dict[int, int]] = {}
    rows = EveCharacterSkill.objects.filter(
        character_id__in=pks,
        skill_id__in=_CYNO_SKILL_IDS,
        skill_level__gte=1,
    ).values_list("character_id", "skill_id", "skill_level")
    for char_pk, skill_id, level in rows:
        by_char.setdefault(char_pk, {})[skill_id] = level

    result: dict[int, list[str]] = {}
    for char_pk, skills in by_char.items():
        cft = skills.get(_SKILL_CYNOSURAL_FIELD_THEORY, 0)
        if cft < 1:
            continue
        tags: list[str] = []
        if any(sid in skills for sid in _HARD_CYNO_HULL_SKILLS):
            tags.append("hard")
        if (
            cft >= 5
            and skills.get(_SKILL_CLOAKING, 0) >= 4
            and any(sid in skills for sid in _COVERT_CYNO_HULL_SKILLS)
        ):
            tags.append("covert")
        if not tags:
            tags.append("indy")
        result[char_pk] = tags
    return result


def _corp_faction_code(
    corporation_id: int,
    alliance_id: Optional[int],
    faction_id: Optional[int],
) -> Optional[str]:
    if (
        faction_id == AMARR_FACTION_ID
        or corporation_id == AMARR_MILITIA_CORPORATION_ID
    ):
        return "amarr_militia"
    if alliance_id in FL33T_MEMBER_ALLIANCE_IDS:
        return "minmatar_fleet"
    if (
        faction_id == MINMATAR_FACTION_ID
        or corporation_id == MINMATAR_MILITIA_CORPORATION_ID
    ):
        return "minmatar_militia"
    if faction_id in _FACTION_CODES:
        return _FACTION_CODES[faction_id]
    return _MILITIA_CORPORATION_CODES.get(corporation_id)


def _latest_stint(
    stints: list[dict[str, Any]], *codes: str
) -> Optional[dict[str, Any]]:
    """The newest stint whose faction code is one of codes (stints are
    newest first)."""
    return next(
        (stint for stint in stints if stint["faction_code"] in codes), None
    )


def _corp_history(
    main: Optional[EveCharacter],
    now: datetime,
) -> dict[str, Any]:
    """Over the main's whole stored history: how many corps they were in over
    the last 12 months, and their latest militia and Minmatar Fleet stints."""
    summary: dict[str, Any] = {
        "corp_history_12m_count": 0,
        "corp_history_synced_at": (
            main.corporation_history_synced_at if main else None
        ),
        "militia_stint": None,
        "fleet_stint": None,
    }
    if main is None:
        return summary
    rows = list(
        EveCharacterCorporationHistory.objects.filter(character=main)
        .order_by("-start_date", "-record_id")
        .values("corporation_id", "alliance_id", "faction_id", "start_date")
    )
    cutoff_12m = now - timedelta(days=CORP_HISTORY_WINDOW_DAYS)
    stints: list[dict[str, Any]] = []
    for index, row in enumerate(rows):
        end_date = rows[index - 1]["start_date"] if index > 0 else None
        if end_date is None or end_date >= cutoff_12m:
            summary["corp_history_12m_count"] += 1
        stints.append(
            {
                "faction_code": _corp_faction_code(
                    row["corporation_id"],
                    row["alliance_id"],
                    row["faction_id"],
                ),
                "corporation_id": row["corporation_id"],
                "start_date": row["start_date"],
                "end_date": end_date,
            }
        )
    # Amarr militia matters most to a recruiter, so it wins over a more
    # recent stint in another militia.
    summary["militia_stint"] = _latest_stint(
        stints, "amarr_militia"
    ) or _latest_stint(stints, *_FACTION_CODES.values())
    summary["fleet_stint"] = _latest_stint(stints, "minmatar_fleet")
    return summary


def applicant_activity(
    user,
    days: int = WINDOW_DAYS,
    application=None,
) -> dict[str, Any]:
    """Per character, main first: name, age, skill points, standings and sec;
    for the person: kills, losses, gang-size split, weekly activity, most flown
    hull, top space, active TZ, last activity, when kills were fetched, the
    main's corporation history summary, and application metadata."""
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
    skill_points = character_skill_points(pks)
    born = character_first_seen(pks)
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
    if any(character.esi_suspended for character in characters):
        sync_warning = "token_suspended"
    elif characters and synced_at is None:
        sync_warning = "unsynced"
    else:
        sync_warning = None

    now = timezone.now()
    corp_history = _corp_history(main, now)
    cyno_map = _cyno_capabilities(pks)
    thread_url = (
        discord_thread_url(application.discord_thread_id)
        if application is not None
        else None
    )
    transferred_at = (
        application.transferred_at if application is not None else None
    )
    nudges_paused_until = (
        application.nudges_paused_until
        if application is not None
        and application.nudges_paused_until
        and application.nudges_paused_until > now
        else None
    )
    top_ship_type_id = breakdown["top_ship_type_id"]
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
                "minmatar_standing": character.minmatar_standing,
                "security_status": character.security_status,
                "cyno_types": cyno_map.get(character.pk, []),
            }
            for character in characters
        ],
        "kills": breakdown["solo"]
        + breakdown["small_gang"]
        + breakdown["fleet"],
        "solo": breakdown["solo"],
        "small_gang": breakdown["small_gang"],
        "fleet": breakdown["fleet"],
        "losses": breakdown["losses"],
        "top_ship_type_id": top_ship_type_id,
        "top_ship_name": type_name(top_ship_type_id),
        "top_space": _space_summary(breakdown["top_solar_system_id"]),
        "timezone": timezone_tag(timezone_for(user.id)),
        "active_tz": _active_tz(breakdown["event_times"]),
        "weekly_activity": breakdown["weekly"],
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
        "sync_warning": sync_warning,
        **corp_history,
        "discord_thread_url": thread_url,
        "transferred_at": transferred_at,
        "nudges_paused_until": nudges_paused_until,
    }
