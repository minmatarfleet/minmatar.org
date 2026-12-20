"""POST "/stories/{id}/pull-back" - stop what hasn't gone out: it waits for
approval again."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from publishing import service, stories
from publishing.endpoints.common import denied_approve
from publishing.endpoints.schemas import StoryDoneOut

PATH = "/stories/{int:story_id}/pull-back"
METHOD = "post"
ROUTE_SPEC = {
    "response": {
        200: StoryDoneOut,
        403: ErrorResponse,
        404: ErrorResponse,
        409: ErrorResponse,
    },
    "auth": AuthBearer(),
    "summary": "Pull back a scheduled story",
}


def post_story_pull_back(request, story_id: int):
    denied = denied_approve(request.user)
    if denied:
        return denied
    try:
        story = stories.pull_back(story_id, request.user)
    except service.SubmissionError as e:
        return e.status, ErrorResponse(detail=e.message)
    return 200, {"id": story.pk, "status": story.status}
