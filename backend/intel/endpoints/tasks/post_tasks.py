"""POST /tasks - ask the scouts: one task per system, or one for a structure."""

from __future__ import annotations

from app.errors import ErrorResponse
from authentication import AuthBearer
from intel.endpoints.tasks.common import (
    FORBIDDEN,
    TASK_ERRORS,
    endpoint,
    serialize,
    tasks_query,
)
from intel.endpoints.tasks.schemas import (
    CreateTasksRequest,
    CreateTasksResponse,
)
from intel.models import IntelTaskPost
from intel.services.tasks import TaskError, can_take, create_tasks


@endpoint(
    "post",
    "",
    summary="Create intel tasks",
    auth=AuthBearer(),
    response={
        201: CreateTasksResponse,
        **{status: ErrorResponse for status in TASK_ERRORS},
    },
)
def post_tasks(request, payload: CreateTasksRequest):
    if not can_take(request.user):
        return 403, ErrorResponse(detail=FORBIDDEN)
    try:
        created = create_tasks(request.user, **payload.dict())
    except TaskError as error:
        return error.status_code, ErrorResponse(detail=str(error))
    rows = tasks_query().filter(pk__in=[t.pk for t in created]).order_by("pk")
    return 201, {
        "tasks": serialize(request.user, rows),
        "posted_to_discord": IntelTaskPost.objects.filter(
            batch=created[0].batch
        ).exists(),
    }
