"""Promote, put on leave or restore many pilots at once (#3000).

Each pilot goes through ``change_community_status``, so a bulk change
has exactly the checks of one: who may do it, which statuses it may
start from, the history row and the snapshot patch. One pilot failing
doesn't stop the others; the result says what happened to each.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from functools import reduce
from operator import or_

from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Q

from alliance.helpers.status_change import (
    ACTIONS,
    can_change_status,
    change_community_status,
    current_status,
)
from eveonline.helpers.characters.identity import (
    primary_characters_for_users,
)
from eveonline.models import EveCharacter
from groups.models import UserCommunityStatusHistory

logger = logging.getLogger(__name__)

BULK_ACTIONS = ("promote", "leave", "restore")
# Each pilot is a full status change (groups, Discord roles, a snapshot
# patch) inside the request, so a batch stays small. Trial and leave runs
# are usually well under this; a longer list goes in two batches.
BULK_MAX = 50
REASON_MAX = 255
HISTORY_MAX = 50

# The header of the CSV the admin upload took.
_CSV_HEADERS = {"username", "character_name", "name", "pilot"}


@dataclass
class BulkRow:
    entry: str
    outcome: str
    user_id: int | None = None
    pilot: str = ""
    detail: str = ""


def clean_names(names: list[str]) -> list[str]:
    """Pasted lines to names: first CSV column, quotes and blanks gone."""
    cleaned = []
    for line in names:
        name = (line or "").split(",", 1)[0].strip().strip("\"'").strip()
        if not name or name.lower() in _CSV_HEADERS:
            continue
        cleaned.append(name)
    return cleaned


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
    user_ids: list[int], names: list[str]
) -> list[tuple[str, User | None]]:
    users = User.objects.in_bulk(user_ids)
    by_name = _users_by_name(names)
    entries: list[tuple[str, User | None]] = [
        (str(user_id), users.get(user_id)) for user_id in user_ids
    ]
    entries += [(name, by_name.get(name.lower())) for name in names]
    return entries


def _pilot_names(user_ids) -> dict[int, str]:
    return {
        user_id: character.character_name
        for user_id, character in primary_characters_for_users(
            user_ids
        ).items()
    }


def bulk_change_status(
    actor: User,
    action: str,
    reason: str,
    user_ids: list[int],
    names: list[str],
) -> list[BulkRow]:
    entries = _resolve(user_ids, clean_names(names))
    pilots = _pilot_names({user.pk for _, user in entries if user})
    seen: set[int] = set()
    rows = []
    for entry, user in entries:
        if user is None:
            rows.append(
                BulkRow(entry, "not_found", detail="No pilot by that name")
            )
            continue
        status = current_status(user)
        if not can_change_status(actor, user, action, status):
            # Checked before anything else, so a line naming a pilot the
            # actor can't change echoes only what was sent: not the pilot's
            # account, main, status or whether it repeats an earlier line.
            rows.append(
                BulkRow(
                    entry,
                    "denied",
                    detail="Not allowed to change this member's community status",
                )
            )
            continue
        pilot = pilots.get(user.pk, user.username)
        if user.pk in seen:
            # An alt and its main, or the same name twice.
            rows.append(
                BulkRow(
                    entry,
                    "duplicate",
                    user.pk,
                    pilot,
                    "Same pilot as an earlier line",
                )
            )
            continue
        seen.add(user.pk)
        target = ACTIONS[action]
        if status == target:
            # Nothing to change. Going through anyway would rewrite the
            # reason on the pilot's last history row.
            rows.append(
                BulkRow(
                    entry,
                    "skipped",
                    user.pk,
                    pilot,
                    "Already " + target.replace("_", " "),
                )
            )
            continue
        try:
            # One pilot's failure (a fail-closed Discord role sync for a
            # pilot with no Discord link) rolls back only that pilot and
            # doesn't cost the rest of the batch their result.
            with transaction.atomic():
                result = change_community_status(actor, user, action, reason)
        except Exception:  # pylint: disable=broad-except
            logger.exception(
                "Bulk status %s failed for user %s", action, user.pk
            )
            rows.append(
                BulkRow(
                    entry,
                    "failed",
                    user.pk,
                    pilot,
                    "Couldn't update this pilot. Try again later.",
                )
            )
            continue
        if result.code == 403:
            # Not the viewer's pilot: echo only what they sent.
            rows.append(BulkRow(entry, "denied", detail=result.error))
        elif result.error:
            rows.append(
                BulkRow(entry, "skipped", user.pk, pilot, result.error)
            )
        else:
            rows.append(BulkRow(entry, "updated", user.pk, pilot))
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
