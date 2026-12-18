"""POST "/stories/{id}/approve" - approve and schedule every channel that is
switched on, each at its time."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from publishing import service, stories
from publishing.endpoints.common import denied_approve
from publishing.endpoints.schemas import StoryApproveIn, StoryDoneOut

PATH = "/stories/{int:story_id}/approve"
METHOD = "post"
ROUTE_SPEC = {
    "response": {
        200: StoryDoneOut,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
        409: ErrorResponse,
        503: ErrorResponse,
    },
    "auth": AuthBearer(),
    "summary": "Approve and schedule a story",
}


def post_story_approve(request, story_id: int, payload: StoryApproveIn):
    denied = denied_approve(request.user)
    if denied:
        return denied
    try:
        story = stories.approve(story_id, request.user, payload.dict())
    except service.SubmissionError as e:
        return e.status, ErrorResponse(detail=e.message)
    return 200, {"id": story.pk, "status": story.status}
