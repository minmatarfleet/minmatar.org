"""How accepted pilots are getting on, for the Recruits tab
(docs/applications/recruits.md)."""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import NamedTuple, Optional

from django.utils import timezone

from alliance.helpers.hygiene import current_trial_rows
from alliance.helpers.trial_report import latest_payload
from applications.models import EveCorporationApplication
from discord.models import DiscordUser
from eveonline.constants import MINMATAR_FLEET_ALLIANCE_ID
from eveonline.helpers.alliances import member_corporations
from eveonline.helpers.characters.identity import (
    character_ids_for_users,
    primary_characters_for_users,
)
from eveonline.models import EveCharacter, EveCharacterCorporationHistory
from groups.helpers.affiliation_rules import TRIAL_CLEARED_REASONS
from groups.models import UserCommunityStatus, UserCommunityStatusHistory

RECRUIT_DAYS = 180


class Stint(NamedTuple):
    """Time in one corporation; end is None in the newest one known."""

    corporation_id: int
    start: datetime
    end: Optional[datetime]


@dataclass
class Character:
    character_id: int
    corporation_id: Optional[int]
    stints: list[Stint] = field(default_factory=list)

    def joined(self, corporation_id: int) -> Optional[datetime]:
        """When it joined the corporation it is in now; None until the
        join history has caught up."""
        last = self.stints[-1] if self.stints else None
        if last is None or last.corporation_id != corporation_id:
            return None
        return last.start


class OurCorporation(NamedTuple):
    name: str
    has_trial: bool


@dataclass
class Pilots:
    """What the statuses of a list of pilots are read from."""

    corporations: dict[int, OurCorporation]
    characters: dict[int, list[Character]]
    community_status: dict[int, str]
    promoted_at: dict[int, datetime]
    trial_days: dict[int, Optional[int]]


def accepted_into(corporation_id: int):
    return EveCorporationApplication.objects.filter(
        status="accepted", corporation_id=corporation_id
    )


def accepted_by(user):
    return EveCorporationApplication.objects.filter(
        status="accepted", processed_by=user
    )


def recruit_rows(applications) -> list[dict]:
    """One row per pilot from their newest accepted application, newest
    accepted first.

    updated_at is when an application was accepted: accepting is the last
    save the site makes, and applications.joined sets it to the join.
    """
    newest = {}
    for application in (
        applications.filter(
            updated_at__gte=timezone.now() - timedelta(days=RECRUIT_DAYS)
        )
        .order_by("-updated_at", "-id")
        .select_related("user")
        .only(
            "user__username",
            "corporation_id",
            "processed_by_id",
            "created_at",
            "updated_at",
        )
    ):
        newest.setdefault(application.user_id, application)
    if not newest:
        return []
    mains = primary_characters_for_users(
        [*newest, *(row.processed_by_id for row in newest.values())]
    )
    discord_ids = dict(
        DiscordUser.objects.filter(user_id__in=newest).values_list(
            "user_id", "id"
        )
    )
    pilots = _load_pilots(newest)
    return [
        _row(application, mains, discord_ids, pilots)
        for application in newest.values()
    ]


def _row(application, mains, discord_ids, pilots: Pilots) -> dict:
    main = mains.get(application.user_id)
    main_id = main.character_id if main else None
    recruiter = mains.get(application.processed_by_id)
    status = _status(application, main_id, pilots)
    discord_id = (
        discord_ids.get(application.user_id)
        if status["status"] != "left"
        else None
    )
    return {
        "application_id": application.id,
        "character_id": main_id,
        "character_name": (main.character_name if main else "")
        or application.user.username,
        # Never their username, which is usually a Discord handle.
        "recruited_by": (recruiter.character_name if recruiter else "")
        or None,
        "discord_id": str(discord_id) if discord_id else None,
        **status,
    }


def _load_pilots(user_ids) -> Pilots:
    community_status = dict(
        UserCommunityStatus.objects.filter(user_id__in=user_ids).values_list(
            "user_id", "status"
        )
    )
    trial_days = {}
    if UserCommunityStatus.STATUS_TRIAL in community_status.values():
        trial_days = {
            row["user_id"]: row.get("alliance_days")
            for row in current_trial_rows(latest_payload() or {})
        }
    return Pilots(
        corporations={
            corporation_id: OurCorporation(
                name, alliance_id == MINMATAR_FLEET_ALLIANCE_ID
            )
            for corporation_id, name, alliance_id in (
                member_corporations().values_list(
                    "corporation_id", "name", "alliance__alliance_id"
                )
            )
        },
        characters=_characters(user_ids),
        community_status=community_status,
        promoted_at=_promoted_at(user_ids),
        trial_days=trial_days,
    )


def _promoted_at(user_ids) -> dict[int, datetime]:
    """When each pilot last came off trial by being made active, also from
    leave they took while on trial. A trial that ended because they left the
    alliance is no promotion, and undoes an earlier one."""
    trial = UserCommunityStatus.STATUS_TRIAL
    on_trial = set()
    promoted_at = {}
    for user_id, before, after, changed_at, reason in (
        UserCommunityStatusHistory.objects.filter(user_id__in=user_ids)
        .order_by("changed_at", "id")
        .values_list(
            "user_id", "from_status", "to_status", "changed_at", "reason"
        )
    ):
        if reason in TRIAL_CLEARED_REASONS:
            on_trial.discard(user_id)
            promoted_at.pop(user_id, None)
            continue
        if trial in (before, after):
            on_trial.add(user_id)
        if after == UserCommunityStatus.STATUS_ACTIVE and user_id in on_trial:
            on_trial.discard(user_id)
            promoted_at[user_id] = changed_at
    return promoted_at


def _characters(user_ids) -> dict[int, list[Character]]:
    owners = character_ids_for_users(user_ids)
    characters = {
        pk: Character(character_id, corporation_id)
        for pk, character_id, corporation_id in EveCharacter.objects.filter(
            character_id__in=owners, esi_deleted=False
        ).values_list("id", "character_id", "corporation_id")
    }
    for pk, corporation_id, start in (
        EveCharacterCorporationHistory.objects.filter(
            character_id__in=characters
        )
        .order_by("start_date", "record_id")
        .values_list("character_id", "corporation_id", "start_date")
    ):
        stints = characters[pk].stints
        if stints:
            stints[-1] = stints[-1]._replace(end=start)
        stints.append(Stint(corporation_id, start, None))
    by_user = defaultdict(list)
    for character in characters.values():
        by_user[owners[character.character_id]].append(character)
    return by_user


def _status(application, main_id: Optional[int], pilots: Pilots) -> dict:
    """The pilot's one status; the first that fits.

    An alt that was in the corporation before they applied doesn't count as
    joining it, as in applications.joined.
    """
    corporation_id = application.corporation_id
    applied_at = application.created_at
    characters = pilots.characters.get(application.user_id, [])
    main = next((c for c in characters if c.character_id == main_id), None)

    if (
        main is not None
        and main.corporation_id != corporation_id
        and main.corporation_id in pilots.corporations
        and _since(main.joined(main.corporation_id), applied_at)
    ):
        moved_to = pilots.corporations[main.corporation_id].name
        return {"status": "moved", "moved_to": moved_to}

    inside = [
        character
        for character in characters
        if character.corporation_id == corporation_id
        and (
            character is main
            or _since(character.joined(corporation_id), applied_at)
        )
    ]
    if inside:
        # Until the join history arrives, the accept is the closest date.
        joined_at = (
            main.joined(corporation_id)
            if main in inside
            else min(
                filter(None, (c.joined(corporation_id) for c in inside)),
                default=None,
            )
        ) or application.updated_at
        return _status_inside(application, joined_at, pilots)

    if any(
        stint.corporation_id == corporation_id
        and (
            stint.start >= applied_at
            or character is main
            and _since(stint.end, applied_at)
        )
        for character in characters
        for stint in character.stints
        if character.corporation_id != corporation_id
    ):
        return {"status": "left"}
    return {"status": "not_in_game"}


def _since(moment: Optional[datetime], applied_at: datetime) -> bool:
    """At or after they applied. A date the join history doesn't have yet
    is a recent one."""
    return moment is None or moment >= applied_at


def _status_inside(application, joined_at: datetime, pilots: Pilots) -> dict:
    """The status of someone who is in the corporation now."""
    user_id = application.user_id
    community_status = pilots.community_status.get(user_id)
    if community_status == UserCommunityStatus.STATUS_ON_LEAVE:
        return {"status": "on_leave"}
    corporation = pilots.corporations.get(application.corporation_id)
    # The Associates have no trial, so no day and no promotion either.
    if corporation is None or not corporation.has_trial:
        return {"status": "member", "member_since": joined_at}
    if community_status == UserCommunityStatus.STATUS_TRIAL:
        day = pilots.trial_days.get(user_id)
        if day is None:
            day = max(0, (timezone.now() - joined_at).days)
        return {"status": "trial", "trial_day": day}
    promoted_at = pilots.promoted_at.get(user_id) or joined_at
    return {"status": "member", "member_since": max(joined_at, promoted_at)}
