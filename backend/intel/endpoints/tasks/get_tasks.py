"""GET /tasks - the board: live tasks and the last week's finished ones."""

from __future__ import annotations

from datetime import timedelta

from django.utils import timezone

from app.errors import ErrorResponse
from authentication import AuthBearer
from intel.endpoints.tasks.common import (
    FORBIDDEN,
    endpoint,
    serialize,
    tasks_query,
)
from intel.endpoints.tasks.schemas import TaskListResponse
from intel.models import IntelTask
from intel.services.tasks import LIVE, can_manage, can_take

DONE_DAYS = 7


@endpoint(
    "get",
    "",
    summary="Open intel tasks and those done in the last 7 days",
    auth=AuthBearer(),
    response={200: TaskListResponse, 403: ErrorResponse},
)
def get_tasks(request):
    if not can_take(request.user):
        return 403, ErrorResponse(detail=FORBIDDEN)
    now = timezone.now()
    live = sorted(
        tasks_query().filter(status__in=LIVE, expires_at__gt=now),
        key=lambda t: (
            t.urgency != IntelTask.Urgency.URGENT,
            t.created_at,
            t.pk,
        ),
    )
    done = list(
        tasks_query()
        .filter(
            status=IntelTask.Status.DONE,
            done_at__gte=now - timedelta(days=DONE_DAYS),
        )
        .order_by("-done_at", "-pk")
    )
    # Serialized together, so access and names are looked up once.
    rows = serialize(request.user, live + done)
    return {
        "open": rows[: len(live)],
        "done": rows[len(live) :],
        "can_manage": can_manage(request.user),
        "can_take": True,
    }
