"""PUT /groups/{group_id}/mining-goal — a chief confirms or changes one."""

from datetime import date

from ninja import Schema

from app.errors import ErrorResponse
from authentication import AuthBearer
from tribes.endpoints.groups.get_mining_goal import mining_group
from tribes.helpers.mining_goal import set_goal
from tribes.helpers.structure import StructureError

METHOD = "put"
PATH = "/groups/{group_id}/mining-goal"


class GoalIn(Schema):
    month: str
    m3: int


class GoalSetSchema(Schema):
    m3: int
    status: str


ROUTE_SPEC = {
    "summary": "Confirm or change a month's goal (chiefs)",
    "response": {
        200: GoalSetSchema,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
}


def put_mining_goal(request, group_id: int, payload: GoalIn):
    group, refused = mining_group(request, group_id)
    if refused:
        return refused
    try:
        month = date.fromisoformat(f"{payload.month}-01")
    except ValueError:
        return 400, {"detail": "Month is YYYY-MM."}
    try:
        goal = set_goal(request.user, group, month, payload.m3)
    except StructureError as exc:
        return exc.status_code, {"detail": str(exc)}
    return 200, {"m3": goal.goal_m3, "status": "confirmed"}
