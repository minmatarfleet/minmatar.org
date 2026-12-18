"""POST "/submissions/{id}/discard" - delete the private YouTube video and
the file, or stop tracking a TikTok draft nobody will post."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from publishing import service
from publishing.endpoints.common import denied_approve
from publishing.endpoints.schemas import DoneOut, NoteIn

PATH = "/submissions/{int:submission_id}/discard"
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
    "summary": "Discard a private YouTube post, a TikTok draft or a failed post",
}


def post_discard(request, submission_id: int, payload: NoteIn):
    denied = denied_approve(request.user)
    if denied:
        return denied
    try:
        submission = service.request_discard(
            submission_id, request.user, payload.note
        )
    except service.SubmissionError as e:
        return e.status, ErrorResponse(detail=e.message)
    return 200, {"id": submission.pk, "status": submission.status}
