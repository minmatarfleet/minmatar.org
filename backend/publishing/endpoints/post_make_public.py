"""POST "/submissions/{id}/make-public" - after watching the private
video on YouTube."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from publishing import service
from publishing.endpoints.common import denied_approve
from publishing.endpoints.schemas import DoneOut

PATH = "/submissions/{int:submission_id}/make-public"
METHOD = "post"
ROUTE_SPEC = {
    "response": {
        200: DoneOut,
        403: ErrorResponse,
        404: ErrorResponse,
        409: ErrorResponse,
    },
    "auth": AuthBearer(),
    "summary": "Make a private YouTube video public",
}


def post_make_public(request, submission_id: int):
    denied = denied_approve(request.user)
    if denied:
        return denied
    try:
        submission = service.request_make_public(submission_id, request.user)
    except service.SubmissionError as e:
        return e.status, ErrorResponse(detail=e.message)
    return 200, {"id": submission.pk, "status": submission.status}
