"""GET "/corporations/{corporation_id}/applications/{application_id}/activity"
- the applicant's characters and kills, for the corporation's recruiters only
(as alliance history)."""

from datetime import datetime
from typing import List, Optional

from ninja import Schema
from pydantic import Field

from app.errors import ErrorResponse
from applications.applicants import applicant_activity
from applications.models import EveCorporationApplication
from authentication import AuthBearer
from eveonline.helpers.corporations.applications import (
    can_review_corporation_applications,
)
from timezones.schemas import TimezoneTag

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
    minmatar_standing: Optional[float] = None
    security_status: Optional[float] = None
    # Reviewer-only cyno capability codes ("hard", "covert", "indy").
    cyno_types: List[str] = []


class ApplicantCorpStint(Schema):
    # "amarr_militia", "minmatar_militia", "caldari_militia",
    # "gallente_militia" or "minmatar_fleet".
    faction_code: str
    corporation_id: int
    start_date: datetime
    # None while they are still in the corporation.
    end_date: Optional[datetime] = None


class TopSpaceSummary(Schema):
    region_name: Optional[str] = None
    space_type: str


class ActiveTimezoneWindow(Schema):
    start_hour: int
    end_hour: int
    bracket: Optional[str] = None


class ApplicationActivityResponse(Schema):
    characters: List[ApplicantCharacterActivity]
    # Kills and losses over the last 90 days, every character together.
    kills: int
    solo: int = 0
    small_gang: int = 0
    fleet: int = 0
    losses: int
    top_ship_type_id: Optional[int] = None
    top_ship_name: Optional[str] = None
    top_space: Optional[TopSpaceSummary] = None
    timezone: TimezoneTag = Field(default_factory=TimezoneTag)
    active_tz: Optional[ActiveTimezoneWindow] = None
    weekly_activity: List[int] = []
    last_active_at: Optional[datetime] = None
    # When the oldest of their killmail fetches ran; None when any
    # character's was never recorded.
    synced_at: Optional[datetime] = None
    # Only set when sync is missing ("unsynced") or a token is suspended
    # ("token_suspended"); None when everything is healthy.
    sync_warning: Optional[str] = None
    # Over the main's whole stored corporation history.
    corp_history_12m_count: int = 0
    # When the main's corporation history was last fetched from ESI; None
    # when it never was.
    corp_history_synced_at: Optional[datetime] = None
    # The latest Amarr militia stint, else the latest in any militia.
    militia_stint: Optional[ApplicantCorpStint] = None
    # The latest stint in a Minmatar Fleet alliance.
    fleet_stint: Optional[ApplicantCorpStint] = None
    discord_thread_url: Optional[str] = None
    transferred_at: Optional[datetime] = None
    nudges_paused_until: Optional[datetime] = None


ROUTE_SPEC = {
    "response": {
        200: ApplicationActivityResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
    "summary": "An applicant's characters and kills (the corporation's "
    "recruiters only)",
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
    # The applicant can open their own application: never show recruiter
    # dossier data to them (as exits.endpoints.get_application_history).
    if (
        application.user_id == request.user.id
        or not can_review_corporation_applications(
            request.user, corporation_id
        )
    ):
        return 403, ErrorResponse(
            detail="Only the corporation's recruiters can see this"
        )
    return 200, applicant_activity(
        application.user,
        application=application,
    )
