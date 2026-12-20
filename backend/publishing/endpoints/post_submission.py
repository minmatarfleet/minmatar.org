"""POST "/submissions" - start a submission: the presigned uploads."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from publishing import service
from publishing.endpoints.common import denied_submit
from publishing.endpoints.schemas import SubmissionCreatedOut, SubmissionIn

PATH = "/submissions"
METHOD = "post"
ROUTE_SPEC = {
    "response": {
        201: SubmissionCreatedOut,
        400: ErrorResponse,
        403: ErrorResponse,
        429: ErrorResponse,
        503: ErrorResponse,
    },
    "auth": AuthBearer(),
    "summary": "Start a media submission; returns where to upload each file",
}


def post_submission(request, payload: SubmissionIn):
    denied = denied_submit(request.user)
    if denied:
        return denied
    details = payload.dict()
    files = details.pop("files")
    kind = details.pop("kind")
    try:
        submission, targets = service.create_member_submission(
            request.user, kind, files, details
        )
    except service.SubmissionError as e:
        return e.status, ErrorResponse(detail=e.message)
    return 201, {
        "id": submission.pk,
        "uploads": [t.__dict__ for t in targets],
    }
