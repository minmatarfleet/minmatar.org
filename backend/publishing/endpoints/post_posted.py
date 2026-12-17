"""POST "/submissions/{id}/posted" - the TikTok draft was posted from the
app: record its link, tell the member and announce it."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from publishing import service
from publishing.endpoints.common import denied_approve
from publishing.endpoints.schemas import DoneOut, PostedIn

PATH = "/submissions/{int:submission_id}/posted"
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
    "summary": "Mark a TikTok draft as posted, with the post's link",
}


def post_posted(request, submission_id: int, payload: PostedIn):
    denied = denied_approve(request.user)
    if denied:
        return denied
    try:
        submission = service.mark_tiktok_posted(
            submission_id, request.user, payload.url
        )
    except service.SubmissionError as e:
        return e.status, ErrorResponse(detail=e.message)
    return 200, {"id": submission.pk, "status": submission.status}
