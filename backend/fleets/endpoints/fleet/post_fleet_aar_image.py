"""POST /{fleet_id}/aar/images — a signed link to upload a screenshot."""

from app.errors import ErrorResponse
from authentication import AuthBearer

from fleets.endpoints.fleet.aar_access import writable_fleet
from fleets.endpoints.schemas import FleetAarImageRequest, FleetAarImageUpload
from fleets.helpers import aar as reports

PATH = "/{fleet_id}/aar/images"
METHOD = "post"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {
        201: FleetAarImageUpload,
        400: ErrorResponse,
        403: None,
        404: None,
    },
    "description": (
        "Start one screenshot's upload: a JPEG of exactly this size, 5 MB at "
        "most. It goes on the report when the report is saved with its id."
    ),
}


def post_fleet_aar_image(
    request, fleet_id: int, payload: FleetAarImageRequest
):
    fleet, error = writable_fleet(request, fleet_id)
    if error:
        return error
    try:
        image, url = reports.start_image(fleet, payload.size)
    except reports.AarError as problem:
        return 400, {"detail": str(problem)}
    return 201, {
        "id": image.id,
        "url": url,
        "content_type": reports.IMAGE_TYPE,
    }
