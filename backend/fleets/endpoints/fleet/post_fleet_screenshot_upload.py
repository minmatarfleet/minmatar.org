"""POST /{fleet_id}/media/screenshots/upload: a signed link."""

from app.errors import ErrorResponse
from authentication import AuthBearer

from fleets.endpoints.fleet.media_access import sharing_fleet
from fleets.endpoints.fleet.media_schemas import (
    FleetScreenshotUpload,
    FleetScreenshotUploadRequest,
)
from fleets.helpers import media

PATH = "/{fleet_id}/media/screenshots/upload"
METHOD = "post"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {
        400: ErrorResponse,
        403: None,
        404: None,
        201: FleetScreenshotUpload,
    },
    "description": (
        "Start one screenshot's upload: a JPEG of exactly this size, 5 "
        "MB at most. It shows once it is shared with its id."
    ),
}


def post_fleet_screenshot_upload(
    request, fleet_id: int, payload: FleetScreenshotUploadRequest
):
    fleet, error = sharing_fleet(request, fleet_id)
    if error:
        return error
    try:
        shot, url = media.start_screenshot(fleet, request.user, payload.size)
    except media.MediaError as problem:
        return 400, {"detail": str(problem)}
    return 201, {"id": shot.id, "url": url, "content_type": media.IMAGE_TYPE}
