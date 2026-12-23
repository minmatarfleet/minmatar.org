"""POST /{fleet_id}/media/videos: share a YouTube video."""

from app.errors import ErrorResponse
from app.throttles import CallerRateThrottle
from authentication import AuthBearer

from fleets.endpoints.fleet.media_access import sharing_fleet
from fleets.endpoints.fleet.media_schemas import (
    FleetVideoRequest,
    FleetVideoResponse,
)
from fleets.helpers import media

PATH = "/{fleet_id}/media/videos"
METHOD = "post"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "throttle": [CallerRateThrottle("20/m", scope="fleet-video")],
    "response": {
        400: ErrorResponse,
        403: None,
        404: None,
        200: FleetVideoResponse,
    },
    "description": (
        "Share a YouTube link, once per video. With check it is only "
        'looked up. The detail is "private" when YouTube won\'t open the '
        "video."
    ),
}


def post_fleet_video(request, fleet_id: int, payload: FleetVideoRequest):
    fleet, error = sharing_fleet(request, fleet_id)
    if error:
        return error
    try:
        if payload.check:
            video_id, title = media.check_video(fleet, payload.url)
        else:
            video = media.share_video(fleet, request.user, payload.url)
            video_id, title = video.video_id, video.title
    except media.MediaError as problem:
        return 400, {"detail": str(problem)}
    return {"video_id": video_id, "title": title}
