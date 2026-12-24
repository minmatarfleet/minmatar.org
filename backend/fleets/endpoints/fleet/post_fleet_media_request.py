"""POST /{fleet_id}/media/{media_id}/request: ask to be muted or removed."""

from app.errors import ErrorResponse
from app.throttles import CallerRateThrottle
from authentication import AuthBearer

from fleets.endpoints.fleet.media_access import shown_media
from fleets.endpoints.fleet.media_schemas import (
    FleetMediaChangeRequest,
    FleetMediaChangeResponse,
)
from fleets.helpers import media

PATH = "/{fleet_id}/media/{media_id}/request"
METHOD = "post"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "throttle": [CallerRateThrottle("10/m", scope="fleet-media-request")],
    "response": {
        400: ErrorResponse,
        403: None,
        404: None,
        200: FleetMediaChangeResponse,
    },
    "description": (
        "Ask to be muted in a video or removed from it. The pilot who "
        "shared it, the FC and the media team get a Discord DM, once "
        "per pilot and video."
    ),
}


def post_fleet_media_request(
    request, fleet_id: int, media_id: int, payload: FleetMediaChangeRequest
):
    item, error = shown_media(request, fleet_id, media_id)
    if error:
        return error
    if item.kind != item.Kind.VIDEO:
        return 400, {"detail": "Only a video can be muted or cut."}
    return {"sent": media.ask_for_change(item, request.user, payload.note)}
