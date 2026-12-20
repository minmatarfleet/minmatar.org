"""POST "/submissions/{id}/retry" - try a failed post again (it continues
the saved upload or containers; it never posts twice)."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from publishing import service
from publishing.endpoints.common import denied_approve
from publishing.endpoints.schemas import DoneOut

PATH = "/submissions/{int:submission_id}/retry"
METHOD = "post"
ROUTE_SPEC = {
    "response": {
        200: DoneOut,
        403: ErrorResponse,
        404: ErrorResponse,
        409: ErrorResponse,
    },
    "auth": AuthBearer(),
    "summary": "Retry a failed YouTube upload or Instagram post",
}


def post_retry(request, submission_id: int):
    denied = denied_approve(request.user)
    if denied:
        return denied
    try:
        submission = service.retry_publishing(submission_id)
    except service.SubmissionError as e:
        return e.status, ErrorResponse(detail=e.message)
    return 200, {"id": submission.pk, "status": submission.status}
