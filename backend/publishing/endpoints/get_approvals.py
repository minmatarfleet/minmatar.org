"""GET "/approvals" - what superusers decide on: waiting, publishing,
private on YouTube and failed submissions, oldest first."""

from typing import List

from app.errors import ErrorResponse
from authentication import AuthBearer
from publishing.endpoints.common import denied_approve
from publishing.endpoints.schemas import ApprovalItemOut
from publishing.models import Submission, SubmissionStatus
from publishing.views import with_media

PATH = "/approvals"
METHOD = "get"
ROUTE_SPEC = {
    "response": {200: List[ApprovalItemOut], 403: ErrorResponse},
    "auth": AuthBearer(),
    "summary": "Media submissions waiting for a superuser",
}

SHOWN = (
    SubmissionStatus.WAITING,
    SubmissionStatus.PUBLISHING,
    SubmissionStatus.PRIVATE,
    SubmissionStatus.FAILED,
)


def get_approvals(request):
    denied = denied_approve(request.user)
    if denied:
        return denied
    rows = (
        Submission.objects.filter(status__in=SHOWN)
        .select_related("submitter", "agent_key")
        .prefetch_related("images", "reviews")
        .order_by("created_at", "id")[:50]
    )
    return 200, [with_media(s) for s in rows]
