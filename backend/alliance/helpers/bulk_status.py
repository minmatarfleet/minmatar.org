"""Promote, put on leave or restore many members at once from a
corporation's Members tab (#3000).

The request checks every picked member and answers at once; each permitted
change is queued as ``alliance.tasks.apply_status_change``, which goes the
same way as the single button and checks the right again. The Discord role
sync is too slow for a request.
"""

from __future__ import annotations

from dataclasses import dataclass

from django.contrib.auth.models import User

from alliance.helpers.access import status_rights, trial_promotion_rights
from alliance.helpers.status_change import (
    needs_ceo,
    offer_error,
)
from alliance.tasks import apply_status_change
from discord.models import DiscordUser
from eveonline.helpers.characters.identity import (
    primary_characters_for_users,
)
from eveonline.models import EveCharacter, EveCorporation
from groups.helpers import SELF_PROMOTE_ERROR, is_self_promotion
from groups.models import UserCommunityStatus

BULK_ACTIONS = ("promote", "leave", "restore")
# Each member is one queued task with a few Discord role calls, and the
# Members tab shows fewer rows than this on a page.
BULK_MAX = 50

# Adding the On Leave or affiliation group needs a Discord account, so these
# fail every time for a pilot without one.
_NEEDS_DISCORD = {"leave", "restore"}
_NOT_ALLOWED = "Not allowed to change this member's community status"


@dataclass
class BulkRow:
    character_id: int
    outcome: str
    detail: str = ""


def _members(
    corporation: EveCorporation, character_ids: list[int]
) -> dict[int, User]:
    """Picked character id -> the member's account, when they are in the
    corporation (through that character or another of theirs)."""
    characters = list(
        EveCharacter.objects.filter(
            character_id__in=character_ids, user__isnull=False
        ).select_related("user")
    )
    in_corp = set(
        EveCharacter.objects.filter(
            user_id__in=[c.user_id for c in characters],
            corporation_id=corporation.corporation_id,
        ).values_list("user_id", flat=True)
    )
    return {c.character_id: c.user for c in characters if c.user_id in in_corp}


def bulk_change_status(
    actor: User,
    corporation: EveCorporation,
    action: str,
    character_ids: list[int],
) -> list[BulkRow]:
    """One row per picked character, in the order picked. For ``promote``
    the caller has checked ``can_promote_corporation_trials``."""
    members = _members(corporation, character_ids)
    user_ids = {user.pk for user in members.values()}
    statuses = dict(
        UserCommunityStatus.objects.filter(user_id__in=user_ids).values_list(
            "user_id", "status"
        )
    )
    linked = set(
        DiscordUser.objects.filter(user_id__in=user_ids).values_list(
            "user_id", flat=True
        )
    )
    primaries = primary_characters_for_users(user_ids)
    allowed = status_rights(actor)
    may_promote = trial_promotion_rights(actor)

    seen: set[int] = set()
    rows = []
    for character_id in character_ids:
        user = members.get(character_id)
        if user is None:
            rows.append(
                BulkRow(
                    character_id,
                    "not_found",
                    "Not a member of this corporation",
                )
            )
            continue
        status = statuses.get(user.pk)
        # Rights first, so a refused member's row says nothing about them.
        primary = primaries.get(user.pk)
        if not (
            may_promote(primary)
            if action == "promote"
            else allowed(primary, needs_ceo(action, status))
        ):
            rows.append(BulkRow(character_id, "denied", _NOT_ALLOWED))
            continue
        if action == "promote" and is_self_promotion(actor, user):
            rows.append(BulkRow(character_id, "denied", SELF_PROMOTE_ERROR))
            continue
        if user.pk in seen:
            outcome, detail = "duplicate", "Same pilot as an earlier row"
        elif error := offer_error(action, status):
            outcome, detail = "skipped", error
        elif action in _NEEDS_DISCORD and user.pk not in linked:
            outcome, detail = "no_discord", "No Discord linked"
        else:
            outcome, detail = "queued", ""
            apply_status_change.delay(
                actor.pk, user.pk, action, corporation.corporation_id
            )
        seen.add(user.pk)
        rows.append(BulkRow(character_id, outcome, detail))
    return rows
