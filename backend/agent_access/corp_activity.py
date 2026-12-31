"""Who is quiet and who is flying in a corporation the alliance health review
doesn't cover, for its leaders' assistants (#4103).

The rule is the Members tab's (frontend/app/src/helpers/corporations/detail.ts,
`corporation_member_in_view`): keep the two in step. Read only: it shows the
status a pilot has (one whose main is in an Alliance corporation may be on
trial or On Leave) and changes none.
"""

from __future__ import annotations

from datetime import date

from django.utils import timezone

from eveonline.endpoints.corporations.get_corp_member_details import (
    member_rows,
)
from eveonline.helpers.corporations.stats_cache import corporation_stats
from eveonline.models import EveCorporation

from . import site_calls
from .corp_tools import review_covers

FLYING_MIN_FLEETS = 3
FLYING_MIN_MINING_DAYS = 3
FLYING_MIN_MINING_FLEETS = 3
NEW_MEMBER_DAYS = 90
ANSWER_CHARS = 40_000


def _people(rows) -> list[list]:
    """The linked members' rows, one list per person."""
    people: dict = {}
    for row in rows:
        key = row.primary_character_id or row.user_name
        if key:
            people.setdefault(key, []).append(row)
    return list(people.values())


def _most(rows, field: str) -> int | None:
    """A figure the site repeats on each of a person's characters."""
    values = [getattr(r, field) for r in rows]
    return max((v for v in values if v is not None), default=None)


def _person(rows, focus: str) -> dict:
    fleets = _most(rows, "person_fleets_90d")
    if fleets is None:
        fleets = sum(r.fleets_90d for r in rows)
    joined = min(
        (r.corp_joined_at for r in rows if r.corp_joined_at), default=None
    )
    person = {
        "pilot": next(
            (
                r.primary_character_name
                for r in rows
                if r.primary_character_name
            ),
            rows[0].character_name,
        ),
        "fleets_90d": fleets,
        "mining_days_90d": _most(rows, "mining_days_90d"),
        "mining_fleets_90d": _most(rows, "mining_fleets_90d"),
        "last_active_at": max(
            (r.last_active_at for r in rows if r.last_active_at), default=None
        ),
        "joined": joined[:10] if joined else None,
    }
    here = {r.character_id: r.character_name for r in rows}
    main_id = rows[0].primary_character_id
    if main_id and main_id not in here:
        person["character"] = min(here.values(), key=str.casefold)
    status = next(
        (r.community_status for r in rows if r.community_status), None
    )
    if status:
        person["community_status"] = status
    if not any(r.mining_scope for r in rows) and focus != "pvp":
        person["mining_not_shared"] = True
    if joined:
        days = (timezone.now().date() - date.fromisoformat(joined[:10])).days
        if days <= NEW_MEMBER_DAYS:
            person["new"] = True
    return person


def _flying(person: dict, focus: str) -> bool:
    fleets = person["fleets_90d"] >= FLYING_MIN_FLEETS
    mining = (person["mining_days_90d"] or 0) >= FLYING_MIN_MINING_DAYS or (
        person["mining_fleets_90d"] or 0
    ) >= FLYING_MIN_MINING_FLEETS
    return {"mining": mining, "both": fleets or mining}.get(focus, fleets)


def _quiet(person: dict, focus: str) -> bool:
    fleets = person["fleets_90d"] == 0
    # Unknown mining (no figures yet) is not the same as none.
    mining = person["mining_days_90d"] == 0 and not person["mining_fleets_90d"]
    return {"mining": mining, "both": fleets and mining}.get(focus, fleets)


def activity_review(user, corporation: EveCorporation) -> dict:
    ref = {
        "corporation_id": corporation.corporation_id,
        "name": corporation.name,
    }
    if review_covers(corporation):
        return {
            "corporation": ref,
            "note": "The alliance health review covers this corporation: "
            "use corp_trial_tasks and corp_leave_tasks.",
        }
    if not corporation_stats(corporation.corporation_id):
        # Everyone would read as quiet.
        return {
            "corporation": ref,
            "note": "The activity figures are not worked out yet. Ask again "
            "in a few minutes.",
        }
    focus = corporation.activity_focus
    rows = member_rows(user, corporation)
    people = [_person(group, focus) for group in _people(rows)]
    lists = {
        "quiet": sorted(
            (p for p in people if _quiet(p, focus)),
            key=lambda p: (p["last_active_at"] or "", p["pilot"].casefold()),
        ),
        "active": sorted(
            (p for p in people if _flying(p, focus)),
            key=lambda p: p["pilot"].casefold(),
        ),
    }
    counts = {name: len(found) for name, found in lists.items()}
    lists, cut = site_calls.cut_to_fit(lists, ANSWER_CHARS)
    return {
        "corporation": ref,
        "counts": focus,
        "members": len(people),
        "quiet_count": counts["quiet"],
        "active_count": counts["active"],
        "not_registered": sum(
            1 for r in rows if not (r.user_name or r.characters_hidden)
        ),
        **(
            {
                "mining_unknown_count": sum(
                    1 for p in people if p["mining_days_90d"] is None
                )
            }
            if focus != "pvp"
            else {}
        ),
        **lists,
        **({"cut": cut} if cut else {}),
        "note": "By the Members tab's rule, over the last 90 days. Nothing "
        "changes anyone's status or access.",
    }
