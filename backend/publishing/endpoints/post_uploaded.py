"""POST "/submissions/{id}/uploaded" - every file is in: check them."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from publishing import service
from publishing.endpoints.common import denied_submit
from publishing.endpoints.schemas import DoneOut
from publishing.models import Submission

PATH = "/submissions/{int:submission_id}/uploaded"
METHOD = "post"
ROUTE_SPEC = {
    "response": {
        200: DoneOut,
        403: ErrorResponse,
        404: ErrorResponse,
        409: ErrorResponse,
    },
    "auth": AuthBearer(),
    "summary": "Say a submission's files are uploaded, to start the check",
}


def post_uploaded(request, submission_id: int):
    denied = denied_submit(request.user)
    if denied:
        return denied
    submission = Submission.objects.filter(
        pk=submission_id, submitter=request.user
    ).first()
    if submission is None:
        return 404, ErrorResponse(detail="Submission not found.")
    try:
        service.mark_uploaded(submission, request.user)
    except service.SubmissionError as e:
        return e.status, ErrorResponse(detail=e.message)
    return 200, {"id": submission.pk, "status": "checking"}
