"""GET "/corporations/{corporation_id}/mine" - the caller's application as
that corporation's page shows it."""

from datetime import datetime
from typing import List, Literal, Optional

from ninja import Schema

from app.errors import ErrorResponse
from applications.models import corporation_name_for_application
from applications.viewer import (
    STATE_OPEN,
    STATE_OPEN_ELSEWHERE,
    STATE_REJECTED,
    current_application,
    move_refusal,
    suggested_corporations,
    with_corporation_since,
)
from authentication import AuthBearer
from discord.forum_threads import discord_thread_url
from eveonline.helpers.corporations.prime_timezones import prime_timezones
from eveonline.models import EveCorporation

PATH = "/corporations/{int:corporation_id}/mine"
METHOD = "get"


class SuggestedCorporation(Schema):
    corporation_id: int
    corporation_name: str
    tagline: str = ""
    # US, EU, AU: the regions it plays in, most pilots first.
    timezones: List[str] = []


class MyCorporationApplicationResponse(Schema):
    state: Literal["none", "open", "open_elsewhere", "accepted", "rejected"]
    application_id: Optional[int] = None
    # Where the application is: another corporation when "open_elsewhere".
    corporation_id: Optional[int] = None
    corporation_name: Optional[str] = None
    # When that corporation got it: a move starts the wait again.
    sent_at: Optional[datetime] = None
    # When the site last reminded this corporation's recruiters about it.
    reminded_at: Optional[datetime] = None
    discord_thread_url: Optional[str] = None
    # "open_elsewhere" only: the caller can move it to this corporation.
    can_move: bool = False
    # "rejected" only: others that would take the caller's application.
    suggestions: List[SuggestedCorporation] = []


ROUTE_SPEC = {
    "response": {200: MyCorporationApplicationResponse, 404: ErrorResponse},
    "auth": AuthBearer(),
    "summary": "The caller's application, for a corporation's page",
}


def get_my_application(request, corporation_id: int):
    corporation = EveCorporation.objects.filter(
        corporation_id=corporation_id
    ).first()
    if corporation is None:
        return 404, ErrorResponse(detail="Corporation not found.")
    state, application = current_application(request.user, corporation_id)
    response = MyCorporationApplicationResponse(state=state)
    if application is None:
        return 200, response
    response.application_id = application.id
    response.corporation_id = application.corporation_id
    response.corporation_name = corporation_name_for_application(application)
    response.sent_at = with_corporation_since(application)
    response.discord_thread_url = discord_thread_url(
        application.discord_thread_id
    )
    if state == STATE_OPEN:
        response.reminded_at = (
            application.nudges.filter(
                corporation_id=corporation_id,
                created_at__gte=response.sent_at,
            )
            .values_list("created_at", flat=True)
            .first()
        )
    elif state == STATE_OPEN_ELSEWHERE:
        response.can_move = move_refusal(application, corporation) is None
    elif state == STATE_REJECTED:
        suggested = suggested_corporations(request.user, corporation_id)
        regions = prime_timezones(suggested)
        response.suggestions = [
            SuggestedCorporation(
                corporation_id=other.corporation_id,
                corporation_name=other.name,
                tagline=other.tagline,
                timezones=regions[other.corporation_id],
            )
            for other in suggested
        ]
    return 200, response
