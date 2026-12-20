"""POST "/submissions/{id}/deny" - deny with a note; the files go at once."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from publishing import service, stories
from publishing.endpoints.common import denied_approve
from publishing.endpoints.schemas import DoneOut, NoteIn

PATH = "/submissions/{int:submission_id}/deny"
METHOD = "post"
ROUTE_SPEC = {
    "response": {
        200: DoneOut,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
        409: ErrorResponse,
    },
    "auth": AuthBearer(),
    "summary": "Deny a media submission",
}


def post_deny(request, submission_id: int, payload: NoteIn):
    denied = denied_approve(request.user)
    if denied:
        return denied
    try:
        submission = service.deny(submission_id, request.user, payload.note)
        # The story moves on once none of its channels waits (#3654).
        stories.settle(submission.story_id)
    except service.SubmissionError as e:
        return e.status, ErrorResponse(detail=e.message)
    return 200, {"id": submission.pk, "status": submission.status}
