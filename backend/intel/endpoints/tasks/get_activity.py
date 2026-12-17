"""GET /tasks/activity - tasks each scout finished in a month."""

from __future__ import annotations

import re
from datetime import datetime, timezone as dt_timezone

from django.db.models import Count
from django.utils import timezone

from app.errors import ErrorResponse
from authentication import AuthBearer
from groups.helpers.feature_access import can_use_feature
from intel.constants import INTEL_SCOUTS_CODE
from intel.endpoints.tasks.common import endpoint, user_names
from intel.endpoints.tasks.schemas import TaskActivityResponse
from intel.models import IntelTask
from intel.services.tasks import STRATEGIC_FEATURE
from tribes.models import TribeGroup

MONTH = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")


def _may_view(user) -> bool:
    return (
        can_use_feature(user, STRATEGIC_FEATURE)
        or TribeGroup.objects.filter(
            code=INTEL_SCOUTS_CODE, tribe__chief=user
        ).exists()
    )


def _bounds(month: str) -> tuple[datetime, datetime] | None:
    """The month's start and the next one's, in EVE time."""
    match = MONTH.match(month)
    if not match:
        return None
    year, number = int(match[1]), int(match[2])
    try:
        return (
            datetime(year, number, 1, tzinfo=dt_timezone.utc),
            datetime(
                year + number // 12,
                number % 12 + 1,
                1,
                tzinfo=dt_timezone.utc,
            ),
        )
    except ValueError:  # year 0 or past 9999
        return None


@endpoint(
    "get",
    "/activity",
    summary="Intel tasks done per scout in a month",
    auth=AuthBearer(),
    response={
        200: TaskActivityResponse,
        400: ErrorResponse,
        403: ErrorResponse,
    },
)
def get_activity(request, month: str = ""):
    if not _may_view(request.user):
        return 403, ErrorResponse(detail="You can't view scout activity.")
    month = month or timezone.now().strftime("%Y-%m")
    bounds = _bounds(month)
    if bounds is None:
        return 400, ErrorResponse(detail="Give the month as YYYY-MM.")
    counts = list(
        IntelTask.objects.filter(
            status=IntelTask.Status.DONE,
            done_at__gte=bounds[0],
            done_at__lt=bounds[1],
            taken_by__isnull=False,
        )
        .values("taken_by_id")
        .annotate(done=Count("pk"))
        .order_by()
    )
    names = user_names(row["taken_by_id"] for row in counts)
    scouts = [
        {
            "character_id": names[row["taken_by_id"]][0],
            "name": names[row["taken_by_id"]][1],
            "done": row["done"],
        }
        for row in counts
    ]
    scouts.sort(key=lambda s: (-s["done"], s["name"].lower()))
    return {"month": month, "scouts": scouts}
