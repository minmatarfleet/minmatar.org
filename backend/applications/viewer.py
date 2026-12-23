"""What the viewer's own application looks like on a corporation's page:
the state of it, whether it can move here, and where to go after a no.

Never carries why a reviewer rejected it (#3539).
"""

from datetime import timedelta

from django.db.models import F
from django.utils import timezone

from applications.l3arn import validate_application_description
from applications.models import EveCorporationApplication
from applications.requirements.services import (
    apply_blockers,
    blocked_corporations,
)
from eveonline.constants import MINMATAR_FLEET_ALLIANCE_ID
from eveonline.helpers.characters import user_characters
from eveonline.models import EveCorporation

RECRUITING_CORPORATION_TYPES = ("alliance", "associate")

# How long the page keeps telling the pilot about a decision.
ACCEPTED_FOR = timedelta(days=7)
REJECTED_FOR = timedelta(days=14)
# Every move pings the next corporation's recruiters.
MOVE_EVERY = timedelta(hours=1)
SUGGESTIONS = 3

STATE_NONE = "none"
STATE_OPEN = "open"
STATE_OPEN_ELSEWHERE = "open_elsewhere"
STATE_ACCEPTED = "accepted"
STATE_REJECTED = "rejected"


def takes_applications(corporation: EveCorporation) -> bool:
    return (
        corporation.type in RECRUITING_CORPORATION_TYPES
        and corporation.recruitment_active
    )


def own_corporation_ids(user) -> set[int]:
    """EVE ids of the corporations the user's characters are in."""
    return {
        character.corporation_id
        for character in user_characters(user)
        if character.corporation_id
    }


def move_refusal(
    application: EveCorporationApplication, corporation: EveCorporation
) -> str | None:
    """Why the applicant can't move their application here, or None."""
    if application.status != "pending":
        return "Only an open application can be moved."
    if application.corporation_id == corporation.corporation_id:
        return "Your application is already with this corporation."
    if not takes_applications(corporation):
        return "This corporation is not taking applications."
    moved_at = application.transferred_at
    if moved_at is not None and timezone.now() - moved_at < MOVE_EVERY:
        return "Your application was moved in the last hour. Try again later."
    if validate_application_description(application.description):
        return "Your application is too long to move. Ask your recruiter."
    if apply_blockers(corporation, application.user_id):
        return "You don't meet this corporation's requirements yet."
    return None


def current_application(
    user, corporation_id: int
) -> tuple[str, EveCorporationApplication | None]:
    """(state, application) to show the user on this corporation's page."""
    applications = EveCorporationApplication.objects.filter(
        user=user
    ).order_by("-created_at", "-id")
    pending = applications.filter(status="pending").first()
    if pending is not None:
        if pending.corporation_id == corporation_id:
            return STATE_OPEN, pending
        return STATE_OPEN_ELSEWHERE, pending
    latest = applications.filter(corporation_id=corporation_id).first()
    if latest is None:
        return STATE_NONE, None
    decided_ago = timezone.now() - latest.updated_at
    if latest.status == "accepted" and decided_ago < ACCEPTED_FOR:
        # Once they are in, there is nothing left to do.
        if corporation_id not in own_corporation_ids(user):
            return STATE_ACCEPTED, latest
    if latest.status == "rejected" and decided_ago < REJECTED_FOR:
        return STATE_REJECTED, latest
    return STATE_NONE, None


def suggested_corporations(user, corporation_id: int) -> list[EveCorporation]:
    """Up to three alliance corporations that would take the user's
    application, largest first and trial corporations last."""
    rejected_by = EveCorporationApplication.objects.filter(
        user=user, status="rejected"
    ).values_list("corporation_id", flat=True)
    skip = {corporation_id, *rejected_by, *own_corporation_ids(user)}
    candidates = list(
        EveCorporation.objects.filter(
            alliance__alliance_id=MINMATAR_FLEET_ALLIANCE_ID,
            recruitment_active=True,
        )
        .exclude(corporation_id__in=skip)
        .order_by("trial", F("member_count").desc(nulls_last=True), "name")
    )
    blocked = blocked_corporations(candidates, user.id)
    return [c for c in candidates if c.pk not in blocked][:SUGGESTIONS]


def with_corporation_since(application: EveCorporationApplication):
    """When this corporation got the application: sent, or moved to it."""
    return application.transferred_at or application.created_at
