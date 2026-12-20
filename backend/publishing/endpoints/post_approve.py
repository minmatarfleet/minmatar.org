"""POST "/submissions/{id}/approve" - publish: a video goes to YouTube as
private, screenshots post to Instagram at once."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from publishing import service, stories
from publishing.endpoints.common import denied_approve
from publishing.endpoints.schemas import CopyIn, DoneOut

PATH = "/submissions/{int:submission_id}/approve"
METHOD = "post"
ROUTE_SPEC = {
    "response": {
        200: DoneOut,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
        409: ErrorResponse,
        503: ErrorResponse,
    },
    "auth": AuthBearer(),
    "summary": "Approve a media submission with its final copy",
}


def post_approve(request, submission_id: int, payload: CopyIn):
    denied = denied_approve(request.user)
    if denied:
        return denied
    try:
        submission = service.approve(
            submission_id, request.user, payload.dict()
        )
        # The story moves on once none of its channels waits (#3654).
        stories.settle(submission.story_id)
    except service.SubmissionError as e:
        return e.status, ErrorResponse(detail=e.message)
    return 200, {"id": submission.pk, "status": submission.status}
