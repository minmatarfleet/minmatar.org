"""GET "/submissions/mine" - the pilot's own submissions, newest first."""

from typing import List

from authentication import AuthBearer
from publishing.endpoints.schemas import SubmissionOut
from publishing.models import Submission
from publishing.views import summary

PATH = "/submissions/mine"
METHOD = "get"
ROUTE_SPEC = {
    "response": {200: List[SubmissionOut]},
    "auth": AuthBearer(),
    "summary": "The signed-in pilot's media submissions",
}


def get_my_submissions(request):
    rows = (
        Submission.objects.filter(submitter=request.user)
        .select_related(
            "submitter", "youtube_post", "instagram_post", "tiktok_post"
        )
        .order_by("-created_at", "-id")[:100]
    )
    return 200, [summary(s) for s in rows]
