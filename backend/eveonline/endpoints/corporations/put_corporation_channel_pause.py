"""PUT /corporations/{corporation_id}/discord/forwarding-rules - pause
posting while someone who shouldn't can see a channel (CEO and directors,
#3556)."""

from audit.helpers import record_change
from app.errors import ErrorResponse
from authentication import AuthBearer
from eveonline.endpoints.corporations.schemas import (
    CorporationForwardingPauseUpdate,
    CorporationForwardingRules,
)
from eveonline.helpers.corporations.forwarding_rules import (
    set_pause_exposed,
)
from eveonline.helpers.corporations.fleet_follows import FollowError
from eveonline.helpers.corporations.permissions import (
    can_edit_corporation_settings,
)
from eveonline.helpers.corporations.profile import load_corporation
from manage_hub.settings_list import CORPORATION

PATH = "corporations/{corporation_id}/discord/forwarding-rules"
METHOD = "put"
ROUTE_SPEC = {
    "response": {
        200: CorporationForwardingRules,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
    "summary": (
        "Pause posting while someone who shouldn't can see a channel "
        "(CEO and directors)"
    ),
}


def put_corporation_channel_pause(
    request, corporation_id: int, payload: CorporationForwardingPauseUpdate
):
    corporation = load_corporation(corporation_id)
    if corporation is None:
        return 404, ErrorResponse(detail="Corporation not found")
    if not can_edit_corporation_settings(request.user, corporation):
        return 403, ErrorResponse(detail="Not authorised")
    guild = corporation.discord_guild
    before = bool(guild and guild.pause_exposed_channels)
    try:
        response = set_pause_exposed(corporation, payload.pause_exposed)
    except FollowError as error:
        return error.status, ErrorResponse(detail=error.code)
    if payload.pause_exposed != before:
        old, new = ("on", "off") if before else ("off", "on")
        record_change(
            request.user,
            f"{corporation.name}: pause on outside viewers {old} -> {new}",
            screen=CORPORATION,
            corporation_id=corporation.corporation_id,
        )
    return response
