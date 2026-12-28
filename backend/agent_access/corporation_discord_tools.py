"""A corporation's Discord, for assistants (#4102): who is missing from it,
and invites by bot DM, which the leader approves on the site.

Both use the website's own endpoints, so the same people may, with the same
limits. Roles and who may stay on the server are left to the site.
"""

from __future__ import annotations

import hashlib

from eveonline.endpoints.corporations.get_corporation_discord_invites import (
    get_corporation_discord_invites,
)
from eveonline.endpoints.corporations.post_corporation_discord_invites import (
    post_corporation_discord_invites,
)
from eveonline.endpoints.corporations.schemas import (
    CorporationDiscordInvitesRequest,
)
from eveonline.helpers.corporations.discord_member_invites import (
    INVITE_EVERY,
    NOTE_MAX_LENGTH,
    SKIP_INVITED,
    SKIP_NO_DISCORD,
    SKIP_SWITCHED_OFF,
    STATE_NOT_CONNECTED,
    STATE_READY,
    STATE_UNAVAILABLE,
    InviteError,
    clean_note,
    roster,
)
from manage_hub.assistant_requests import THE_PILOT

from . import site_calls
from .arguments import choice_of, misfit, text, whole_id
from .corporation_people_tools import named_corporation
from .models import AgentArea
from .rules import Action, ChangeTool, Plan, one_match
from .tribe_member_tools import names_in

MAX_NAMED = 50
TARGET_MAX = 255

INVITE = {
    "invite": Action(
        (
            "Did the pilot name each of these members?",
            "Did the pilot agree to the note each of them gets on Discord?",
        ),
        approver=THE_PILOT,
    )
}

_NOT_READY = {
    STATE_NOT_CONNECTED: "The corporation's Discord isn't connected to the "
    "site: its CEO or a director connects it on the corporation's page.",
    STATE_UNAVAILABLE: "The Discord server's member list can't be read right "
    "now, so nobody can be checked.",
}
_SKIPPED = {
    SKIP_NO_DISCORD: "has linked no Discord account to the site",
    SKIP_SWITCHED_OFF: "has switched invite messages off",
    SKIP_INVITED: f"was invited in the last {INVITE_EVERY.days} days",
}
_NOTE = {
    "note_too_long": f"The note is over {NOTE_MAX_LENGTH} characters.",
    "note_mentions": "The note can't mention anyone: take out @everyone, "
    "@here and <@...>.",
}


def _picked(
    rows: list[dict], there: dict[str, str], names: list[str]
) -> dict[int, str]:
    """`there`: who is on the server, their name by its casefold. Such a name
    must not fall through to part of a missing member's."""
    options = {str(row["user_id"]): (row["name"], row) for row in rows}
    picked = {}
    for name in names:
        exact = name.casefold()
        if exact in there and not any(
            o[0].casefold() == exact for o in options.values()
        ):
            raise misfit(f"{there[exact]} is on the server already.")
        # A name, or the number one_match offers when a name fits two.
        known = name in options or any(
            name.casefold() in o[0].casefold() for o in options.values()
        )
        if not known:
            raise misfit(
                f"{name[:80]} isn't on the list: they are on the server "
                "already, or aren't a member."
            )
        row = one_match("pilot", name, options)
        if row["skip_reason"]:
            why = _SKIPPED.get(row["skip_reason"], "can't be invited now")
            raise misfit(f"{row['name']} {why}.")
        picked[row["user_id"]] = row["name"]
    return picked


def _target(corporation: str, names: list[str]) -> str:
    """One per set of people: the approval page tells two asks apart by it,
    and keeps only so much of it."""
    listed = ", ".join(names)
    target = f"Discord invites to {corporation} for {listed}"
    if len(target) <= TARGET_MAX:
        return target
    mark = hashlib.sha256(listed.encode()).hexdigest()[:8]
    return f"{len(names)} Discord invites to {corporation} ({mark}): {listed}"


def _plan_invite(user, args: dict) -> Plan:
    corporation = named_corporation(args)
    listing = site_calls.call(
        user,
        get_corporation_discord_invites,
        corporation_id=corporation.corporation_id,
    )
    if listing["state"] != STATE_READY:
        raise misfit(_NOT_READY[listing["state"]])
    names = names_in(args["pilots"])
    if not 1 <= len(names) <= MAX_NAMED:
        raise misfit(f"Name 1 to {MAX_NAMED} members.")
    note = " ".join(args.get("note", "").split())
    try:
        note = clean_note(note)
    except InviteError as error:
        raise misfit(_NOTE[error.code]) from error
    # The endpoint leaves these out; it has checked who may ask.
    there = {p.name.casefold(): p.name for p in roster(corporation).on_server}
    picked = _picked(
        listing["missing"] + listing["without_discord"], there, names
    )
    invited = sorted(picked.values())
    listed = ", ".join(invited)

    def save():
        sent = site_calls.call(
            user,
            post_corporation_discord_invites,
            corporation_id=corporation.corporation_id,
            payload=CorporationDiscordInvitesRequest(
                user_ids=list(picked), note=note
            ),
        )
        if not sent["sent"]:
            raise site_calls.SiteRefused("Nobody could be invited any more.")
        return sent

    return Plan(
        target=_target(corporation.name, invited),
        before="not invited",
        after=f"invited by a Discord message from {listing['sender']}: "
        f"{listed}. "
        + (f"The note says: {note}" if note else "Without a note."),
        save=save,
        now=lambda: "not invited",
        text=note,
    )


DISCORD_TOOLS = (
    ChangeTool(
        "invite_to_corporation_discord",
        AgentArea.CORPORATIONS,
        "For its CEO and directors: invite members who aren't on the "
        "corporation's Discord server, by bot DM. Name them from "
        "get_corporation_discord.",
        {
            "corporation_id": whole_id(
                "The corporation, from get_corporation."
            ),
            "action": choice_of("What to do.", INVITE),
            "pilots": text(
                "Their main characters, separated by commas: at most "
                f"{MAX_NAMED}.",
                2000,
            ),
            "note": text("A note in the invite.", NOTE_MAX_LENGTH),
        },
        ("corporation_id", "action", "pilots"),
        "action",
        INVITE,
        _plan_invite,
        ("corporation_id", "pilots"),
    ),
)
