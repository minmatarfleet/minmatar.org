"""What leaders and recruiters see of a pilot's flag, and turning it on and
off: for a member on their corporation's Members tab, for an applicant on
the application.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Optional

from django.contrib.auth.models import User
from ninja import Schema
from pydantic import Field

from applications.models import EveCorporationApplication
from audit.helpers import current_assistant
from dual_citizens.helpers import (
    DualCitizenError,
    active_flag,
    end_flag,
    flag_pilot,
)
from dual_citizens.models import DualCitizenFlag
from eveonline.helpers.alliances import member_corporations
from eveonline.helpers.characters import user_primary_character
from eveonline.helpers.corporations.applications import (
    can_review_corporation_applications,
)
from eveonline.helpers.corporations.permissions import (
    can_view_corporation_members,
    can_view_member_characters,
)
from eveonline.helpers.corporations.profile import load_corporation
from eveonline.models import EveCharacter, EveCorporation


class DualCitizenCharacter(Schema):
    character_id: int
    character_name: str
    corporation_id: Optional[int] = None
    corporation_name: Optional[str] = None
    alliance_id: Optional[int] = None


class DualCitizenSummary(Schema):
    """A roster row: who still has to link one."""

    linked: bool
    flagged_at: datetime
    # They said they aren't one, and nobody has decided yet.
    answered: bool = False


class DualCitizenFlagView(DualCitizenSummary):
    """An opened pilot, for leaders and recruiters."""

    # None when linked too, for who may not see members' characters.
    character: Optional[DualCitizenCharacter] = None
    said_yes: bool = Field(
        False, description="They said yes on their application."
    )
    reason: str = ""
    flagged_by: Optional[str] = None
    assistant: str = ""
    answer: str = ""


class DualCitizenState(Schema):
    """The flag that is on, if any, and what the viewer may do about it."""

    flag: Optional[DualCitizenFlagView] = None
    can_change: bool = False


class FlagDualCitizenRequest(Schema):
    reason: Annotated[str, Field(max_length=DualCitizenFlag.REASON_MAX_LENGTH)]


def character_view(
    character: EveCharacter | None,
) -> DualCitizenCharacter | None:
    if character is None:
        return None
    return DualCitizenCharacter(
        character_id=character.character_id,
        character_name=character.character_name,
        corporation_id=character.corporation_id,
        corporation_name=EveCorporation.objects.filter(
            corporation_id=character.corporation_id
        )
        .values_list("name", flat=True)
        .first(),
        alliance_id=character.alliance_id,
    )


def summary(flag: DualCitizenFlag | None) -> DualCitizenSummary | None:
    if flag is None:
        return None
    return DualCitizenSummary(
        linked=flag.linked_character is not None,
        flagged_at=flag.flagged_at,
        answered=bool(flag.open_answer),
    )


def state(
    viewer: User, pilot: User | None, *, reveal_characters: bool
) -> DualCitizenState:
    if pilot is None:
        return DualCitizenState()
    flag = active_flag(pilot)
    return DualCitizenState(
        flag=_view(flag, viewer, reveal_characters) if flag else None,
        can_change=may_change(viewer, pilot),
    )


def _view(
    flag: DualCitizenFlag, viewer: User, reveal_characters: bool
) -> DualCitizenFlagView:
    character = flag.linked_character
    view = DualCitizenFlagView(
        linked=character is not None,
        flagged_at=flag.flagged_at,
        answered=bool(flag.open_answer),
        character=character_view(character) if reveal_characters else None,
    )
    if reveal_characters:
        view.answer = flag.open_answer
    # A leader who is flagged themselves doesn't learn who did it, or why.
    if viewer.pk != flag.user_id:
        view.said_yes = flag.source == DualCitizenFlag.Source.APPLICATION
        # People write the character's name in it.
        view.reason = flag.reason if reveal_characters else ""
        view.assistant = flag.assistant
        view.flagged_by = _name(flag.flagged_by)
    return view


def _name(user: User | None) -> str | None:
    if user is None:
        return None
    main = user_primary_character(user)
    return main.character_name if main else user.username


def may_change(actor: User, pilot: User) -> bool:
    """Someone else decides about your own flag."""
    return actor.pk != pilot.pk or actor.is_superuser


def flag_with_reason(
    actor: User, pilot: User, reason: str, *, link_known: bool = False
) -> DualCitizenFlag:
    reason = reason.strip()
    if not may_change(actor, pilot):
        raise DualCitizenError("Another leader has to flag you.")
    if not reason:
        raise DualCitizenError("Write how you know.")
    flag = flag_pilot(
        pilot,
        DualCitizenFlag.Source.LEADER,
        reason=reason,
        by=actor,
        assistant=current_assistant(),
        link_known=link_known,
    )
    if flag is None:
        raise DualCitizenError("They're already flagged as a dual citizen.")
    return flag


def remove_flag(actor: User, pilot: User) -> None:
    if not may_change(actor, pilot):
        raise DualCitizenError("Another leader has to remove your flag.")
    flag = active_flag(pilot)
    if flag is not None:
        # Somebody else removing it first is the same result.
        end_flag(flag, DualCitizenFlag.Ending.REMOVED, actor)


@dataclass
class Member:
    """A pilot on a corporation's Members tab, whom this viewer may open."""

    pilot: User
    reveal_characters: bool


def find_member(
    viewer: User, corporation_id: int, character_id: int
) -> Member | tuple[int, str]:
    """The member, or the status and words of the refusal."""
    corporation = load_corporation(corporation_id)
    if corporation is None:
        return 404, "Corporation not found"
    if not can_view_corporation_members(viewer, corporation):
        return 403, "Not authorised"
    character = (
        EveCharacter.objects.filter(character_id=character_id)
        .select_related("user")
        .first()
    )
    if (
        character is None
        or character.user is None
        or not EveCharacter.objects.filter(
            user=character.user, corporation_id=corporation_id
        ).exists()
    ):
        return 404, "Member not found"
    return Member(
        character.user, can_view_member_characters(viewer, corporation)
    )


def find_applicant(
    viewer: User, application_id: int
) -> EveCorporationApplication | tuple[int, str]:
    """An application this viewer reviews; never their own, nor an old one
    of a pilot who now flies with a corporation the viewer doesn't see."""
    application = (
        EveCorporationApplication.objects.filter(pk=application_id)
        .select_related("user")
        .first()
    )
    if application is None:
        return 404, "Application not found."
    if application.user_id == viewer.pk or not (
        can_review_corporation_applications(viewer, application.corporation_id)
    ):
        return 403, "You do not have permission to view this application."
    if application.status != "pending" and not _may_still_see(
        viewer, application.user
    ):
        return 403, "They fly with another corporation now."
    return application


def _may_still_see(viewer: User, pilot: User) -> bool:
    """The flag is the pilot's, not the application's: once they are with us
    it is for who may see that corporation's characters."""
    corporations = list(
        member_corporations().filter(
            corporation_id__in=EveCharacter.objects.filter(
                user=pilot, corporation_id__isnull=False
            ).values("corporation_id")
        )
    )
    return not corporations or any(
        can_view_member_characters(viewer, corporation)
        for corporation in corporations
    )
