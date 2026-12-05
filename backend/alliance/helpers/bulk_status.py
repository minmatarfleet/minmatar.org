"""Promote, put on leave or restore many pilots at once (#3000).

The request checks every line and answers at once; each permitted change
is queued as ``alliance.tasks.apply_status_change``, which goes through
``change_community_status`` again, so a bulk change has exactly the
checks of one. The Discord role sync is too slow for a request.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from functools import reduce
from operator import or_

from django.contrib.auth.models import User
from django.db.models import Q

from alliance.helpers.status_change import (
    ACTIONS,
    can_change_status,
    current_status,
    transition_error,
)
from alliance.tasks import apply_status_change
from discord.models import DiscordUser
from eveonline.helpers.characters.identity import (
    primary_characters_for_users,
)
from eveonline.models import EveCharacter
from groups.helpers import SELF_PROMOTE_ERROR, is_self_promotion
from groups.models import UserCommunityStatusHistory

BULK_ACTIONS = ("promote", "leave", "restore")
# Each pilot is one queued task with a few Discord role calls. Trial and
# leave runs are usually well under this; a longer list goes in two batches.
BULK_MAX = 50
REASON_MAX = 255
HISTORY_MAX = 50

# Adding the On Leave or affiliation group needs a Discord account, so these
# fail every time for a pilot without one.
_NEEDS_DISCORD = {"leave", "restore"}
# The header of the CSV the admin upload took.
_CSV_HEADERS = {"username", "character_name", "name", "pilot"}


@dataclass
class BulkRow:
    entry: str
    outcome: str
    user_id: int | None = None
    pilot: str = ""
    detail: str = ""


def parse_lines(lines: list[str]) -> list[tuple[str, str]]:
    """Pasted lines to ``(name, reason)``: the first CSV column, and the
    ``reason`` column when a header line names one ("" without)."""
    parsed = []
    reason_column = None
    for line in lines:
        cells = next(csv.reader([line or ""], skipinitialspace=True), [])
        name = cells[0].strip().strip("\"'").strip() if cells else ""
        if not name:
            continue
        if name.lower() in _CSV_HEADERS:
            header = [cell.strip().lower() for cell in cells]
            if "reason" in header:
                reason_column = header.index("reason")
            continue
        reason = ""
        if reason_column is not None and reason_column < len(cells):
            reason = cells[reason_column].strip()
        parsed.append((name, reason))
    return parsed


def _users_by_name(names: list[str]) -> dict[str, User]:
    """Lower-cased name -> account: a character's name, else a username."""
    if not names:
        return {}
    found: dict[str, User] = {}
    characters = (
        EveCharacter.objects.filter(user__isnull=False)
        .filter(reduce(or_, (Q(character_name__iexact=n) for n in names)))
        .select_related("user")
    )
    for character in characters:
        found.setdefault(character.character_name.lower(), character.user)
    missing = [n for n in names if n.lower() not in found]
    if missing:
        usernames = User.objects.filter(
            reduce(or_, (Q(username__iexact=n) for n in missing))
        )
        for user in usernames:
            found.setdefault(user.username.lower(), user)
    return found


def _resolve(
    user_ids: list[int], lines: list[tuple[str, str]]
) -> list[tuple[str, User | None, str]]:
    users = User.objects.in_bulk(user_ids)
    by_name = _users_by_name([name for name, _ in lines])
    entries = [(str(user_id), users.get(user_id), "") for user_id in user_ids]
    entries += [
        (name, by_name.get(name.lower()), reason) for name, reason in lines
    ]
    return entries


def _pilot_names(user_ids) -> dict[int, str]:
    return {
        user_id: character.character_name
        for user_id, character in primary_characters_for_users(
            user_ids
        ).items()
    }


def _refusal(actor: User, user: User, action: str, status) -> str | None:
    """Why the actor may not make this change at all, or None."""
    if action == "promote" and is_self_promotion(actor, user):
        return SELF_PROMOTE_ERROR
    if not can_change_status(actor, user, action, status):
        return "Not allowed to change this member's community status"
    return None


def _outcome(
    action: str, status, reason: str, has_discord: bool
) -> tuple[str, str]:
    """``(outcome, detail)`` for a pilot the actor may change."""
    if status == ACTIONS[action]:
        # Going through anyway would rewrite the reason on the pilot's
        # last history row.
        return "skipped", "Already " + status.replace("_", " ")
    error = transition_error(action, status)
    if error:
        return "skipped", error
    if len(reason) > REASON_MAX:
        return "skipped", f"The reason is over {REASON_MAX} characters"
    if action in _NEEDS_DISCORD and not has_discord:
        return "no_discord", "No Discord linked"
    return "queued", ""


def bulk_change_status(
    actor: User,
    action: str,
    reason: str,
    user_ids: list[int],
    lines: list[tuple[str, str]],
) -> list[BulkRow]:
    """``lines``: ``parse_lines`` of the pasted names. A line's own reason
    wins over ``reason``."""
    entries = _resolve(user_ids, lines)
    found = {user.pk for _, user, _ in entries if user}
    pilots = _pilot_names(found)
    linked = set(
        DiscordUser.objects.filter(user_id__in=found).values_list(
            "user_id", flat=True
        )
    )
    seen: set[int] = set()
    rows = []
    for entry, user, own_reason in entries:
        if user is None:
            rows.append(
                BulkRow(entry, "not_found", detail="No pilot by that name")
            )
            continue
        status = current_status(user)
        refused = _refusal(actor, user, action, status)
        if refused:
            # Checked before anything else, so a line naming a pilot the
            # actor can't change echoes only what was sent: not the pilot's
            # account, main, status or whether it repeats an earlier line.
            rows.append(BulkRow(entry, "denied", detail=refused))
            continue
        pilot = pilots.get(user.pk, user.username)
        if user.pk in seen:
            # An alt and its main, or the same name twice.
            outcome, detail = "duplicate", "Same pilot as an earlier line"
        else:
            seen.add(user.pk)
            line_reason = own_reason or reason
            outcome, detail = _outcome(
                action, status, line_reason, user.pk in linked
            )
            if outcome == "queued":
                apply_status_change.delay(
                    actor.pk, user.pk, action, line_reason
                )
        rows.append(BulkRow(entry, outcome, user.pk, pilot, detail))
    return rows


def status_history(user: User) -> list[dict]:
    """The pilot's latest status changes, newest first."""
    history = list(
        UserCommunityStatusHistory.objects.filter(user=user)
        .select_related("changed_by")
        .order_by("-changed_at")[:HISTORY_MAX]
    )
    names = _pilot_names(
        {row.changed_by_id for row in history if row.changed_by_id}
    )
    return [
        {
            "changed_at": row.changed_at.isoformat(),
            "from_status": row.from_status,
            "to_status": row.to_status,
            "changed_by": (
                names.get(row.changed_by_id, row.changed_by.username)
                if row.changed_by
                else None
            ),
            "reason": row.reason or "",
        }
        for row in history
    ]
