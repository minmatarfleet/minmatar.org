"""POST "/stories/{id}/move" - move what hasn't gone out yet, keeping each
channel's spacing."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from publishing import service, stories
from publishing.endpoints.common import denied_approve
from publishing.endpoints.schemas import StoryDoneOut, StoryMoveIn

PATH = "/stories/{int:story_id}/move"
METHOD = "post"
ROUTE_SPEC = {
    "response": {
        200: StoryDoneOut,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
        409: ErrorResponse,
    },
    "auth": AuthBearer(),
    "summary": "Move a scheduled story to another time",
}


def post_story_move(request, story_id: int, payload: StoryMoveIn):
    denied = denied_approve(request.user)
    if denied:
        return denied
    try:
        story = stories.move(story_id, request.user, payload.scheduled_for)
    except service.SubmissionError as e:
        return e.status, ErrorResponse(detail=e.message)
    return 200, {"id": story.pk, "status": story.status}
