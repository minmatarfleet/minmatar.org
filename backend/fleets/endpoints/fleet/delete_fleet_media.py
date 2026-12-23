"""DELETE /{fleet_id}/media/{int:media_id}: take it off the fleet."""

from authentication import AuthBearer

from fleets.endpoints.fleet.media_access import shown_media
from fleets.endpoints.helpers import _fleet_manager
from fleets.helpers import media

PATH = "/{fleet_id}/media/{int:media_id}"
METHOD = "delete"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {204: None, 403: None, 404: None},
    "description": (
        "Remove a video or screenshot: whoever shared it, the fleet's "
        "managers and the media team."
    ),
}


def delete_fleet_media(request, fleet_id: int, media_id: int):
    item, error = shown_media(request, fleet_id, media_id)
    if error:
        return error
    manages = _fleet_manager(request, item.eve_fleet)
    if not media.may_remove(request.user, item, manages):
        return 403, None
    media.remove(item)
    return 204, None
