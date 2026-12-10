"""POST /tasks/{task_id}/notes - deliver a note on a taken task."""

from __future__ import annotations

from app.errors import ErrorResponse
from authentication import AuthBearer
from intel.endpoints.tasks.common import (
    FORBIDDEN,
    TASK_ERRORS,
    endpoint,
    serialize_one,
)
from intel.endpoints.tasks.schemas import TaskNoteRequest, TaskSchema
from intel.services.tasks import TaskError, add_note, can_take


@endpoint(
    "post",
    "/{int:task_id}/notes",
    summary="Add a note to an intel task you took",
    auth=AuthBearer(),
    response={
        200: TaskSchema,
        **{status: ErrorResponse for status in TASK_ERRORS},
    },
)
def post_task_note(request, task_id: int, payload: TaskNoteRequest):
    if not can_take(request.user):
        return 403, ErrorResponse(detail=FORBIDDEN)
    try:
        add_note(request.user, task_id, payload.note)
    except TaskError as error:
        return error.status_code, ErrorResponse(detail=str(error))
    return serialize_one(request.user, task_id)
