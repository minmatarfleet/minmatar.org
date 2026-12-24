"""POST /{fleet_id}/media/screenshots: share uploaded screenshots."""

from app.errors import ErrorResponse
from authentication import AuthBearer

from fleets.endpoints.fleet.media_access import sharing_fleet
from fleets.endpoints.fleet.media_schemas import (
    FleetScreenshotsRequest,
    FleetScreenshotsResponse,
)
from fleets.helpers import media

PATH = "/{fleet_id}/media/screenshots"
METHOD = "post"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {
        400: ErrorResponse,
        403: None,
        404: None,
        200: FleetScreenshotsResponse,
    },
    "description": "Show the viewer's uploaded screenshots on the fleet.",
}


def post_fleet_screenshots(
    request, fleet_id: int, payload: FleetScreenshotsRequest
):
    fleet, error = sharing_fleet(request, fleet_id)
    if error:
        return error
    try:
        shared = media.share_screenshots(fleet, request.user, payload.ids)
    except media.MediaError as problem:
        return 400, {"detail": str(problem)}
    return {"shared": shared}
