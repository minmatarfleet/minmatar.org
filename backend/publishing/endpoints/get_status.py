"""GET "/status" - may this pilot submit, and is submitting open."""

from datetime import timedelta

from django.utils import timezone

from authentication import AuthBearer
from groups.helpers.feature_access import can_use_feature
from publishing import service
from publishing.endpoints.common import APPROVE, SUBMIT
from publishing.endpoints.schemas import StatusOut
from publishing.models import (
    TERMS_TEXT,
    TERMS_VERSION,
    SHORT,
    PublishingSettings,
    Submission,
    SubmissionKind,
)

PATH = "/status"
METHOD = "get"
ROUTE_SPEC = {
    "response": {200: StatusOut},
    "auth": AuthBearer(),
    "summary": "Whether the pilot may submit media, and what is open",
}


def get_status(request):
    user = request.user
    # Counted as the quota counts: a Short is one upload.
    used = (
        Submission.objects.filter(
            submitter=user,
            created_at__gte=timezone.now() - timedelta(hours=24),
        )
        .values("story_id")
        .distinct()
        .count()
    )
    credit = service._main_character_name(  # pylint: disable=protected-access
        user
    )
    return 200, {
        "can_submit": can_use_feature(user, SUBMIT),
        "can_approve": can_use_feature(user, APPROVE),
        "video_closed": service.open_for(SubmissionKind.VIDEO),
        "screenshots_closed": service.open_for(SubmissionKind.SCREENSHOTS),
        "clip_closed": service.open_for(SubmissionKind.CLIP),
        "short_closed": service.open_for(SHORT),
        "short_channels": service.short_kinds(),
        "daily_limit": PublishingSettings.get().daily_submissions,
        "used_today": used,
        "credit_name": credit,
        "terms_version": TERMS_VERSION,
        "terms_text": TERMS_TEXT.format(credit=credit),
    }
