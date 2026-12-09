"""GET "/corporations/{corporation_id}/applications/{application_id}/activity"
- the applicant's characters and kills, for the applicant and the
corporation's reviewers (as the application detail)."""

from datetime import datetime
from typing import List, Optional

from ninja import Schema

from app.errors import ErrorResponse
from applications.applicants import applicant_activity
from applications.models import EveCorporationApplication
from authentication import AuthBearer
from eveonline.helpers.corporations.applications import (
    can_review_corporation_applications,
)

PATH = (
    "/corporations/{int:corporation_id}/applications/"
    "{int:application_id}/activity"
)
METHOD = "get"


class ApplicantCharacterActivity(Schema):
    character_id: int
    character_name: str
    # The applicant's main; the list starts with it.
    is_main: bool
    days_old: Optional[int] = None
    skill_points: Optional[int] = None


class ApplicationActivityResponse(Schema):
    characters: List[ApplicantCharacterActivity]
    # Kills and losses over the last 90 days, every character together.
    kills: int
    losses: int
    top_ship_name: Optional[str] = None
    last_active_at: Optional[datetime] = None
    # When the oldest of their killmail fetches ran; None when any
    # character's was never recorded.
    synced_at: Optional[datetime] = None


ROUTE_SPEC = {
    "response": {
        200: ApplicationActivityResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
    "summary": "An applicant's characters and kills (the applicant and "
    "the corporation's reviewers)",
}


def get_application_activity(
    request, corporation_id: int, application_id: int
):
    application = (
        EveCorporationApplication.objects.select_related("user")
        .filter(corporation_id=corporation_id, pk=application_id)
        .first()
    )
    if application is None:
        return 404, ErrorResponse(detail="Application not found")
    # As the application itself: the applicant and its reviewers.
    if application.user_id != request.user.id and (
        not can_review_corporation_applications(request.user, corporation_id)
    ):
        return 403, ErrorResponse(
            detail="You do not have permission to view this application."
        )
    return 200, applicant_activity(application.user)
