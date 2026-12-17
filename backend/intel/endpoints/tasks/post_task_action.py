"""POST /tasks/{task_id}/actions/{action} - take, hand back, finish, cancel."""

from __future__ import annotations

from enum import Enum

from app.errors import ErrorResponse
from authentication import AuthBearer
from intel.endpoints.tasks.common import (
    FORBIDDEN,
    TASK_ERRORS,
    endpoint,
    serialize_one,
)
from intel.endpoints.tasks.schemas import TaskSchema
from intel.services import tasks


class TaskAction(str, Enum):
    TAKE = "take"
    HAND_BACK = "hand_back"
    DONE = "done"
    CANCEL = "cancel"


ACTIONS = {
    TaskAction.TAKE: tasks.take,
    TaskAction.HAND_BACK: tasks.hand_back,
    TaskAction.DONE: tasks.finish,
    TaskAction.CANCEL: tasks.cancel,
}


@endpoint(
    "post",
    "/{int:task_id}/actions/{action}",
    summary="Take, hand back, finish or cancel an intel task",
    auth=AuthBearer(),
    response={
        200: TaskSchema,
        **{status: ErrorResponse for status in TASK_ERRORS},
    },
)
def post_task_action(request, task_id: int, action: TaskAction):
    if not tasks.can_take(request.user):
        return 403, ErrorResponse(detail=FORBIDDEN)
    try:
        ACTIONS[action](request.user, task_id)
    except tasks.TaskError as error:
        return error.status_code, ErrorResponse(detail=str(error))
    return serialize_one(request.user, task_id)
