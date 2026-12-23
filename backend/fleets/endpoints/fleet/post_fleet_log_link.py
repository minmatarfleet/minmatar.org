"""POST /{fleet_id}/media/log-link: DM the viewer their form."""

from app.errors import ErrorResponse
from app.throttles import CallerRateThrottle
from authentication import AuthBearer

from fleets.endpoints.fleet.media_access import sharing_fleet
from fleets.helpers import media

PATH = "/{fleet_id}/media/log-link"
METHOD = "post"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "throttle": [CallerRateThrottle("3/m", scope="fleet-log-link")],
    "response": {400: ErrorResponse, 403: None, 404: None, 204: None},
    "description": (
        "DM the viewer the link to the combat log form, to open on the "
        "PC they play on."
    ),
}


def post_fleet_log_link(request, fleet_id: int):
    fleet, error = sharing_fleet(request, fleet_id)
    if error:
        return error
    if not media.send_log_link(fleet, request.user):
        return 400, {"detail": "no_dm"}
    return 204, None
