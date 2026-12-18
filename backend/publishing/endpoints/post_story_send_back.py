"""POST "/stories/{id}/send-back" - return a story to whoever drafted it,
with a one-line note."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from publishing import service, stories
from publishing.endpoints.common import denied_approve
from publishing.endpoints.schemas import NoteIn, StoryDoneOut

PATH = "/stories/{int:story_id}/send-back"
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
    "summary": "Send a story back with a note",
}


def post_story_send_back(request, story_id: int, payload: NoteIn):
    denied = denied_approve(request.user)
    if denied:
        return denied
    try:
        story = stories.send_back(story_id, request.user, payload.note)
    except service.SubmissionError as e:
        return e.status, ErrorResponse(detail=e.message)
    return 200, {"id": story.pk, "status": story.status}
