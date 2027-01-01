"""Corporation tools for the pilot MCP (#3591, phase 2). Read-only.

Who gets them is decided by the gates here, through `pilot.authorize()`:

- Alliance executors (the CEO of FL33T's or BUILD's executor corporation, as
  ESI last said) get the list of member corporations. Their members they see
  for their own corporation only, as on the site.
- CEOs and directors see their own corporation: members, trials, leave and
  applications. A member's row is the Members tab's own (`member_rows`).
- Superusers pass every gate, as they do on the site.

A tool's `corporation_id` is checked against the corporations the pilot may
see on every call. Asking for one they may not see is refused, looks the same
as one that doesn't exist, and counts toward revoking the sign-in.
"""

from __future__ import annotations

from django.utils import timezone

from agent_access import site_calls
from alliance.helpers.hygiene import current_trial_rows
from alliance.helpers.trial_report import latest_payload
from dual_citizens.likely import likely_dual_citizens
from eveonline.endpoints.corporations.get_corp_member_details import (
    member_rows,
)
from eveonline.helpers.alliances import (
    alliance_corporations,
    member_corporations,
)
from eveonline.helpers.characters.identity import (
    primary_characters_for_users,
)
from eveonline.helpers.corporations.applications import (
    outstanding_applications,
)
from eveonline.helpers.corporations.permissions import (
    led_member_corporations,
    user_is_executor_ceo,
)
from eveonline.models import EveCharacter, EveCorporation
from groups.models import UserCommunityStatus

NOT_YOURS = "Not a corporation you can see"

# Under the read tools' cap: some assistant clients set aside an answer of
# about 50,000 characters unread.
MEMBER_ANSWER_CHARS = 40_000
# A member's row unless the full one is asked for.
SHORT_MEMBER_FIELDS = (
    "character_id",
    "character_name",
    "primary_character_name",
    "community_status",
    "corp_joined_at",
    "last_active_at",
    "fleets_90d",
    "kills_90d",
    "voice_hours_90d",
    "timezone",
    "registered",
    "needs_readd",
    "esi_suspended",
    "trial_ready",
    "characters_hidden",
    "hidden_character_count",
)

TRIAL_TASKS = {
    "approve": "Ready to promote to active (Members tab, Promote)",
    "nudge": "Check in: activity has dropped",
    "fail": "Not meeting the trial: talk to them, or remove them",
    "hold": "Hold: the record isn't clear yet",
    "too_early": "Too early to judge",
}
LEAVE_TASKS = {
    "recommended": "Inactive: put on leave (CEO, Members tab)",
    "restore": "Active again while on leave: restore to active",
    "inactive": "On leave and still inactive",
}


# Who leads what -------------------------------------------------------------


def led_corporations(user):
    return led_member_corporations(user)


def is_executor(user) -> bool:
    return user.is_superuser or user_is_executor_ceo(user)


def leads_a_corporation(user) -> bool:
    return user.is_superuser or led_corporations(user).exists()


def visible_corporations(user):
    if user.is_superuser:
        return member_corporations()
    return led_corporations(user)


class CorporationChoice(Exception):
    """The pilot needs to say which corporation (not a refusal)."""


def pick_corporation(user, args, *, refused):
    """The corporation a call is about, if this pilot may see it."""
    visible = visible_corporations(user)
    raw = args.get("corporation_id")
    if raw is None:
        led = list(led_corporations(user)[:2])
        if len(led) == 1:
            return led[0]
        raise CorporationChoice("Say which corporation: corporation_id")
    if isinstance(raw, bool) or not isinstance(raw, int):
        raise CorporationChoice("corporation_id must be a number")
    corporation = visible.filter(corporation_id=raw).first()
    if corporation is None:
        raise refused(NOT_YOURS)
    return corporation


# Tools ------------------------------------------------------------------------


def _corporation_ref(corporation: EveCorporation) -> dict:
    return {
        "corporation_id": corporation.corporation_id,
        "name": corporation.name,
        "ticker": corporation.ticker,
    }


def list_corporations(user) -> dict:
    corporations = (
        member_corporations()
        .select_related("alliance", "ceo")
        .order_by("alliance__alliance_id", "name")
    )
    return {
        "corporations": [
            {
                **_corporation_ref(c),
                "alliance": c.alliance.ticker or c.alliance.name,
                "member_count": c.member_count,
                "ceo": c.ceo.character_name if c.ceo else None,
                "trial": c.trial,
                "recruiting": c.recruitment_active,
            }
            for c in corporations
        ]
    }


def _says(value, needle: str) -> bool:
    """Whether the text is in something the row says. Field names don't
    count: every row has `trial_ready`, so "trial" would match them all."""
    if isinstance(value, dict):
        return any(_says(item, needle) for item in value.values())
    if isinstance(value, list):
        return any(_says(item, needle) for item in value)
    return needle in str(value).lower()


def list_members(user, corporation: EveCorporation, args: dict) -> dict:
    rows = sorted(
        member_rows(user, corporation),
        key=lambda r: (r.character_name.lower(), r.character_id),
    )
    # The list leaves the promote offer out: promote_trial_member checks the
    # right itself (alliance.helpers.access.can_promote_pilot).
    members = [
        row.model_dump(mode="json", exclude_none=True, exclude={"can_promote"})
        for row in rows
    ]
    needle = args.get("contains", "").strip().lower()
    if needle:
        members = [row for row in members if _says(row, needle)]
    # Trimmed after the search: contains reads the whole row.
    if not args.get("full"):
        members = [
            {k: v for k, v in row.items() if k in SHORT_MEMBER_FIELDS}
            for row in members
        ]
    data = {
        "corporation": _corporation_ref(corporation),
        "members": members[args.get("skip", 0) :],
    }
    data, cut = site_calls.cut_to_fit(data, MEMBER_ANSWER_CHARS)
    if cut:
        data["cut"] = [*cut, "Use contains to narrow it, or skip to read on."]
    return data


def _corporation_user_ids(corporation: EveCorporation) -> set[int]:
    return set(
        EveCharacter.objects.filter(
            corporation_id=corporation.corporation_id, user__isnull=False
        ).values_list("user_id", flat=True)
    )


def _users_with_status(user_ids, status) -> set[int]:
    return set(
        UserCommunityStatus.objects.filter(
            user_id__in=user_ids, status=status
        ).values_list("user_id", flat=True)
    )


def _still_in(corporation: EveCorporation, user_ids) -> set[int]:
    """The users whose main character is in this corporation now. The
    snapshot is up to an hour old: a pilot who moved since isn't shown."""
    primaries = primary_characters_for_users(u for u in user_ids if u)
    return {
        uid
        for uid, character in primaries.items()
        if character.corporation_id == corporation.corporation_id
    }


def _snapshot() -> dict:
    return latest_payload() or {}


def review_covers(corporation: EveCorporation) -> bool:
    """Whether the alliance health review reads this corporation."""
    return (
        alliance_corporations(include_holding_corporation=False)
        .filter(pk=corporation.pk)
        .exists()
    )


def _review_scope(corporation: EveCorporation, note: str) -> dict:
    """What the health review says about its own reach: it only reads some
    corporations, and an empty answer for another isn't "nothing to do"."""
    covered = review_covers(corporation)
    if not covered:
        note = (
            "The alliance health review doesn't include this corporation, "
            "so no tasks here doesn't mean there is nothing to do. "
            "corp_activity_review shows who has been quiet."
        )
    return {"covered": covered, "note": note}


def trial_tasks(user, corporation: EveCorporation) -> dict:
    cid = corporation.corporation_id
    rows = [
        r
        for r in current_trial_rows(_snapshot())
        if r.get("corporation_id") == cid
    ]
    # The snapshot is hourly: only pilots still on trial, still here.
    user_ids = {r.get("user_id") for r in rows}
    on_trial = _users_with_status(
        user_ids, UserCommunityStatus.STATUS_TRIAL
    ) & _still_in(corporation, user_ids)
    tasks: dict[str, dict] = {}
    for row in rows:
        if row.get("user_id") not in on_trial:
            continue
        decision = row.get("decision") or "hold"
        task = tasks.setdefault(
            decision,
            {"task": TRIAL_TASKS.get(decision, decision), "pilots": []},
        )
        task["pilots"].append(_trial_pilot(row))
    return {
        "corporation": _corporation_ref(corporation),
        "tasks": tasks,
        **_review_scope(
            corporation,
            "From the hourly alliance health review. Promote on the site.",
        ),
    }


def _trial_pilot(row: dict) -> dict:
    keep = (
        "pilot",
        "username",
        "alliance_days",
        "fleets",
        "kills",
        "kills_small",
        "voice_hours",
        "days_since_activity",
        "reason",
    )
    return {k: row[k] for k in keep if k in row}


def leave_tasks(user, corporation: EveCorporation) -> dict:
    cid = corporation.corporation_id
    leave = (_snapshot().get("hygiene") or {}).get("leave") or {}
    corporation_users = _corporation_user_ids(corporation)
    on_leave = _users_with_status(
        corporation_users, UserCommunityStatus.STATUS_ON_LEAVE
    )
    tasks = {}
    for key, label in LEAVE_TASKS.items():
        rows = [
            r for r in leave.get(key) or [] if r.get("corporation_id") == cid
        ]
        here = _still_in(corporation, {r.get("user_id") for r in rows})
        # Recommended: not on leave yet. Restore and inactive: on leave now.
        wanted_on_leave = key != "recommended"
        pilots = [
            _leave_pilot(r)
            for r in rows
            if r.get("user_id") in here
            and (r.get("user_id") in on_leave) == wanted_on_leave
        ]
        if pilots:
            tasks[key] = {"task": label, "pilots": pilots}
    return {
        "corporation": _corporation_ref(corporation),
        "tasks": tasks,
        "on_leave_now": len(_still_in(corporation, on_leave)),
        **_review_scope(
            corporation,
            "From the hourly alliance health review. Change status on the site.",
        ),
    }


def _leave_pilot(row: dict) -> dict:
    keep = ("pilot", "username", "fleets", "kills", "voice_hours", "reason")
    return {k: row[k] for k in keep if k in row}


def application_tasks(user, corporation: EveCorporation) -> dict:
    now = timezone.now()
    applications = []
    for row in outstanding_applications(corporation.corporation_id):
        created = row.get("created_at")
        applications.append(
            {
                "application_id": row.get("application_id"),
                "character_id": row.get("character_id"),
                "character_name": row.get("character_name"),
                "waiting_days": (now - created).days if created else None,
            }
        )
    return {
        "corporation": _corporation_ref(corporation),
        "pending": applications,
        "note": "Oldest first. Accept or reject on the site.",
    }


def likely_dual_citizens_task(user, corporation: EveCorporation) -> dict:
    data = {
        "corporation": _corporation_ref(corporation),
        "likely": [
            {
                "member": pilot.character_name,
                "character_id": pilot.character_id,
                "why": pilot.why,
                **(
                    {"they_wrote": {site_calls.WRITTEN: pilot.they_wrote}}
                    if pilot.they_wrote
                    else {}
                ),
            }
            for pilot in likely_dual_citizens(corporation, leave_out=user.pk)
        ],
        "note": "Nobody here is flagged. Members a leader said aren't dual "
        "citizens are left out. Applicants are flagged on the site.",
    }
    data, cut = site_calls.cut_to_fit(data, MEMBER_ANSWER_CHARS)
    if cut:
        data["cut"] = cut
    return data
