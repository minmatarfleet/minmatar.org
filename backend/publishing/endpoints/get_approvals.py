"""GET "/approvals" - what superusers decide on: waiting, publishing,
private on YouTube, in the TikTok drafts and failed submissions, oldest
first."""

from typing import List

from app.errors import ErrorResponse
from authentication import AuthBearer
from publishing.endpoints.common import denied_approve
from publishing.endpoints.schemas import ApprovalItemOut
from publishing import storage
from publishing.models import PublishingSettings, Submission, SubmissionStatus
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
    SubmissionStatus.DRAFTED,
    SubmissionStatus.FAILED,
)


def get_approvals(request):
    denied = denied_approve(request.user)
    if denied:
        return denied
    rows = (
        Submission.objects.filter(status__in=SHOWN)
        .select_related(
            "submitter",
            "agent_key",
            "youtube_post",
            "instagram_post",
            "tiktok_post",
        )
        .prefetch_related("images", "reviews__agent_key", "reviews__reviewer")
        .order_by("created_at", "id")[:50]
    )
    # One bucket client and one settings read for the whole page.
    bucket = storage.storage() if storage.configured() else None
    settings_row = PublishingSettings.get()
    return 200, [with_media(s, bucket, settings_row) for s in rows]
